"""Pruebas del tablero "Servicio de llamada" de la demo web.

No usan camara ni navegador: simulan la mirada y comprueban la logica de
seleccion y el estado que consume el puente de voz del navegador.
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
def arcade_module():
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    gz = _load("web_test_gaze_zones", os.path.join(SRC, "gaze_zones.py"))
    arcade = _load("web_test_arcade", os.path.join(ROOT, "web", "arcade.py"))
    core, games = arcade.load_minigames(SRC)
    return arcade, gz, core, games


def _arcade(arcade_module):
    arcade, gz, core, games = arcade_module
    return arcade, arcade.Arcade(gz, core, games, W, H)


def _dwell(app, point, now, seconds):
    for _ in range(int(seconds / DT) + 1):
        now += DT
        app.step(point, now)
        frame = np.zeros((H, W, 3), np.uint8)
        out = app.draw(frame, point, now)
        assert out is not None and out.shape == frame.shape
    return now


def _open_callboard(arcade_module):
    arcade, app = _arcade(arcade_module)
    now = _dwell(app, app.call_zones.zone_center(0), 0.0, 2.2)
    assert app.state == "call"
    return arcade, app, now


def test_menu_abre_servicio_y_selecciona_frase(arcade_module):
    arcade, app = _arcade(arcade_module)
    assert app.call_zones.layout == "1x1"
    assert len(app.call_zones.rects()) == 1
    banner = app.call_zones.rects()[0]
    assert (banner["x"], banner["y"], banner["w"], banner["h"]) == (
        0, 0, W, app.menu_top
    )

    now = _dwell(app, app.call_zones.zone_center(0), 0.0, 2.2)
    assert app.state == "call"
    assert app.voice_state() == (0, "", False)

    cards = app.callboard.zones.rects()
    now = _dwell(app, cards[0]["center"], now, 1.6)
    seq, phrase, active = app.voice_state()
    assert phrase == "Tengo sed" and active

    # Mantener la mirada en la misma tarjeta no debe reiniciar el anuncio.
    _dwell(app, cards[0]["center"], now, 3.0)
    assert app.voice_state() == (seq, "Tengo sed", True)


def test_llamada_activa_bloquea_las_demas_frases(arcade_module):
    arcade, app, now = _open_callboard(arcade_module)
    cards = app.callboard.zones.rects()

    now = _dwell(app, cards[1]["center"], now, 1.6)
    seq, phrase, active = app.voice_state()
    assert phrase == "Tengo hambre" and active
    assert app.callboard._is_selectable(6)
    assert not app.callboard._is_selectable(0)
    assert not app.callboard._is_selectable(7)

    # Mirar otras frases o "Volver al menu" no debe cambiar la llamada.
    now = _dwell(app, cards[2]["center"], now, 2.2)
    now = _dwell(app, cards[4]["center"], now, 2.2)
    now = _dwell(app, cards[7]["center"], now, 2.2)
    assert app.state == "call"
    assert app.voice_state() == (seq, "Tengo hambre", True)

    # Solo "Desactivar llamada" sigue activo durante la llamada.
    now = _dwell(app, cards[6]["center"], now, 1.6)
    assert app.state == "call"
    assert app.voice_state()[2] is False
    assert app.voice_state()[0] > seq
    assert app.callboard.notice == "Llamada desactivada"
    assert app.callboard._is_selectable(0)
    assert app.callboard._is_selectable(7)
    assert not app.callboard._is_selectable(6)


def test_desactivar_permite_volver_a_elegir_y_volver_al_menu(arcade_module):
    arcade, app, now = _open_callboard(arcade_module)
    cards = app.callboard.zones.rects()

    now = _dwell(app, cards[1]["center"], now, 1.6)
    assert app.voice_state()[1] == "Tengo hambre"
    now = _dwell(app, cards[6]["center"], now, 1.6)
    assert app.voice_state()[2] is False

    now = _dwell(app, cards[2]["center"], now, 1.6)
    seq, phrase, active = app.voice_state()
    assert phrase == "Quiero ir al baño" and active
    assert app.callboard.notice == ""

    now = _dwell(app, cards[6]["center"], now, 1.6)
    assert app.voice_state()[2] is False
    _dwell(app, cards[7]["center"], now, 1.6)
    assert app.state == "menu"
    assert app.voice_state() == (0, "", False)


def test_boton_sin_llamada_solo_funciona_con_llamada_activa(arcade_module):
    arcade, app, now = _open_callboard(arcade_module)
    cards = app.callboard.zones.rects()

    _dwell(app, cards[6]["center"], now, 2.2)
    assert app.state == "call"
    assert app.voice_state() == (0, "", False)
    assert app.callboard.notice == ""
    assert app.callboard.selected is None


def test_menu_sigue_mapeando_los_cuatro_juegos(arcade_module):
    arcade, app = _arcade(arcade_module)
    zone = app.game_zones.zone_center(1)
    point = (zone[0], app.menu_top + zone[1])
    _dwell(app, point, 0.0, 2.2)
    assert app.state == "game"
    assert type(app.game).__name__ == "MemoriaGame"


def test_textos_de_control_de_la_llamada(arcade_module):
    arcade, app = _arcade(arcade_module)
    assert arcade.CallBoard.DEACTIVATE == "Desactivar llamada"
    assert arcade.CallBoard.IDLE_STOP == "Sin llamada"


def test_puente_de_voz_usa_un_temporizador_del_padre():
    app_path = os.path.join(ROOT, "web", "app.py")
    with open(app_path, encoding="utf-8") as handle:
        source = handle.read()
    assert 'host.setInterval("window.__servicioLlamadaSpeak()", repeatMs)' in source
    assert "host.__servicioLlamadaSpeak = new host.Function(engineCode)" in source
    with open(os.path.join(ROOT, "web", "arcade.py"), encoding="utf-8") as handle:
        assert "Desactivar llamada" in handle.read()
