"""Elección posterior a la calibración: modo clásico o quiz del docente."""

import streamlit as st

CLASSIC = "Tablero de comunicación para habilidades especiales"
QUIZ = "Quiz para niños con discapacidad motriz"
LABELS = {
    "clasico": "Tablero de comunicación",
    "quiz_config": "Quiz del docente",
    "quiz_running": "Quiz en curso",
}

# El video se oculta con CSS (no se deja de dibujar el componente): así la
# cámara y la calibración siguen vivas mientras se configura el quiz.
VIDEO_KEY = "zona_video"
VIDEO_HIDE_CSS = f"<style>.st-key-{VIDEO_KEY} {{display: none;}}</style>"


def ocultar_video(activity):
    """¿Hay que esconder el video? Solo mientras se configura el quiz."""
    return activity == "quiz_config"


def render_status():
    """Barra sobre el video: qué actividad está activa y cómo cambiarla."""
    activity = st.session_state.get("activity")
    label = LABELS.get(activity)
    if label is None:
        st.caption("Actividad: mira una de las dos tarjetas del video durante 1.5 s.")
        return
    left, right = st.columns([4, 1])
    left.markdown(f"**Actividad elegida:** {label}")
    if right.button("Volver a elegir", key="barra_volver_a_elegir"):
        st.session_state["activity"] = None
        st.session_state["volver_a_elegir"] = True
        st.rerun()


def _processor(stream):
    return getattr(stream, "video_processor", None)


def _is_calibrated(stream):
    processor = _processor(stream)
    return processor is not None and getattr(processor, "calibrated", False) is True


def _choice_result(stream):
    processor = _processor(stream)
    if processor is None:
        return None
    arcade = getattr(processor, "arcade", None)
    if arcade is None:
        return None
    # Solo vale mientras el video siga en la pantalla de elección: así, al
    # pulsar "Volver a elegir", la elección anterior no se vuelve a tomar por
    # error antes de que el video reaccione.
    if getattr(arcade, "state", None) != "choose":
        return None
    return arcade.choice_result()


@st.fragment(run_every=1.0)
def _wait_for_calibration(stream):
    if _is_calibrated(stream):
        st.rerun(scope="app")
    st.caption("Esperando la calibración. Las opciones aparecerán al terminar.")


@st.fragment(run_every=0.5)
def _wait_for_choice(stream):
    choice = _choice_result(stream)
    if choice == "clasico":
        _request_menu(stream)
        st.session_state["activity"] = "clasico"
        st.rerun(scope="app")
    if choice == "quiz_config":
        st.session_state["activity"] = "quiz_config"
        st.rerun(scope="app")
    st.caption("Mira una opción en el video durante 1.5 s para seleccionarla.")


def _request_menu(stream):
    processor = _processor(stream)
    if processor is not None:
        processor.request_menu = True


def _request_choice(stream):
    processor = _processor(stream)
    if processor is not None:
        processor.request_choice = True


def _on_quiz_start(student):
    st.session_state["quiz_student"] = student
    st.session_state["activity"] = "quiz_running"
    st.rerun()


def render(stream, learning_panel):
    if st.session_state.pop("volver_a_elegir", False):
        _request_choice(stream)

    processor = _processor(stream)
    if processor is None:
        st.info("Inicia la cámara para continuar.")
        return

    if not _is_calibrated(stream):
        st.session_state["activity"] = None
        _wait_for_calibration(stream)
        return

    activity = st.session_state.get("activity")
    if activity is None:
        st.subheader("Elige una actividad")
        st.caption(
            "Mira una de las dos opciones en el video para seleccionarla; el "
            "panel de la actividad aparecerá justo debajo del video."
        )
        _wait_for_choice(stream)
        return

    if activity == "clasico":
        st.success("Modo clásico activo.")
        st.caption(
            "En el video tienes las 5 opciones: Servicio de llamada, Topo, "
            "Atrapa, Memoria y Quiz. Mira una tarjeta 1.5 s."
        )
        if st.button("Volver a elegir"):
            _request_choice(stream)
            st.session_state["activity"] = None
            st.rerun()
        return

    if activity == "quiz_config":
        st.success(
            "Elegiste el Quiz del docente. Configúralo aquí y pulsa «Iniciar "
            "quiz con este alumno»: el video volverá para que el alumno "
            "responda mirando las tarjetas."
        )
        if st.button("Volver a elegir"):
            _request_choice(stream)
            st.session_state["activity"] = None
            st.rerun()
        learning_panel.render(stream, on_start=_on_quiz_start)
        return

    if activity == "quiz_running":
        student = st.session_state.get("quiz_student", "")
        who = f" para {student}" if student else ""
        st.success(f"Quiz en curso{who}. El alumno responde mirando el video.")
        st.caption("Al terminar, el reporte queda guardado en el panel del docente.")
        if st.button("Terminar quiz y volver a elegir"):
            _request_choice(stream)
            st.session_state["activity"] = None
            st.rerun()
