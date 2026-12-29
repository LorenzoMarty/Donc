"""Leitura do aluno: missão, resposta, evolução por habilidade, diagnóstico e trilhas.

Evidência = primeira tentativa em cada pergunta. Repetir a mesma pergunta não conta de novo, e
"transferência" exige acerto de primeira em gêneros diferentes. Nunca há nota única.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from src.config.settings import settings
from src.middlewares.errors import AppError
from src.models import ReadingAttempt, ReadingChallenge, ReadingQuestion, User
from src.schemas.reading import (
    ReadingAnswerResult,
    ReadingChallengeSummary,
    ReadingHome,
    ReadingSkillProgress,
    ReadingSkillRef,
    ReadingStudentChallenge,
    ReadingStudentOption,
    ReadingStudentQuestion,
    ReadingTrail,
)
from src.services import analytics
from src.services.reading_admin_service import ensure_skills


@dataclass
class _Evidence:
    practiced: int = 0
    correct: int = 0
    genres: set[str] = field(default_factory=set)


def _level(evidence: _Evidence) -> str:
    if not evidence.practiced:
        return "sem-evidencia"
    if evidence.correct >= 3 and len(evidence.genres) >= 2:
        return "transferindo"
    if evidence.correct >= 3:
        return "consolidando"
    return "em-pratica"


class ReadingService:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- leitura do catálogo ---

    def _published(self) -> list[ReadingChallenge]:
        query = (
            select(ReadingChallenge)
            .where(ReadingChallenge.status == "published")
            .options(selectinload(ReadingChallenge.questions).selectinload(ReadingQuestion.skill), selectinload(ReadingChallenge.text))
            .order_by(ReadingChallenge.complexity, ReadingChallenge.id)
        )
        return list(self.db.scalars(query))

    def _attempts(self, user_id: int) -> list[ReadingAttempt]:
        return list(self.db.scalars(select(ReadingAttempt).where(ReadingAttempt.user_id == user_id).order_by(ReadingAttempt.id)))

    @staticmethod
    def _summary(challenge: ReadingChallenge, answered: set[int]) -> ReadingChallengeSummary:
        skills = {q.skill.slug: ReadingSkillRef(slug=q.skill.slug, name=q.skill.name) for q in challenge.questions}
        return ReadingChallengeSummary(
            id=challenge.id,
            title=challenge.title,
            genre=challenge.text.genre,
            universe=challenge.text.universe,
            complexity=challenge.complexity,
            estimated_minutes=challenge.estimated_minutes,
            question_count=len(challenge.questions),
            answered_count=sum(1 for q in challenge.questions if q.id in answered),
            skills=list(skills.values()),
        )

    def _evidence(self, attempts: list[ReadingAttempt]) -> dict[int, _Evidence]:
        seen: set[int] = set()
        result: dict[int, _Evidence] = {}
        for attempt in attempts:
            if attempt.question_id in seen:
                continue
            seen.add(attempt.question_id)
            evidence = result.setdefault(attempt.skill_id, _Evidence())
            evidence.practiced += 1
            if attempt.is_correct:
                evidence.correct += 1
                evidence.genres.add(attempt.genre)
        return result

    def progress(self, user: User) -> list[ReadingSkillProgress]:
        evidence = self._evidence(self._attempts(user.id))
        return [
            ReadingSkillProgress(
                skill=ReadingSkillRef(slug=skill.slug, name=skill.name),
                practiced=item.practiced,
                correct_first_try=item.correct,
                genres_correct=len(item.genres),
                level=_level(item),
            )
            for skill in ensure_skills(self.db)
            for item in [evidence.get(skill.id, _Evidence())]
        ]

    def home(self, user: User) -> ReadingHome:
        attempts = self._attempts(user.id)
        answered = {a.question_id for a in attempts}
        challenges = self._published()
        open_ = [c for c in challenges if any(q.id not in answered for q in c.questions)]
        last = attempts[-1].challenge_id if attempts else None
        in_progress = next((c for c in open_ if c.id == last), None)
        diagnostic = [c for c in open_ if c.is_diagnostic][:4]

        evidence = self._evidence(attempts)

        def weakest(challenge: ReadingChallenge) -> tuple[int, int, int]:
            practiced = min(evidence.get(q.skill_id, _Evidence()).practiced for q in challenge.questions if q.id not in answered)
            return (practiced, challenge.complexity, challenge.id)

        recommended = min(open_, key=weakest, default=None)
        return ReadingHome(
            recommended=self._summary(recommended, answered) if recommended else None,
            in_progress=self._summary(in_progress, answered) if in_progress else None,
            diagnostic=[self._summary(c, answered) for c in diagnostic],
        )

    def trails(self, user: User) -> list[ReadingTrail]:
        answered = {a.question_id for a in self._attempts(user.id)}
        challenges = self._published()
        trails = []
        for skill in ensure_skills(self.db):
            items = [c for c in challenges if any(q.skill_id == skill.id for q in c.questions)]
            if items:
                trails.append(
                    ReadingTrail(skill=ReadingSkillRef(slug=skill.slug, name=skill.name), challenges=[self._summary(c, answered) for c in items])
                )
        return trails

    def challenge(self, user: User, challenge_id: int) -> ReadingStudentChallenge:
        challenge = self.db.get(ReadingChallenge, challenge_id)
        if challenge is None or challenge.status != "published":
            raise AppError("Desafio não encontrado.", status_code=404, code="reading_challenge_not_found")
        answered = {a.question_id for a in self._attempts(user.id)}
        return ReadingStudentChallenge(
            id=challenge.id,
            title=challenge.title,
            text_title=challenge.text.title,
            text_body=challenge.text.body,
            genre=challenge.text.genre,
            source=challenge.text.source,
            author=challenge.text.author,
            license=challenge.text.license,
            accessibility_note=challenge.accessibility_note,
            questions=[
                ReadingStudentQuestion(
                    id=q.id,
                    kind=q.kind,
                    prompt=q.prompt,
                    options=[ReadingStudentOption(key=o["key"], text=o["text"]) for o in q.options],
                    has_hint=bool(q.hint),
                    answered=q.id in answered,
                )
                for q in challenge.questions
            ],
        )

    def question(self, question_id: int) -> ReadingQuestion:
        question = self.db.get(ReadingQuestion, question_id)
        if question is None or question.challenge.status != "published":
            raise AppError("Pergunta não encontrada.", status_code=404, code="reading_question_not_found")
        return question

    def answer(self, user: User, question_id: int, answer: str, used_hint: bool) -> ReadingAnswerResult:
        question = self.question(question_id)
        answer = answer.strip()
        if not answer:
            raise AppError("Escreva uma resposta.", code="reading_empty_answer")
        option = None
        is_correct = None
        if question.kind == "choice":
            option = next((o for o in question.options if o["key"] == answer), None)
            if option is None:
                raise AppError("Alternativa inválida.", code="reading_invalid_option")
            is_correct = answer == question.correct_key
        # Serializa envios do mesmo aluno: sem isso dois cliques simultâneos se veem como "primeira tentativa".
        self.db.execute(select(User.id).where(User.id == user.id).with_for_update())
        previous = self.db.scalar(
            select(ReadingAttempt.id).where(ReadingAttempt.user_id == user.id, ReadingAttempt.question_id == question.id).limit(1)
        )
        self.db.add(
            ReadingAttempt(
                user_id=user.id,
                question_id=question.id,
                challenge_id=question.challenge_id,
                challenge_version=question.challenge.version,
                skill_id=question.skill_id,
                genre=question.challenge.text.genre,
                answer_text=answer,
                is_correct=is_correct,
                used_hint=used_hint,
            )
        )
        self.db.commit()
        # Só ids e enums: nada de texto do aluno.
        analytics.capture(
            "reading_answered",
            user.id,
            challenge_id=question.challenge_id,
            question_id=question.id,
            skill_id=question.skill_id,
            correct=is_correct,
            used_hint=used_hint,
            first_try=previous is None,
        )
        reveal = is_correct is not False or previous is not None
        return ReadingAnswerResult(
            is_correct=is_correct,
            feedback=(option or {}).get("feedback", ""),
            explanation=question.explanation if reveal else "",
            application=question.application if reveal else "",
            expected_answer=question.expected_answer if question.kind == "short" else "",
            can_retry=is_correct is False,
        )


def purge_old_answers(db: Session, *, now: datetime | None = None) -> int:
    """Apaga o texto das respostas abertas (`is_correct` nulo) vencidas; alternativas marcadas ficam."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=settings.reading_answer_retention_days)
    count = db.execute(
        update(ReadingAttempt)
        .where(ReadingAttempt.created_at < cutoff, ReadingAttempt.is_correct.is_(None), ReadingAttempt.answer_text != "")
        .values(answer_text="")
    ).rowcount
    db.commit()
    return count
