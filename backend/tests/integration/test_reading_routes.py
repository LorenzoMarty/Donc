"""Rotas HTTP da Leitura (#133): portões de acesso, fluxo do admin ao aluno e pedido de revisão."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from src.config.settings import settings
from src.database.session import SessionLocal
from src.dependencies import get_current_user, require_active_subscription
from src.main import app
from src.models import ReadingAttempt, ReadingChallenge, ReadingQuestion, ReadingText, SupportTicket, User, UserRole
from src.utils import auth_rate_limit
from tests.conftest import override_current_user

pytestmark = pytest.mark.integration

BASE = "/api/v1/reading"
ADMIN = "/api/v1/admin/reading"


def _clean() -> None:
    with SessionLocal() as db:
        for model in (ReadingAttempt, ReadingQuestion, ReadingChallenge, ReadingText, SupportTicket):
            db.execute(delete(model))
        for user in db.scalars(select(User)):
            user.reading_adult_confirmed_at = None
        db.commit()


@pytest.fixture(autouse=True)
def reading(monkeypatch):
    monkeypatch.setattr(settings, "reading_enabled", True)
    yield
    _clean()


def _as_admin():
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == UserRole.ADMIN))
        db.expunge(admin)
    return admin


@pytest.fixture()
def admin_session():
    app.dependency_overrides[get_current_user] = _as_admin
    yield
    app.dependency_overrides[get_current_user] = override_current_user


def _publish(client: TestClient) -> int:
    """Cria e publica um desafio pelas rotas do admin; devolve o id da pergunta."""
    app.dependency_overrides[get_current_user] = _as_admin
    try:
        skill = client.get(f"{ADMIN}/skills").json()["data"][0]
        text = client.post(
            f"{ADMIN}/texts",
            json={"title": "Aviso", "body": "A loja fecha às 18h.", "genre": "aviso", "universe": "consumo",
                  "source": "próprio", "license": "próprio"},
        )
        assert text.status_code == 201
        challenge = client.post(
            f"{ADMIN}/challenges",
            json={
                "text_id": text.json()["data"]["id"],
                "title": "Horário",
                "questions": [
                    {"skill_id": skill["id"], "kind": "short", "prompt": "Que horas fecha?", "expected_answer": "Às 18h",
                     "explanation": "Está no aviso.", "hint": "Procure o horário."}
                ],
            },
        )
        assert challenge.status_code == 201
        data = challenge.json()["data"]
        assert client.post(f"{ADMIN}/challenges/{data['id']}/status", json={"status": "published"}).status_code == 200
        return data["questions"][0]["id"]
    finally:
        app.dependency_overrides[get_current_user] = override_current_user


def _confirm(client: TestClient) -> None:
    assert client.post(f"{BASE}/confirm-adult").status_code == 200


def test_disabled_area_is_not_found(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "reading_enabled", False)
    response = client.get(f"{BASE}/home")
    assert (response.status_code, response.json()["error"]) == (404, "reading_disabled")


def test_student_must_confirm_age(client: TestClient):
    response = client.get(f"{BASE}/home")
    assert (response.status_code, response.json()["error"]) == (403, "reading_adult_required")
    _confirm(client)
    assert client.get(f"{BASE}/home").status_code == 200


def test_student_without_subscription_is_blocked(client: TestClient):
    del app.dependency_overrides[require_active_subscription]
    try:
        response = client.get(f"{BASE}/home")
    finally:
        app.dependency_overrides[require_active_subscription] = override_current_user
    assert (response.status_code, response.json()["error"]) == (402, "subscription_required")


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/skills"), ("get", "/texts"), ("get", "/challenges"), ("get", "/metrics"), ("post", "/challenges/1/status")],
)
def test_student_cannot_use_admin_routes(client: TestClient, method: str, path: str):
    response = client.request(method, f"{ADMIN}{path}", json={"status": "published"} if method == "post" else None)
    assert (response.status_code, response.json()["error"]) == (403, "admin_required")


def test_admin_lists_metrics(client: TestClient, admin_session):
    assert client.get(f"{ADMIN}/metrics").status_code == 200


def test_answer_key_is_not_sent_before_the_answer(client: TestClient):
    _publish(client)
    _confirm(client)
    challenge_id = client.get(f"{BASE}/home").json()["data"]["recommended"]["id"]
    body = client.get(f"{BASE}/challenges/{challenge_id}").text
    assert "Que horas fecha?" in body and "Às 18h" not in body and "Está no aviso." not in body


def test_draft_challenge_is_invisible_to_the_student(client: TestClient):
    _publish(client)
    with SessionLocal() as db:
        challenge = db.scalar(select(ReadingChallenge))
        challenge.status = "draft"
        challenge_id = challenge.id
        db.commit()
    _confirm(client)
    assert client.get(f"{BASE}/home").json()["data"]["recommended"] is None
    assert client.get(f"{BASE}/challenges/{challenge_id}").status_code == 404


def test_published_challenge_can_be_answered(client: TestClient):
    question_id = _publish(client)
    _confirm(client)
    home = client.get(f"{BASE}/home").json()["data"]
    assert home["recommended"]["title"] == "Horário"
    response = client.post(f"{BASE}/questions/{question_id}/answer", json={"answer": "18h", "used_hint": False})
    assert response.json()["data"]["expected_answer"] == "Às 18h"


def test_review_request_is_created_and_rate_limited(client: TestClient, monkeypatch):
    question_id = _publish(client)
    _confirm(client)
    monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 1)
    monkeypatch.setattr(auth_rate_limit, "_increment_redis", lambda key, ttl=70: None)
    monkeypatch.setattr(auth_rate_limit, "_memory_counters", {})
    # O contador é por minuto: relógio parado para as duas chamadas caírem no mesmo.
    monkeypatch.setattr(auth_rate_limit.time, "time", lambda: 1_800_000_000.0)
    url = f"{BASE}/questions/{question_id}/review-request"

    assert client.post(url, json={"message": "discordo do gabarito"}).status_code == 201
    with SessionLocal() as db:
        ticket = db.scalars(select(SupportTicket)).one()
        assert "discordo do gabarito" in ticket.message
    second = client.post(url, json={"message": "discordo de novo"})
    assert (second.status_code, second.json()["error"]) == (429, "rate_limit_exceeded")
