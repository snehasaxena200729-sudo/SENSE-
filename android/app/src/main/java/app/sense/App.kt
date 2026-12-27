package app.sense

import android.app.Application
import android.os.Handler
import android.os.Looper
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        // The small processes (":guard", ":trial", ":report") need no Python.
        if (getProcessName() == "$packageName:check") {
            Crash.watch(this)
            Python.start(AndroidPlatform(this))
        }
        if (getProcessName() != packageName) return
        Crash.watch(this)
        broken = Crash.startsBadly(this)
        if (broken) return
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        Handler(Looper.getMainLooper()).postDelayed({ Crash.startedWell(this) }, 10_000)
    }

    companion object {
        /** SENSE crashed while opening, last time. Then only the page with the reason opens. */
        var broken = false
    }
}
