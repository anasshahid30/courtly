import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.scoring import CRITERION_WEIGHTS
from app.db import SessionLocal
from app.deps import get_evaluator_llm_service
from app.main import app
from app.models import LevelProgress, SessionScore, Turn
from app.models import Session as SessionModel
from app.seed import seed
from tests.scoring_helpers import GroupedEvaluationMockClient

client = TestClient(app)


@pytest.mark.parametrize(
    "payload",
    [
        [
            {"criterion_code": code, "score": 100, "explanation": "forged"}
            for code in CRITERION_WEIGHTS
        ],
        {
            "scores": [
                {"criterion_code": code, "score": 100, "explanation": "forged"}
                for code in CRITERION_WEIGHTS
            ]
        },
        {"scores": "malformed"},
    ],
)
def test_client_submitted_scores_cannot_complete_or_update_progress(payload):
    seed()
    email = f"score-bypass-{uuid.uuid4().hex[:10]}@courtly.dev"
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Score Bypass"},
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/sessions", headers=headers, json={"case_slug": "contract-breach-demo"}
    )
    session_id = created.json()["id"]

    response = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers, json=payload)

    assert response.status_code == 422
    assert "generated server-side" in response.json()["detail"]
    with SessionLocal() as db:
        assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 0
        session = db.get(SessionModel, session_id)
        assert session.status == "IN_PROGRESS"
        progress = (
            db.query(LevelProgress)
            .filter(
                LevelProgress.user_id == registration.json()["id"], LevelProgress.level_number == 1
            )
            .one()
        )
        assert progress.attempts == 0
        assert progress.best_score is None


def test_malformed_score_update_request_is_rejected():
    seed()
    email = f"malformed-score-{uuid.uuid4().hex[:10]}@courtly.dev"
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Malformed Score"},
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    ).json()["access_token"]
    session_id = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_slug": "contract-breach-demo"},
    ).json()["id"]

    response = client.post(
        f"/api/v1/sessions/{session_id}/complete",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        content="{ malformed score update",
    )

    assert response.status_code == 422
    with SessionLocal() as db:
        assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 0
        progress = (
            db.query(LevelProgress)
            .filter(
                LevelProgress.user_id == registration.json()["id"], LevelProgress.level_number == 1
            )
            .one()
        )
        assert progress.attempts == 0


def test_non_owner_cannot_submit_score_update():
    seed()
    owner_email = f"score-owner-{uuid.uuid4().hex[:10]}@courtly.dev"
    stranger_email = f"score-stranger-{uuid.uuid4().hex[:10]}@courtly.dev"
    for email in (owner_email, stranger_email):
        client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123!",
                "full_name": "Score Access Test",
            },
        )
    owner_token = client.post(
        "/api/v1/auth/login", json={"email": owner_email, "password": "StrongPassword123!"}
    ).json()["access_token"]
    stranger_token = client.post(
        "/api/v1/auth/login", json={"email": stranger_email, "password": "StrongPassword123!"}
    ).json()["access_token"]
    session_id = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"case_slug": "contract-breach-demo"},
    ).json()["id"]

    response = client.post(
        f"/api/v1/sessions/{session_id}/complete",
        headers={"Authorization": f"Bearer {stranger_token}"},
        json={"scores": [{"criterion_code": code, "score": 100} for code in CRITERION_WEIGHTS]},
    )

    # Stranger completing an existing session they do not own -> 403 (no scores written).
    assert response.status_code == 403
    with SessionLocal() as db:
        assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 0


