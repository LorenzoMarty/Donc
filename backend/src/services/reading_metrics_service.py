"""Indicadores do piloto de Leitura, agregados e sem identificar ninguém."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models import AIInteractionLog, ReadingAttempt, ReadingQuestion, User
from src.schemas.reading_admin import ReadingMetrics, ReadingRetention


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class ReadingMetricsService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def metrics(self, *, now: datetime | None = None) -> ReadingMetrics:
        now = now or datetime.now(UTC)
        confirmed = self.db.scalar(select(func.count(User.id)).where(User.reading_adult_confirmed_at.is_not(None))) or 0
        rows = self.db.execute(
            select(
                ReadingAttempt.user_id,
                ReadingAttempt.challenge_id,
                ReadingAttempt.question_id,
                ReadingAttempt.genre,
                ReadingAttempt.is_correct,
                ReadingAttempt.created_at,
            ).order_by(ReadingAttempt.id)
        ).all()
        sizes = dict(self.db.execute(select(ReadingQuestion.challenge_id, func.count()).group_by(ReadingQuestion.challenge_id)).all())

        times: dict[int, list[datetime]] = {}
        answered: dict[tuple[int, int], set[int]] = {}
        seen: set[tuple[int, int]] = set()
        genres_right: dict[int, set[str]] = {}
        for user_id, challenge_id, question_id, genre, is_correct, created_at in rows:
            times.setdefault(user_id, []).append(_aware(created_at))
            answered.setdefault((user_id, challenge_id), set()).add(question_id)
            if (user_id, question_id) not in seen:
                seen.add((user_id, question_id))
                if is_correct:
                    genres_right.setdefault(user_id, set()).add(genre)

        completed = {user for (user, challenge), done in answered.items() if len(done) >= sizes.get(challenge, 10**6)}
        month_ago = now - timedelta(days=30)
        active = [user for user, stamps in times.items() if stamps[-1] >= month_ago]
        cost = (
            self.db.scalar(
                select(func.sum(AIInteractionLog.cost_micro_usd)).where(
                    AIInteractionLog.workflow == "reading_tutor", AIInteractionLog.created_at >= month_ago
                )
            )
            or 0
        )
        return ReadingMetrics(
            confirmed_users=confirmed,
            activated_users=len(times),
            users_who_completed=len(completed),
            active_users_30d=len(active),
            transfer_users=sum(1 for genres in genres_right.values() if len(genres) >= 2),
            retention=[self._retention(times, days, now) for days in (7, 14, 30)],
            ai_cost_micro_usd_per_active_user=int(cost) // len(active) if active else 0,
        )

    @staticmethod
    def _retention(times: dict[int, list[datetime]], days: int, now: datetime) -> ReadingRetention:
        """Voltou no dia N ou depois, entre quem começou há pelo menos N dias."""
        eligible = [stamps for stamps in times.values() if now - stamps[0] >= timedelta(days=days)]
        returned = sum(1 for stamps in eligible if stamps[-1] - stamps[0] >= timedelta(days=days))
        return ReadingRetention(days=days, eligible=len(eligible), returned=returned)
