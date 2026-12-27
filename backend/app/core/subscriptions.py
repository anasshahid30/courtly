"""Server-authoritative Courtly subscription entitlements."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User, UserSubscription

FREE_LEVELS = (1, 2)
PRO_LEVELS = (3, 4, 5)
ALL_LEVELS = (1, 2, 3, 4, 5)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@dataclass(frozen=True)
class EffectiveSubscription:
    tier: str
    status: str
    starts_at: datetime | None
    expires_at: datetime | None
    source: str
    accessible_level_numbers: tuple[int, ...]
    demo_all_levels: bool = False


def effective_subscription(
    db: Session,
    user: User,
    *,
    now: datetime | None = None,
) -> EffectiveSubscription:
    """Resolve current access without inferring it from scores or progress."""
    row = db.get(UserSubscription, user.id)
    is_guest = user.role == "guest" or bool(getattr(user, "_jwt_claims", {}).get("is_guest"))
    demo_guest = bool(
        is_guest
        and settings.COURTLY_ENV.strip().lower() != "production"
        and settings.DEMO_GUEST_ALL_LEVELS
    )

    if row is None:
        tier, plan_status, starts_at, expires_at, source = "free", "active", None, None, "default_free"
    else:
        starts_at, expires_at = row.starts_at, row.expires_at
        tier, plan_status, source = row.tier.lower(), row.status.lower(), row.source
        now_utc = _utc(now or datetime.now(UTC))
        expiry_utc = _utc(expires_at)
        if tier != "pro" or plan_status != "active" or (expiry_utc is not None and expiry_utc <= now_utc):
            if tier == "pro" and plan_status == "active" and expiry_utc is not None and expiry_utc <= now_utc:
                plan_status = "expired"
            tier = "free"
        elif starts_at is not None and _utc(starts_at) > now_utc:
            tier, plan_status = "free", "scheduled"

    levels = ALL_LEVELS if demo_guest else PRO_LEVELS if tier == "pro" else FREE_LEVELS
    return EffectiveSubscription(
        tier=tier,
        status=plan_status,
        starts_at=starts_at,
        expires_at=expires_at,
        source=source,
        accessible_level_numbers=levels,
        demo_all_levels=demo_guest,
    )


def has_case_entitlement(db: Session, user: User, level_number: int) -> bool:
    return level_number in effective_subscription(db, user).accessible_level_numbers


def guest_allowed_levels() -> tuple[int, ...]:
    if settings.COURTLY_ENV.strip().lower() != "production" and settings.DEMO_GUEST_ALL_LEVELS:
        return ALL_LEVELS
    return FREE_LEVELS


def serialize_subscription(subscription: EffectiveSubscription) -> dict:
    return {
        "tier": subscription.tier,
        "status": subscription.status,
        "starts_at": subscription.starts_at.isoformat() if subscription.starts_at else None,
        "expires_at": subscription.expires_at.isoformat() if subscription.expires_at else None,
        "source": subscription.source,
        "accessible_level_numbers": list(subscription.accessible_level_numbers),
        "demo_all_levels": subscription.demo_all_levels,
    }
