"""Portada de la demo web: el tutor elige el perfil del paciente.

Se muestra antes de crear el video, así que no afecta a la cámara ni a la
calibración: al pulsar un botón solo se marca la app como iniciada y se deja
la actividad elegida pendiente hasta que termine la calibración.
"""

import streamlit as st

TITULO = "Sistema de movimientos faciales para personas con habilidades especiales"
SUBTITULO = "Ingrese la opción, por favor, tutor de los pacientes."

OPCIONES = (
    (
        "clasico",
        "Personas con discapacidad severa",
        "Tablero de comunicación, Servicio de llamada y minijuegos.",
    ),
    (
        "quiz_config",
        "Test para niños con discapacidad motriz",
        "El docente prepara las preguntas y el niño responde mirando.",
    ),
)

CSS = """
<style>
.st-key-portada-titulo h1 {
    text-align: center;
    font-size: 1.9rem;
    line-height: 1.3;
    margin-bottom: 0.4rem;
}
.st-key-portada-titulo p {
    text-align: center;
    font-size: 1.05rem;
    opacity: 0.85;
}
.st-key-portada .stButton > button {
    min-height: 150px;
    width: 100%;
    padding: 1.1rem 1rem;
    border-radius: 18px;
    border-width: 2px;
    transition: transform 0.12s ease, border-color 0.12s ease, box-shadow 0.12s ease;
}
.st-key-portada .stButton > button p {
    font-size: 1.25rem;
    font-weight: 700;
    line-height: 1.35;
    white-space: normal;
}
.st-key-portada .stButton > button:hover {
    border-color: var(--primary-color);
    box-shadow: 0 6px 18px rgba(37, 99, 235, 0.18);
    transform: translateY(-2px);
}
.st-key-portada .stButton > button:focus:not(:active) {
    border-color: var(--primary-color);
    box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.35);
}
</style>
"""


CLAVES = tuple(opcion[0] for opcion in OPCIONES)


def es_perfil(clave):
    """¿La clave corresponde a un perfil de la portada?"""
    return clave in CLAVES


def iniciar(estado, clave):
    """Marca la app como iniciada y deja pendiente la actividad elegida.

    ``estado`` es ``st.session_state`` (o un dict en las pruebas). Devuelve
    ``False`` si la clave no corresponde a ninguna opción de la portada.
    """
    if not es_perfil(clave):
        return False
    estado["empezar"] = True
    estado["actividad_inicial"] = clave
    return True


def render():
    """Dibuja la portada con los dos perfiles de paciente."""
    st.markdown(CSS, unsafe_allow_html=True)
    with st.container(key="portada-titulo"):
        st.markdown(f"<h1>{TITULO}</h1>", unsafe_allow_html=True)
        st.markdown(f"<p>{SUBTITULO}</p>", unsafe_allow_html=True)

    st.write("")
    with st.container(key="portada"):
        columnas = st.columns(2)
        for columna, (clave, etiqueta, ayuda) in zip(columnas, OPCIONES):
            with columna:
                if st.button(etiqueta, key=f"portada_{clave}", width="stretch"):
                    iniciar(st.session_state, clave)
                    # El perfil queda en la URL: si el navegador recarga, no
                    # se vuelve a la portada y el panel sigue a la vista.
                    st.query_params["perfil"] = clave
                    st.rerun()
                st.caption(ayuda)

    st.write("")
    st.caption(
        "El tutor puede elegir con el mouse o con el teclado (Tab y Enter). "
        "Después se enciende la cámara y se calibra la mirada."
    )
