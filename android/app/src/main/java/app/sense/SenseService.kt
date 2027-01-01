package app.sense

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Binder
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import android.util.Log
import android.util.Size
import android.view.KeyEvent
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleService
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import org.json.JSONObject
import java.util.Locale
import java.util.concurrent.Executors
import kotlin.concurrent.thread

/**
 * SENSE itself. A foreground service, so the warnings go on when the screen is off or another
 * app, such as a payment app, is in front.
 */
class SenseService : LifecycleService() {
    private val main = Handler(Looper.getMainLooper())
    private val camera = Executors.newSingleThreadExecutor()
    private val errands = Executors.newSingleThreadExecutor()       // short calls into Python
    private lateinit var voice: Voice
    private lateinit var motion: Motion
    private lateinit var ears: Ears
    private lateinit var awake: PowerManager.WakeLock
    private var buttons: MediaSession? = null
    @Volatile var bridge: PhoneBridge? = null
        private set
    private var stopping = false
    private var hangingSince = 0L

    private val sense: PyObject by lazy { Python.getInstance().getModule("phone_sense") }

    override fun onBind(intent: Intent): IBinder? {
        super.onBind(intent)
        return null
    }

    override fun onCreate() {
        super.onCreate()
        running = this
        inFront()
        awake = getSystemService(PowerManager::class.java)!!.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "sense:warnings")
        awake.acquire()
        voice = Voice(this)
        motion = Motion(this)
        Crash.safely(this, "motion sensors") {
            motion.start(allowed(Manifest.permission.ACTIVITY_RECOGNITION) || Build.VERSION.SDK_INT < 29)
        }
        ears = Ears(this, ::beep, ::heard)
        SpeechFiles.fetch(this)
        speechWasReady = SpeechFiles.ready(this, "en")
        Crash.safely(this, "guard", ::guard)
        Crash.safely(this, "earphone button", ::headsetButton)
        startCamera()
        thread(name = "SENSE", priority = Thread.MAX_PRIORITY, block = ::runSense)
        main.postDelayed(watchdog, 2000)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        return START_NOT_STICKY
    }

    private fun allowed(permission: String) =
        ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED

    private fun inFront() {
        val manager = getSystemService(NotificationManager::class.java)!!
        manager.createNotificationChannel(NotificationChannel("sense", getString(R.string.app_name),
            NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, SenseActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val notice = Notification.Builder(this, "sense").setSmallIcon(R.drawable.ic_eye)
            .setContentTitle(getString(R.string.running)).setContentIntent(open).setOngoing(true).build()
        var types = 0
        if (Build.VERSION.SDK_INT >= 30) {
            if (allowed(Manifest.permission.CAMERA)) types = types or ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA
            if (allowed(Manifest.permission.RECORD_AUDIO)) types = types or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
        }
        ServiceCompat.startForeground(this, 1, notice, types)
    }

    // ------------------------------------------------------------------ SENSE's own program
    private fun runSense() {
        try {
            voice.waitUntilReady()
            voice.loudEnough()
            voice.say(getString(R.string.starting), "en", 1.0)
            Files.unpack(this)
            val phone = PhoneBridge(this, voice, motion) { screen }
            bridge = phone
            sense.callAttr("run", phone, Files.folder(this).path, focalRatio())       // until stop()
            phone.close()
        } catch (e: Throwable) {
            Crash.safely(this, "SENSE") { throw RuntimeException("SENSE did not start", e) }
            lastError = e.toString()
            voice.say(getString(R.string.failed), "en", 1.0)
            Thread.sleep(6000)
        }
        main.post { stopSelf() }
    }

    /** Focal length for a picture one unit wide: how SENSE turns sizes into distances. 0 = not known. */
    private fun focalRatio(): Double = try {
        val manager = getSystemService(CameraManager::class.java)!!
        manager.cameraIdList.map { manager.getCameraCharacteristics(it) }
            .first { it.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK }
            .let {
                val sensor = it.get(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE)!!
                it.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS)!!.first().toDouble() /
                    minOf(sensor.width, sensor.height)
            }
    } catch (e: Exception) {
        Log.w(TAG, "lens", e)
        0.0
    }

    private fun startCamera() {
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            try {
                val size = ResolutionSelector.Builder().setResolutionStrategy(ResolutionStrategy(
                    Size(960, 720), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build()
                val pictures = ImageAnalysis.Builder().setResolutionSelector(size)
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)       // never fall behind
                    .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888).build()
                pictures.setAnalyzer(camera) { image ->
                    image.use {
                        val plane = image.planes[0]
                        bridge?.takeUnless { it.testPictures }?.camera(plane.buffer, image.width, image.height, plane.rowStride,
                            image.imageInfo.rotationDegrees)
                    }
                }
                val provider = future.get()
                provider.unbindAll()
                val shown = Preview.Builder().setResolutionSelector(size).build()
                try {
                    provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, pictures, shown)
                    preview = shown
                    shown.setSurfaceProvider(surface)
                } catch (e: IllegalArgumentException) {      // a camera that can't do both: seeing matters, showing doesn't
                    Log.w(TAG, "no picture on the screen", e)
                    provider.unbindAll()
                    provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, pictures)
                }
            } catch (e: Exception) {
                Log.e(TAG, "camera", e)                 // SENSE's own camera guard says that it can't see
                lastError = e.toString()
            }
        }, ContextCompat.getMainExecutor(this))
    }

    // ------------------------------------------------------------------ what the user does
    /** Double tap: the payment that waits, otherwise a question. */
    fun doubleTap() {
        errands.execute {
            val waiting = python("payment")
            if (waiting.isNotEmpty()) openPayment(JSONObject(waiting)) else main.post(::listen)
        }
    }

    /** Press and hold: cancel the payment that waits, otherwise change the language. */
    fun hold() {
        PhoneBridge.buzz(this, longArrayOf(0, 60))
        errands.execute {
            if (python("payment").isNotEmpty()) sense.callAttr("heard", "cancel the payment")
            else python("next_language")
        }
    }

    fun listen() {
        if (ears.busy) return ears.stop()
        if (!allowed(Manifest.permission.RECORD_AUDIO)) return tell(Ears.NOT_ALLOWED)
        PhoneBridge.buzz(this, longArrayOf(0, 40))
        voice.hush()
        errands.execute {
            python("listening", true)
            val hindi = python("language") != "english"
            main.post { ears.listen(if (hindi) "hi-IN" else "en-IN") }
        }
    }

    private fun beep() = voice.beep()

    private fun heard(words: String, problem: String) {
        errands.execute {
            python("listening", false)
            Log.i(TAG, "heard: $words $problem")
            val taken = if (words.isNotEmpty()) python("heard", words) else if (problem.isNotEmpty()) python("tell", problem) else "True"
            if (taken != "True") voice.say(getString(R.string.starting), "en", 1.0)      // not ready yet
        }
    }

    fun tell(text: String) = errands.execute { python("tell", text) }

    private fun python(name: String, vararg args: Any): String = try {
        sense.callAttr(name, *args)?.toString() ?: ""
    } catch (e: Exception) {
        Log.e(TAG, name, e)
        ""
    }

    private fun openPayment(payment: JSONObject) = main.post {
        val opened = screen?.open(payment.getString("uri")) ?: false
        if (opened) errands.execute { python("payment_opened", payment.getInt("id")) }
        else tell(getString(R.string.no_payment_app))
    }

    fun state(): JSONObject = JSONObject(sense.callAttr("state").toString())

    // ------------------------------------------------------------------ earphone button, works with the screen off
    private fun headsetButton() {
        buttons = MediaSession(this, "SENSE").apply {
            setCallback(object : MediaSession.Callback() {
                override fun onMediaButtonEvent(intent: Intent): Boolean {
                    @Suppress("DEPRECATION")
                    val key = intent.getParcelableExtra<KeyEvent>(Intent.EXTRA_KEY_EVENT) ?: return false
                    if (key.action == KeyEvent.ACTION_DOWN && key.repeatCount == 0) listen()
                    return true
                }
            }, main)
            setPlaybackState(PlaybackState.Builder().setActions(PlaybackState.ACTION_PLAY_PAUSE)
                .setState(PlaybackState.STATE_PLAYING, 0, 1f).build())
            isActive = true
        }
    }

    // ------------------------------------------------------------------ if something goes wrong
    /** SENSE asks for a picture many times a second. When it stops asking, the user must know at once. */
    private val watchdog = object : Runnable {
        override fun run() {
            val asked = bridge?.lastAsked ?: 0L
            val now = SystemClock.elapsedRealtime()
            if (asked > 0 && now - asked > HANGS_MS && !stopping) {
                if (hangingSince == 0L) {
                    hangingSince = now
                    Log.e(TAG, "SENSE hangs")
                    PhoneBridge.buzz(this@SenseService, longArrayOf(0, 600, 200, 600))
                    voice.say(getString(R.string.hanging), "en", 1.0)
                } else if (now - hangingSince > 20_000) {
                    if (TrialService.ms(this@SenseService) != null) TrialService.forbid(this@SenseService)
                    Process.killProcess(Process.myPid())        // the guard says so and starts SENSE again
                }
            } else {
                hangingSince = 0L
            }
            if (!speedDecided && looks() > 20) {               // SENSE runs: now there is time to try the graphics chip
                TrialService.start(this@SenseService)
                bridge?.let { b -> if (TrialService.result(this@SenseService) != null) speedUp(b) }
            }
            bridge?.looked?.let { looked ->
                val speed = (looked - lookedBefore) * 1000.0 / (now - lookedAt)
                lookedBefore = looked
                lookedAt = now
                val searched = bridge?.searched ?: 0
                val ns = bridge?.searchedNs ?: 0L
                Log.i(TAG, String.format(Locale.US, "%.1f pictures a second, objects %.1f times a second, %.0f ms each", speed,
                    (searched - searchedBefore) * speed / maxOf(1, looked - lookedLast), (ns - nsBefore) / 1e6 / maxOf(1, searched - searchedBefore)))
                searchedBefore = searched
                nsBefore = ns
                lookedLast = looked
                screen?.speed(speed)
            }
            if (!speechWasReady && looks() > 5 && SpeechFiles.ready(this@SenseService, "en")) {
                speechWasReady = true
                tell(getString(R.string.speech_ready))
            }
            if (looks() > 5) errands.execute { ears.prepare(if (python("language") != "english") "hi-IN" else "en-IN") }
            main.postDelayed(this, 4000)
        }
    }
    private fun looks() = bridge?.looked ?: 0
    private var speechWasReady = false
    @Volatile private var speedDecided = false
    private var speedingUp = false

    /** Starting the graphics chip takes seconds, so it does not keep the user's questions waiting. */
    private fun speedUp(bridge: PhoneBridge) {
        if (speedingUp) return
        speedingUp = true
        thread(name = "graphics chip") {
            speedDecided = bridge.speedUp()
            main.post { speedingUp = false }
        }
    }
    private var lookedBefore = 0
    private var lookedAt = 0L
    private var lookedLast = 0
    private var searchedBefore = 0
    private var nsBefore = 0L

    private val life = Binder()
    private val toGuard = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, service: IBinder?) {}
        override fun onServiceDisconnected(name: ComponentName?) {}
    }

    private fun guard() {
        val guard = Intent(this, GuardService::class.java)
        bindService(guard, toGuard, Context.BIND_AUTO_CREATE or Context.BIND_IMPORTANT)
        startService(Intent(guard).putExtras(Bundle().apply { putBinder(GuardService.LIFE, life) }))
    }

    fun finish() {
        if (stopping) return
        stopping = true
        voice.hush()
        errands.execute { python("stop") }
    }

    override fun onDestroy() {
        stopping = true
        errands.execute { python("stop") }
        main.removeCallbacks(watchdog)
        try {
            startService(Intent(this, GuardService::class.java).setAction(GuardService.BYE))
        } catch (e: IllegalStateException) {
            Log.w(TAG, "guard", e)
        }
        Crash.safely(this, "guard") { unbindService(toGuard) }
        ears.close()
        motion.stop()
        buttons?.release()
        errands.shutdown()
        camera.shutdown()
        main.postDelayed({ voice.close() }, 4000)               // lets the last sentence end
        awake.release()
        running = null
        preview = null
        screen?.ended()
        super.onDestroy()
    }

    companion object {
        const val TAG = "Sense"
        private const val HANGS_MS = 10_000L
        @Volatile var running: SenseService? = null
            private set
        @Volatile var screen: SenseActivity? = null
        private var preview: Preview? = null
        private var surface: Preview.SurfaceProvider? = null

        /** Where the camera picture is shown, null for nowhere. On the main thread. */
        fun showOn(provider: Preview.SurfaceProvider?) {
            surface = provider
            preview?.setSurfaceProvider(provider)
        }

        @Volatile var lastError = ""

        fun start(context: Context) =
            ContextCompat.startForegroundService(context, Intent(context, SenseService::class.java))
    }
}
