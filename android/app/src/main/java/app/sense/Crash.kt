package app.sense

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Looper
import android.os.Process
import android.util.Log
import androidx.annotation.RequiresApi
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** What went wrong, kept on the phone, so the user can share it. */
object Crash {
    private fun file(context: Context) = File(context.filesDir, "crash.txt")
    private fun starting(context: Context) = File(context.filesDir, "starting")

    fun watch(context: Context) {
        Thread.setDefaultUncaughtExceptionHandler { thread, problem ->
            Log.e(SenseService.TAG, "crash in ${thread.name}", problem)
            write(context, "in ${thread.name}\n${Log.getStackTraceString(problem)}")
            // A helper thread that fails must not take the warnings with it: only that thread ends.
            if (thread !== Looper.getMainLooper().thread) return@setDefaultUncaughtExceptionHandler
            // While SENSE is on, GuardService speaks up and opens it again.
            if (SenseService.running == null) open(context)
            Process.killProcess(Process.myPid())
        }
    }

    fun open(context: Context) = try {
        context.startActivity(Intent(context, ReportActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
    } catch (e: Exception) {
        Log.e(SenseService.TAG, "report page", e)
        Unit
    }

    /** Runs one part of the app that SENSE can do without. */
    fun <T> safely(context: Context, what: String, part: () -> T): T? = try {
        part()
    } catch (e: Exception) {
        Log.e(SenseService.TAG, what, e)
        write(context, "$what did not work\n${Log.getStackTraceString(e)}")
        null
    }

    private fun write(context: Context, words: String) {
        try {
            val time = SimpleDateFormat("d MMM HH:mm:ss", Locale.US).format(Date())
            val old = file(context).takeIf { it.exists() }?.readText().orEmpty()
            file(context).writeText("$time ${words.take(3500)}\n\n$old".take(9000))
        } catch (e: Exception) {
            Log.e(SenseService.TAG, "crash file", e)
        }
    }

    /** True when the last start ended in a crash within seconds. Marks this start until [startedWell]. */
    fun startsBadly(context: Context): Boolean = try {
        val before = starting(context).exists()
        starting(context).writeText("")
        before && (Build.VERSION.SDK_INT < 30 || lastExit(context)?.let { crashed(it) } == true)
    } catch (e: Exception) {
        false
    }

    fun startedWell(context: Context) {
        starting(context).delete()
    }

    @RequiresApi(30)
    private fun exits(context: Context): List<ApplicationExitInfo> =
        context.getSystemService(ActivityManager::class.java)!!.getHistoricalProcessExitReasons(context.packageName, 0, 20)

    @RequiresApi(30)
    private fun lastExit(context: Context) = exits(context).firstOrNull { it.processName == context.packageName }

    @RequiresApi(30)
    private fun crashed(exit: ApplicationExitInfo) = exit.reason in listOf(ApplicationExitInfo.REASON_CRASH,
        ApplicationExitInfo.REASON_CRASH_NATIVE, ApplicationExitInfo.REASON_ANR, ApplicationExitInfo.REASON_INITIALIZATION_FAILURE)

    /** Everything a developer needs, also about crashes of an older version of the app. */
    fun report(context: Context): String {
        val words = StringBuilder("SENSE ${BuildConfig.VERSION_NAME}, ${Build.MANUFACTURER} ${Build.MODEL}, " +
            "Android ${Build.VERSION.RELEASE}\n\n")
        file(context).takeIf { it.exists() }?.let { words.append(it.readText()) }
        if (Build.VERSION.SDK_INT >= 30) try {
            for (exit in exits(context).filter(::crashed).take(3)) {
                val time = SimpleDateFormat("d MMM HH:mm:ss", Locale.US).format(Date(exit.timestamp))
                words.append("$time ${exit.processName} ended, reason ${exit.reason}: ${exit.description}\n")
                val trace = exit.traceInputStream?.use { it.readBytes() } ?: continue
                // readable parts only: Android keeps crashes of native code in a binary form
                Regex("[\\x20-\\x7e]{5,}").findAll(String(trace, Charsets.ISO_8859_1)).map { it.value }
                    .joinToString("\n").let { words.append(it.take(5000)).append("\n\n") }
            }
        } catch (e: Exception) {
            words.append("no exit reasons: $e")
        }
        return words.toString()
    }
}
