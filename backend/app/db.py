from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

DATABASE_URL = settings.DATABASE_URL
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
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


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
