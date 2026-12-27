package app.sense.installer

import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageInstaller
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.io.File
import java.io.InputStream
import java.security.MessageDigest
import java.util.zip.ZipException
import java.util.zip.ZipFile
import kotlin.concurrent.thread

/** Choose the file, zip or apk. It is checked byte by byte and then given to Android's installer. */
class MainActivity : Activity() {
    private lateinit var words: TextView
    private lateinit var choose: Button
    private lateinit var open: Button
    private val copy get() = File(cacheDir, "sense.apk")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()
        words = TextView(this).apply {
            textSize = 20f
            setTextColor(Color.rgb(59, 42, 32))
            text = getString(R.string.what)
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            setTextIsSelectable(true)
        }
        choose = Button(this).apply {
            text = getString(R.string.choose)
            textSize = 20f
            setOnClickListener { chooseFile() }
        }
        open = Button(this).apply {
            text = getString(R.string.open)
            textSize = 20f
            visibility = View.GONE
            setOnClickListener { packageManager.getLaunchIntentForPackage(SENSE)?.let(::startActivity) }
        }
        setContentView(ScrollView(this).apply {
            setBackgroundColor(Color.rgb(253, 249, 241))
            isFillViewport = true
            addView(LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(dp(24), dp(60), dp(24), dp(60))
                for (v in listOf(words, choose, open)) addView(v, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(20) })
            })
        })
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(answers, IntentFilter(ANSWER), RECEIVER_NOT_EXPORTED)
        else @Suppress("UnspecifiedRegisterReceiverFlag") registerReceiver(answers, IntentFilter(ANSWER))
    }

    private fun chooseFile() {
        if (!packageManager.canRequestPackageInstalls()) {
            say(getString(R.string.permission))
            startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.fromParts("package", packageName, null)))
            return
        }
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), 1)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        val file = data?.data ?: return
        choose.isEnabled = false
        thread {
            try {
                install(file)
            } catch (e: Exception) {
                say("This file can not be used. Please download it again.\n\nReason: ${e.message ?: e}")
            }
            runOnUiThread { choose.isEnabled = true }
        }
    }

    private fun install(chosen: Uri) {
        say("Checking the file. One moment.")
        val (bytes, sum) = unpack(chosen)
        if (sum != BuildConfig.SENSE_SHA256) error(
            if (bytes < BuildConfig.SENSE_BYTES) "only ${bytes / MB} of ${BuildConfig.SENSE_BYTES / MB} MB arrived"
            else "it is damaged, or it is not ${BuildConfig.SENSE_NAME}")
        say("The file is complete and undamaged. The phone now asks if you want to install SENSE.")
        val installer = packageManager.packageInstaller
        installer.mySessions.forEach { installer.abandonSession(it.sessionId) }
        val session = installer.createSession(PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
            .apply { setAppPackageName(SENSE); setSize(bytes) })
        installer.openSession(session).use { s ->
            s.openWrite("sense", 0, bytes).use { out -> copy.inputStream().use { it.copyTo(out, 1 shl 16) }; s.fsync(out) }
            s.commit(PendingIntent.getBroadcast(this, 1, Intent(ANSWER).setPackage(packageName), PendingIntent.FLAG_UPDATE_CURRENT or
                if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0).intentSender)
        }
        copy.delete()
    }

    /** Puts the app file in [copy]: the download is a zip with the app file in it, or the app file itself. */
    private fun unpack(chosen: Uri): Pair<Long, String> {
        val whole = File(cacheDir, "chosen")
        try {
            val direct = contentResolver.openInputStream(chosen)!!.use { save(it, whole) }
            val opened = try { ZipFile(whole) } catch (e: ZipException) {
                error("it is cut off or damaged, ${direct.first / MB} MB arrived")
            }
            opened.use { zip ->
                val app = zip.entries().asSequence().firstOrNull { it.name.endsWith(".apk") }
                if (app != null) return zip.getInputStream(app).use { save(it, copy) }
            }
            check(whole.renameTo(copy)) { "it could not be saved" }
            return direct
        } finally {
            whole.delete()
        }
    }

    private fun save(from: InputStream, to: File): Pair<Long, String> {
        val sum = MessageDigest.getInstance("SHA-256")
        val piece = ByteArray(1 shl 16)
        var bytes = 0L
        to.outputStream().use { out ->
            while (true) {
                val n = from.read(piece)
                if (n < 0) break
                sum.update(piece, 0, n)
                out.write(piece, 0, n)
                bytes += n
            }
        }
        return bytes to sum.digest().joinToString("") { "%02x".format(it) }
    }

    private val answers = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = answered(intent)
    }

    override fun onDestroy() {
        unregisterReceiver(answers)
        super.onDestroy()
    }

    /** What Android's installer says. */
    private fun answered(intent: Intent) {
        @Suppress("DEPRECATION")
        when (val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION ->
                intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)?.let(::startActivity)
            PackageInstaller.STATUS_SUCCESS -> {
                say("SENSE is installed. You can delete this installer and the downloaded file.")
                open.visibility = View.VISIBLE
            }
            else -> say(when (status) {
                PackageInstaller.STATUS_FAILURE_ABORTED -> "The installation was cancelled."
                PackageInstaller.STATUS_FAILURE_STORAGE -> "There is not enough room on the phone. Free 1 GB and try again."
                PackageInstaller.STATUS_FAILURE_CONFLICT -> "Another SENSE is in the way. Uninstall it and try again."
                PackageInstaller.STATUS_FAILURE_BLOCKED -> "The phone's own protection blocked it."
                else -> "The phone refused."
            } + "\n\nPlease send a picture of this page.\nReason $status: " +
                "${intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)}\n${Build.MODEL}, Android ${Build.VERSION.RELEASE}")
        }
    }

    private fun say(text: String) = runOnUiThread { words.text = text }

    private companion object {
        const val SENSE = "app.sense.phone"
        const val ANSWER = "app.sense.installer.ANSWER"
        const val MB = 1_000_000
    }
}
