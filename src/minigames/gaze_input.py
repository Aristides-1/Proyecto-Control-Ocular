"""Fuentes de mirada para los minijuegos.

Todas devuelven un ``GazeSample`` con la misma forma, así los juegos no saben
de dónde viene la mirada:

- ``V4Source``:  EyeGestures v4 (motor Rust). Windows / Linux.
- ``V3Source``:  EyeGestures v3 (Python puro). Sirve en macOS, donde v4 no
  tiene wheel publicada.
- ``MouseSource``: el cursor hace de mirada. Para probar sin cámara.
- ``ScriptedSource``: posiciones calculadas por una función. Para los tests.

``make_source("auto")`` elige v4 -> v3 -> mouse según lo que esté instalado.
"""

from collections import deque
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class GazeSample:
    """Una lectura de mirada ya suavizada y en píxeles de pantalla."""

    point: Optional[Tuple[float, float]] = None
    calibrating: bool = False
    calib_point: Optional[Tuple[float, float]] = None
    calib_progress: Optional[float] = None  # 0..1 mientras calibra
    face: bool = True  # False si la cámara no ve un rostro


class BaseSource:
    name = "base"
    needs_calibration = False
    calibration_hint = "Calibrando: mira el círculo azul"

    def __init__(self, smoothing=6):
        self._hist = deque(maxlen=max(1, int(smoothing)))

    def reset_smoothing(self):
        self._hist.clear()

    def _smooth(self, x, y, w, h):
        x = min(max(float(x), 0.0), w - 1.0)
        y = min(max(float(y), 0.0), h - 1.0)
        self._hist.append((x, y))
        n = len(self._hist)
        return (
            sum(p[0] for p in self._hist) / n,
            sum(p[1] for p in self._hist) / n,
        )

    def read(self, w, h) -> GazeSample:  # pragma: no cover - interfaz
        raise NotImplementedError

    def close(self):
        pass


class MouseSource(BaseSource):
    """El cursor del mouse simula la mirada (modo prueba, sin cámara)."""

    name = "mouse"

    def __init__(self):
        super().__init__(smoothing=1)

    def read(self, w, h):
        import pygame

        x, y = pygame.mouse.get_pos()
        return GazeSample(point=self._smooth(x, y, w, h))


class ScriptedSource(BaseSource):
    """Mirada dirigida por ``fn(w, h) -> (x, y) | None`` (tests)."""

    name = "scripted"

    def __init__(self, fn, calibration_frames=0):
        super().__init__(smoothing=1)
        self.fn = fn
        self.calibration_frames = int(calibration_frames)
        self.needs_calibration = self.calibration_frames > 0
        self._frame = 0

    def read(self, w, h):
        self._frame += 1
        if self._frame <= self.calibration_frames:
            return GazeSample(
                point=(w / 2, h / 2),
                calibrating=True,
                calib_point=(w / 2, h / 2),
                calib_progress=self._frame / self.calibration_frames,
            )
        point = self.fn(w, h)
        if point is None:
            return GazeSample(point=None, face=False)
        return GazeSample(point=self._smooth(point[0], point[1], w, h))


class CameraError(RuntimeError):
    pass


class Camera:
    """Cámara con OpenCV. Falla rápido y con un mensaje claro si no abre
    (la VideoCapture de EyeGestures reintenta sin fin y deja el programa colgado).
    """

    def __init__(self, index=0, timeout=5.0):
        import sys
        import time

        import cv2

        if sys.platform.startswith("win"):
            self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        else:
            self.cap = cv2.VideoCapture(index)
        if self.cap is None or not self.cap.isOpened():
            raise CameraError(
                f"No se pudo abrir la cámara {index}. Revisa que esté conectada y, "
                "en macOS, que la terminal tenga permiso de Cámara "
                "(Ajustes > Privacidad y seguridad > Cámara)."
            )
        start = time.time()
        while time.time() - start < timeout:
            ok, frame = self.cap.read()
            if ok and frame is not None:
                return
            time.sleep(0.1)
        self.cap.release()
        raise CameraError(f"La cámara {index} abrió pero no entrega imágenes.")

    def read(self):
        return self.cap.read()

    def close(self):
        self.cap.release()


def _open_capture(camera):
    return Camera(camera)


class V4Source(BaseSource):
    """EyeGestures v4: calibración interna del motor Rust."""

    name = "v4"
    needs_calibration = True

    def __init__(self, camera=0, calibration_points=20, calibration_radius=1000,
                 capture=None, gestures=None):
        super().__init__()
        if gestures is None:
            from eyeGestures import EyeGestures_v4

            gestures = EyeGestures_v4(calibration_radius=calibration_radius)
        self.gestures = gestures
        self.cap = capture if capture is not None else _open_capture(camera)
        self.calibration_points = int(calibration_points)
        self._configured = False
        self._calibrating = True

    def _configure(self):
        engine = getattr(self.gestures, "engine", None)
        if engine is None or self._configured:
            return
        if self.calibration_points and hasattr(engine, "calib_max"):
            try:
                engine.calib_max = self.calibration_points
            except Exception as exc:
                print(f"[minijuegos] no se pudo fijar calib_max: {exc}")
        self._configured = True

    def _progress(self):
        engine = getattr(self.gestures, "engine", None)
        try:
            if engine.calib_max > 0:
                return min(1.0, engine.calib_counter / engine.calib_max)
        except Exception:
            pass
        return None

    def read(self, w, h):
        ret, frame = self.cap.read()
        if not ret or frame is None:
            return GazeSample(calibrating=self._calibrating, face=False)
        # v4 recibe el frame BGR tal cual (FaceFinder convierte internamente)
        try:
            point, is_calibrating, calib_point = self.gestures.step(frame, w, h)
        except Exception:
            point = None
        self._configure()
        if point is None:
            return GazeSample(calibrating=self._calibrating, face=False)
        self._calibrating = bool(is_calibrating)
        if self._calibrating:
            self.reset_smoothing()
            return GazeSample(
                point=(float(point[0]), float(point[1])),
                calibrating=True,
                calib_point=(float(calib_point[0]), float(calib_point[1])),
                calib_progress=self._progress(),
            )
        return GazeSample(point=self._smooth(point[0], point[1], w, h))

    def close(self):
        try:
            self.cap.close()
        except Exception:
            pass


