"""Pruebas del banco de preguntas y los resultados (sin pygame ni Tk).

    python -m pytest tests/test_learning_logic.py
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "minigames"))

import learning  # noqa: E402

OPCIONES = ["Azul", "Rojo", "Verde", "Negro"]


def test_validar_pregunta_correcta_limpia_espacios():
    q, error = learning.validate_question(
        "  ¿De qué   color es el cielo? ", [" Azul", "Rojo", "Verde ", "Negro"], 0
    )
    assert error is None
    assert q == {"texto": "¿De qué color es el cielo?", "opciones": OPCIONES, "correcta": 0}


def test_validar_pregunta_rechaza_errores_comunes():
    cases = [
        ("", OPCIONES, 0, "pregunta"),
        ("¿Color?", ["Azul", "Rojo", "", "Negro"], 0, "4 respuestas"),
        ("¿Color?", ["Azul", "azul", "Verde", "Negro"], 0, "distintas"),
        ("¿Color?", OPCIONES, -1, "correcta"),
        ("¿Color?", OPCIONES, 4, "correcta"),
        ("¿Color?", OPCIONES, None, "correcta"),
        ("x" * (learning.MAX_QUESTION_CHARS + 1), OPCIONES, 0, "larga"),
        ("¿Color?", ["a" * (learning.MAX_OPTION_CHARS + 1), "b", "c", "d"], 0, "máximo"),
        ("¿Color?", OPCIONES[:3], 0, "4 respuestas"),
    ]
    for text, options, correct, fragment in cases:
        q, error = learning.validate_question(text, options, correct)
        assert q is None and fragment in error, (text[:20], error)


def test_banco_ida_y_vuelta(tmp_path):
    bank = learning.empty_bank()
    bank["alumno"] = "  Lucía  "
    q, _ = learning.validate_question("¿Color del cielo?", OPCIONES, 0)
    bank["preguntas"].append(q)
    learning.save_bank(bank, str(tmp_path))
    loaded = learning.load_bank(str(tmp_path))
    assert loaded["alumno"] == "Lucía"
    assert learning.bank_to_questions(loaded) == [("¿Color del cielo?", OPCIONES, 0)]
    assert not (tmp_path / "preguntas.json.tmp").exists()


def test_banco_dañado_o_inexistente_no_falla(tmp_path):
    assert learning.load_bank(str(tmp_path)) == learning.empty_bank()
    (tmp_path / "preguntas.json").write_text("{esto no es json", encoding="utf-8")
    assert learning.load_bank(str(tmp_path)) == learning.empty_bank()
    (tmp_path / "preguntas.json").write_text("[1, 2, 3]", encoding="utf-8")
    assert learning.load_bank(str(tmp_path)) == learning.empty_bank()


def test_banco_descarta_preguntas_invalidas(tmp_path):
    good = {"texto": "¿Color?", "opciones": OPCIONES, "correcta": 1}
    bad = {"texto": "¿Sin respuestas?", "opciones": ["a"], "correcta": 0}
    raw = {"alumno": "Ana", "preguntas": [good, bad, "basura", None]}
    bank = learning.bank_from_dict(raw)
    assert bank["alumno"] == "Ana"
    assert [q["texto"] for q in bank["preguntas"]] == ["¿Color?"]

    (tmp_path / "preguntas.json").write_text(json.dumps(raw), encoding="utf-8")
    loaded = learning.load_bank(str(tmp_path))
    assert [q["texto"] for q in loaded["preguntas"]] == ["¿Color?"]


def _detail(*flags):
    return [{"pregunta": f"P{i}", "elegida": "x", "correcta": "y", "acierto": ok, "segundos": 2.0}
            for i, ok in enumerate(flags)]


def test_resultados_guardan_y_resumen(tmp_path):
    d = str(tmp_path)
    learning.append_result(learning.make_record("Ana", _detail(True, True, False)), d)
    learning.append_result(learning.make_record("Ana", _detail(True, False, False)), d)
    learning.append_result(learning.make_record("", _detail(True)), d)
    results = learning.load_results(d)
    assert [r["alumno"] for r in results] == ["Ana", "Ana", "Sin nombre"]
    assert results[0]["correctas"] == 2 and results[0]["total"] == 3 and results[0]["segundos"] == 6.0

    overall = learning.summarize_overall(results[:2])
    assert overall["partidas"] == 2 and overall["porcentaje"] == 50
    assert overall["segundos_por_respuesta"] == 2.0

    rows = learning.summarize_questions(results[:2])
    assert rows[0]["pregunta"] == "P2" and rows[0]["porcentaje"] == 0
    assert rows[-1]["pregunta"] == "P0" and rows[-1]["porcentaje"] == 100


def test_resultados_ignoran_lineas_dañadas(tmp_path):
    d = str(tmp_path)
    learning.append_result(learning.make_record("Ana", _detail(True)), d)
    with open(tmp_path / "resultados.jsonl", "a", encoding="utf-8") as fh:
        fh.write("no es json\n\n{\"otra\": 1}\n")
    assert len(learning.load_results(d)) == 1
    assert learning.load_results(str(tmp_path / "no_existe")) == []
    assert learning.summarize_overall([])["porcentaje"] == 0


def test_exportar_csv(tmp_path):
    d = str(tmp_path)
    learning.append_result(learning.make_record("Ana", _detail(True, False)), d)
    results = learning.load_results(d)
    out = learning.export_csv(results, str(tmp_path / "r.csv"))
    lines = open(out, encoding="utf-8-sig").read().splitlines()
    assert lines[0].startswith("fecha,alumno,pregunta")
    assert len(lines) == 3 and lines[1].endswith(",si,2.0") and lines[2].endswith(",no,2.0")
    text = learning.results_csv_text(results)
    assert text.startswith("fecha,alumno,pregunta")
    assert len(text.splitlines()) == 3
