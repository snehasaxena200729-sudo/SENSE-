package app.sense

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.util.Log

/**
 * One question at a time, with the phone's own speech recognition. The one that works without
 * internet is asked first. Main thread only. [done] gets the words, or an empty text and what to say about it.
 */
class Ears(private val context: Context, private val beep: () -> Unit, private val done: (String, String) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private var recognizer: SpeechRecognizer? = null
    private var language = "en-IN"
    private var offlineOnly = false
    private var beeped = false
    private val offlineFails = HashSet<String>()                 // languages without an offline pack
    private val tooLong = Runnable { finish("", NOT_HEARD) }

    val busy get() = recognizer != null

    fun listen(language: String) {
        if (busy) return
        this.language = language
        beeped = false
        val offline = Build.VERSION.SDK_INT >= 31 && language !in offlineFails &&
            SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
        if (!offline && !SpeechRecognizer.isRecognitionAvailable(context)) return done("", NO_RECOGNITION)
        start(offline)
    }

    private fun start(offline: Boolean) {
        recognizer?.destroy()
        offlineOnly = offline
        Log.i("Sense", "listening, $language, offline=$offline")
        val r = if (offline && Build.VERSION.SDK_INT >= 31) SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
                else SpeechRecognizer.createSpeechRecognizer(context)
        recognizer = r
        r.setRecognitionListener(Listener(r))
        r.startListening(request(language))
        main.removeCallbacks(tooLong)
        main.postDelayed(tooLong, 20_000)                         // never keep SENSE quiet for longer
    }

    fun stop() {
        if (busy) finish("", "")
    }

    private fun finish(words: String, problem: String) {
        main.removeCallbacks(tooLong)
        recognizer?.destroy()
        recognizer = null
        done(words, problem)
    }

    private inner class Listener(private val mine: SpeechRecognizer) : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {
            if (mine === recognizer && !beeped) { beeped = true; beep() }
        }

        override fun onResults(results: Bundle?) {
            if (mine !== recognizer) return
            val words = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty().trim()
            finish(words, if (words.isEmpty()) NOT_HEARD else "")
        }

        override fun onError(error: Int) {
            if (mine !== recognizer) return
            Log.w("Sense", "speech recognition error $error, offline=$offlineOnly")
            val heardNothing = error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT
            if (offlineOnly && !heardNothing) {                   // no language pack: the phone's normal recognition
                offlineFails += language
                if (SpeechRecognizer.isRecognitionAvailable(context)) return start(false)
            }
            finish("", when (error) {
                SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> NOT_HEARD
                SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT, SpeechRecognizer.ERROR_SERVER,
                LANGUAGE_NOT_SUPPORTED, LANGUAGE_UNAVAILABLE -> NO_PACK
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> NOT_ALLOWED
                else -> "I could not listen just now. Please double tap and try again."
            })
        }

        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onPartialResults(partialResults: Bundle?) {}
        override fun onEvent(eventType: Int, params: Bundle?) {}
    }

    companion object {
        private const val LANGUAGE_NOT_SUPPORTED = 12               // named in Android 12, sent as numbers before
        private const val LANGUAGE_UNAVAILABLE = 13

        const val NOT_HEARD = "I didn't hear anything. Double tap and speak after the beep."
        const val NO_PACK = "I need the internet to understand speech, because this phone has no offline speech pack " +
            "yet. Obstacle warnings still work."
        const val NO_RECOGNITION = "This phone has no speech recognition, so I can't hear questions. Obstacle warnings still work."
        const val NOT_ALLOWED = "I am not allowed to use the microphone. Please allow it in the phone's Settings. " +
            "Obstacle warnings still work."

        fun request(language: String): Intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, language)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, language)
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)

        /** Asks Android to fetch the offline speech packs. False when this phone can't. */
        fun fetchOfflinePacks(context: Context): Boolean {
            if (Build.VERSION.SDK_INT < 33 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(context)) return false
            val r = SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
            for (language in listOf("en-IN", "hi-IN")) r.triggerModelDownload(request(language))
            Handler(Looper.getMainLooper()).postDelayed({ r.destroy() }, 60_000)
            return true
        }
    }
}
