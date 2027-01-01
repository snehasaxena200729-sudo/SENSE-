package app.sense

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.GestureDetector
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.TextView
import androidx.activity.addCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.view.PreviewView
import app.sense.Look.dp
import app.sense.Look.fit
import app.sense.Look.words

/** The whole screen is the button: double tap to speak, press and hold for the other language. */
class SenseActivity : AppCompatActivity(), SenseScreen {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var view: PreviewView
    private lateinit var marks: Marks
    private lateinit var said: TextView
    private lateinit var speed: TextView
    private var volumeAt = 0L
    private var backAt = 0L
    private var tappedAt = 0L
    @Volatile override var watching = false
        private set
    private val rest = Runnable { dim(true) }

    @SuppressLint("ClickableViewAccessibility")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        if (android.os.Build.VERSION.SDK_INT >= 27) setShowWhenLocked(true)
        view = PreviewView(this).apply { scaleType = PreviewView.ScaleType.FIT_CENTER }
        marks = Marks(this)
        said = words(getString(R.string.starting), 24f, Look.INK).apply {
            background = Look.shape(Look.CREAM, dp(20).toFloat())
            setPadding(dp(20), dp(16), dp(20), dp(16))
            maxLines = 8
        }
        speed = words("", 14f, Look.CREAM).apply { setPadding(dp(16), dp(8), dp(16), dp(8)) }
        val touch = FrameLayout(this).apply {
            setBackgroundColor(Look.BROWN)
            contentDescription = getString(R.string.sense_screen)
            addView(view, MATCH_PARENT, MATCH_PARENT)
            addView(marks, MATCH_PARENT, MATCH_PARENT)
            addView(said, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT, Gravity.BOTTOM).apply {
                setMargins(dp(12), dp(12), dp(12), dp(12))
            })
            addView(speed)
            speed.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            view.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            said.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO        // SENSE says it itself
        }
        val gestures = GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onDown(e: MotionEvent) = true
            override fun onSingleTapUp(e: MotionEvent): Boolean { tap(e.eventTime); return true }
            override fun onLongPress(e: MotionEvent) { service?.hold() }
        })
        gestures.setOnDoubleTapListener(null)              // see tap()
        touch.setOnTouchListener { _, e -> gestures.onTouchEvent(e); true }
        // With the phone's screen reader (TalkBack) on, the same two gestures arrive as these:
        touch.setOnClickListener { service?.doubleTap() }
        touch.setOnLongClickListener { service?.hold(); true }
        fit(touch, darkIcons = false)
        onBackPressedDispatcher.addCallback(this) { back() }
        SenseService.screen = this
    }

    /** Android's own double tap must be quick and in one place. Someone who can't see the screen gets more room. */
    private fun tap(at: Long) {
        if (at - tappedAt < 700) {
            tappedAt = 0
            service?.doubleTap()
        } else {
            tappedAt = at
        }
    }

    private val service get() = SenseService.running

    override fun onStart() {
        super.onStart()
        dim(false)
        SenseService.showOn(view.surfaceProvider)
    }

    override fun onStop() {
        super.onStop()
        SenseService.showOn(null)
        watching = false
        main.removeCallbacks(rest)
    }

    override fun onDestroy() {
        if (SenseService.screen === this) SenseService.screen = null
        super.onDestroy()
    }

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (e.actionMasked == MotionEvent.ACTION_DOWN) dim(false)
        return super.dispatchTouchEvent(e)
    }

    /** The user does not need the light. The screen stays on for the double tap, but dark, to save the battery. */
    private fun dim(on: Boolean) {
        watching = !on
        window.attributes = window.attributes.apply {
            screenBrightness = if (on) 0.01f else WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
        }
        main.removeCallbacks(rest)
        if (!on) main.postDelayed(rest, 60_000)
    }

    /** Two quick presses of a volume key do the same as a double tap. */
    override fun onKeyDown(code: Int, event: KeyEvent): Boolean {
        if ((code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) && event.repeatCount == 0) {
            val now = SystemClock.elapsedRealtime()
            if (now - volumeAt < 450) {
                volumeAt = 0
                service?.doubleTap()
                return true
            }
            volumeAt = now
        }
        return super.onKeyDown(code, event)
    }

    private fun back() {
        val now = SystemClock.elapsedRealtime()
        if (now - backAt < 5000 || service == null) {
            service?.finish()
            finish()
        } else {
            backAt = now
            service?.tell(getString(R.string.back_again))
        }
    }

    override fun words(text: String) = runOnUiThread { said.text = text }

    /** For a helper who can see: is this phone quick enough? */
    fun speed(pictures: Double) = runOnUiThread { speed.text = getString(R.string.speed, pictures) }

    override fun marks(drawing: String) = marks.show(drawing)

    /** Opens the user's own payment app with the scanned code. The PIN is typed only there. */
    fun open(uri: String): Boolean = try {
        val address = Uri.parse(uri)
        if (address.scheme == "upi") startActivity(Intent(Intent.ACTION_VIEW, address))
        address.scheme == "upi"
    } catch (e: ActivityNotFoundException) {
        false
    }

    fun ended() = runOnUiThread { finish() }
}
