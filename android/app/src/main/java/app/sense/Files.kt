package app.sense

import android.content.Context
import java.io.File

/** The models come inside the app. Most native code opens files, not assets, so they are copied out once per app
 *  version. The big speech models are not in the app: see SpeechFiles.kt. */
object Files {
    private val FACES_AND_ROOMS = listOf("face_detection_yunet_2023mar.onnx", "face_recognition_sface_2021dec.onnx",
        "image_classification_mobilenetv2_2022apr.onnx")

    /** SENSE's own folder: what it learns, and models/ where its Python looks for them. */
    fun folder(context: Context): File = context.filesDir

    @Synchronized
    fun unpack(context: Context) {
        val done = File(context.filesDir, "unpacked")
        val version = BuildConfig.VERSION_CODE.toString()
        if (done.exists() && done.readText() == version) return
        for (name in FACES_AND_ROOMS + "yolov8s.onnx" + "yolov8n-oiv7.onnx" + "yolov8s.tflite" + "way.onnx" +
                "small.onnx") copy(context, name, "models/$name")
        copy(context, "eng.traineddata", "tessdata/eng.traineddata")
        done.writeText(version)
    }

    fun model(context: Context, name: String): String = File(context.filesDir, "models/$name").path

    /** The word pieces of a speech model. */
    @Synchronized
    fun words(context: Context, language: String): String {
        copy(context, "speech/$language.txt", "speech/$language.txt")
        return File(context.filesDir, "speech/$language.txt").path
    }

    fun names(context: Context, file: String): List<String> =
        context.assets.open(file).bufferedReader().readLines().filter { it.isNotBlank() }

    private fun copy(context: Context, asset: String, to: String) {
        val file = File(context.filesDir, to)
        file.parentFile!!.mkdirs()
        val part = File("${file.path}.${android.os.Process.myPid()}.part")     // the phone check is a process of its own
        context.assets.open(asset).use { from -> part.outputStream().use { from.copyTo(it) } }
        check(part.renameTo(file)) { "could not save $asset" }
    }
}
