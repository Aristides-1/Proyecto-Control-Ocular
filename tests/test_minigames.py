"""Pruebas de los minijuegos sin cámara ni ventana real.

Se simula la mirada con funciones y el reloj con un contador, así cada
prueba es rápida y determinista:  python -m pytest tests/test_minigames.py
"""

import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import numpy as np  # noqa: E402
import pygame  # noqa: E402
import pytest  # noqa: E402

from minigames import app as app_mod  # noqa: E402
from minigames import core  # noqa: E402
from minigames.gaze_input import GazeSample, ScriptedSource, V3Source, V4Source  # noqa: E402
from minigames.games import (  # noqa: E402
    GAMES, AtrapaGame, MemoriaGame, QuizGame, TopoGame,
)

W, H = 1280, 800
DT = 1 / 30  # 30 "frames" por segundo simulados


def play(game, gaze_fn, max_seconds=300):
    """Corre ``game`` hasta que termine. ``gaze_fn(game) -> (x, y) | None``."""
    now = 0.0
    while not game.finished and now < max_seconds:
        game.update(GazeSample(point=gaze_fn(game)), now)
        now += DT
    assert game.finished, "el juego no terminó"
    return now


def center(game, zone):
    return game.zones.zone_center(zone)


@pytest.fixture(autouse=True)
def tmp_sessions(tmp_path, monkeypatch):
    """Las sesiones de prueba van a una carpeta temporal."""
    monkeypatch.setattr(core.session_store, "SESSIONS_DIR", str(tmp_path))
    monkeypatch.setattr(core.session_store, "REUSABLE_ZONES_PATH", str(tmp_path / "z.json"))
    monkeypatch.setattr(core.session_store, "REUSABLE_CALIB_PATH", str(tmp_path / "c.json"))
    return tmp_path


# ------------------------------------------------------------- ZonePicker
def test_zone_picker_dispara_tras_dwell_y_se_rearma():
    zones = core.GazeZones(W, H, layout="2x2")
    picker = core.ZonePicker(zones, dwell=1.0)
    p = zones.zone_center(3)
    fired = [t for t in np.arange(0, 2.6, 0.1) if picker.update(p, float(t)) is not None]
    # dispara ~1 s después de entrar y se rearma para volver a disparar
    assert len(fired) == 2
    assert 0.95 <= fired[0] <= 1.15


def test_zone_picker_sin_rostro_reinicia():
    zones = core.GazeZones(W, H)
    picker = core.ZonePicker(zones, dwell=0.5)
    picker.update(zones.zone_center(0), 0.0)
    picker.update(None, 0.3)
    assert picker.update(zones.zone_center(0), 0.6) is None  # el conteo volvió a empezar


# -------------------------------------------------------------- juegos
def test_topo_mirando_al_topo_golpea_todos():
    game = TopoGame(W, H, random.Random(1), duration=20)
    play(game, lambda g: center(g, g.mole) if g.mole is not None else (W / 2, H / 2))
    assert game.score >= 8
    assert game.misses == 0


def test_topo_no_repite_zona_seguida():
    game = TopoGame(W, H, random.Random(11), duration=30)
    play(game, lambda g: center(g, g.mole) if g.mole is not None else None)
    zones = [z for _, z in game.events]
    assert len(zones) > 10
    assert all(a != b for a, b in zip(zones, zones[1:]))


def test_topo_sin_mirar_se_escapan():
    game = TopoGame(W, H, random.Random(1), duration=15)
    play(game, lambda g: None)
    assert game.score == 0
    assert game.misses >= 3


def test_topo_acelera_con_los_golpes():
    game = TopoGame(W, H, random.Random(1))
    t0 = game.mole_time
    game.score = 10
    assert game.mole_time < t0
    game.score = 1000
    assert game.mole_time == TopoGame.MOLE_TIME_MIN


def follow_memoria(g):
    if g.state != "input":
        return None
    return center(g, g.sequence[g.index])


def test_memoria_jugador_perfecto_gana():
    game = MemoriaGame(W, H, random.Random(2))
    play(game, follow_memoria, max_seconds=600)
    assert game.won
    assert game.score == MemoriaGame.MAX_ROUNDS


def test_memoria_permite_repetir_la_misma_zona():
    rng = random.Random(0)
    game = MemoriaGame(W, H, rng)
    game.sequence = [1, 1]  # misma zona dos veces seguidas
    game.state, game.state_since = "show", 0.0
    now = 0.0
    while game.state != "pause" and not game.finished and now < 60:
        game.update(GazeSample(point=follow_memoria(game)), now)
        now += DT
    assert not game.finished and game.score == 2


