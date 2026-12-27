import secrets
import unicodedata
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import account_reference, audit_event
from app.core.case_versions import active_case_slug, is_active_case_for_new_hearing
from app.core.auth_sessions import (
    SESSION_COOKIE_NAME,
    clear_session_cookie,
    create_auth_session,
    csrf_token_for,
    register_bearer_session,
    revoke_user_sessions,
)
from app.core.client_ip import client_ip
from app.core.config import settings
from app.core.password_policy import password_problem
from app.core.rate_limit import (
    check_expensive_rate_limit,
    check_guest_rate_limit,
    check_login_rate_limit,
    check_registration_rate_limit,
    record_failed_login,
    record_guest_creation,
    reset_failed_logins,
)
from app.core.roles import ROLE_GUEST
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.subscriptions import guest_allowed_levels
from app.db import get_db
from app.deps import get_current_user
from app.models import AuthSession, Case, User
from app.models import Session as SessionModel

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
ph = PasswordHasher()
# Verified when an email is unknown so both outcomes cost one Argon2id computation.
_UNKNOWN_ACCOUNT_HASH = ph.hash(secrets.token_urlsafe(32))


def _password_matches(password_hash: str, candidate: str) -> bool:
    try:
        return ph.verify(password_hash, candidate)
    except (VerificationError, InvalidHashError):
        return False


def _require_trusted_origin(request: Request) -> None:
    """Block cross-site sign-in: these routes set a session cookie before a CSRF token exists."""
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins_list:
        audit_event("login_csrf", "blocked")
        raise HTTPException(status_code=403, detail="Untrusted request origin")


def _clean_name(value: str) -> str:
    """Names are shown to AI participants and administrators: one line, no control characters."""
    return " ".join("".join(ch for ch in value if ch.isspace() or unicodedata.category(ch) not in {"Cc", "Cf"}).split())



class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    full_name: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower().strip() if isinstance(v, str) else v

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        value = _clean_name(value)
        if not value:
            raise ValueError("Full name cannot be blank")
        return value


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower().strip() if isinstance(v, str) else v


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = None

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return _clean_name(value) if value is not None else None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> EmailStr | None:
        return value.lower().strip() if isinstance(value, str) else value


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


@router.post("/register", status_code=201)
def register(data: RegisterIn, request: Request, db: Session = Depends(get_db)):
    _require_trusted_origin(request)
    check_registration_rate_limit(client_ip(request))
    email = data.email.lower().strip()
    if problem := password_problem(data.password, email):
        raise HTTPException(status_code=422, detail=problem)
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(email=email, password_hash=ph.hash(data.password), full_name=data.full_name)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered") from exc
    db.refresh(user)
    audit_event("registration", "success", actor_id=user.id)
    from app.core.levels import initialize_user_progress

    initialize_user_progress(db, user.id)
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role}


@router.post("/login")
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    _require_trusted_origin(request)
    email = data.email.lower().strip()
    check_login_rate_limit(email, client_ip(request))

    user = db.query(User).filter(User.email == email).first()
    matches = _password_matches(user.password_hash if user else _UNKNOWN_ACCOUNT_HASH, data.password)
    if user is None or not matches:
        record_failed_login(email)
        audit_event("login", "failure", account_ref=account_reference(email))
        raise HTTPException(status_code=401, detail="Invalid email or password")

    reset_failed_logins(email)
    if ph.check_needs_rehash(user.password_hash):
        user.password_hash = ph.hash(data.password)
        db.commit()
    audit_event("login", "success", actor_id=user.id, actor_role=user.role)
    result = {"token_type": "bearer"}
    # Preserve the established non-browser API contract. Browser fetches are
    # authenticated only by the HttpOnly cookie and receive no bearer secret.
    if request.headers.get("origin"):
        create_auth_session(
            user=user,
            db=db,
            response=response,
            raw_old_session_id=request.cookies.get(SESSION_COOKIE_NAME),
        )
    else:
        expires_at = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        token_id = register_bearer_session(user=user, db=db, expires_at=expires_at)
        result["access_token"] = jwt.encode(
            {"sub": str(user.id), "exp": expires_at, "jti": token_id}, SECRET_KEY, algorithm=ALGORITHM
        )
    return result


@router.get("/csrf")
def get_csrf_token(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    auth_session: AuthSession | None = getattr(current_user, "_auth_session", None)
    raw_session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if auth_session is None or not raw_session_id:
        raise HTTPException(status_code=400, detail="A browser session is required for CSRF token issuance")
    return {"csrf_token": csrf_token_for(raw_session_id)}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    active: AuthSession | None = getattr(current_user, "_auth_session", None) or getattr(
        current_user, "_bearer_session", None
    )
    if active is not None and active.revoked_at is None:
        active.revoked_at = datetime.now(UTC)
        db.commit()
        audit_event("logout", "success")
    clear_session_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me")
def read_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
    }


