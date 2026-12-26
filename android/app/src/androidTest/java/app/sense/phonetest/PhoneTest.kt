package app.sense.phonetest

import android.Manifest
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Log
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.GrantPermissionRule
import com.chaquo.python.Python
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.nio.ByteBuffer
import kotlin.math.abs

@RunWith(AndroidJUnit4::class)
class PhoneTest {
    @get:Rule val permission: GrantPermissionRule = GrantPermissionRule.grant(Manifest.permission.CAMERA)

    private val app: Context = InstrumentationRegistry.getInstrumentation().targetContext
    private val test: Context = InstrumentationRegistry.getInstrumentation().context
    private val names = app.assets.open("coco.txt").bufferedReader().readLines().filter { it.isNotBlank() }

    private fun model(name: String) = File(app.cacheDir, name).also { file ->
        app.assets.open(name).use { from -> file.outputStream().use { from.copyTo(it) } }
    }.path

    /** The photo as the camera delivers it when the phone is held so that [rotation] turns it upright. */
    private fun cameraBytes(rotation: Int): Triple<ByteBuffer, Int, Int> {
        val upright = BitmapFactory.decodeStream(test.assets.open("photo.png"))
        val back = android.graphics.Matrix().apply { postRotate(-rotation.toFloat()) }
        val turned = Bitmap.createBitmap(upright, 0, 0, upright.width, upright.height, back, false)
            .copy(Bitmap.Config.ARGB_8888, false)
        val bytes = ByteBuffer.allocateDirect(turned.byteCount)
        turned.copyPixelsToBuffer(bytes)
        return Triple(bytes, turned.width, turned.height)
    }

    private fun checkAgainstPyTorch(engine: Engine, rotation: Int) {
        val yolo = Yolo(names, engine.size)
        val (bytes, w, h) = cameraBytes(rotation)
        yolo.prepare(bytes, w, h, w * 4, rotation)
        val found = engine.run(yolo.input) { yolo.read(it, engine.boxScale) }
        val expected = JSONArray(test.assets.open("expected.json").bufferedReader().readText())
        Log.i("PhoneTest", "rotation $rotation: $found")
        assertEquals("rotation $rotation: $found", expected.length(), found.size)
        for (i in 0 until expected.length()) {
            val want = expected.getJSONObject(i)
            val box = want.getJSONArray("box")
            assertTrue("rotation $rotation: $want not in $found", found.any { d ->
                d.name == want.getString("name") && abs(d.score - want.getDouble("score")) < 0.02 &&
                    listOf(d.x1, d.y1, d.x2, d.y2).withIndex().all { (k, v) -> abs(v - box.getDouble(k)) < 2 }
            })
        }
    }

    @Test fun onnxFindsWhatPyTorchFinds() {
        OnnxEngine(model("yolov8s.onnx"), 640).use { e -> listOf(0, 90, 180, 270).forEach { checkAgainstPyTorch(e, it) } }
    }

    @Test fun onnxWithXnnpackFindsWhatPyTorchFinds() {
        OnnxEngine(model("yolov8s.onnx"), 640, xnnpack = true).use { checkAgainstPyTorch(it, 90) }
    }

    @Test fun liteRtFindsWhatPyTorchFinds() {
        LiteEngine(model("yolov8s.tflite"), 640, gpu = false).use { checkAgainstPyTorch(it, 90) }
    }

    @Test fun smallerPicturesAndSmallModelRun() {
        for (e in listOf(OnnxEngine(model("yolov8s.onnx"), 480), OnnxEngine(model("yolov8n.onnx"), 640))) e.use {
            val yolo = Yolo(names, e.size)
            val (bytes, w, h) = cameraBytes(90)
            yolo.prepare(bytes, w, h, w * 4, 90)
            val found = e.run(yolo.input) { yolo.read(it, e.boxScale) }
            assertTrue("$found", found.any { it.name == "bus" } && found.any { it.name == "person" })
        }
    }

    @Test fun senseMakesTheSentence() {
        val sense = Python.getInstance().getModule("sense_phone")
        val chair = """[{"name": "chair", "score": 0.9, "box": [10, 100, 150, 400]}]"""
        val english = JSONObject(sense.callAttr("describe", chair, 480, 640, false).toString()).getString("text")
        assertTrue(english, english.startsWith("Currently, I see a chair on your left"))
        val none = JSONObject(sense.callAttr("describe", "[]", 480, 640, false).toString()).getString("text")
        assertEquals("I do not see any familiar objects or people right now.", none)
    }

    @Test fun sensePythonPassesItsOwnTestsHere() {
        val report = Python.getInstance().getModule("sense_phone").callAttr("check").toString()
        Log.i("PhoneTest", report)
        assertTrue(report, report.contains(" 0 failed") && !report.contains("FAILED") && !report.contains("WRONG"))
    }

    @Test fun appOpensAndFindsObjectsLive() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            var words = ""
            for (i in 0 until 60) {
                Thread.sleep(1000)
                scenario.onActivity { words = it.statusText() }
                if ("pictures a second" in words || "failed" in words || "did not start" in words) break
            }
            assertTrue(words, "pictures a second" in words)
        }
    }
}
