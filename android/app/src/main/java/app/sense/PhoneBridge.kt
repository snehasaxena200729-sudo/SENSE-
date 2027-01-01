package app.sense

import android.os.VibrationAttributes
import android.content.Context
import android.media.AudioAttributes
import android.os.Build
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.util.Log
import com.googlecode.tesseract.android.TessBaseAPI
import java.io.File
import java.nio.ByteBuffer

/** One camera picture for phone_sense.py. Its bytes are used again once the next picture is taken. */
class Picture {
    @JvmField var pixels = ByteArray(0)
    @JvmField var width = 0
    @JvmField var height = 0
    @JvmField var rowStride = 0
    @JvmField var rotation = 0
    @JvmField var at = 0L

    /** Seconds since the camera delivered it. */
    fun age() = (SystemClock.elapsedRealtime() - at) / 1000.0
}

/** The middle of a camera picture, small and grey, for the warning about anything that comes close. */
class Ahead(@JvmField val pixels: ByteArray, @JvmField val at: Long)

/** What SENSE's Python (phone_sense.py) can ask of the phone. Called from Python's threads. */
class PhoneBridge(private val context: Context, val voice: Voice, private val motion: Motion,
                  private val screen: () -> SenseScreen?) : AutoCloseable {

    private val xnnpack = Finder.xnnpack(context)
    private val names = mapOf("objects" to Files.names(context, "coco.txt"), "scene" to Files.names(context, "oiv7.txt"))
    private val finders = mapOf(
        "objects" to Finder(names.getValue("objects"), { Finder.onnx(context, "yolov8s.onnx", xnnpack) }),
        "scene" to Finder(names.getValue("scene"), { Finder.onnx(context, "yolov8n-oiv7.onnx", xnnpack) }))

    /**
     * Moves object finding to the graphics chip when TrialService found it right and about as fast: that leaves the
     * processor to the voice and the camera. Called every few seconds until it returns true. Both are measured while
     * SENSE works, and if the graphics chip turns out slower there, the processor gets the work back.
     */
    fun speedUp(): Boolean {
        val ms = TrialService.ms(context) ?: return TrialService.result(context)?.startsWith("no") == true
        val objects = finders.getValue("objects")
        if (from < 0) from()
        val n = searched - from
        val now = (searchedNs - fromNs) / 1e6 / maxOf(1, n)
        if (processorMs == 0.0) {
            if (n < 30) return false
            Log.i("Sense", "one picture: graphics chip $ms ms alone, processor $now ms in SENSE")
            if (ms > now * 1.2) return true
            try {
                objects.speedUp(Finder.graphics(context))
            } catch (e: Throwable) {
                Log.e("Sense", "graphics chip", e)
                return true
            }
            Log.i("Sense", "finding objects on the graphics chip")
            processorMs = now
            from()
            return false
        }
        if (n < 60) return false
        Log.i("Sense", "one picture in SENSE: graphics chip $now ms, processor $processorMs ms")
        if (now > processorMs * 1.1) objects.slowDown()
        return true
    }
    private var processorMs = 0.0
    private var from = -1
    private var fromNs = 0L
    private fun from() { from = searched; fromNs = searchedNs }

    fun names(kind: String): String = names.getValue(kind).joinToString("\n")

    fun detect(kind: String, rgba: ByteArray, width: Int, height: Int, minScore: Double): FloatArray {
        val from = SystemClock.elapsedRealtimeNanos()
        val found = finders.getValue(kind).find(rgba, width, height, minScore.toFloat())
        if (kind == "objects") { searched++; searchedNs += SystemClock.elapsedRealtimeNanos() - from }
        return found
    }

    /** Metres to each point of a small picture (Depth.kt). Empty when this phone can't run the model. */
    fun depth(rgb: ByteArray): FloatArray = synchronized(depthLock) {
        if (closed) return FloatArray(0)
        try {
            (depth ?: Depth(Files.model(context, "way.onnx")).also { depth = it }).look(rgb)
        } catch (e: Exception) {
            Log.e("Sense", "depth", e)
            FloatArray(0)
        }
    }

    /** "Do you see my keys?": a picture 640 x 640. Returns boxes and scores (phone_scan.py), or nothing: no model. */
    fun small(rgb: ByteArray): FloatArray = synchronized(smallLock) {
        if (closed) return FloatArray(0)
        try {
            (small ?: SmallThings(Files.model(context, "small.onnx")).also { small = it }).look(rgb)
        } catch (e: Throwable) {
            Log.e("Sense", "small", e)
            FloatArray(0)
        }
    }

    /** The user has the answer: the memory is given back. */
    fun smallDone() = synchronized(smallLock) {
        small?.close()
        small = null
    }

    private val smallLock = Any()
    private var small: SmallThings? = null

    private val depthLock = Any()
    private var depth: Depth? = null
    @Volatile private var closed = false

    /** How often objects were looked for, and how long that took together. */
    @Volatile var searched = 0
        private set
    @Volatile var searchedNs = 0L
        private set

    // ------------------------------------------------------------------ camera
    private val lock = Object()
    private var filling = Picture()
    private var newest = Picture()
    private var inUse = Picture()
    private var fresh = false

    /** When SENSE last asked for a picture: it does so all the time, unless it hangs. */
    @Volatile var lastAsked = 0L
        private set
    @Volatile var pictures = 0
        private set
    /** Pictures SENSE has looked at. */
    @Volatile var looked = 0
        private set

    /** From the camera's thread, the only one that touches [filling] outside the lock. */
    @Synchronized fun camera(rgba: ByteBuffer, width: Int, height: Int, rowStride: Int, rotation: Int) {
        val p = filling
        rgba.rewind()
        val size = rowStride * height
        if (p.pixels.size != size) p.pixels = ByteArray(size)
        rgba.get(p.pixels, 0, minOf(size, rgba.remaining()))        // the last line can be shorter
        p.width = width; p.height = height; p.rowStride = rowStride; p.rotation = rotation
        p.at = SystemClock.elapsedRealtime()
        if (p.at - (ahead?.at ?: 0L) >= AHEAD_MS) {
            val small = Ahead(middle(p), p.at)
            synchronized(aheadLock) { ahead = small; aheadLock.notifyAll() }
        }
        synchronized(lock) {
            filling = newest
            newest = p
            fresh = true
            pictures++
            lock.notifyAll()
        }
    }

    /** Set by the tests: only their pictures count, not the emulator's camera. */
    @Volatile var testPictures = false

    private val aheadLock = Object()
    @Volatile private var ahead: Ahead? = null

    /** The middle 60 percent of the upright picture in [AHEAD_W] x [AHEAD_H] grey pixels. */
    private fun middle(p: Picture): ByteArray {
        val turned = p.rotation == 90 || p.rotation == 270
        val w = if (turned) p.height else p.width
        val h = if (turned) p.width else p.height
        val columns = IntArray(2 * AHEAD_W) { (w * (0.2 + 0.6 * (it + 0.5) / (2 * AHEAD_W))).toInt() }
        val rows = IntArray(2 * AHEAD_H) { (h * (0.2 + 0.6 * (it + 0.5) / (2 * AHEAD_H))).toInt() }
        // where the upright picture begins in the camera's bytes, and one step right / down in it; 1 = green, nearly the brightness
        val origin: Int
        val stepX: Int
        val stepY: Int
        when (p.rotation) {
            90 -> { origin = (p.height - 1) * p.rowStride; stepX = -p.rowStride; stepY = 4 }
            180 -> { origin = (p.height - 1) * p.rowStride + (p.width - 1) * 4; stepX = -4; stepY = -p.rowStride }
            270 -> { origin = (p.width - 1) * 4; stepX = p.rowStride; stepY = -4 }
            else -> { origin = 0; stepX = 4; stepY = p.rowStride }
        }
        for (i in columns.indices) columns[i] *= stepX
        for (i in rows.indices) rows[i] = origin + 1 + rows[i] * stepY
        val out = ByteArray(AHEAD_W * AHEAD_H)
        for (y in 0 until AHEAD_H) for (x in 0 until AHEAD_W) {
            var sum = 0
            for (row in 2 * y..2 * y + 1) for (column in 2 * x..2 * x + 1) {
                sum += p.pixels[rows[row] + columns[column]].toInt() and 255
            }
            out[y * AHEAD_W + x] = (sum / 4).toByte()
        }
        return out
    }

    /** The first small picture taken after [after], or null when none came within [waitMs]. */
    fun ahead(after: Long, waitMs: Int): Ahead? {
        val end = SystemClock.elapsedRealtime() + waitMs
        synchronized(aheadLock) {
            while (true) {
                ahead?.let { if (it.at > after) return it }
                val left = end - SystemClock.elapsedRealtime()
                if (left <= 0) return null
                aheadLock.wait(left)
            }
        }
    }

    /** The newest picture, or null when none came within [waitMs]. */
    fun take(waitMs: Int): Picture? {
        lastAsked = SystemClock.elapsedRealtime()
        val end = lastAsked + waitMs
        synchronized(lock) {
            while (!fresh) {
                val left = end - SystemClock.elapsedRealtime()
                if (left <= 0) return null
                lock.wait(left)
            }
            fresh = false
            looked++
            val p = newest
            newest = inUse
            inUse = p
            return p
        }
    }

    fun turned(): Double = motion.turned
    fun north(): Double = motion.north

    fun pose(): FloatArray = motion.pose

    fun steps(): Int = motion.steps

    // ------------------------------------------------------------------ voice, sound, vibration
    fun say(text: String, language: String, rate: Double): Int {
        Log.i("Sense", "SENSE says: $text")
        screen()?.words(text)
        return voice.say(text, language, rate)
    }

    fun talking(id: Int): Boolean = voice.talking(id)

    fun hush() = voice.hush()

    fun hasHindiVoice(): Boolean = voice.has("hi")

    fun ping(sound: ByteArray) = voice.ping(sound)

    /** Strong and long for "Stop", two short ones for "Careful". */
    fun buzz(strong: Boolean) = buzz(context, if (strong) longArrayOf(0, 400, 100, 400, 100, 400) else longArrayOf(0, 150, 100, 150))

    // ------------------------------------------------------------------ the screen
    fun watching(): Boolean = screen()?.watching == true

    /** The boxes and names SENSE puts over the camera picture, as JSON. */
    fun show(drawing: String) {
        screen()?.marks(drawing)
    }

    // ------------------------------------------------------------------ reading text
    @Volatile private var reader: TessBaseAPI? = null
    private val reading = Any()

    fun canReadText(): Boolean = File(Files.folder(context), "tessdata/eng.traineddata").exists()

    /** The words with their places, as Tesseract's hOCR page. */
    fun readText(path: String, mode: Int): String = synchronized(reading) {
        val tess = reader ?: TessBaseAPI().also {
            check(it.init(Files.folder(context).path, "eng")) { "Tesseract did not start" }
            reader = it
        }
        tess.setPageSegMode(mode)
        tess.setImage(File(path))
        try {
            tess.getHOCRText(0) ?: ""
        } finally {
            tess.clear()
        }
    }

    fun stopReading() {
        reader?.stop()
    }

    override fun close() {
        finders.values.forEach { it.close() }
        synchronized(depthLock) {
            closed = true
            depth?.close()
            depth = null
        }
        smallDone()
        synchronized(reading) {
            reader?.recycle()
            reader = null
        }
    }

    companion object {
        const val AHEAD_W = 160                               // as LoomingDetector in hazards.py
        const val AHEAD_H = 120
        private const val AHEAD_MS = 60L

        /** Also when the phone is silent: these are safety warnings. */
        fun buzz(context: Context, pattern: LongArray) {
            val vibrator = context.getSystemService(Vibrator::class.java) ?: return
            val effect = VibrationEffect.createWaveform(pattern, -1)
            if (Build.VERSION.SDK_INT >= 33) {
                vibrator.vibrate(effect, VibrationAttributes.createForUsage(VibrationAttributes.USAGE_ACCESSIBILITY))
            } else {
                @Suppress("DEPRECATION")
                vibrator.vibrate(effect, AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY).build())
            }
        }
    }
}

/** What the SENSE screen shows, for a helper who can see. */
interface SenseScreen {
    val watching: Boolean
    fun words(text: String)
    fun marks(drawing: String)
}
