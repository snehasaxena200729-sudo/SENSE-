package app.sense

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Finds keys, wallets, glasses and other small things. Only loaded while the user asks for one: see phone_scan.py. */
class SmallThings(model: String) : AutoCloseable {
    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession = OrtSession.SessionOptions().use { options ->
        options.setIntraOpNumThreads(2)
        env.createSession(model, options)
    }
    private val input = ByteBuffer.allocateDirect(3 * PLANE * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
    private val numbers = FloatArray(3 * PLANE)

    /** [rgb]: [SIZE] x [SIZE] pixels of 3 bytes. */
    fun look(rgb: ByteArray): FloatArray {
        require(rgb.size == 3 * PLANE) { "a picture of ${rgb.size} bytes" }
        for (i in 0 until PLANE) for (c in 0 until 3) numbers[c * PLANE + i] = (rgb[3 * i + c].toInt() and 255) / 255f
        input.rewind()
        input.put(numbers)
        input.rewind()
        OnnxTensor.createTensor(env, input, longArrayOf(1, 3, SIZE.toLong(), SIZE.toLong())).use { picture ->
            session.run(mapOf(session.inputNames.first() to picture)).use { result ->
                val found = (result[0] as OnnxTensor).floatBuffer
                return FloatArray(found.remaining()).also { found.get(it) }
            }
        }
    }

    override fun close() = session.close()

    companion object {
        const val SIZE = 640
        private const val PLANE = SIZE * SIZE
    }
}
