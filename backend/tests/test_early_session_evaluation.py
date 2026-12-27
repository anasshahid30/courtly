import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.scoring import CRITERION_WEIGHTS
from app.db import SessionLocal
from app.deps import get_evaluator_llm_service
from app.main import app
from app.models import LevelProgress, SessionCriterionAssessment, SessionScore, Turn
from app.models import Session as SessionModel
from app.routes.sessions import _evaluation_participation_issues
from app.seed import seed

client = TestClient(app)


def _register_and_create_session():
    seed()
    email = f"early-eval-{uuid.uuid4().hex[:12]}@courtly.dev"
    password = "StrongPassword123!"
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Early Evaluation"},
    )
    assert registration.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"case_slug": "contract_breach_demo"},
    )
    assert created.status_code == 201
    return registration.json()["id"], created.json()["id"], headers


def _valid_rubric():
    evidence_ids = {
        "anticipating_counter_moves": "T01-S02",
        "knowing_when_not_to_fight": "T01-S03",
        "radical_clarity": "T01-S01",
        "commercial_acumen": "T01-S04",
        "unshakable_credibility": "T01-S05",
        "empathy_self_control": "T02-S02",
        "fact_nuance": "T01-S06",
        "evidence_handling": "T02-S01",
    }
    explanations = {
        "anticipating_counter_moves": "Directly answers opposing counsel's causation point while distinguishing delay.",
        "knowing_when_not_to_fight": "Acknowledges unsupported causation and loss amount and narrows the position.",
        "radical_clarity": "States the date-based delay, unresolved testing causation, and an organized request.",
        "commercial_acumen": "Requests a proportionate remedy limited to supported loss, not an invented amount.",
        "unshakable_credibility": "States what the dates show and declines to infer an unproved amount.",
        "empathy_self_control": "Responds respectfully under challenge and remains ready to assist the Court.",
        "fact_nuance": "Separates the delay from the testing failures and does not infer causation.",
        "evidence_handling": "Identifies exhibit status and avoids treating an unadmitted document as proof.",
    }
    return json.dumps(
        {
            "scores": [
                {
                    "criterion_code": code,
                    "score": 78,
                    "evidence_id": evidence_ids[code],
                    "decision": "assess",
                    "explanation": explanations[code],
                    "feedback": "Connect the point to the saved record.",
                }
                for code in CRITERION_WEIGHTS
            ]
        }
    )


