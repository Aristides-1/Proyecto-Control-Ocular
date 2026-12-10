"""Demo web (Streamlit) del control ocular con eyeGestures v4.

Usa WebRTC para recibir el video continuo de la webcam del navegador,
calibra la mirada (ojos) o la cabeza (nariz) y, al terminar, muestra un
menu de minijuegos que se juega mirando las zonas de la pantalla. Todo se
dibuja sobre el video en tiempo real (equivalente a la app de escritorio).
No mueve el cursor real: es una demo visual.
"""

import functools
import importlib.util
import os
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import av
import cv2
import streamlit as st
from streamlit_webrtc import VideoProcessorBase, webrtc_streamer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

for _entry in ("", ROOT, os.getcwd()):
    while _entry in sys.path:
        sys.path.remove(_entry)

RTC_CONFIGURATION = {
    "iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]
}

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)

MODEL_MIN_BYTES = 100_000


def _load_module(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


gz = _load_module("gaze_zones", os.path.join("..", "src", "gaze_zones.py"))
nose = _load_module("nose_tracker", "nose_tracker.py")
arcade = _load_module("web_arcade", "arcade.py")
core_mg, games_mg = arcade.load_minigames(os.path.join(ROOT, "src"))

from eyeGestures import EyeGestures_v4


def _ensure_face_model():
    cache_dir = Path(tempfile.gettempdir()) / "eyegestures"
    cache_dir.mkdir(parents=True, exist_ok=True)
    model_path = cache_dir / "face_landmarker.task"
    try:
        size = model_path.stat().st_size
    except OSError:
        size = 0
    if size < MODEL_MIN_BYTES:
        tmp_path = cache_dir / f"face_landmarker-{os.getpid()}-{time.monotonic_ns()}.tmp"
        try:
            with urllib.request.urlopen(FACE_MODEL_URL, timeout=30) as response:
                with open(tmp_path, "wb") as handle:
                    shutil.copyfileobj(response, handle)
            if tmp_path.stat().st_size < MODEL_MIN_BYTES:
                raise RuntimeError("La descarga del modelo quedo incompleta")
            os.replace(tmp_path, model_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    os.environ["EYEGESTURES_FACE_LANDMARKER_MODEL"] = str(model_path)
    return model_path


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


def _draw_calibration(frame, calib_point, progress=None, hint=None):
    out = frame.copy()
    accent = (219, 152, 52)
    _draw_text(out, hint or "Calibrando: mira el circulo azul", accent)
    if progress is not None:
        _draw_text(out, f"Calibrando... {progress * 100:.0f}%", accent, y=85)
        cv2.rectangle(out, (20, 100), (20 + int(300 * progress), 110), accent, -1)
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
            accent,
            4,
        )
    cv2.circle(out, (cx, cy), 30, accent, 4)
    cv2.circle(out, (cx, cy), 6, (245, 240, 235), -1)
    return out


class GazeProcessor(VideoProcessorBase):
    def __init__(self, mode):
        self.mode = mode
        self.gestures = None
        self.nose = None
        self.arcade = None
        self.calibrated = False
        self.request_menu = False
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
            if self.arcade is None:
                self.arcade = arcade.Arcade(gz, core_mg, games_mg, width, height)
            else:
                self.arcade.resize(width, height)
        except Exception as exc:
            self.error = str(exc)
            return False
        return True

    def on_ended(self, track):
        if self.nose is not None:
            self.nose.close()
            self.nose = None
            self.calibrated = False

    def __del__(self):
        try:
            if self.nose is not None:
                self.nose.close()
        except Exception:
            pass

    def _process(self, img, width, height):
        if self.mode == "nariz":
            point, calibrating, calib_point, progress, face = self.nose.read(
                img, width, height
            )
            if face and not calibrating and point is None and progress is not None and progress >= 1.0:
                calibrating = True
            hint = nose.CALIBRATION_HINT
        else:
            point, calibrating, calib_point = self.gestures.step(img, width, height)
            progress, hint = None, None

        if calibrating:
            return _draw_calibration(img, calib_point, progress, hint)
        if point is None:
            out = img.copy()
            _draw_text(out, "No se detecta rostro", (0, 0, 255))
            return out
        if not self.calibrated:
            self.calibrated = True
            self.arcade.reset_state()
        gaze_point = (float(point[0]), float(point[1]))
        now = time.monotonic()
        self.arcade.step(gaze_point, now)
        return self.arcade.draw(img, gaze_point, now)

    def recv(self, frame):
        img = frame.to_ndarray(format="bgr24")
        height, width = img.shape[:2]

        if not self._ensure_engine(width, height):
            out = img.copy()
            _draw_text(out, f"Error: {self.error}", (0, 0, 255))
            return av.VideoFrame.from_ndarray(out, format="bgr24")

        try:
            if self.request_menu:
                self.request_menu = False
                self.arcade.reset_state()
            out = self._process(img, width, height)
        except Exception as exc:
            out = img.copy()
            _draw_text(out, f"Error de procesamiento: {type(exc).__name__}", (0, 0, 255))

        return av.VideoFrame.from_ndarray(out, format="bgr24")


def main():
    st.set_page_config(page_title="Control ocular - Demo", layout="wide")
    st.title("Demo de control ocular")
    st.caption(
        "Seguimiento continuo con la webcam del navegador. Calibra mirando el "
        "punto (ojos) o apuntando con la nariz (cabeza); al terminar aparece "
        "el menu de minijuegos, que se juega mirando las zonas."
    )

    with st.sidebar:
        st.header("Configuracion")
        mode_label = st.radio(
            "Modo de seguimiento",
            ["Ojos (eyeGestures)", "Nariz (cabeza)"],
            index=1,
        )
        if st.button("Reiniciar calibracion"):
            st.session_state["reset_count"] = st.session_state.get("reset_count", 0) + 1
        if mode_label.startswith("Nariz"):
            st.caption(
                "Calibracion de nariz: apunta con la nariz al circulo azul "
                "(centro, izquierda, derecha, arriba, abajo). ~10 s."
            )
        else:
            st.caption("Calibracion de ojos: mira el circulo azul hasta que termine.")
        st.caption("Tras calibrar: menu de juegos, mira una tarjeta 1.5 s.")
        st.caption("Cambiar de modo reinicia el video y la calibracion.")

    mode = "nariz" if mode_label.startswith("Nariz") else "ojos"
    reset_count = st.session_state.get("reset_count", 0)

    stream = webrtc_streamer(
        key=f"gaze-{mode}-{reset_count}",
        video_processor_factory=functools.partial(GazeProcessor, mode),
        rtc_configuration=RTC_CONFIGURATION,
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
    )

    with st.sidebar:
        playing = getattr(stream.state, "playing", False)
        if st.button("Volver al menu", disabled=not playing):
            processor = stream.video_processor
            if processor is not None:
                processor.request_menu = True
        st.caption("Vuelve al menu sin recalibrar (util en Topo o Atrapa).")

    st.caption(
        "El procesamiento corre en el servidor de Streamlit. Para mover el "
        "cursor real de tu PC usa la app de escritorio (main.py)."
    )


if __name__ == "__main__":
    main()
