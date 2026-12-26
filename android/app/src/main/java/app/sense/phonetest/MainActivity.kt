package app.sense.phonetest

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.util.Log
import android.util.Size
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.chaquo.python.Python
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Locale
import java.util.concurrent.Executors

/**
 * Step 1 of the mobile app plan: does SENSE run on this phone, and how fast?
 * The camera feeds the ONNX object model; SENSE's own Python makes the sentence; Android says it.
 */
class MainActivity : AppCompatActivity() {
    private val camera = Executors.newSingleThreadExecutor()    // object finding, one picture at a time
    private val worker = Executors.newSingleThreadExecutor()    // Python and the full check
    private lateinit var boxes: BoxesView
    private lateinit var status: TextView
    private lateinit var result: TextView
    private lateinit var checkButton: Button
    private lateinit var shareButton: Button
    private var voice: TextToSpeech? = null
    private var voiceReady = false

    private val names by lazy { assets.open("coco.txt").bufferedReader().readLines().filter { it.isNotBlank() } }
    private var live: Pair<Engine, Yolo>? = null
    @Volatile private var lastFound = Triple(emptyList<Detection>(), 1, 1)
    @Volatile private var checking = false
    private val recent = ArrayDeque<Long>()

    private val askCamera = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) startCamera() else status.text = "SENSE needs the camera. Allow it in Settings, Apps, SENSE phone test."
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        voice = TextToSpeech(this) { voiceReady = it == TextToSpeech.SUCCESS }
        buildScreen()
        if (reportFile().exists()) showReport(reportFile().readText())
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            startCamera()
        } else {
            askCamera.launch(Manifest.permission.CAMERA)
        }
    }

    private val preview by lazy { PreviewView(this) }

    private fun buildScreen() {
        val pad = (12 * resources.displayMetrics.density).toInt()
        boxes = BoxesView(this)
        preview.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        val picture = FrameLayout(this).apply {
            addView(preview, MATCH_PARENT, MATCH_PARENT)
            addView(boxes, MATCH_PARENT, MATCH_PARENT)
        }
        status = label(18f, "Starting the camera")
        result = label(15f, "").apply { setTextIsSelectable(true) }
        val seeButton = button(R.string.see, 24f) { answer(hindi = false) }
        val hindiButton = button(R.string.see_hindi, 20f) { answer(hindi = true) }
        checkButton = button(R.string.check, 18f) { fullCheck() }
        shareButton = button(R.string.share, 18f) { share() }.apply { visibility = View.GONE }
        val controls = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
            listOf(status, seeButton, hindiButton, checkButton, shareButton, result).forEach {
                addView(it, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            }
        }
        val screen = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.BLACK)
            addView(picture, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(ScrollView(context).apply { addView(controls) }, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        }
        ViewCompat.setOnApplyWindowInsetsListener(screen) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        setContentView(screen)
    }

    private fun label(size: Float, words: String) = TextView(this).apply {
        text = words; textSize = size; setTextColor(Color.WHITE)
    }

    private fun button(words: Int, size: Float, action: () -> Unit) = Button(this).apply {
        setText(words); textSize = size; isAllCaps = false
        minHeight = (64 * resources.displayMetrics.density).toInt()
        setOnClickListener { action() }
    }

    // ------------------------------------------------------------------ live camera
    private fun startCamera() {
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            try {
                val provider = future.get()
                val size = ResolutionSelector.Builder().setResolutionStrategy(ResolutionStrategy(
                    Size(640, 480), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build()
                val analysis = ImageAnalysis.Builder()
                    .setResolutionSelector(size)
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)   // never fall behind
                    .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                    .build()
                analysis.setAnalyzer(camera, ::look)
                val view = Preview.Builder().setResolutionSelector(size).build()
                view.surfaceProvider = preview.surfaceProvider
                provider.unbindAll()
                provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, view, analysis)
            } catch (e: Exception) {
                Log.e(TAG, "camera", e)
                status.text = "The camera did not start: ${e.message}"
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun look(image: ImageProxy) {
        image.use {
            if (checking) return
            try {
                val (engine, yolo) = live ?: (OnnxEngine(modelFile("yolov8s.onnx"), 640) to Yolo(names, 640))
                    .also { live = it }
                val plane = image.planes[0]
                val t0 = System.nanoTime()
                yolo.prepare(plane.buffer, image.width, image.height, plane.rowStride, image.imageInfo.rotationDegrees)
                val found = engine.run(yolo.input) { yolo.read(it, engine.boxScale) }
                val t1 = System.nanoTime()
                lastFound = Triple(found, yolo.width, yolo.height)
                recent.addLast(t1)
                while (recent.size > 1 && t1 - recent.first() > 3_000_000_000L) recent.removeFirst()
                val fps = if (recent.size > 1) (recent.size - 1) * 1e9 / (t1 - recent.first()) else 0.0
                val words = String.format(Locale.US, "%.1f pictures a second (%d ms each)", fps, (t1 - t0) / 1_000_000)
                runOnUiThread {
                    status.text = words
                    boxes.show(found, yolo.width, yolo.height)
                }
            } catch (e: Throwable) {
                Log.e(TAG, "object finding", e)
                runOnUiThread { status.text = "Object finding failed: $e" }
            }
        }
    }

    /** ONNX Runtime opens a file, not an asset. Copied again after an app update. */
    private fun modelFile(name: String): String {
        val folder = File(filesDir, "models-${BuildConfig.VERSION_CODE}").apply { mkdirs() }
        val file = File(folder, name)
        if (!file.exists()) {
            val part = File(folder, "$name.part")
            assets.open(name).use { from -> part.outputStream().use { from.copyTo(it) } }
            check(part.renameTo(file)) { "could not save $name" }
        }
        return file.path
    }

    // ------------------------------------------------------------------ "What do you see?"
    private fun answer(hindi: Boolean) {
        val (found, w, h) = lastFound
        worker.execute {
            try {
                val t0 = System.nanoTime()
                val list = JSONArray()
                for (d in found) list.put(JSONObject().put("name", d.name).put("score", d.score.toDouble())
                    .put("box", JSONArray(listOf(d.x1, d.y1, d.x2, d.y2).map { it.toDouble() })))
                val reply = JSONObject(Python.getInstance().getModule("sense_phone")
                    .callAttr("describe", list.toString(), w, h, hindi).toString())
                Log.i(TAG, "answer in ${(System.nanoTime() - t0) / 1_000_000} ms")
                runOnUiThread { say(reply.getString("text"), reply.getString("language")) }
            } catch (e: Throwable) {
                Log.e(TAG, "answer", e)
                runOnUiThread { result.text = "SENSE's Python failed: $e" }
            }
        }
    }

    private fun say(words: String, language: String) {
        result.text = words
        val tts = voice
        if (tts == null || !voiceReady) {
            result.append("\n(No voice is installed on this phone.)")
            return
        }
        val support = tts.setLanguage(if (language == "hi") Locale("hi", "IN") else Locale("en", "IN"))
        if (support < TextToSpeech.LANG_AVAILABLE) result.append("\n(This phone has no $language voice installed.)")
        tts.speak(words, TextToSpeech.QUEUE_FLUSH, null, "answer")
    }

    // ------------------------------------------------------------------ the full check
    private fun fullCheck() {
        if (checking) return
        checking = true
        checkButton.isEnabled = false
        shareButton.visibility = View.GONE
        worker.execute {
            val report = StringBuilder()
            fun line(words: String) {
                report.append(words).append('\n')
                reportFile().writeText(report.toString())     // kept even if the next part crashes
            }
            var part = 0
            fun next(what: String) {
                val soFar = "Please wait and keep this app open. Part ${++part} of ${VARIANTS.size + 1}: $what\n\n$report"
                runOnUiThread { showReport(soFar) }
            }
            line("SENSE phone test ${BuildConfig.VERSION_NAME}")
            line("${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}, ${Build.SUPPORTED_ABIS.first()}")
            // Speed first: it is the answer we need most. The graphics chip goes last, see VARIANTS.
            for (v in VARIANTS.dropLast(1)) { next(v.label); line(speed(v)) }
            next("SENSE's own checks")
            line(try {
                Python.getInstance().getModule("sense_phone").callAttr("check").toString()
            } catch (e: Throwable) {
                Log.e(TAG, "python check", e)
                "SENSE's Python FAILED: $e"
            })
            VARIANTS.last().let { next(it.label); line(speed(it)) }
            line(FINISHED)
            checking = false
            runOnUiThread {
                checkButton.isEnabled = true
                say("The check has finished. Please share the result.", "en")
                showReport(report.toString())
            }
        }
    }

    private fun speed(v: Variant): String = try {
        v.open(modelFile(v.file)).use { engine ->
            val yolo = Yolo(names, engine.size)
            repeat(5) { engine.run(yolo.input) { } }
            val times = LongArray(30) {
                val t = System.nanoTime()
                engine.run(yolo.input) { yolo.read(it, engine.boxScale) }
                System.nanoTime() - t
            }.sorted().map { it / 1e6 }
            String.format(Locale.US, "%s: %.0f ms, slowest %.0f ms", v.label, times[15], times.last())
        }
    } catch (e: Throwable) {
        Log.e(TAG, v.label, e)
        "${v.label} FAILED: ${e.message}"
    }

    internal fun statusText() = status.text.toString()

    private fun reportFile() = File(filesDir, "report.txt")

    private fun showReport(words: String) {
        result.text = words
        // Sharing halfway through would send a report with the results missing.
        shareButton.visibility = if (checking) View.GONE else View.VISIBLE
    }

    private fun share() {
        val saved = reportFile().readText()
        val words = if (FINISHED in saved) saved else saved + "The check stopped before the end.\n"
        val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, words)
        startActivity(Intent.createChooser(send, getString(R.string.share)))
    }

    override fun onDestroy() {
        super.onDestroy()
        camera.execute { live?.first?.close(); live = null }
        camera.shutdown()
        worker.shutdown()
        voice?.shutdown()
    }

    private companion object {
        const val TAG = "SensePhoneTest"
        const val FINISHED = "Finished."
        val VARIANTS = listOf(
            Variant("Normal model, ONNX", "yolov8s.onnx") { OnnxEngine(it, 640) },
            Variant("Normal model, ONNX with XNNPACK", "yolov8s.onnx") { OnnxEngine(it, 640, xnnpack = true) },
            Variant("Normal model, ONNX, smaller pictures (480)", "yolov8s.onnx") { OnnxEngine(it, 480) },
            Variant("Small model, ONNX", "yolov8n.onnx") { OnnxEngine(it, 640) },
            Variant("Normal model, LiteRT", "yolov8s.tflite") { LiteEngine(it, 640, gpu = false) },
            // last: a graphics driver can crash the app, and the lines above are already saved
            Variant("Normal model, LiteRT on the graphics chip", "yolov8s.tflite") { LiteEngine(it, 640, gpu = true) },
        )
    }

    private class Variant(val label: String, val file: String, val open: (String) -> Engine)
}
