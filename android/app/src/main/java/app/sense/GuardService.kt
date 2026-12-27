package app.sense

import android.app.Service
import android.content.Intent
import android.os.Handler
import android.os.IBinder
import android.os.Binder
import android.os.Looper
import android.os.SystemClock
import android.util.Log

/**
 * Runs in a small process of its own. If the app ends by a crash, a blind user would only notice
 * that it is silent. This says it aloud and opens SENSE again.
 */
class GuardService : Service() {
    private val main = Handler(Looper.getMainLooper())
    private var voice: Voice? = null
    private var life: IBinder? = null
    private var lastCrash = -120_000L
    private val ended = IBinder.DeathRecipient { main.post(::crashed) }

    override fun onBind(intent: Intent): IBinder {
        voice = voice ?: Voice(this)
        return Binder()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == BYE) {                    // SENSE was stopped by the user
            life?.unlinkToDeath(ended, 0)
            life = null
            stopSelf()
        } else {
            life = intent?.extras?.getBinder(LIFE)?.also { it.linkToDeath(ended, 0) }
        }
        return START_NOT_STICKY
    }

    private fun crashed() {
        if (life == null) return
        life = null
        Log.e(SenseService.TAG, "SENSE ended by itself")
        PhoneBridge.buzz(this, longArrayOf(0, 600, 200, 600, 200, 600))
        val now = SystemClock.elapsedRealtime()
        if (now - lastCrash < 120_000) {                // twice: opening it again does not help
            voice?.say(getString(R.string.crashed_twice), "en", 1.0)
            return Crash.open(this)
        }
        lastCrash = now
        voice?.say(getString(R.string.crashed), "en", 1.0)
        try {
            startActivity(Intent(this, HomeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra(HomeActivity.AT_ONCE, true))
        } catch (e: Exception) {
            Log.e(SenseService.TAG, "open again", e)
        }
    }

    override fun onDestroy() {
        voice?.close()
        super.onDestroy()
    }

    companion object {
        const val LIFE = "life"
        const val BYE = "app.sense.BYE"
    }
}
