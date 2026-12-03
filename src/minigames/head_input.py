"""Modo cabeza: el cursor sigue hacia dónde apunta tu nariz.

Es más estable que seguir los ojos con una webcam común: funciona con lentes
y tolera que te acerques o te alejes, porque la posición de la nariz se mide
relativa al tamaño de la cara (giro de cabeza, no posición en la imagen).

Calibración (unos 10 s): apuntar con la nariz al centro y a los cuatro bordes.
"""

import time

from .gaze_input import BaseSource, GazeSample, _open_capture

# Índices de la malla facial de MediaPipe (iguales en FaceMesh y FaceLandmarker)
NOSE, LEFT_CHEEK, RIGHT_CHEEK, FOREHEAD, CHIN = 1, 234, 454, 10, 152

# Objetivos de calibración (fracción de pantalla): centro, izq, der, arriba, abajo
TARGETS = [(0.5, 0.5), (0.1, 0.5), (0.9, 0.5), (0.5, 0.12), (0.5, 0.88)]
SETTLE = 1.0   # segundos para girar la cabeza hacia el objetivo
COLLECT = 0.8  # segundos de muestras por objetivo
MIN_RANGE = 0.02  # rango mínimo del gesto; si es menor, el giro fue muy pequeño


def head_signal(landmarks):
    """(dx, dy) del giro de cabeza a partir de landmarks normalizados.

    Se mide la nariz respecto al centro de la cara y se divide por el tamaño
    de la cara, así no cambia si te acercas, te alejas o te desplazas.
    """
    nose = landmarks[NOSE]
    left, right = landmarks[LEFT_CHEEK], landmarks[RIGHT_CHEEK]
    top, bottom = landmarks[FOREHEAD], landmarks[CHIN]
    face_w = abs(right[0] - left[0]) or 1e-6
    face_h = abs(bottom[1] - top[1]) or 1e-6
    cx = (left[0] + right[0]) / 2
    cy = (top[1] + bottom[1]) / 2
    return (nose[0] - cx) / face_w, (nose[1] - cy) / face_h


def make_landmark_fn():
    """Devuelve ``fn(frame_bgr) -> [(x, y), ...] | None`` con lo que haya instalado.

    - mediapipe con ``solutions`` (0.10.x, el entorno de macOS): FaceMesh.
    - mediapipe nuevo (1.x, requirements del grupo): FaceLandmarker de MediaPipe Tasks.
    """
    import cv2
    import mediapipe as mp

    solutions = getattr(mp, "solutions", None)
    if solutions is not None and hasattr(solutions, "face_mesh"):
        mesh = solutions.face_mesh.FaceMesh(
            static_image_mode=False, max_num_faces=1,
            min_detection_confidence=0.5, min_tracking_confidence=0.5,
        )

        def fn(frame):
            result = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            if not result.multi_face_landmarks:
                return None
            return [(p.x, p.y) for p in result.multi_face_landmarks[0].landmark]

        return fn

    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    options = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=_face_model_path()),
        running_mode=vision.RunningMode.IMAGE,
        num_faces=1,
    )
    landmarker = vision.FaceLandmarker.create_from_options(options)

    def fn(frame):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if not result.face_landmarks:
            return None
        return [(p.x, p.y) for p in result.face_landmarks[0]]

    return fn


# Mismo modelo oficial de MediaPipe que descarga EyeGestures v4
FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)


def _face_model_path():
    """Modelo FaceLandmarker: variable de entorno, el de EyeGestures v4 o se descarga."""
    import os
    import urllib.request

    env = os.getenv("EYEGESTURES_FACE_LANDMARKER_MODEL")
    if env and os.path.exists(env):
        return env
    try:
        import eyeGestures

        bundled = os.path.join(os.path.dirname(eyeGestures.__file__),
                               "face_landmarker_v2_with_blendshapes.task")
        if os.path.exists(bundled):
            return bundled
    except Exception:
        pass
    cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "face_landmarker.task")
    if not os.path.exists(cache):
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        print("[cabeza] descargando modelo de rostro de MediaPipe (una sola vez)...")
        urllib.request.urlretrieve(FACE_MODEL_URL, cache)
    return cache


