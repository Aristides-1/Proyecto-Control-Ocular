"""Lanzador de los minijuegos: calibración -> menú -> juego -> resultados.

Todo corre en un solo proceso y una sola ventana, así la calibración se hace
una vez y sirve para todos los juegos.
"""

import json
import os
import random
import time

import pygame

from . import core
from .core import (
    ACCENT, BG, FG, GOLD, GOOD, MUTED, Fonts, Scene, ZonePicker,
    draw_dwell_bar, draw_text, draw_wrapped,
)
from .games import GAMES, GAMES_BY_KEY

RECORDS_FILE = "minijuegos_records.json"


def _records_path():
    return os.path.join(core.session_store.SESSIONS_DIR, RECORDS_FILE)


def load_records():
    try:
        with open(_records_path(), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_record(key, score):
    """Guarda el mejor puntaje del juego. Devuelve True si es récord nuevo."""
    records = load_records()
    best = records.get(key)
    if best is not None and score <= best:
        return False
    records[key] = score
    os.makedirs(os.path.dirname(_records_path()), exist_ok=True)
    with open(_records_path(), "w", encoding="utf-8") as fh:
        json.dump(records, fh, indent=2)
    return True


# --------------------------------------------------------------- escenas
class CalibrationScene(Scene):
    """Muestra el punto de calibración mientras la fuente esté calibrando."""

    def __init__(self, w, h, needs_calibration):
        self.w, self.h = w, h
        self.target = None
        self.progress = None
        self.face = True
        self.seen_calibrating = False
        self.started_at = None
        self.finished = not needs_calibration

    # Si el motor nunca entra en modo calibración (p. ej. ya estaba calibrado),
    # se pasa al menú tras unos segundos de seguimiento normal.
    NO_CALIBRATION_GRACE = 3.0

    def update(self, sample, now):
        if self.started_at is None:
            self.started_at = now
        self.face = sample.face
        if sample.calibrating:
            self.seen_calibrating = True
            self.target = sample.calib_point or self.target
            self.progress = sample.calib_progress
        elif sample.point is not None and (
            self.seen_calibrating or now - self.started_at >= self.NO_CALIBRATION_GRACE
        ):
            self.finished = True

    def draw(self, screen, fonts, now):
        screen.fill(BG)
        if self.target is not None:
            pulse = 6 * abs(((now * 2) % 2) - 1)
            pygame.draw.circle(screen, ACCENT, [int(v) for v in self.target], int(26 + pulse), 4)
            pygame.draw.circle(screen, FG, [int(v) for v in self.target], 6)
        title = "Calibrando: mira el círculo azul"
        if self.progress is not None:
            title += f"  {int(self.progress * 100)}%"
        draw_text(screen, fonts.big, title, (self.w / 2, 50), ACCENT)
        if not self.face:
            draw_text(screen, fonts.normal, "No se detecta tu rostro: mira a la cámara con buena luz",
                      (self.w / 2, self.h - 60), GOLD)


class MenuScene(Scene):
    """Cada zona es un juego; mirarla 1.5 s lo abre."""

    DWELL = 1.5

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.zones = core.GazeZones(w, h, layout="2x2")
        self.picker = ZonePicker(self.zones, self.DWELL)
        self.records = load_records()
        self.chosen = None
        self.finished = False
        self.armed_at = None

    def update(self, sample, now):
        if self.armed_at is None:
            # medio segundo sin elegir, para no abrir un juego "de rebote"
            self.armed_at = now + 0.5
        if now < self.armed_at:
            self.picker.reset()
            return
        zone = self.picker.update(sample.point, now)
        if zone is not None and zone < len(GAMES):
            self.chosen = GAMES[zone]
            self.finished = True

    def on_key(self, key):
        index = key - pygame.K_1
        if 0 <= index < len(GAMES):
            self.chosen = GAMES[index]
            self.finished = True

    def draw(self, screen, fonts, now):
        screen.fill(BG)
        colors = [(52, 152, 219), (46, 204, 113), (241, 196, 15), (231, 76, 60)]
        for z in self.zones.rects():
            i = z["index"]
            if i >= len(GAMES):
                continue
            game = GAMES[i]
            color = colors[i % len(colors)]
            looking = self.picker.zone == i
            bottom = 40 if z["row"] == self.zones.rows - 1 else 14  # espacio para el pie
            rect = (z["x"] + 14, z["y"] + 14, z["w"] - 28, z["h"] - 14 - bottom)
            pygame.draw.rect(screen, tuple(int(c * (0.35 if looking else 0.18)) for c in color),
                             rect, border_radius=26)
            pygame.draw.rect(screen, color, rect, 4, border_radius=26)
            cx, cy = z["center"]
            line = fonts.normal.get_linesize()
            title_h = fonts.huge.get_linesize()
            draw_text(screen, fonts.huge, game.title, (cx, cy - title_h * 0.45), color)
            draw_wrapped(screen, fonts.normal, game.description, (cx, cy + title_h * 0.3),
                         z["w"] * 0.85, FG)
            best = self.records.get(game.key)
            if best is not None:
                draw_text(screen, fonts.small, f"Récord: {best}",
                          (cx, cy + title_h * 0.3 + line * 1.3), GOLD)
            if looking:
                draw_dwell_bar(screen, z, self.picker.progress, color)
        draw_text(screen, fonts.small,
                  "Mira un juego 1.5 s para empezar · teclas 1-4 · Esc para salir",
                  (self.w / 2, self.h - 22), MUTED)


class ResultScene(Scene):
    SHOW_SECONDS = 6.0

    def __init__(self, w, h, game, new_record, heatmap=None):
        self.w, self.h = w, h
        self.game = game
        self.new_record = new_record
        self.heatmap = heatmap
        self.until = None
        self.finished = False

    def update(self, sample, now):
        if self.until is None:
            self.until = now + self.SHOW_SECONDS
        if now >= self.until:
            self.finished = True

    def on_key(self, key):
        self.finished = True

    def draw(self, screen, fonts, now):
        screen.fill(BG)
        draw_text(screen, fonts.huge, self.game.title, (self.w / 2, self.h * 0.28), ACCENT)
        draw_text(screen, fonts.big, self.game.summary(), (self.w / 2, self.h * 0.45), FG)
        if self.new_record:
            draw_text(screen, fonts.big, "¡Nuevo récord!", (self.w / 2, self.h * 0.57), GOLD)
        if self.heatmap:
            draw_text(screen, fonts.small, "Mapa de calor guardado en src/sessions/",
                      (self.w / 2, self.h * 0.68), MUTED)
        left = max(0, int((self.until or now) - now + 0.99))
        draw_text(screen, fonts.normal, f"Volviendo al menú en {left} s…",
                  (self.w / 2, self.h * 0.8), GOOD)


# ------------------------------------------------------------------- app
class App:
    def __init__(self, source, screen, game_key=None, layout=None, record=True,
                 seed=None, show_gaze=True, once=False):
        self.source = source
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.fonts = Fonts(self.h)
        self.rng = random.Random(seed)
        self.layout = layout
        self.record = record
        self.show_gaze = show_gaze
        self.once = once or game_key is not None  # con --game: juega una vez y sale
        self.direct_game = GAMES_BY_KEY.get(game_key) if game_key else None
        self.recorder = None
        self.running = True
        self.last_point = None
        self.results = []  # (clave, puntaje, resumen) de cada partida, para tests/logs
        self.scene = CalibrationScene(self.w, self.h, source.needs_calibration)

    # ---- transiciones
    def _after_calibration(self):
        if self.direct_game:
            return self._start(self.direct_game)
        return MenuScene(self.w, self.h)

    def _start(self, game_cls):
        kwargs = {"layout": self.layout} if self.layout else {}
        game = game_cls(self.w, self.h, self.rng, **kwargs)
        self.recorder = core.GameRecorder(self.w, self.h, game) if self.record else None
        self._logged_events = 0
        self._last_log = 0.0
        print(f"[minijuegos] inicia {game.title}")
        return game

    def _finish(self, game):
        heatmap = None
        if self.recorder is not None:
            self._flush_events(game)
            heatmap = self.recorder.finalize().get("heatmap")
            self.recorder = None
        new_record = save_record(game.key, game.score) if self.record else False
        self.results.append((game.key, game.score, game.summary()))
        print(f"[minijuegos] {game.title}: {game.summary()}")
        return ResultScene(self.w, self.h, game, new_record, heatmap)

    def _flush_events(self, game):
        events = getattr(game, "events", [])
        for kind, zone in events[self._logged_events:]:
            center = game.zones.zone_center(zone) if zone is not None else (None, None)
            self.recorder.log_event(kind, zone=zone, x=center[0], y=center[1])
        self._logged_events = len(events)

    def _next_scene(self):
        scene = self.scene
        if isinstance(scene, CalibrationScene):
            return self._after_calibration()
        if isinstance(scene, MenuScene):
            return self._start(scene.chosen)
        if isinstance(scene, core.Game):
            return self._finish(scene)
        if isinstance(scene, ResultScene):
            if self.once:
                self.running = False
                return scene
            return MenuScene(self.w, self.h)
        return MenuScene(self.w, self.h)

    # ---- bucle
    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN:
            ctrl_q = event.key == pygame.K_q and pygame.key.get_mods() & pygame.KMOD_CTRL
            if event.key == pygame.K_ESCAPE or ctrl_q:
                if isinstance(self.scene, core.Game) and not self.once and not ctrl_q:
                    self.scene.finished = True  # Esc en un juego: vuelve al menú
                else:
                    self.running = False
            elif event.key == pygame.K_c:
                self.show_gaze = not self.show_gaze
            else:
                self.scene.on_key(event.key)

    def tick(self, now):
        """Un frame: leer mirada, actualizar, dibujar."""
        sample = self.source.read(self.w, self.h)
        self.last_point = sample.point
        self.scene.update(sample, now)

        if isinstance(self.scene, core.Game) and self.recorder is not None:
            self._flush_events(self.scene)
            if sample.point is not None and now - self._last_log >= 1 / 30:
                self._last_log = now
                self.recorder.log_sample(point=sample.point, event="minijuego", timestamp=time.time())

        if self.scene.finished:
            self.scene = self._next_scene()
            return

        self.scene.draw(self.screen, self.fonts, now)
        if self.show_gaze and sample.point is not None and not sample.calibrating:
            pygame.draw.circle(self.screen, (255, 0, 100), [int(v) for v in sample.point], 10, 3)

    def run(self, max_frames=None, clock_fn=time.monotonic, fps=60):
        clock = pygame.time.Clock()
        frames = 0
        try:
            while self.running:
                for event in pygame.event.get():
                    self.handle_event(event)
                if not self.running:
                    break
                self.tick(clock_fn())
                pygame.display.flip()
                frames += 1
                if max_frames is not None and frames >= max_frames:
                    break
                if fps:
                    clock.tick(fps)
        finally:
            if self.recorder is not None:
                self.recorder.finalize()
                self.recorder = None
            self.source.close()
        return self.results


def main(argv=None):
    import argparse

    from .gaze_input import make_source

    parser = argparse.ArgumentParser(description="Minijuegos controlados con la mirada")
    parser.add_argument("--input", default="auto", choices=["auto", "v4", "v3", "mouse"],
                        help="fuente de mirada (auto: v4 -> v3 -> mouse)")
    parser.add_argument("--game", choices=sorted(GAMES_BY_KEY), help="abrir un juego directo")
    parser.add_argument("--layout", choices=["2x2", "2x4", "3x3"],
                        help="cambiar la cuadrícula de zonas (Topo, Memoria, Atrapa)")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--points", type=int, default=20, help="puntos de calibración")
    parser.add_argument("--windowed", action="store_true", help="ventana en vez de pantalla completa")
    parser.add_argument("--no-record", action="store_true", help="no guardar sesiones ni récords")
    args = parser.parse_args(argv)

    try:
        source = make_source(args.input, camera=args.camera, calibration_points=args.points)
    except RuntimeError as exc:
        raise SystemExit(f"[minijuegos] {exc}")
    pygame.init()
    pygame.font.init()
    if args.windowed:
        info = pygame.display.Info()
        screen = pygame.display.set_mode((int(info.current_w * 0.8), int(info.current_h * 0.8)))
    else:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.display.set_caption("Eye Motion - Minijuegos")
    try:
        App(source, screen, game_key=args.game, layout=args.layout,
            record=not args.no_record).run()
    finally:
        pygame.quit()