class V3Source(BaseSource):
    """EyeGestures v3: calibración por mapa de puntos (funciona en macOS)."""

    name = "v3"
    needs_calibration = True
    CONTEXT = "minijuegos"

    def __init__(self, camera=0, calibration_points=20, capture=None,
                 gestures=None, seed=None):
        super().__init__()
        import numpy as np

        if gestures is None:
            from eyeGestures import EyeGestures_v3

            gestures = EyeGestures_v3()
        self.gestures = gestures
        self.cap = capture if capture is not None else _open_capture(camera)

        grid = np.arange(0, 1.01, 0.25)
        xx, yy = np.meshgrid(grid, grid)
        calibration_map = np.column_stack([xx.ravel(), yy.ravel()])
        # permutación de numpy: random.shuffle duplica filas en arrays 2D
        calibration_map = calibration_map[np.random.default_rng(seed).permutation(len(calibration_map))]
        self.gestures.uploadCalibrationMap(calibration_map, context=self.CONTEXT)
        self.max_points = max(1, min(int(calibration_points), len(calibration_map)))
        self.iterator = 0
        self._prev_target = None

    def recalibrate(self):
        """Vuelve a mostrar puntos de calibración (el modelo suma los nuevos datos)."""
        self.iterator = 0
        self._prev_target = None
        self.reset_smoothing()

    def read(self, w, h):
        import cv2

        ret, frame = self.cap.read()
        calibrate = self.iterator <= self.max_points
        if not ret or frame is None:
            return GazeSample(calibrating=calibrate, face=False)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        try:
            event, calibration = self.gestures.step(
                frame_rgb, calibrate, w, h, context=self.CONTEXT
            )
        except Exception:
            # EyeGestures v3 lanza errores cuando no encuentra un rostro
            return GazeSample(calibrating=calibrate, face=False)
        if event is None and calibration is None:
            return GazeSample(calibrating=calibrate, face=False)

        if calibrate:
            self.reset_smoothing()
            target = None
            if calibration is not None:
                target = (float(calibration.point[0]), float(calibration.point[1]))
                if target != self._prev_target:
                    self._prev_target = target
                    self.iterator += 1
            point = (float(event.point[0]), float(event.point[1])) if event else None
            return GazeSample(
                point=point,
                calibrating=True,
                calib_point=target,
                calib_progress=min(1.0, max(0, self.iterator - 1) / self.max_points),
            )
        if event is None:
            return GazeSample(face=False)
        return GazeSample(point=self._smooth(event.point[0], event.point[1], w, h))

    def close(self):
        try:
            self.cap.close()
        except Exception:
            pass


def v4_available():
    try:
        from eyeGestures import EyeGestures_v4  # noqa: F401
        import eyeGestures

        return getattr(eyeGestures, "RustEyeGesturesEngine", None) is not None
    except Exception:
        return False


def v3_available():
    try:
        from eyeGestures import EyeGestures_v3  # noqa: F401

        return True
    except Exception:
        return False


def make_source(kind="auto", camera=0, calibration_points=20):
    """Crea la fuente pedida. ``auto`` = v4 si existe, si no v3, si no mouse."""
    kind = (kind or "auto").lower()
    if kind == "mouse":
        return MouseSource()
    if kind in ("cabeza", "head"):
        from .head_input import HeadSource

        print("[minijuegos] entrada: modo cabeza (apunta con la nariz)")
        return HeadSource(camera=camera)
    try:
        if kind in ("auto", "v4") and v4_available():
            print("[minijuegos] entrada: EyeGestures v4")
            return V4Source(camera=camera, calibration_points=calibration_points)
        if kind == "v4":
            raise RuntimeError("EyeGestures v4 no está instalado en este equipo")
        if kind in ("auto", "v3") and v3_available():
            print("[minijuegos] entrada: EyeGestures v3")
            return V3Source(camera=camera, calibration_points=calibration_points)
        if kind == "v3":
            raise RuntimeError("EyeGestures v3 no está disponible en este equipo")
    except CameraError as exc:
        if kind != "auto":
            raise
        print(f"[minijuegos] {exc}\n[minijuegos] Se usa el mouse como mirada.")
        return MouseSource()
    print("[minijuegos] EyeGestures no disponible: se usa el mouse como mirada")
    return MouseSource()
