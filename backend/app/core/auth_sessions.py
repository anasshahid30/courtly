"""Server-backed opaque browser authentication sessions."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AuthSession, User

SESSION_COOKIE_NAME = "courtly_session"
CSRF_HEADER_NAME = "X-CSRF-Token"


def digest_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def csrf_token_for(raw_session_id: str) -> str:
    """Derive an unpredictable synchronizer token bound to one opaque session."""
    digest = hmac.new(
        settings.JWT_SECRET.encode("utf-8"),
        b"courtly-csrf-v1:" + raw_session_id.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def bearer_digest(token_id: str) -> str:
    """Digest a bearer token id in a keyed namespace that no browser cookie value can match."""
    return hmac.new(
        settings.JWT_SECRET.encode("utf-8"), b"courtly-bearer-v1:" + token_id.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def utc_now() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def set_session_cookie(response: Response, raw_session_id: str, session: AuthSession) -> None:
    now = utc_now()
    remaining = max(0, int((as_utc(session.idle_expires_at) - now).total_seconds()))
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session_id,
        max_age=remaining,
        httponly=True,
        secure=bool(settings.SESSION_COOKIE_SECURE),
        samesite="lax",
        path="/api/v1",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=bool(settings.SESSION_COOKIE_SECURE),
        samesite="lax",
        path="/api/v1",
    )


def create_auth_session(
    *,
    user: User,
    db: Session,
    response: Response,
    raw_old_session_id: str | None = None,
    bound_hearing_session_id: int | None = None,
    absolute_timeout_minutes: int | None = None,
) -> AuthSession:
    now = utc_now()
    if raw_old_session_id:
        old = db.query(AuthSession).filter(
            # Revoke whichever account held this browser's cookie, not only the same user.
            AuthSession.session_token_hash == digest_secret(raw_old_session_id),
            AuthSession.revoked_at.is_(None),
        ).first()
        if old is not None:
            old.revoked_at = now

    absolute_minutes = absolute_timeout_minutes or settings.SESSION_ABSOLUTE_TIMEOUT_MINUTES
    raw_session_id = secrets.token_urlsafe(32)
    absolute_expiry = now + timedelta(minutes=absolute_minutes)
    idle_expiry = min(
        absolute_expiry,
        now + timedelta(minutes=settings.SESSION_IDLE_TIMEOUT_MINUTES),
    )
    session = AuthSession(
        user_id=user.id,
        session_token_hash=digest_secret(raw_session_id),
        bound_hearing_session_id=bound_hearing_session_id,
        created_at=now,
        last_seen_at=now,
        idle_expires_at=idle_expiry,
        absolute_expires_at=absolute_expiry,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    set_session_cookie(response, raw_session_id, session)
    return session


def register_bearer_session(
    *, user: User, db: Session, expires_at: datetime, bound_hearing_session_id: int | None = None
) -> str:
    """Record an API bearer token so logout and password changes can revoke it."""
    token_id = secrets.token_urlsafe(24)
    now = utc_now()
    db.add(
        AuthSession(
            user_id=user.id,
            session_token_hash=bearer_digest(token_id),
            bound_hearing_session_id=bound_hearing_session_id,
            created_at=now,
            last_seen_at=now,
            idle_expires_at=expires_at,
            absolute_expires_at=expires_at,
        )
    )
    db.commit()
    return token_id


def revoke_user_sessions(db: Session, user_id: int, *, keep_session_id: int | None = None) -> int:
    """Mark every other live browser session and bearer token of one account revoked (no commit)."""
    query = db.query(AuthSession).filter(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    if keep_session_id is not None:
        query = query.filter(AuthSession.id != keep_session_id)
    return query.update({AuthSession.revoked_at: utc_now()}, synchronize_session=False)
