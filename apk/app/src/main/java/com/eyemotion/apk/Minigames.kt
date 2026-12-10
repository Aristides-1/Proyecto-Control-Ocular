package com.eyemotion.apk

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PointF
import android.graphics.RectF
import android.graphics.Typeface
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.random.Random

internal object GameColors {
    const val BG = 0xFF0C1018.toInt()
    const val FG = 0xFFEBF0F5.toInt()
    const val MUTED = 0xFF8C96A5.toInt()
    const val GRID = 0xFF374150.toInt()
    const val GOOD = 0xFF2ECC71.toInt()
    const val BAD = 0xFFE74C3C.toInt()
    const val ACCENT = 0xFF3498DB.toInt()
    const val GOLD = 0xFFF1C40F.toInt()
    const val PANEL = 0xFF19202D.toInt()
    val ZONES = intArrayOf(
        0xFF3498DB.toInt(),
        0xFF2ECC71.toInt(),
        0xFFF1C40F.toInt(),
        0xFFE74C3C.toInt()
    )
}

internal class GamePainter(context: Context) {
    val density = context.resources.displayMetrics.density
    val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
    }
    private val rect = RectF()

    fun text(
        canvas: Canvas,
        value: String,
        x: Float,
        y: Float,
        sizeSp: Float,
        color: Int = GameColors.FG,
        align: Paint.Align = Paint.Align.CENTER
    ) {
        textPaint.textSize = sizeSp * density
        textPaint.color = color
        textPaint.textAlign = align
        canvas.drawText(value, x, y, textPaint)
    }

    fun wrapped(
        canvas: Canvas,
        value: String,
        cx: Float,
        cy: Float,
        maxWidth: Float,
        sizeSp: Float,
        color: Int = GameColors.FG
    ) {
        textPaint.textSize = sizeSp * density
        textPaint.color = color
        textPaint.textAlign = Paint.Align.CENTER
        val words = value.split(' ')
        val lines = ArrayList<String>()
        var line = ""
        for (word in words) {
            val probe = if (line.isEmpty()) word else "$line $word"
            if (textPaint.measureText(probe) <= maxWidth || line.isEmpty()) {
                line = probe
            } else {
                lines.add(line)
                line = word
            }
        }
        if (line.isNotEmpty()) lines.add(line)
        val step = textPaint.textSize * 1.18f
        val top = cy - step * (lines.size - 1) / 2f
        lines.forEachIndexed { index, valueLine ->
            canvas.drawText(valueLine, cx, top + index * step, textPaint)
        }
    }

    fun roundRect(
        canvas: Canvas,
        left: Float,
        top: Float,
        right: Float,
        bottom: Float,
        radius: Float,
        fillColor: Int? = null,
        strokeColor: Int? = null,
        strokeWidthDp: Float = 2f
    ) {
        rect.set(left, top, right, bottom)
        fillColor?.let {
            fill.color = it
            canvas.drawRoundRect(rect, radius, radius, fill)
        }
        strokeColor?.let {
            stroke.color = it
            stroke.strokeWidth = strokeWidthDp * density
            canvas.drawRoundRect(rect, radius, radius, stroke)
        }
    }

    fun dwellBar(canvas: Canvas, zone: ZoneRect, progress: Float, color: Int = GameColors.GOOD) {
        if (progress <= 0f) return
        val height = 10f * density
        fill.color = color
        rect.set(
            zone.left,
            zone.bottom - height,
            zone.left + zone.width * progress.coerceIn(0f, 1f),
            zone.bottom
        )
        canvas.drawRect(rect, fill)
    }

    fun dwellRing(canvas: Canvas, cx: Float, cy: Float, radius: Float, progress: Float, color: Int) {
        if (progress <= 0f) return
        stroke.color = color
        stroke.strokeWidth = 7f * density
        rect.set(cx - radius, cy - radius, cx + radius, cy + radius)
        canvas.drawArc(rect, -90f, 360f * progress.coerceIn(0f, 1f), false, stroke)
    }

    fun grid(canvas: Canvas, zones: GazeZones, width: Float, height: Float, color: Int = GameColors.GRID) {
        stroke.color = color
        stroke.strokeWidth = 1.5f * density
        for (zone in zones.rects(width, height)) {
            rect.set(zone.left, zone.top, zone.right, zone.bottom)
            canvas.drawRect(rect, stroke)
        }
    }
}

