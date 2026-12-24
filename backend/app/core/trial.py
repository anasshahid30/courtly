
from collections.abc import Callable

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.core.audit import audit_event
from app.models import Session as SessionModel
from app.models import Turn, User

# Speaker types allowed in courtroom trial turns
SPEAKER_LEARNER = "learner"
SPEAKER_JUDGE = "judge"
SPEAKER_OPPOSING_COUNSEL = "opposing_counsel"
SPEAKER_WITNESS = "witness"

VALID_SPEAKER_TYPES: set[str] = {
    SPEAKER_LEARNER,
    SPEAKER_JUDGE,
    SPEAKER_OPPOSING_COUNSEL,
    SPEAKER_WITNESS,
}

# Objection types allowed during trial proceedings
OBJECTION_HEARSAY = "hearsay"
OBJECTION_LEADING = "leading"
OBJECTION_RELEVANCE = "relevance"
OBJECTION_SPECULATION = "speculation"
OBJECTION_LACK_OF_FOUNDATION = "lack_of_foundation"
OBJECTION_ARGUMENTATIVE = "argumentative"
OBJECTION_OTHER = "other"

VALID_OBJECTION_TYPES: set[str] = {
    OBJECTION_HEARSAY,
    OBJECTION_LEADING,
    OBJECTION_RELEVANCE,
    OBJECTION_SPECULATION,
    OBJECTION_LACK_OF_FOUNDATION,
    OBJECTION_ARGUMENTATIVE,
    OBJECTION_OTHER,
}

# Objection rulings
RULING_PENDING = "pending"
RULING_SUSTAINED = "sustained"
RULING_OVERRULED = "overruled"

VALID_RULINGS: set[str] = {
    RULING_PENDING,
    RULING_SUSTAINED,
    RULING_OVERRULED,
}

# Stage constraints
MIN_STAGE = 0
MAX_STAGE = 5


def advance_stage(current: int) -> int:
    """
    Advances the trial proceeding to the next stage index, capped at MAX_STAGE (5).
    """
    if current < MAX_STAGE:
        return current + 1
    return MAX_STAGE


def is_session_active(status: str) -> bool:
    """
    Verifies that a trial session is in an active (IN_PROGRESS) state.
    """
    return status.upper() == "IN_PROGRESS"


def get_owned_session(session_id: int, current_user: User | int, db: DbSession) -> SessionModel:
    """
    Retrieves the session, enforcing resource ownership:
    - Returns 404 only if the session does not exist (for any caller).
    - Returns 403 if the session exists but belongs to another user, or if a
      guest token attempts to access a different session or lacks valid binding.

    Anti-enumeration trade-off: returning 403 (rather than 404) for an existing
    but non-owned resource confirms that the id exists. This is an explicit lab
    requirement; the generic message plus audit logging of denied access limit
    the practical enumeration risk.
    """
    if isinstance(current_user, int):
        user = db.get(User, current_user)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found",
            )
    else:
        user = current_user

    session = db.get(SessionModel, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.user_id != user.id:
        audit_event("hearing_access", "denied", resource_id=session_id, reason="not_owner")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )

    claims = getattr(user, "_jwt_claims", None) or getattr(user, "token_payload", None) or {}
    if user.role == "guest" or claims.get("is_guest"):
        bound_session_id = claims.get("session_id")
        if bound_session_id is None or isinstance(bound_session_id, bool):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Guest token is not authorized for this session.",
            )
        try:
            parsed_id = int(bound_session_id)
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Guest token is not authorized for this session.",
            )
        if parsed_id != session.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Guest token is not authorized for this session.",
            )

    return session


def create_turn_atomically(
    db: DbSession,
    session_id: int,
    speaker_type: str,
    stage_index: int,
    text: str,
    max_retries: int = 5,
    on_before_commit: Callable[[DbSession], None] | None = None,
    generation_source: str | None = None,
) -> Turn:
    """
    Atomically inserts a Turn with a monotonically increasing sequence_no per session.
    Handles concurrent IntegrityError collisions on (session_id, sequence_no) by rolling back,
    recalculating the maximum sequence_no, and retrying.
    """
    source = generation_source or ("student" if speaker_type == SPEAKER_LEARNER else "llm")
    if source not in {"student", "llm", "llm_repair", "deterministic_recovery", "legacy"}:
        raise ValueError("Unsupported courtroom turn generation source.")

    for attempt in range(max_retries):
        max_seq = (
            db.query(func.max(Turn.sequence_no))
            .filter(Turn.session_id == session_id)
            .scalar()
        )
        next_seq = (max_seq or 0) + 1
        turn = Turn(
            session_id=session_id,
            sequence_no=next_seq,
            speaker_type=speaker_type,
            stage_index=stage_index,
            text=text,
            generation_source=source,
        )
        try:
            if on_before_commit is not None:
                on_before_commit(db)
            db.add(turn)
            db.commit()
            db.refresh(turn)
            return turn
        except IntegrityError:
            db.rollback()
            if attempt == max_retries - 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Concurrent turn sequence conflict; please retry your submission.",
                )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Concurrent turn sequence conflict; please retry your submission.",
    )
