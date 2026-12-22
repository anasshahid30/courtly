"""Subscription plans, current entitlements, and controlled administration."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.audit import audit_event
from app.core.config import settings
from app.core.roles import ROLE_ADMIN
from app.core.subscriptions import effective_subscription, serialize_subscription
from app.db import get_db
from app.deps import get_current_user, require_role
from app.models import User, UserSubscription

router = APIRouter(prefix="/api/v1", tags=["subscriptions"])


class AssignSubscriptionIn(BaseModel):
    tier: Literal["free", "pro"]
    active_days: int | None = Field(default=30, ge=1, le=3650)


def _write_subscription(
    db: Session,
    *,
    user_id: int,
    tier: str,
    active_days: int | None,
    source: str,
    admin_id: int,
) -> UserSubscription:
    row = db.get(UserSubscription, user_id)
    now = datetime.now(UTC)
    if row is None:
        row = UserSubscription(user_id=user_id)
        db.add(row)
    row.tier = tier
    row.status = "active"
    row.starts_at = now
    row.expires_at = now + timedelta(days=active_days) if tier == "pro" and active_days else None
    row.source = source
    row.assigned_by_user_id = admin_id
    row.updated_at = now
    db.commit()
    db.refresh(row)
    audit_event("subscription_change", "success", target_user_id=user_id, tier=tier, source=source, active_days=active_days)
    return row


@router.get("/subscriptions/plans")
def get_plans():
    amount = settings.PRO_PRICE_AMOUNT
    currency = settings.PRO_PRICE_CURRENCY.strip().upper() if settings.PRO_PRICE_CURRENCY else None
    price_configured = amount is not None and currency is not None
    return {
        "plans": [
            {
                "tier": "free",
                "name": "Courtly Free",
                "levels": [1, 2],
                "features": ["Independent Level 1 and Level 2 access", "Saved practice history", "AI courtroom practice"],
                "price": {"amount": 0, "currency": currency} if price_configured else None,
            },
            {
                "tier": "pro",
                "name": "Courtly Pro",
                "levels": [1, 2, 3, 4, 5],
                "features": ["All five practice levels", "Direct access to any entitled case", "Saved practice history"],
                "price": {"amount": amount, "currency": currency} if price_configured else None,
            },
        ],
        "pricing_configured": price_configured,
        "payment_provider_enabled": False,
        "demo_activation_available": (
            settings.COURTLY_ENV.strip().lower() != "production"
            and settings.DEMO_SUBSCRIPTIONS_ENABLED
        ),
    }


@router.get("/subscriptions/me")
def get_my_subscription(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resolved = effective_subscription(db, current_user)
    return serialize_subscription(resolved)


@router.put("/admin/users/{user_id}/subscription")
def assign_user_subscription(
    user_id: int,
    data: AssignSubscriptionIn,
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    if data.tier == "pro" and data.active_days is None:
        raise HTTPException(status_code=422, detail="Pro assignments require a finite active_days value.")
    if db.get(User, user_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    _write_subscription(
        db,
        user_id=user_id,
        tier=data.tier,
        active_days=data.active_days,
        source="admin",
        admin_id=current_admin.id,
    )
    return serialize_subscription(effective_subscription(db, db.get(User, user_id)))


@router.post("/admin/subscriptions/demo-activation")
def activate_demo_subscription(
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    if settings.COURTLY_ENV.strip().lower() == "production" or not settings.DEMO_SUBSCRIPTIONS_ENABLED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo subscription activation is disabled.")
    _write_subscription(
        db,
        user_id=current_admin.id,
        tier="pro",
        active_days=settings.DEMO_SUBSCRIPTION_DAYS,
        source="demo",
        admin_id=current_admin.id,
    )
    return serialize_subscription(effective_subscription(db, current_admin))