internal class GameZonePicker(
    private val zones: GazeZones,
    var dwellSeconds: Float
) {
    var zone: Int? = null
        private set
    var progress: Float = 0f
        private set
    private var enteredAt = 0L

    fun reset() {
        zone = null
        progress = 0f
        enteredAt = 0L
    }

    fun update(x: Float?, y: Float?, width: Float, height: Float, now: Long): Int? {
        if (x == null || y == null) {
            reset()
            return null
        }
        val next = zones.zoneAt(x, y, width, height)
        if (next != zone) {
            zone = next
            enteredAt = now
            progress = 0f
            return null
        }
        if (next == null) return null
        val dwellMs = (dwellSeconds * 1000f).toLong().coerceAtLeast(1L)
        progress = ((now - enteredAt).toFloat() / dwellMs).coerceIn(0f, 1f)
        if (progress >= 1f) {
            reset()
            return next
        }
        return null
    }
}

internal abstract class Minigame(
    val width: Float,
    val height: Float,
    val rng: Random,
    layout: String
) {
    abstract val key: String
    abstract val title: String
    abstract val description: String
    val zones = GazeZones(layout)
    var score = 0
    var finished = false
    var startedAt = 0L

    open fun start(now: Long) {
        startedAt = now
    }

    open fun step(point: PointF?, now: Long) = Unit

    abstract fun draw(canvas: Canvas, painter: GamePainter, now: Long)

    open fun summary(): String = "$score puntos"
}

internal class TopoGame(width: Float, height: Float, rng: Random) :
    Minigame(width, height, rng, "2x4") {
    override val key = "topo"
    override val title = "Topo"
    override val description = "Mira al topo antes de que huya"
    private val picker = GameZonePicker(zones, 0.5f)
    private var mole: Int? = null
    private var lastMole: Int? = null
    private var moleUntil = 0L
    private var nextMoleAt = 0L
    private var misses = 0
    private var flashZone: Int? = null
    private var flashColor = GameColors.GOOD
    private var flashUntil = 0L

    private val moleTime: Float get() = max(1.2f, 3.0f - score * 0.12f)
    private fun timeLeft(now: Long) = max(0f, 40f - (now - startedAt) / 1000f)

    private fun spawn(now: Long) {
        val count = zones.rects(width, height).size
        val choices = (0 until count).filter { it != lastMole }.ifEmpty { listOf(0) }
        mole = choices[rng.nextInt(choices.size)]
        lastMole = mole
        moleUntil = now + (moleTime * 1000f).toLong()
        picker.reset()
    }

    override fun step(point: PointF?, now: Long) {
        if (timeLeft(now) <= 0f) {
            finished = true
            return
        }
        if (mole == null) {
            if (nextMoleAt == 0L || now >= nextMoleAt) spawn(now)
            return
        }
        val hit = picker.update(point?.x, point?.y, width, height, now)
        if (hit != null && hit == mole) {
            score++
            flashZone = mole
            flashColor = GameColors.GOOD
            flashUntil = now + 300
            mole = null
            nextMoleAt = now + 400
        } else if (now >= moleUntil) {
            misses++
            flashZone = mole
            flashColor = GameColors.BAD
            flashUntil = now + 300
            mole = null
            nextMoleAt = now + 400
        }
    }

    override fun summary() = "$score golpes · $misses escapados"

    override fun draw(canvas: Canvas, painter: GamePainter, now: Long) {
        canvas.drawColor(GameColors.BG)
        painter.grid(canvas, zones, width, height)
        flashZone?.let { zone ->
            if (now < flashUntil) {
                val r = zones.rects(width, height)[zone]
                painter.roundRect(canvas, r.left, r.top, r.right, r.bottom, 18f * painter.density, null, flashColor, 5f)
            }
        }
        mole?.let { zone ->
            val r = zones.rects(width, height)[zone]
            val rad = min(r.width, r.height) * 0.28f
            painter.fill.color = 0xFF78502D.toInt()
            canvas.drawCircle(r.centerX, r.centerY, rad, painter.fill)
            painter.fill.color = 0xFFA57850.toInt()
            canvas.drawCircle(r.centerX, r.centerY + rad / 3f, rad / 2f, painter.fill)
            painter.fill.color = Color.WHITE
            canvas.drawCircle(r.centerX - rad / 3f, r.centerY - rad / 4f, rad / 7f, painter.fill)
            canvas.drawCircle(r.centerX + rad / 3f, r.centerY - rad / 4f, rad / 7f, painter.fill)
            painter.fill.color = Color.BLACK
            canvas.drawCircle(r.centerX - rad / 3f, r.centerY - rad / 4f, rad / 14f, painter.fill)
            canvas.drawCircle(r.centerX + rad / 3f, r.centerY - rad / 4f, rad / 14f, painter.fill)
            painter.fill.color = 0xFFE6788C.toInt()
            canvas.drawCircle(r.centerX, r.centerY + rad / 8f, rad / 8f, painter.fill)
            if (picker.zone == mole) {
                painter.dwellRing(canvas, r.centerX, r.centerY, rad + 16f * painter.density, picker.progress, GameColors.GOOD)
            }
            val frac = max(0f, (moleUntil - now) / (moleTime * 1000f))
            painter.fill.color = GameColors.GOLD
            canvas.drawRect(r.left + 10f, r.top + 10f, r.left + 10f + (r.width - 20f) * frac, r.top + 16f, painter.fill)
        }
        painter.text(canvas, "Golpes: $score", width * 0.15f, 34f * painter.density, 15f, GameColors.MUTED)
        painter.text(canvas, "Tiempo: ${timeLeft(now).toInt()}s", width * 0.85f, 34f * painter.density, 15f, GameColors.MUTED)
    }
}

