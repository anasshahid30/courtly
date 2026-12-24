import hmac
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.audit import audit_event, set_actor
from app.core.auth_sessions import (
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    as_utc,
    bearer_digest,
    csrf_token_for,
    digest_secret,
    set_session_cookie,
    utc_now,
)
from app.core.config import settings
from app.core.roles import ROLE_GUEST
from app.core.security import ALGORITHM, SECRET_KEY
from app.db import get_db
from app.models import AuthSession, User
from app.models import Session as SessionModel

bearer_scheme = HTTPBearer(auto_error=False)


def _require_live_bearer_session(payload: dict, db: Session) -> AuthSession | None:
    """Apply server-side revocation to bearer tokens issued by this API."""
    token_id = payload.get("jti")
    if token_id is None:
        # Signed tokens issued before revocation support carry no id and expire within
        # ACCESS_TOKEN_EXPIRE_MINUTES. Production never accepts them.
        if settings.is_production:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        return None
    row = db.query(AuthSession).filter(AuthSession.session_token_hash == bearer_digest(str(token_id))).first()
    if (
        row is None
        or row.revoked_at is not None
        or utc_now() >= as_utc(row.absolute_expires_at)
        or str(row.user_id) != str(payload.get("sub"))
    ):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return row


def get_current_user(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    raw_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    auth_session: AuthSession | None = None
    bearer_session: AuthSession | None = None
    if credentials is not None:
        try:
            payload = jwt.decode(
                credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
            )
        except jwt.PyJWTError as exc:
            raise HTTPException(status_code=401, detail="Invalid or expired token") from exc
        bearer_session = _require_live_bearer_session(payload, db)
    elif raw_cookie:
        auth_session = db.query(AuthSession).filter(
            AuthSession.session_token_hash == digest_secret(raw_cookie)
        ).first()
        now = utc_now()
        if (
            auth_session is None
            or auth_session.revoked_at is not None
            or now >= as_utc(auth_session.idle_expires_at)
            or now >= as_utc(auth_session.absolute_expires_at)
        ):
            if auth_session is not None and auth_session.revoked_at is None:
                auth_session.revoked_at = now
                db.commit()
            raise HTTPException(status_code=401, detail="Invalid or expired session")

        if request.method.upper() not in {"GET", "HEAD", "OPTIONS", "TRACE"}:
            origin = request.headers.get("origin")
            trusted_origins = set(settings.cors_origins_list)
            if origin and origin not in trusted_origins:
                raise HTTPException(status_code=403, detail="Untrusted request origin")
            supplied_csrf = request.headers.get(CSRF_HEADER_NAME, "")
            expected_csrf = csrf_token_for(raw_cookie)
            if not supplied_csrf or not hmac.compare_digest(supplied_csrf, expected_csrf):
                raise HTTPException(status_code=403, detail="Missing or invalid CSRF token")

        now = utc_now()
        absolute_expiry = as_utc(auth_session.absolute_expires_at)
        auth_session.last_seen_at = now
        auth_session.idle_expires_at = min(
            absolute_expiry,
            now + timedelta(minutes=settings.SESSION_IDLE_TIMEOUT_MINUTES),
        )
        db.commit()
        set_session_cookie(response, raw_cookie, auth_session)
        payload = {"sub": str(auth_session.user_id)}
        if auth_session.bound_hearing_session_id is not None:
            payload.update(
                {
                    "role": ROLE_GUEST,
                    "is_guest": True,
                    "session_id": auth_session.bound_hearing_session_id,
                }
            )
    else:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        user_id = int(payload["sub"])
    except (ValueError, TypeError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid token subject")

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    # Verify role claim if present, and ensure guest users always have valid guest role claim
    token_role = payload.get("role")
    if token_role is not None and user.role != token_role:
        raise HTTPException(status_code=401, detail="Invalid token role claim")
    if user.role == ROLE_GUEST and token_role != ROLE_GUEST:
        raise HTTPException(status_code=401, detail="Invalid token role claim")

    user.token_payload = payload
    user._jwt_claims = payload  # type: ignore[attr-defined]
    if auth_session is not None:
        user._auth_session = auth_session  # type: ignore[attr-defined]
    elif bearer_session is not None:
        user._bearer_session = bearer_session  # type: ignore[attr-defined]
    set_actor(user.id, user.role)
    return user


def get_verified_session(
    session_id: int,
    current_user: User,
    db: Session,
) -> SessionModel:
    """
    Retrieves the session, enforcing resource ownership:

    1. A session that does not exist raises HTTP 404 for every caller.
    2. A session that exists but belongs to another user raises HTTP 403 with a
       generic message that does not reveal the resource's contents or owner.
    3. For guest users (ROLE_GUEST), the token must additionally carry a valid
       'session_id' claim matching the requested session; otherwise HTTP 403.

    Authentication failures (missing/expired/revoked session) are handled earlier
    in get_current_user as HTTP 401.

    Anti-enumeration trade-off: returning 403 (rather than 404) for an existing
    but non-owned resource confirms that the id exists. This is an explicit lab
    requirement; the generic message plus audit logging of denied access limit
    the practical enumeration risk.
    """
    session = db.get(SessionModel, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    authorized = session.user_id == current_user.id
    if current_user.role == ROLE_GUEST:
        payload = getattr(current_user, "token_payload", None) or {}
        bound_session_id = payload.get("session_id")
        bound_ok = False
        if bound_session_id is not None and not isinstance(bound_session_id, bool):
            try:
                bound_ok = int(bound_session_id) == session_id
            except (ValueError, TypeError):
                bound_ok = False
        authorized = authorized and bound_ok

    if not authorized:
        audit_event("hearing_access", "denied", resource_id=session_id, reason="not_owner")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    return session


def require_role(*roles: str):
    """
    FastAPI dependency factory enforcing that the authenticated user
    possesses at least one of the specified roles. Raises HTTP 403 otherwise.
    """
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Forbidden: user role '{current_user.role}' does not have sufficient permissions.",
            )
        return current_user

    return role_checker


def get_llm_service():
    """
    FastAPI dependency returning the configured LLM client instance.
    """
    from app.core.llm import get_llm_client

    return get_llm_client()


def get_evaluator_llm_service():
    """Return the optionally separate model used only for rubric evaluation."""
    from app.core.llm import get_llm_client

    return get_llm_client(agent="evaluator")


def get_context_service():
    """
    FastAPI dependency returning the CourtroomContextService instance.
    """
    from app.core.context import CourtroomContextService

    return CourtroomContextService()


def get_judge_service():
    """
    FastAPI dependency returning the JudgeService instance.
    """
    from app.core.judge.service import JudgeService

    return JudgeService()


def get_opposing_counsel_service():
    """
    FastAPI dependency returning the OpposingCounselService instance.
    """
    from app.core.opposing_counsel.service import OpposingCounselService

    return OpposingCounselService()


def get_witness_service():
    """
    FastAPI dependency returning the WitnessService instance.
    """
    from app.core.witness.service import WitnessService

    return WitnessService()


def get_orchestrator_service():
    """
    FastAPI dependency returning the CourtroomOrchestratorService instance.
    """
    from app.core.orchestration.service import CourtroomOrchestratorService

    return CourtroomOrchestratorService()
