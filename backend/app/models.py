from datetime import UTC, datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20), default="learner")


class AuthSession(Base):
    """Opaque browser session; only digests of session and CSRF secrets are stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    bound_hearing_session_id: Mapped[int | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    idle_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserSubscription(Base):
    """Current entitlement record; absent rows represent the default Free plan."""

    __tablename__ = "user_subscriptions"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    tier: Mapped[str] = mapped_column(String(16), default="free")
    status: Mapped[str] = mapped_column(String(20), default="active")
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="default")
    assigned_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )


class Level(Base):
    __tablename__ = "levels"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(100))
    pass_threshold: Mapped[int] = mapped_column(Integer, default=85)
    certificate_threshold: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    jurisdiction: Mapped[str] = mapped_column(String(100))
    domain_slug: Mapped[str] = mapped_column(String(100), index=True)
    level_number: Mapped[int] = mapped_column(Integer, index=True)
    case_json: Mapped[str] = mapped_column(Text)


class LevelProgress(Base):
    __tablename__ = "level_progress"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    level_number: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(50), default="NOT_STARTED")  # NOT_STARTED, IN_PROGRESS, PASSED
    best_score: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    case_slug: Mapped[str] = mapped_column(String(100), index=True)
    level_number: Mapped[int] = mapped_column(Integer, index=True)
    student_role: Mapped[str] = mapped_column(
        String(100), default="Claimant Counsel", server_default="Claimant Counsel"
    )
    status: Mapped[str] = mapped_column(String(50), default="IN_PROGRESS")  # IN_PROGRESS or COMPLETED
    current_stage: Mapped[int] = mapped_column(Integer, default=0)  # 0 to 5
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )


class SessionScore(Base):
    __tablename__ = "session_scores"
    __table_args__ = (
        UniqueConstraint("session_id", "criterion_code", name="uq_session_score_criterion"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    criterion_code: Mapped[str] = mapped_column(String(100), index=True)
    score: Mapped[float] = mapped_column(Float)
    explanation: Mapped[str] = mapped_column(Text, default="")


class SessionCriterionAssessment(Base):
    """Persist all rubric criteria, including criteria without a defensible score."""
    __tablename__ = "session_criterion_assessments"
    __table_args__ = (
        UniqueConstraint("session_id", "criterion_code", name="uq_session_criterion_assessment"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    criterion_code: Mapped[str] = mapped_column(String(100), index=True)
    assessment_status: Mapped[str] = mapped_column(String(40))
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, default="")
    feedback: Mapped[str] = mapped_column(Text, default="")
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment_method: Mapped[str] = mapped_column(
        String(40), default="legacy", server_default="legacy", nullable=False
    )
    rubric_version: Mapped[str] = mapped_column(
        String(100), default="legacy", server_default="legacy", nullable=False
    )
    behaviour_breakdown_json: Mapped[str] = mapped_column(
        Text, default="[]", server_default="[]", nullable=False
    )


class Turn(Base):
    __tablename__ = "turns"
    __table_args__ = (
        UniqueConstraint("session_id", "sequence_no", name="uq_session_turn_seq"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    sequence_no: Mapped[int] = mapped_column(Integer)
    speaker_type: Mapped[str] = mapped_column(String(50))  # learner, judge, opposing_counsel, witness
    stage_index: Mapped[int] = mapped_column(Integer, default=0)  # 0 to 5
    text: Mapped[str] = mapped_column(Text)
    generation_source: Mapped[str] = mapped_column(
        String(40), default="legacy", server_default="legacy", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )


class ClientConsultationExchange(Base):
    """Pretrial client interview data, intentionally separate from courtroom turns."""

    __tablename__ = "client_consultation_exchanges"
    __table_args__ = (
        UniqueConstraint("session_id", "exchange_no", name="uq_client_consultation_sequence"),
        UniqueConstraint("session_id", "request_id", name="uq_client_consultation_request"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    exchange_no: Mapped[int] = mapped_column(Integer)
    request_id: Mapped[str] = mapped_column(String(64))
    client_name: Mapped[str] = mapped_column(String(255))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )


class Objection(Base):
    __tablename__ = "objections"
    __table_args__ = (
        Index(
            "uq_session_pending_objection",
            "session_id",
            unique=True,
            sqlite_where=text("ruling = 'pending'"),
            postgresql_where=text("ruling = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    turn_id: Mapped[int] = mapped_column(ForeignKey("turns.id"), index=True)
    objection_type: Mapped[str] = mapped_column(String(50))  # hearsay, leading, relevance, speculation, argumentative, other
    grounds: Mapped[str] = mapped_column(Text)
    ruling: Mapped[str] = mapped_column(String(50), default="pending")  # pending, sustained, overruled
    reasoning: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )


class PresentedEvidence(Base):
    __tablename__ = "presented_evidence"
    __table_args__ = (
        UniqueConstraint("session_id", "evidence_id", name="uq_session_evidence"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    evidence_id: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(255))
    presented_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )


class Certificate(Base):
    __tablename__ = "certificates"
    __table_args__ = (UniqueConstraint("user_id", name="uq_certificate_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    score: Mapped[float] = mapped_column(Float)
    verification_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )


class ContactMessage(Base):
    """Public contact-form submission, readable only by administrators."""

    __tablename__ = "contact_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), index=True)
    subject: Mapped[str] = mapped_column(String(60), default="general_enquiry")
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new, handled
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        index=True,
    )


class Appeal(Base):
    __tablename__ = "appeals"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    reason: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(50), default="open")  # open, upheld, rejected
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )


class EvaluationJob(Base):
    """Durable record of one asynchronous evaluation of a hearing transcript.

    One row per session (unique) lets the server resume an interrupted
    evaluation after a restart and report genuine per-criterion progress
    without ever starting a duplicate run or inventing a score. The row holds
    progress only; the validated results live in SessionCriterionAssessment /
    SessionScore exactly as the synchronous path wrote them.
    """

    __tablename__ = "evaluation_jobs"
    __table_args__ = (
        UniqueConstraint("session_id", name="uq_evaluation_job_session"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # queued -> running -> succeeded | failed
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    evaluation_mode: Mapped[str] = mapped_column(String(40), default="legacy")
    early_evaluation: Mapped[bool] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    criteria_total: Mapped[int] = mapped_column(
        Integer, default=8, server_default=text("8"), nullable=False
    )
    criteria_completed: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    current_criterion: Mapped[str | None] = mapped_column(String(100), nullable=True, default=None)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    acknowledged: Mapped[bool] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )
