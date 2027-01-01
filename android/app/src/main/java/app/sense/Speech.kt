package app.sense

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.SystemClock
import android.util.Log
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineNemoEncDecCtcModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.k2fsa.sherpa.onnx.SileroVadModelConfig
import com.k2fsa.sherpa.onnx.Vad
import com.k2fsa.sherpa.onnx.VadModelConfig
import java.io.Closeable
import kotlin.math.abs

/**
 * SENSE's own speech recognition: once SpeechFiles.kt has fetched the models, no internet, no speech pack and no
 * Google app are needed.
 * Slow calls, not for the main thread. One question at a time.
 */
class Speech(private val context: Context) : Closeable {
    /** 16 kHz mono, 16 bit. A test plays a recording here instead of the microphone. */
    interface Sound : Closeable {
        /** Fills [into] and returns how much came, 0 or less at the end. */
        fun read(into: ShortArray): Int
    }

    class Microphone : Sound {
        @SuppressLint("MissingPermission")                          // SenseService asks first
        private val record = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            maxOf(RATE, AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)))

        init {
            try {
                check(record.state == AudioRecord.STATE_INITIALIZED) { "the microphone did not open" }
                record.startRecording()
                check(record.recordingState == AudioRecord.RECORDSTATE_RECORDING) { "the microphone did not start" }
            } catch (e: Exception) {
                record.release()
                throw e
            }
        }

        override fun read(into: ShortArray): Int = record.read(into, 0, into.size)
        override fun close() = record.release()
    }

    private var language = ""
    private var recognizer: OfflineRecognizer? = null
    private val vad by lazy {
        Vad(context.assets, VadModelConfig(sileroVadModelConfig = SileroVadModelConfig(model = "speech/vad.onnx",
            threshold = 0.4f, minSilenceDuration = PAUSE_S, minSpeechDuration = 0.1f, maxSpeechDuration = LONGEST_S),
            sampleRate = RATE))
    }

    /** Loads the model for "en" or "hi". Takes about a second, so it is done before the first question. */
    @Synchronized
    fun load(language: String) {
        if (this.language == language) return
        check(SpeechFiles.ready(context, language)) { "speech model $language is not here yet" }   // else native code ends the app
        val from = SystemClock.elapsedRealtime()
        recognizer?.release()                                       // one language in memory at a time
        recognizer = null
        this.language = ""
        recognizer = OfflineRecognizer(null, OfflineRecognizerConfig(modelConfig = OfflineModelConfig(
            nemo = OfflineNemoEncDecCtcModelConfig(SpeechFiles.file(context, language).path),
            tokens = Files.words(context, language), numThreads = 4)))
        vad.reset()
        this.language = language
        Log.i(SenseService.TAG, "speech model $language loaded in ${SystemClock.elapsedRealtime() - from} ms")
    }

    /**
     * Waits for a sentence and returns it. Empty: nobody spoke. Null: the microphone is silenced, not one sound came.
     * [stop] is asked all the time: true ends the listening, and what was said until then counts.
     */
    @Synchronized
    fun listen(language: String, sound: Sound, stop: () -> Boolean): String? {
        load(language)
        vad.reset()
        val heard = FloatArray((RATE * (WAIT_S + LONGEST_S + 1)).toInt())
        val piece = ShortArray(512)                                 // what the voice detector looks at
        var length = 0
        var begin = -1
        var loudest = 0
        while (length + piece.size <= heard.size && !stop()) {
            val n = sound.read(piece)
            if (n <= 0) break
            for (i in 0 until n) {
                loudest = maxOf(loudest, abs(piece[i].toInt()))
                heard[length + i] = piece[i] / 32768f
            }
            vad.acceptWaveform(heard.copyOfRange(length, length + n))
            length += n
            if (begin < 0 && vad.isSpeechDetected()) begin = maxOf(0, length - RATE * 6 / 10)       // the first sound too
            if (!vad.empty()) break                                 // a sentence and then a pause
            if (begin < 0 && length > RATE * WAIT_S) break
        }
        if (loudest == 0) return null
        return if (begin < 0) "" else understand(heard.copyOfRange(begin, length))
    }

    private fun understand(samples: FloatArray): String {
        val from = SystemClock.elapsedRealtime()
        val stream = recognizer!!.createStream()
        try {
            // silence around it: without that the models lose letters of short questions
            stream.acceptWaveform(FloatArray(RATE) + samples + FloatArray(RATE), RATE)
            recognizer!!.decode(stream)
            return recognizer!!.getResult(stream).text.trim()
        } finally {
            stream.release()
            Log.i(SenseService.TAG, "understood ${samples.size * 1000L / RATE} ms of speech in " +
                "${SystemClock.elapsedRealtime() - from} ms")
        }
    }

    /** For "Check this phone": milliseconds for a question of three seconds. */
    @Synchronized
    fun speed(language: String): Long {
        load(language)
        understand(FloatArray(RATE * 3))
        val from = SystemClock.elapsedRealtime()
        understand(FloatArray(RATE * 3))
        return SystemClock.elapsedRealtime() - from
    }

    @Synchronized
    override fun close() {
        recognizer?.release()
        recognizer = null
        language = ""
    }

    companion object {
        const val RATE = 16000
        private const val PAUSE_S = 0.9f                            // this much silence ends the question
        private const val WAIT_S = 8
        private const val LONGEST_S = 15f
    }
}
