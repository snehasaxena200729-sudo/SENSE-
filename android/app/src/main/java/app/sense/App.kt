package app.sense

import android.app.Application
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        // The small ":guard" process only watches the main one. It needs no Python.
        if (getProcessName() == packageName && !Python.isStarted()) Python.start(AndroidPlatform(this))
    }
}
