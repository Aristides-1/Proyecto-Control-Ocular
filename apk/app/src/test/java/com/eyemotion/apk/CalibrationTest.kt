package com.eyemotion.apk

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CalibrationTest {

    private fun headSignal(targetX: Float, targetY: Float): Pair<Float, Float> {
        val rawX = -(targetX - 0.5f) * 0.5f
        val rawY = (targetY - 0.5f) * 0.35f + 0.05f
        return rawX to rawY
    }

    private fun calibrated(): Calibration {
        val calibration = Calibration()
        for ((index, target) in Calibration.TARGETS.withIndex()) {
            val (rawX, rawY) = headSignal(target.nx, target.ny)
            repeat(10) { calibration.addSample(index, rawX, rawY) }
        }
        assertTrue(calibration.finish())
        return calibration
    }

    @Test
    fun mapsHeadSignalBackToScreenTargets() {
        val calibration = calibrated()
        for (target in Calibration.TARGETS) {
            val (rawX, rawY) = headSignal(target.nx, target.ny)
            val (mx, my) = calibration.map(rawX, rawY)
            assertEquals(target.nx, mx, 0.02f)
            assertEquals(target.ny, my, 0.02f)
        }
    }

    @Test
    fun keepsWorkingAfterUserMovesOrLeans() {
        val calibration = calibrated()
        val screenX = 0.75f
        val screenY = 0.25f
        val (rawX, rawY) = headSignal(screenX, screenY)
        val shiftedX = rawX + 0.08f
        val (mx, my) = calibration.map(shiftedX, rawY)
        assertEquals(screenX + 0.08f / -0.4f * 0.8f, mx, 0.02f)
        assertEquals(screenY, my, 0.001f)
    }

    @Test
    fun failsWhenATargetHasNoSamples() {
        val calibration = Calibration()
        for ((index, target) in Calibration.TARGETS.withIndex()) {
            if (index == 3) continue
            val (rawX, rawY) = headSignal(target.nx, target.ny)
            calibration.addSample(index, rawX, rawY)
        }
        assertFalse(calibration.finish())
    }

    @Test
    fun clampsOutputToScreen() {
        val calibration = calibrated()
        val extremes = listOf(
            calibration.map(-10f, -10f),
            calibration.map(10f, 10f),
            calibration.map(-10f, 10f),
            calibration.map(10f, -10f)
        )
        for ((x, y) in extremes) {
            assertTrue(x in 0f..1f)
            assertTrue(y in 0f..1f)
        }
    }
}
