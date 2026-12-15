package com.eyemotion.apk

import kotlin.math.max

data class ZoneRect(
    val index: Int,
    val row: Int,
    val col: Int,
    val left: Float,
    val top: Float,
    val right: Float,
    val bottom: Float
) {
    val width: Float get() = max(1f, right - left)
    val height: Float get() = max(1f, bottom - top)
    val centerX: Float get() = (left + right) / 2f
    val centerY: Float get() = (top + bottom) / 2f

    fun contains(x: Float, y: Float): Boolean =
        x >= left && x < right && y >= top && y < bottom
}

class GazeZones(
    layout: String = DEFAULT_LAYOUT,
    var verticalDividers: FloatArray? = null,
    var horizontalDividers: FloatArray? = null,
    var dwellSeconds: Float = 1.2f
) {
    var layout: String = if (layout in LAYOUTS) layout else DEFAULT_LAYOUT
        private set
    var rows: Int = 2
        private set
    var cols: Int = 2
        private set

    init {
        setLayout(this.layout)
    }

    fun setLayout(name: String) {
        layout = if (name in LAYOUTS) name else DEFAULT_LAYOUT
        val dims = LAYOUTS.getValue(layout)
        rows = dims[0]
        cols = dims[1]
        verticalDividers = sanitize(verticalDividers, cols)
        horizontalDividers = sanitize(horizontalDividers, rows)
    }

    fun setDividers(vertical: FloatArray? = null, horizontal: FloatArray? = null) {
        verticalDividers = sanitize(vertical, cols)
        horizontalDividers = sanitize(horizontal, rows)
    }

    fun cycleLayout(): String {
        val names = LAYOUT_ORDER
        val next = names[(names.indexOf(layout) + 1) % names.size]
        verticalDividers = null
        horizontalDividers = null
        setLayout(next)
        return layout
    }

    private fun sanitize(values: FloatArray?, parts: Int): FloatArray {
        val cleaned = linkedSetOf<Float>()
        values?.forEach { cleaned.add(it.coerceIn(0.03f, 0.97f)) }
        val sorted = cleaned.sorted()
        return if (sorted.size == parts - 1) {
            sorted.toFloatArray()
        } else {
            FloatArray(parts - 1) { (it + 1).toFloat() / parts }
        }
    }

    private fun xEdges(): FloatArray {
        val v = verticalDividers ?: FloatArray(cols - 1) { (it + 1).toFloat() / cols }
        return floatArrayOf(0f) + v + 1f
    }

    private fun yEdges(): FloatArray {
        val h = horizontalDividers ?: FloatArray(rows - 1) { (it + 1).toFloat() / rows }
        return floatArrayOf(0f) + h + 1f
    }

    fun rects(screenW: Float, screenH: Float): List<ZoneRect> {
        val xe = xEdges()
        val ye = yEdges()
        val out = ArrayList<ZoneRect>(rows * cols)
        var index = 0
        for (row in 0 until rows) {
            for (col in 0 until cols) {
                out.add(
                    ZoneRect(
                        index = index,
                        row = row,
                        col = col,
                        left = xe[col] * screenW,
                        top = ye[row] * screenH,
                        right = xe[col + 1] * screenW,
                        bottom = ye[row + 1] * screenH
                    )
                )
                index++
            }
        }
        return out
    }

    fun zoneAt(x: Float, y: Float, screenW: Float, screenH: Float): Int? =
        rects(screenW, screenH).firstOrNull { it.contains(x, y) }?.index

    fun zoneCenter(index: Int, screenW: Float, screenH: Float): Pair<Float, Float>? {
        val zone = rects(screenW, screenH).firstOrNull { it.index == index } ?: return null
        return zone.centerX to zone.centerY
    }

    companion object {
        const val DEFAULT_LAYOUT = "2x2"
        val LAYOUT_ORDER = listOf("2x2", "2x4", "3x3")
        val LAYOUTS: Map<String, IntArray> = mapOf(
            "2x2" to intArrayOf(2, 2),
            "4" to intArrayOf(2, 2),
            "quadrants" to intArrayOf(2, 2),
            "2x4" to intArrayOf(2, 4),
            "8" to intArrayOf(2, 4),
            "3x3" to intArrayOf(3, 3)
        )
        val ZONE_COLORS = intArrayOf(
            0xFF3498DB.toInt(),
            0xFF2ECC71.toInt(),
            0xFFF1C40F.toInt(),
            0xFFE74C3C.toInt(),
            0xFF9B59B6.toInt(),
            0xFF1ABC9C.toInt(),
            0xFFE67E22.toInt(),
            0xFF95A5A6.toInt(),
            0xFF34495E.toInt()
        )
    }
}

class DwellTracker(private val zones: GazeZones) {
    var currentZone: Int? = null
        private set
    private var enteredAtMs: Long = 0L
    private var triggered: Boolean = false

    fun reset() {
        currentZone = null
        enteredAtMs = 0L
        triggered = false
    }

    fun update(gx: Float, gy: Float, screenW: Float, screenH: Float, nowMs: Long): DwellResult {
        val zone = zones.zoneAt(gx, gy, screenW, screenH)
        if (zone != currentZone) {
            currentZone = zone
            enteredAtMs = if (zone != null) nowMs else 0L
            triggered = false
            return DwellResult(zone, 0f, false)
        }
        if (zone == null) return DwellResult(null, 0f, false)
        val dwellMs = (zones.dwellSeconds * 1000f).toLong().coerceAtLeast(1L)
        val progress = ((nowMs - enteredAtMs).toFloat() / dwellMs).coerceIn(0f, 1f)
        val shouldTrigger = progress >= 1f && !triggered
        if (shouldTrigger) triggered = true
        return DwellResult(zone, progress, shouldTrigger)
    }

    data class DwellResult(val zone: Int?, val progress: Float, val shouldTrigger: Boolean)
}

private fun IntArray.toFloatArray(): FloatArray = FloatArray(size) { this[it].toFloat() }

fun formatZoneIndex(zone: Int): String = "Z${zone + 1}"
