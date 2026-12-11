"""Panel del docente para la demo web: preguntas y reporte del alumno.

Se apoya en ``src/minigames/learning.py`` (el mismo módulo que usa el juego)
para validar, guardar y resumir. La interfaz es Streamlit porque el panel de
escritorio del ZIP usa Tkinter, que no funciona dentro del servidor web.
"""

import json

import streamlit as st

from minigames import learning

TITLE = "Sistema de aprendizaje para personas con habilidades especiales"

EXAMPLES = [
    ("¿De qué color es el cielo en un día despejado?", ["Azul", "Rojo", "Verde", "Negro"], 0),
    ("¿Qué animal hace miau?", ["Perro", "Gato", "Vaca", "Pato"], 1),
    ("¿Cuántas manos tenemos?", ["Una", "Dos", "Tres", "Cuatro"], 1),
    ("¿Con qué letra empieza mamá?", ["P", "S", "M", "T"], 2),
    ("¿Cuál de estas cosas es una fruta?", ["Silla", "Manzana", "Mesa", "Zapato"], 1),
]


def _flash(message):
    st.session_state["learning_flash"] = message


def _show_flash():
    message = st.session_state.pop("learning_flash", None)
    if message:
        st.success(message)


def _bank_json(bank):
    return json.dumps(bank, ensure_ascii=False, indent=2).encode("utf-8")


def _results_jsonl(results):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results).encode("utf-8")


def _filter_results(results, student):
    return results if student == "Todos" else [r for r in results if r.get("alumno") == student]


def _save(bank):
    learning.save_bank(bank)
    return bank


def _add_question(bank, student, question):
    bank["alumno"] = learning.clean_name(student)
    bank["preguntas"].append(question)
    _save(bank)


def _delete_question(index, student):
    bank = learning.load_bank()
    if 0 <= index < len(bank["preguntas"]):
        del bank["preguntas"][index]
        bank["alumno"] = learning.clean_name(student)
        _save(bank)


def _load_examples(bank, student):
    known = {q["texto"].casefold() for q in bank["preguntas"]}
    added = 0
    for text, options, correct in EXAMPLES:
        if len(bank["preguntas"]) >= learning.MAX_QUESTIONS:
            break
        question, error = learning.validate_question(text, options, correct)
        if error is None and question["texto"].casefold() not in known:
            bank["preguntas"].append(question)
            known.add(question["texto"].casefold())
            added += 1
    bank["alumno"] = learning.clean_name(student)
    _save(bank)
    return added


