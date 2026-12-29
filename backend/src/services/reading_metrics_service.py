"""Indicadores do piloto de Leitura, agregados e sem identificar ninguém."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, union
from sqlalchemy.orm import Session

from src.models import AIInteractionLog, ReadingAttempt, ReadingQuestion, User
from src.schemas.reading_admin import ReadingMetrics, ReadingRetention


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class ReadingMetricsService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def metrics(self, *, now: datetime | None = None) -> ReadingMetrics:
        """Tudo agregado no banco: o que volta cresce com o número de alunos, não de tentativas."""
        now = now or datetime.now(UTC)
        month_ago = now - timedelta(days=30)
        confirmed = self.db.scalar(select(func.count(User.id)).where(User.reading_adult_confirmed_at.is_not(None))) or 0
        # Primeira e última tentativa de cada aluno.
        spans = [
            (_aware(first), _aware(last))
            for first, last in self.db.execute(
                select(func.min(ReadingAttempt.created_at), func.max(ReadingAttempt.created_at)).group_by(
                    ReadingAttempt.user_id
                )
            )
        ]
        tutor = (AIInteractionLog.workflow == "reading_tutor", AIInteractionLog.created_at >= month_ago)
        cost = self.db.scalar(select(func.sum(AIInteractionLog.cost_micro_usd)).where(*tutor)) or 0
        # Quem só conversou com o tutor também gastou: entra no divisor. O UNION já tira repetidos.
        spenders = self._count(
            union(
                select(ReadingAttempt.user_id).where(ReadingAttempt.created_at >= month_ago),
                select(AIInteractionLog.user_id).where(*tutor, AIInteractionLog.user_id.is_not(None)),
            )
        )
        return ReadingMetrics(
            confirmed_users=confirmed,
            activated_users=len(spans),
            users_who_completed=self._users_who_completed(),
            active_users_30d=sum(1 for _, last in spans if last >= month_ago),
            transfer_users=self._transfer_users(),
            retention=[self._retention(spans, days, now) for days in (7, 14, 30)],
            ai_cost_micro_usd_per_active_user=int(cost) // spenders if spenders else 0,
        )

    def _count(self, query) -> int:
        return self.db.scalar(select(func.count()).select_from(query.subquery())) or 0

    def _users_who_completed(self) -> int:
        """Concluiu = respondeu todas as perguntas que o desafio tem hoje (editar perguntas recria os ids)."""
        totals = (
            select(ReadingQuestion.challenge_id, func.count().label("total"))
            .group_by(ReadingQuestion.challenge_id)
            .subquery()
        )
        completed = (
            select(ReadingAttempt.user_id)
            .join(
                ReadingQuestion,
                (ReadingQuestion.id == ReadingAttempt.question_id)
                & (ReadingQuestion.challenge_id == ReadingAttempt.challenge_id),
            )
            .join(totals, totals.c.challenge_id == ReadingAttempt.challenge_id)
            .group_by(ReadingAttempt.user_id, ReadingAttempt.challenge_id, totals.c.total)
            .having(func.count(ReadingAttempt.question_id.distinct()) >= totals.c.total)
        )
        return self._count(select(completed.subquery().c.user_id).distinct())

    def _transfer_users(self) -> int:
        """Acertou de primeira em pelo menos dois gêneros."""
        first_ids = select(func.min(ReadingAttempt.id)).group_by(ReadingAttempt.user_id, ReadingAttempt.question_id)
        return self._count(
            select(ReadingAttempt.user_id)
            .where(ReadingAttempt.id.in_(first_ids), ReadingAttempt.is_correct.is_(True))
            .group_by(ReadingAttempt.user_id)
            .having(func.count(ReadingAttempt.genre.distinct()) >= 2)
        )

    @staticmethod
    def _retention(spans: list[tuple[datetime, datetime]], days: int, now: datetime) -> ReadingRetention:
        """Voltou no dia N ou depois, entre quem começou há pelo menos N dias."""
        eligible = [(first, last) for first, last in spans if now - first >= timedelta(days=days)]
        returned = sum(1 for first, last in eligible if last - first >= timedelta(days=days))
        return ReadingRetention(days=days, eligible=len(eligible), returned=returned)