def test_memoria_error_termina():
    game = MemoriaGame(W, H, random.Random(3))

    def wrong(g):
        if g.state != "input":
            return None
        return center(g, (g.sequence[g.index] + 1) % 4)

    play(game, wrong)
    assert game.score == 0
    assert game.events[-1][0] == "error"


def test_memoria_tiempo_agotado():
    game = MemoriaGame(W, H, random.Random(3))
    play(game, lambda g: None)
    assert game.events[-1][0] == "tiempo_agotado"


def test_quiz_todas_correctas_y_todas_mal():
    good = QuizGame(W, H, random.Random(4))
    play(good, lambda g: center(g, g.question[2]))
    assert good.score == len(good.questions) == QuizGame.ROUNDS

    bad = QuizGame(W, H, random.Random(4))
    play(bad, lambda g: center(g, (g.question[2] + 1) % 4))
    assert bad.score == 0


def test_quiz_no_responde_mientras_se_lee():
    game = QuizGame(W, H, random.Random(5))
    correct = game.question[2]
    now = 0.0
    while now < QuizGame.READ_TIME - 0.05:
        game.update(GazeSample(point=center(game, correct)), now)
        now += DT
    assert game.answer is None and game.score == 0


def test_quiz_mirar_la_pregunta_no_selecciona():
    game = QuizGame(W, H, random.Random(5))
    band = game.question_rect()
    # toda la franja de arriba (pregunta y marcador) es zona muerta
    top = QuizGame.ANSWERS_TOP * H
    for corner in (band.center, (5, 5), (W - 5, top - 2), (band.left + 5, band.bottom - 5)):
        now = 0.0
        while now < 15:
            game.update(GazeSample(point=corner), now)
            now += DT
        assert game.answer is None and game.current == 0


def test_quiz_respuestas_debajo_de_la_pregunta():
    game = QuizGame(W, H, random.Random(5))
    band = game.question_rect()
    for z in game.zones.rects():
        box = game.answer_rect(z)
        assert box.top > band.bottom and not box.colliderect(band)
        # mirar el centro del recuadro visible elige esa respuesta
        assert game.zones.zone_at(*box.center) == z["index"]


def look_at_fruit(g):
    fruits = [i for i in g.items if i["kind"] == "fruta"]
    if not fruits:
        return None
    target = max(fruits, key=lambda i: i["y"])
    return (g.col_center_x(target["col"]), H / 2)


def test_atrapa_jugador_que_sigue_las_frutas():
    game = AtrapaGame(W, H, random.Random(12), duration=40)
    play(game, look_at_fruit)
    assert game.caught > 2 * game.missed
    assert game.score > 10


def test_atrapa_sin_mirar_se_pierden_frutas():
    game = AtrapaGame(W, H, random.Random(12), duration=30)
    play(game, lambda g: None)
    assert game.missed > game.caught  # la canasta se queda quieta en el centro


def test_atrapa_canasta_cambia_solo_tras_mirar_un_rato():
    game = AtrapaGame(W, H, random.Random(1))
    start = game.basket
    left = (game.col_center_x(0), H / 2)
    game.update(GazeSample(point=left), 0.0)
    game.update(GazeSample(point=left), 0.1)
    assert game.basket == start
    game.update(GazeSample(point=left), 0.3)
    assert game.basket == 0


def test_atrapa_bomba_resta_puntos():
    game = AtrapaGame(W, H, random.Random(1))
    game.update(GazeSample(point=None), 0.0)
    game.score = 5
    game.next_spawn = 99
    game.items = [{"col": game.basket, "y": game.basket_y - 1, "kind": "bomba", "color": (0, 0, 0)}]
    game.update(GazeSample(point=None), 0.1)
    assert game.score == 5 - AtrapaGame.BOMB_PENALTY and game.bombs == 1


@pytest.mark.parametrize("cls", GAMES)
@pytest.mark.parametrize("layout", ["2x2", "2x4", "3x3"])
def test_todos_los_juegos_dibujan_en_cualquier_layout(cls, layout):
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    fonts = core.Fonts(H)
    game = cls(W, H, random.Random(7), layout=layout)
    rng = random.Random(8)
    now = 0.0
    for _ in range(200):  # mirada al azar, solo comprobamos que no falle
        game.update(GazeSample(point=(rng.uniform(0, W), rng.uniform(0, H))), now)
        if game.finished:
            break
        game.draw(screen, fonts, now)
        now += DT


