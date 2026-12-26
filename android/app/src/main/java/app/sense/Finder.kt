package app.sense

import android.content.Context
import java.nio.ByteBuffer

/** An object model with its picture work. SENSE's camera pictures are 3:4, so the model gets exactly that shape. */
class Finder(context: Context, model: String, private val names: List<String>, xnnpack: Boolean) : AutoCloseable {
    private val engine = Engine(Files.model(context, model), WIDTH, HEIGHT, xnnpack)
    private val yolo = Yolo(names, WIDTH, HEIGHT)

    /** x1, y1, x2, y2, score, class number for every object. [rgba] is an upright picture. */
    @Synchronized
    fun find(rgba: ByteArray, width: Int, height: Int, minScore: Float): FloatArray {
        yolo.prepare(ByteBuffer.wrap(rgba), width, height, width * 4, 0)
        val found = engine.run(yolo.input) { yolo.read(it, minScore) }
        val out = FloatArray(found.size * 6)
        found.forEachIndexed { i, d ->
            out[6 * i] = d.x1; out[6 * i + 1] = d.y1; out[6 * i + 2] = d.x2; out[6 * i + 3] = d.y2
            out[6 * i + 4] = d.score; out[6 * i + 5] = d.cls.toFloat()
        }
        return out
    }

    /** Milliseconds for one picture, the middle one of [n]. */
    @Synchronized
    fun speed(n: Int): Double {
        repeat(3) { engine.run(yolo.input) { } }
        return List(n) {
            val t = System.nanoTime()
            engine.run(yolo.input) { out -> yolo.read(out) }
            (System.nanoTime() - t) / 1e6
        }.sorted()[n / 2]
    }

    override fun close() = engine.close()

    companion object {
        const val WIDTH = 480
        const val HEIGHT = 640

        /** Two ways to calculate the same: the faster one on this phone, measured once per app version. */
        fun faster(context: Context): Boolean {
            val saved = context.getSharedPreferences("phone", Context.MODE_PRIVATE)
            val key = "xnnpack-${BuildConfig.VERSION_CODE}"
            if (!saved.contains(key)) {
                val names = Files.names(context, "coco.txt")
                val (normal, xnnpack) = listOf(false, true).map { x ->
                    try {
                        Finder(context, "yolov8s.onnx", names, x).use { it.speed(5) }
                    } catch (e: Exception) {
                        Double.MAX_VALUE
                    }
                }
                saved.edit().putBoolean(key, xnnpack < normal).apply()
            }
            return saved.getBoolean(key, false)
        }
    }
}
