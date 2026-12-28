package app.sense

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.ToneGenerator
import android.media.AudioManager
import android.os.SystemClock
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice as TtsVoice
import android.util.Log
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

/** Everything SENSE says or plays. Uses the phone's own text to speech, in Indian English and Hindi. */
class Voice(private val context: Context) {
    private val attributes = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
    private val audio = context.getSystemService(AudioManager::class.java)!!
    private val number = AtomicInteger()
    private val speaking = ConcurrentHashMap<Int, Long>()       // sentence -> the time it must be over
    private val ready = CountDownLatch(1)
    @Volatile private var works = false
    private var ping: AudioTrack? = null
    private var language = ""
    private val beeper by lazy { try { ToneGenerator(AudioManager.STREAM_MUSIC, 90) } catch (e: RuntimeException) { null } }

    private val tts = TextToSpeech(context) { result ->
        works = result == TextToSpeech.SUCCESS
        ready.countDown()
    }

    init {
        tts.setAudioAttributes(attributes)
        tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String) {}
            override fun onDone(id: String) = over(id)
            @Deprecated("Deprecated in Java") override fun onError(id: String) = over(id)
            override fun onError(id: String, code: Int) = over(id)
            override fun onStop(id: String, interrupted: Boolean) = over(id)
        })
    }

    private fun over(id: String) {
        id.toIntOrNull()?.let { speaking.remove(it) }
    }

    /** Not on the main thread: Android answers there. */
    fun waitUntilReady(): Boolean = ready.await(10, TimeUnit.SECONDS) && works

    fun has(language: String) = try {
        works && tts.isLanguageAvailable(locale(language)) >= TextToSpeech.LANG_AVAILABLE
    } catch (e: Exception) {
        false
    }

    private fun locale(language: String) = if (language == "hi") Locale("hi", "IN") else Locale("en", "IN")

    /** The best voice of this language that is stored on the phone, so speech never waits for the internet. */
    private fun pick(language: String) = try {
        choose(language)
    } catch (e: Exception) {                    // some phones' own voice engines answer with nothing
        Log.w("Sense", "choosing a voice", e)
        Unit
    }

    private fun choose(language: String) {
        val locale = locale(language)
        if (tts.setLanguage(locale) < TextToSpeech.LANG_AVAILABLE) tts.setLanguage(Locale.ENGLISH)
        val now = tts.voice
        if (now != null && !now.isNetworkConnectionRequired) return
        val all = try { tts.voices } catch (e: Exception) { null } ?: return
        all.filter {
            it.locale == locale && !it.isNetworkConnectionRequired &&
                it.features?.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) != true
        }.maxByOrNull(TtsVoice::getQuality)?.let { tts.voice = it }
    }

    @Synchronized
    fun say(text: String, language: String, rate: Double): Int {
        val id = number.incrementAndGet()
        if (language != this.language) {
            pick(language)
            this.language = language
        }
        tts.setSpeechRate(rate.toFloat().coerceIn(0.5f, 3f))
        val before = maxOf(SystemClock.elapsedRealtime(), speaking.values.maxOrNull() ?: 0L)     // sentences wait for each other
        speaking[id] = before + 4000 + 150L * text.length                           // if Android never answers
        val taken = try {
            tts.speak(text, TextToSpeech.QUEUE_ADD, null, id.toString())
        } catch (e: Exception) {
            TextToSpeech.ERROR
        }
        if (taken != TextToSpeech.SUCCESS) {
            Log.w("Sense", "no voice for: $text")
            speaking.remove(id)
        }
        return id
    }

    fun talking(id: Int): Boolean {
        val end = speaking[id] ?: return false
        if (SystemClock.elapsedRealtime() < end) return true
        speaking.remove(id)
        return false
    }

    fun hush() {
        tts.stop()
        speaking.clear()
    }

    fun beep() {
        beeper?.startTone(ToneGenerator.TONE_PROP_BEEP, 120)
    }

    /** One finished ping, 16 bit stereo at 44100 Hz, or nothing to stop the last one. */
    @Synchronized
    fun ping(sound: ByteArray) {
        ping?.release()
        ping = null
        if (sound.isEmpty()) return
        val track = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(44100).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
            .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(sound.size).build()
        track.write(sound, 0, sound.size)
        track.play()
        ping = track
    }

    /** Warnings must be heard: a phone turned down to nothing is turned up when SENSE starts. */
    fun loudEnough() {
        val most = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        if (audio.getStreamVolume(AudioManager.STREAM_MUSIC) < most * 0.6) {
            try {
                audio.setStreamVolume(AudioManager.STREAM_MUSIC, (most * 0.75).toInt(), 0)
            } catch (e: SecurityException) {
                Log.w("Sense", "volume", e)
            }
        }
    }

    fun close() {
        tts.shutdown()
        ping(ByteArray(0))
        beeper?.release()
    }
}