def _import_uploaded(uploaded):
    try:
        raw = json.loads(uploaded.getvalue().decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        return None, f"No se pudo leer el JSON: {exc}"
    bank = learning.bank_from_dict(raw)
    if not bank["preguntas"]:
        return None, "El archivo no tiene preguntas válidas."
    return bank, None


@st.fragment(run_every=2.0)
def _report():
    results = learning.load_results()
    if not results:
        st.info("Todavía no hay partidas. Cuando el alumno juegue, aparecerán aquí.")
        return

    names = sorted({r.get("alumno", "Sin nombre") for r in results})
    student = st.selectbox("Filtrar por alumno/a", ["Todos"] + names, key="learning_report_student")
    filtered = _filter_results(results, student)
    overall = learning.summarize_overall(filtered)

    cols = st.columns(4)
    cols[0].metric("Partidas", overall["partidas"])
    cols[1].metric("Respuestas", overall["respuestas"])
    cols[2].metric("Aciertos", f"{overall['porcentaje']}%")
    cols[3].metric("Seg. por respuesta", overall["segundos_por_respuesta"])

    st.markdown("**Partidas**")
    rows = []
    for result in reversed(filtered[-200:]):
        total = result.get("total", 0)
        rows.append({
            "Fecha": result.get("fecha", ""),
            "Alumno/a": result.get("alumno", ""),
            "Correctas": f"{result.get('correctas', 0)}/{total}",
            "Aciertos": f"{learning.percent(result.get('correctas', 0), total)}%",
            "Seg. por respuesta": round(result.get("segundos", 0) / total, 1) if total else 0,
        })
    st.dataframe(rows, width="stretch", hide_index=True)

    st.markdown("**Preguntas que más cuestan (para reforzar)**")
    questions = [
        {
            "Pregunta": row["pregunta"],
            "Intentos": row["intentos"],
            "Aciertos": f"{row['porcentaje']}%",
        }
        for row in learning.summarize_questions(filtered)
    ]
    st.dataframe(questions, width="stretch", hide_index=True)

    st.download_button(
        "Descargar reporte CSV",
        learning.results_csv_text(filtered).encode("utf-8-sig"),
        file_name="reporte_aprendizaje.csv",
        mime="text/csv",
        key="learning_report_csv",
    )


def render(stream, on_start=None):
    _show_flash()
    bank = learning.load_bank()

    st.subheader(TITLE)
    st.caption(
        "El docente crea las preguntas y el alumno las responde mirando una de las "
        "cuatro tarjetas. Al terminar, el resultado aparece en el reporte."
    )

    cols = st.columns([0.72, 0.28])
    student = cols[0].text_input(
        "Alumno/a que va a jugar",
        value=bank["alumno"],
        max_chars=learning.MAX_NAME_CHARS,
    )
    if cols[1].button("Guardar nombre", width="stretch"):
        bank["alumno"] = learning.clean_name(student)
        try:
            _save(bank)
            _flash("Nombre guardado.")
            st.rerun()
        except OSError as exc:
            st.error(f"No se pudo guardar: {exc}")

    tabs = st.tabs(["Preguntas", "Reporte", "Importar / Exportar"])

    with tabs[0]:
        with st.form("learning_question_form", clear_on_submit=True):
            text = st.text_input("Pregunta", max_chars=learning.MAX_QUESTION_CHARS)
            option_cols = st.columns(2)
            options = [
                option_cols[i % 2].text_input(
                    f"Respuesta {i + 1}", max_chars=learning.MAX_OPTION_CHARS
                )
                for i in range(learning.N_OPTIONS)
            ]
            correct = st.radio(
                "Marca la respuesta correcta",
                options=list(range(learning.N_OPTIONS)),
                format_func=lambda i: f"Respuesta {i + 1}",
                index=None,
                horizontal=True,
            )
            submitted = st.form_submit_button("Agregar pregunta", type="primary")

        if submitted:
            question, error = learning.validate_question(text, options, correct)
            if error:
                st.error(error)
            else:
                bank = learning.load_bank()
                if len(bank["preguntas"]) >= learning.MAX_QUESTIONS:
                    st.error(f"Máximo {learning.MAX_QUESTIONS} preguntas.")
                else:
                    try:
                        _add_question(bank, student, question)
                        _flash("Pregunta agregada.")
                        st.rerun()
                    except OSError as exc:
                        st.error(f"No se pudo guardar: {exc}")

        st.caption(
            f"{len(bank['preguntas'])} de {learning.MAX_QUESTIONS} preguntas guardadas."
        )
        for index, question in enumerate(bank["preguntas"]):
            left, right = st.columns([0.9, 0.1])
            left.markdown(
                f"**{index + 1}.** {question['texto']}  \n"
                f"Correcta: **{question['opciones'][question['correcta']]}**"
            )
            if right.button("Borrar", key=f"learning_delete_{index}", width="stretch"):
                try:
                    _delete_question(index, student)
                    _flash("Pregunta borrada.")
                    st.rerun()
                except OSError as exc:
                    st.error(f"No se pudo borrar: {exc}")

        if st.button("Cargar preguntas de ejemplo"):
            try:
                added = _load_examples(bank, student)
                _flash(f"Se agregaron {added} preguntas de ejemplo.")
                st.rerun()
            except OSError as exc:
                st.error(f"No se pudo guardar: {exc}")

        st.divider()
        if bank["preguntas"]:
            if st.button(
                "Iniciar quiz con este alumno",
                type="primary",
                width="stretch",
            ):
                processor = getattr(stream, "video_processor", None)
                if processor is None:
                    st.warning("Primero inicia la camara y espera la calibracion.")
                else:
                    bank = learning.load_bank()
                    bank["alumno"] = learning.clean_name(student)
                    try:
                        _save(bank)
                        processor.start_learning(
                            learning.bank_to_questions(bank),
                            bank["alumno"],
                            learning.DATA_DIR,
                        )
                        if on_start is not None:
                            on_start(bank["alumno"])
                        else:
                            st.success("Quiz iniciado. El alumno ya puede mirar la respuesta.")
                    except OSError as exc:
                        st.error(f"No se pudo iniciar: {exc}")
                    except Exception as exc:
                        st.error(f"No se pudo iniciar: {exc}")
            st.caption("El alumno responde mirando la tarjeta; el reporte se actualiza solo.")
        else:
            st.info("Agrega al menos una pregunta para poder iniciar el quiz.")

    with tabs[1]:
        _report()

    with tabs[2]:
        st.download_button(
            "Descargar preguntas.json",
            _bank_json(bank),
            file_name="preguntas.json",
            mime="application/json",
            disabled=not bank["preguntas"],
        )
        results = learning.load_results()
        st.download_button(
            "Descargar resultados.jsonl",
            _results_jsonl(results),
            file_name="resultados.jsonl",
            mime="application/jsonl",
            disabled=not results,
        )

        st.divider()
        uploaded = st.file_uploader("Cargar preguntas.json", type=["json"])
        if st.button("Importar este archivo", disabled=uploaded is None):
            imported, error = _import_uploaded(uploaded)
            if error:
                st.error(error)
            else:
                try:
                    _save(imported)
                    _flash(
                        f"Se importaron {len(imported['preguntas'])} preguntas "
                        f"de {imported['alumno'] or 'sin nombre'}."
                    )
                    st.rerun()
                except OSError as exc:
                    st.error(f"No se pudo importar: {exc}")

        st.caption(
            "En la demo web los datos se guardan en el servidor "
            f"(`{learning.DATA_DIR}`). Descarga el reporte para conservarlo."
        )
