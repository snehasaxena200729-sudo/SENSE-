package app.sense.phonetest

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View
import kotlin.math.max

/** Draws the found objects over the camera picture (which fills the view, cropped at the edges). */
class BoxesView(context: Context) : View(context) {
    private var boxes = emptyList<Detection>()
    private var pictureW = 1
    private var pictureH = 1
    private val density = resources.displayMetrics.density
    private val line = Paint().apply { style = Paint.Style.STROKE; strokeWidth = 3 * density; color = Color.YELLOW }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK; textSize = 16 * density }
    private val back = Paint().apply { color = Color.YELLOW }

    init { importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO }

    fun show(found: List<Detection>, w: Int, h: Int) {
        boxes = found; pictureW = w; pictureH = h
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val s = max(width / pictureW.toFloat(), height / pictureH.toFloat())
        val dx = (width - pictureW * s) / 2
        val dy = (height - pictureH * s) / 2
        for (b in boxes) {
            canvas.drawRect(b.x1 * s + dx, b.y1 * s + dy, b.x2 * s + dx, b.y2 * s + dy, line)
            val label = "${b.name} ${(b.score * 100).toInt()}%"
            val x = max(0f, b.x1 * s + dx)
            val y = max(text.textSize * 1.3f, b.y1 * s + dy)
            canvas.drawRect(x, y - text.textSize * 1.2f, x + text.measureText(label) + 8 * density, y, back)
            canvas.drawText(label, x + 4 * density, y - text.textSize * 0.25f, text)
        }
    }
}
