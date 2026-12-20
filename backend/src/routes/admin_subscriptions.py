from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.database.session import get_db
from src.dependencies import require_admin
from src.models import DiscountType, User
from src.schemas.admin_subscriptions import (
    AdminSubscriberRead,
    AdminReferralsResponse,
    AdminSubscribersResponse,
    CouponCreateRequest,
    CouponListResponse,
    CouponRead,
    CouponUpdateRequest,
    FunnelResponse,
    ReconciliationIssueRead,
    RefundRead,
)
from src.schemas.common import ApiResponse, success_response
from src.services.admin_subscription_service import AdminSubscriptionService
from src.services.coupon_service import CouponService
from src.services.referral_service import ReferralService
from src.services.funnel_service import FunnelService
from src.services.refund_service import RefundService

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/subscribers", response_model=ApiResponse[AdminSubscribersResponse])
def list_subscribers(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApiResponse[AdminSubscribersResponse]:
    result = AdminSubscriptionService(db).list_subscribers(limit=limit, offset=offset)
    items = [
        AdminSubscriberRead(
            user_id=row.user_id,
            name=row.name,
            email=row.email,
            cycle=row.cycle.value,
            status=row.status.value,
            price_charged_cents=row.price_charged_cents,
            current_period_end=row.current_period_end,
            canceled_at=row.canceled_at,
        )
        for row in result.items
    ]
    return success_response(
        AdminSubscribersResponse(
            items=items,
            total=result.total,
            mrr_cents=result.mrr_cents,
            active_count=result.active_count,
            canceled_30d=result.canceled_30d,
            churn_rate_30d=result.churn_rate_30d,
        )
    )


@router.get("/funnel", response_model=ApiResponse[FunnelResponse])
def funnel(
    days: int = Query(default=30, ge=1, le=180),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApiResponse[FunnelResponse]:
    result = FunnelService(db).metrics(days=days)
    return success_response(FunnelResponse.model_validate(result, from_attributes=True))


@router.post("/subscribers/{user_id}/refund", response_model=ApiResponse[RefundRead])
def refund_subscriber(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApiResponse[RefundRead]:
    refund = RefundService(db).refund_latest_charge(user_id=user_id, admin_user_id=admin.id)
    return success_response(RefundRead.model_validate(refund), "Reembolso realizado e acesso revogado.")


@router.get("/reconciliation", response_model=ApiResponse[list[ReconciliationIssueRead]])
def reconciliation(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> ApiResponse[list[ReconciliationIssueRead]]:
    issues = RefundService(db).reconcile()
    return success_response([ReconciliationIssueRead(**issue.__dict__) for issue in issues])


@router.get("/referrals", response_model=ApiResponse[AdminReferralsResponse])
def referrals_overview(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> ApiResponse[AdminReferralsResponse]:
    return success_response(AdminReferralsResponse(**ReferralService(db).admin_overview()))


@router.post("/referrals/{referral_id}/apply-reward", response_model=ApiResponse[None])
def apply_referral_reward(referral_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> ApiResponse[None]:
    ReferralService(db).mark_reward_applied(referral_id)
    return success_response(None, "Crédito marcado como aplicado.")


@router.get("/coupons", response_model=ApiResponse[CouponListResponse])
def list_coupons(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApiResponse[CouponListResponse]:
    service = CouponService(db)
    items = service.list_all(limit=limit, offset=offset)
    return success_response(
        CouponListResponse(items=[CouponRead.model_validate(item) for item in items], total=service.repository.count_all())
    )


@router.post("/coupons", response_model=ApiResponse[CouponRead], status_code=201)
def create_coupon(
    payload: CouponCreateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApiResponse[CouponRead]:
    coupon = CouponService(db).create(
        code=payload.code,
        discount_type=DiscountType(payload.discount_type),
        discount_value=payload.discount_value,
        valid_from=payload.valid_from,
        valid_until=payload.valid_until,
        max_uses=payload.max_uses,
    )
    return success_response(CouponRead.model_validate(coupon), "Cupom criado.")


@router.patch("/coupons/{coupon_id}", response_model=ApiResponse[CouponRead])
def update_coupon(
    coupon_id: int,
    payload: CouponUpdateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApiResponse[CouponRead]:
    fields = payload.model_dump(exclude_unset=True)
    if "discount_type" in fields:
        fields["discount_type"] = DiscountType(fields["discount_type"])
    coupon = CouponService(db).update(coupon_id, **fields)
    return success_response(CouponRead.model_validate(coupon), "Cupom atualizado.")


@router.post("/coupons/{coupon_id}/deactivate", response_model=ApiResponse[CouponRead])
def deactivate_coupon(
    coupon_id: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ApiResponse[CouponRead]:
    coupon = CouponService(db).deactivate(coupon_id)
    return success_response(CouponRead.model_validate(coupon), "Cupom desativado.")
