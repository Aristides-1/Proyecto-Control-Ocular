"""Pruebas de la comprobación de rostro sin cámara real.

Se sustituye el clasificador de Haar por uno falso que devuelve un
rectángulo fijo, así se comprueba que solo cuentan las caras de tamaño
suficiente (min_face_ratio) y no los falsos positivos diminutos.
"""

import importlib
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")


def _import_face_check():
    """Importa face_check sin que la copia v3 local de eyeGestures lo tape."""
    saved = list(sys.path)
    for entry in ("", ROOT, os.getcwd()):
        while entry in sys.path:
            sys.path.remove(entry)
    sys.path.insert(0, SRC)
    try:
        return importlib.import_module("face_check")
    finally:
        sys.path[:] = saved


face_check = _import_face_check()


class FakeCapture:
    def __init__(self, width=160, height=120):
        self.frame = np.zeros((height, width, 3), np.uint8)

    def read(self):
        return True, self.frame


class FakeCascade:
    def __init__(self, rect):
        self.rect = rect

    def detectMultiScale(self, gray, **kwargs):
        return [] if self.rect is None else [self.rect]


def _run(monkeypatch, rect, frames=5, threshold=1.0):
    monkeypatch.setattr(
        face_check.cv2, "CascadeClassifier", lambda _path: FakeCascade(rect)
    )
    return face_check.ensure_face_present(
        FakeCapture(), frames=frames, threshold=threshold
    )


def test_rostro_grande_cuenta_como_deteccion(monkeypatch):
    ok, frac, detections, total = _run(monkeypatch, (10, 10, 60, 60))
    assert ok
    assert frac == 1.0
    assert detections == total == 5


def test_rostro_pequeno_no_cuenta_como_deteccion(monkeypatch):
    ok, frac, detections, total = _run(monkeypatch, (10, 10, 5, 5))
    assert not ok
    assert frac == 0.0
    assert detections == 0
    assert total == 5


def test_sin_rostro_no_confirma(monkeypatch):
    ok, frac, detections, total = _run(monkeypatch, None)
    assert not ok
    assert frac == 0.0
    assert detections == 0
    assert total == 5
