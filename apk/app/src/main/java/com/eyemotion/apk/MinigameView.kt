package com.eyemotion.apk

import android.content.Context
import android.graphics.Canvas
import android.graphics.PointF
import android.os.SystemClock
import android.util.AttributeSet
import android.view.View
import kotlin.math.max
import kotlin.random.Random

class MinigameView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null
) : View(context, attrs) {

    private enum class Mode { MENU, PLAYING, RESULT }

    private val painter = GamePainter(context)
    private val menuZones = GazeZones("2x2")
    private val menuPicker = GameZonePicker(menuZones, 1.5f)
    private val rng = Random(SystemClock.uptimeMillis())
    private val games = listOf("topo", "memoria", "quiz", "atrapa")
    private val titles = listOf("Topo", "Memoria", "Quiz", "Atrapa")
    private val descriptions = listOf(
        "Mira al topo antes de que huya",
        "Repite la secuencia de colores",
        "Mira la respuesta correcta",
        "Atrapa frutas y esquiva bombas"
    )

    private var mode = Mode.MENU
    private var game: Minigame? = null
    private var resultUntil = 0L
    private var gazeX: Float? = null
    private var gazeY: Float? = null
    var calibrated = true

    init {
        keepScreenOn = true
        setBackgroundColor(GameColors.BG)
    }

    fun onGaze(nx: Float?, ny: Float?, now: Long) {
        if (nx == null || ny == null) {
            gazeX = null
            gazeY = null
            menuPicker.reset()
            invalidate()
            return
        }
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return
        val x = nx.coerceIn(0f, 1f) * w
        val y = ny.coerceIn(0f, 1f) * h
        gazeX = x
        gazeY = y
        when (mode) {
            Mode.MENU -> {
                val chosen = menuPicker.update(x, y, w, h, now)
                if (chosen != null && chosen in games.indices) startGame(chosen, now)
            }
            Mode.PLAYING -> {
                val active = game ?: return
                active.step(PointF(x, y), now)
                if (active.finished) {
                    mode = Mode.RESULT
                    resultUntil = now + 6000
                }
            }
            Mode.RESULT -> {
                if (now >= resultUntil) {
                    mode = Mode.MENU
                    game = null
                    menuPicker.reset()
                }
            }
        }
        invalidate()
    }

    fun backToMenu() {
        mode = Mode.MENU
        game = null
        menuPicker.reset()
        invalidate()
    }

    internal fun currentGame(): Minigame? = game

    private fun startGame(index: Int, now: Long) {
        game = when (index) {
            0 -> TopoGame(width.toFloat(), height.toFloat(), rng)
            1 -> MemoriaGame(width.toFloat(), height.toFloat(), rng)
            2 -> QuizGame(width.toFloat(), height.toFloat(), rng)
            else -> AtrapaGame(width.toFloat(), height.toFloat(), rng)
        }.also { it.start(now) }
        mode = Mode.PLAYING
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return
        when (mode) {
            Mode.MENU -> drawMenu(canvas, w, h)
            Mode.PLAYING -> game?.draw(canvas, painter, SystemClock.uptimeMillis())
            Mode.RESULT -> drawResult(canvas, w, h)
        }
        drawGaze(canvas)
    }

    private fun drawMenu(canvas: Canvas, w: Float, h: Float) {
        canvas.drawColor(GameColors.BG)
        painter.text(canvas, "Minijuegos", w / 2f, 54f * painter.density, 28f, GameColors.FG)
        painter.text(
            canvas,
            "Mira un juego 1.5 s para empezar",
            w / 2f,
            82f * painter.density,
            14f,
            GameColors.MUTED
        )
        val zones = menuZones.rects(w, h)
        for (zone in zones) {
            if (zone.index >= games.size) continue
            val color = GameColors.ZONES[zone.index % GameColors.ZONES.size]
            val looking = menuPicker.zone == zone.index
            painter.roundRect(
                canvas,
                zone.left + 14f,
                zone.top + 14f,
                zone.right - 14f,
                zone.bottom - 34f,
                26f * painter.density,
                if (looking) scale(color, 0.35f) else scale(color, 0.18f),
                color,
                4f
            )
            painter.text(
                canvas,
                titles[zone.index],
                zone.centerX,
                zone.centerY - 20f * painter.density,
                28f,
                color
            )
            painter.wrapped(
                canvas,
                descriptions[zone.index],
                zone.centerX,
                zone.centerY + 30f * painter.density,
                zone.width * 0.82f,
                15f,
                GameColors.FG
            )
            if (looking) painter.dwellBar(canvas, zone, menuPicker.progress, color)
        }
        painter.text(
            canvas,
            if (calibrated) "Mira una tarjeta 1.5 s · usa Salir para volver"
            else "Calibra en Eye Motion para una mirada más precisa",
            w / 2f,
            h - 24f * painter.density,
            13f,
            GameColors.MUTED
        )
    }

    private fun drawResult(canvas: Canvas, w: Float, h: Float) {
        canvas.drawColor(GameColors.BG)
        val active = game ?: return
        painter.text(canvas, active.title, w / 2f, h * 0.28f, 36f, GameColors.ACCENT)
        painter.text(canvas, active.summary(), w / 2f, h * 0.45f, 24f, GameColors.FG)
        val left = max(0, ((resultUntil - SystemClock.uptimeMillis()) / 1000f).toInt() + 1)
        painter.text(
            canvas,
            "Volviendo al menú en $left s…",
            w / 2f,
            h * 0.62f,
            18f,
            GameColors.GOOD
        )
        postInvalidateOnAnimation()
    }

    private fun drawGaze(canvas: Canvas) {
        val x = gazeX ?: return
        val y = gazeY ?: return
        painter.fill.color = 0xEFFFFFFF.toInt()
        canvas.drawCircle(x, y, 8f * painter.density, painter.fill)
        painter.stroke.color = GameColors.ACCENT
        painter.stroke.strokeWidth = 3f * painter.density
        canvas.drawCircle(x, y, 22f * painter.density, painter.stroke)
    }

    private fun scale(color: Int, factor: Float): Int = android.graphics.Color.rgb(
        (android.graphics.Color.red(color) * factor).toInt(),
        (android.graphics.Color.green(color) * factor).toInt(),
        (android.graphics.Color.blue(color) * factor).toInt()
    )
}
