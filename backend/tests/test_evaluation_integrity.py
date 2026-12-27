"""Phase 1 evaluation-integrity regressions.

These lock in the rule that a final overall percentage and pass/fail are
awarded only for a complete six-stage hearing with all eight criteria scored.
Incomplete hearings (early completion, or fewer than eight supported scores)
must show "Not available" for the overall score, must not award pass/fail or
progression, and must surface the exact incomplete-hearing message while still
preserving per-criterion formative feedback. This reproduces the session-86
defect where a stage-zero transcript with only two assessed criteria produced a
misleading ~79% headline score.
"""

import uuid

from fastapi.testclient import TestClient

from app.core.scoring import (
    CRITERION_WEIGHTS,
    INCOMPLETE_HEARING_MESSAGE,
    REQUIRED_CRITERIA,
    final_outcome,
    is_session_passed,
)
from app.db import SessionLocal
from app.main import app
from app.models import LevelProgress, SessionCriterionAssessment, SessionScore, Turn
from app.models import Session as SessionModel
from app.seed import seed

client = TestClient(app)


# --------------------------------------------------------------------------- #
# Unit coverage of the single gate.
# --------------------------------------------------------------------------- #
def _rows(scores: dict[str, float], *, status: str = "assessed"):
    return [
        {"criterion_code": code, "score": score, "assessment_status": status}
        for code, score in scores.items()
    ]


def test_final_outcome_awards_score_only_for_complete_non_early_rubric():
    full = {code: 88.0 for code in REQUIRED_CRITERIA}
    overall, passed = final_outcome(_rows(full), early=False)
    assert passed is True
    assert overall == is_session_passed(full)[1]


def test_final_outcome_withholds_score_for_early_even_when_fully_scored():
    full = {code: 88.0 for code in REQUIRED_CRITERIA}
    assert final_outcome(_rows(full), early=True) == (None, None)


def test_final_outcome_withholds_score_for_partial_coverage():
    partial = {"radical_clarity": 75.0, "unshakable_credibility": 85.0}
    assert final_outcome(_rows(partial), early=False) == (None, None)


def test_final_outcome_ignores_unobserved_rows_without_zeroing():
    rows = _rows({code: 80.0 for code in REQUIRED_CRITERIA})
    # Two criteria are present but unobserved (no score) -> not a complete rubric.
    for row in rows[:2]:
        row["assessment_status"] = "not_observed"
        row["score"] = None
    assert final_outcome(rows, early=False) == (None, None)


# --------------------------------------------------------------------------- #
# End-to-end: the session-86 shape.
# --------------------------------------------------------------------------- #
def _register_and_create_session():
    seed()
    email = f"integrity-{uuid.uuid4().hex[:12]}@courtly.dev"
    password = "StrongPassword123!"
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Integrity Check"},
    )
    assert registration.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post("/api/v1/sessions", headers=headers, json={"case_slug": "contract_breach_demo"})
    assert created.status_code == 201
    return registration.json(), created.json()["id"], headers


def _add_eligible_transcript(db, session_id):
    turns = [
        ("judge", 0, "The Court opens the preliminary hearing and invites counsel to make submissions."),
        (
            "learner",
            0,
            "The agreed chronology establishes that delivery was six days late and supports our contractual claim.",
        ),
        ("opposing_counsel", 0, "The defense disputes materiality and asks the Court to assess proven loss."),
        (
            "learner",
            0,
            "I respectfully answer opposing counsel and confine my position to what the agreed delivery dates establish.",
        ),
    ]
    for sequence_no, (speaker_type, stage_index, text) in enumerate(turns, start=1):
        db.add(
            Turn(
                session_id=session_id,
                sequence_no=sequence_no,
                speaker_type=speaker_type,
                stage_index=stage_index,
                text=text,
            )
        )


def _seed_session_86_state(db, session_id):
    """Persist the exact session-86 shape: early completion, two assessed
    criteria at 75/85, the remaining six unobserved with no score."""
    session = db.get(SessionModel, session_id)
    session.status = "EARLY_COMPLETED"
    session.current_stage = 0
    _add_eligible_transcript(db, session_id)
    assessed = {"radical_clarity": 75.0, "unshakable_credibility": 85.0}
    for code in CRITERION_WEIGHTS:
        if code in assessed:
            db.add(
                SessionCriterionAssessment(
                    session_id=session_id,
                    criterion_code=code,
                    assessment_status="assessed",
                    score=assessed[code],
                    explanation=f"Transcript-grounded {code} assessment from the opening submissions.",
                    evidence_quote="delivery was six days late",
                    feedback="Keep anchoring the point to the agreed chronology.",
                )
            )
            db.add(SessionScore(session_id=session_id, criterion_code=code, score=assessed[code],
                                explanation="Saved opening-stage assessment."))
        else:
            db.add(
                SessionCriterionAssessment(
                    session_id=session_id,
                    criterion_code=code,
                    assessment_status="not_assessed",
                    score=None,
                    explanation="The hearing ended before this behaviour could be observed.",
                    evidence_quote=None,
                )
            )
    db.commit()


def test_incomplete_hearing_withholds_final_score_and_uses_exact_message():
    registration, session_id, headers = _register_and_create_session()
    user_id = registration["id"]
    with SessionLocal() as db:
        _seed_session_86_state(db, session_id)

    report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
    assert report.status_code == 200
    rbody = report.json()
    assert rbody["overall_score"] is None
    assert rbody["passed"] is None
    assert rbody["assessment_message"] == INCOMPLETE_HEARING_MESSAGE
    assert rbody["assessment_coverage"] == 2
    assert rbody["scored_criteria_count"] == 2
    # Per-criterion formative feedback is preserved; unobserved criteria are
    # never zeroed.
    items = {item["criterion_code"]: item for item in rbody["criterion_scores"]}
    assert len(items) == 8
    assert items["radical_clarity"]["score"] == 75
    assert items["unshakable_credibility"]["score"] == 85
    unobserved = [c for c in CRITERION_WEIGHTS if c not in {"radical_clarity", "unshakable_credibility"}]
    assert all(items[c]["score"] is None for c in unobserved)
    assert all(items[c]["assessment_status"] != "assessed" for c in unobserved)

    # History mirrors the report: no final percentage, no pass.
    history = client.get("/api/v1/me/sessions", headers=headers)
    record = next(item for item in history.json() if item["session_id"] == session_id)
    assert record["overall_score"] is None
    assert record["passed"] is None
    assert record["completed_early"] is True

    # No progression or attempt is awarded for an incomplete hearing.
    with SessionLocal() as db:
        session = db.get(SessionModel, session_id)
        assert session.status == "EARLY_COMPLETED"
        progress = (
            db.query(LevelProgress)
            .filter(LevelProgress.user_id == user_id, LevelProgress.level_number == 1)
            .one()
        )
        assert progress.attempts == 0
        assert progress.best_score is None
        assert progress.status != "PASSED"
        # Criterion rows persist all eight states; only assessed rows carry a score.
        rows = db.query(SessionCriterionAssessment).filter_by(session_id=session_id).all()
        assert len(rows) == 8
        assert sum(1 for r in rows if r.score is not None) == 2
