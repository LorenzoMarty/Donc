"""Pontos do review da indicação (issue #94)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from src.middlewares.errors import AppError
from src.models import PlanCycle
from src.models.referral import Referral
from src.schemas.admin_subscriptions import AdminReferralsResponse
from src.services.coupon_service import CouponService
from src.services.referral_service import ReferralService
from src.services.subscription_service import SubscriptionService
from tests.unit.test_referral_service import FakeMP, _setup

pytestmark = pytest.mark.unit


def _referred():
    db, (referrer, friend) = _setup("indicador@t.com", "amigo@t.com")
    service = SubscriptionService(db, mp_client=FakeMP())
    code = ReferralService(db).code_for(referrer)
    service.start_checkout(friend, cycle=PlanCycle.MONTHLY, coupon_code=code)
    return db, service, referrer, friend, code


def test_reward_is_claimed_only_once():
    db, _, _, friend, _ = _referred()
    referrals = ReferralService(db)
    assert referrals.reward_on_first_payment(friend.id) is not None
    assert referrals.reward_on_first_payment(friend.id) is None


def test_refund_revokes_unapplied_credit():
    db, _, referrer, friend, _ = _referred()
    referrals = ReferralService(db)
    referrals.reward_on_first_payment(friend.id)
    referrals.revoke_on_refund(friend.id)
    assert referrals.summary(referrer).credits_available == 0


def test_refund_keeps_credit_already_applied():
    db, _, _, friend, _ = _referred()
    referrals = ReferralService(db)
    row = referrals.reward_on_first_payment(friend.id)
    row.reward_applied_at = datetime.now(UTC)
    db.commit()
    referrals.revoke_on_refund(friend.id)
    db.refresh(row)
    assert row.status == "rewarded"


def test_failed_checkout_keeps_pending_referral():
    db, service, _, friend, _ = _referred()
    db.commit()

    def boom(**kwargs):
        raise AppError("MP fora", status_code=502, code="mp_down")

    service.mp_client.create_preapproval = boom
    with pytest.raises(AppError):
        service.start_checkout(friend, cycle=PlanCycle.MONTHLY)
    assert db.scalar(select(Referral).where(Referral.referred_id == friend.id)) is not None


def test_checkout_without_code_discards_pending_referral():
    db, service, _, friend, _ = _referred()
    service.start_checkout(friend, cycle=PlanCycle.MONTHLY)
    assert db.scalar(select(Referral).where(Referral.referred_id == friend.id)) is None


def test_referral_prefix_is_reserved_for_coupons():
    db, _ = _setup("a@t.com")
    with pytest.raises(AppError) as error:
        CouponService(db).create(code="amigo-abc", discount_type="percentage", discount_value=10)
    assert error.value.code == "coupon_code_reserved"


def test_refund_before_the_webhook_blocks_the_reward():
    db, _, _, friend, _ = _referred()
    referrals = ReferralService(db)
    referrals.revoke_on_refund(friend.id)
    assert referrals.reward_on_first_payment(friend.id) is None


def test_admin_overview_accepts_a_revoked_referral():
    db, _, _, friend, _ = _referred()
    referrals = ReferralService(db)
    referrals.revoke_on_refund(friend.id)
    overview = referrals.admin_overview()
    AdminReferralsResponse(**overview)


def test_late_webhook_with_a_stale_read_does_not_reward_twice(monkeypatch):
    """Simula o segundo webhook: ele leu "pendente", mas a linha já foi reivindicada."""
    db, _, _, friend, _ = _referred()
    referrals = ReferralService(db)
    stale = db.scalar(select(Referral).where(Referral.referred_id == friend.id))
    sent = []
    monkeypatch.setattr("src.services.email_service.fire_and_forget", lambda *a, **k: sent.append(1))
    assert referrals.reward_on_first_payment(friend.id) is not None
    monkeypatch.setattr(db, "scalar", lambda *a, **k: stale)
    assert referrals.reward_on_first_payment(friend.id) is None
    assert len(sent) == 1
