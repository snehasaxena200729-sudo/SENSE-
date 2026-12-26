package app.sense

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import androidx.activity.addCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import app.sense.Look.dp
import app.sense.Look.fit
import app.sense.Look.words
import com.chaquo.python.Python
import kotlin.concurrent.thread

/** The guardian's dashboard: the same pages as on the computer, served by SENSE inside this phone. */
class GuardianActivity : AppCompatActivity() {
    lateinit var page: WebView
        private set
    private lateinit var note: TextView
    private var files: ValueCallback<Array<Uri>>? = null
    private val pick = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        files?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result.resultCode, result.data))
        files = null
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        page = WebView(this).apply {
            setBackgroundColor(Look.PAPER)
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false        // the SOS alarm
            settings.allowFileAccess = false
        }
        note = words(getString(R.string.opening_guardian), 20f, Look.SOFT).apply { setPadding(dp(24), dp(24), dp(24), 0) }
        fit(FrameLayout(this).apply {
            setBackgroundColor(Look.PAPER)
            addView(page, MATCH_PARENT, MATCH_PARENT)
            addView(note)
        })
        onBackPressedDispatcher.addCallback(this) { if (page.canGoBack()) page.goBack() else finish() }
        thread {
            try {
                val address = Python.getInstance().getModule("phone_sense")
                    .callAttr("start_guardian", Files.folder(this).path).toString()
                runOnUiThread { show(address) }
            } catch (e: Throwable) {
                android.util.Log.e(SenseService.TAG, "guardian", e)
                runOnUiThread { note.text = getString(R.string.guardian_failed, e.message) }
            }
        }
    }

    private fun show(address: String) {
        if (isDestroyed) return
        page.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView, url: String) {
                note.visibility = android.view.View.GONE
            }

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (request.url.toString().startsWith(address)) return false
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, request.url))       // a map, a phone number
                } catch (e: ActivityNotFoundException) {
                    android.util.Log.w(SenseService.TAG, "no app for ${request.url.scheme}")
                }
                return true
            }
        }
        page.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(view: WebView, done: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                files?.onReceiveValue(null)
                files = done
                return try {
                    pick.launch(params.createIntent())
                    true
                } catch (e: ActivityNotFoundException) {
                    files = null
                    false
                }
            }
        }
        page.loadUrl(address)
    }

    override fun onDestroy() {
        page.destroy()
        super.onDestroy()
    }
}
