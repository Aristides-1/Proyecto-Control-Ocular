package com.eyemotion.apk

import android.content.Context
import kotlin.math.abs

data class CalibrationTarget(val nx: Float, val ny: Float)

class Calibration {

    private val samples = Array(TARGETS.size) { ArrayList<FloatArray>() }

    var fitted: Boolean = false
        private set

    private var centerX = 0.0f
    private var centerY = 0.0f
    private var gainX = 1.0f
    private var gainY = 1.0f

    @Synchronized
    fun clear() {
        samples.forEach { it.clear() }
        fitted = false
        centerX = 0.0f
        centerY = 0.0f
        gainX = 1.0f
        gainY = 1.0f
    }

    @Synchronized
    fun addSample(index: Int, rawX: Float, rawY: Float) {
        if (index in samples.indices) samples[index].add(floatArrayOf(rawX, rawY))
    }

    @Synchronized
    fun sampleCount(index: Int): Int = samples.getOrNull(index)?.size ?: 0

    @Synchronized
    fun clearSamples(index: Int) {
        samples.getOrNull(index)?.clear()
    }

    @Synchronized
    fun finish(): Boolean {
        val means = ArrayList<FloatArray>(samples.size)
        for (list in samples) {
            if (list.isEmpty()) return false
            var sx = 0.0f
            var sy = 0.0f
            for (value in list) {
                sx += value[0]
                sy += value[1]
            }
            means.add(floatArrayOf(sx / list.size, sy / list.size))
        }

        val center = means[0]
        val left = means[1]
        val right = means[2]
        val top = means[3]
        val bottom = means[4]

        var rangeX = right[0] - left[0]
        var rangeY = bottom[1] - top[1]
        if (abs(rangeX) < MIN_RANGE) rangeX = if (rangeX >= 0f) MIN_RANGE else -MIN_RANGE
        if (abs(rangeY) < MIN_RANGE) rangeY = if (rangeY >= 0f) MIN_RANGE else -MIN_RANGE

        val spanX = TARGETS[2].nx - TARGETS[1].nx
        val spanY = TARGETS[4].ny - TARGETS[3].ny
        centerX = center[0]
        centerY = center[1]
        gainX = spanX / rangeX
        gainY = spanY / rangeY
        fitted = true
        return true
    }

    @Synchronized
    fun map(rawX: Float, rawY: Float): Pair<Float, Float> {
        if (!fitted) return rawX.coerceIn(0f, 1f) to rawY.coerceIn(0f, 1f)
        val fx = 0.5f + (rawX - centerX) * gainX
        val fy = 0.5f + (rawY - centerY) * gainY
        return fx.coerceIn(0f, 1f) to fy.coerceIn(0f, 1f)
    }

    @Synchronized
    fun save(context: Context) {
        val value = listOf(centerX, centerY, gainX, gainY).joinToString(",")
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY, value).apply()
    }

    @Synchronized
    fun load(context: Context) {
        val value = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY, null) ?: return
        val parts = value.split(",").mapNotNull { it.toFloatOrNull() }
        if (parts.size != 4) return
        centerX = parts[0]
        centerY = parts[1]
        gainX = parts[2]
        gainY = parts[3]
        fitted = true
    }

    companion object {
        private const val PREFS = "eye_motion_prefs"
        private const val KEY = "head_calibration"

        const val SETTLE_MS = 1000L
        const val COLLECT_MS = 800L
        const val MIN_RANGE = 0.02f

        val TARGETS = listOf(
            CalibrationTarget(0.5f, 0.5f),
            CalibrationTarget(0.1f, 0.5f),
            CalibrationTarget(0.9f, 0.5f),
            CalibrationTarget(0.5f, 0.12f),
            CalibrationTarget(0.5f, 0.88f)
        )
    }
}
