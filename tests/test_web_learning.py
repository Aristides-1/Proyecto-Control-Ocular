"""Pruebas de la integración web del sistema de aprendizaje.

No usan cámara ni Streamlit: simulan la mirada y comprueban que el Arcade
puede cambiar del menú al cuestionario del docente y guardar el resultado.
"""

import importlib.util
import os
import sys
import types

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
    gz = _load("web_test_gaze_zones_learning", os.path.join(SRC, "gaze_zones.py"))
    arcade = _load("web_test_arcade_learning", os.path.join(ROOT, "web", "arcade.py"))
    core, games = arcade.load_minigames(SRC)
    from minigames import learning
    from minigames.learning_game import LearningGame

    return arcade, gz, core, games, learning, LearningGame


def _arcade(modules):
    arcade, gz, core, games, _learning, learning_game = modules
    return arcade, arcade.Arcade(
        gz, core, games, W, H, learning_game_cls=learning_game
    )


def test_arcade_inicia_aprendizaje_y_guarda_el_reporte(modules, tmp_path):
    arcade, app = _arcade(modules)
    questions = [
        ("Pregunta 1", ["Azul", "Rojo", "Verde", "Negro"], 0),
        ("Pregunta 2", ["Uno", "Dos", "Tres", "Cuatro"], 2),
    ]
    app.start_learning(questions, "Ana", str(tmp_path))
    assert app.state == "game"
    assert app.game.key == "aprendizaje"
    assert app.voice_state() == (0, "", False)

    now = 0.0
    while not app.game.finished and now < 60:
        game = app.game
        point = game.zones.zone_center(game.question[2])
        app.step(point, now)
        frame = np.zeros((H, W, 3), np.uint8)
        out = app.draw(frame, point, now)
        assert out is not None and out.shape == frame.shape
        now += DT

    assert app.game.finished and app.state == "results"
    saved = modules[4].load_results(str(tmp_path))
    assert len(saved) == 1
    assert saved[0]["alumno"] == "Ana"
    assert saved[0]["correctas"] == 2 and saved[0]["total"] == 2

    frame = np.zeros((H, W, 3), np.uint8)
    assert app.draw(frame, None, now) is not None


def test_arcade_modo_eleccion_espera_sin_abrir_el_menu(modules):
    _arcade_mod, app = _arcade(modules)
    app.show_choice()
    assert app.state == "choose"

    app.step(app.call_zones.zone_center(0), 0.0)
    assert app.state == "choose"
    assert app.callboard is None and app.game is None

    frame = np.zeros((H, W, 3), np.uint8)
    assert app.draw(frame, None, 0.0) is not None


def test_arcade_vuelve_al_menu_sin_guardar_si_se_cancela(modules, tmp_path):
    _arcade_mod, app = _arcade(modules)
    app.start_learning([("P", ["A", "B", "C", "D"], 0)], "Luis", str(tmp_path))
    app._back_to_menu(1.0)
    assert app.state == "menu" and app.game is None
    assert modules[4].load_results(str(tmp_path)) == []


def test_arcade_guarda_parcial_al_volver_al_menu(modules, tmp_path):
    _arcade_mod, app = _arcade(modules)
    questions = [
        ("Pregunta 1", ["Azul", "Rojo", "Verde", "Negro"], 0),
        ("Pregunta 2", ["Uno", "Dos", "Tres", "Cuatro"], 2),
    ]
    app.start_learning(questions, "Luis", str(tmp_path))

    now = 0.0
    while not app.game.detail and now < 30:
        game = app.game
        point = game.zones.zone_center(game.question[2])
        app.step(point, now)
        now += DT

    assert app.game.detail
    app._back_to_menu(now)
    saved = modules[4].load_results(str(tmp_path))
    assert len(saved) == 1
    assert saved[0]["alumno"] == "Luis"
    assert saved[0]["total"] == 1
    assert saved[0]["correctas"] == 1


def test_load_minigames_no_borra_un_pygame_ya_importado(modules):
    """El stub es temporal: si pygame ya estaba cargado, debe seguir ahí."""
    arcade = modules[0]
    fake = types.ModuleType("pygame")
    previous = sys.modules.get("pygame")
    sys.modules["pygame"] = fake
    try:
        arcade.load_minigames(SRC)
        assert sys.modules.get("pygame") is fake
    finally:
        if previous is None:
            sys.modules.pop("pygame", None)
        else:
            sys.modules["pygame"] = previous
