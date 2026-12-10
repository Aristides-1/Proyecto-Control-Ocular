"""Menu y minijuegos para la demo web, dibujados con OpenCV.

Reutiliza la logica de ``src/minigames/games.py`` y ``core.py``. Como esas
funciones solo usan pygame para dibujar (y aqui se pinta sobre el frame de
la webcam), se inyecta un stub de pygame durante el import.
"""

import random
import sys
import types
import unicodedata

import cv2

BG = (12, 16, 24)
FG = (235, 240, 245)
MUTED = (140, 150, 165)
GRID = (55, 65, 80)
GOOD = (46, 204, 113)
BAD = (231, 76, 60)
ACCENT = (52, 152, 219)
GOLD = (241, 196, 15)
CARD = [(52, 152, 219), (46, 204, 113), (241, 196, 15), (231, 76, 60)]

FONT = cv2.FONT_HERSHEY_SIMPLEX

_ASCII_MAP = str.maketrans({
    "·": "-", "¡": "!", "¿": "?", "…": "...", "–": "-", "—": "-", "×": "x",
})


def _ascii(text):
    """OpenCV Hershey solo dibuja ASCII: normaliza acentos y simbolos."""
    text = str(text).translate(_ASCII_MAP)
    text = unicodedata.normalize("NFKD", text)
    return text.encode("ascii", "ignore").decode("ascii")


def _stub_pygame():
    if "pygame" in sys.modules:
        return
    stub = types.ModuleType("pygame")

    class Rect:
        def __init__(self, x=0, y=0, w=0, h=0):
            self.x, self.y, self.w, self.h = x, y, w, h

        @property
        def center(self):
            return (self.x + self.w // 2, self.y + self.h // 2)

        @property
        def bottom(self):
            return self.y + self.h

    stub.Rect = Rect
    sys.modules["pygame"] = stub


def load_minigames(src_dir):
    _stub_pygame()
    added = src_dir not in sys.path
    if added:
        sys.path.insert(0, src_dir)
    try:
        from minigames import core, games
    finally:
        if added:
            sys.path.remove(src_dir)
        sys.modules.pop("pygame", None)
    return core, games


class Sample:
    def __init__(self, point):
        self.point = point


def _bgr(rgb):
    return (int(rgb[2]), int(rgb[1]), int(rgb[0]))


def _text(img, text, org, color=FG, scale=0.8, thick=2, center=False):
    text = _ascii(text)
    (tw, th), _ = cv2.getTextSize(text, FONT, scale, thick)
    x, y = org
    if center:
        x -= tw // 2
        y += th // 2
    cv2.putText(img, text, (int(x), int(y)), FONT, scale, _bgr(color), thick, cv2.LINE_AA)
    return tw, th


def _wrap(text, max_width, scale=0.8, thick=2):
    words, lines, line = _ascii(text).split(), [], ""
    for word in words:
        probe = f"{line} {word}".strip()
        width = cv2.getTextSize(probe, FONT, scale, thick)[0][0]
        if width <= max_width or not line:
            line = probe
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _text_block(img, text, cx, cy, max_width, color=FG, scale=0.8, thick=2):
    lines = _wrap(text, max_width, scale, thick)
    step = int(cv2.getTextSize("Ag", FONT, scale, thick)[0][1] * 1.7)
    top = cy - step * (len(lines) - 1) / 2
    for i, line in enumerate(lines):
        _text(img, line, (cx, top + i * step), color, scale, thick, center=True)


def _dark(img, alpha=0.85):
    overlay = img.copy()
    cv2.rectangle(overlay, (0, 0), (img.shape[1], img.shape[0]), _bgr(BG), -1)
    return cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)


def _grid(img, zones, color=GRID):
    for z in zones.rects():
        cv2.rectangle(img, (z["x"], z["y"]), (z["x"] + z["w"], z["y"] + z["h"]),
                      _bgr(color), 1)


def _fill_rect(img, rect, color, alpha):
    overlay = img.copy()
    cv2.rectangle(overlay, (int(rect[0]), int(rect[1])),
                  (int(rect[0] + rect[2]), int(rect[1] + rect[3])), _bgr(color), -1)
    return cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)


