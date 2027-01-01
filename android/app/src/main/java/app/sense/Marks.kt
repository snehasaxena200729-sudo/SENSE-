package app.sense

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View
import org.json.JSONObject

/** SENSE's boxes and names, drawn over the camera picture. The picture itself never waits for them. */
class Marks(context: Context) : View(context) {
    private val density = resources.displayMetrics.density
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 2 * density }
    private val words = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textSize = 14 * density
        isFakeBoldText = true
        setShadowLayer(3 * density, 0f, 0f, Color.BLACK)
    }
    @Volatile private var drawing: JSONObject? = null

    init {
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    fun show(json: String) {
        drawing = JSONObject(json)
        postInvalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val now = drawing ?: return
        val wide = now.getInt("width")
        val high = now.getInt("height")
        val scale = minOf(width / wide.toFloat(), height / high.toFloat())             // as PreviewView's FIT_CENTER
        val left = (width - wide * scale) / 2
        val top = (height - high * scale) / 2
        fun x(v: Int) = left + v * scale
        fun y(v: Int) = top + v * scale
        val marks = now.getJSONArray("marks")
        for (i in 0 until marks.length()) {
            val m = marks.getJSONArray(i)
            if (m.length() == 5) {
                line.color = Color.parseColor(m.getString(4))
                canvas.drawRect(x(m.getInt(0)), y(m.getInt(1)), x(m.getInt(2)), y(m.getInt(3)), line)
            } else {
                words.color = Color.parseColor(m.getString(3))
                canvas.drawText(m.getString(2), x(m.getInt(0)), y(m.getInt(1)), words)
            }
        }
    }
}
