"""Pruebas de la elección de actividad por mirada (pantalla posterior a calibrar).

No usan cámara ni Streamlit: simulan la mirada sobre las dos tarjetas y
comprueban que la elección se confirma, que la mirada deja de cambiarla y que
volver a elegir la descarta.
"""

import importlib.util
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
W, H = 640, 480
DT = 0.05


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def modules():
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    gz = _load("web_test_gaze_zones_choice", os.path.join(SRC, "gaze_zones.py"))
    arcade = _load("web_test_arcade_choice", os.path.join(ROOT, "web", "arcade.py"))
    core, games = arcade.load_minigames(SRC)
    return arcade, gz, core, games


def _arcade(modules):
    arcade, gz, core, games = modules
    return arcade, arcade.Arcade(gz, core, games, W, H)


def _mirar(app, zone, seconds=2.0, start=0.0):
    """Mantiene la mirada en una zona hasta que se dispara la elección."""
    point = app.choice_zones.zone_center(zone)
    now = start
    while now < start + seconds:
        app.step(point, now)
        now += DT
    return now


def test_mirar_el_quiz_confirma_la_eleccion(modules):
    _arcade_mod, app = _arcade(modules)
    app.show_choice()

    now = _mirar(app, 3)
    assert app.choice_result() == "quiz_config"
    assert app.state == "chosen"

    frame = np.zeros((H, W, 3), np.uint8)
    out = app.draw(frame, app.choice_zones.zone_center(3), now)
    assert out.shape == frame.shape
    # La pantalla de confirmación se dibuja: cambia el frame negro.
    assert out.any()


def test_volver_a_elegir_rearma_la_pantalla(modules):
    _arcade_mod, app = _arcade(modules)
    app.show_choice()
    _mirar(app, 2)

    assert app.choice_result() == "clasico"
    # Ya está confirmada: no se repite hasta volver a la pantalla de elección.
    assert app.choice_result() is None

    app.show_choice()
    assert app.state == "choose"
    _mirar(app, 3, start=10.0)
    assert app.choice_result() == "quiz_config"


def test_tras_elegir_la_mirada_no_cambia_la_actividad(modules):
    _arcade_mod, app = _arcade(modules)
    app.show_choice()
    _mirar(app, 3)
    assert app.choice_result() == "quiz_config"

    # Mirar la otra tarjeta ya no cambia nada: sigue el quiz.
    _mirar(app, 2, start=10.0)
    assert app.state == "chosen"
    assert app.chosen == "quiz_config"
    assert app.choice_result() is None


def test_la_mirada_se_descarta_una_vez_confirmada(modules):
    _arcade_mod, app = _arcade(modules)
    app.show_choice()
    point = app.choice_zones.zone_center(3)

    now = 0.0
    elegido = None
    while elegido is None and now < 5:
        app.step(point, now)
        elegido = app.choice_result()
        now += DT

    assert elegido == "quiz_config"
    # Ya no se repite la elección en la siguiente lectura ni al seguir mirando.
    assert app.choice_result() is None
    app.step(point, now)
    assert app.choice_selected is None


def test_reset_state_descarta_la_confirmacion(modules):
    _arcade_mod, app = _arcade(modules)
    app.show_choice()
    _mirar(app, 2)
    assert app.choice_result() == "clasico"

    app.reset_state()
    assert app.state == "menu"
    assert app.choice_result() is None
    assert app.chosen is None


class _FakeArcade:
    def __init__(self, state="choose", pending="quiz_config"):
        self.state = state
        self.pending = pending

    def choice_result(self):
        value, self.pending = self.pending, None
        return value


class _FakeProcessor:
    def __init__(self, arcade):
        self.arcade = arcade


class _FakeStream:
    def __init__(self, arcade):
        self.video_processor = _FakeProcessor(arcade)


@pytest.fixture(scope="module")
def panel():
    return _load("web_test_choice_panel", os.path.join(ROOT, "web", "choice_panel.py"))


def test_el_panel_ignora_la_eleccion_si_el_video_ya_confirmo(panel):
    """Al pulsar 'Volver a elegir' la elección anterior no debe rebotar."""
    arcade = _FakeArcade()
    stream = _FakeStream(arcade)
    assert panel._choice_result(stream) == "quiz_config"

    # El video ya pasó a la pantalla de confirmación: no se acepta otra lectura
    # aunque la elección siga guardada.
    arcade.state = "chosen"
    assert panel._choice_result(stream) is None

    assert panel._choice_result(_FakeStream(None)) is None
    assert panel._choice_result(object()) is None