def _dwell_bar(img, zone, progress, color=GOOD):
    if progress <= 0:
        return
    width = int(zone["w"] * min(1.0, progress))
    cv2.rectangle(img, (zone["x"], zone["y"] + zone["h"] - 12),
                  (zone["x"] + width, zone["y"] + zone["h"] - 3), _bgr(color), -1)


def _ring(img, center, radius, progress, color=GOOD, thick=4):
    end = int(360 * min(1.0, max(0.0, progress)))
    if end > 0:
        cv2.ellipse(img, center, (radius, radius), -90, 0, end, _bgr(color), thick)


def _gaze(img, point):
    if point is None:
        return img
    center = (int(point[0]), int(point[1]))
    cv2.circle(img, center, 18, _bgr(GOOD), 3)
    cv2.circle(img, center, 4, _bgr(GOOD), -1)
    return img


def _hud(img, left, right):
    _text(img, left, (int(img.shape[1] * 0.05), 32), MUTED, 0.7)
    tw = cv2.getTextSize(right, FONT, 0.7, 2)[0][0]
    _text(img, right, (img.shape[1] - tw - int(img.shape[1] * 0.05), 32), MUTED, 0.7)


class Arcade:
    MENU_DWELL = 1.5
    RESULT_SECONDS = 6.0

    def __init__(self, gz, core, games, width, height):
        self.gz = gz
        self.core = core
        self.games = games
        self.rng = random.Random()
        self.w = self.h = None
        self.resize(width, height)
        self.state = "menu"
        self.picker.reset()
        self.armed_at = None
        self.game = None
        self.results_until = None

    def resize(self, width, height):
        if (self.w, self.h) == (width, height):
            return
        self.w, self.h = width, height
        self.menu_zones = self.gz.GazeZones(width, height, layout="2x2")
        self.picker = self.core.ZonePicker(self.menu_zones, self.MENU_DWELL)
        self.reset_state()

    def reset_state(self):
        self.state = "menu"
        self.picker.reset()
        self.armed_at = None
        self.game = None
        self.results_until = None

    def _back_to_menu(self, now):
        self.game = None
        self.state = "menu"
        self.picker.reset()
        self.armed_at = now + 0.5

    def step(self, point, now):
        if self.state == "menu":
            if self.armed_at is None:
                self.armed_at = now + 0.5
                self.picker.reset()
                return
            if now < self.armed_at:
                self.picker.reset()
                return
            zone = self.picker.update(point, now)
            if zone is not None and zone < len(self.games.GAMES):
                cls = self.games.GAMES[zone]
                self.game = cls(self.w, self.h, self.rng)
                self.state = "game"
        elif self.state == "game":
            self.game.update(Sample(point=point), now)
            if self.game.finished:
                self.state = "results"
                self.results_until = now + self.RESULT_SECONDS
        else:
            if self.results_until is not None and now >= self.results_until:
                self._back_to_menu(now)

    def draw(self, frame, point, now):
        if self.state == "menu":
            return self._draw_menu(frame, point)
        if self.state == "game":
            return self._draw_game(frame, point, now)
        return self._draw_results(frame, now)

    def _draw_menu(self, frame, point):
        img = _dark(frame, 0.85)
        for zone in self.menu_zones.rects():
            index = zone["index"]
            if index >= len(self.games.GAMES):
                continue
            cls = self.games.GAMES[index]
            color = CARD[index % len(CARD)]
            looking = self.picker.zone == index
            rect = (zone["x"] + 14, zone["y"] + 14, zone["w"] - 28, zone["h"] - 34)
            img = _fill_rect(img, rect, color, 0.35 if looking else 0.18)
            cv2.rectangle(img, (int(rect[0]), int(rect[1])),
                          (int(rect[0] + rect[2]), int(rect[1] + rect[3])),
                          _bgr(color), 4)
            cx, cy = zone["center"]
            _text(img, cls.title, (cx, cy - 20), color, 1.6, 4, center=True)
            _text_block(img, cls.description, cx, cy + 45, zone["w"] * 0.85, FG, 0.7)
            if looking:
                _dwell_bar(img, zone, self.picker.progress, color)
        _text(img, "Mira un juego 1.5 s para empezar (ojos o nariz)",
              (self.w // 2, self.h - 22), MUTED, 0.6, 2, center=True)
        return _gaze(img, point)

    def _draw_game(self, frame, point, now):
        game = self.game
        if game.started_at is None:
            game.started_at = now
        img = _dark(frame, 0.85)
        if game.key == "topo":
            img = self._draw_topo(img, game, now)
        elif game.key == "memoria":
            img = self._draw_memoria(img, game, now)
        elif game.key == "quiz":
            img = self._draw_quiz(img, game, now)
        else:
            img = self._draw_atrapa(img, game, now)
        return _gaze(img, point)

    def _draw_topo(self, img, game, now):
        _grid(img, game.zones)
        if game.flash and now < game.flash[2]:
            z = self.core.zone_rect(game.zones, game.flash[0])
            cv2.rectangle(img, (z["x"], z["y"]), (z["x"] + z["w"], z["y"] + z["h"]),
                          _bgr(game.flash[1]), 6)
        if game.mole is not None:
            z = self.core.zone_rect(game.zones, game.mole)
            cx, cy = z["center"]
            radius = int(min(z["w"], z["h"]) * 0.28)
            cv2.circle(img, (cx, cy), radius, _bgr((120, 80, 45)), -1)
            cv2.circle(img, (cx, cy + radius // 3), radius // 2, _bgr((165, 120, 80)), -1)
            for dx in (-radius // 3, radius // 3):
                cv2.circle(img, (cx + dx, cy - radius // 4), radius // 7, _bgr(FG), -1)
                cv2.circle(img, (cx + dx, cy - radius // 4), radius // 14, (0, 0, 0), -1)
            cv2.circle(img, (cx, cy + radius // 8), radius // 8, _bgr((230, 120, 140)), -1)
            if game.picker.zone == game.mole:
                _ring(img, (cx, cy), radius + 16, game.picker.progress)
            frac = max(0.0, (game.mole_until - now) / game.mole_time)
            cv2.rectangle(img, (z["x"] + 10, z["y"] + 10),
                          (z["x"] + 10 + int((z["w"] - 20) * frac), z["y"] + 16),
                          _bgr(GOLD), -1)
        _hud(img, f"Golpes: {game.score}", f"Tiempo: {game.time_left(now):.0f}s")
        return img

    def _draw_memoria(self, img, game, now):
        lit = game.lit if (game.state == "show" or now < game.lit_until) else None
        for z in game.zones.rects():
            color = game.COLORS[z["index"] % len(game.COLORS)]
            on = z["index"] == lit
            rect = (z["x"] + 8, z["y"] + 8, z["w"] - 16, z["h"] - 16)
            img = _fill_rect(img, rect, color, 0.9 if on else 0.22)
            if game.state == "input" and game.picker.zone == z["index"]:
                _dwell_bar(img, z, game.picker.progress, FG)
        if game.state == "show":
            msg = "Observa la secuencia"
        elif game.state == "input":
            msg = f"Tu turno: {game.index}/{len(game.sequence)}"
        else:
            msg = "Bien" if game.sequence else "Preparate"
        img = _fill_rect(img, (self.w * 0.25, self.h * 0.44, self.w * 0.5, self.h * 0.12),
                         BG, 0.85)
        _text(img, msg, (self.w // 2, self.h // 2 + 18), FG, 1.1, 3, center=True)
        _hud(img, f"Ronda: {len(game.sequence)}", f"Aciertos: {game.score}")
        return img

    def _draw_quiz(self, img, game, now):
        text, options, correct = game.question
        answers_top = int(self.h * game.ANSWERS_TOP)
        for z in game.zones.rects():
            idx = z["index"]
            color = GRID
            if game.answer is not None:
                if idx == correct:
                    color = GOOD
                elif idx == game.answer[0]:
                    color = BAD
            top = max(z["y"], answers_top)
            box = (z["x"] + 10, top + 10, z["w"] - 20, z["y"] + z["h"] - top - 20)
            cv2.rectangle(img, (box[0], box[1]), (box[0] + box[2], box[1] + box[3]),
                          _bgr(color), 4)
            _text_block(img, options[idx], box[0] + box[2] // 2, box[1] + box[3] // 2,
                        box[2] * 0.85, FG, 0.9, 2)
            if game.answer is None and game.picker.zone == idx and game.picker.progress > 0:
                width = int((box[2] - 8) * game.picker.progress)
                cv2.rectangle(img, (box[0] + 4, box[1] + box[3] - 16),
                              (box[0] + 4 + width, box[1] + box[3] - 4),
                              _bgr(ACCENT), -1)
        band_top = int(self.h * game.BAND_TOP)
        band_bottom = int(self.h * game.BAND_BOTTOM)
        band = (int(self.w * 0.04), band_top, int(self.w * 0.92), band_bottom - band_top)
        img = _fill_rect(img, band, (25, 32, 45), 0.95)
        cv2.rectangle(img, (band[0], band[1]), (band[0] + band[2], band[1] + band[3]),
                      _bgr(ACCENT), 2)
        _text_block(img, text, band[0] + band[2] // 2, band[1] + band[3] // 2,
                    band[2] * 0.92, FG, 0.85, 2)
        _hud(img, f"Pregunta {game.current + 1}/{len(game.questions)}",
             f"Correctas: {game.score}")
        return img

    def _draw_atrapa(self, img, game, now):
        cols = game.cols
        col_w = self.w / cols
        for c in range(1, cols):
            x = int(c * col_w)
            cv2.line(img, (x, 0), (x, self.h), _bgr(GRID), 1)
        if game.pending_col is not None:
            frac = min(1.0, (now - game.pending_since) / game.SWITCH)
            x0 = int(game.pending_col * col_w)
            img = _fill_rect(img, (x0, 0, col_w, self.h), (30, 40, 55), 0.5)
            cv2.rectangle(img, (x0, self.h - 8), (x0 + int(col_w * frac), self.h - 2),
                          _bgr(ACCENT), -1)
        radius = int(min(col_w, self.h) * 0.07)
        for item in game.items:
            cx, cy = game.col_center_x(item["col"]), int(item["y"])
            if item["kind"] == "fruta":
                cv2.circle(img, (cx, cy), radius, _bgr(item["color"]), -1)
            else:
                cv2.circle(img, (cx, cy), radius, _bgr((40, 40, 45)), -1)
                cv2.circle(img, (cx, cy), radius, _bgr((90, 90, 100)), 3)
                _text(img, "!", (cx, cy), BAD, 1.0, 3, center=True)
        bw, bh = int(col_w * 0.7), int(self.h * 0.07)
        bx = game.col_center_x(game.basket) - bw // 2
        img = _fill_rect(img, (bx, game.basket_y, bw, bh), (160, 110, 60), 0.95)
        cv2.rectangle(img, (bx, game.basket_y), (bx + bw, game.basket_y + bh),
                      _bgr((200, 150, 90)), 4)
        if game.flash and now < game.flash[3]:
            _text(img, game.flash[0], (game.flash[2], game.basket_y - radius * 2),
                  game.flash[1], 1.0, 3, center=True)
        _hud(img, f"Puntos: {game.score}", f"Tiempo: {game.time_left(now):.0f}s")
        return img

    def _draw_results(self, frame, now):
        img = _dark(frame, 0.9)
        game = self.game
        title = game.title if game is not None else "Juego"
        summary = game.summary() if game is not None else ""
        _text(img, title, (self.w // 2, int(self.h * 0.28)), ACCENT, 2.0, 5, center=True)
        _text_block(img, summary, self.w // 2, int(self.h * 0.45), self.w * 0.8, FG, 1.0)
        left = max(0, int((self.results_until or 0) - now + 0.99))
        _text(img, f"Volviendo al menu en {left} s", (self.w // 2, int(self.h * 0.8)),
              GOOD, 1.0, 2, center=True)
        return img
