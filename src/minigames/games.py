"""Los cuatro minijuegos. Todos se juegan mirando zonas de la pantalla.

Cada juego separa la lógica (``step``) del dibujo (``draw``) para poder
probarlo sin cámara ni ventana (ver tests/test_minigames.py).
"""

import pygame

from .core import (
    ACCENT, BAD, BG, FG, GOLD, GOOD, GRID, MUTED,
    Game, ZonePicker, draw_dwell_bar, draw_grid, draw_ring, draw_text,
    draw_wrapped, zone_rect,
)


def _hud(screen, fonts, left, right):
    draw_text(screen, fonts.normal, left, (screen.get_width() * 0.15, 30), MUTED)
    draw_text(screen, fonts.normal, right, (screen.get_width() * 0.85, 30), MUTED)


# =====================================================================
# 1. Topo: aparece un topo en una zona; míralo para golpearlo.
# =====================================================================
class TopoGame(Game):
    key = "topo"
    title = "Topo"
    description = "Mira al topo antes de que huya"
    layout = "2x4"

    DURATION = 40.0
    DWELL = 0.5
    MOLE_TIME_START = 3.0
    MOLE_TIME_MIN = 1.2
    MOLE_TIME_STEP = 0.12
    PAUSE = 0.4

    def __init__(self, w, h, rng, layout=None, duration=None):
        super().__init__(w, h, rng, layout)
        self.duration = float(duration or self.DURATION)
        self.picker = ZonePicker(self.zones, self.DWELL)
        self.mole = None
        self.last_mole = None
        self.mole_until = 0.0
        self.next_mole_at = None
        self.misses = 0
        self.flash = None  # (zona, color, hasta)
        self.events = []  # (tipo, zona) para la grabación

    @property
    def mole_time(self):
        return max(self.MOLE_TIME_MIN, self.MOLE_TIME_START - self.score * self.MOLE_TIME_STEP)

    def _spawn(self, now):
        count = len(self.zones.rects())
        # nunca en la misma zona que el topo anterior
        choices = [i for i in range(count) if i != self.last_mole] or [0]
        self.mole = self.last_mole = self.rng.choice(choices)
        self.mole_until = now + self.mole_time
        self.picker.reset()

    def time_left(self, now):
        return max(0.0, self.duration - (now - self.started_at))

    def step(self, point, now):
        if self.time_left(now) <= 0:
            self.finished = True
            return
        if self.mole is None:
            if self.next_mole_at is None or now >= self.next_mole_at:
                self._spawn(now)
            return

        hit = self.picker.update(point, now)
        if hit is not None and hit == self.mole:
            self.score += 1
            self.flash = (self.mole, GOOD, now + 0.3)
            self.events.append(("golpe", self.mole))
            self.mole = None
            self.next_mole_at = now + self.PAUSE
        elif now >= self.mole_until:
            self.misses += 1
            self.flash = (self.mole, BAD, now + 0.3)
            self.events.append(("escapo", self.mole))
            self.mole = None
            self.next_mole_at = now + self.PAUSE

    def summary(self):
        return f"{self.score} golpes · {self.misses} escapados"

    def draw(self, screen, fonts, now):
        screen.fill(BG)
        draw_grid(screen, self.zones)
        if self.flash and now < self.flash[2]:
            r = zone_rect(self.zones, self.flash[0])
            pygame.draw.rect(screen, self.flash[1], (r["x"], r["y"], r["w"], r["h"]), 6)
        if self.mole is not None:
            r = zone_rect(self.zones, self.mole)
            cx, cy = r["center"]
            rad = int(min(r["w"], r["h"]) * 0.28)
            pygame.draw.circle(screen, (120, 80, 45), (cx, cy), rad)
            pygame.draw.circle(screen, (165, 120, 80), (cx, cy + rad // 3), rad // 2)
            for dx in (-rad // 3, rad // 3):
                pygame.draw.circle(screen, (255, 255, 255), (cx + dx, cy - rad // 4), rad // 7)
                pygame.draw.circle(screen, (0, 0, 0), (cx + dx, cy - rad // 4), rad // 14)
            pygame.draw.circle(screen, (230, 120, 140), (cx, cy + rad // 8), rad // 8)
            if self.picker.zone == self.mole:
                draw_ring(screen, (cx, cy), rad + 16, self.picker.progress)
            # tiempo restante del topo
            frac = max(0.0, (self.mole_until - now) / self.mole_time)
            pygame.draw.rect(screen, GOLD, (r["x"] + 10, r["y"] + 10, int((r["w"] - 20) * frac), 6))
        _hud(screen, fonts, f"Golpes: {self.score}", f"Tiempo: {self.time_left(now):.0f}s")


# =====================================================================
# 2. Memoria: se iluminan zonas en secuencia; repítela con la mirada.
# =====================================================================
class MemoriaGame(Game):
    key = "memoria"
    title = "Memoria"
    description = "Repite la secuencia de colores"
    layout = "2x2"

    DWELL = 0.9
    FLASH_ON = 0.8
    FLASH_OFF = 0.35
    INPUT_TIMEOUT = 10.0
    MAX_ROUNDS = 12
    COLORS = [(52, 152, 219), (46, 204, 113), (241, 196, 15), (231, 76, 60)]

    def __init__(self, w, h, rng, layout=None):
        super().__init__(w, h, rng, layout or self.layout)
        self.picker = ZonePicker(self.zones, self.DWELL)
        self.sequence = []
        self.state = "pause"
        self.state_since = None
        self.index = 0
        self.lit = None  # zona iluminada (y hasta cuándo)
        self.lit_until = 0.0
        self.won = False
        self.events = []

    def _zone_count(self):
        return len(self.zones.rects())

    def _set(self, state, now):
        self.state, self.state_since = state, now

    def step(self, point, now):
        if self.state_since is None:
            self.state_since = now

        if self.state == "pause":
            if now - self.state_since >= 0.8:
                self.sequence.append(self.rng.randrange(self._zone_count()))
                self._set("show", now)
            return

        if self.state == "show":
            slot = self.FLASH_ON + self.FLASH_OFF
            elapsed = now - self.state_since
            idx = int(elapsed // slot)
            if idx >= len(self.sequence):
                self.lit = None
                self.index = 0
                self.picker.reset()
                self._set("input", now)
                return
            self.lit = self.sequence[idx] if (elapsed % slot) < self.FLASH_ON else None
            return

        if self.state == "input":
            if now - self.state_since > self.INPUT_TIMEOUT:
                self.events.append(("tiempo_agotado", None))
                self.finished = True
                return
            chosen = self.picker.update(point, now)
            if chosen is None:
                return
            self.lit, self.lit_until = chosen, now + 0.3
            self.state_since = now  # el tiempo límite cuenta desde la última respuesta
            if chosen != self.sequence[self.index]:
                self.events.append(("error", chosen))
                self.finished = True
                return
            self.events.append(("acierto", chosen))
            self.index += 1
            if self.index == len(self.sequence):
                self.score = len(self.sequence)
                if self.score >= self.MAX_ROUNDS:
                    self.won = True
                    self.finished = True
                    return
                self._set("pause", now)

    def summary(self):
        if self.won:
            return f"¡Completaste las {self.score} rondas!"
        return f"Secuencia más larga: {self.score}"

    def draw(self, screen, fonts, now):
        screen.fill(BG)
        lit = self.lit if (self.state == "show" or now < self.lit_until) else None
        for z in self.zones.rects():
            color = self.COLORS[z["index"] % len(self.COLORS)]
            on = z["index"] == lit
            fill = color if on else tuple(int(c * 0.22) for c in color)
            pygame.draw.rect(screen, fill, (z["x"] + 8, z["y"] + 8, z["w"] - 16, z["h"] - 16),
                             border_radius=24)
            if self.state == "input" and self.picker.zone == z["index"]:
                draw_dwell_bar(screen, z, self.picker.progress, FG)
        if self.state == "show":
            msg = "Observa la secuencia"
        elif self.state == "input":
            msg = f"Tu turno: {self.index}/{len(self.sequence)}"
        else:
            msg = "¡Bien!" if self.sequence else "Prepárate"
        label = fonts.big.render(msg, True, FG)
        pill = label.get_rect(center=(self.w // 2, self.h // 2)).inflate(48, 24)
        pygame.draw.rect(screen, BG, pill, border_radius=20)
        draw_text(screen, fonts.big, msg, (self.w / 2, self.h / 2), FG)
        _hud(screen, fonts, f"Ronda: {len(self.sequence)}", f"Aciertos: {self.score}")


# =====================================================================
# 3. Quiz: pregunta con 4 respuestas, una en cada zona.
# =====================================================================
QUESTIONS = [
    ("¿Qué registro guarda la dirección de la siguiente instrucción?",
     ["AC", "PC", "IR", "MDR"], 1),
    ("¿Qué hace la instrucción INC?",
     ["Resta 1 al AC", "Copia el AC", "Suma 1 al AC", "Borra la memoria"], 2),
    ("¿Qué unidad hace las operaciones aritméticas?",
     ["ALU", "UC", "RAM", "Bus"], 0),
    ("¿Cuántos bits tiene un byte?", ["4", "16", "2", "8"], 3),
    ("¿Qué periférico usa este proyecto para seguir la mirada?",
     ["Teclado", "Webcam", "Micrófono", "Impresora"], 1),
    ("¿Qué es 1010 en binario, en decimal?", ["10", "12", "8", "5"], 0),
    ("¿Dónde se guarda la instrucción que se está ejecutando?",
     ["PC", "MAR", "IR", "AC"], 2),
    ("¿Qué memoria se borra al apagar la PC?",
     ["ROM", "Disco duro", "USB", "RAM"], 3),
    ("¿Qué significa CPU?",
     ["Unidad central de proceso", "Control de puertos USB",
      "Cable de poder universal", "Copia de puntos únicos"], 0),
    ("¿Qué lenguaje usa este proyecto?", ["Java", "C#", "Python", "PHP"], 2),
]


class QuizGame(Game):
    key = "quiz"
    title = "Quiz"
    description = "Mira la respuesta correcta"
    layout = "2x2"

    DWELL = 1.5
    READ_TIME = 1.2  # tiempo para leer antes de poder responder
    FEEDBACK = 1.4
    ROUNDS = 6

    BAND_TOP = 0.06     # la pregunta va arriba (debajo del marcador)...
    BAND_BOTTOM = 0.27
    ANSWERS_TOP = 0.29  # ...y las 4 respuestas debajo, en una cuadrícula 2x2

    def __init__(self, w, h, rng, layout=None, questions=None, rounds=None):
        super().__init__(w, h, rng, "2x2")  # siempre 4 respuestas
        # la fila de arriba empieza bajo la pregunta: divisor a mitad del área de respuestas
        middle = self.ANSWERS_TOP + (1 - self.ANSWERS_TOP) / 2
        self.zones.set_layout("2x2", horizontal_dividers=[middle])
        pool = list(questions or QUESTIONS)
        rng.shuffle(pool)
        self.questions = pool[: (rounds or self.ROUNDS)]
        self.current = 0
        self.picker = ZonePicker(self.zones, self.DWELL)
        self.shown_at = None
        self.answer = None  # (zona elegida, correcta?, hasta)
        self.events = []

    @property
    def question(self):
        return self.questions[self.current]

    def step(self, point, now):
        if self.shown_at is None:
            self.shown_at = now
        if self.answer is not None:
            if now >= self.answer[2]:
                self.answer = None
                self.current += 1
                self.shown_at = now
                self.picker.reset()
                if self.current >= len(self.questions):
                    self.finished = True
            return
        if now - self.shown_at < self.READ_TIME:
            self.picker.reset()
            return
        if point is not None and point[1] < self.ANSWERS_TOP * self.h:
            # mirando la pregunta (franja superior): no se elige nada
            self.picker.reset()
            return
        chosen = self.picker.update(point, now)
        if chosen is None:
            return
        ok = chosen == self.question[2]
        self.score += int(ok)
        self.events.append(("correcta" if ok else "incorrecta", chosen))
        self.answer = (chosen, ok, now + self.FEEDBACK)

    def question_rect(self):
        """Banda superior con la pregunta. Mirarla no selecciona respuestas."""
        top, bottom = int(self.h * self.BAND_TOP), int(self.h * self.BAND_BOTTOM)
        return pygame.Rect(int(self.w * 0.04), top, int(self.w * 0.92), bottom - top)

    def answer_rect(self, zone):
        """Recuadro visible de una respuesta (la fila de arriba empieza bajo la pregunta)."""
        top = max(zone["y"], int(self.h * self.ANSWERS_TOP))
        return pygame.Rect(zone["x"] + 10, top + 10, zone["w"] - 20,
                           zone["y"] + zone["h"] - top - 20)

    def summary(self):
        return f"{self.score} de {len(self.questions)} correctas"

    def draw(self, screen, fonts, now):
        screen.fill(BG)
        text, options, correct = self.question
        for z in self.zones.rects():
            idx = z["index"]
            color = GRID
            if self.answer is not None:
                if idx == correct:
                    color = GOOD
                elif idx == self.answer[0]:
                    color = BAD
            box = self.answer_rect(z)
            pygame.draw.rect(screen, color, box, 4, border_radius=20)
            draw_wrapped(screen, fonts.big, options[idx], box.center, box.w * 0.85)
            if self.answer is None and self.picker.zone == idx and self.picker.progress > 0:
                bar = pygame.Rect(box.x + 4, box.bottom - 16, int((box.w - 8) * self.picker.progress), 12)
                pygame.draw.rect(screen, ACCENT, bar, border_radius=6)
        # pregunta arriba
        band = self.question_rect()
        pygame.draw.rect(screen, (25, 32, 45), band, border_radius=18)
        pygame.draw.rect(screen, ACCENT, band, 2, border_radius=18)
        draw_wrapped(screen, fonts.big, text, band.center, band.w * 0.92)
        _hud(screen, fonts, f"Pregunta {self.current + 1}/{len(self.questions)}",
             f"Correctas: {self.score}")


# =====================================================================
# 4. Atrapa: caen frutas y bombas; la canasta sigue la columna que miras.
# =====================================================================
class AtrapaGame(Game):
    key = "atrapa"
    title = "Atrapa"
    description = "Atrapa frutas y esquiva bombas"
    layout = "2x4"

    DURATION = 45.0
    SWITCH = 0.25  # tiempo mirando otra columna para mover la canasta
    SPAWN_START = 1.4
    SPAWN_MIN = 0.7
    FALL_TIME_START = 3.2  # segundos que tarda en caer de arriba a la canasta
    FALL_TIME_MIN = 1.8
    BOMB_CHANCE = 0.25
    BOMB_PENALTY = 2
    FRUIT_COLORS = [(231, 76, 60), (243, 156, 18), (155, 89, 182), (241, 196, 15)]

    def __init__(self, w, h, rng, layout=None, duration=None):
        super().__init__(w, h, rng, layout)
        self.cols = self.zones.cols
        self.duration = float(duration or self.DURATION)
        self.basket = self.cols // 2
        self.pending_col = None
        self.pending_since = None
        self.items = []  # dicts: col, y, kind, color
        self.next_spawn = None
        self.last_now = None
        self.caught = 0
        self.missed = 0
        self.bombs = 0
        self.flash = None  # (texto, color, x, hasta)
        self.events = []

    @property
    def basket_y(self):
        return self.h - int(self.h * 0.12)

    def col_center_x(self, col):
        return int((col + 0.5) * self.w / self.cols)

    def column_at(self, x):
        return min(self.cols - 1, max(0, int(x * self.cols / self.w)))

    def _zone_of(self, col):
        return (self.zones.rows - 1) * self.cols + col  # zona de la fila de abajo

    def time_left(self, now):
        return max(0.0, self.duration - (now - self.started_at))

    def _progress(self, now):
        return min(1.0, (now - self.started_at) / self.duration)

    def _move_basket(self, point, now):
        if point is None:
            self.pending_col = None
            return
        col = self.column_at(point[0])
        if col == self.basket:
            self.pending_col = None
        elif col != self.pending_col:
            self.pending_col, self.pending_since = col, now
        elif now - self.pending_since >= self.SWITCH:
            self.basket = col
            self.pending_col = None

    def step(self, point, now):
        dt = 0.0 if self.last_now is None else now - self.last_now
        self.last_now = now
        if self.time_left(now) <= 0:
            self.finished = True
            return
        self._move_basket(point, now)

        p = self._progress(now)
        fall_time = self.FALL_TIME_START - (self.FALL_TIME_START - self.FALL_TIME_MIN) * p
        speed = self.basket_y / fall_time
        if self.next_spawn is None or now >= self.next_spawn:
            kind = "bomba" if self.rng.random() < self.BOMB_CHANCE else "fruta"
            self.items.append({
                "col": self.rng.randrange(self.cols),
                "y": 0.0,
                "kind": kind,
                "color": self.rng.choice(self.FRUIT_COLORS),
            })
            interval = self.SPAWN_START - (self.SPAWN_START - self.SPAWN_MIN) * p
            self.next_spawn = now + interval

        remaining = []
        for item in self.items:
            item["y"] += speed * dt
            if item["y"] < self.basket_y:
                remaining.append(item)
                continue
            x = self.col_center_x(item["col"])
            hit = item["col"] == self.basket
            if item["kind"] == "fruta" and hit:
                self.caught += 1
                self.score += 1
                self.flash = ("+1", GOOD, x, now + 0.5)
                self.events.append(("atrapada", self._zone_of(item["col"])))
            elif item["kind"] == "fruta":
                self.missed += 1
                self.events.append(("perdida", self._zone_of(item["col"])))
            elif hit:
                self.bombs += 1
                self.score = max(0, self.score - self.BOMB_PENALTY)
                self.flash = (f"-{self.BOMB_PENALTY}", BAD, x, now + 0.5)
                self.events.append(("bomba", self._zone_of(item["col"])))
            else:
                self.events.append(("esquivada", self._zone_of(item["col"])))
        self.items = remaining

    def summary(self):
        return f"{self.score} puntos · {self.caught} frutas · {self.bombs} bombas"

    def draw(self, screen, fonts, now):
        screen.fill(BG)
        col_w = self.w / self.cols
        for c in range(1, self.cols):
            x = int(c * col_w)
            pygame.draw.line(screen, GRID, (x, 0), (x, self.h), 1)
        # columna hacia la que se está moviendo la canasta
        if self.pending_col is not None:
            frac = min(1.0, (now - self.pending_since) / self.SWITCH)
            x0 = int(self.pending_col * col_w)
            pygame.draw.rect(screen, (30, 40, 55), (x0, 0, int(col_w), self.h))
            pygame.draw.rect(screen, ACCENT, (x0, self.h - 8, int(col_w * frac), 8))
        rad = int(min(col_w, self.h) * 0.07)
        for item in self.items:
            cx, cy = self.col_center_x(item["col"]), int(item["y"])
            if item["kind"] == "fruta":
                pygame.draw.circle(screen, item["color"], (cx, cy), rad)
                pygame.draw.ellipse(screen, GOOD, (cx, cy - rad - rad // 2, rad // 2 + 6, rad // 2))
            else:
                pygame.draw.circle(screen, (40, 40, 45), (cx, cy), rad)
                pygame.draw.circle(screen, (90, 90, 100), (cx, cy), rad, 3)
                pygame.draw.line(screen, GOLD, (cx, cy - rad), (cx + rad // 2, cy - rad - rad // 2), 4)
                draw_text(screen, fonts.small, "!", (cx, cy), BAD)
        # canasta
        bw, bh = int(col_w * 0.7), int(self.h * 0.07)
        bx = self.col_center_x(self.basket) - bw // 2
        pygame.draw.rect(screen, (160, 110, 60), (bx, self.basket_y, bw, bh), border_radius=12)
        pygame.draw.rect(screen, (200, 150, 90), (bx, self.basket_y, bw, bh), 4, border_radius=12)
        if self.flash and now < self.flash[3]:
            draw_text(screen, fonts.big, self.flash[0], (self.flash[2], self.basket_y - rad * 2),
                      self.flash[1])
        _hud(screen, fonts, f"Puntos: {self.score}", f"Tiempo: {self.time_left(now):.0f}s")


GAMES = [TopoGame, MemoriaGame, QuizGame, AtrapaGame]
GAMES_BY_KEY = {g.key: g for g in GAMES}
