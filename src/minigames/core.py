"""Piezas comunes de los minijuegos.

Reutiliza la plantilla del proyecto:
- ``GazeZones`` / ``DwellTracker`` (src/gaze_zones.py): la pantalla se divide
  en zonas grandes y mirar una zona un rato equivale a un "clic".
- ``SessionStore`` (src/session_store.py): cada partida queda grabada en
  ``src/sessions/<id>/`` con su CSV y su mapa de calor.
"""

import os
import sys

_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from gaze_zones import DwellTracker, GazeZones  # noqa: E402
import session_store  # noqa: E402

# ----------------------------------------------------------------- colores
BG = (12, 16, 24)
FG = (235, 240, 245)
MUTED = (140, 150, 165)
GRID = (55, 65, 80)
GOOD = (46, 204, 113)
BAD = (231, 76, 60)
ACCENT = (52, 152, 219)
GOLD = (241, 196, 15)


class ZonePicker:
    """Elegir una zona con la mirada: mirarla ``dwell`` segundos la "pulsa".

    Tras cada pulsación se rearma solo, así se puede pulsar la misma zona
    dos veces seguidas (necesario en Memoria).
    """

    def __init__(self, zones, dwell):
        self.zones = zones
        self.tracker = DwellTracker(zones, dwell_seconds=dwell)
        self.zone = None
        self.progress = 0.0

    def reset(self):
        self.tracker.reset()
        self.zone = None
        self.progress = 0.0

    def update(self, point, now):
        """Devuelve la zona pulsada en este frame, o ``None``."""
        if point is None:
            self.reset()
            return None
        zone, progress, triggered = self.tracker.update(point[0], point[1], now)
        self.zone, self.progress = zone, progress
        if triggered:
            self.reset()
            return zone
        return None


class Fonts:
    def __init__(self, height):
        import pygame

        def make(size, bold=True):
            try:
                return pygame.font.SysFont("Arial", size, bold=bold)
            except Exception:
                return pygame.font.Font(None, size)

        unit = max(12, int(height / 30))
        self.small = make(int(unit * 0.8), bold=False)
        self.normal = make(unit)
        self.big = make(int(unit * 1.8))
        self.huge = make(int(unit * 3.2))


def draw_text(screen, font, text, center, color=FG):
    surface = font.render(str(text), True, color)
    rect = surface.get_rect(center=(int(center[0]), int(center[1])))
    screen.blit(surface, rect)
    return rect


def wrap_text(font, text, max_width):
    words, lines, line = str(text).split(), [], ""
    for word in words:
        probe = f"{line} {word}".strip()
        if font.size(probe)[0] <= max_width or not line:
            line = probe
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def draw_wrapped(screen, font, text, center, max_width, color=FG):
    lines = wrap_text(font, text, max_width)
    step = font.get_linesize()
    top = center[1] - step * (len(lines) - 1) / 2
    for i, line in enumerate(lines):
        draw_text(screen, font, line, (center[0], top + i * step), color)


def draw_grid(screen, zones, color=GRID):
    import pygame

    for z in zones.rects():
        pygame.draw.rect(screen, color, (z["x"], z["y"], z["w"], z["h"]), 1)


def draw_dwell_bar(screen, zone_rect, progress, color=GOOD):
    """Barra en el borde inferior de la zona que se está mirando."""
    import pygame

    if progress <= 0:
        return
    w = int(zone_rect["w"] * min(1.0, progress))
    pygame.draw.rect(
        screen, color, (zone_rect["x"], zone_rect["y"] + zone_rect["h"] - 12, w, 12)
    )


def draw_ring(screen, center, radius, progress, color=GOOD, width=8):
    """Arco de progreso alrededor de un objetivo."""
    import math
    import pygame

    if progress <= 0:
        return
    rect = pygame.Rect(0, 0, radius * 2, radius * 2)
    rect.center = (int(center[0]), int(center[1]))
    start = math.pi / 2
    pygame.draw.arc(screen, color, rect, start, start + 2 * math.pi * min(1.0, progress), width)


def zone_rect(zones, index):
    for z in zones.rects():
        if z["index"] == index:
            return z
    return None


# ----------------------------------------------------------------- escenas
class Scene:
    """Una pantalla del juego. ``App`` llama update -> draw cada frame."""

    finished = False

    def update(self, sample, now):
        pass

    def draw(self, screen, fonts, now):
        pass

    def on_key(self, key):
        pass


class Game(Scene):
    """Base de los minijuegos: zonas, puntaje y grabación de la sesión."""

    key = "game"
    title = "Juego"
    description = ""
    layout = "2x2"

    def __init__(self, w, h, rng, layout=None):
        self.w, self.h = int(w), int(h)
        self.rng = rng
        self.zones = GazeZones(self.w, self.h, layout=layout or self.layout)
        self.score = 0
        self.finished = False
        self.started_at = None

    # se llama al terminar; texto corto para la pantalla de resultados
    def summary(self):
        return f"{self.score} puntos"

    def update(self, sample, now):
        if self.started_at is None:
            self.started_at = now
        self.step(sample.point, now)

    def step(self, point, now):  # pragma: no cover - lo implementa cada juego
        raise NotImplementedError


class GameRecorder(session_store.SessionStore):
    """Graba la partida sin pisar la calibración ni las zonas guardadas."""

    def __init__(self, w, h, game):
        import time

        session_id = f"{time.strftime('%Y%m%d_%H%M%S')}_{game.key}"
        super().__init__(w, h, mode=f"minijuego_{game.key}", zones=game.zones,
                         session_id=session_id)

    def _save_reusable(self):
        # Los minijuegos no deben reemplazar reusable_calibration_map.json ni
        # reusable_zones.json, que pertenecen al flujo de calibración.
        pass
