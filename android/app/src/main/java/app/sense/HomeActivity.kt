package app.sense

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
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
import app.sense.Look.button
import app.sense.Look.dp
import app.sense.Look.fit
import app.sense.Look.words
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlin.concurrent.thread

/** The first screen: one big SENSE button for the blind user, a small one for the guardian. */
class HomeActivity : AppCompatActivity() {
    private val main = Handler(Looper.getMainLooper())
    private val begin = Runnable { openSense() }
    private var voice: Voice? = null
    private lateinit var note: TextView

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
        val circle = Button(this).apply {
            text = getString(R.string.app_name)
            textSize = 44f
            typeface = android.graphics.Typeface.create(android.graphics.Typeface.SERIF, android.graphics.Typeface.BOLD)
            setTextColor(Look.INK)
            stateListAnimator = null
            contentDescription = getString(R.string.open_sense)
            val size = minOf(resources.displayMetrics.widthPixels, resources.displayMetrics.heightPixels) * 3 / 4
            layoutParams = FrameLayout.LayoutParams(size, size, Gravity.CENTER)
            background = RippleDrawable(ColorStateList.valueOf(Look.CREAM),
                Look.shape(Look.MARIGOLD, size / 2f, Look.BROWN, dp(4)), null)
            setOnClickListener { openSense() }
        }
        note = words("SENSE ${BuildConfig.VERSION_NAME}\n${getString(R.string.starts_itself)}", 17f, Look.SOFT).apply {
            gravity = Gravity.CENTER
            setPadding(dp(24), dp(20), dp(24), dp(8))
        }
        val guardian = button(getString(R.string.guardian)) { leave(GuardianActivity::class.java) }
        val check = button(getString(R.string.phone_check)) { leave(CheckActivity::class.java) }
        val small = LinearLayout(this).apply {
            gravity = Gravity.CENTER
            setPadding(dp(12), 0, dp(12), dp(20))
            addView(guardian, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).apply { marginEnd = dp(10) })
            addView(check, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
        }
        val screen = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Look.PAPER)
            addView(note, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            addView(FrameLayout(context).apply { addView(circle) }, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(small, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        }
        fit(screen)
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

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.getBooleanExtra(AT_ONCE, false)) openSense()
    }

    private fun has(permission: String) =
        ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED

    private fun leave(to: Class<*>) {
        main.removeCallbacks(begin)
        voice?.hush()
        note.text = getString(R.string.tap_to_start)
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
    }
}
