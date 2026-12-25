from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.database.session import get_db
from src.dependencies import require_admin
from src.models import User
from src.schemas.common import ApiResponse, success_response
from src.schemas.reading_admin import (
    ReadingChallengePayload,
    ReadingChallengeRead,
    ReadingMetrics,
    ReadingSkillPayload,
    ReadingSkillRead,
    ReadingStatusPayload,
    ReadingTextPayload,
    ReadingTextRead,
)
from src.services.reading_admin_service import ReadingAdminService
from src.services.reading_metrics_service import ReadingMetricsService


router = APIRouter(prefix="/admin/reading", tags=["admin-reading"], dependencies=[Depends(require_admin)])


def _challenge(row) -> ReadingChallengeRead:
    return ReadingChallengeRead.model_validate(row, from_attributes=True)


@router.get("/skills", response_model=ApiResponse[list[ReadingSkillRead]])
def list_skills(db: Session = Depends(get_db)):
    return success_response([ReadingSkillRead.model_validate(row) for row in ReadingAdminService(db).skills()])


@router.patch("/skills/{skill_id}", response_model=ApiResponse[ReadingSkillRead])
def update_skill(skill_id: int, payload: ReadingSkillPayload, db: Session = Depends(get_db)):
    return success_response(ReadingSkillRead.model_validate(ReadingAdminService(db).update_skill(skill_id, payload)))


@router.get("/texts", response_model=ApiResponse[list[ReadingTextRead]])
def list_texts(db: Session = Depends(get_db)):
    return success_response([ReadingTextRead.model_validate(row) for row in ReadingAdminService(db).texts()])


@router.post("/texts", response_model=ApiResponse[ReadingTextRead], status_code=201)
def create_text(payload: ReadingTextPayload, db: Session = Depends(get_db)):
    return success_response(ReadingTextRead.model_validate(ReadingAdminService(db).save_text(payload)))


@router.put("/texts/{text_id}", response_model=ApiResponse[ReadingTextRead])
def update_text(text_id: int, payload: ReadingTextPayload, db: Session = Depends(get_db)):
    return success_response(ReadingTextRead.model_validate(ReadingAdminService(db).save_text(payload, text_id)))


@router.get("/challenges", response_model=ApiResponse[list[ReadingChallengeRead]])
def list_challenges(db: Session = Depends(get_db)):
    return success_response([_challenge(row) for row in ReadingAdminService(db).challenges()])


@router.post("/challenges", response_model=ApiResponse[ReadingChallengeRead], status_code=201)
def create_challenge(payload: ReadingChallengePayload, db: Session = Depends(get_db)):
    return success_response(_challenge(ReadingAdminService(db).save_challenge(payload)))


@router.put("/challenges/{challenge_id}", response_model=ApiResponse[ReadingChallengeRead])
def update_challenge(challenge_id: int, payload: ReadingChallengePayload, db: Session = Depends(get_db)):
    return success_response(_challenge(ReadingAdminService(db).save_challenge(payload, challenge_id)))


@router.post("/challenges/{challenge_id}/status", response_model=ApiResponse[ReadingChallengeRead])
def set_status(
    challenge_id: int,
    payload: ReadingStatusPayload,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return success_response(_challenge(ReadingAdminService(db).set_status(challenge_id, payload.status, admin)))


@router.get("/metrics", response_model=ApiResponse[ReadingMetrics])
def metrics(db: Session = Depends(get_db)):
    return success_response(ReadingMetricsService(db).metrics())
