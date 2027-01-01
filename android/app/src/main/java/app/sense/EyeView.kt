package app.sense

import android.content.Context
import android.graphics.SurfaceTexture
import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.GLES20
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import android.view.TextureView
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.widget.FrameLayout
import android.widget.ImageView
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread

/**
 * The living golden eye of the first screen, drawn by the graphics chip (res/raw/opening_eye.glsl).
 *
 * It is only decoration, so it must never stop SENSE from starting: a still picture of the same eye lies under it,
 * and stays when the chip can't draw, is too slow, or the phone is set to show no animations.
 */
class EyeView(context: Context) : FrameLayout(context), TextureView.SurfaceTextureListener {
    private val moving = TextureView(context)
    private val still = ImageView(context)
    private var surface: SurfaceTexture? = null
    private var painter: Painter? = null
    private var awake = false

    init {
        still.setImageResource(R.drawable.opening_eye)
        still.scaleType = ImageView.ScaleType.FIT_CENTER
        addView(still, LayoutParams(MATCH_PARENT, MATCH_PARENT))
        val animations = Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f)
        if (animations > 0f) {
            moving.isOpaque = false
            moving.surfaceTextureListener = this
            addView(moving, LayoutParams(MATCH_PARENT, MATCH_PARENT))
        }
    }

    /** The moving eye is on the screen, and the still one is gone: there must never be two. */
    val moves get() = still.visibility != VISIBLE

    /** Only draws while the first screen is in front: behind it the chip belongs to SENSE's eyes. */
    fun wake() { awake = true; begin() }
    fun rest() { awake = false; end() }

    private fun begin() {
        val to = surface ?: return
        if (awake && painter == null) painter = Painter(to).also { it.start() }
    }

    private fun end() {
        painter?.finish()
        painter = null
    }

    override fun onSurfaceTextureAvailable(s: SurfaceTexture, width: Int, height: Int) { surface = s; begin() }
    override fun onSurfaceTextureSizeChanged(s: SurfaceTexture, width: Int, height: Int) = Unit
    override fun onSurfaceTextureUpdated(s: SurfaceTexture) {
        if (moving.visibility == VISIBLE) still.visibility = INVISIBLE
    }
    override fun onSurfaceTextureDestroyed(s: SurfaceTexture): Boolean {
        end()
        surface = null
        still.visibility = VISIBLE
        return true
    }

    private inner class Painter(private val to: SurfaceTexture) {
        @Volatile private var going = true
        private val code = resources.openRawResource(R.raw.opening_eye).bufferedReader().use { it.readText() }
        private lateinit var run: Thread

        fun start() {
            run = thread(name = "opening eye", priority = Thread.NORM_PRIORITY - 1) {
                try {
                    draw()
                } catch (e: Exception) {
                    Log.w("Sense", "opening eye: still picture", e)
                    post { moving.visibility = INVISIBLE; still.visibility = VISIBLE }
                }
            }
        }

        fun finish() {
            going = false
            run.join(1000)                       // the surface may only go away after the last stroke
        }

        private fun draw() {
            val display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY)
            check(EGL14.eglInitialize(display, IntArray(1), 0, IntArray(1), 0)) { "no display" }
            val found = arrayOfNulls<EGLConfig>(1)
            val count = IntArray(1)
            EGL14.eglChooseConfig(display, intArrayOf(EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT,
                EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8, EGL14.EGL_ALPHA_SIZE, 8,
                EGL14.EGL_NONE), 0, found, 0, 1, count, 0)
            val config = checkNotNull(found[0]) { "no colours" }
            val context = EGL14.eglCreateContext(display, config, EGL14.EGL_NO_CONTEXT,
                intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE), 0)
            var window = EGL14.EGL_NO_SURFACE
            try {
                check(context != EGL14.EGL_NO_CONTEXT) { "no context" }
                window = EGL14.eglCreateWindowSurface(display, config, to, intArrayOf(EGL14.EGL_NONE), 0)
                check(window != EGL14.EGL_NO_SURFACE && EGL14.eglMakeCurrent(display, window, window, context)) { "no surface" }
                val program = prepare()
                val time = GLES20.glGetUniformLocation(program, "t")
                val middle = GLES20.glGetUniformLocation(program, "c")
                val radius = GLES20.glGetUniformLocation(program, "s")
                val width = IntArray(1)
                val height = IntArray(1)
                val started = SystemClock.elapsedRealtime()
                var slow = 0
                var first = true
                while (going) {
                    val now = SystemClock.elapsedRealtime()
                    // as large as the surface really is: Android sets that to the size of the view, whatever was asked for
                    EGL14.eglQuerySurface(display, window, EGL14.EGL_WIDTH, width, 0)
                    EGL14.eglQuerySurface(display, window, EGL14.EGL_HEIGHT, height, 0)
                    GLES20.glViewport(0, 0, width[0], height[0])
                    GLES20.glUniform2f(middle, width[0] / 2f, height[0] / 2f)
                    GLES20.glUniform1f(radius, minOf(width[0], height[0]) * IRIS)
                    GLES20.glUniform1f(time, FIRST_PICTURE + (now - started) / 1000f)
                    GLES20.glDrawArrays(GLES20.GL_TRIANGLES, 0, 3)
                    GLES20.glFinish()
                    if (!going) break
                    check(EGL14.eglSwapBuffers(display, window)) { "picture not shown" }
                    val took = SystemClock.elapsedRealtime() - now
                    if (first) { first = false; Log.i("Sense", "opening eye moves, first picture ${width[0]} x ${height[0]} after $took ms") }
                    slow = if (took > TOO_SLOW_MS) slow + 1 else 0
                    if (slow == 3) { Log.i("Sense", "opening eye: $took ms a picture, so it stands still"); break }
                    Thread.sleep(maxOf(EVERY_MS - took, took, 1))     // never more than half of the chip's time
                }
            } finally {
                EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
                if (window != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(display, window)
                if (context != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(display, context)
                EGL14.eglReleaseThread()         // not eglTerminate: Android's own drawing uses the same display
            }
        }

        /** Loads the picture's code onto the chip. */
        private fun prepare(): Int {
            fun part(kind: Int, text: String) = GLES20.glCreateShader(kind).also {
                GLES20.glShaderSource(it, text)
                GLES20.glCompileShader(it)
                val good = IntArray(1)
                GLES20.glGetShaderiv(it, GLES20.GL_COMPILE_STATUS, good, 0)
                check(good[0] != 0) { GLES20.glGetShaderInfoLog(it) }
            }
            val program = GLES20.glCreateProgram()
            GLES20.glAttachShader(program, part(GLES20.GL_VERTEX_SHADER, "attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }"))
            GLES20.glAttachShader(program, part(GLES20.GL_FRAGMENT_SHADER, code))
            GLES20.glBindAttribLocation(program, 0, "a")
            GLES20.glLinkProgram(program)
            val good = IntArray(1)
            GLES20.glGetProgramiv(program, GLES20.GL_LINK_STATUS, good, 0)
            check(good[0] != 0) { GLES20.glGetProgramInfoLog(program) }
            GLES20.glUseProgram(program)
            val corners = ByteBuffer.allocateDirect(24).order(ByteOrder.nativeOrder()).asFloatBuffer()
            corners.put(floatArrayOf(-1f, -1f, 3f, -1f, -1f, 3f)).position(0)
            GLES20.glEnableVertexAttribArray(0)
            GLES20.glVertexAttribPointer(0, 2, GLES20.GL_FLOAT, false, 0, corners)
            return program
        }
    }

    private companion object {
        const val IRIS = 0.442f                  // radius of the eye in the picture, the rest is its glow
        const val FIRST_PICTURE = 4f             // the moment the still picture shows, so the change can't be seen
        const val EVERY_MS = 33L
        const val TOO_SLOW_MS = 120L
    }
}
