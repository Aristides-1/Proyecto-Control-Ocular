"""Sistema de aprendizaje: preguntas del docente y resultados del alumno.

Este módulo NO usa pygame ni Tk, así que lo comparten el juego (pygame) y el
panel del docente (Tk o web), y se puede probar sin pantalla.

Archivos (carpeta ``src/sessions/aprendizaje/``, ignorada por git):
- ``preguntas.json``   banco de preguntas + nombre del alumno que va a jugar
- ``resultados.jsonl`` una línea por partida, con el detalle de cada respuesta
"""

import csv
import io
import json
import os
import subprocess
import sys
import time

DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sessions", "aprendizaje"
)
BANK_FILE = "preguntas.json"
RESULTS_FILE = "resultados.jsonl"
PANEL_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "teacher_form.py")

N_OPTIONS = 4            # el juego tiene 4 zonas: siempre 4 respuestas
MAX_QUESTION_CHARS = 120
MAX_OPTION_CHARS = 40
MAX_NAME_CHARS = 40
MAX_QUESTIONS = 50


def _path(name, data_dir=None):
    return os.path.join(data_dir or DATA_DIR, name)


def _squash(value):
    """Quita espacios sobrantes y saltos de línea."""
    return " ".join(str(value if value is not None else "").split())


def clean_name(value):
    return _squash(value)[:MAX_NAME_CHARS]


# ------------------------------------------------------------------ preguntas
def empty_bank():
    return {"alumno": "", "preguntas": []}


def validate_question(texto, opciones, correcta):
    """Devuelve ``(pregunta, None)`` si es válida o ``(None, mensaje)``."""
    texto = _squash(texto)
    opciones = [_squash(o) for o in (opciones or [])]
    if not texto:
        return None, "Escribe la pregunta."
    if len(texto) > MAX_QUESTION_CHARS:
        return None, f"La pregunta es muy larga (máximo {MAX_QUESTION_CHARS} letras)."
    if len(opciones) != N_OPTIONS or any(not o for o in opciones):
        return None, f"Completa las {N_OPTIONS} respuestas."
    if any(len(o) > MAX_OPTION_CHARS for o in opciones):
        return None, f"Cada respuesta debe tener máximo {MAX_OPTION_CHARS} letras."
    if len({o.casefold() for o in opciones}) < N_OPTIONS:
        return None, "Las respuestas deben ser distintas entre sí."
    try:
        correcta = int(correcta)
    except (TypeError, ValueError):
        correcta = -1
    if not 0 <= correcta < N_OPTIONS:
        return None, "Marca cuál es la respuesta correcta."
    return {"texto": texto, "opciones": opciones, "correcta": correcta}, None


def bank_from_dict(raw):
    """Limpia y valida un banco ya decodificado; descarta preguntas dañadas."""
    bank = empty_bank()
    if not isinstance(raw, dict):
        return bank
    bank["alumno"] = clean_name(raw.get("alumno"))
    for item in raw.get("preguntas") or []:
        if not isinstance(item, dict):
            continue
        question, error = validate_question(
            item.get("texto"), item.get("opciones"), item.get("correcta")
        )
        if error is None:
            bank["preguntas"].append(question)
    return bank


def load_bank(data_dir=None):
    """Lee el banco; si falta o está dañado devuelve uno vacío (nunca falla)."""
    try:
        with open(_path(BANK_FILE, data_dir), "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return empty_bank()
    return bank_from_dict(raw)


def save_bank(bank, data_dir=None):
    """Guarda el banco de forma atómica (no deja el archivo a medias)."""
    target = _path(BANK_FILE, data_dir)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    clean = {
        "alumno": clean_name(bank.get("alumno")),
        "preguntas": [dict(q) for q in bank.get("preguntas", [])],
    }
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(clean, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, target)


def bank_to_questions(bank):
    """Formato que espera ``QuizGame``: ``(texto, [4 respuestas], índice_correcta)``."""
    return [(q["texto"], list(q["opciones"]), q["correcta"]) for q in bank.get("preguntas", [])]


# ----------------------------------------------------------------- resultados
def make_record(student, detail, now=None):
    """Una partida: ``detail`` es una lista de dicts con una respuesta cada uno."""
    detail = list(detail)
    return {
        "fecha": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "alumno": clean_name(student) or "Sin nombre",
        "total": len(detail),
        "correctas": sum(1 for d in detail if d.get("acierto")),
        "segundos": round(sum(float(d.get("segundos", 0)) for d in detail), 1),
        "detalle": detail,
    }


def append_result(record, data_dir=None):
    target = _path(RESULTS_FILE, data_dir)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_results(data_dir=None):
    """Todas las partidas guardadas, de la más antigua a la más nueva."""
    results = []
    try:
        with open(_path(RESULTS_FILE, data_dir), "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except ValueError:
                    continue  # línea dañada: se ignora
                if isinstance(item, dict) and "alumno" in item and "total" in item:
                    results.append(item)
    except OSError:
        pass
    return results


def percent(part, whole):
    return round(100.0 * part / whole) if whole else 0


def summarize_questions(results):
    """Por pregunta: intentos y aciertos. Las que más cuestan, primero."""
    stats = {}
    for result in results:
        for d in result.get("detalle", []):
            entry = stats.setdefault(d.get("pregunta", "?"), {"intentos": 0, "aciertos": 0})
            entry["intentos"] += 1
            entry["aciertos"] += 1 if d.get("acierto") else 0
    rows = [
        {"pregunta": q, "intentos": s["intentos"], "aciertos": s["aciertos"],
         "porcentaje": percent(s["aciertos"], s["intentos"])}
        for q, s in stats.items()
    ]
    return sorted(rows, key=lambda r: (r["porcentaje"], -r["intentos"], r["pregunta"]))


def summarize_overall(results):
    """Resumen de un conjunto de partidas: partidas, % de aciertos, segundos por respuesta."""
    answers = sum(r.get("total", 0) for r in results)
    correct = sum(r.get("correctas", 0) for r in results)
    seconds = sum(float(r.get("segundos", 0)) for r in results)
    return {
        "partidas": len(results),
        "respuestas": answers,
        "correctas": correct,
        "porcentaje": percent(correct, answers),
        "segundos_por_respuesta": round(seconds / answers, 1) if answers else 0.0,
    }


def results_csv_text(results):
    """CSV en memoria (una fila por respuesta) para descargar desde la web."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["fecha", "alumno", "pregunta", "respuesta_elegida",
                     "respuesta_correcta", "acierto", "segundos"])
    for result in results:
        for d in result.get("detalle", []):
            writer.writerow([
                result.get("fecha", ""), result.get("alumno", ""), d.get("pregunta", ""),
                d.get("elegida", ""), d.get("correcta", ""),
                "si" if d.get("acierto") else "no", d.get("segundos", ""),
            ])
    return buffer.getvalue()


def export_csv(results, path):
    """Una fila por respuesta, para abrir en Excel."""
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        fh.write(results_csv_text(results))
    return path


# --------------------------------------------------------------- panel docente
def launch_teacher_panel():
    """Abre el panel del docente en otro proceso. Devuelve el ``Popen`` o ``None``."""
    try:
        return subprocess.Popen([sys.executable, PANEL_SCRIPT])
    except OSError as exc:
        print(f"[aprendizaje] no se pudo abrir el panel del docente: {exc}")
        return None
