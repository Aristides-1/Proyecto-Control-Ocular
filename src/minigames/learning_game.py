"""Juego de aprendizaje: el Quiz, pero con las preguntas que escribió el docente."""

from . import learning
from .games import QuizGame


class LearningGame(QuizGame):
    key = "aprendizaje"
    title = "Aprendizaje"
    description = "Preguntas creadas por el docente"

    READ_TIME = 2.0   # un poco más de calma para leer o escuchar la pregunta
    FEEDBACK = 1.6
    MAX_ROUNDS = 10

    def __init__(self, w, h, rng, layout=None, questions=None, rounds=None,
                 student=None, data_dir=None):
        bank = learning.load_bank(data_dir)
        if questions is None:
            questions = learning.bank_to_questions(bank)
        if not questions:
            raise ValueError("No hay preguntas del docente: créalas en el panel docente.")
        self.student = learning.clean_name(student if student is not None else bank["alumno"])
        self.data_dir = data_dir
        self.detail = []  # una entrada por pregunta respondida
        super().__init__(w, h, rng, layout, questions=questions,
                         rounds=rounds or min(len(questions), self.MAX_ROUNDS))

    def step(self, point, now):
        pending = self.answer
        super().step(point, now)
        if pending is None and self.answer is not None:
            # se acaba de elegir una respuesta (self.current todavía no avanzó)
            zone, ok, _ = self.answer
            text, options, correct = self.question
            shown = self.shown_at if self.shown_at is not None else now
            self.detail.append({
                "pregunta": text,
                "elegida": options[zone],
                "correcta": options[correct],
                "acierto": bool(ok),
                "segundos": round(max(0.0, now - shown), 2),
            })

    def summary(self):
        total = len(self.questions)
        praise = "¡Muy bien!" if self.score * 2 >= total else "¡Sigue intentando!"
        return f"{praise} {self.score} de {total} correctas"

    def save_results(self):
        """Guarda la partida para el reporte del docente. Devuelve el registro."""
        if not self.detail:
            return None
        record = learning.make_record(self.student, self.detail)
        learning.append_result(record, self.data_dir)
        return record
