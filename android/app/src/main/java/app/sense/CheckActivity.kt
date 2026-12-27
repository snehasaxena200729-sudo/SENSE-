package app.sense

import android.app.ActivityManager
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Process
import android.util.Log
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import app.sense.Look.button
import app.sense.Look.dp
import app.sense.Look.fit
import app.sense.Look.words
import com.chaquo.python.Python
import java.util.Locale
import kotlin.concurrent.thread
import kotlin.math.abs

/** For a helper who can see: is this phone fast enough, and does it have the voices SENSE needs?
 *  A process of its own: its tests change SENSE's settings and database connection, which must not touch a SENSE that starts. */
class CheckActivity : AppCompatActivity() {
    private lateinit var result: TextView
    private lateinit var share: View
    private lateinit var start: View
    private var voice: Voice? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        voice = Voice(this)
        result = words("", 16f).apply { setTextIsSelectable(true) }
        start = button(getString(R.string.check)) { check() }
        share = button(getString(R.string.share)) { share() }.apply { visibility = View.GONE }
        val list = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(20), dp(20), dp(20))
            fun add(v: View) = addView(v, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { bottomMargin = dp(14) })
            add(words(getString(R.string.phone_check), 30f, serif = true))
            add(start)
            add(button(getString(R.string.voices)) {
                try {
                    startActivity(Intent("com.android.settings.TTS_SETTINGS"))
                } catch (e: Exception) {
                    result.setText(R.string.voices_by_hand)
                }
            })
            add(share)
            add(result)
        }
        fit(ScrollView(this).apply { setBackgroundColor(Look.PAPER); addView(list) })
    }

    private fun check() {
        if (senseRuns()) return result.setText(R.string.stop_first)
        start.isEnabled = false
        share.visibility = View.GONE
        thread {
            val report = StringBuilder("SENSE ${BuildConfig.VERSION_NAME}\n${Build.MANUFACTURER} ${Build.MODEL}, " +
                "Android ${Build.VERSION.RELEASE}, ${Build.SUPPORTED_ABIS.first()}\n")
            fun step(now: String, line: () -> String) {
                runOnUiThread { result.text = "$report\n${getString(R.string.wait)} $now" }
                report.append(try { line() } catch (e: Throwable) { Log.e(SenseService.TAG, now, e); "$now FAILED: $e" }).append('\n')
            }
            step("models") { Files.unpack(this); "Models ready" }
            for ((label, xnnpack) in listOf("Finding objects" to false, "Finding objects, second way" to true)) step(label) {
                Finder(Files.names(this, "coco.txt"), { Finder.onnx(this, "yolov8s.onnx", xnnpack) }).use {
                    String.format(Locale.US, "%s: %.0f ms a picture", label, it.speed(20))
                }
            }
            step("graphics chip") {
                TrialService.start(this)
                for (i in 0 until 60) if (TrialService.result(this)?.let { it != "trying" } == true) break else Thread.sleep(1000)
                "Graphics chip: ${TrialService.result(this)}"
            }
            step("voices") {
                val v = voice!!
                "Voice: " + if (!v.waitUntilReady()) "NONE" else listOf("en" to "English", "hi" to "Hindi")
                    .joinToString { (code, name) -> "$name ${if (v.has(code)) "yes" else "NO"}" }
            }
            step("speech") {
                "Understanding a question: " + listOf("en" to "English", "hi" to "Hindi").joinToString { (code, name) ->
                    if (!SpeechFiles.ready(this, code)) "$name is still loading, ${SpeechFiles.percent(this, code)}%"
                    else Speech(this).use { "$name ${it.speed(code)} ms" }
                }
            }
            step("microphone") {
                val second = ShortArray(Speech.RATE)
                var got = 0
                Speech.Microphone().use { while (got < second.size) { val n = it.read(second); if (n <= 0) break; got += n } }
                "Microphone: loudest sound ${second.maxOf { abs(it.toInt()) }} of 32767"
            }
            step("SENSE's own checks") {
                Python.getInstance().getModule("sense_phone").callAttr("check").toString()
            }
            report.append(Crash.report(this)).append("Finished.\n")
            runOnUiThread {
                result.text = report
                start.isEnabled = true
                share.visibility = View.VISIBLE
            }
        }
    }

    /** [SenseService.running] is only known in SENSE's own process. */
    @Suppress("DEPRECATION")
    private fun senseRuns() = getSystemService(ActivityManager::class.java)!!.getRunningServices(100)
        .any { it.service.className == SenseService::class.java.name }

    private fun share() = startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain")
        .putExtra(Intent.EXTRA_TEXT, result.text.toString()), getString(R.string.share)))

    override fun onDestroy() {
        voice?.close()
        super.onDestroy()
        if (isFinishing) Process.killProcess(Process.myPid())       // the rest of the check would only slow SENSE down
    }
}
