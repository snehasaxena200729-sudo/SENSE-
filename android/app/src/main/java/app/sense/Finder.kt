package app.sense

import android.content.Context
import android.util.Log
import java.nio.ByteBuffer

/** An object model with its picture work. SENSE's camera pictures are 3:4, so the model gets exactly that shape. */
class Finder(names: List<String>, private val careful: () -> Engine, private var fast: Engine? = null) : AutoCloseable {
    private var engine: Engine = fast ?: careful()
    private val yolo = Yolo(names, WIDTH, HEIGHT)

    /** Objects in an upright picture. */
    @Synchronized
    fun look(rgba: ByteArray, width: Int, height: Int, minScore: Float): List<Detection> {
        if (width == WIDTH && height == HEIGHT) yolo.prepared(rgba)
        else yolo.prepare(ByteBuffer.wrap(rgba), width, height, width * 4, 0)
        return try {
            engine.run(yolo.input) { yolo.read(it, minScore) }
        } catch (e: Exception) {
            if (fast == null) throw e
            Log.e(SenseService.TAG, "the graphics chip failed, going on with the processor", e)
            fast = null
            engine = careful()
            engine.run(yolo.input) { yolo.read(it, minScore) }
        }
    }

    /** x1, y1, x2, y2, score, class number for every object. */
    fun find(rgba: ByteArray, width: Int, height: Int, minScore: Float): FloatArray {
        val found = look(rgba, width, height, minScore)
        val out = FloatArray(found.size * 6)
        found.forEachIndexed { i, d ->
            out[6 * i] = d.x1; out[6 * i + 1] = d.y1; out[6 * i + 2] = d.x2; out[6 * i + 3] = d.y2
            out[6 * i + 4] = d.score; out[6 * i + 5] = d.cls.toFloat()
        }
        return out
    }

    /** Changes to the graphics chip between two pictures. */
    @Synchronized
    fun speedUp(engine: Engine) {
        if (closed) return engine.close()           // SENSE was turned off while the graphics chip was starting
        this.engine.close()
        this.engine = engine
        fast = engine
    }

    /** Back to the processor. */
    @Synchronized
    fun slowDown() {
        if (closed || fast == null) return
        val processor = careful()
        engine.close()
        engine = processor
        fast = null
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

    @Synchronized
    override fun close() {
        if (closed) return
        closed = true
        engine.close()
    }

    private var closed = false

    companion object {
        const val WIDTH = 480
        const val HEIGHT = 640

        fun onnx(context: Context, model: String, xnnpack: Boolean): Engine =
            OnnxEngine(Files.model(context, model), WIDTH, HEIGHT, xnnpack)

        fun graphics(context: Context): Engine =
            LiteEngine(Files.model(context, "yolov8s.tflite"), WIDTH, HEIGHT, gpu = true, context.codeCacheDir.path)

        /** Two ways to calculate the same on the processor: is XNNPACK the faster one here? Measured once per app version. */
        fun xnnpack(context: Context): Boolean {
            val saved = context.getSharedPreferences("phone", Context.MODE_PRIVATE)
            val key = "xnnpack-${BuildConfig.VERSION_CODE}"
            if (!saved.contains(key)) {
                val names = Files.names(context, "coco.txt")
                val (normal, other) = listOf(false, true).map { x ->
                    try {
                        Finder(names, { onnx(context, "yolov8s.onnx", x) }).use { it.speed(5) }
                    } catch (e: Exception) {
                        Double.MAX_VALUE
                    }
                }
                Log.i(SenseService.TAG, "one picture: normal $normal ms, XNNPACK $other ms")
                saved.edit().putBoolean(key, other < normal).apply()
            }
            return saved.getBoolean(key, false)
        }
    }
}
