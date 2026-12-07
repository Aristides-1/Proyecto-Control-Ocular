package com.eyemotion.apk

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.os.SystemClock
import android.util.AttributeSet
import android.view.View
import kotlin.math.sin

class GazeOverlayView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null
) : View(context, attrs) {

    private val density = resources.displayMetrics.density
    private val scaledDensity = density * resources.configuration.fontScale

    private val zonePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 2f * density
    }
    private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
    }
    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textSize = 14f * scaledDensity
        typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
    }
    private val smallTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textSize = 11f * scaledDensity
        typeface = Typeface.create(Typeface.DEFAULT, Typeface.NORMAL)
    }
    private val gazePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.WHITE
    }
    private val gazeRingPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 3f * density
        color = Color.argb(220, 52, 152, 219)
    }
    private val targetPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 4f * density
        color = Color.argb(255, 46, 204, 113)
    }
    private val targetFillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.argb(140, 46, 204, 113)
    }
    private val statusBgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.argb(140, 0, 0, 0)
    }
    private val rect = RectF()

    private var zones: List<ZoneRect> = emptyList()
    private var gazeX: Float? = null
    private var gazeY: Float? = null
    private var activeZone: Int? = null
    private var dwellProgress = 0f
    private var status: String = ""
    private var showZones = true
    private var calibrating = false
    private var calibrationIndex = 0
    private var calibrationTotal = 0
    private var calibrationTarget: CalibrationTarget? = null
    private var calibrationProgress = 0f

    fun setZones(value: List<ZoneRect>) {
        zones = value
        invalidate()
    }

    fun setShowZones(value: Boolean) {
        showZones = value
        invalidate()
    }

    fun setGaze(x: Float?, y: Float?) {
        gazeX = x
        gazeY = y
        invalidate()
    }

    fun setDwell(zone: Int?, progress: Float) {
        activeZone = zone
        dwellProgress = progress.coerceIn(0f, 1f)
        invalidate()
    }

    fun setStatus(value: String) {
        status = value
        invalidate()
    }

    fun setCalibrationState(
        active: Boolean,
        index: Int = 0,
        total: Int = 0,
        target: CalibrationTarget? = null,
        progress: Float = 0f
    ) {
        calibrating = active
        calibrationIndex = index
        calibrationTotal = total
        calibrationTarget = target
        calibrationProgress = progress.coerceIn(0f, 1f)
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return

        if (showZones && !calibrating) {
            drawZones(canvas)
        }

        gazeX?.let { gx ->
            gazeY?.let { gy ->
                val x = gx.coerceIn(0f, w)
                val y = gy.coerceIn(0f, h)
                canvas.drawCircle(x, y, 22f * density, gazeRingPaint)
                canvas.drawCircle(x, y, 9f * density, gazePaint)
            }
        }

        if (calibrating) {
            drawCalibration(canvas, w, h)
        }

        if (status.isNotEmpty()) {
            drawStatus(canvas, status)
        }
    }

    private fun drawZones(canvas: Canvas) {
        for (zone in zones) {
            val color = GazeZones.ZONE_COLORS[zone.index % GazeZones.ZONE_COLORS.size]
            rect.set(zone.left, zone.top, zone.right, zone.bottom)
            if (zone.index == activeZone) {
                fillPaint.color = color
                fillPaint.alpha = 45
                canvas.drawRect(rect, fillPaint)
                zonePaint.strokeWidth = 4f * density
            } else {
                zonePaint.strokeWidth = 1.5f * density
            }
            zonePaint.color = color
            canvas.drawRect(rect, zonePaint)

            textPaint.color = color
            canvas.drawText(formatZoneIndex(zone.index), zone.left + 10f * density, zone.top + 22f * density, textPaint)

            if (zone.index == activeZone && dwellProgress > 0f) {
                val barHeight = 8f * density
                fillPaint.color = Color.argb(235, 46, 204, 113)
                fillPaint.alpha = 235
                rect.set(
                    zone.left,
                    zone.bottom - barHeight,
                    zone.left + zone.width * dwellProgress,
                    zone.bottom
                )
                canvas.drawRect(rect, fillPaint)
            }
        }
    }

    private fun drawCalibration(canvas: Canvas, w: Float, h: Float) {
        for (target in Calibration.TARGETS) {
            canvas.drawCircle(target.nx * w, target.ny * h, 6f * density, targetFillPaint)
        }
        val target = calibrationTarget ?: return
        val cx = target.nx * w
        val cy = target.ny * h
        val pulse = (sin(SystemClock.uptimeMillis() / 320.0) * 0.5 + 0.5).toFloat()
        val radius = (46f + 12f * pulse) * density
        fillPaint.color = Color.argb(90, 46, 204, 113)
        fillPaint.alpha = 90
        canvas.drawCircle(cx, cy, radius, fillPaint)
        canvas.drawCircle(cx, cy, radius, targetPaint)
        canvas.drawCircle(cx, cy, 8f * density, targetPaint)
        if (calibrationProgress > 0f) {
            rect.set(cx - radius, cy - radius, cx + radius, cy + radius)
            canvas.drawArc(rect, -90f, 360f * calibrationProgress, false, targetPaint)
        }
        val label = "Point with your nose (${calibrationIndex + 1}/$calibrationTotal)"
        val labelWidth = textPaint.measureText(label)
        canvas.drawText(label, cx - labelWidth / 2f, cy - radius - 18f * density, textPaint)
    }

    private fun drawStatus(canvas: Canvas, value: String) {
        val padding = 10f * density
        val textWidth = smallTextPaint.measureText(value)
        val height = 30f * density
        rect.set(
            padding,
            padding,
            padding + textWidth + 24f * density,
            padding + height
        )
        canvas.drawRoundRect(rect, 8f * density, 8f * density, statusBgPaint)
        canvas.drawText(
            value,
            padding + 12f * density,
            padding + 20f * density,
            smallTextPaint
        )
    }
}
