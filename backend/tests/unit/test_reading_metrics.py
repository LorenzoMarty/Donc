from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.models import AIInteractionLog, User, UserRole
from src.services import analytics
from src.services.reading_metrics_service import ReadingMetricsService
from tests.unit.test_reading_student import _world

pytestmark = pytest.mark.unit


def test_events_carry_no_personal_data_or_answer_text(monkeypatch):
    sent = []
    monkeypatch.setattr(analytics, "capture", lambda event, user_id, **props: sent.append((event, props)))
    _, service, user, challenges = _world()
    service.answer(user, challenges[0].questions[0].id, "a", False)
    event, props = sent[0]
    assert event == "reading_answered"
    assert set(props) == {"challenge_id", "question_id", "skill_id", "correct", "used_hint", "first_try"}


def test_activation_completion_transfer_and_retention():
    db, service, user, challenges = _world()
    for challenge in challenges[:2]:
        service.answer(user, challenge.questions[0].id, "a", False)
    result = ReadingMetricsService(db).metrics(now=datetime.now(UTC) + timedelta(days=10))
    assert (result.activated_users, result.users_who_completed, result.transfer_users) == (1, 1, 1)
    assert (result.retention[0].eligible, result.retention[0].returned) == (1, 0)
    assert result.retention[1].eligible == 0


def test_tutor_only_cost_is_not_reported_as_zero():
    db, _, user, _ = _world()
    db.add(AIInteractionLog(user_id=user.id, workflow="reading_tutor", agent="x", status="success", cost_micro_usd=500))
    db.commit()
    assert ReadingMetricsService(db).metrics().ai_cost_micro_usd_per_active_user == 500


def test_counts_distinct_students_and_ignores_retries():
    db, service, user, challenges = _world()
    other = User(name="o", email="o@t.com", hashed_password="x", role=UserRole.STUDENT)
    db.add(other)
    db.commit()
    # Erra de primeira e acerta depois: conclui, mas não conta como transferência.
    for challenge in challenges:
        service.answer(user, challenge.questions[0].id, "b", False)
        service.answer(user, challenge.questions[0].id, "a", False)
    service.answer(other, challenges[0].questions[0].id, "a", False)
    for spender, cost in ((user, 300), (user, 300), (other, 100)):
        db.add(AIInteractionLog(user_id=spender.id, workflow="reading_tutor", agent="x", status="success", cost_micro_usd=cost))
    db.commit()

    result = ReadingMetricsService(db).metrics(now=datetime.now(UTC) + timedelta(seconds=1))

    assert (result.activated_users, result.users_who_completed, result.active_users_30d) == (2, 2, 2)
    assert result.transfer_users == 0
    assert result.ai_cost_micro_usd_per_active_user == 350
