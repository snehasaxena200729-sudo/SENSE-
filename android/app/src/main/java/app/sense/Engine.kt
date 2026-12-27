package app.sense

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.FloatBuffer

/** Runs one object model. Pictures go in as 1 x 3 x height x width, red-green-blue planes. */
interface Engine : AutoCloseable {
    /** [use] gets the raw output while it is still valid. */
    fun <T> run(input: FloatBuffer, use: (FloatBuffer) -> T): T
}

/**
 * On the phone's processor. Pictures go in as 1 x 3 x [height] x [width],
 * red-green-blue planes. Two ways to calculate the same thing: which is faster depends on the chip.
 */
class OnnxEngine(model: String, private val width: Int, private val height: Int, xnnpack: Boolean) : Engine {
    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession

    init {
        OrtSession.SessionOptions().use { options ->
            options.setSymbolicDimensionValue("batch", 1)
            options.setSymbolicDimensionValue("height", height.toLong())
            options.setSymbolicDimensionValue("width", width.toLong())
            if (xnnpack) {
                options.addXnnpack(mapOf("intra_op_num_threads" to THREADS.toString()))
                options.setIntraOpNumThreads(1)
            } else {
                options.setIntraOpNumThreads(THREADS)
            }
            session = env.createSession(model, options)
        }
    }

    override fun <T> run(input: FloatBuffer, use: (FloatBuffer) -> T): T {
        val shape = longArrayOf(1, 3, height.toLong(), width.toLong())
        OnnxTensor.createTensor(env, input, shape).use { tensor ->
            session.run(mapOf(session.inputNames.first() to tensor)).use { result ->
                return use((result[0] as OnnxTensor).floatBuffer)
            }
        }
    }

    override fun close() = session.close()

    private companion object {
        const val THREADS = 4          // the fast cores; more threads wait for the slow ones
    }
}
