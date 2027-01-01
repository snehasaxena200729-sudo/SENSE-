package app.sense

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import com.chaquo.python.Python
import kotlin.concurrent.thread

/** "Share" a bank or payment message to SENSE: it says whether that matches the payment. */
class ShareActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val text = intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty()
        val running = SenseService.running
        if (running == null) {
            Toast.makeText(this, R.string.start_first, Toast.LENGTH_LONG).show()
        } else thread {
            val understood = Python.getInstance().getModule("phone_sense").callAttr("payment_message", text)?.toBoolean() == true
            if (!understood) running.tell(getString(R.string.not_a_payment))
        }
        finish()
    }
}
