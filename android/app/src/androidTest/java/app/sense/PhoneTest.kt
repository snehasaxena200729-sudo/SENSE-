package app.sense

import android.Manifest
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Rect
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.util.Base64
import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.GrantPermissionRule
import com.chaquo.python.PyException
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread
import kotlin.math.abs

@RunWith(AndroidJUnit4::class)
class PhoneTest {
    @get:Rule val permission: GrantPermissionRule = GrantPermissionRule.grant(
        Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO, Manifest.permission.ACTIVITY_RECOGNITION)

    private val tests = InstrumentationRegistry.getInstrumentation()
    private val app: Context = tests.targetContext
    private val sense: PyObject by lazy { Python.getInstance().getModule("phone_sense") }

    @Before fun models() = Files.unpack(app)

    private fun picture(name: String) = tests.context.assets.open(name).use(BitmapFactory::decodeStream)

    /** The picture as the camera delivers it when the phone is held so that [rotation] turns it upright. */
    private fun asCamera(upright: Bitmap, rotation: Int): Bitmap {
        val back = Matrix().apply { postRotate(-rotation.toFloat()) }
        return Bitmap.createBitmap(upright, 0, 0, upright.width, upright.height, back, false)
            .copy(Bitmap.Config.ARGB_8888, false)
    }

    private fun bytes(b: Bitmap) = ByteBuffer.allocateDirect(b.byteCount).also { b.copyPixelsToBuffer(it); it.rewind() }

    private fun until(seconds: Int, done: () -> Boolean): Boolean {
        val end = SystemClock.elapsedRealtime() + seconds * 1000L
        while (SystemClock.elapsedRealtime() < end) {
            if (done()) return true
            Thread.sleep(80)
        }
        return false
    }

