package app.sense

import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.IBinder
import android.util.Log
import java.io.File
import java.nio.ByteBuffer
import java.util.Locale
import kotlin.concurrent.thread

/**
 * Is the graphics chip right and faster? Some phones' graphics drivers crash or calculate wrongly, so it
 * is tried once per app version, in a process of its own: a crash there does not touch SENSE.
 */
class TrialService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        thread {
            write(this, TRYING)
            write(this, try { compare() } catch (e: Throwable) { "no: $e" })
            stopSelf()
            Runtime.getRuntime().exit(0)
        }
        return START_NOT_STICKY
    }

    private fun compare(): String {
        val names = Files.names(this, "coco.txt")
        val photo = assets.open("trial.png").use(BitmapFactory::decodeStream).copy(Bitmap.Config.ARGB_8888, false)
        val rgba = ByteArray(photo.byteCount).also { photo.copyPixelsToBuffer(ByteBuffer.wrap(it)) }
        val sure = Finder(names, { Finder.onnx(this, "yolov8s.onnx", false) }).use { it.look(rgba, photo.width, photo.height, 0.5f) }
        Finder(names, { error("no graphics chip") }, Finder.graphics(this)).use { fast ->
            val found = fast.look(rgba, photo.width, photo.height, 0.4f)
            val missing = sure.filter { s -> found.none { it.cls == s.cls && Yolo.overlap(it, s) > 0.8f } }
            if (sure.isEmpty() || missing.isNotEmpty() || found.size > sure.size + 3) return "no: wrong, $found instead of $sure"
            return String.format(Locale.US, "%s%.0f", GOOD, fast.speed(20))
        }
    }

    companion object {
        private const val TRYING = "trying"
        private const val GOOD = "ms "

        private fun file(context: Context) = File(context.filesDir, "graphics-${BuildConfig.VERSION_CODE}.txt")

        private fun write(context: Context, words: String) {
            Log.i(SenseService.TAG, "graphics chip: $words")
            file(context).writeText(words)
        }

        /** Null while it is not known. */
        fun result(context: Context): String? = file(context).takeIf { it.exists() }?.readText()

        /** Milliseconds a picture on the graphics chip, or null when it can't be used. */
        fun ms(context: Context): Float? = result(context)?.takeIf { it.startsWith(GOOD) }?.removePrefix(GOOD)?.toFloatOrNull()

        /** Once. If the last trial never ended, it crashed: "trying" stays there and it is not tried again. */
        fun start(context: Context) {
            if (result(context) == null) context.startService(Intent(context, TrialService::class.java))
        }

        fun forbid(context: Context) = write(context, "no: SENSE hung")
    }
}
