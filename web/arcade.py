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
CALL = (155, 89, 182)
CARD = [(52, 152, 219), (46, 204, 113), (241, 196, 15), (231, 76, 60)]
CALL_CARD = [
    (52, 152, 219), (46, 204, 113), (155, 89, 182),
    (241, 196, 15), (26, 188, 156), (230, 126, 34),
]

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
        return False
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
    return True


def load_minigames(src_dir):
    stubbed = _stub_pygame()
    added = src_dir not in sys.path
    if added:
        sys.path.insert(0, src_dir)
    try:
        from minigames import core, games
    finally:
        if added:
            sys.path.remove(src_dir)
        if stubbed:
            sys.modules.pop("pygame", None)
    return core, games


class Sample:
    def __init__(self, point):
        self.point = point


class CallBoard:
    """Tablero de comunicacion: frases grandes que se anuncian en voz alta."""

    HEADER = 0.21
    DWELL = 1.2
    REPEAT_SECONDS = 3.0
    PHRASES = [
        "Tengo sed",
        "Tengo hambre",
        "Quiero ir al baño",
        "Necesito ayuda",
        "Sí",
        "No",
    ]
    DEACTIVATE = "Desactivar llamada"
    IDLE_STOP = "Sin llamada"
    BACK = "Volver al menu"

    def __init__(self, core, width, height):
        self.core = core
        self.w, self.h = int(width), int(height)
        self.header_h = max(64, int(self.h * self.HEADER))
        self.zones = core.GazeZones(
            self.w, self.h, layout="2x4", horizontal_dividers=[0.58]
        )
        self.picker = core.ZonePicker(self.zones, self.DWELL)
        self.selected = None
        self.seq = 0
        self.hold = None
        self.back = False
        self.notice = ""

    def _is_selectable(self, idx):
        if idx is None:
            return False
        if self.selected is None:
            return idx < len(self.PHRASES) or idx == len(self.PHRASES) + 1
        return idx == len(self.PHRASES)

    def update(self, point, now):
        self.back = False
        if point is None:
            self.picker.reset()
            self.hold = None
            return
        x, y = point
        if y < self.header_h:
            self.picker.reset()
            self.hold = None
            return
        current = self.zones.zone_at(x, y)
        if self.hold is not None:
            # Evita que la misma tarjeta se re-dispare mientras sigues mirandola.
            if current == self.hold:
                self.picker.reset()
                return
            self.hold = None
        if not self._is_selectable(current):
            self.picker.reset()
            return
        chosen = self.picker.update(point, now)
        if chosen is None:
            return
        self.hold = chosen
        self.picker.reset()
        self.seq += 1
        if self.selected is None:
            if chosen < len(self.PHRASES):
                self.selected = chosen
                self.notice = ""
            else:
                self.notice = ""
                self.back = True
        else:
            self.selected = None
            self.notice = "Llamada desactivada"

    def voice_state(self):
        if self.selected is None:
            return self.seq, "", False
        return self.seq, self.PHRASES[self.selected], True

    def _card_box(self, zone):
        top = max(zone["y"], self.header_h)
        return (
            zone["x"] + 10,
            top + 10,
            zone["w"] - 20,
            zone["y"] + zone["h"] - top - 20,
        )

    def draw(self, frame, point):
        img = _dark(frame, 0.9)
        header = (0, 0, self.w, self.header_h)
        img = _fill_rect(img, header, (25, 32, 45), 0.96)
        cv2.line(img, (0, self.header_h), (self.w, self.header_h), _bgr(ACCENT), 2)
        _text(
            img,
            "Servicio de llamada",
            (self.w // 2, int(self.header_h * 0.34)),
            ACCENT,
            1.4,
            3,
            center=True,
        )
        if self.selected is None:
            if self.notice:
                msg = f"{self.notice}. Mira una frase para volver a llamar."
                color = GOLD
            else:
                msg = "Mira una frase 1.2 s; luego se repite sola cada 3 s."
                color = MUTED
        else:
            msg = (
                f"Llamada activa: {self.PHRASES[self.selected]} - bucle cada 3 s. "
                "Puedes mirar a otro lado."
            )
            color = GOOD
        _text_block(
            img,
            msg,
            self.w // 2,
            int(self.header_h * 0.74),
            self.w * 0.94,
            color,
            0.72,
        )

        active_call = self.selected is not None
        for zone in self.zones.rects():
            idx = zone["index"]
            box = self._card_box(zone)
            is_selected = idx == self.selected
            if idx < len(self.PHRASES):
                base = CALL_CARD[idx % len(CALL_CARD)]
                label = self.PHRASES[idx]
            elif idx == len(self.PHRASES):
                base = BAD
                label = self.DEACTIVATE if active_call else self.IDLE_STOP
            else:
                base = MUTED
                label = self.BACK

            if idx < len(self.PHRASES) and active_call and not is_selected:
                fill, alpha = (18, 22, 30), 0.30
                border, thick, text_color = GRID, 2, (95, 105, 120)
            elif is_selected:
                fill, alpha = base, 0.24
                border, thick, text_color = GOOD, 5, FG
            elif idx == len(self.PHRASES) and active_call:
                fill, alpha = base, 0.60
                border, thick, text_color = BAD, 5, FG
            elif idx == len(self.PHRASES):
                fill, alpha = (18, 22, 30), 0.28
                border, thick, text_color = GRID, 2, (95, 105, 120)
            elif active_call:
                fill, alpha = (18, 22, 30), 0.30
                border, thick, text_color = GRID, 2, (95, 105, 120)
            else:
                fill, alpha = base, 0.18
                border, thick, text_color = base, 3, FG

            img = _fill_rect(img, box, fill, alpha)
            cv2.rectangle(
                img,
                (box[0], box[1]),
                (box[0] + box[2], box[1] + box[3]),
                _bgr(border),
                thick,
            )
            _text_block(
                img,
                label,
                box[0] + box[2] // 2,
                box[1] + box[3] // 2,
                box[2] * 0.94,
                text_color,
                0.85 if idx == len(self.PHRASES) else (0.95 if idx > len(self.PHRASES) else 1.0),
                2,
            )
            if (
                self._is_selectable(idx)
                and self.picker.zone == idx
                and self.picker.progress > 0
            ):
                width = int((box[2] - 8) * min(1.0, self.picker.progress))
                bar = GOOD if idx == len(self.PHRASES) else base
                cv2.rectangle(
                    img,
                    (box[0] + 4, box[1] + box[3] - 18),
                    (box[0] + 4 + width, box[1] + box[3] - 6),
                    _bgr(bar),
                    -1,
                )
        return _gaze(img, point)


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
    MENU_TOP = 0.24
    MENU_FOOTER = 0.065
    CHOSEN_TITLES = {
        "clasico": "Tablero de comunicacion y videojuegos",
        "quiz_config": "Quiz docente",
    }
    CHOSEN_HINTS = {
        "clasico": "Mira una tarjeta del menu 1.5 s para empezar.",
        "quiz_config": (
            "La actividad ya esta elegida. Configura el quiz en el panel y "
            "pulsa 'Iniciar quiz'; el video volvera para que el alumno juegue."
        ),
    }

    def __init__(self, gz, core, games, width, height, learning_game_cls=None):
        self.gz = gz
        self.core = core
        self.games = games
        self.learning_game_cls = learning_game_cls
        self.rng = random.Random()
        self.w = self.h = None
        self.game = None
        self.callboard = None
        self.learning_active = False
        # Resumen de la última partida del quiz del docente (lo lee el panel).
        self.last_quiz = None
        self.resize(width, height)

    def resize(self, width, height):
        if (self.w, self.h) == (width, height):
            return
        self.w, self.h = width, height
        self.menu_top = max(72, int(height * self.MENU_TOP))
        self.footer_h = max(22, int(height * self.MENU_FOOTER))
        self.choice_zones = self.gz.GazeZones(
            width,
            height,
            layout="2x2",
            horizontal_dividers=[0.38],
        )
        self.choice_picker = self.core.ZonePicker(self.choice_zones, self.MENU_DWELL)
        self.call_zones = self.gz.GazeZones(width, self.menu_top, layout="1x1")
        self.call_picker = self.core.ZonePicker(self.call_zones, self.MENU_DWELL)
        games_h = max(1, height - self.menu_top - self.footer_h)
        self.game_zones = self.gz.GazeZones(width, games_h, layout="2x2")
        self.game_picker = self.core.ZonePicker(self.game_zones, self.MENU_DWELL)
        self.reset_state()

    def reset_state(self):
        self._save_learning()
        self.state = "menu"
        self.choice_picker.reset()
        self.choice_selected = None
        self.chosen = None
        self.call_picker.reset()
        self.game_picker.reset()
        self.armed_at = None
        self.game = None
        self.callboard = None
        self.results_until = None

    def show_choice(self):
        self._save_learning()
        self.state = "choose"
        self.choice_picker.reset()
        self.choice_selected = None
        self.chosen = None
        self.call_picker.reset()
        self.game_picker.reset()
        self.armed_at = None
        self.game = None
        self.callboard = None
        self.results_until = None

    def choice_result(self):
        """Devuelve la actividad elegida con la mirada y la deja confirmada.

        Al leerla, el video pasa a la pantalla de confirmación y la mirada deja
        de elegir (así no se cambia de actividad sin querer). Para volver a
        elegir hay que llamar a ``show_choice()``.
        """
        if self.state != "choose":
            return None
        choice = self.choice_selected
        if choice is None:
            return None
        self.choice_selected = None
        self.chosen = choice
        self.state = "chosen"
        self.choice_picker.reset()
        return choice

    def _save_learning(self):
        if self.learning_active and self.game is not None and hasattr(self.game, "save_results"):
            try:
                self.game.save_results()
            except OSError:
                pass
            # Resumen para el panel: el alumno y sus aciertos.
            self.last_quiz = {
                "alumno": getattr(self.game, "student", ""),
                "correctas": int(getattr(self.game, "score", 0)),
                "total": len(getattr(self.game, "questions", []) or []),
                "resumen": self.game.summary() if hasattr(self.game, "summary") else "",
            }
        self.learning_active = False

    def _back_to_menu(self, now):
        self._save_learning()
        self.game = None
        self.callboard = None
        self.state = "menu"
        self.call_picker.reset()
        self.game_picker.reset()
        self.armed_at = now + 1.0

    def start_learning(self, questions, student=None, data_dir=None):
        """Inicia el cuestionario del docente sin salir del menu de la camara."""
        if self.learning_game_cls is None:
            raise RuntimeError("Sistema de aprendizaje no disponible")
        self._save_learning()
        self.last_quiz = None
        self.callboard = None
        self.game = self.learning_game_cls(
            self.w,
            self.h,
            self.rng,
            questions=questions,
            student=student,
            data_dir=data_dir,
        )
        self.learning_active = True
        self.state = "game"

    def voice_state(self):
        if self.state != "call" or self.callboard is None:
            return 0, "", False
        return self.callboard.voice_state()

    def step(self, point, now):
        if self.state == "chosen":
            # Actividad ya elegida: la mirada no debe cambiarla sola.
            self.choice_picker.reset()
            return
        if self.state == "choose":
            if point is None:
                self.choice_picker.reset()
                return
            zone = self.choice_picker.update(point, now)
            if zone == 2:
                self.choice_selected = "clasico"
            elif zone == 3:
                self.choice_selected = "quiz_config"
            return
        if self.state == "menu":
            if self.armed_at is None:
                self.armed_at = now + 0.5
                self.call_picker.reset()
                self.game_picker.reset()
                return
            if now < self.armed_at:
                self.call_picker.reset()
                self.game_picker.reset()
                return
            if point is None:
                self.call_picker.reset()
                self.game_picker.reset()
                return
            x, y = point
            if y < self.menu_top:
                self.game_picker.reset()
                zone = self.call_picker.update(point, now)
                if zone is not None:
                    self.callboard = CallBoard(self.core, self.w, self.h)
                    self.state = "call"
            elif y < self.h - self.footer_h:
                self.call_picker.reset()
                zone = self.game_picker.update((x, y - self.menu_top), now)
                if zone is not None:
                    cls = self.games.GAMES[zone]
                    self.game = cls(self.w, self.h, self.rng)
                    self.state = "game"
            else:
                self.call_picker.reset()
                self.game_picker.reset()
        elif self.state == "call":
            self.callboard.update(point, now)
            if self.callboard.back:
                self._back_to_menu(now)
        elif self.state == "game":
            self.game.update(Sample(point=point), now)
            if self.game.finished:
                self._save_learning()
                self.state = "results"
                self.results_until = now + self.RESULT_SECONDS
        else:
            if self.results_until is not None and now >= self.results_until:
                self._back_to_menu(now)

    def draw(self, frame, point, now):
        if self.state == "chosen":
            return self._draw_chosen(frame, point)
        if self.state == "choose":
            return self._draw_choice(frame, point)
        if self.state == "menu":
            return self._draw_menu(frame, point)
        if self.state == "call":
            return self.callboard.draw(frame, point)
        if self.state == "game":
            return self._draw_game(frame, point, now)
        return self._draw_results(frame, now)

    def _draw_choice(self, frame, point):
        img = _dark(frame, 0.9)
        header = (int(self.w * 0.05), int(self.h * 0.05), int(self.w * 0.9), int(self.h * 0.2))
        img = _fill_rect(img, header, (25, 32, 45), 0.9)
        cv2.rectangle(
            img,
            (header[0], header[1]),
            (header[0] + header[2], header[1] + header[3]),
            _bgr(ACCENT),
            3,
        )
        _text(
            img,
            "Elige una actividad",
            (self.w // 2, header[1] + int(header[3] * 0.42)),
            ACCENT,
            1.5,
            4,
            center=True,
        )
        _text(
            img,
            "Mira una opcion 1.5 s para seleccionarla",
            (self.w // 2, header[1] + int(header[3] * 0.78)),
            MUTED,
            0.75,
            2,
            center=True,
        )

        options = [
            (2, "Tablero de comunicacion", "Frases y juegos con la mirada", ACCENT),
            (3, "Quiz del docente", "Responde mirando las opciones", GOLD),
        ]
        for zone_index, title, desc, color in options:
            zone = self.core.zone_rect(self.choice_zones, zone_index)
            looking = self.choice_picker.zone == zone_index
            rect = (zone["x"] + 18, zone["y"] + 14, zone["w"] - 36, zone["h"] - 28)
            img = _fill_rect(img, rect, color, 0.34 if looking else 0.16)
            cv2.rectangle(
                img,
                (rect[0], rect[1]),
                (rect[0] + rect[2], rect[1] + rect[3]),
                _bgr(color),
                4,
            )
            cx = rect[0] + rect[2] // 2
            cy = rect[1] + rect[3] // 2
            _text(img, title, (cx, cy - 22), FG, 1.2, 3, center=True)
            _text_block(img, desc, cx, cy + 34, rect[2] * 0.86, MUTED, 0.75, 2)
            if looking:
                _dwell_bar(
                    img,
                    {"x": zone["x"], "y": zone["y"], "w": zone["w"], "h": zone["h"]},
                    self.choice_picker.progress,
                    color,
                )
        return _gaze(img, point)

    def _draw_chosen(self, frame, point):
        img = _dark(frame, 0.9)
        title = self.CHOSEN_TITLES.get(self.chosen, "Actividad")
        hint = self.CHOSEN_HINTS.get(self.chosen, "")
        color = GOLD if self.chosen == "quiz_config" else ACCENT
        header = (
            int(self.w * 0.05),
            int(self.h * 0.06),
            int(self.w * 0.9),
            int(self.h * 0.3),
        )
        img = _fill_rect(img, header, (25, 32, 45), 0.92)
        cv2.rectangle(
            img,
            (header[0], header[1]),
            (header[0] + header[2], header[1] + header[3]),
            _bgr(color),
            3,
        )
        _text(
            img,
            "Actividad elegida",
            (self.w // 2, header[1] + int(header[3] * 0.22)),
            MUTED,
            0.8,
            2,
            center=True,
        )
        _text_block(
            img,
            title,
            self.w // 2,
            header[1] + int(header[3] * 0.58),
            header[2] * 0.92,
            color,
            1.25,
            3,
        )
        _text_block(img, hint, self.w // 2, int(self.h * 0.56), self.w * 0.82, FG, 0.8)
        _text(
            img,
            "Para cambiar de actividad pulsa 'Volver a elegir'.",
            (self.w // 2, int(self.h * 0.92)),
            MUTED,
            0.6,
            2,
            center=True,
        )
        return _gaze(img, point)

    def _draw_menu(self, frame, point):
        img = _dark(frame, 0.85)
        banner = (12, 12, self.w - 24, self.menu_top - 24)
        looking = self.call_picker.zone == 0
        img = _fill_rect(img, banner, CALL, 0.38 if looking else 0.2)
        cv2.rectangle(
            img,
            (banner[0], banner[1]),
            (banner[0] + banner[2], banner[1] + banner[3]),
            _bgr(CALL),
            4,
        )
        _text(
            img,
            "Servicio de llamada",
            (self.w // 2, banner[1] + banner[3] // 2 - 10),
            CALL,
            1.5,
            4,
            center=True,
        )
        _text_block(
            img,
            "Comunicacion por frases: mira una y se anuncia en voz alta",
            self.w // 2,
            banner[1] + banner[3] // 2 + 30,
            banner[2] * 0.9,
            FG,
            0.65,
        )
        if looking:
            _dwell_bar(
                img,
                {"x": banner[0], "y": banner[1], "w": banner[2], "h": banner[3]},
                self.call_picker.progress,
                CALL,
            )

        for zone in self.game_zones.rects():
            index = zone["index"]
            cls = self.games.GAMES[index]
            color = CARD[index % len(CARD)]
            looking = self.game_picker.zone == index
            top = self.menu_top
            rect = (zone["x"] + 14, zone["y"] + top + 14, zone["w"] - 28, zone["h"] - 34)
            img = _fill_rect(img, rect, color, 0.35 if looking else 0.18)
            cv2.rectangle(img, (int(rect[0]), int(rect[1])),
                          (int(rect[0] + rect[2]), int(rect[1] + rect[3])),
                          _bgr(color), 4)
            cx = zone["x"] + zone["w"] // 2
            cy = zone["y"] + top + zone["h"] // 2
            compact = self.h <= 560
            title_scale = 1.5 if compact else 1.8
            desc_scale = 0.62 if compact else 0.78
            title_dy = -24 if compact else -30
            desc_dy = 34 if compact else 50
            _text(img, cls.title, (cx, cy + title_dy), color, title_scale, 4, center=True)
            _text_block(
                img,
                cls.description,
                cx,
                cy + desc_dy,
                zone["w"] * 0.9,
                FG,
                desc_scale,
            )
            if looking:
                _dwell_bar(
                    img,
                    {"x": zone["x"], "y": zone["y"] + top, "w": zone["w"], "h": zone["h"]},
                    self.game_picker.progress,
                    color,
                )
        _text(img, "Mira una tarjeta 1.5 s para empezar (ojos o nariz)",
              (self.w // 2, self.h - 9), MUTED, 0.55, 2, center=True)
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
        elif game.key in ("quiz", "aprendizaje"):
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
        if game is not None and game.key == "aprendizaje":
            _text(
                img,
                "Reporte guardado en el panel del docente",
                (self.w // 2, int(self.h * 0.58)),
                GOOD,
                0.8,
                2,
                center=True,
            )
        left = max(0, int((self.results_until or 0) - now + 0.99))
        _text(img, f"Volviendo al menu en {left} s", (self.w // 2, int(self.h * 0.8)),
              GOOD, 1.0, 2, center=True)
        return img