@router.put("/me")
def update_me(
    data: ProfileUpdateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == ROLE_GUEST:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Guest accounts cannot update a registered profile.")
    fields = data.model_fields_set
    if "full_name" in fields:
        if not data.full_name:
            raise HTTPException(status_code=422, detail="Full name cannot be blank.")
        current_user.full_name = data.full_name
    if "email" in fields:
        if not data.email:
            raise HTTPException(status_code=422, detail="Email cannot be blank.")
        normalized_email = str(data.email).lower().strip()
        existing = db.query(User.id).filter(User.email == normalized_email, User.id != current_user.id).first()
        if existing:
            raise HTTPException(status_code=409, detail="That email address is already in use.")
        if normalized_email != current_user.email:
            check_expensive_rate_limit(current_user.id, "email_change", limit=5, window=timedelta(hours=1))
            audit_event("account_identifier_change", "success")
        current_user.email = normalized_email
    if not fields:
        raise HTTPException(status_code=422, detail="Provide a supported profile field to update.")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="That email address is already in use.") from exc
    db.refresh(current_user)
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
    }


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    data: PasswordChangeIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == ROLE_GUEST:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Guest accounts cannot change account passwords.")
    check_expensive_rate_limit(current_user.id, "password_change", limit=5, window=timedelta(minutes=15))
    if not _password_matches(current_user.password_hash, data.current_password):
        audit_event("password_change", "failure")
        raise HTTPException(status_code=403, detail="Current password is incorrect.")
    if problem := password_problem(data.new_password, current_user.email):
        raise HTTPException(status_code=422, detail=problem)
    current_user.password_hash = ph.hash(data.new_password)
    active: AuthSession | None = getattr(current_user, "_auth_session", None) or getattr(
        current_user, "_bearer_session", None
    )
    revoked = revoke_user_sessions(db, current_user.id, keep_session_id=active.id if active else None)
    db.commit()
    audit_event("password_change", "success", sessions_revoked=revoked)


FOUNDATION_CASE_SLUG = "contract_breach_demo"


class GuestAuthIn(BaseModel):
    case_slug: str = Field(default=FOUNDATION_CASE_SLUG, min_length=1, max_length=100)


class GuestUserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str


class GuestAuthOut(BaseModel):
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int
    session_id: int
    case_slug: str
    level_number: int
    level: int
    status: str
    current_stage: int
    user: GuestUserOut
    guest_id: int
    guest_user: GuestUserOut


@router.post("/guest", response_model=GuestAuthOut, status_code=status.HTTP_201_CREATED)
def create_guest_session(
    request: Request,
    response: Response,
    data: GuestAuthIn | None = None,
    db: Session = Depends(get_db),
):
    """
    Creates an isolated, non-progress-bearing practice session for an available
    fictional learning case. The two-hour JWT is bound to that one session.
    """
    _require_trusted_origin(request)
    remote_ip = client_ip(request)
    check_guest_rate_limit(remote_ip)

    requested_slug = data.case_slug if (data and data.case_slug) else FOUNDATION_CASE_SLUG

    case = (
        db.query(Case)
        .filter(Case.slug == requested_slug)
        .first()
    )
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Practice case '{requested_slug}' is not available.",
        )
    if case.level_number < 1 or case.level_number > 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Practice cases must belong to Levels 1 through 5.",
        )
    if case.level_number not in guest_allowed_levels():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guest practice currently includes Levels 1 and 2. Sign in for your subscription access.",
        )
    if not is_active_case_for_new_hearing(case.slug, case.level_number):
        replacement = active_case_slug(case.level_number)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This case version is preserved for historical sessions. "
                f"New Level {case.level_number} hearings use '{replacement}'."
            ),
        )

    guest_email = f"guest_{uuid.uuid4().hex[:12]}@guest.courtly.internal"
    guest_user = User(
        email=guest_email,
        password_hash=ph.hash(secrets.token_urlsafe(32)),
        full_name="Guest Advocate",
        role=ROLE_GUEST,
    )
    db.add(guest_user)
    db.commit()
    db.refresh(guest_user)

    guest_session = SessionModel(
        user_id=guest_user.id,
        case_slug=case.slug,
        level_number=case.level_number,
        status="IN_PROGRESS",
        current_stage=0,
        created_at=datetime.now(UTC),
    )
    db.add(guest_session)
    db.commit()
    db.refresh(guest_session)

    record_guest_creation(remote_ip)
    audit_event("guest_session", "success", actor_id=guest_user.id)

    expires_in_seconds = 7200
    user_info = {
        "id": guest_user.id,
        "email": guest_user.email,
        "full_name": guest_user.full_name,
        "role": guest_user.role,
    }

    result = {
        "token_type": "bearer",
        "expires_in": expires_in_seconds,
        "session_id": guest_session.id,
        "case_slug": guest_session.case_slug,
        "level_number": guest_session.level_number,
        "level": guest_session.level_number,
        "status": guest_session.status,
        "current_stage": guest_session.current_stage,
        "user": user_info,
        "guest_id": guest_user.id,
        "guest_user": user_info,
    }
    if request.headers.get("origin"):
        create_auth_session(
            user=guest_user,
            db=db,
            response=response,
            raw_old_session_id=request.cookies.get(SESSION_COOKIE_NAME),
            bound_hearing_session_id=guest_session.id,
            absolute_timeout_minutes=120,
        )
    else:
        expires_at = datetime.now(UTC) + timedelta(seconds=expires_in_seconds)
        token_id = register_bearer_session(
            user=guest_user, db=db, expires_at=expires_at, bound_hearing_session_id=guest_session.id
        )
        payload = {
            "sub": str(guest_user.id),
            "role": ROLE_GUEST,
            "is_guest": True,
            "session_id": guest_session.id,
            "case_slug": guest_session.case_slug,
            "exp": expires_at,
            "jti": token_id,
        }
        result["access_token"] = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    return result