def _add_eligible_transcript(db, session_id):
    turns = [
        (
            "judge",
            0,
            "The Court opens the preliminary hearing and invites counsel to make submissions.",
        ),
        (
            "learner",
            0,
            (
                "The deadline was 10 March and delivery was 16 March, a six-day delay; the record does not prove the testing failures were caused by that delay. "
                "Opposing counsel argues causation is unproved; the agreed delivery dates still answer the separate issue of delay. "
                "I acknowledge the record does not establish the cause of the failed tests or the amount of any loss. "
                "A proportionate remedy should be limited to any loss supported by evidence; no damages amount is established here. "
                "I will state only what the agreed delivery dates establish and will not infer an unproved amount. "
                "The six-day delay and three failed tests are separate facts, and neither proves the other caused the outcome."
            ),
        ),
        (
            "opposing_counsel",
            0,
            "The defense disputes materiality and asks the Court to assess proven loss.",
        ),
        (
            "learner",
            0,
            (
                "The delivery record was presented, but its admission status is not recorded, so I do not rely on it as admitted proof. "
                "I respectfully answer opposing counsel and am ready to address the Court's questions."
            ),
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


def test_early_evaluation_accepts_partial_stage_zero_transcript_and_is_retryable():
    from tests.scoring_helpers import GroupedEvaluationMockClient

    user_id, session_id, headers = _register_and_create_session()
    evaluator = GroupedEvaluationMockClient()
    evaluator.set_response("not valid JSON")
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        endpoint = f"/api/v1/sessions/{session_id}/complete"
        with SessionLocal() as db:
            _add_eligible_transcript(db, session_id)
            db.commit()

        unavailable = client.post(endpoint, headers=headers)
        assert unavailable.status_code == 200
        assert unavailable.json()["assessment_available"] is False
        assert unavailable.json()["overall_score"] is None
        unavailable_report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
        assert unavailable_report.status_code == 200
        assert unavailable_report.json()["assessment_available"] is False
        assert unavailable_report.json()["overall_score"] is None
        assert "AI assessment was unavailable" in unavailable_report.json()["assessment_message"]
        with SessionLocal() as db:
            session = db.get(SessionModel, session_id)
            assert session.status == "EARLY_COMPLETED"
            assert db.query(Turn).filter(Turn.session_id == session_id).count() == 4
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 0

        # A failed attempt releases the lock but preserves the transcript; retry
        # evaluates those same saved turns and saves one complete assessment.
        evaluator.set_response(_valid_rubric())
        evaluated = client.post(endpoint, headers=headers)
        assert evaluated.status_code == 200
        assert evaluated.json()["completed_early"] is True
        assert evaluated.json()["completed_stage"] == 0
        assert evaluated.json()["status"] == "EARLY_COMPLETED"

        report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
        assert report.status_code == 200
        assert report.json()["completed_early"] is True
        assert report.json()["completed_stage"] == 0
        assert len(report.json()["criterion_scores"]) == 8
        assert report.json()["provisional"] is True
        assert report.json()["passed"] is None
        # An incomplete hearing never shows a final percentage, even when all
        # eight criteria happened to be assessable from the partial transcript.
        assert report.json()["overall_score"] is None
        assert report.json()["assessment_message"] == (
            "Assessment incomplete. Complete the required hearing stages and provide "
            "sufficient advocacy evidence to receive a final score."
        )
        # Per-criterion formative feedback is still preserved for the student.
        assert all(item["score"] == 78 for item in report.json()["criterion_scores"])

        history = client.get("/api/v1/me/sessions", headers=headers)
        record = next(item for item in history.json() if item["session_id"] == session_id)
        assert record["status"] == "COMPLETED"
        assert record["completed_early"] is True
        assert record["overall_score"] is None
        assert record["passed"] is None

        replay = client.post(endpoint, headers=headers)
        assert replay.status_code == 200
        assert replay.json()["completed_early"] is True
        assert len(evaluator.call_history) == 6  # two grouped attempts, then a grouped retry; replay is stored
        with SessionLocal() as db:
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 8
            session = db.get(SessionModel, session_id)
            assert session.status == "EARLY_COMPLETED"
            assert db.query(Turn).filter(Turn.session_id == session_id).count() == 4
            progress = (
                db.query(LevelProgress)
                .filter(LevelProgress.user_id == user_id, LevelProgress.level_number == 1)
                .one()
            )
            assert progress.attempts == 0
            assert progress.best_score is None
            assert progress.status == "IN_PROGRESS"
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)


def test_early_report_persists_unobserved_criteria_without_zero_scores():
    from tests.scoring_helpers import GroupedEvaluationMockClient

    user_id, session_id, headers = _register_and_create_session()
    evaluator = GroupedEvaluationMockClient()
    rubric = json.loads(_valid_rubric())
    for item in rubric["scores"]:
        if item["criterion_code"] == "commercial_acumen":
            item.update(
                decision="not_observed",
                score=None,
                evidence_id=None,
                explanation="The stage ended before the student had a reasonable opportunity to address commercial impact.",
            )
        elif item["criterion_code"] == "empathy_self_control":
            item.update(
                decision="insufficient_evidence",
                score=None,
                evidence_id=None,
                explanation="The saved words are insufficient to assess conduct under pressure.",
            )
    evaluator.set_response(json.dumps(rubric))
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        with SessionLocal() as db:
            _add_eligible_transcript(db, session_id)
            db.commit()

        completed = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert completed.status_code == 200
        assert completed.json()["provisional"] is True
        assert completed.json()["passed"] is None

        report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
        assert report.status_code == 200
        items = {item["criterion_code"]: item for item in report.json()["criterion_scores"]}
        assert len(items) == 8
        assert items["commercial_acumen"]["assessment_status"] == "not_observed"
        assert items["commercial_acumen"]["score"] is None
        assert items["commercial_acumen"]["evidence_quote"] is None
        assert items["empathy_self_control"]["assessment_status"] == "insufficient_evidence"
        assert items["empathy_self_control"]["score"] is None
        assert items["empathy_self_control"]["evidence_quote"] is None
        assert all(
            item["evidence_quote"] is not None
            for code, item in items.items()
            if code not in {"commercial_acumen", "empathy_self_control"}
        )
        # An incomplete hearing with unobserved/insufficient criteria never
        # produces a final aggregate percentage; the partial per-criterion
        # results remain visible.
        assert report.json()["overall_score"] is None
        assert report.json()["provisional"] is True
        assert report.json()["passed"] is None
        assert report.json()["assessment_coverage"] == 8
        assert report.json()["scored_criteria_count"] == 6

        with SessionLocal() as db:
            assert db.query(SessionCriterionAssessment).filter(SessionCriterionAssessment.session_id == session_id).count() == 8
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 6
            progress = db.query(LevelProgress).filter(LevelProgress.user_id == user_id, LevelProgress.level_number == 1).one()
            assert progress.attempts == 0
            assert progress.best_score is None
        replay = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert replay.status_code == 200
        with SessionLocal() as db:
            assert db.query(SessionCriterionAssessment).filter(SessionCriterionAssessment.session_id == session_id).count() == 8
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 6
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)


