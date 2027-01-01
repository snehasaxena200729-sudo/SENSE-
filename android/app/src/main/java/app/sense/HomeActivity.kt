package app.sense

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.res.ResourcesCompat
import app.sense.Look.button
import app.sense.Look.dp
import app.sense.Look.fit
import app.sense.Look.words
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlin.concurrent.thread

/** The first screen: a golden eye as one big button for the blind user, a small one for the guardian. */
class HomeActivity : AppCompatActivity() {
    private val main = Handler(Looper.getMainLooper())
    private val begin = Runnable { openSense() }
    private var voice: Voice? = null
    private lateinit var note: TextView
    private var eye: EyeView? = null

    private val needed = listOfNotNull(Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO,
        if (Build.VERSION.SDK_INT >= 29) Manifest.permission.ACTIVITY_RECOGNITION else null)
    private var refused = false

    private val ask = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        refused = !has(Manifest.permission.CAMERA)
        if (refused) problem() else openSense()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (App.broken) {
            if (intent.getBooleanExtra(TRY_AGAIN, false)) {
                App.broken = false
                if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
            } else {
                Crash.open(this)
                return finish()
            }
        }
        val title = opening(getString(R.string.app_name), 68f, CREAM, R.font.opening_title).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_DIP, 68f)        // a picture more than a text: always one line
            letterSpacing = 0.12f
            // before Android 15 the last letter's space pushes the name to the left
            setPadding(if (Build.VERSION.SDK_INT < 35) dp(8) else 0, dp(28), 0, 0)
        }
        eye = EyeView(this)
        val touch = Button(this).apply {
            contentDescription = getString(R.string.open_sense)
            stateListAnimator = null
            background = RippleDrawable(ColorStateList(arrayOf(intArrayOf(android.R.attr.state_pressed), intArrayOf()),
                intArrayOf(GLOW, Color.TRANSPARENT)), null, Look.shape(Look.PAPER, 9999f))   // no disc behind the eye at rest
            setOnClickListener { openSense() }
        }
        val middle = Square(this).apply {
            addView(eye, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            addView(touch, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
        }
        val lead = opening(getString(R.string.tap_to_start), 27f, CREAM, R.font.opening_words)
        note = opening(getString(R.string.starts_itself), 17f, SAND, R.font.opening_words).apply {
            setPadding(dp(24), dp(6), dp(24), dp(24))
            minLines = 2                         // so that nothing moves when the words change
        }
        val small = LinearLayout(this).apply {
            isBaselineAligned = false            // the buttons stand on one line, not their words of different size
            setPadding(dp(20), 0, dp(20), 0)
            addView(choice(R.string.guardian, GuardianActivity::class.java),
                LinearLayout.LayoutParams(0, dp(56), 1f).apply { marginEnd = dp(12) })
            addView(choice(R.string.phone_check, CheckActivity::class.java), LinearLayout.LayoutParams(0, dp(56), 1f))
        }
        val version = opening("SENSE ${BuildConfig.VERSION_NAME}", 13f, SAND, R.font.opening_words).apply {
            setPadding(0, dp(10), 0, dp(10))
        }
        val screen = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable().apply {
                gradientType = GradientDrawable.RADIAL_GRADIENT
                colors = intArrayOf(EMBER, NIGHT)
                setGradientCenter(0.5f, 0.42f)
                gradientRadius = resources.displayMetrics.heightPixels * 0.55f
            }
            addView(title, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            addView(middle, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(lead, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            addView(note, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            addView(small, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            addView(version, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        }
        fit(screen, darkIcons = false)
        SpeechFiles.fetch(this)
        when {
            SenseService.running != null || intent.getBooleanExtra(AT_ONCE, false) -> openSense()
            savedInstanceState == null -> {
                voice = Crash.safely(this, "voice") { Voice(this) }
                thread { voice?.let { if (it.waitUntilReady()) it.say(getString(R.string.welcome), "en", 1.0) } }
                main.postDelayed(begin, WAIT_MS)
            }
        }
    }

    private fun opening(text: String, size: Float, colour: Int, font: Int) = words(text, size, colour).apply {
        typeface = ResourcesCompat.getFont(context, font)
        gravity = Gravity.CENTER
    }

    private fun choice(name: Int, to: Class<*>) = button(getString(name)) { leave(to) }.apply {
        typeface = ResourcesCompat.getFont(context, R.font.opening_words)
        setTextColor(CREAM)
        setPadding(dp(10), 0, dp(10), 0)
        maxLines = 1
        setAutoSizeTextTypeUniformWithConfiguration(12, 18, 1, TypedValue.COMPLEX_UNIT_SP)   // one line, also with large letters
        background = RippleDrawable(ColorStateList.valueOf(GLOW), Look.shape(BUTTON, dp(28).toFloat(), LINE, dp(1)), null)
    }

    /** As large as fits, and as wide as high, in the middle of its place. */
    private class Square(context: Context) : FrameLayout(context) {
        override fun onMeasure(width: Int, height: Int) {
            super.onMeasure(width, height)
            val side = MeasureSpec.makeMeasureSpec(minOf(measuredWidth, measuredHeight), MeasureSpec.EXACTLY)
            for (i in 0 until childCount) getChildAt(i).measure(side, side)
        }

        override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
            for (i in 0 until childCount) getChildAt(i).let {
                val x = (right - left - it.measuredWidth) / 2
                val y = (bottom - top - it.measuredHeight) / 2
                it.layout(x, y, x + it.measuredWidth, y + it.measuredHeight)
            }
        }
    }

    override fun onStart() {
        super.onStart()
        eye?.wake()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.getBooleanExtra(AT_ONCE, false)) openSense()
    }

    private fun has(permission: String) =
        ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED

    private fun leave(to: Class<*>) {
        main.removeCallbacks(begin)
        voice?.hush()
        note.text = ""                           // it no longer starts by itself
        startActivity(Intent(this, to))
    }

    private fun openSense() {
        main.removeCallbacks(begin)
        if (has(Manifest.permission.CAMERA)) {
            voice?.hush()
            SenseService.start(this)
            return leave(SenseActivity::class.java)
        }
        if (refused) {                       // Android does not ask a second time: open the app's settings
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
            refused = false
            return
        }
        voice?.hush()
        voice?.say(getString(R.string.asks_permission), "en", 1.0)
        ask.launch(needed.toTypedArray())
    }

    private fun problem() {
        note.text = getString(R.string.needs_camera)
        voice?.say(getString(R.string.needs_camera), "en", 1.0)
    }

    override fun onStop() {
        super.onStop()
        eye?.rest()
        main.removeCallbacks(begin)
    }

    override fun onDestroy() {
        voice?.close()
        super.onDestroy()
    }

    companion object {
        const val AT_ONCE = "at once"
        const val TRY_AGAIN = "try again"
        const val WAIT_MS = 7000L

        // the colours around the golden eye
        private val NIGHT = Color.parseColor("#140a07")
        private val EMBER = Color.parseColor("#4a1c0e")
        private val BUTTON = Color.parseColor("#24120c")
        private val LINE = Color.parseColor("#a06f4c")
        private val CREAM = Color.parseColor("#fdf3df")
        private val SAND = Color.parseColor("#ecc9a2")
        private val GLOW = Color.parseColor("#66f3bd55")
    }
}
