from __future__ import annotations

from sqlalchemy.orm import Session

from src.agents.reading_tutor import ReadingTutorAgent
from src.models import ReadingQuestion, User
from src.schemas.reading import ReadingTutorReply
from src.services.ai_telemetry import record_ai_interaction
from src.services.reading_service import ReadingService
from src.services.support_service import SupportService
from src.utils.ai_quota import check_ai_daily_quota
from src.utils.ai_security import sanitize_ai_text
from src.utils.rate_limit import check_ai_rate_limit

WORKFLOW = "reading_tutor"
_DEFAULT_HINT = "Volte ao texto e sublinhe o trecho que sustenta a sua resposta. O que ele diz exatamente?"


def _reference(question: ReadingQuestion) -> str:
    if question.kind == "short":
        return question.expected_answer
    return next((o["text"] for o in question.options if o["key"] == question.correct_key), "")


def _leaks(message: str, reference: str) -> bool:
    return bool(reference.strip()) and reference.strip().casefold() in message.casefold()


class ReadingTutorService:
    def __init__(self, db: Session, agent: ReadingTutorAgent | None = None) -> None:
        self.db = db
        self.agent = agent or ReadingTutorAgent()

    def guide(self, user: User, question_id: int, answer: str) -> ReadingTutorReply:
        question = ReadingService(self.db).question(question_id)
        check_ai_rate_limit(user.id)
        check_ai_daily_quota(self.db, user_id=user.id, workflow=WORKFLOW)
        fallback = question.hint or _DEFAULT_HINT
        reference = _reference(question)
        reply = self.agent.guide(
            text=question.challenge.text.body,
            question=question.prompt,
            reference=reference,
            answer=sanitize_ai_text(answer, max_chars=800),
            fallback=fallback,
            user_id=user.id,
        )
        record_ai_interaction(
            self.db, workflow=WORKFLOW, agent="ReadingTutorAgent", user_id=user.id, runner=self.agent.runner, commit=True
        )
        from_ai = not self.agent.runner.last_used_fallback
        if from_ai and _leaks(reply.message, reference):
            return ReadingTutorReply(message=fallback, from_ai=False)
        return ReadingTutorReply(message=reply.message, from_ai=from_ai)

    def request_review(self, user: User, question_id: int, message: str) -> None:
        question = ReadingService(self.db).question(question_id)
        SupportService(self.db).create_ticket(
            user_id=user.id,
            category="correction_question",
            subject=f"Leitura: revisão humana da pergunta {question.id}",
            message=f"Desafio {question.challenge_id}: {question.prompt}\n\n{message}",
        )