def test_partial_scores_do_not_block_retry_of_not_assessed_criteria():
    from tests.scoring_helpers import GroupedEvaluationMockClient

    user_id, session_id, headers = _register_and_create_session()
    evaluator = GroupedEvaluationMockClient()
    evaluator.set_response(_valid_rubric())
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        with SessionLocal() as db:
            _add_eligible_transcript(db, session_id)
            session = db.get(SessionModel, session_id)
            session.current_stage = 0
            session.status = "EARLY_COMPLETED"
            first_code = next(iter(CRITERION_WEIGHTS))
            db.add(
                SessionCriterionAssessment(
                    session_id=session_id,
                    criterion_code=first_code,
                    assessment_status="assessed",
                    score=72,
                    explanation="Saved criterion assessment with exact transcript evidence.",
                    evidence_quote="The agreed chronology shows delivery was late and supports our contractual claim.",
                )
            )
            db.add(
                SessionScore(
                    session_id=session_id,
                    criterion_code=first_code,
                    score=72,
                    explanation="Saved criterion assessment with exact transcript evidence.",
                )
            )
            for code in CRITERION_WEIGHTS:
                if code == first_code:
                    continue
                db.add(
                    SessionCriterionAssessment(
                        session_id=session_id,
                        criterion_code=code,
                        assessment_status="not_assessed",
                        score=None,
                        explanation="The earlier model response could not be validated; retry this criterion.",
                        evidence_quote=None,
                    )
                )
            db.commit()

        response = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["assessment_coverage"] == 8
        assert response.json()["scored_criteria_count"] == 8
        assert len(evaluator.call_history) == 2
        with SessionLocal() as db:
            assert db.query(SessionCriterionAssessment).filter_by(session_id=session_id).count() == 8
            assert db.query(SessionScore).filter_by(session_id=session_id).count() == 8
            progress = db.query(LevelProgress).filter_by(user_id=user_id, level_number=1).one()
            assert progress.attempts == 0
            assert progress.best_score is None

        replay = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert replay.status_code == 200
        assert len(evaluator.call_history) == 2
        with SessionLocal() as db:
            assert db.query(SessionCriterionAssessment).filter_by(session_id=session_id).count() == 8
            assert db.query(SessionScore).filter_by(session_id=session_id).count() == 8
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)


@pytest.mark.parametrize(
    ("turns", "missing_text"),
    [
        ([], "Judge opening"),
        (["judge", "learner", "opposing_counsel"], "two substantive Student Advocate submissions"),
        (["judge", "learner", "learner"], "Opposing Counsel response"),
    ],
)
def test_insufficient_participation_is_rejected_without_locking_or_scoring(turns, missing_text):
    from tests.scoring_helpers import GroupedEvaluationMockClient

    user_id, session_id, headers = _register_and_create_session()
    evaluator = GroupedEvaluationMockClient()
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        with SessionLocal() as db:
            templates = {
                "judge": (
                    "The Court opens the preliminary hearing and invites counsel to make submissions.",
                    0,
                ),
                "learner": (
                    "The agreed chronology supports our contractual claim for the late delivery.",
                    0,
                ),
                "opposing_counsel": (
                    "The defense disputes materiality and asks the Court to assess proven loss.",
                    0,
                ),
            }
            for sequence_no, speaker_type in enumerate(turns, start=1):
                text, stage = templates[speaker_type]
                db.add(
                    Turn(
                        session_id=session_id,
                        sequence_no=sequence_no,
                        speaker_type=speaker_type,
                        stage_index=stage,
                        text=text,
                    )
                )
            db.commit()

        rejected = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert rejected.status_code == 409
        assert missing_text in rejected.json()["detail"]
        assert evaluator.call_history == []
        assert (
            client.get(f"/api/v1/sessions/{session_id}/report", headers=headers).status_code == 409
        )

        with SessionLocal() as db:
            session = db.get(SessionModel, session_id)
            assert session.status == "IN_PROGRESS"
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 0
            assert (
                db.query(LevelProgress)
                .filter(
                    LevelProgress.user_id == user_id,
                    LevelProgress.level_number == 1,
                    LevelProgress.attempts > 0,
                )
                .count()
                == 0
            )
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)


