"""Demo web (Streamlit) del control ocular con eyeGestures v4.

Usa WebRTC para recibir el video continuo de la webcam del navegador,
calibra y hace seguimiento de la mirada cuadro a cuadro (equivalente a
la app de escritorio), dibujando el punto de mirada sobre una grilla de
zonas con dwell. No mueve el cursor real: es una demo visual.
"""

import functools
import importlib.util
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

import av
import cv2
import numpy as np
import streamlit as st
from streamlit_webrtc import VideoProcessorBase, webrtc_streamer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

for _entry in ("", ROOT, os.getcwd()):
    while _entry in sys.path:
        sys.path.remove(_entry)

LAYOUTS = ["2x2", "2x4", "3x3"]

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)

RTC_CONFIGURATION = {
    "iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]
}


def _load_module(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gz = _load_module("gaze_zones", os.path.join("..", "src", "gaze_zones.py"))
nose = _load_module("nose_tracker", "nose_tracker.py")

from eyeGestures import EyeGestures_v4


def _ensure_face_model():
    cache_dir = Path(tempfile.gettempdir()) / "eyegestures"
    cache_dir.mkdir(parents=True, exist_ok=True)
    model_path = cache_dir / "face_landmarker.task"
    if not model_path.exists():
        urllib.request.urlretrieve(FACE_MODEL_URL, model_path)
    os.environ["EYEGESTURES_FACE_LANDMARKER_MODEL"] = str(model_path)
    return model_path


def _bgr(color):
    return (int(color[2]), int(color[1]), int(color[0]))


def _draw_text(frame, text, color, y=50):
    cv2.putText(
        frame,
        text,
        (20, y),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        color,
        2,
        cv2.LINE_AA,
    )


def _draw_zones(frame, zones, current, progress):
    out = frame.copy()
    for zone in zones.rects():
        color = _bgr(zone["color"])
        x, y, w, h = zone["x"], zone["y"], zone["w"], zone["h"]
        thickness = 2
        if zone["index"] == current:
            overlay = out.copy()
            cv2.rectangle(overlay, (x, y), (x + w, y + h), color, -1)
            out = cv2.addWeighted(overlay, 0.25, out, 0.75, 0)
            thickness = 5
        cv2.rectangle(out, (x, y), (x + w, y + h), color, thickness)
        cv2.putText(
            out,
            f"Z{zone['index'] + 1}",
            (x + 15, y + 45),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            color,
            3,
            cv2.LINE_AA,
        )
    if current is not None and 0.0 < progress < 1.0:
        zone = next(z for z in zones.rects() if z["index"] == current)
        x, y, w, h = zone["x"], zone["y"], zone["w"], zone["h"]
        bar_w = int(w * progress)
        cv2.rectangle(out, (x, y + h - 20), (x + bar_w, y + h - 6), (0, 255, 0), -1)
        cv2.rectangle(out, (x, y + h - 20), (x + w, y + h - 6), (255, 255, 255), 1)
    return out


def _draw_calibration(frame, calib_point, progress=None, hint=None):
    out = frame.copy()
    _draw_text(out, hint or "Calibrando: mira el punto rojo", (0, 0, 255))
    if progress is not None:
        _draw_text(out, f"Calibrando... {progress * 100:.0f}%", (0, 0, 255), y=85)
        cv2.rectangle(out, (20, 100), (20 + int(300 * progress), 110), (0, 0, 255), -1)
    if calib_point is None:
        return out
    cx, cy = int(calib_point[0]), int(calib_point[1])
    if progress is not None:
        cv2.ellipse(
            out,
            (cx, cy),
            (36, 36),
            -90,
            0,
            int(360 * min(1.0, max(0.0, progress))),
            (0, 255, 0),
            4,
        )
    cv2.circle(out, (cx, cy), 30, (0, 0, 255), 4)
    cv2.circle(out, (cx, cy), 6, (0, 0, 255), -1)
    return out


def _draw_gaze(frame, point):
    out = frame.copy()
    cx, cy = int(point[0]), int(point[1])
    cv2.circle(out, (cx, cy), 18, (0, 255, 0), 3)
    cv2.circle(out, (cx, cy), 4, (0, 255, 0), -1)
    return out


class GazeProcessor(VideoProcessorBase):
    def __init__(self, mode, layout, dwell):
        self.mode = mode
        self.layout = layout
        self.dwell = dwell
        self.gestures = None
        self.nose = None
        self.zones = None
        self.dweller = None
        self.error = None

    def _ensure_engine(self, width, height):
        if self.error is not None:
            return False
        try:
            model_path = _ensure_face_model()
            if self.mode == "nariz":
                if self.nose is None:
                    self.nose = nose.NoseTracker(model_path)
            elif self.gestures is None:
                self.gestures = EyeGestures_v4()
            if self.zones is None or (self.zones.screen_w, self.zones.screen_h) != (width, height):
                self.zones = gz.GazeZones(
                    width, height, layout=self.layout, dwell_seconds=self.dwell
                )
                self.dweller = gz.DwellTracker(self.zones, self.dwell)
        except Exception as exc:
            self.error = str(exc)
            return False
        return True

    def _draw_zone_frame(self, img, point):
        zone, progress, _ = self.dweller.update(float(point[0]), float(point[1]))
        out = _draw_zones(img, self.zones, zone, progress)
        return _draw_gaze(out, point)

    def recv(self, frame):
        img = frame.to_ndarray(format="bgr24")
        height, width = img.shape[:2]

        if not self._ensure_engine(width, height):
            out = img.copy()
            _draw_text(out, f"Error: {self.error}", (0, 0, 255))
            return av.VideoFrame.from_ndarray(out, format="bgr24")

        if self.mode == "nariz":
            point, calibrating, calib_point, progress, _face = self.nose.read(
                img, width, height
            )
            if calibrating:
                out = _draw_calibration(
                    img, calib_point, progress, nose.CALIBRATION_HINT
                )
            elif point is None:
                out = img.copy()
                _draw_text(out, "No se detecta rostro", (0, 0, 255))
            else:
                out = self._draw_zone_frame(img, point)
            return av.VideoFrame.from_ndarray(out, format="bgr24")

        point, is_calibrating, calib_point = self.gestures.step(img, width, height)

        if is_calibrating:
            out = _draw_calibration(img, calib_point)
        elif point is None:
            out = img.copy()
            _draw_text(out, "No se detecta rostro", (0, 0, 255))
        else:
            out = self._draw_zone_frame(img, point)

        return av.VideoFrame.from_ndarray(out, format="bgr24")


def main():
    st.set_page_config(page_title="Control ocular - Demo", layout="wide")
    st.title("Demo de control ocular")
    st.caption(
        "Seguimiento continuo con la webcam del navegador. Al conectar, mira "
        "el punto rojo para calibrar; luego tu mirada se dibuja en tiempo real "
        "sobre la grilla de zonas."
    )

    with st.sidebar:
        st.header("Configuracion")
        mode_label = st.radio(
            "Modo de seguimiento",
            ["Ojos (eyeGestures)", "Nariz (cabeza)"],
            index=0,
        )
        layout = st.selectbox("Zonas", LAYOUTS, index=0)
        dwell = st.slider("Dwell (segundos)", 0.3, 3.0, 1.0, 0.1)
        if st.button("Reiniciar calibracion"):
            st.session_state["reset_count"] = st.session_state.get("reset_count", 0) + 1
        if mode_label.startswith("Nariz"):
            st.caption(
                "Calibracion de nariz: apunta con la nariz al circulo azul "
                "(centro, izquierda, derecha, arriba, abajo). ~10 s."
            )
        else:
            st.caption("Calibracion de ojos: mira el punto rojo hasta que termine.")
        st.caption("Cambiar modo, zonas o dwell reinicia el video.")

    mode = "nariz" if mode_label.startswith("Nariz") else "ojos"
    reset_count = st.session_state.get("reset_count", 0)

    webrtc_streamer(
        key=f"gaze-{mode}-{layout}-{dwell}-{reset_count}",
        video_processor_factory=functools.partial(
            GazeProcessor, mode, layout, dwell
        ),
        rtc_configuration=RTC_CONFIGURATION,
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
    )

    st.caption(
        "El procesamiento corre en el servidor de Streamlit. Para mover el "
        "cursor real de tu PC usa la app de escritorio (main.py)."
    )


if __name__ == "__main__":
    main()
