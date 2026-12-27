package app.sense

import android.content.Intent
import android.os.Bundle
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity
import app.sense.Look.button
import app.sense.Look.dp
import app.sense.Look.fit
import app.sense.Look.words

/** Opens when SENSE closed by itself: says why, and lets the user share it. Has a process of its own. */
class ReportActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val report = Crash.report(this)
        val list = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(24), dp(20), dp(20))
            for (v in listOf(
                words(getString(R.string.report_title), 28f, serif = true),
                words(getString(R.string.report_words), 18f, Look.SOFT),
                button(getString(R.string.report_share)) {
                    startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain")
                        .putExtra(Intent.EXTRA_TEXT, report), getString(R.string.report_share)))
                },
                button(getString(R.string.open_sense)) {
                    Crash.startedWell(this@ReportActivity)          // give it a fair new start
                    startActivity(Intent(this@ReportActivity, HomeActivity::class.java)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra(HomeActivity.TRY_AGAIN, true))
                    finish()
                },
                words(report, 13f).apply { setTextIsSelectable(true) })) {
                addView(v, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { bottomMargin = dp(16) })
            }
        }
        fit(ScrollView(this).apply { setBackgroundColor(Look.PAPER); addView(list) })
        android.util.Log.i(SenseService.TAG, "report page open")
    }
}