def test_final_orchestration_evaluates_persists_and_replays_without_duplicate_progress():
    seed()
    email = f"evaluation-flow-{uuid.uuid4().hex[:10]}@courtly.dev"
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Flow Test"},
    )
    assert registration.status_code == 201
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"}
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/api/v1/sessions", headers=headers, json={"case_slug": "contract-breach-demo"}
    )
    assert created.status_code == 201
    session_id = created.json()["id"]
    with SessionLocal() as db:
        session = db.get(SessionModel, session_id)
        session.current_stage = 5
        participation_turns = [
            (
                1,
                "judge",
                0,
                "The Court opens the preliminary hearing and invites counsel to make submissions.",
            ),
            (
                2,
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
                3,
                "opposing_counsel",
                0,
                "The defense disputes materiality and asks the Court to assess proven loss.",
            ),
            (
                4,
                "learner",
                4,
                (
                    "The delivery record was presented, but its admission status is not recorded, so I do not rely on it as admitted proof. "
                    "I respectfully answer opposing counsel and am ready to address the Court's questions."
                ),
            ),
        ]
        for sequence_no, speaker_type, stage_index, text in participation_turns:
            db.add(
                Turn(
                    session_id=session_id,
                    sequence_no=sequence_no,
                    speaker_type=speaker_type,
                    stage_index=stage_index,
                    text=text,
                )
            )
        db.commit()

    # Final-stage orchestration is the existing authoritative transition to COMPLETED.
    final = client.post(f"/api/v1/sessions/{session_id}/orchestrate", headers=headers, json={})
    assert final.status_code == 200
    assert final.json()["session_completed"] is True
    assert (
        client.get(f"/api/v1/sessions/{session_id}", headers=headers).json()["status"]
        == "COMPLETED"
    )

    evaluator = GroupedEvaluationMockClient()
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        # Invalid grouped AI output persists a factual, unscored report; retry evaluates
        # only unavailable criteria without duplicating transcript turns or score rows.
        evaluator.set_response("not valid JSON")
        unavailable = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert unavailable.status_code == 200
        assert unavailable.json()["assessment_available"] is False
        unavailable_report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
        assert unavailable_report.status_code == 200
        assert unavailable_report.json()["overall_score"] is None
        assert unavailable_report.json()["scored_criteria_count"] == 0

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
        evaluator.set_response(
            json.dumps(
                {
                    "scores": [
                        {
                            "criterion_code": code,
                            "score": 88,
                            "evidence_id": evidence_ids[code],
                            "decision": "assess",
                            "explanation": f"Transcript-based {code} feedback.",
                            "feedback": "Connect the argument to the requested relief.",
                        }
                        for code in CRITERION_WEIGHTS
                    ]
                }
            )
        )
        completed = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert completed.status_code == 200
        assert completed.json()["overall_score"] == 88.0
        assert completed.json()["passed"] is True
        evaluator_prompt = evaluator.call_history[4][1].content
        assert "The deadline was 10 March and delivery was 16 March" in evaluator_prompt
        assert "COURTROOM TRANSCRIPT" in evaluator_prompt

        report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
        assert report.status_code == 200
        assert report.json()["passed"] is True
        assert len(report.json()["criterion_scores"]) == 8
        assert report.json()["criterion_scores"][0]["explanation"].startswith("Transcript-based")
        assert all(
            score["feedback"] == "Connect the argument to the requested relief."
            for score in report.json()["criterion_scores"]
        )
        expected_quotes = [
            "Opposing counsel argues causation is unproved; the agreed delivery dates still answer the separate issue of delay.",
            "I acknowledge the record does not establish the cause of the failed tests or the amount of any loss.",
            "The deadline was 10 March and delivery was 16 March, a six-day delay; the record does not prove the testing failures were caused by that delay.",
            "A proportionate remedy should be limited to any loss supported by evidence; no damages amount is established here.",
            "I will state only what the agreed delivery dates establish and will not infer an unproved amount.",
            "I respectfully answer opposing counsel and am ready to address the Court's questions.",
            "The six-day delay and three failed tests are separate facts, and neither proves the other caused the outcome.",
            "The delivery record was presented, but its admission status is not recorded, so I do not rely on it as admitted proof.",
        ]
        assert all(
            f'Transcript evidence: "{quote}"' in score["explanation"]
            for score, quote in zip(report.json()["criterion_scores"], expected_quotes, strict=True)
        )

        history = client.get("/api/v1/me/sessions", headers=headers)
        assert history.status_code == 200
        assert len(history.json()) == 1
        assert history.json()[0]["session_id"] == session_id
        assert history.json()[0]["overall_score"] == 88.0
        assert history.json()[0]["passed"] is True

        forged_replay = client.post(
            f"/api/v1/sessions/{session_id}/complete",
            headers=headers,
            json={
                "scores": [
                    {"criterion_code": code, "score": 100, "explanation": "forged"}
                    for code in CRITERION_WEIGHTS
                ]
            },
        )
        assert forged_replay.status_code == 422

        replay = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert replay.status_code == 200
        assert replay.json()["overall_score"] == 88.0
        assert (
            len(evaluator.call_history) == 6
        )  # two grouped attempts, then two grouped calls for the retry; replay is stored
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)

    with SessionLocal() as db:
        assert db.query(SessionScore).filter(SessionScore.session_id == session_id).count() == 8
        progress = (
            db.query(LevelProgress)
            .filter(
                LevelProgress.user_id == registration.json()["id"], LevelProgress.level_number == 1
            )
            .one()
        )
        assert progress.status == "PASSED"
        assert progress.best_score == 88.0
        assert progress.attempts == 1