def test_el_video_espera_al_quiz_sin_mostrar_el_menu(panel):
    """Entre calibrar y configurar el quiz no debe verse el menú clásico."""
    assert panel.mensaje_video("quiz_config", False) is not None
    # Durante el quiz el video sí juega: se dibuja la actividad normal.
    assert panel.mensaje_video("quiz_config", True) is None
    assert panel.mensaje_video("clasico", False) is None
    assert panel.mensaje_video(None, False) is None


def test_el_video_solo_se_oculta_al_configurar_el_quiz(panel):
    assert panel.ocultar_video("quiz_config") is True
    assert panel.ocultar_video(None) is False
    assert panel.ocultar_video("clasico") is False
    # Durante el quiz el video vuelve: el alumno responde mirándolo.
    assert panel.ocultar_video("quiz_running") is False


def test_la_regla_css_apunta_al_contenedor_del_video(panel):
    oculto = panel.video_css(True)
    visible = panel.video_css(False)
    # La regla debe usar la misma clave con la que se dibuja el video.
    assert f".st-key-{panel.VIDEO_KEY}" in oculto
    assert "display: none" in oculto
    # Al mostrarlo se deja que el CSS de Streamlit decida (no se fuerza otro valor).
    assert "display: revert" in visible
    assert "display: none" not in visible


def test_ocultar_ahora_necesita_video_vivo(panel, monkeypatch):
    estado = {}
    monkeypatch.setattr(panel.st, "session_state", estado, raising=False)

    estado["activity"] = "quiz_config"
    estado["video_vivo"] = True
    estado["calibrado"] = True
    assert panel.ocultar_ahora() is True
    # Si la cámara se cayó no se oculta: hay que poder pulsar START.
    estado["video_vivo"] = False
    assert panel.ocultar_ahora() is False
    estado["video_vivo"] = True
    estado["activity"] = None
    assert panel.ocultar_ahora() is False


def test_el_video_se_ve_mientras_calibra(panel, monkeypatch):
    """El círculo de calibración no se puede tapar (afecta a nariz y ojos)."""
    estado = {}
    monkeypatch.setattr(panel.st, "session_state", estado, raising=False)
    estado["activity"] = "quiz_config"
    estado["video_vivo"] = True
    estado["calibrado"] = False
    assert panel.ocultar_ahora() is False

    estado["calibrado"] = True
    assert panel.ocultar_ahora() is True


def test_sincronizar_video_anota_camara_y_calibracion(panel, monkeypatch):
    estado = {}
    monkeypatch.setattr(panel.st, "session_state", estado, raising=False)

    class _Calibrado:
        calibrated = True
        arcade = None

    class _Stream:
        video_processor = _Calibrado()

    panel.sincronizar_video(_Stream())
    assert estado == {"video_vivo": True, "calibrado": True}

    panel.sincronizar_video(None)
    assert estado == {"video_vivo": False, "calibrado": False}


def test_el_panel_sabe_cuando_termino_el_quiz(panel):
    class _EnCurso:
        state = "game"
        learning_active = True

    class _Terminado:
        state = "results"
        learning_active = False

    assert panel._quiz_status(_EnCurso(), False) == "en-curso"
    assert panel._quiz_status(_Terminado(), True) == "terminado"
    # Antes de que el hilo del video arranque, no se puede dar por terminado.
    assert panel._quiz_status(_Terminado(), False) == "esperando"
    assert panel._quiz_status(None, True) == "sin-camara"


def test_volver_a_preguntas_deja_el_panel_docente(panel, monkeypatch):
    estado = {"activity": "quiz_running", "quiz_empezado": True}
    monkeypatch.setattr(panel.st, "session_state", estado, raising=False)
    stream = _FakeStream(_FakeArcadeState("game"))

    panel._volver_a_preguntas(stream)

    assert estado["activity"] == "quiz_config"
    assert estado["quiz_empezado"] is False
    assert stream.video_processor.request_menu is True


