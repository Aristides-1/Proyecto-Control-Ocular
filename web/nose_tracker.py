"""Seguimiento por cabeza/nariz para la demo web.

Adaptacion sin pygame de ``src/minigames/head_input.py``: la posicion de la
nariz se mide relativa al tamano de la cara (giro de cabeza), se calibra
apuntando a 5 objetivos y se mapea a la pantalla. MediaPipe FaceLandmarker.
"""

import time
from collections import deque

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

NOSE, LEFT_CHEEK, RIGHT_CHEEK, FOREHEAD, CHIN = 1, 234, 454, 10, 152

TARGETS = [(0.5, 0.5), (0.1, 0.5), (0.9, 0.5), (0.5, 0.12), (0.5, 0.88)]
SETTLE = 1.0
COLLECT = 0.8
MIN_RANGE = 0.02

CALIBRATION_HINT = "Apunta con la nariz al circulo azul"


def head_signal(landmarks):
    nose = landmarks[NOSE]
    left, right = landmarks[LEFT_CHEEK], landmarks[RIGHT_CHEEK]
    top, bottom = landmarks[FOREHEAD], landmarks[CHIN]
    face_w = abs(right[0] - left[0]) or 1e-6
    face_h = abs(bottom[1] - top[1]) or 1e-6
    cx = (left[0] + right[0]) / 2
    cy = (top[1] + bottom[1]) / 2
    return (nose[0] - cx) / face_w, (nose[1] - cy) / face_h


def make_landmark_fn(model_path):
    options = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.IMAGE,
        num_faces=1,
    )
    landmarker = vision.FaceLandmarker.create_from_options(options)

    def fn(frame):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = landmarker.detect(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        )
        if not result.face_landmarks:
            return None
        return [(p.x, p.y) for p in result.face_landmarks[0]]

    fn.landmarker = landmarker
    return fn


class NoseTracker:
    def __init__(self, model_path, smoothing=6, clock=time.monotonic):
        self.landmark_fn = make_landmark_fn(model_path)
        self.clock = clock
        self._hist = deque(maxlen=max(1, int(smoothing)))
        self.mapping = None
        self.reset()

    def close(self):
        landmarker = getattr(self.landmark_fn, "landmarker", None)
        if landmarker is None:
            return
        self.landmark_fn.landmarker = None
        try:
            landmarker.close()
        except Exception:
            pass

    def reset(self):
        self.calibrating = True
        self.target_index = 0
        self.target_since = None
        self.samples = [[] for _ in TARGETS]
        self._hist.clear()
        self.mapping = None

    def _finish_calibration(self):
        means = []
        for samples in self.samples:
            n = len(samples)
            means.append(
                (sum(s[0] for s in samples) / n, sum(s[1] for s in samples) / n)
            )
        (cx, cy), left, right, top, bottom = means
        range_x = right[0] - left[0]
        range_y = bottom[1] - top[1]
        if abs(range_x) < MIN_RANGE:
            range_x = MIN_RANGE if range_x >= 0 else -MIN_RANGE
        if abs(range_y) < MIN_RANGE:
            range_y = MIN_RANGE if range_y >= 0 else -MIN_RANGE
        span_x = TARGETS[2][0] - TARGETS[1][0]
        span_y = TARGETS[4][1] - TARGETS[3][1]
        self.mapping = {
            "cx": cx,
            "cy": cy,
            "gain_x": span_x / range_x,
            "gain_y": span_y / range_y,
        }
        self.calibrating = False

    def _calibration_step(self, signal, width, height, now):
        tx, ty = TARGETS[self.target_index]
        if self.target_since is None:
            self.target_since = now
        elapsed = now - self.target_since
        if signal is None:
            self.target_since = now
            self.samples[self.target_index] = []
        elif elapsed >= SETTLE:
            self.samples[self.target_index].append(signal)
            if elapsed >= SETTLE + COLLECT and self.samples[self.target_index]:
                self.target_index += 1
                self.target_since = None
                if self.target_index == len(TARGETS):
                    self._finish_calibration()
                    return None, False, None, 1.0, True
        done = self.target_index + min(1.0, elapsed / (SETTLE + COLLECT))
        progress = min(1.0, done / len(TARGETS))
        return None, True, (tx * width, ty * height), progress, signal is not None

    def _smooth(self, x, y, width, height):
        x = min(max(float(x), 0.0), width - 1.0)
        y = min(max(float(y), 0.0), height - 1.0)
        self._hist.append((x, y))
        n = len(self._hist)
        return (
            sum(p[0] for p in self._hist) / n,
            sum(p[1] for p in self._hist) / n,
        )

    def map_signal(self, signal, width, height):
        m = self.mapping
        fx = 0.5 + (signal[0] - m["cx"]) * m["gain_x"]
        fy = 0.5 + (signal[1] - m["cy"]) * m["gain_y"]
        return fx * width, fy * height

    def read(self, frame, width, height):
        landmarks = self.landmark_fn(frame)
        signal = head_signal(landmarks) if landmarks else None
        now = self.clock()
        if self.calibrating:
            return self._calibration_step(signal, width, height, now)
        if signal is None:
            return None, False, None, None, False
        x, y = self.map_signal(signal, width, height)
        return self._smooth(x, y, width, height), False, None, None, True
