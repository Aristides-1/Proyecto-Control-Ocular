package com.eyemotion.apk

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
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

    private enum class Mode { CHOICE, MENU, CALL, PLAYING, RESULT }

    private val painter = GamePainter(context)
    private val choiceZones = GazeZones("2x2").apply { horizontalDividers = floatArrayOf(0.38f) }
    private val choicePicker = GameZonePicker(choiceZones, 1.5f)
    private val menuZones = GazeZones("2x2")
    private val menuPicker = GameZonePicker(menuZones, 1.5f)
    private val callZones = GazeZones("2x4").apply { horizontalDividers = floatArrayOf(0.58f) }
    private val callPicker = GameZonePicker(callZones, 1.2f)
    private val rng = Random(SystemClock.uptimeMillis())
    private val games = listOf("topo", "memoria", "quiz", "atrapa")
    private val titles = listOf("Topo", "Memoria", "Quiz", "Atrapa")
    private val descriptions = listOf(
        "Mira al topo antes de que huya",
        "Repite la secuencia de colores",
        "Mira la respuesta correcta",
        "Atrapa frutas y esquiva bombas"
    )
    private val callPhrases = listOf(
        "Tengo sed",
        "Tengo hambre",
        "Quiero ir al bano",
        "Necesito ayuda",
        "Si",
        "No"
    )

    private var mode = Mode.CHOICE
    private var game: Minigame? = null
    private var resultUntil = 0L
    private var gazeX: Float? = null
    private var gazeY: Float? = null
    private var callSelected: Int? = null
    private var callHold: Int? = null
    var calibrated = true

    init {
        keepScreenOn = true
        setBackgroundColor(GameColors.BG)
    }

    fun onGaze(nx: Float?, ny: Float?, now: Long) {
        if (nx == null || ny == null) {
            gazeX = null
            gazeY = null
            choicePicker.reset()
            menuPicker.reset()
            callPicker.reset()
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
            Mode.CHOICE -> {
                val chosen = choicePicker.update(x, y, w, h, now)
                when (chosen) {
                    2 -> {
                        mode = Mode.MENU
                        menuPicker.reset()
                    }
                    3 -> startGame(2, now) // Quiz
                }
            }
            Mode.MENU -> {
                val bannerTop = 12f * painter.density
                val bannerBottom = h * 0.24f - 12f * painter.density
                val gamesTop = h * 0.24f
                val footerTop = h - 34f * painter.density
                when {
                    y < bannerBottom -> {
                        menuPicker.reset()
                        val inBanner = x >= 12f * painter.density && x <= w - 12f * painter.density && y >= bannerTop
                        handleBannerDwell(inBanner = inBanner, now = now)
                    }
                    y in gamesTop..footerTop -> {
                        resetBannerDwell()
                        val gy = y - gamesTop
                        val gh = footerTop - gamesTop
                        val chosen = menuPicker.update(x, gy, w, gh, now)
                        if (chosen != null && chosen in games.indices) startGame(chosen, now)
                    }
                    else -> {
                        menuPicker.reset()
                        resetBannerDwell()
                    }
                }
            }
            Mode.CALL -> updateCall(x, y, w, h, now)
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
                    mode = Mode.CHOICE
                    game = null
                    choicePicker.reset()
                    menuPicker.reset()
                }
            }
        }
        invalidate()
    }

    private var bannerZone: Boolean = false
    private var bannerEnteredAt = 0L
    private var bannerProgress = 0f

    private fun resetBannerDwell() {
        bannerZone = false
        bannerEnteredAt = 0L
        bannerProgress = 0f
    }

    private fun handleBannerDwell(inBanner: Boolean, now: Long) {
        if (!inBanner) {
            resetBannerDwell()
            return
        }
        if (!bannerZone) {
            bannerZone = true
            bannerEnteredAt = now
            bannerProgress = 0f
            return
        }
        bannerProgress = ((now - bannerEnteredAt).toFloat() / 1500f).coerceIn(0f, 1f)
        if (bannerProgress >= 1f) {
            resetBannerDwell()
            callSelected = null
            callHold = null
            callPicker.reset()
            mode = Mode.CALL
        }
    }

    private fun updateCall(x: Float, y: Float, w: Float, h: Float, now: Long) {
        val headerH = h * 0.21f
        if (y < headerH) {
            callPicker.reset()
            callHold = null
            return
        }
        val current = callZones.zoneAt(x, y, w, h)
        if (callHold != null) {
            if (current == callHold) {
                callPicker.reset()
                return
            }
            callHold = null
        }
        val selectable = when {
            current == null -> false
            callSelected == null -> current < callPhrases.size || current == callPhrases.size + 1
            else -> current == callPhrases.size
        }
        if (!selectable) {
            callPicker.reset()
            return
        }
        val chosen = callPicker.update(x, y, w, h, now) ?: return
        callHold = chosen
        callPicker.reset()
        if (callSelected == null) {
            if (chosen < callPhrases.size) {
                callSelected = chosen
            } else {
                mode = Mode.MENU
                menuPicker.reset()
                resetBannerDwell()
            }
        } else {
            callSelected = null
        }
    }

    fun backToMenu() {
        when (mode) {
            Mode.CHOICE -> { /* activity handles exit */ }
            Mode.MENU -> {
                mode = Mode.CHOICE
                choicePicker.reset()
                menuPicker.reset()
                resetBannerDwell()
            }
            Mode.CALL -> {
                mode = Mode.MENU
                menuPicker.reset()
                resetBannerDwell()
            }
            Mode.PLAYING, Mode.RESULT -> {
                mode = Mode.MENU
                game = null
                menuPicker.reset()
                resetBannerDwell()
            }
        }
        invalidate()
    }

    fun isAtChoice(): Boolean = mode == Mode.CHOICE

    internal fun currentGame(): Minigame? = if (mode == Mode.PLAYING || mode == Mode.RESULT) game else null

    fun statusLabel(): String = when (mode) {
        Mode.CHOICE -> "Mira una actividad 1.5 s para seleccionarla"
        Mode.MENU -> "Mira una tarjeta 1.5 s para empezar"
        Mode.CALL -> if (callSelected == null) "Mira una frase 1.2 s" else "Llamada: ${callPhrases[callSelected!!]} (mira Desactivar)"
        Mode.PLAYING -> game?.let { "${it.title} · ${it.summary()}" } ?: ""
        Mode.RESULT -> game?.summary() ?: ""
    }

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
            Mode.CHOICE -> drawChoice(canvas, w, h)
            Mode.MENU -> drawMenu(canvas, w, h)
            Mode.CALL -> drawCall(canvas, w, h)
            Mode.PLAYING -> game?.draw(canvas, painter, SystemClock.uptimeMillis())
            Mode.RESULT -> drawResult(canvas, w, h)
        }
        drawGaze(canvas)
    }

    private fun drawChoice(canvas: Canvas, w: Float, h: Float) {
        canvas.drawColor(GameColors.BG)
        val header = android.graphics.RectF(w * 0.05f, h * 0.05f, w * 0.95f, h * 0.25f)
        painter.roundRect(canvas, header.left, header.top, header.right, header.bottom, 20f * painter.density, GameColors.PANEL, GameColors.ACCENT, 3f)
        painter.text(canvas, "Elige una actividad", w / 2f, header.top + header.height() * 0.45f, 28f, GameColors.ACCENT)
        painter.text(canvas, "Mira una opcion 1.5 s para seleccionarla", w / 2f, header.top + header.height() * 0.78f, 14f, GameColors.MUTED)

        val options = listOf(
            Triple(2, "Tablero de comunicacion", "Frases y juegos con la mirada"),
            Triple(3, "Quiz para ninos", "Responde mirando las opciones")
        )
        val colors = listOf(GameColors.ACCENT, GameColors.GOLD)
        options.forEachIndexed { i, opt ->
            val zone = choiceZones.rects(w, h).first { it.index == opt.first }
            val looking = choicePicker.zone == opt.first
            val color = colors[i]
            painter.roundRect(
                canvas,
                zone.left + 18f,
                zone.top + 14f,
                zone.right - 18f,
                zone.bottom - 14f,
                24f * painter.density,
                if (looking) scale(color, 0.34f) else scale(color, 0.16f),
                color,
                4f
            )
            painter.text(canvas, opt.second, zone.centerX, zone.centerY - 16f * painter.density, 24f, GameColors.FG)
            painter.wrapped(canvas, opt.third, zone.centerX, zone.centerY + 34f * painter.density, zone.width * 0.82f, 14f, GameColors.MUTED)
            if (looking) painter.dwellBar(canvas, zone, choicePicker.progress, color)
        }
    }

    private fun drawMenu(canvas: Canvas, w: Float, h: Float) {
        canvas.drawColor(GameColors.BG)
        val banner = android.graphics.RectF(12f * painter.density, 12f * painter.density, w - 12f * painter.density, h * 0.24f - 12f * painter.density)
        val callColor = 0xFF9B59B6.toInt()
        painter.roundRect(canvas, banner.left, banner.top, banner.right, banner.bottom, 18f * painter.density, if (bannerZone) scale(callColor, 0.38f) else scale(callColor, 0.2f), callColor, 4f)
        painter.text(canvas, "Servicio de llamada", banner.centerX(), banner.centerY() - 10f * painter.density, 24f, callColor)
        painter.wrapped(canvas, "Comunicacion por frases: mira una y se muestra en pantalla", banner.centerX(), banner.centerY() + 26f * painter.density, banner.width() * 0.9f, 12f, GameColors.FG)
        if (bannerZone) {
            val barW = banner.width() * bannerProgress
            painter.fill.color = callColor
            canvas.drawRect(banner.left, banner.bottom - 10f * painter.density, banner.left + barW, banner.bottom, painter.fill)
        }

        val top = h * 0.24f
        val gh = h - top - 34f * painter.density
        val zones = menuZones.rects(w, gh)
        for (zone in zones) {
            if (zone.index >= games.size) continue
            val shifted = ZoneRect(zone.index, zone.row, zone.col, zone.left, zone.top + top, zone.right, zone.bottom + top)
            val color = GameColors.ZONES[zone.index % GameColors.ZONES.size]
            val looking = menuPicker.zone == zone.index
            painter.roundRect(
                canvas,
                shifted.left + 14f,
                shifted.top + 14f,
                shifted.right - 14f,
                shifted.bottom - 14f,
                26f * painter.density,
                if (looking) scale(color, 0.35f) else scale(color, 0.18f),
                color,
                4f
            )
            painter.text(canvas, titles[zone.index], shifted.centerX, shifted.centerY - 20f * painter.density, 26f, color)
            painter.wrapped(canvas, descriptions[zone.index], shifted.centerX, shifted.centerY + 30f * painter.density, shifted.width * 0.82f, 14f, GameColors.FG)
            if (looking) painter.dwellBar(canvas, shifted, menuPicker.progress, color)
        }
        painter.text(
            canvas,
            if (calibrated) "Mira una tarjeta 1.5 s · usa Volver para cambiar actividad" else "Calibra en Eye Motion para una mirada mas precisa",
            w / 2f,
            h - 14f * painter.density,
            12f,
            GameColors.MUTED
        )
    }

    private fun drawCall(canvas: Canvas, w: Float, h: Float) {
        canvas.drawColor(GameColors.BG)
        val headerH = h * 0.21f
        painter.roundRect(canvas, 0f, 0f, w, headerH, 0f, GameColors.PANEL)
        painter.stroke.color = GameColors.ACCENT
        painter.stroke.strokeWidth = 2f * painter.density
        canvas.drawLine(0f, headerH, w, headerH, painter.stroke)
        painter.text(canvas, "Servicio de llamada", w / 2f, headerH * 0.36f, 24f, GameColors.ACCENT)
        val msg = if (callSelected == null) "Mira una frase 1.2 s para seleccionarla" else "Llamada activa: ${callPhrases[callSelected!!]}. Mira Desactivar."
        painter.wrapped(canvas, msg, w / 2f, headerH * 0.72f, w * 0.92f, 13f, if (callSelected == null) GameColors.MUTED else GameColors.GOOD)

        val active = callSelected != null
        for (zone in callZones.rects(w, h)) {
            val idx = zone.index
            val box = android.graphics.RectF(zone.left + 10f, max(zone.top, headerH) + 10f, zone.right - 10f, zone.bottom - 10f)
            val isPhrase = idx < callPhrases.size
            val isDeactivate = idx == callPhrases.size
            val isBack = idx == callPhrases.size + 1
            val label = when {
                isPhrase -> callPhrases[idx]
                isDeactivate -> if (active) "Desactivar llamada" else "Sin llamada"
                else -> "Volver al menu"
            }
            val base = when {
                isPhrase -> GameColors.ZONES[idx % GameColors.ZONES.size]
                isDeactivate -> GameColors.BAD
                else -> GameColors.MUTED
            }
            val selected = idx == callSelected
            val selectable = (!active && (isPhrase || isBack)) || (active && isDeactivate)
            val fill = when {
                selected -> scale(GameColors.GOOD, 0.35f)
                !selectable && isPhrase -> scale(GameColors.GRID, 0.25f)
                else -> scale(base, if (selectable) 0.22f else 0.12f)
            }
            val border = when {
                selected -> GameColors.GOOD
                selectable -> base
                else -> GameColors.GRID
            }
            painter.roundRect(canvas, box.left, box.top, box.right, box.bottom, 18f * painter.density, fill, border, if (selected) 4f else 2f)
            painter.wrapped(canvas, label, box.centerX(), box.centerY(), box.width() * 0.9f, if (isPhrase) 20f else 16f, if (selectable || selected) GameColors.FG else GameColors.MUTED)
            if (selectable && callPicker.zone == idx && callPicker.progress > 0f) {
                val bw = (box.width() - 8f) * callPicker.progress
                painter.fill.color = if (isDeactivate) GameColors.GOOD else base
                canvas.drawRect(box.left + 4f, box.bottom - 14f, box.left + 4f + bw, box.bottom - 4f, painter.fill)
            }
        }
    }

    private fun drawResult(canvas: Canvas, w: Float, h: Float) {
        canvas.drawColor(GameColors.BG)
        val active = game ?: return
        painter.text(canvas, active.title, w / 2f, h * 0.28f, 36f, GameColors.ACCENT)
        painter.text(canvas, active.summary(), w / 2f, h * 0.45f, 24f, GameColors.FG)
        val left = max(0, ((resultUntil - SystemClock.uptimeMillis()) / 1000f).toInt() + 1)
        painter.text(canvas, "Volviendo al menu en $left s...", w / 2f, h * 0.62f, 18f, GameColors.GOOD)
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

    private fun scale(color: Int, factor: Float): Int = Color.rgb(
        (Color.red(color) * factor).toInt().coerceIn(0, 255),
        (Color.green(color) * factor).toInt().coerceIn(0, 255),
        (Color.blue(color) * factor).toInt().coerceIn(0, 255)
    )
}
