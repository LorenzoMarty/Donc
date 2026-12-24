from __future__ import annotations

import pytest
from sqlalchemy import select

from src.agents.reading_tutor.agent import TutorReply
from src.config.settings import settings
from src.middlewares.errors import AppError
from src.models import AIInteractionLog, SupportTicket
from src.services.reading_tutor_service import ReadingTutorService
from tests.unit.test_reading_student import _world

pytestmark = pytest.mark.unit


def test_without_ai_the_written_hint_is_returned_and_logged(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "")
    db, _, user, challenges = _world()
    reply = ReadingTutorService(db).guide(user, challenges[0].questions[0].id, "acho que é o preço")
    assert (reply.message, reply.from_ai) == ("olhe o prazo", False)
    assert db.scalar(select(AIInteractionLog.workflow)) == "reading_tutor"


def test_reply_that_leaks_the_answer_is_replaced():
    db, _, user, challenges = _world()

    class Leaky:
        def __init__(self):
            from src.agents.base import AgnoAgentRunner

            self.runner = AgnoAgentRunner()

        def guide(self, **kwargs):
            return TutorReply(message="A alternativa CERTA é essa.")

    reply = ReadingTutorService(db, agent=Leaky()).guide(user, challenges[0].questions[0].id, "x")
    assert reply.from_ai is False and "CERTA" not in reply.message


def test_rate_limit_applies(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "ai_rate_limit_per_minute", 1)
    monkeypatch.setattr("src.utils.rate_limit._increment_redis", lambda key: None)
    monkeypatch.setattr("src.utils.rate_limit._memory_counters", {})
    db, _, user, challenges = _world()
    service = ReadingTutorService(db)
    service.guide(user, challenges[0].questions[0].id, "a")
    with pytest.raises(AppError):
        service.guide(user, challenges[0].questions[0].id, "b")


def test_human_review_request_opens_a_support_ticket():
    db, _, user, challenges = _world()
    ReadingTutorService(db).request_review(user, challenges[0].questions[0].id, "discordo do gabarito")
    assert "discordo do gabarito" in db.scalar(select(SupportTicket.message))