# ---------------------------------------------------------- app completa
class Player:
    """Jugador simulado: elige cada juego en el menú y lo juega bien."""

    def __init__(self, order):
        self.order = list(order)
        self.app = None

    def __call__(self, w, h):
        scene = self.app.scene
        if isinstance(scene, app_mod.MenuScene):
            if not self.order:
                return None
            index = [g.key for g in app_mod.GAMES].index(self.order[0])
            return scene.zones.zone_center(index)
        if isinstance(scene, TopoGame):
            return center(scene, scene.mole) if scene.mole is not None else None
        if isinstance(scene, MemoriaGame):
            return follow_memoria(scene)
        if isinstance(scene, QuizGame):
            return center(scene, scene.question[2])
        if isinstance(scene, AtrapaGame):
            return look_at_fruit(scene)
        return (w / 2, h / 2)  # calibración / resultados: mirando al centro


def run_app(app, seconds):
    now = 0.0
    while app.running and now < seconds:
        app.tick(now)
        now += DT
    return now


def test_flujo_completo_calibracion_menu_juegos(tmp_sessions, monkeypatch):
    # juegos más cortos para que la prueba sea rápida
    monkeypatch.setattr(TopoGame, "DURATION", 10.0)
    monkeypatch.setattr(MemoriaGame, "MAX_ROUNDS", 3)
    monkeypatch.setattr(QuizGame, "ROUNDS", 3)
    monkeypatch.setattr(AtrapaGame, "DURATION", 15.0)
    monkeypatch.setattr(app_mod.ResultScene, "SHOW_SECONDS", 1.0)

    pygame.init()
    screen = pygame.display.set_mode((W, H))
    order = ["topo", "memoria", "quiz", "atrapa"]
    player = Player(order)
    source = ScriptedSource(player, calibration_frames=30)
    application = app_mod.App(source, screen, seed=9)
    player.app = application

    def advance_order():
        played = [r[0] for r in application.results]
        player.order = [k for k in order if k not in played]

    now = 0.0
    while now < 400 and len(application.results) < len(order):
        application.tick(now)
        advance_order()
        now += DT

    assert [r[0] for r in application.results] == order
    scores = {k: s for k, s, _ in application.results}
    assert scores["topo"] >= 3 and scores["memoria"] == 3
    assert scores["quiz"] == 3 and scores["atrapa"] >= 3

    # una sesión por juego, con CSV, JSON y mapa de calor
    sessions = sorted(p for p in tmp_sessions.iterdir() if p.is_dir())
    assert len(sessions) == 4
    for folder in sessions:
        assert (folder / "data.csv").exists()
        assert (folder / "session.json").exists()
        assert (folder / "heatmap.png").exists()
    # récords guardados y archivos reutilizables NO tocados
    assert set(app_mod.load_records()) == set(order)
    assert not (tmp_sessions / "z.json").exists()
    assert not (tmp_sessions / "c.json").exists()


def test_escape_en_juego_vuelve_al_menu():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    application = app_mod.App(ScriptedSource(lambda w, h: None), screen, record=False)
    application.tick(0.0)  # sin calibración -> menú
    assert isinstance(application.scene, app_mod.MenuScene)
    application.scene.on_key(pygame.K_1)
    application.tick(0.1)
    assert isinstance(application.scene, TopoGame)
    application.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
    application.tick(0.2)
    assert isinstance(application.scene, app_mod.ResultScene)
    assert application.running


# --------------------------------------------------- fuentes de mirada
class FakeCapture:
    def __init__(self):
        self.frame = np.zeros((480, 640, 3), np.uint8)
        self.closed = False

    def read(self):
        return True, self.frame

    def close(self):
        self.closed = True


class FakeV4:
    """Imita EyeGestures_v4.step: 3 frames calibrando y luego seguimiento."""

    def __init__(self):
        self.n = 0
        self.engine = type("E", (), {"calib_max": 0, "calib_counter": 0})()

    def step(self, frame, w, h):
        self.n += 1
        if self.n == 2:
            return None, None, None  # sin rostro
        if self.n <= 4:
            self.engine.calib_counter = self.n
            return [10.0, 10.0], True, [w / 2, h / 2]
        return [w * 2, -50.0], False, [0, 0]  # fuera de pantalla -> se recorta


def test_v4_source_calibra_y_recorta():
    cap = FakeCapture()
    src = V4Source(capture=cap, gestures=FakeV4(), calibration_points=4)
    s1 = src.read(W, H)
    assert s1.calibrating and s1.calib_point == (W / 2, H / 2)
    assert src.gestures.engine.calib_max == 4
    s2 = src.read(W, H)
    assert s2.point is None and not s2.face and s2.calibrating
    src.read(W, H), src.read(W, H)
    s5 = src.read(W, H)
    assert not s5.calibrating
    assert s5.point == (W - 1, 0.0)
    src.close()
    assert cap.closed