class HeadSource(BaseSource):
    name = "cabeza"
    needs_calibration = True
    calibration_hint = "Apunta con la nariz al círculo azul"

    def __init__(self, camera=0, capture=None, landmark_fn=None, clock=time.monotonic):
        super().__init__(smoothing=5)
        self.cap = capture if capture is not None else _open_capture(camera)
        self.landmark_fn = landmark_fn or make_landmark_fn()
        self.clock = clock
        self.mapping = None
        self.recalibrate()

    # ------------------------------------------------------------ calibración
    def recalibrate(self):
        self.calibrating = True
        self.target_index = 0
        self.target_since = None
        self.samples = [[] for _ in TARGETS]
        self.reset_smoothing()

    def _finish_calibration(self):
        means = []
        for samples in self.samples:
            n = len(samples)
            means.append((sum(s[0] for s in samples) / n, sum(s[1] for s in samples) / n))
        (cx, cy), left, right, top, bottom = means
        range_x = right[0] - left[0]
        range_y = bottom[1] - top[1]
        # si el giro fue mínimo, se usa una ganancia por defecto (con el signo medido)
        if abs(range_x) < MIN_RANGE:
            range_x = MIN_RANGE if range_x >= 0 else -MIN_RANGE
        if abs(range_y) < MIN_RANGE:
            range_y = MIN_RANGE if range_y >= 0 else -MIN_RANGE
        span_x = TARGETS[2][0] - TARGETS[1][0]
        span_y = TARGETS[4][1] - TARGETS[3][1]
        self.mapping = {
            "cx": cx, "cy": cy,
            "gain_x": span_x / range_x,  # fracción de pantalla por unidad de giro
            "gain_y": span_y / range_y,
        }
        self.calibrating = False
        print(f"[cabeza] calibrado: {self.mapping}")

    def _calibration_step(self, signal, w, h, now):
        tx, ty = TARGETS[self.target_index]
        if self.target_since is None:
            self.target_since = now
        elapsed = now - self.target_since
        if signal is None:
            # sin rostro: se reinicia el objetivo actual
            self.target_since = now
            self.samples[self.target_index] = []
        elif elapsed >= SETTLE:
            self.samples[self.target_index].append(signal)
            if elapsed >= SETTLE + COLLECT and self.samples[self.target_index]:
                self.target_index += 1
                self.target_since = None
                if self.target_index == len(TARGETS):
                    self._finish_calibration()
                    return GazeSample(point=(w / 2, h / 2))
        done = self.target_index + min(1.0, elapsed / (SETTLE + COLLECT))
        return GazeSample(
            point=None,
            calibrating=True,
            calib_point=(tx * w, ty * h),
            calib_progress=min(1.0, done / len(TARGETS)),
            face=signal is not None,
        )

    # ------------------------------------------------------------------ lectura
    def map_signal(self, signal, w, h):
        m = self.mapping
        fx = 0.5 + (signal[0] - m["cx"]) * m["gain_x"]
        fy = 0.5 + (signal[1] - m["cy"]) * m["gain_y"]
        return fx * w, fy * h

    def read(self, w, h):
        ok, frame = self.cap.read()
        landmarks = self.landmark_fn(frame) if ok and frame is not None else None
        signal = head_signal(landmarks) if landmarks else None
        now = self.clock()
        if self.calibrating:
            return self._calibration_step(signal, w, h, now)
        if signal is None:
            return GazeSample(face=False)
        x, y = self.map_signal(signal, w, h)
        return GazeSample(point=self._smooth(x, y, w, h))

    def close(self):
        try:
            self.cap.close()
        except Exception:
            pass
