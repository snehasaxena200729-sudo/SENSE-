package app.sense.phonetest

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import kotlin.math.max
import kotlin.math.min

/** One found object, in pixels of the upright picture. */
data class Detection(val name: String, val score: Float, val x1: Float, val y1: Float, val x2: Float, val y2: Float)

/**
 * The picture work around a YOLOv8 model. Tested
 * against the results of the original PyTorch model (PhoneTest).
 */
class Yolo(private val names: List<String>, val size: Int) {

    private val plane = size * size
    val input: FloatBuffer =
        ByteBuffer.allocateDirect(3 * plane * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
    private val pixels = FloatArray(3 * plane)

    /** Size of the upright picture last given to [prepare]. */
    var width = 0
        private set
    var height = 0
        private set
    private var scale = 1f
    private var padX = 0
    private var padY = 0

    /**
     * Turns the camera picture upright, fits it into a square with grey bars, and writes it in the
     * order the model wants (all red, all green, all blue).
     * [rgba] is width x height pixels of 4 bytes, with [rowStride] bytes per line.
     */
    fun prepare(rgba: ByteBuffer, w: Int, h: Int, rowStride: Int, rotation: Int) {
        val turned = rotation == 90 || rotation == 270
        width = if (turned) h else w
        height = if (turned) w else h
        scale = min(size / width.toFloat(), size / height.toFloat())
        val newW = Math.round(width * scale)
        val newH = Math.round(height * scale)
        padX = Math.round((size - newW) / 2f - 0.1f)
        padY = Math.round((size - newH) / 2f - 0.1f)
        pixels.fill(114f / 255f)

        // where one step right / down in the upright picture lands in the camera's bytes
        val origin: Int
        val stepX: Int
        val stepY: Int
        when (rotation) {
            90 -> { origin = (h - 1) * rowStride; stepX = -rowStride; stepY = 4 }
            180 -> { origin = (h - 1) * rowStride + (w - 1) * 4; stepX = -4; stepY = -rowStride }
            270 -> { origin = (w - 1) * 4; stepX = rowStride; stepY = -4 }
            else -> { origin = 0; stepX = 4; stepY = rowStride }
        }
        val exact = newW == width && newH == height
        val x0 = IntArray(newW)
        val x1 = IntArray(newW)
        val fx = FloatArray(newW)
        for (x in 0 until newW) {
            val s = ((x + 0.5f) * width / newW - 0.5f).coerceIn(0f, (width - 1).toFloat())
            x0[x] = s.toInt()
            x1[x] = min(x0[x] + 1, width - 1)
            fx[x] = s - x0[x]
        }
        for (y in 0 until newH) {
            val s = ((y + 0.5f) * height / newH - 0.5f).coerceIn(0f, (height - 1).toFloat())
            val yTop = s.toInt()
            val yLow = min(yTop + 1, height - 1)
            val fy = s - yTop
            val out = (y + padY) * size + padX
            val rowTop = origin + yTop * stepY
            val rowLow = origin + yLow * stepY
            for (x in 0 until newW) {
                val a = rowTop + x0[x] * stepX
                for (c in 0 until 3) {
                    val v = if (exact) {
                        (rgba.get(a + c).toInt() and 255).toFloat()
                    } else {
                        val b = rowTop + x1[x] * stepX
                        val d = rowLow + x0[x] * stepX
                        val e = rowLow + x1[x] * stepX
                        val top = (rgba.get(a + c).toInt() and 255) * (1 - fx[x]) + (rgba.get(b + c).toInt() and 255) * fx[x]
                        val low = (rgba.get(d + c).toInt() and 255) * (1 - fx[x]) + (rgba.get(e + c).toInt() and 255) * fx[x]
                        top * (1 - fy) + low * fy
                    }
                    pixels[c * plane + out + x] = v / 255f
                }
            }
        }
        input.rewind()
        input.put(pixels)
        input.rewind()
    }

    /**
     * Model output (1 x (4 + classes) x boxes) to objects, best first. Same limits as Ultralytics.
     * [boxScale]: see [Engine.boxScale].
     */
    fun read(output: FloatBuffer, boxScale: Float, minScore: Float = 0.45f, maxOverlap: Float = 0.7f): List<Detection> {
        val classes = names.size
        val boxes = output.remaining() / (4 + classes)
        val out = FloatArray(output.remaining())
        output.get(out)
        val found = ArrayList<Detection>()
        for (i in 0 until boxes) {
            var best = 0
            var score = 0f
            for (c in 0 until classes) {
                val s = out[(4 + c) * boxes + i]
                if (s > score) { score = s; best = c }
            }
            if (score <= minScore) continue
            val cx = out[i] * boxScale
            val cy = out[boxes + i] * boxScale
            val w = out[2 * boxes + i] * boxScale
            val h = out[3 * boxes + i] * boxScale
            found += Detection(names[best], score,
                ((cx - w / 2 - padX) / scale).coerceIn(0f, width.toFloat()),
                ((cy - h / 2 - padY) / scale).coerceIn(0f, height.toFloat()),
                ((cx + w / 2 - padX) / scale).coerceIn(0f, width.toFloat()),
                ((cy + h / 2 - padY) / scale).coerceIn(0f, height.toFloat()))
        }
        found.sortByDescending { it.score }
        val kept = ArrayList<Detection>()
        for (d in found) if (kept.none { it.name == d.name && overlap(it, d) > maxOverlap }) kept += d
        return kept
    }

    private fun overlap(a: Detection, b: Detection): Float {
        val w = max(0f, min(a.x2, b.x2) - max(a.x1, b.x1))
        val h = max(0f, min(a.y2, b.y2) - max(a.y1, b.y1))
        val both = w * h
        return both / ((a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - both + 1e-6f)
    }
}
