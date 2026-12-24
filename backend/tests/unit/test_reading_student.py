from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from src.config.settings import settings
from src.middlewares.errors import AppError
from src.models import ReadingAttempt, User, UserRole
from src.routes.reading import reading_student
from src.schemas.reading_admin import ReadingChallengePayload, ReadingQuestionPayload, ReadingTextPayload
from src.services.reading_service import ReadingService, purge_old_answers
from tests.unit.test_reading_admin import _setup

pytestmark = pytest.mark.unit


def _world(genres=("anúncio", "notícia", "aviso")):
    db, admin_service, admin, skill = _setup()
    user = User(name="s", email="s@t.com", hashed_password="x", role=UserRole.STUDENT)
    db.add(user)
    db.commit()
    challenges = []
    for genre in genres:
        text = admin_service.save_text(
            ReadingTextPayload(title=genre, body="Texto de exemplo longo.", genre=genre, universe="consumo", source="próprio", license="próprio")
        )
        question = ReadingQuestionPayload(
            skill_id=skill.id,
            kind="choice",
            prompt="Qual é a certa?",
            options=[{"key": "a", "text": "certa", "feedback": "isso"}, {"key": "b", "text": "errada", "feedback": "veja o prazo"}],
            correct_key="a",
            hint="olhe o prazo",
            explanation="porque sim",
        )
        challenge = admin_service.save_challenge(ReadingChallengePayload(text_id=text.id, title=genre, questions=[question]))
        challenges.append(admin_service.set_status(challenge.id, "published", admin))
    return db, ReadingService(db), user, challenges


def test_challenge_never_exposes_the_answer_key():
    _, service, user, challenges = _world()
    payload = service.challenge(user, challenges[0].id).model_dump_json()
    assert "correct_key" not in payload and "porque sim" not in payload and "isso" not in payload


def test_first_wrong_answer_hides_explanation_and_retry_does_not_count():
    _, service, user, challenges = _world()
    question = challenges[0].questions[0].id
    first = service.answer(user, question, "b", False)
    assert (first.is_correct, first.explanation, first.can_retry) == (False, "", True)
    assert service.answer(user, question, "a", True).explanation == "porque sim"
    progress = service.progress(user)[0]
    assert (progress.practiced, progress.correct_first_try) == (1, 0)


def test_transfer_needs_correct_answers_in_different_genres():
    _, service, user, challenges = _world()
    for challenge in challenges:
        service.answer(user, challenge.questions[0].id, "a", False)
    assert service.progress(user)[0].level == "transferindo"


def test_same_genre_only_consolidates():
    _, service, user, challenges = _world(genres=("anúncio", "anúncio", "anúncio"))
    for challenge in challenges:
        service.answer(user, challenge.questions[0].id, "a", False)
    assert service.progress(user)[0].level == "consolidando"


def test_home_recommends_unanswered_challenge():
    _, service, user, challenges = _world()
    service.answer(user, challenges[0].questions[0].id, "a", False)
    assert service.home(user).recommended.id != challenges[0].id
    assert len(service.trails(user)[0].challenges) == 3


def test_draft_challenge_is_invisible():
    db, service, user, challenges = _world()
    challenges[0].status = "draft"
    db.commit()
    with pytest.raises(AppError):
        service.challenge(user, challenges[0].id)


def test_gate_requires_flag_and_adult_confirmation(monkeypatch):
    user = User(role=UserRole.STUDENT, reading_adult_confirmed_at=None)
    monkeypatch.setattr(settings, "reading_enabled", False)
    with pytest.raises(AppError) as off:
        reading_student(user)
    assert off.value.code == "reading_disabled"
    monkeypatch.setattr(settings, "reading_enabled", True)
    with pytest.raises(AppError) as minor:
        reading_student(user)
    assert minor.value.code == "reading_adult_required"


def test_retention_blanks_only_open_answers():
    db, service, user, challenges = _world()
    service.answer(user, challenges[0].questions[0].id, "a", False)
    later = datetime.now(UTC) + timedelta(days=settings.reading_answer_retention_days + 1)
    db.add(
        ReadingAttempt(user_id=user.id, question_id=999, challenge_id=1, challenge_version=1, skill_id=1, genre="aviso", answer_text="texto livre")
    )
    db.commit()
    assert purge_old_answers(db, now=later) == 1
    assert list(db.scalars(select(ReadingAttempt.answer_text).order_by(ReadingAttempt.id))) == ["a", ""]


def test_blank_answer_is_rejected_and_not_recorded():
    db, service, user, challenges = _world()
    with pytest.raises(AppError):
        service.answer(user, challenges[0].questions[0].id, "   ", False)
    assert db.scalar(select(ReadingAttempt.id)) is None


def test_unfinished_diagnostic_stays_on_home():
    db, service, user, challenges = _world()
    challenges[1].is_diagnostic = True
    db.commit()
    service.answer(user, challenges[0].questions[0].id, "a", False)
    assert [c.id for c in service.home(user).diagnostic] == [challenges[1].id]
    assert purge_old_answers(db) == 0
