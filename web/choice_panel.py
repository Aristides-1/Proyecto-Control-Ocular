"""Elección posterior a la calibración: modo clásico o quiz del docente."""

import streamlit as st

CLASSIC = "Tablero de comunicación para habilidades especiales"
QUIZ = "Quiz para niños con discapacidad motriz"


def _processor(stream):
    return getattr(stream, "video_processor", None)


def _is_calibrated(stream):
    processor = _processor(stream)
    return processor is not None and getattr(processor, "calibrated", False) is True


@st.fragment(run_every=1.0)
def _wait_for_calibration(stream):
    if _is_calibrated(stream):
        st.rerun(scope="app")
    st.caption("Esperando la calibración. Las opciones aparecerán al terminar.")


def _set_activity(activity):
    st.session_state["activity"] = activity
    st.rerun()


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
            "La mirada se usa dentro del video. Esta elección y la configuración "
            "del quiz se pueden hacer con el mouse."
        )
        left, right = st.columns(2)
        if left.button(CLASSIC, width="stretch"):
            _request_menu(stream)
            _set_activity("clasico")
        if right.button(QUIZ, width="stretch"):
            _request_choice(stream)
            _set_activity("quiz_config")
        return

    if activity == "clasico":
        st.success("Modo clásico activo.")
        st.caption(
            "En el video tienes las 5 opciones: Servicio de llamada, Topo, "
            "Atrapa, Memoria y Quiz. Mira una tarjeta 1.5 s."
        )
        if st.button("Volver a elegir"):
            _request_choice(stream)
            _set_activity(None)
        return

    if activity == "quiz_config":
        if st.button("Volver a elegir"):
            _request_choice(stream)
            _set_activity(None)
        learning_panel.render(stream, on_start=_on_quiz_start)
        return

    if activity == "quiz_running":
        student = st.session_state.get("quiz_student", "")
        who = f" para {student}" if student else ""
        st.success(f"Quiz en curso{who}. El alumno responde mirando el video.")
        st.caption("Al terminar, el reporte queda guardado en el panel del docente.")
        if st.button("Terminar quiz y volver a elegir"):
            _request_choice(stream)
            _set_activity(None)
