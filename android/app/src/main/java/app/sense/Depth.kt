package app.sense

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** How far away each point of a picture is, for phone_path.py: walls and other things the object models have no name for. */
class Depth(model: String) : AutoCloseable {
    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession = OrtSession.SessionOptions().use { options ->
        options.setIntraOpNumThreads(2)            // the object model has the other fast cores
        env.createSession(model, options)
    }
    private val input = ByteBuffer.allocateDirect(3 * PLANE * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
    private val numbers = FloatArray(3 * PLANE)

    /** [rgb]: [WIDTH] x [HEIGHT] pixels of 3 bytes. Returns metres, line by line. */
    @Synchronized
    fun look(rgb: ByteArray): FloatArray {
        require(rgb.size == 3 * PLANE) { "a picture of ${rgb.size} bytes" }
        for (i in 0 until PLANE) for (c in 0 until 3) {
            numbers[c * PLANE + i] = ((rgb[3 * i + c].toInt() and 255) / 255f - MEAN[c]) / SPREAD[c]
        }
        input.rewind()
        input.put(numbers)
        input.rewind()
        OnnxTensor.createTensor(env, input, longArrayOf(1, 3, HEIGHT.toLong(), WIDTH.toLong())).use { picture ->
            session.run(mapOf(session.inputNames.first() to picture)).use { result ->
                val metres = (result[0] as OnnxTensor).floatBuffer
                return FloatArray(metres.remaining()).also { metres.get(it) }
            }
        }
    }

    @Synchronized
    override fun close() = session.close()

    companion object {
        const val WIDTH = 252
        const val HEIGHT = 336
        private const val PLANE = WIDTH * HEIGHT
        private val MEAN = floatArrayOf(0.485f, 0.456f, 0.406f)
        private val SPREAD = floatArrayOf(0.229f, 0.224f, 0.225f)
    }
}