class FakeV3:
    def __init__(self):
        self.map = None

    def uploadCalibrationMap(self, points, context):
        self.map = points

    def step(self, frame, calibrate, w, h, context):
        ev = type("Ev", (), {"point": (100.0, 200.0)})()
        if calibrate:
            idx = getattr(self, "i", 0)
            self.i = idx + 1
            target = self.map[idx % len(self.map)]
            cal = type("C", (), {"point": (target[0] * w, target[1] * h)})()
            return ev, cal
        return ev, None


def test_v3_source_termina_calibracion():
    src = V3Source(capture=FakeCapture(), gestures=FakeV3(), calibration_points=3, seed=1)
    samples = [src.read(W, H) for _ in range(6)]
    assert [s.calibrating for s in samples[:4]] == [True] * 4
    assert not samples[4].calibrating and samples[4].point == (100.0, 200.0)


def test_v3_real_con_frame_negro_no_falla():
    try:
        from eyeGestures import EyeGestures_v3  # noqa: F401
        src = V3Source(capture=FakeCapture(), calibration_points=3)
    except Exception as exc:  # p. ej. mediapipe sin "solutions"
        pytest.skip(f"EyeGestures v3 no utilizable aquí: {exc}")
    sample = src.read(W, H)
    assert sample.point is None and not sample.face


def test_auto_usa_mouse_si_la_camara_no_abre(monkeypatch):
    from minigames import gaze_input as gi

    def no_camera(*args, **kwargs):
        raise gi.CameraError("sin cámara")

    monkeypatch.setattr(gi, "v4_available", lambda: False)
    monkeypatch.setattr(gi, "v3_available", lambda: True)
    monkeypatch.setattr(gi, "V3Source", no_camera)
    assert isinstance(gi.make_source("auto"), gi.MouseSource)
    with pytest.raises(gi.CameraError):
        gi.make_source("v3")


# ------------------------------------------------------------ modo cabeza
from minigames import head_input  # noqa: E402
from minigames.head_input import HeadSource, head_signal  # noqa: E402


def fake_face(dx, dy, shift=(0.0, 0.0), scale=1.0):
    """Landmarks de una cara con la nariz girada (dx, dy), movida y escalada."""
    pts = [(0.5, 0.5)] * 478
    fw, fh = 0.2 * scale, 0.4 * scale
    sx, sy = 0.5 + shift[0], 0.5 + shift[1]
    pts = list(pts)
    pts[head_input.LEFT_CHEEK] = (sx - fw / 2, sy)
    pts[head_input.RIGHT_CHEEK] = (sx + fw / 2, sy)
    pts[head_input.FOREHEAD] = (sx, sy - fh / 2)
    pts[head_input.CHIN] = (sx, sy + fh / 2)
    pts[head_input.NOSE] = (sx + dx * fw, sy + dy * fh)
    return pts


def turn_for(fx, fy):
    """Giro que hace una persona para apuntar a (fx, fy) de la pantalla.
    La cámara no está espejada: girar a la derecha mueve la nariz a la izquierda."""
    return -(fx - 0.5) * 0.5, (fy - 0.5) * 0.35 + 0.05


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += DT
        return self.t


def calibrated_head(look=None):
    """HeadSource calibrado por un usuario simulado que apunta a cada objetivo."""
    state = {"target": None, "face": True, "shift": (0, 0), "scale": 1.0}

    def landmarks(frame):
        if not state["face"]:
            return None
        fx, fy = state["target"]
        return fake_face(*turn_for(fx, fy), shift=state["shift"], scale=state["scale"])

    src = HeadSource(capture=FakeCapture(), landmark_fn=landmarks, clock=Clock())
    for _ in range(2000):
        state["target"] = (head_input.TARGETS[min(src.target_index, 4)])
        sample = src.read(W, H)
        if not src.calibrating:
            break
    assert not src.calibrating
    return src, state


def test_head_signal_no_cambia_si_te_mueves_o_acercas():
    base = head_signal(fake_face(0.1, -0.05))
    moved = head_signal(fake_face(0.1, -0.05, shift=(0.15, -0.1), scale=1.6))
    assert base == pytest.approx(moved)


def test_cabeza_apunta_donde_miras():
    src, state = calibrated_head()
    for fx, fy in [(0.5, 0.5), (0.2, 0.3), (0.8, 0.75), (0.1, 0.9)]:
        state["target"] = (fx, fy)
        src.reset_smoothing()
        x, y = src.read(W, H).point
        assert x == pytest.approx(fx * W, abs=W * 0.03)
        assert y == pytest.approx(fy * H, abs=H * 0.03)


