from sqlalchemy import create_engine, inspect, text

from app.db import ensure_session_assessment_feedback, ensure_session_student_role


def test_existing_sessions_receive_a_claimant_default_for_role_migration():
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE sessions (id INTEGER PRIMARY KEY)"))
            connection.execute(text("INSERT INTO sessions (id) VALUES (1)"))

        ensure_session_student_role(engine)
        ensure_session_student_role(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("sessions")}
        assert "student_role" in columns
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT student_role FROM sessions WHERE id = 1")
            ).scalar_one() == "Claimant Counsel"
    finally:
        engine.dispose()


def test_existing_criterion_assessments_receive_feedback_column_without_losing_rows():
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE session_criterion_assessments "
                    "(id INTEGER PRIMARY KEY, criterion_code VARCHAR(100), explanation TEXT)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO session_criterion_assessments (id, criterion_code, explanation) "
                    "VALUES (1, 'radical_clarity', 'The argument was clear.')"
                )
            )

        ensure_session_assessment_feedback(engine)
        ensure_session_assessment_feedback(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("session_criterion_assessments")}
        assert "feedback" in columns
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT criterion_code, explanation, feedback "
                    "FROM session_criterion_assessments WHERE id = 1"
                )
            ).one()
            assert row == ("radical_clarity", "The argument was clear.", "")
    finally:
        engine.dispose()
