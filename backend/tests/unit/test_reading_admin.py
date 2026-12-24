from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import src.models  # noqa: F401
from src.database.session import Base
from src.middlewares.errors import AppError
from src.models import ReadingSkill, User, UserRole
from src.routes.admin_reading import router
from src.schemas.reading_admin import ReadingChallengePayload, ReadingQuestionPayload, ReadingSkillPayload, ReadingTextPayload
from src.services.reading_admin_service import ReadingAdminService

pytestmark = pytest.mark.unit


def _setup():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    admin = User(name="a", email="a@t.com", hashed_password="x", role=UserRole.ADMIN)
    skill = ReadingSkill(slug="localizar", name="Localizar", order=1)
    db.add_all([admin, skill])
    db.commit()
    return db, ReadingAdminService(db), admin, skill


def _payload(text_id, skill_id):
    return ReadingChallengePayload(
        text_id=text_id,
        title="Promoção",
        questions=[
            ReadingQuestionPayload(
                skill_id=skill_id,
                kind="choice",
                prompt="Qual expressão apressa?",
                options=[{"key": "a", "text": "Só hoje"}, {"key": "b", "text": "Desconto"}],
                correct_key="a",
                explanation="Cria urgência.",
            )
        ],
    )


def _text(service, **extra):
    return service.save_text(ReadingTextPayload(title="Anúncio", body="Só hoje: 50% de desconto!", genre="anúncio", universe="consumo", **extra))


def test_publish_requires_source_and_license():
    _, service, admin, skill = _setup()
    challenge = service.save_challenge(_payload(_text(service).id, skill.id))
    with pytest.raises(AppError) as error:
        service.set_status(challenge.id, "published", admin)
    assert error.value.code == "reading_license_required"


def test_publish_then_edit_bumps_version_and_returns_to_draft():
    _, service, admin, skill = _setup()
    text = _text(service, source="Texto próprio", license="Próprio")
    challenge = service.save_challenge(_payload(text.id, skill.id))
    assert service.set_status(challenge.id, "published", admin).reviewed_by == admin.id
    unchanged = service.save_challenge(_payload(text.id, skill.id), challenge.id)
    assert (unchanged.status, unchanged.version) == ("published", 1)
    edited = service.save_challenge(_payload(text.id, skill.id).model_copy(update={"title": "Novo"}), challenge.id)
    assert (edited.status, edited.version) == ("draft", 2)


def test_editing_an_archived_challenge_keeps_it_archived():
    _, service, admin, skill = _setup()
    text = _text(service)
    challenge = service.save_challenge(_payload(text.id, skill.id))
    service.set_status(challenge.id, "archived", admin)
    edited = service.save_challenge(_payload(text.id, skill.id).model_copy(update={"title": "Novo"}), challenge.id)
    assert edited.status == "archived"


def test_choice_question_needs_valid_answer_key():
    with pytest.raises(ValidationError):
        ReadingQuestionPayload(skill_id=1, kind="choice", prompt="Pergunta?", options=[], correct_key="a", explanation="porque")


def test_every_admin_route_requires_admin():
    from src.dependencies import require_admin

    assert any(dep.dependency is require_admin for dep in router.dependencies)


def test_skills_are_seeded_on_empty_database():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    service = ReadingAdminService(sessionmaker(bind=engine)())
    assert [skill.slug for skill in service.skills()] == ["localizar", "entender", "examinar", "relacionar", "aplicar"]
    assert len(service.skills()) == 5


@pytest.mark.parametrize("change", [{"body": "Outro corpo de texto."}, {"author": "Outra pessoa"}])
def test_any_text_change_sends_published_challenges_back_to_draft(change):
    _, service, admin, skill = _setup()
    text = _text(service, source="Texto próprio", license="Próprio")
    challenge = service.save_challenge(_payload(text.id, skill.id))
    service.set_status(challenge.id, "published", admin)
    data = {"title": text.title, "body": text.body, "genre": text.genre, "universe": text.universe, "source": text.source, "license": text.license}
    service.save_text(ReadingTextPayload(**{**data, **change}), text.id)
    assert (challenge.status, challenge.version, challenge.reviewed_at) == ("draft", 2, None)


def test_skills_are_editable_data():
    _, service, _, skill = _setup()
    service.update_skill(skill.id, ReadingSkillPayload(name="Achar dados", description="x"))
    assert service.skills()[0].name == "Achar dados"
