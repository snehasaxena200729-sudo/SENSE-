package app.sense.phonetest

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import org.tensorflow.lite.Interpreter
import org.tensorflow.lite.gpu.GpuDelegate
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/** Runs one object model. Pictures go in as 1 x 3 x size x size, red-green-blue planes. */
interface Engine : AutoCloseable {
    val size: Int

    /** 1 for boxes in pixels of the square picture, [size] for boxes from 0 to 1. */
    val boxScale: Float

    /** [use] gets the raw output while it is still valid. */
    fun <T> run(input: FloatBuffer, use: (FloatBuffer) -> T): T
}

/** ONNX on the phone's processor. One file serves every picture size. */
class OnnxEngine(model: String, override val size: Int, xnnpack: Boolean = false) : Engine {
    override val boxScale = 1f
    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession

    init {
        OrtSession.SessionOptions().use { options ->
            options.setSymbolicDimensionValue("batch", 1)
            options.setSymbolicDimensionValue("height", size.toLong())
            options.setSymbolicDimensionValue("width", size.toLong())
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
        val shape = longArrayOf(1, 3, size.toLong(), size.toLong())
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

/** The same model in Google's LiteRT format, on the graphics chip or the processor. */
class LiteEngine(model: String, override val size: Int, gpu: Boolean) : Engine {
    override val boxScale = size.toFloat()
    private val delegate = if (gpu) GpuDelegate() else null
    private val interpreter: Interpreter
    private val output: ByteBuffer

    init {
        val options = Interpreter.Options().setNumThreads(4)
        delegate?.let { options.addDelegate(it) }
        interpreter = Interpreter(File(model), options)
        output = ByteBuffer.allocateDirect(interpreter.getOutputTensor(0).numBytes()).order(ByteOrder.nativeOrder())
    }

    override fun <T> run(input: FloatBuffer, use: (FloatBuffer) -> T): T {
        input.rewind()
        output.rewind()
        interpreter.run(input, output)
        output.rewind()
        return use(output.asFloatBuffer())
    }

    override fun close() {
        interpreter.close()
        delegate?.close()
    }
}
