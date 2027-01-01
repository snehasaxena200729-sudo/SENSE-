package app.sense

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import kotlin.math.atan2
import kotlin.math.hypot

/** Turning (gyroscope) and steps, for directions and for remembering where things are. */
class Motion(context: Context) : SensorEventListener {
    private val sensors = context.getSystemService(SensorManager::class.java)!!
    private val turning = sensors.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR)
    private val compass = sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
    private val walking = sensors.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR)
    private val matrix = FloatArray(9)
    private var last = Double.NaN

    /** Degrees turned since the start, more = to the right. Not limited to 360. */
    @Volatile var turned = Double.NaN
        private set
    /** Where the back camera looks: degrees clockwise from north. NaN = no compass, or it has not settled yet. */
    @Volatile var north = Double.NaN
        private set
    /** How the phone is held, as Android's rotation matrix. Empty = not known. */
    @Volatile var pose = FloatArray(0)
        private set
    @Volatile var steps = -1
        private set

    fun start(mayCountSteps: Boolean) {
        turning?.let { sensors.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME) }
        compass?.let { sensors.registerListener(this, it, SensorManager.SENSOR_DELAY_UI) }
        if (mayCountSteps && walking != null && sensors.registerListener(this, walking, SensorManager.SENSOR_DELAY_NORMAL)) {
            steps = 0
        }
    }

    fun stop() = sensors.unregisterListener(this)

    override fun onSensorChanged(event: SensorEvent) {
        if (event.sensor.type == Sensor.TYPE_STEP_DETECTOR) {
            steps++
            return
        }
        if (event.sensor.type == Sensor.TYPE_ROTATION_VECTOR) {
            val r = FloatArray(9)
            SensorManager.getRotationMatrixFromVector(r, event.values)
            north = if (event.accuracy == SensorManager.SENSOR_STATUS_UNRELIABLE) Double.NaN else heading(r) ?: north
            return
        }
        SensorManager.getRotationMatrixFromVector(matrix, event.values)
        pose = matrix.clone()
        heading(matrix)?.let { now ->
            turned = if (last.isNaN()) 0.0 else turned + shortest(now - last)
            last = now
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    companion object {
        /** Where the back camera looks, in degrees clockwise seen from above. Null when it looks at the floor or ceiling. */
        fun heading(r: FloatArray): Double? {
            val x = -r[2].toDouble()
            val y = -r[5].toDouble()
            return if (hypot(x, y) < 0.3) null else Math.toDegrees(atan2(x, y))
        }

        fun shortest(d: Double) = ((d + 180) % 360 + 360) % 360 - 180
    }
}
