"""Demo web (Streamlit) del control ocular con eyeGestures v4.

Captura una foto con la webcam del navegador, estima el punto de mirada
y lo dibuja sobre una grilla de zonas con dwell (permanencia).
No mueve el cursor real: es una demo visual pensada para desplegarse
en Streamlit Cloud sin tocar la app de escritorio.
"""

import importlib.util
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

for _entry in ("", ROOT, os.getcwd()):
    while _entry in sys.path:
        sys.path.remove(_entry)

LAYOUTS = ["2x2", "2x4", "3x3"]

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)


def _ensure_face_model():
    cache_dir = Path(tempfile.gettempdir()) / "eyegestures"
    cache_dir.mkdir(parents=True, exist_ok=True)
    model_path = cache_dir / "face_landmarker.task"
    if not model_path.exists():
        urllib.request.urlretrieve(FACE_MODEL_URL, model_path)
    os.environ["EYEGESTURES_FACE_LANDMARKER_MODEL"] = str(model_path)
    return model_path



def _load_gaze_zones():
    path = os.path.join(ROOT, "src", "gaze_zones.py")
    spec = importlib.util.spec_from_file_location("gaze_zones", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gz = _load_gaze_zones()

from eyeGestures import EyeGestures_v4


def _decode(uploaded):
    data = np.asarray(bytearray(uploaded.getvalue()), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def _bgr(color):
    return (int(color[2]), int(color[1]), int(color[0]))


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


def _draw_calibration(frame, calib_point):
    out = frame.copy()
    if calib_point is None:
        return out
    cx, cy = int(calib_point[0]), int(calib_point[1])
    cv2.circle(out, (cx, cy), 30, (0, 0, 255), 4)
    cv2.circle(out, (cx, cy), 6, (0, 0, 255), -1)
    cv2.putText(
        out,
        "Calibrando: mira el punto rojo",
        (20, 50),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        (0, 0, 255),
        2,
        cv2.LINE_AA,
    )
    return out


def _draw_gaze(frame, point):
    out = frame.copy()
    cx, cy = int(point[0]), int(point[1])
    cv2.circle(out, (cx, cy), 18, (0, 255, 0), 3)
    cv2.circle(out, (cx, cy), 4, (0, 255, 0), -1)
    return out


def main():
    st.set_page_config(page_title="Control ocular - Demo", layout="wide")
    st.title("Demo de control ocular")
    st.caption(
        "Toma una foto con la webcam del navegador. La demo estima tu punto "
        "de mirada y lo ubica en una grilla de zonas con dwell. No mueve el "
        "cursor real de tu PC."
    )

    with st.sidebar:
        st.header("Configuracion")
        layout = st.selectbox("Zonas", LAYOUTS, index=0)
        dwell = st.slider("Dwell (segundos)", 0.3, 3.0, 1.0, 0.1)
        if st.button("Reiniciar calibracion"):
            for key in ("gestures", "dweller", "dwell_key"):
                st.session_state.pop(key, None)
            st.rerun()

    photo = st.camera_input("Captura tu rostro mirando al centro de la pantalla")

    if photo is None:
        st.info("Aun no hay captura. Pulsa el boton de la camara para empezar.")
        return

    frame = _decode(photo)
    if frame is None:
        st.error("No se pudo decodificar la imagen de la camara.")
        return

    height, width = frame.shape[:2]
    zones = gz.GazeZones(width, height, layout=layout, dwell_seconds=dwell)

    dwell_key = (layout, width, height, dwell)
    if st.session_state.get("dwell_key") != dwell_key:
        st.session_state.dweller = gz.DwellTracker(zones, dwell)
        st.session_state.dwell_key = dwell_key

    if "gestures" not in st.session_state:
        try:
            _ensure_face_model()
            st.session_state.gestures = EyeGestures_v4()
        except Exception as exc:
            st.error(f"No se pudo inicializar eyeGestures: {exc}")
            return

    gestures = st.session_state.gestures
    dweller = st.session_state.dweller

    point, is_calibrating, calib_point = gestures.step(frame, width, height)

    zone = None
    progress = 0.0
    if point is not None and not is_calibrating:
        zone, progress, _ = dweller.update(float(point[0]), float(point[1]))

    col_img, col_data = st.columns([2, 1])

    with col_data:
        if is_calibrating:
            st.warning("Calibrando. Mira el punto rojo de la imagen y vuelve a capturar.")
        elif point is None:
            st.error("No se detecta rostro o el motor aun no esta listo. Reintenta.")
        else:
            st.metric("Zona activa", "-" if zone is None else f"Z{zone + 1}")
            st.progress(min(max(progress, 0.0), 1.0), text=f"Dwell: {progress * 100:.0f}%")
            st.write(f"Punto de mirada: ({float(point[0]):.0f}, {float(point[1]):.0f}) px")

    if is_calibrating:
        annotated = _draw_calibration(frame, calib_point)
    elif point is None:
        annotated = frame
    else:
        annotated = _draw_zones(frame, zones, zone, progress)
        annotated = _draw_gaze(annotated, point)

    with col_img:
        st.image(
            cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB),
            caption="Vista procesada",
            width="stretch",
        )

    st.caption(
        "Este demo usa capturas puntuales. Para seguimiento continuo usa la "
        "app de escritorio (main.py)."
    )


if __name__ == "__main__":
    main()
