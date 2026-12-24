from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from src.config.settings import settings
from src.database.session import get_db
from src.dependencies import get_current_user, require_active_subscription
from src.middlewares.errors import AppError
from src.models import User, UserRole
from src.schemas.common import ApiResponse, MessageResponse, success_response
from src.schemas.reading import (
    ReadingAnswerRequest,
    ReadingAnswerResult,
    ReadingHint,
    ReadingHome,
    ReadingReviewRequest,
    ReadingSkillProgress,
    ReadingStatus,
    ReadingStudentChallenge,
    ReadingTrail,
    ReadingTutorReply,
    ReadingTutorRequest,
)
from src.services.reading_service import ReadingService
from src.services.reading_tutor_service import ReadingTutorService
from src.utils.auth_rate_limit import check_auth_rate_limit


def _require_enabled() -> None:
    if not settings.reading_enabled:
        raise AppError("A área de Leitura ainda não está disponível.", status_code=404, code="reading_disabled")


def reading_student(current_user: User = Depends(require_active_subscription)) -> User:
    _require_enabled()
    if current_user.role != UserRole.ADMIN and current_user.reading_adult_confirmed_at is None:
        raise AppError("Confirme que você tem 18 anos ou mais para participar.", status_code=403, code="reading_adult_required")
    return current_user


router = APIRouter(prefix="/reading", tags=["reading"])


def _status(user: User) -> ReadingStatus:
    return ReadingStatus(enabled=settings.reading_enabled, adult_confirmed=user.reading_adult_confirmed_at is not None)


@router.get("/status", response_model=ApiResponse[ReadingStatus])
def status(current_user: User = Depends(get_current_user)):
    return success_response(_status(current_user))


@router.post("/confirm-adult", response_model=ApiResponse[ReadingStatus])
def confirm_adult(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_enabled()
    current_user.reading_adult_confirmed_at = current_user.reading_adult_confirmed_at or datetime.now(UTC)
    db.add(current_user)
    db.commit()
    return success_response(_status(current_user))


@router.get("/home", response_model=ApiResponse[ReadingHome])
def home(user: User = Depends(reading_student), db: Session = Depends(get_db)):
    return success_response(ReadingService(db).home(user))


@router.get("/trails", response_model=ApiResponse[list[ReadingTrail]])
def trails(user: User = Depends(reading_student), db: Session = Depends(get_db)):
    return success_response(ReadingService(db).trails(user))


@router.get("/progress", response_model=ApiResponse[list[ReadingSkillProgress]])
def progress(user: User = Depends(reading_student), db: Session = Depends(get_db)):
    return success_response(ReadingService(db).progress(user))


@router.get("/challenges/{challenge_id}", response_model=ApiResponse[ReadingStudentChallenge])
def challenge(challenge_id: int, user: User = Depends(reading_student), db: Session = Depends(get_db)):
    return success_response(ReadingService(db).challenge(user, challenge_id))


@router.post("/questions/{question_id}/hint", response_model=ApiResponse[ReadingHint])
def hint(question_id: int, user: User = Depends(reading_student), db: Session = Depends(get_db)):
    return success_response(ReadingHint(hint=ReadingService(db).question(question_id).hint))


@router.post("/questions/{question_id}/answer", response_model=ApiResponse[ReadingAnswerResult])
def answer(
    question_id: int,
    payload: ReadingAnswerRequest,
    user: User = Depends(reading_student),
    db: Session = Depends(get_db),
):
    return success_response(ReadingService(db).answer(user, question_id, payload.answer, payload.used_hint))


@router.post("/questions/{question_id}/tutor", response_model=ApiResponse[ReadingTutorReply])
def tutor(
    question_id: int,
    payload: ReadingTutorRequest,
    user: User = Depends(reading_student),
    db: Session = Depends(get_db),
):
    return success_response(ReadingTutorService(db).guide(user, question_id, payload.answer))


@router.post("/questions/{question_id}/review-request", response_model=ApiResponse[MessageResponse], status_code=201)
def review_request(
    question_id: int,
    payload: ReadingReviewRequest,
    request: Request,
    user: User = Depends(reading_student),
    db: Session = Depends(get_db),
):
    check_auth_rate_limit(request, bucket="reading-review", identifier=user.email)
    ReadingTutorService(db).request_review(user, question_id, payload.message)
    return success_response(MessageResponse(message="Pedido enviado."), "Pedido enviado.")