    private fun screenshot(name: String) {
        val folder = File(InstrumentationRegistry.getArguments().getString("additionalTestOutputDir") ?: app.filesDir.path)
        val shot = tests.uiAutomation.takeScreenshot() ?: return
        File(folder, "$name.png").outputStream().use { shot.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    // ------------------------------------------------------------------ the parts
    @Test fun findsWhatPyTorchFinds() {
        val names = Files.names(app, "coco.txt")
        val photo = picture("photo.png")
        val expected = JSONArray(tests.context.assets.open("expected.json").bufferedReader().readText())
        for (make in listOf({ Finder.onnx(app, "yolov8s.onnx", false) }, { Finder.onnx(app, "yolov8s.onnx", true) },
            { LiteEngine(Files.model(app, "yolov8s.tflite"), Finder.WIDTH, Finder.HEIGHT, gpu = false) })) {
            make().use { engine ->
                for (rotation in listOf(0, 90, 180, 270)) {
                    val yolo = Yolo(names, Finder.WIDTH, Finder.HEIGHT)
                    val camera = asCamera(photo, rotation)
                    yolo.prepare(bytes(camera), camera.width, camera.height, camera.rowBytes, rotation)
                    val found = engine.run(yolo.input) { yolo.read(it) }
                    // the model in the app calculates in whole numbers, so it is a little less exact
                    assertTrue("rotation $rotation: $found", abs(found.size - expected.length()) <= 1)
                    for (i in 0 until expected.length()) {
                        val want = expected.getJSONObject(i)
                        val box = want.getJSONArray("box")
                        assertTrue("rotation $rotation: $want not in $found", found.any { d ->
                            d.name == want.getString("name") && abs(d.score - want.getDouble("score")) < 0.15 &&
                                listOf(d.x1, d.y1, d.x2, d.y2).withIndex().all { (k, v) -> abs(v - box.getDouble(k)) < 12 }
                        })
                    }
                }
            }
        }
    }

    /** The distances are the ones the model gives on a computer. */
    @Test fun measuresHowFarThingsAre() {
        val photo = picture("depth.png")
        val rgb = ByteArray(3 * Depth.WIDTH * Depth.HEIGHT)
        for (y in 0 until Depth.HEIGHT) for (x in 0 until Depth.WIDTH) {
            val c = photo.getPixel(x, y)
            for (k in 0 until 3) rgb[3 * (y * Depth.WIDTH + x) + k] = (c shr (16 - 8 * k)).toByte()
        }
        val want = ByteBuffer.wrap(tests.context.assets.open("depth.f32").readBytes()).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
        Depth(Files.model(app, "way.onnx")).use { depth ->
            val found = depth.look(rgb)
            assertEquals(want.remaining(), found.size)
            val wrong = found.indices.map { abs(found[it] - want.get(it)) / want.get(it) }.sorted()
            assertTrue("half of the points are ${wrong[wrong.size / 2]} off", wrong[wrong.size / 2] < 0.05)
            val start = SystemClock.elapsedRealtime()
            repeat(5) { depth.look(rgb) }
            Log.i("Sense", "one look at the way: ${(SystemClock.elapsedRealtime() - start) / 5} ms")
        }
    }

    /** The quick way for a picture that has the model's size already gives the model the same numbers. */
    @Test fun findsSmallThings() {
        val b = picture("small.png")
        val rgb = ByteArray(3 * b.width * b.height)
        val pixels = IntArray(b.width * b.height).also { b.getPixels(it, 0, b.width, 0, 0, b.width, b.height) }
        for (i in pixels.indices) for (c in 0..2) rgb[3 * i + c] = (pixels[i] shr (16 - 8 * c)).toByte()
        val expected = JSONObject(tests.context.assets.open("small.json").bufferedReader().readText())
        val things = Python.getInstance().getModule("phone_scan").get("THINGS")!!.asList().map { it.toString() }
        SmallThings(Files.model(app, "small.onnx")).use { finder ->
            val began = System.nanoTime()
            val found = finder.look(rgb)
            Log.i(TAG, "small things: ${(System.nanoTime() - began) / 1_000_000} ms")
            val places = found.size / (4 + things.size)
            assertEquals(8400, places)
            things.forEachIndexed { i, name ->
                val best = (0 until places).maxOf { found[(4 + i) * places + it] }
                assertEquals(name, expected.getDouble(name), best.toDouble(), 0.05)
            }
        }
    }

    @Test fun quickPictureWorkIsTheSame() {
        val names = Files.names(app, "coco.txt")
        val photo = picture("photo.png")
        val (slow, quick) = List(2) { Yolo(names, Finder.WIDTH, Finder.HEIGHT) }
        assertEquals(Finder.WIDTH * Finder.HEIGHT * 4, bytes(photo).remaining())
        val rgba = ByteArray(bytes(photo).remaining()).also { bytes(photo).get(it) }
        slow.prepare(java.nio.ByteBuffer.wrap(rgba), photo.width, photo.height, photo.width * 4, 0)
        quick.prepared(rgba)
        for (i in 0 until slow.input.capacity()) assertEquals(slow.input.get(i), quick.input.get(i), 1e-6f)
        assertEquals(slow.width to slow.height, quick.width to quick.height)
    }

    @Test fun turningIsMeasuredToTheRight() {
        // held upright, the back camera looks along the horizon: north, then east
        val north = floatArrayOf(1f, 0f, 0f, 0f, 0f, -1f, 0f, 1f, 0f)
        val east = floatArrayOf(0f, 0f, -1f, -1f, 0f, 0f, 0f, 1f, 0f)
        assertEquals(0.0, Motion.heading(north)!!, 0.01)
        assertEquals(90.0, Motion.heading(east)!!, 0.01)
        assertEquals(20.0, Motion.shortest(-340.0), 0.01)
        assertEquals(null, Motion.heading(floatArrayOf(1f, 0f, 0f, 0f, 1f, 0f, 0f, 0f, 1f)))
    }

    /** Fetches the speech models as a new phone does. Then spoken questions, played to SENSE's own ears instead of
     *  the microphone. */
    @Test fun understandsSpokenQuestions() {
        class Recording(name: String) : Speech.Sound {
            private val sound = tests.context.assets.open(name).use { it.readBytes() }
                .let { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer() }
            override fun read(into: ShortArray): Int {
                val n = minOf(into.size, sound.remaining())
                sound.get(into, 0, n)
                return n
            }
            override fun close() {}
        }
        fun plain(s: String) = s.lowercase().replace('ँ', 'ं').filter { it.isLetter() || it.isWhitespace() || it.category.code.startsWith("M") }.trim()
        fun fetched() {
            SpeechFiles.fetch(app)
            assertTrue("the speech files did not come: ${SpeechFiles.MODELS.map { SpeechFiles.percent(app, it.language) }}",
                until(600) { SpeechFiles.MODELS.all { SpeechFiles.ready(app, it.language) } })
            Thread.sleep(500)
        }
        fetched()
        val english = SpeechFiles.file(app, "en")
        val part = File(english.parentFile, "en.part")
        for (damaged in listOf(false, true)) {                  // cut off on the way, and then also with a wrong byte
            assertTrue(english.renameTo(part))
            RandomAccessFile(part, "rw").use { f ->
                f.setLength(f.length() - 5_000_000)
                if (damaged) { f.seek(1000); val b = f.read(); f.seek(1000); f.write(b xor 1) }
            }
            assertEquals(96, SpeechFiles.percent(app, "en"))
            fetched()                                           // only a file with the right checksum gets its name
        }
        Speech(app).use { speech ->
            for (language in listOf("en", "hi")) {
                val questions = tests.context.assets.open("$language.txt").bufferedReader().readLines()
                val right = questions.withIndex().count { (i, question) ->
                    val heard = speech.listen(language, Recording("$language$i.pcm")) { false }
                    Log.i(TAG, "\"$question\" was heard as \"$heard\"")
                    plain(question).replace("where is", "wheres") == plain(heard!!).replace("where is", "wheres")
                }
                // the computer voice speaks a little differently each time, and now and then a word is unclear
                assertTrue("$language: only $right of ${questions.size} understood", right >= questions.size - 1)
            }
            val silence = object : Speech.Sound {
                override fun read(into: ShortArray): Int { into.fill(0); return into.size }
                override fun close() {}
            }
            assertEquals("a silenced microphone", null, speech.listen("en", silence) { false })
        }
    }

    @Test fun sensePythonPassesItsOwnTestsHere() {
        val report = Python.getInstance().getModule("sense_phone").callAttr("check").toString()
        Log.i(TAG, report)
        assertTrue(report, report.contains(" 0 failed") && !report.contains("FAILED") && !report.contains("WRONG"))
    }

    /** People, obstacles, table corners, Hindi and home directions in made-up situations with known right answers. */
    @Test fun tenThousandSituations() {
        val report = Python.getInstance().getModule("phone_cases").callAttr("report", 10_000).toString()
        report.lines().forEach { Log.i(TAG, it) }
        assertTrue(report, Regex("^10000 cases, \\d+ wrong: fine").containsMatchIn(report))
    }

    /** The SOS goes to Telegram from Python. A made-up bot gets a clear "no", which shows that the way there works. */
    @Test fun sosReachesTelegram() {
        try {
            Python.getInstance().getModule("urllib.request").callAttr("urlopen", "https://api.telegram.org/bot0/getMe")
        } catch (e: PyException) {
            Log.i(TAG, "Telegram: ${e.message}")
            assertTrue(e.toString(), "HTTP Error" in e.message.orEmpty())
        }
    }

    // ------------------------------------------------------------------ all of SENSE, with pictures instead of a camera
    @Test fun senseSeesReadsPaysAndKnowsPeople() {
        val folder = File(app.cacheDir, "whole").apply { deleteRecursively(); mkdirs() }
        File(app.filesDir, "models").copyRecursively(File(folder, "models"))
        val voice = Voice(app)
        Log.i(TAG, "voice ready: ${voice.waitUntilReady()} hindi: ${voice.has("hi")}")
        val bridge = PhoneBridge(app, voice, Motion(app)) { null }
        val pictures = listOf("street", "asha", "other", "medicine", "note", "shop").associateWith {
            val b = asCamera(picture("$it.png"), 90)
            Triple(bytes(b), b.width to b.height, b.rowBytes)
        }
        var showing = "street"
        var filming = true
        val camera = thread {
            while (filming) {
                val (rgba, size, stride) = pictures.getValue(showing)
                bridge.camera(rgba, size.first, size.second, stride, 90)
                Thread.sleep(66)
            }
        }
        val run = thread { sense.callAttr("run", bridge, folder.path, 0.75) }
        val heard = ArrayList<String>()
        fun state() = JSONObject(sense.callAttr("state").toString())
        fun said() = state().getJSONArray("said").let { a -> List(a.length()) { a.getString(it) } }
        fun says(seconds: Int, part: String) =
            assertTrue("no \"$part\" in ${said()}", until(seconds) { said().any { part in it } })
        fun ask(question: String, part: String) {
            Log.i(TAG, "asking: $question")
            assertTrue(sense.callAttr("heard", question)!!.toBoolean())
            says(30, part)
            heard += part
        }
        try {
            assertTrue("SENSE did not start: ${state()}", until(120) { state().getBoolean("ready") })
            val from = state().getInt("loops")
            Thread.sleep(5000)
            Log.i(TAG, "SENSE looks at ${(state().getInt("loops") - from) / 5.0} pictures a second here")
            assertFalse(said().toString(), said().first().contains("Face recognition is off"))
            until(30) { state().getInt("loops") > from + 12 }             // a slow emulator needs time to be sure
            ask("what do you see", "4 people")

            showing = "asha"
            Thread.sleep(3000)
            ask("this is asha", "Asha")
            says(30, "Asha is here")
            showing = "medicine"
            Thread.sleep(3000)
            ask("read this", "650")
            ask("when does this expire", "August 2031")
            showing = "note"
            ask("how much is this note", "This is a 500 rupee note")
            showing = "shop"
            ask("scan the qr code", "Sharma Stores")
            assertTrue(until(10) { sense.callAttr("payment").toString().contains("upi://") })
            ask("cancel the payment", "cancelled the payment")
            ask("take me to the kitchen from the main gate", "about 12 steps away")
            ask("stop", "stopped the directions")
            ask("help me", "no guardian contact")
            assertEquals("null", state().get("error").toString())
            val many = Python.getInstance().getModule("phone_cases").callAttr("questions", 2000).toString()
            Log.i(TAG, many)
            assertTrue(many, many.startsWith("questions: 2000 cases") && " 0 wrong" in many.lines().first())
        } finally {
            Log.i(TAG, "said: ${said()}")
            sense.callAttr("stop")
            run.join(30_000)
            filming = false
            camera.join()
        }
        assertFalse("SENSE did not stop", run.isAlive)

        // one reading test counts Python's threads: those of the SENSE that just stopped must be gone
        val threads = Python.getInstance().getModule("threading")
        until(10) { threads.callAttr("active_count").toInt() <= 1 }

        // SENSE's reading tests, now with this phone's Tesseract
        val report = Python.getInstance().getModule("sense_phone").run { callAttr("run_tests", get("READING_TESTS")) }.toString()
        Log.i(TAG, report)
        // Known: with the phone's OpenCV 4.5.1 the made-up small print and shaded card lose a word. The same small
        // print also loses it on a computer with that OpenCV. test_timeout_kills_process needs a read that takes more
        // than 10 ms, and a fast emulator can be quicker. Every other reading test must pass.
        val failed = Regex("FAILED \\S+\\.(\\w+):").findAll(report).map { it.groupValues[1] }.toSet()
        assertTrue(report, !report.contains(" 0 passed") && report.contains(" passed") &&
            failed.all { it == "test_reads_small_text" || it == "test_reads_in_uneven_light" ||
                it == "test_timeout_kills_process" && "NoneType" in report })
        bridge.close()
        voice.close()
    }

    // ------------------------------------------------------------------ how the first page looks
    @Test fun firstPageLooksRight() {
        fun all(v: View): List<View> = listOf(v) + if (v is ViewGroup) (0 until v.childCount).flatMap { all(v.getChildAt(it)) } else listOf()
        fun place(v: View) = IntArray(2).let { v.getLocationOnScreen(it); Rect(it[0], it[1], it[0] + v.width, it[1] + v.height) }
        fun animations(scale: Int) = tests.uiAutomation.executeShellCommand("settings put global animator_duration_scale $scale")
            .let { ParcelFileDescriptor.AutoCloseInputStream(it).use { done -> done.readBytes() } }
        animations(1)                                      // the test phones have them off, and then the eye rightly stands still
        val home = tests.startActivitySync(Intent(app, HomeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        try {
            lateinit var views: List<View>
            tests.runOnMainSync { views = all(home.window.decorView) }
            val eye = views.filterIsInstance<EyeView>().single()
            val moves = until(5) { eye.moves }
            // a slow test phone can still be fading Android's start picture out: the page is there once its lowest line is
            val version = views.filterIsInstance<TextView>().first { it.text.toString() == "SENSE ${BuildConfig.VERSION_NAME}" }
            lateinit var shot: Bitmap
            until(4) {
                shot = tests.uiAutomation.takeScreenshot().copy(Bitmap.Config.ARGB_8888, false)
                place(version).let { r -> (r.left until r.right).any { px -> (r.top until r.bottom).any { Color.green(shot.getPixel(px, it)) > 185 } } }
            }
            val small = ByteArrayOutputStream()            // also into the log: a look at the page without downloading the report
            Bitmap.createScaledBitmap(shot, 360, 360 * shot.height / shot.width, true).compress(Bitmap.CompressFormat.JPEG, 70, small)
            Base64.encodeToString(small.toByteArray(), Base64.NO_WRAP).chunked(3000).forEach { Log.i(TAG, "first page: $it") }

            assertTrue("the eye does not move", moves)
            val (x, y) = place(eye).let { it.centerX() to it.centerY() }
            val side = eye.height
            fun light(dx: Double, dy: Double): Int {        // around a point, measured from the middle of the eye
                var sum = 0
                for (i in -10..10) for (j in -10..10) shot.getPixel(x + (dx * side).toInt() + i * side / 250, y + (dy * side).toInt() + j * side / 250)
                    .let { sum += (Color.red(it) + Color.green(it) + Color.blue(it)) / 3 }
                return sum / 441
            }
            assertTrue("no black pupil in the middle: ${light(0.0, 0.0)}", light(0.0, 0.0) < 25)
            for ((dx, dy) in listOf(-1 to -1, 1 to -1, -1 to 1, 1 to 1)) {     // a second, smaller eye puts its black pupil here
                val found = light(dx / 6.0, dy / 6.0)
                assertTrue("no gold at $dx, $dy of the eye: $found", found > 50)
            }

            fun named(id: Int) = views.filterIsInstance<TextView>().first { it.text.toString() == app.getString(id) }
            val guardian = named(R.string.guardian)
            val check = named(R.string.phone_check)
            assertEquals("the two buttons are not on one line", place(guardian).top, place(check).top)
            assertEquals("the two buttons are not equally high", guardian.height, check.height)
            for (b in listOf(guardian, check)) {
                val seen = Rect()
                assertTrue("${b.text} is cut off: $seen of ${place(b)}", b.getGlobalVisibleRect(seen) && seen.height() == b.height && seen.width() == b.width)
            }

            val name = place(named(R.string.app_name))
            val letters = (name.left until name.right).filter { px -> (name.top until name.bottom step 3).any { Color.blue(shot.getPixel(px, it)) > 190 } }
            val off = (letters.first() + letters.last()) / 2 - shot.width / 2
            assertTrue("SENSE is $off dots off the middle", abs(off) <= shot.width / 90)
        } finally {
            tests.runOnMainSync { home.finish() }            // before it starts SENSE by itself
            animations(0)
        }
    }

    // ------------------------------------------------------------------ the app itself, with the emulator's camera
    @Test fun appRunsAlsoBehindOtherApps() {
        val home = tests.startActivitySync(Intent(app, HomeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        Thread.sleep(1500)
        screenshot("1-start")
        assertTrue("SENSE did not start by itself", until(20) { SenseService.running != null && SenseService.screen != null })
        val service = SenseService.running!!
        assertTrue("not ready: ${SenseService.lastError}", until(120) {
            service.bridge != null && service.state().getBoolean("ready")
        })
        assertTrue("no pictures", until(20) { service.bridge!!.pictures > 10 })
        Thread.sleep(4000)
        screenshot("2-sense")

        payTwoHundred(service)

        tests.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_HOME)
        Thread.sleep(3000)
        val loops = service.state().getInt("loops")
        val pictures = service.bridge!!.pictures
        // a busy test machine looks at less than one picture a second
        assertTrue("stopped behind another app", until(20) { service.state().getInt("loops") > loops + 5 &&
            service.bridge!!.pictures > pictures + 5 })

        val guardian = tests.startActivitySync(Intent(app, GuardianActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) as GuardianActivity
        var title = ""
        until(40) { tests.runOnMainSync { title = guardian.page.title.orEmpty() }; title.contains("sense", true) }
        Log.i(TAG, "guardian page: $title")
        Thread.sleep(6000)
        screenshot("3-guardian")
        assertTrue("guardian page: $title", title.contains("sense", true))
        tests.runOnMainSync { guardian.finish() }

        service.finish()
        assertTrue("SENSE did not end", until(40) { SenseService.running == null })
        assertNotNull(home)
        tests.runOnMainSync { home.finish() }
    }

    /** "Pay 200", the shop's code, a double tap: a payment app (UpiApp.java, made for this test) opens with the 200. */
    private fun payTwoHundred(service: SenseService) {
        fun said() = service.state().getJSONArray("said").let { a -> List(a.length()) { a.getString(it) } }
        assertTrue(sense.callAttr("heard", "pay 200")!!.toBoolean())
        assertTrue("${said()}", until(40) { said().any { "Okay, 200 rupees" in it } })
        val b = asCamera(Bitmap.createScaledBitmap(picture("open_shop.png"), 960, 1280, true), 90)   // as large as the emulator's
        val rgba = bytes(b)
        val bridge = service.bridge!!
        fun show() = bridge.camera(rgba, b.width, b.height, b.rowBytes, 90)
        bridge.testPictures = true
        assertTrue("the code was not read: ${said()}", until(90) {
            show()
            sense.callAttr("payment").toString().contains("upi://")
        })
        assertTrue("${said()}", until(40) { show(); said().any { "filled in 200 rupees" in it } })
        service.doubleTap()
        fun shown(node: android.view.accessibility.AccessibilityNodeInfo?): List<String> =
            if (node == null) emptyList() else listOfNotNull(node.text?.toString()) + (0 until node.childCount).flatMap { shown(node.getChild(it)) }
        var words = emptyList<String>()
        assertTrue("no payment app opened: $words ${said()}", until(20) {
            words = shown(tests.uiAutomation.rootInActiveWindow)
            words.any { it.startsWith("PAY upi://pay") }
        })
        Log.i(TAG, "payment app: $words")
        screenshot("4-payment-app")
        assertTrue("$words", words.any { "ashastore" in it && Regex("am=200(\\.00)?(&|$)").containsMatchIn(it) })
        assertTrue("${said()}", until(40) { show(); said().any { "UPI app is opening" in it } })
        bridge.testPictures = false
        tests.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)
        Thread.sleep(2000)
    }

    private companion object {
        const val TAG = "PhoneTest"
    }
}