class _FakeLearningGame:
    student = "Ana"
    score = 3
    questions = ["q1", "q2", "q3", "q4"]

    def save_results(self):
        return {"alumno": "Ana"}

    def summary(self):
        return "3 de 4 correctas"


def test_el_arcade_guarda_el_resumen_del_quiz(modules):
    _arcade_mod, app = _arcade(modules)
    app.game = _FakeLearningGame()
    app.learning_active = True

    app._save_learning()

    assert app.last_quiz == {
        "alumno": "Ana",
        "correctas": 3,
        "total": 4,
        "resumen": "3 de 4 correctas",
    }


class _FakeLearningCls:
    def __init__(self, w, h, rng, questions=None, student=None, data_dir=None):
        self.student = student
        self.score = 0
        self.questions = list(questions or [])

    def save_results(self):
        return None

    def summary(self):
        return ""


def test_iniciar_otro_quiz_olvida_el_resumen_anterior(modules):
    _arcade_mod, app = _arcade(modules)
    app.learning_game_cls = _FakeLearningCls
    app.last_quiz = {"alumno": "Ana", "correctas": 3, "total": 4, "resumen": ""}

    app.start_learning(["p1", "p2"], "Luis")

    assert app.last_quiz is None
    assert app.state == "game"
    assert app.game.student == "Luis"


class _FakeArcadeState:
    def __init__(self, state):
        self.state = state


def test_clasico_saca_el_video_de_la_pantalla_de_eleccion(panel):
    """Si la portada eligió 'clásico', las tarjetas del video no deben quedarse."""
    stream = _FakeStream(_FakeArcadeState("choose"))
    assert panel._sincronizar_clasico(stream) is True
    assert stream.video_processor.request_menu is True
    # El procesador lo recuerda: al recalibrar entra directo al menú.
    assert stream.video_processor.activity == "clasico"

    # El video ya está confirmando la elección: también se lleva al menú.
    confirmando = _FakeStream(_FakeArcadeState("chosen"))
    assert panel._sincronizar_clasico(confirmando) is True
    assert confirmando.video_processor.request_menu is True

    # Si ya está en el menú o jugando, no se toca el estado actual.
    assert panel._sincronizar_clasico(_FakeStream(_FakeArcadeState("menu"))) is False
    assert panel._sincronizar_clasico(_FakeStream(_FakeArcadeState("game"))) is False


def test_volver_a_elegir_regresa_a_la_portada(panel, monkeypatch):
    estado = {
        "empezar": True,
        "activity": "clasico",
        "actividad_inicial": "clasico",
        "quiz_resultado": {"alumno": "Ana"},
        "quiz_empezado": True,
        "quiz_student": "Ana",
        "reset_count": 2,
        "otra_clave": "se conserva",
    }
    consulta = {"perfil": "clasico"}
    monkeypatch.setattr(panel.st, "session_state", estado, raising=False)
    monkeypatch.setattr(panel.st, "query_params", consulta, raising=False)

    panel._volver_a_portada()

    # El perfil se olvida y el siguiente run dibuja la portada otra vez.
    assert estado == {"reset_count": 3, "otra_clave": "se conserva"}
    # Sin ?perfil= una recarga ya no reentra al perfil anterior.
    assert consulta == {}


def test_volver_a_elegir_sin_perfil_en_la_url(panel, monkeypatch):
    estado = {"activity": "quiz_config"}
    consulta = {}
    monkeypatch.setattr(panel.st, "session_state", estado, raising=False)
    monkeypatch.setattr(panel.st, "query_params", consulta, raising=False)

    panel._volver_a_portada()

    assert estado == {"reset_count": 1}
    assert consulta == {}


def test_aplicar_actividad_de_la_portada_no_pide_elegir(panel, monkeypatch):
    estado = {}
    monkeypatch.setattr(panel.st, "session_state", estado, raising=False)

    stream = _FakeStream(_FakeArcadeState("choose"))
    panel._aplicar_actividad(stream, "clasico")
    assert estado["activity"] == "clasico"
    assert stream.video_processor.request_menu is True

    # Con el quiz no se pide el menú: su panel aparece bajo el video oculto.
    estado.clear()
    stream = _FakeStream(_FakeArcadeState("choose"))
    panel._aplicar_actividad(stream, "quiz_config")
    assert estado["activity"] == "quiz_config"
    assert not hasattr(stream.video_processor, "request_menu")
