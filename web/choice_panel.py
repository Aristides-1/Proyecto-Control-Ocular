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

# Estado que pertenece al perfil elegido en la portada. Al volver a la portada
# se olvida para que el tutor pueda escoger otro paciente desde cero.
CLAVES_PERFIL = (
    "empezar",
    "activity",
    "actividad_inicial",
    "quiz_resultado",
    "quiz_empezado",
    "quiz_student",
)


def ocultar_video(activity):
    """¿Hay que esconder el video? Solo mientras se configura el quiz."""
    return activity == "quiz_config"


VIDEO_ESPERANDO_QUIZ = (
    "Calibracion completa",
    "Configura el quiz en el panel",
)


def mensaje_video(activity, learning_active):
    """Líneas a dibujar en el video mientras el quiz aún no juega.

    Entre el fin de la calibración y el panel del docente hay un instante en
    que el video todavía se ve: sin este mensaje se colaba el menú clásico
    (minijuegos y servicio de llamada). Devuelve ``None`` cuando el video
    debe seguir dibujando la actividad normal.
    """
    if activity == "quiz_config" and not learning_active:
        return VIDEO_ESPERANDO_QUIZ
    return None


def video_css(ocultar):
    """Regla CSS del video. Se emite siempre, con contenido distinto.

    No se puede insertar ni quitar este bloque: si cambia el número de
    elementos anteriores al video, Streamlit vuelve a montar el componente,
    se cierra la sesión WebRTC y se pierden la cámara y la calibración.
    """
    display = "none" if ocultar else "revert"
    return f"<style>.st-key-{VIDEO_KEY} {{display: {display};}}</style>"


def ocultar_ahora():
    """Ocultar solo si la cámara sigue viva y ya se calibro.

    Durante la calibración el video debe verse (el círculo azul), aunque el
    perfil elegido sea el quiz: se oculta justo al terminar.
    """
    return (
        ocultar_video(st.session_state.get("activity"))
        and bool(st.session_state.get("video_vivo", False))
        and bool(st.session_state.get("calibrado", False))
    )


def sincronizar_video(stream):
    """Anota si hay cámara y si ya calibró, antes de pintar el CSS del video."""
    st.session_state["video_vivo"] = _processor(stream) is not None
    st.session_state["calibrado"] = _is_calibrated(stream)


def render_status():
    """Barra sobre el video: qué actividad está activa.

    Debe pintar siempre un único elemento para no desplazar el video.
    """
    activity = st.session_state.get("activity")
    label = LABELS.get(activity)
    if label is None:
        st.markdown("**Actividad:** mira una de las dos tarjetas del video durante 1.5 s.")
    else:
        st.markdown(f"**Actividad elegida:** {label}")


def _processor(stream):
    return getattr(stream, "video_processor", None)


def _arcade_state(stream):
    processor = _processor(stream)
    arcade = getattr(processor, "arcade", None) if processor is not None else None
    return getattr(arcade, "state", None)


def _arcade(stream):
    processor = _processor(stream)
    return getattr(processor, "arcade", None) if processor is not None else None


def _quiz_status(arcade, empezado):
    """Estado del quiz del docente visto desde el panel.

    - ``en-curso``: el video está jugando.
    - ``terminado``: jugó y ya salió de la pantalla del juego.
    - ``esperando``: aún no llegó la orden al hilo del video.
    """
    if arcade is None:
        return "sin-camara"
    if getattr(arcade, "learning_active", False) or getattr(arcade, "state", None) == "game":
        return "en-curso"
    return "terminado" if empezado else "esperando"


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


@st.fragment(run_every=1.0)
def _vigilar_quiz(stream):
    """Al terminar el quiz, guarda el resumen y vuelve al panel del docente."""
    arcade = _arcade(stream)
    empezado = st.session_state.get("quiz_empezado", False)
    estado = _quiz_status(arcade, empezado)
    if estado == "en-curso":
        st.session_state["quiz_empezado"] = True
        return
    if estado != "terminado":
        return
    resultado = getattr(arcade, "last_quiz", None)
    if resultado:
        st.session_state["quiz_resultado"] = resultado
    st.session_state["activity"] = "quiz_config"
    st.session_state["quiz_empezado"] = False
    st.rerun(scope="app")


def _request_menu(stream):
    processor = _processor(stream)
    if processor is not None:
        processor.request_menu = True


