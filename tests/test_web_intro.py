"""Pruebas de la portada previa a la app (elección del perfil del paciente).

No usan Streamlit: comprueban el contrato que consume ``web/app.py``.
"""

import importlib.util
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def intro():
    return _load("web_test_intro", os.path.join(ROOT, "web", "intro.py"))


@pytest.fixture(scope="module")
def panel():
    return _load("web_test_choice_panel_intro", os.path.join(ROOT, "web", "choice_panel.py"))


def test_la_portada_ofrece_los_dos_perfiles(intro):
    claves = [opcion[0] for opcion in intro.OPCIONES]
    assert claves == ["clasico", "quiz_config"]
    etiquetas = [opcion[1] for opcion in intro.OPCIONES]
    assert "Personas con discapacidad severa" in etiquetas
    assert "Test para niños con discapacidad motriz" in etiquetas


def test_las_opciones_apuntan_a_actividades_validas(intro, panel):
    # Si alguien renombra una actividad en choice_panel, la portada dejaría de
    # funcionar en silencio: la prueba lo detecta.
    for clave, _etiqueta, _ayuda in intro.OPCIONES:
        assert clave in panel.LABELS


def test_iniciar_marca_la_app_y_deja_la_actividad_pendiente(intro):
    estado = {}
    assert intro.iniciar(estado, "quiz_config") is True
    assert estado == {"empezar": True, "actividad_inicial": "quiz_config"}

    estado = {}
    assert intro.iniciar(estado, "clasico") is True
    assert estado["actividad_inicial"] == "clasico"


def test_iniciar_rechaza_una_actividad_desconocida(intro):
    estado = {}
    assert intro.iniciar(estado, "otra_cosa") is False
    # No debe arrancar la app por accidente.
    assert estado == {}


def test_es_perfil_reconoce_solo_las_opciones_de_la_portada(intro):
    assert intro.es_perfil("clasico") is True
    assert intro.es_perfil("quiz_config") is True
    assert intro.es_perfil("otra_cosa") is False
    assert intro.es_perfil(None) is False


def test_el_css_apunta_a_los_contenedores_de_la_portada(intro):
    assert ".st-key-portada" in intro.CSS
    assert ".st-key-portada-titulo" in intro.CSS
    # Los botones deben poder verse grandes y con texto en varias líneas.
    assert "min-height" in intro.CSS
    assert "white-space: normal" in intro.CSS


def test_el_titulo_y_la_indicacion_son_los_pedidos(intro):
    assert intro.TITULO == (
        "Sistema de movimientos faciales para personas con habilidades especiales"
    )
    assert "tutor de los pacientes" in intro.SUBTITULO
