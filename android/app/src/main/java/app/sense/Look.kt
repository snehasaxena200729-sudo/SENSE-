package app.sense

import android.app.Activity
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.View
import android.widget.Button
import android.widget.TextView
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat

/** The dashboard's colours (portal/static/css), so the app and the guardian page look like one thing. */
object Look {
    val PAPER = Color.parseColor("#fdf9f1")
    val INK = Color.parseColor("#3b2a20")
    val SOFT = Color.parseColor("#66503f")
    val BROWN = Color.parseColor("#4b3226")
    val CREAM = Color.parseColor("#fbe9c6")
    val MARIGOLD = Color.parseColor("#f3bd55")
    val LINE = Color.parseColor("#a58f76")

    fun Context.dp(n: Int) = (n * resources.displayMetrics.density).toInt()

    fun shape(fill: Int, radius: Float, line: Int = 0, width: Int = 0) = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = radius
        if (width > 0) setStroke(width, line)
    }

    fun Context.words(text: String, size: Float, colour: Int = INK, serif: Boolean = false) = TextView(this).apply {
        this.text = text
        textSize = size
        setTextColor(colour)
        if (serif) typeface = Typeface.create(Typeface.SERIF, Typeface.BOLD)
    }

    fun Context.button(text: String, action: () -> Unit) = Button(this).apply {
        this.text = text
        textSize = 18f
        isAllCaps = false
        setTextColor(INK)
        stateListAnimator = null
        background = RippleDrawable(ColorStateList.valueOf(MARIGOLD), shape(PAPER, dp(28).toFloat(), LINE, dp(1)), null)
        minHeight = dp(56)
        setPadding(dp(24), 0, dp(24), 0)
        setOnClickListener { action() }
    }

    /** Keeps the content clear of the camera hole and the system bars. */
    fun Activity.fit(root: View, darkIcons: Boolean = true) {
        setContentView(root)                     // first: from Android 15 on the window has no insets before it has content
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowCompat.getInsetsController(window, root).apply {
            isAppearanceLightStatusBars = darkIcons
            isAppearanceLightNavigationBars = darkIcons
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or
                WindowInsetsCompat.Type.ime())
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        ViewCompat.requestApplyInsets(root)
    }
}
