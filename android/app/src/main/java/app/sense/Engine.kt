package app.sense

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import org.tensorflow.lite.Interpreter
import org.tensorflow.lite.gpu.GpuDelegate
import org.tensorflow.lite.gpu.GpuDelegateFactory
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.util.concurrent.Callable
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors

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

/**
 * The same model in Google's LiteRT format, on the graphics chip ([gpu]) or the processor.
 * The graphics chip only works from the thread that started it, so it has a thread of its own. Its programs are kept in
 * the folder [saved] (Android empties it when the app is updated): making them took a Galaxy S23 FE 22 seconds.
 */
class LiteEngine(model: String, private val width: Int, private val height: Int, gpu: Boolean,
                 private val saved: String? = null) : Engine {
    private val worker = Executors.newSingleThreadExecutor()
    private var delegate: GpuDelegate? = null
    private lateinit var interpreter: Interpreter
    private lateinit var output: ByteBuffer

    init {
        try {
            there {
                val options = Interpreter.Options().setNumThreads(4)
                if (gpu) delegate = GpuDelegate(steady()).also { options.addDelegate(it) }
                interpreter = Interpreter(File(model), options)
                output = ByteBuffer.allocateDirect(interpreter.getOutputTensor(0).numBytes()).order(ByteOrder.nativeOrder())
            }
        } catch (e: Throwable) {
            worker.shutdown()
            throw e
        }
    }

    /** For the same speed all the time rather than one quick answer. */
    private fun steady() = GpuDelegateFactory.Options()
        .setInferencePreference(GpuDelegateFactory.Options.INFERENCE_PREFERENCE_SUSTAINED_SPEED)
        .apply { saved?.let { setSerializationParams(it, "yolov8s") } }

    private fun <T> there(what: () -> T): T = try {
        worker.submit(Callable { what() }).get()
    } catch (e: ExecutionException) {
        throw e.cause ?: e
    }

    override fun <T> run(input: FloatBuffer, use: (FloatBuffer) -> T): T {
        there {
            input.rewind()
            output.rewind()
            interpreter.run(input, output)
        }
        output.rewind()
        val out = output.asFloatBuffer()
        val boxes = out.remaining() / interpreter.getOutputTensor(0).shape()[1]
        for (i in 0 until 4 * boxes) {                 // boxes come as parts of the picture, SENSE wants pixels
            out.put(i, out.get(i) * if ((i / boxes) % 2 == 0) width else height)
        }
        return use(out)
    }

    override fun close() {
        there {
            interpreter.close()
            delegate?.close()
        }
        worker.shutdown()
    }
}
