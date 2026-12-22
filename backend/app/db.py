from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

DATABASE_URL = settings.DATABASE_URL
connect_args = {"check_same_thread": False, "timeout": 15} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)


@event.listens_for(engine, "connect")
def _enforce_sqlite_integrity(dbapi_connection, _record) -> None:
    """SQLite ignores declared foreign keys unless every connection enables them."""
    if engine.dialect.name == "sqlite":
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def ensure_turn_sequence_integrity(target_engine=engine) -> None:
    """
    Backward-compatible migration helper for SQLite/existing databases:
    1. Deduplicates any legacy (session_id, sequence_no) collisions in `turns`.
    2. Ensures the unique index `uq_session_turn_seq` exists on turns(session_id, sequence_no).
    """
    inspector = inspect(target_engine)
    if "turns" not in inspector.get_table_names():
        return

    with target_engine.begin() as conn:
        # Check for duplicate (session_id, sequence_no) pairs
        dup_sessions = conn.execute(
            text(
                "SELECT DISTINCT session_id FROM turns "
                "GROUP BY session_id, sequence_no HAVING COUNT(*) > 1"
            )
        ).fetchall()

        for (sess_id,) in dup_sessions:
            rows = conn.execute(
                text(
                    "SELECT id FROM turns WHERE session_id = :sid "
                    "ORDER BY sequence_no ASC, id ASC"
                ),
                {"sid": sess_id},
            ).fetchall()
            # Offset first to avoid unique index conflicts during re-numbering
            for idx, (turn_id,) in enumerate(rows, start=1):
                conn.execute(
                    text("UPDATE turns SET sequence_no = :seq WHERE id = :tid"),
                    {"seq": -(idx + 100000), "tid": turn_id},
                )
            for idx, (turn_id,) in enumerate(rows, start=1):
                conn.execute(
                    text("UPDATE turns SET sequence_no = :seq WHERE id = :tid"),
                    {"seq": idx, "tid": turn_id},
                )

        # Ensure unique index exists on existing databases created before UniqueConstraint
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("turns")}
        existing_uqs = {uq["name"] for uq in inspector.get_unique_constraints("turns")}
        if "uq_session_turn_seq" not in existing_indexes and "uq_session_turn_seq" not in existing_uqs:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_session_turn_seq "
                    "ON turns (session_id, sequence_no)"
                )
            )

    ensure_objection_integrity(target_engine)


def ensure_turn_generation_source(target_engine=engine) -> None:
    """Add the additive provenance column without rewriting or deleting turns."""
    inspector = inspect(target_engine)
    if "turns" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("turns")}
    if "generation_source" in columns:
        return
    with target_engine.begin() as connection:
        connection.execute(
            text(
                "ALTER TABLE turns ADD COLUMN generation_source "
                "VARCHAR(40) NOT NULL DEFAULT 'legacy'"
            )
        )


def ensure_objection_integrity(target_engine=engine) -> None:
    """
    Backward-compatible migration helper for SQLite/existing databases:
    Ensures the partial unique index `uq_session_pending_objection` exists
    on objections(session_id) WHERE ruling = 'pending'.
    """
    inspector = inspect(target_engine)
    if "objections" not in inspector.get_table_names():
        return

    with target_engine.begin() as conn:
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("objections")}
        if "uq_session_pending_objection" not in existing_indexes:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_session_pending_objection "
                    "ON objections (session_id) WHERE ruling = 'pending'"
                )
            )


def ensure_session_score_integrity(target_engine=engine) -> None:
    """Ensure one persisted score per rubric criterion in each session."""
    inspector = inspect(target_engine)
    if "session_scores" not in inspector.get_table_names():
        return

    with target_engine.begin() as conn:
        duplicates = conn.execute(
            text(
                "SELECT session_id, criterion_code FROM session_scores "
                "GROUP BY session_id, criterion_code HAVING COUNT(*) > 1 LIMIT 1"
            )
        ).first()
        if duplicates:
            raise RuntimeError(
                "Cannot enforce session score uniqueness: duplicate criterion scores already exist. "
                "Resolve the duplicate records before starting Courtly."
            )
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("session_scores")}
        existing_uqs = {uq["name"] for uq in inspector.get_unique_constraints("session_scores")}
        if "uq_session_score_criterion" not in existing_indexes and "uq_session_score_criterion" not in existing_uqs:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_session_score_criterion "
                    "ON session_scores (session_id, criterion_code)"
                )
            )


def ensure_session_assessment_feedback(target_engine=engine) -> None:
    """Add durable criterion coaching text to existing assessment tables."""
    inspector = inspect(target_engine)
    if "session_criterion_assessments" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("session_criterion_assessments")}
    if "feedback" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE session_criterion_assessments "
                "ADD COLUMN feedback TEXT NOT NULL DEFAULT ''"
            )
        )


def ensure_session_assessment_metadata(target_engine=engine) -> None:
    """Add backward-compatible evaluator method, rubric version, and behavior details."""
    inspector = inspect(target_engine)
    if "session_criterion_assessments" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("session_criterion_assessments")}
    columns = (
        ("assessment_method", "VARCHAR(40) NOT NULL DEFAULT 'legacy'"),
        ("rubric_version", "VARCHAR(100) NOT NULL DEFAULT 'legacy'"),
        ("behaviour_breakdown_json", "TEXT NOT NULL DEFAULT '[]'"),
    )
    missing = [(name, declaration) for name, declaration in columns if name not in existing]
    if not missing:
        return
    with target_engine.begin() as conn:
        for name, declaration in missing:
            conn.execute(
                text(f"ALTER TABLE session_criterion_assessments ADD COLUMN {name} {declaration}")
            )


def ensure_session_student_role(target_engine=engine) -> None:
    """Add the selected advocate side to existing sessions without changing old choices."""
    inspector = inspect(target_engine)
    if "sessions" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("sessions")}
    if "student_role" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE sessions ADD COLUMN student_role VARCHAR(100) "
                "NOT NULL DEFAULT 'Claimant Counsel'"
            )
        )


def ensure_certificate_user_integrity(target_engine=engine) -> None:
    """Prevent concurrent claims from issuing multiple certificates to one account."""
    inspector = inspect(target_engine)
    if "certificates" not in inspector.get_table_names():
        return
    indexes = {index["name"] for index in inspector.get_indexes("certificates")}
    constraints = {item["name"] for item in inspector.get_unique_constraints("certificates")}
    if "uq_certificate_user" in indexes or "uq_certificate_user" in constraints:
        return
    with target_engine.begin() as conn:
        duplicate = conn.execute(
            text(
                "SELECT user_id FROM certificates "
                "GROUP BY user_id HAVING COUNT(*) > 1 LIMIT 1"
            )
        ).first()
        if duplicate:
            raise RuntimeError(
                "Cannot enforce one certificate per account: duplicate certificate rows already exist. "
                "No rows were removed; reconcile them after reviewing the verified database backup."
            )
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_certificate_user "
                "ON certificates (user_id)"
            )
        )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