internal class MemoriaGame(width: Float, height: Float, rng: Random) :
    Minigame(width, height, rng, "2x2") {
    override val key = "memoria"
    override val title = "Memoria"
    override val description = "Repite la secuencia de colores"
    private val picker = GameZonePicker(zones, 0.9f)
    private val sequence = ArrayList<Int>()
    private var state = "pause"
    private var stateSince = 0L
    private var index = 0
    private var lit: Int? = null
    private var litUntil = 0L
    private var won = false

    private fun setState(value: String, now: Long) {
        state = value
        stateSince = now
    }

    override fun step(point: PointF?, now: Long) {
        if (stateSince == 0L) stateSince = now
        when (state) {
            "pause" -> {
                if (now - stateSince >= 800) {
                    sequence.add(rng.nextInt(zones.rects(width, height).size))
                    setState("show", now)
                }
            }
            "show" -> {
                val slot = 1150L
                val elapsed = now - stateSince
                val idx = (elapsed / slot).toInt()
                if (idx >= sequence.size) {
                    lit = null
                    index = 0
                    picker.reset()
                    setState("input", now)
                } else {
                    lit = if (elapsed % slot < 800L) sequence[idx] else null
                }
            }
            "input" -> {
                if (now - stateSince > 10000) {
                    finished = true
                    return
                }
                val chosen = picker.update(point?.x, point?.y, width, height, now) ?: return
                lit = chosen
                litUntil = now + 300
                stateSince = now
                if (chosen != sequence[index]) {
                    finished = true
                    return
                }
                index++
                if (index == sequence.size) {
                    score = sequence.size
                    if (score >= 12) {
                        won = true
                        finished = true
                    } else {
                        setState("pause", now)
                    }
                }
            }
        }
    }

    override fun summary() =
        if (won) "¡Completaste las $score rondas!" else "Secuencia más larga: $score"

    override fun draw(canvas: Canvas, painter: GamePainter, now: Long) {
        canvas.drawColor(GameColors.BG)
        val litZone = if (state == "show" || now < litUntil) lit else null
        for (zone in zones.rects(width, height)) {
            val color = GameColors.ZONES[zone.index % GameColors.ZONES.size]
            val on = zone.index == litZone
            val fill = if (on) color else scale(color, 0.22f)
            painter.roundRect(
                canvas,
                zone.left + 8f,
                zone.top + 8f,
                zone.right - 8f,
                zone.bottom - 8f,
                24f * painter.density,
                fill
            )
            if (state == "input" && picker.zone == zone.index) {
                painter.dwellBar(canvas, zone, picker.progress, GameColors.FG)
            }
        }
        val message = when (state) {
            "show" -> "Observa la secuencia"
            "input" -> "Tu turno: $index/${sequence.size}"
            else -> if (sequence.isEmpty()) "Prepárate" else "¡Bien!"
        }
        painter.roundRect(
            canvas,
            width / 2f - 210f * painter.density,
            height / 2f - 40f * painter.density,
            width / 2f + 210f * painter.density,
            height / 2f + 40f * painter.density,
            20f * painter.density,
            GameColors.BG
        )
        painter.text(canvas, message, width / 2f, height / 2f + 8f * painter.density, 22f, GameColors.FG)
        painter.text(canvas, "Ronda: ${sequence.size}", width * 0.15f, 34f * painter.density, 15f, GameColors.MUTED)
        painter.text(canvas, "Aciertos: $score", width * 0.85f, 34f * painter.density, 15f, GameColors.MUTED)
    }

    private fun scale(color: Int, factor: Float): Int = Color.rgb(
        (Color.red(color) * factor).toInt(),
        (Color.green(color) * factor).toInt(),
        (Color.blue(color) * factor).toInt()
    )
}

internal data class QuizQuestion(val text: String, val options: List<String>, val correct: Int)

internal class QuizGame(width: Float, height: Float, rng: Random) :
    Minigame(width, height, rng, "2x2") {
    override val key = "quiz"
    override val title = "Quiz"
    override val description = "Mira la respuesta correcta"
    private val picker = GameZonePicker(zones, 1.5f)
    private val questions = QUESTIONS.shuffled(rng).take(6)
    private var current = 0
    private var shownAt = 0L
    private var answerZone: Int? = null
    private var answerOk = false
    private var answerUntil = 0L

    init {
        zones.setLayout("2x2")
        zones.horizontalDividers = floatArrayOf(0.645f)
    }

    private val question get() = questions[current]

    override fun step(point: PointF?, now: Long) {
        if (shownAt == 0L) shownAt = now
        if (answerZone != null) {
            if (now >= answerUntil) {
                answerZone = null
                current++
                shownAt = now
                picker.reset()
                if (current >= questions.size) finished = true
            }
            return
        }
        if (now - shownAt < 1200) {
            picker.reset()
            return
        }
        if (point != null && point.y < height * 0.29f) {
            picker.reset()
            return
        }
        val chosen = picker.update(point?.x, point?.y, width, height, now) ?: return
        val ok = chosen == question.correct
        if (ok) score++
        answerZone = chosen
        answerOk = ok
        answerUntil = now + 1400
    }

    override fun summary() = "$score de ${questions.size} correctas"

    private fun answerRect(zone: ZoneRect): RectF {
        val top = max(zone.top, height * 0.29f)
        return RectF(
            zone.left + 10f,
            top + 10f,
            zone.right - 10f,
            zone.bottom - 10f
        )
    }

    override fun draw(canvas: Canvas, painter: GamePainter, now: Long) {
        canvas.drawColor(GameColors.BG)
        for (zone in zones.rects(width, height)) {
            val idx = zone.index
            var color = GameColors.GRID
            if (answerZone != null) {
                if (idx == question.correct) color = GameColors.GOOD
                else if (idx == answerZone) color = GameColors.BAD
            }
            val box = answerRect(zone)
            painter.roundRect(canvas, box.left, box.top, box.right, box.bottom, 20f * painter.density, null, color, 4f)
            painter.wrapped(
                canvas,
                question.options[idx],
                box.centerX(),
                box.centerY() + 8f * painter.density,
                box.width() * 0.85f,
                20f,
                GameColors.FG
            )
            if (answerZone == null && picker.zone == idx && picker.progress > 0f) {
                val barWidth = (box.width() - 8f) * picker.progress
                painter.fill.color = GameColors.ACCENT
                canvas.drawRect(
                    box.left + 4f,
                    box.bottom - 16f,
                    box.left + 4f + barWidth,
                    box.bottom - 4f,
                    painter.fill
                )
            }
        }
        val bandTop = height * 0.06f
        val bandBottom = height * 0.27f
        painter.roundRect(
            canvas,
            width * 0.04f,
            bandTop,
            width * 0.96f,
            bandBottom,
            18f * painter.density,
            GameColors.PANEL,
            GameColors.ACCENT,
            2f
        )
        painter.wrapped(
            canvas,
            question.text,
            width / 2f,
            (bandTop + bandBottom) / 2f + 8f * painter.density,
            width * 0.88f,
            20f,
            GameColors.FG
        )
        painter.text(canvas, "Pregunta ${current + 1}/${questions.size}", width * 0.15f, 34f * painter.density, 15f, GameColors.MUTED)
        painter.text(canvas, "Correctas: $score", width * 0.85f, 34f * painter.density, 15f, GameColors.MUTED)
    }

    companion object {
        private val QUESTIONS = listOf(
            QuizQuestion("¿Qué registro guarda la dirección de la siguiente instrucción?", listOf("AC", "PC", "IR", "MDR"), 1),
            QuizQuestion("¿Qué hace la instrucción INC?", listOf("Resta 1 al AC", "Copia el AC", "Suma 1 al AC", "Borra la memoria"), 2),
            QuizQuestion("¿Qué unidad hace las operaciones aritméticas?", listOf("ALU", "UC", "RAM", "Bus"), 0),
            QuizQuestion("¿Cuántos bits tiene un byte?", listOf("4", "16", "2", "8"), 3),
            QuizQuestion("¿Qué periférico usa este proyecto para seguir la mirada?", listOf("Teclado", "Webcam", "Micrófono", "Impresora"), 1),
            QuizQuestion("¿Qué es 1010 en binario, en decimal?", listOf("10", "12", "8", "5"), 0),
            QuizQuestion("¿Dónde se guarda la instrucción que se está ejecutando?", listOf("PC", "MAR", "IR", "AC"), 2),
            QuizQuestion("¿Qué memoria se borra al apagar la PC?", listOf("ROM", "Disco duro", "USB", "RAM"), 3),
            QuizQuestion("¿Qué significa CPU?", listOf("Unidad central de proceso", "Control de puertos USB", "Cable de poder universal", "Copia de puntos únicos"), 0),
            QuizQuestion("¿Qué lenguaje usa este proyecto?", listOf("Java", "C#", "Python", "PHP"), 2)
        )
    }
}

