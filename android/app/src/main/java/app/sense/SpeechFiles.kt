package app.sense

import android.content.Context
import android.util.Log
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/** The two big speech models. They are not in the app file, which would be 270 MB bigger: the app fetches them once,
 *  goes on where it was cut off, and checks them. Afterwards speech recognition needs no internet. Until then Ears.kt
 *  asks the phone's own speech recognition. */
object SpeechFiles {
    class Model(val language: String, val url: String, val bytes: Long, val sha256: String)

    // Parakeet 110M by NVIDIA (CC-BY-4.0) and IndicConformer by AI4Bharat (MIT), at a fixed version
    val MODELS = listOf(
        Model("en", "https://huggingface.co/VocaHQ/sherpa-onnx-nemo-parakeet-tdt-ctc-110m-en-int8/resolve/" +
            "43869f73831659dd8b0ccee617ee42474b7aa974/model.int8.onnx", 131_652_171,
            "9177a9146cf32ee0cc8152276ef95116f312018d316be37ccf57f7efea81fc1a"),
        Model("hi", "https://huggingface.co/daxpatel235/sherpa-onnx-indicconformer-hi-ctc-int8/resolve/" +
            "a8ffc1367991f55519533c4f83f5bc383a7a35a4/model.int8.onnx", 137_507_239,
            "00da0b531b40ca5e85047d228be4737d3d2b2a7c3b02cb47b43c74a512a7db3e"))

    private val fetching = AtomicBoolean()

    /** Only a complete and checked file has this name. */
    fun file(context: Context, language: String) = File(context.filesDir, "speech/$language.onnx")

    fun ready(context: Context, language: String) = file(context, language).exists()

    private fun part(context: Context, language: String) = File(context.filesDir, "speech/$language.part")

    fun percent(context: Context, language: String): Int = if (ready(context, language)) 100 else
        (part(context, language).length() * 100 / MODELS.first { it.language == language }.bytes).toInt().coerceAtMost(99)

    /** Fetches what is missing, in the background. Tries again until it worked or the app ends. */
    fun fetch(context: Context) {
        val app = context.applicationContext
        if (MODELS.all { ready(app, it.language) } || !fetching.compareAndSet(false, true)) return
        thread(name = "speech files", priority = Thread.MIN_PRIORITY) {
            var wait = 5_000L
            while (true) {
                val next = MODELS.firstOrNull { !ready(app, it.language) } ?: break
                val before = part(app, next.language).length()
                try {
                    load(app, next)
                } catch (e: IOException) {
                    Log.w(SenseService.TAG, "speech file ${next.language} at ${percent(app, next.language)}%: $e")
                    wait = if (part(app, next.language).length() > before) 5_000L else minOf(wait * 2, 60_000L)
                    Thread.sleep(wait)
                }
            }
            fetching.set(false)
        }
    }

    private fun load(context: Context, model: Model) {
        val part = part(context, model.language)
        part.parentFile!!.mkdirs()
        if (part.length() < model.bytes) {
            val from = part.length()
            val link = URL(model.url).openConnection() as HttpURLConnection
            try {
                link.connectTimeout = 20_000
                link.readTimeout = 20_000
                if (from > 0) link.setRequestProperty("Range", "bytes=$from-")
                val goesOn = link.responseCode == HttpURLConnection.HTTP_PARTIAL
                if (!goesOn && link.responseCode != HttpURLConnection.HTTP_OK) throw IOException("answer ${link.responseCode}")
                Log.i(SenseService.TAG, "speech file ${model.language} from ${if (goesOn) from else 0}")
                link.inputStream.use { net -> FileOutputStream(part, goesOn).use { net.copyTo(it, 1 shl 16) } }
            } finally {
                link.disconnect()
            }
        }
        if (part.length() < model.bytes) throw IOException("cut off")
        if (sha256(part) != model.sha256) {
            part.delete()
            throw IOException("damaged on the way")
        }
        if (!part.renameTo(file(context, model.language))) throw IOException("could not be saved")
        Log.i(SenseService.TAG, "speech file ${model.language} complete and checked")
    }

    private fun sha256(file: File): String {
        val sum = MessageDigest.getInstance("SHA-256")
        val piece = ByteArray(1 shl 16)
        file.inputStream().use { while (true) { val n = it.read(piece); if (n < 0) break; sum.update(piece, 0, n) } }
        return sum.digest().joinToString("") { "%02x".format(it) }
    }
}