def _sincronizar_clasico(stream):
    """Saca el video de la pantalla de elección si la actividad ya está fijada.

    Al terminar de calibrar el video entra siempre en la pantalla de elección.
    Si la portada ya decidió "clásico", esa pantalla no debe quedarse: se pide
    el menú clásico. Devuelve ``True`` si hubo que corregirlo.
    """
    processor = _processor(stream)
    if processor is not None:
        # El procesador recuerda la actividad: al recalibrar entra directo.
        processor.activity = "clasico"
    if _arcade_state(stream) not in ("choose", "chosen"):
        return False
    _request_menu(stream)
    return True


def _aplicar_actividad(stream, clave):
    """Fija la actividad elegida en la portada y apunta el video a ella."""
    st.session_state["activity"] = clave
    if clave == "clasico":
        _sincronizar_clasico(stream)


def _on_quiz_start(student):
    st.session_state["quiz_student"] = student
    st.session_state["quiz_empezado"] = False
    st.session_state.pop("quiz_resultado", None)
    st.session_state["activity"] = "quiz_running"
    st.rerun()


def _volver_a_portada():
    """Olvida el perfil elegido y deja la portada a la vista.

    También borra ``?perfil=`` de la URL: si se quedara, el siguiente run
    entraría directo al panel en vez de mostrar la elección de paciente.
    """
    for clave in CLAVES_PERFIL:
        st.session_state.pop(clave, None)
    if st.query_params.get("perfil") is not None:
        del st.query_params["perfil"]
    # Un paciente nuevo se calibra de nuevo: la próxima entrada usa otro video.
    st.session_state["reset_count"] = st.session_state.get("reset_count", 0) + 1


def _volver_a_preguntas(stream):
    """Cancela el quiz (si sigue) y deja el panel del docente a la vista."""
    _request_menu(stream)
    st.session_state["activity"] = "quiz_config"
    st.session_state["quiz_empezado"] = False


def render(stream, learning_panel):
    processor = _processor(stream)
    if processor is None:
        st.info("Inicia la cámara para continuar.")
        # Si la cámara se reconecta, el panel del docente sigue disponible:
        # así no se borra la configuración del quiz a medio escribir.
        if st.session_state.get("activity") != "quiz_config":
            return
    elif not _is_calibrated(stream):
        # Al recalibrar se conserva el perfil elegido en la portada: borrarlo
        # obligaba a elegir otra vez después de "Reiniciar calibracion".
        _wait_for_calibration(stream)
        return

    activity = st.session_state.get("activity")
    if activity is None:
        pendiente = st.session_state.pop("actividad_inicial", None)
        if pendiente is not None:
            # El tutor ya eligió el perfil en la portada: no se vuelve a preguntar.
            _aplicar_actividad(stream, pendiente)
            st.rerun()
        st.subheader("Elige una actividad")
        st.caption(
            "Mira una de las dos opciones en el video para seleccionarla; el "
            "panel de la actividad aparecerá justo debajo del video."
        )
        _wait_for_choice(stream)
        return

    if activity == "clasico":
        # La portada ya eligió este perfil: el video no debe quedarse en la
        # pantalla de elección (por ejemplo si calibró después de pulsar).
        _sincronizar_clasico(stream)
        st.success("Modo clásico activo.")
        st.caption(
            "En el video tienes las 5 opciones: Servicio de llamada, Topo, "
            "Atrapa, Memoria y Quiz. Mira una tarjeta 1.5 s."
        )
        if st.button("Volver a elegir"):
            _volver_a_portada()
            st.rerun()
        return

    if activity == "quiz_config":
        st.success(
            "Elegiste el Quiz del docente. Configúralo aquí y pulsa «Iniciar "
            "quiz con este alumno»: el video volverá para que el alumno "
            "responda mirando las tarjetas."
        )
        resultado = st.session_state.get("quiz_resultado")
        if resultado:
            alumno = resultado.get("alumno") or "El alumno"
            total = resultado.get("total", 0)
            correctas = resultado.get("correctas", 0)
            st.info(
                f"**Quiz terminado.** {alumno}: {correctas} de {total} "
                f"aciertos."
            )
            if st.button("Ocultar resumen"):
                st.session_state.pop("quiz_resultado", None)
                st.rerun()
        if st.button("Volver a elegir"):
            _volver_a_portada()
            st.rerun()
        learning_panel.render(stream, on_start=_on_quiz_start)
        return

    if activity == "quiz_running":
        student = st.session_state.get("quiz_student", "")
        who = f" para {student}" if student else ""
        st.success(f"Quiz en curso{who}. El alumno responde mirando el video.")
        st.caption(
            "Al terminar, el resumen con el nombre y los aciertos aparecerá "
            "aquí y volverás a las preguntas del docente."
        )
        _vigilar_quiz(stream)
        if st.button("Cancelar quiz y volver a las preguntas"):
            _volver_a_preguntas(stream)
            st.rerun()
        return