internal class AtrapaGame(width: Float, height: Float, rng: Random) :
    Minigame(width, height, rng, "2x4") {
    override val key = "atrapa"
    override val title = "Atrapa"
    override val description = "Atrapa frutas y esquiva bombas"
    private class Item(var col: Int, var y: Float, val bomb: Boolean, val color: Int)
    private val cols = zones.cols
    private var basket = cols / 2
    private var pendingCol: Int? = null
    private var pendingSince = 0L
    private val items = ArrayList<Item>()
    private var nextSpawn = 0L
    private var lastNow = 0L
    private var caught = 0
    private var missed = 0
    private var bombs = 0
    private var flashText = ""
    private var flashColor = GameColors.GOOD
    private var flashX = 0f
    private var flashUntil = 0L

    private val basketY get() = height * 0.88f
    private fun colCenter(col: Int) = (col + 0.5f) * width / cols
    private fun columnAt(x: Float) = min(cols - 1, max(0, (x * cols / width).toInt()))
    private fun timeLeft(now: Long) = max(0f, 45f - (now - startedAt) / 1000f)
    private fun progress(now: Long) = ((now - startedAt) / 1000f / 45f).coerceIn(0f, 1f)

    override fun step(point: PointF?, now: Long) {
        val dt = if (lastNow == 0L) 0f else (now - lastNow) / 1000f
        lastNow = now
        if (timeLeft(now) <= 0f) {
            finished = true
            return
        }
        if (point == null) {
            pendingCol = null
        } else {
            val col = columnAt(point.x)
            if (col == basket) {
                pendingCol = null
            } else if (col != pendingCol) {
                pendingCol = col
                pendingSince = now
            } else if (now - pendingSince >= 250) {
                basket = col
                pendingCol = null
            }
        }

        val p = progress(now)
        val fallTime = 3.2f - (3.2f - 1.8f) * p
        val speed = basketY / fallTime
        if (nextSpawn == 0L || now >= nextSpawn) {
            val bomb = rng.nextFloat() < 0.25f
            items.add(
                Item(
                    rng.nextInt(cols),
                    0f,
                    bomb,
                    GameColors.ZONES[rng.nextInt(GameColors.ZONES.size)]
                )
            )
            val interval = 1.4f - (1.4f - 0.7f) * p
            nextSpawn = now + (interval * 1000f).toLong()
        }

        val keep = ArrayList<Item>()
        for (item in items) {
            item.y += speed * dt
            if (item.y < basketY) {
                keep.add(item)
                continue
            }
            val hit = item.col == basket
            val x = colCenter(item.col)
            when {
                !item.bomb && hit -> {
                    caught++
                    score++
                    flashText = "+1"
                    flashColor = GameColors.GOOD
                    flashX = x
                    flashUntil = now + 500
                }
                !item.bomb -> {
                    missed++
                }
                hit -> {
                    bombs++
                    score = max(0, score - 2)
                    flashText = "-2"
                    flashColor = GameColors.BAD
                    flashX = x
                    flashUntil = now + 500
                }
            }
        }
        items.clear()
        items.addAll(keep)
    }

    override fun summary() = "$score puntos · $caught frutas · $bombs bombas"

    override fun draw(canvas: Canvas, painter: GamePainter, now: Long) {
        canvas.drawColor(GameColors.BG)
        val colW = width / cols
        painter.stroke.color = GameColors.GRID
        painter.stroke.strokeWidth = 1.5f * painter.density
        for (c in 1 until cols) {
            val x = c * colW
            canvas.drawLine(x, 0f, x, height, painter.stroke)
        }
        pendingCol?.let { col ->
            val frac = min(1f, (now - pendingSince) / 250f)
            painter.fill.color = 0xFF1E2837.toInt()
            canvas.drawRect(col * colW, 0f, (col + 1) * colW, height, painter.fill)
            painter.fill.color = GameColors.ACCENT
            canvas.drawRect(col * colW, height - 8f * painter.density, col * colW + colW * frac, height, painter.fill)
        }
        val rad = min(colW, height) * 0.07f
        for (item in items) {
            val cx = colCenter(item.col)
            val cy = item.y
            if (!item.bomb) {
                painter.fill.color = item.color
                canvas.drawCircle(cx, cy, rad, painter.fill)
                painter.fill.color = GameColors.GOOD
                canvas.drawOval(cx - rad / 3f, cy - rad - rad / 2f, cx + rad / 3f, cy - rad, painter.fill)
            } else {
                painter.fill.color = 0xFF28282D.toInt()
                canvas.drawCircle(cx, cy, rad, painter.fill)
                painter.stroke.color = 0xFF5A5A64.toInt()
                painter.stroke.strokeWidth = 3f * painter.density
                canvas.drawCircle(cx, cy, rad, painter.stroke)
                painter.stroke.color = GameColors.GOLD
                canvas.drawLine(cx, cy - rad, cx + rad / 2f, cy - rad - rad / 2f, painter.stroke)
                painter.text(canvas, "!", cx, cy + 8f * painter.density, 20f, GameColors.BAD)
            }
        }
        val bw = colW * 0.7f
        val bh = height * 0.07f
        val bx = colCenter(basket) - bw / 2f
        painter.roundRect(canvas, bx, basketY, bx + bw, basketY + bh, 12f * painter.density, 0xFFA06E3C.toInt(), 0xFFC8965A.toInt(), 4f)
        if (now < flashUntil) {
            painter.text(canvas, flashText, flashX, basketY - rad * 2f, 22f, flashColor)
        }
        painter.text(canvas, "Puntos: $score", width * 0.15f, 34f * painter.density, 15f, GameColors.MUTED)
        painter.text(canvas, "Tiempo: ${timeLeft(now).toInt()}s", width * 0.85f, 34f * painter.density, 15f, GameColors.MUTED)
    }
}
