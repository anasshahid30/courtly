from sqlalchemy import create_engine, inspect, text

from app.db import ensure_session_assessment_metadata


def test_hybrid_metadata_migration_is_idempotent_and_preserves_saved_assessment():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE session_criterion_assessments ("
            "id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, criterion_code TEXT NOT NULL, "
            "assessment_status TEXT NOT NULL, score FLOAT, explanation TEXT NOT NULL, "
            "feedback TEXT NOT NULL, evidence_quote TEXT)"
        ))
        connection.execute(text(
            "INSERT INTO session_criterion_assessments "
            "(id, session_id, criterion_code, assessment_status, score, explanation, feedback, evidence_quote) "
            "VALUES (1, 63, 'radical_clarity', 'assessed', 75, 'saved explanation', 'saved feedback', 'saved quote')"
        ))

    ensure_session_assessment_metadata(engine)
    ensure_session_assessment_metadata(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("session_criterion_assessments")}
    assert {"assessment_method", "rubric_version", "behaviour_breakdown_json"} <= columns
    with engine.connect() as connection:
        row = connection.execute(text("SELECT * FROM session_criterion_assessments WHERE id = 1")).mappings().one()
    assert row["explanation"] == "saved explanation"
    assert row["feedback"] == "saved feedback"
    assert row["evidence_quote"] == "saved quote"
    assert row["assessment_method"] == "legacy"
    assert row["rubric_version"] == "legacy"
    assert row["behaviour_breakdown_json"] == "[]"