def test_typed_student_turn_endpoint_and_saved_counsel_turns_meet_eligibility():
    _user_id, session_id, headers = _register_and_create_session()
    with SessionLocal() as db:
        db.add(Turn(
            session_id=session_id,
            sequence_no=1,
            speaker_type="judge",
            stage_index=0,
            text="The Court opens this preliminary hearing and invites counsel to make submissions.",
        ))
        db.add(Turn(
            session_id=session_id,
            sequence_no=2,
            speaker_type="opposing_counsel",
            stage_index=0,
            text="The defense disputes materiality and asks the Court to assess proven loss.",
        ))
        db.commit()

    for text in (
        "The agreed chronology establishes late delivery and supports our contractual claim.",
        "The receiving report records moisture damage and failed quality testing upon arrival.",
    ):
        saved = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers=headers,
            json={"text": text},
        )
        assert saved.status_code == 201
        assert saved.json()["speaker_type"] == "learner"

    with SessionLocal() as db:
        assert _evaluation_participation_issues(db, session_id) == []


def test_pre_stage_five_completed_session_can_be_evaluated_early():
    from tests.scoring_helpers import GroupedEvaluationMockClient

    user_id, session_id, headers = _register_and_create_session()
    evaluator = GroupedEvaluationMockClient()
    evaluator.set_response(_valid_rubric())
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        with SessionLocal() as db:
            session = db.get(SessionModel, session_id)
            session.status = "COMPLETED"
            session.current_stage = 0
            _add_eligible_transcript(db, session_id)
            db.commit()

        completed = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert completed.status_code == 200
        assert completed.json()["completed_early"] is True
        assert completed.json()["completed_stage"] == 0
        # A COMPLETED session that never reached stage five is an incomplete
        # hearing: it is scored provisionally with no final percentage.
        assert completed.json()["overall_score"] is None
        assert completed.json()["passed"] is None
        assert completed.json()["provisional"] is True
        assert len(evaluator.call_history) == 2

        with SessionLocal() as db:
            session = db.get(SessionModel, session_id)
            assert session.status == "EARLY_COMPLETED"
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 8
            progress = (
                db.query(LevelProgress)
                .filter(
                    LevelProgress.user_id == user_id,
                    LevelProgress.level_number == 1,
                )
                .one()
            )
            assert progress.attempts == 0
            assert progress.best_score is None
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)


def test_early_evaluation_timeout_keeps_transcript_and_allows_report_retry():
    from app.core.llm.exceptions import LLMTimeoutError
    from tests.scoring_helpers import GroupedEvaluationMockClient

    _, session_id, headers = _register_and_create_session()
    evaluator = GroupedEvaluationMockClient()
    evaluator.set_error(LLMTimeoutError("bounded evaluation timeout"))
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    endpoint = f"/api/v1/sessions/{session_id}/complete"
    try:
        with SessionLocal() as db:
            _add_eligible_transcript(db, session_id)
            db.commit()

        timed_out = client.post(endpoint, headers=headers)
        assert timed_out.status_code == 200
        assert timed_out.json()["assessment_available"] is False
        timeout_report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
        assert timeout_report.status_code == 200
        assert timeout_report.json()["assessment_available"] is False
        with SessionLocal() as db:
            session = db.get(SessionModel, session_id)
            assert session.status == "EARLY_COMPLETED"
            assert db.query(Turn).filter(Turn.session_id == session_id).count() == 4
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 0

        evaluator.clear_overrides()
        evaluator.set_response(_valid_rubric())
        retried = client.post(endpoint, headers=headers)
        assert retried.status_code == 200
        assert retried.json()["completed_early"] is True
        assert (
            client.get(f"/api/v1/sessions/{session_id}/report", headers=headers).status_code == 200
        )
        with SessionLocal() as db:
            assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 8
            assert db.query(SessionCriterionAssessment).filter(SessionCriterionAssessment.session_id == session_id).count() == 8
            assert db.query(Turn).filter(Turn.session_id == session_id).count() == 4
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)