def test_cabeza_tolera_moverse_tras_calibrar():
    src, state = calibrated_head()
    state["target"] = (0.75, 0.25)
    state["shift"], state["scale"] = (0.12, 0.05), 1.3  # se movió y se acercó
    src.reset_smoothing()
    x, y = src.read(W, H).point
    assert x == pytest.approx(0.75 * W, abs=W * 0.03)
    assert y == pytest.approx(0.25 * H, abs=H * 0.03)


def test_cabeza_sin_rostro_reinicia_el_objetivo():
    state = {"face": True}

    def landmarks(frame):
        return fake_face(0, 0) if state["face"] else None

    src = HeadSource(capture=FakeCapture(), landmark_fn=landmarks, clock=Clock())
    for _ in range(int(1.5 / DT)):
        src.read(W, H)
    assert src.samples[0]  # ya estaba juntando muestras del centro
    state["face"] = False
    sample = src.read(W, H)
    assert sample.calibrating and not sample.face and src.samples[0] == []


def test_tecla_r_recalibra_y_vuelve_al_menu():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    src, state = calibrated_head()
    state["target"] = (0.5, 0.5)
    application = app_mod.App(src, screen, record=False)
    application.scene = app_mod.MenuScene(W, H)
    application.scene.on_key(pygame.K_2)
    application.tick(0.0)
    assert isinstance(application.scene, MemoriaGame)
    application.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r, mod=0))
    assert isinstance(application.scene, app_mod.CalibrationScene) and src.calibrating
    now = 0.0
    while not isinstance(application.scene, app_mod.MenuScene) and now < 60:
        state["target"] = head_input.TARGETS[min(src.target_index, 4)]
        application.tick(now)
        now += DT
    assert isinstance(application.scene, app_mod.MenuScene)


def test_landmarks_reales_con_frame_negro():
    try:
        fn = head_input.make_landmark_fn()
    except Exception as exc:
        pytest.skip(f"sin detector de rostro aquí: {exc}")
    assert fn(np.zeros((480, 640, 3), np.uint8)) is None


# ------------------------------------------------- elegir el modo de control
def test_pantalla_de_modo_con_clic_y_teclas():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    scene = app_mod.ModeScene(W, H)
    scene.draw(screen, core.Fonts(H), 0.0)
    rects = scene.rects()
    assert len(rects) == 3 and all(screen.get_rect().contains(r) for r in rects)
    assert scene.pick_at((5, 5)) is None and not scene.finished
    assert scene.pick_at(rects[1].center) == "cabeza" and scene.finished
    for key, mode in [(pygame.K_1, "auto"), (pygame.K_2, "cabeza"), (pygame.K_3, "mouse")]:
        s = app_mod.ModeScene(W, H); s.on_key(key)
        assert s.finished and s.choice == mode
    s = app_mod.ModeScene(W, H); s.on_key(pygame.K_ESCAPE)
    assert s.finished and s.cancelled


def test_choose_input_devuelve_el_modo_elegido():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2, mod=0))
    assert app_mod.choose_input(screen) == "cabeza"
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
    assert app_mod.choose_input(screen) is None


def test_main_pasa_el_modo_elegido_a_make_source(monkeypatch):
    import minigames.gaze_input as gi
    seen = {}

    class StopApp(Exception):
        pass

    def fake_make_source(kind, **kw):
        seen["kind"] = kind
        raise StopApp

    monkeypatch.setattr(gi, "make_source", fake_make_source)
    monkeypatch.setattr(app_mod, "choose_input", lambda screen: "mouse")
    with pytest.raises(StopApp):
        app_mod.main(["--windowed"])
    assert seen["kind"] == "mouse"
    with pytest.raises(StopApp):
        app_mod.main(["--windowed", "--input", "cabeza"])
    assert seen["kind"] == "cabeza"


def test_boton_minijuegos_de_eye_motion_pasa_el_modo(monkeypatch):
    """El menú Tk (src/__init__.py) lanza minijuegos.py con --input <modo>."""
    import ast
    src = open(os.path.join(ROOT, "src", "__init__.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EyeControlApp_TK")
    names = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
    assert {"play_minigames", "launch_minigames"} <= names
    modes = next(n for n in cls.body if isinstance(n, ast.Assign)
                 and getattr(n.targets[0], "id", "") == "MINIGAME_MODES")
    assert [e.elts[0].value for e in modes.value.elts] == ["auto", "cabeza", "mouse"]
    assert '["--input", mode]' in src
