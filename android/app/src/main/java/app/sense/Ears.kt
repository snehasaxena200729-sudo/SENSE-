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
import java.util.concurrent.Executors

/**
 * One question at a time, with SENSE's own speech recognition, which needs no internet. Until its files are there
 * (SpeechFiles.kt), and if it fails, the phone's recognition is asked. Main thread only. [done] gets the words, or an empty
 * text and what to say about it.
 */
class Ears(private val context: Context, private val beep: () -> Unit, private val done: (String, String) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private val own = Speech(context)
    private val work = Executors.newSingleThreadExecutor()
    @Volatile private var enough = false                       // the user tapped again: stop recording
    @Volatile private var closed = false
    private var recording = false
    private var prepared = ""
    private var ownFails = 0
    private var recognizer: SpeechRecognizer? = null
    private var language = "en-IN"
    private var offlineOnly = false
    private var beeped = false
    private val offlineFails = HashSet<String>()                 // languages without an offline pack
    private val tooLong = Runnable { finish("", NOT_HEARD) }

    val busy get() = recording || recognizer != null

    /** Has the speech model of this language in memory before the first question. */
    @Synchronized
    fun prepare(language: String) {
        if (closed || language == prepared || !SpeechFiles.ready(context, language.take(2))) return
        prepared = language
        work.execute {
            try {
                own.load(language.take(2))
            } catch (e: Throwable) {
                Log.e("Sense", "speech model $language", e)
            }
        }
    }

    fun listen(language: String) {
        if (busy) return
        this.language = language
        beeped = false
        if (ownFails >= 2 || !SpeechFiles.ready(context, language.take(2))) return askPhone()
        recording = true
        enough = false
        Log.i("Sense", "listening, $language, SENSE's own ears")
        work.execute {
            var words: String? = null
            val failed = try {
                own.load(language.take(2))                       // before the beep: after it the user speaks
                Speech.Microphone().use { sound ->
                    main.post(beep)
                    words = own.listen(language.take(2), sound) { enough }
                }
                null
            } catch (e: Throwable) {
                Log.e("Sense", "SENSE's own ears", e)
                e
            }
            main.post {
                recording = false
                if (closed) return@post
                if (failed != null) {
                    ownFails++
                    return@post askPhone()
                }
                ownFails = 0
                val said = words
                done(said.orEmpty(), if (said == null) SILENCED else if (said.isEmpty()) NOT_HEARD else "")
            }
        }
    }

    private fun askPhone() {
        val offline = Build.VERSION.SDK_INT >= 31 && language !in offlineFails &&
            SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
        if (!offline && !SpeechRecognizer.isRecognitionAvailable(context)) return done("", stillLoading() ?: NO_RECOGNITION)
        start(offline)
    }

    private fun stillLoading(): String? = language.take(2).let {
        if (SpeechFiles.ready(context, it)) null
        else "I am still loading my speech recognition, ${SpeechFiles.percent(context, it)} percent is here. " +
            "Please keep the phone on the internet. Obstacle warnings still work."
    }

    private fun start(offline: Boolean) {
        recognizer?.destroy()
        offlineOnly = offline
        Log.i("Sense", "listening, $language, offline=$offline")
        val r = if (offline && Build.VERSION.SDK_INT >= 31) SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
                else SpeechRecognizer.createSpeechRecognizer(context)
        recognizer = r
        r.setRecognitionListener(Listener(r))
        r.startListening(request(language, offline))
        main.removeCallbacks(tooLong)
        main.postDelayed(tooLong, 20_000)                         // never keep SENSE quiet for longer
    }

    /** The user tapped again: what was said until now counts. */
    fun stop() {
        if (recording) enough = true else if (busy) finish("", "")
    }

    @Synchronized
    fun close() {
        closed = true
        enough = true
        main.removeCallbacks(tooLong)
        recognizer?.destroy()
        recognizer = null
        work.execute { own.close() }
        work.shutdown()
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
                LANGUAGE_NOT_SUPPORTED, LANGUAGE_UNAVAILABLE -> stillLoading() ?: NO_PACK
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
        const val SILENCED = "The microphone gives no sound. Another app may be using it, or microphone access is " +
            "turned off in the phone's quick settings. Obstacle warnings still work."
        const val NO_PACK = "I could not start my own speech recognition, and the phone's needs the internet. " +
            "Please close SENSE and open it again. Obstacle warnings still work."
        const val NO_RECOGNITION = "I could not start my speech recognition. Please close SENSE and open it again. " +
            "Obstacle warnings still work."
        const val NOT_ALLOWED = "I am not allowed to use the microphone. Please allow it in the phone's Settings. " +
            "Obstacle warnings still work."

        /** [offline] only for the recognition that works offline: the other one would refuse without a speech pack. */
        private fun request(language: String, offline: Boolean): Intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, language)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, language)
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, offline)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
    }
}
