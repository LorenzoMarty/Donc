from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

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
