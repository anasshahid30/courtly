"""Helpers for exercising the server-owned transcript evaluation path in tests."""

import json

from app.core.llm.base import LLMResponse
from app.core.llm.mock_client import MockLLMClient
from app.core.scoring import REQUIRED_CRITERIA
from app.db import SessionLocal
from app.deps import get_evaluator_llm_service
from app.main import app
from app.models import Session as SessionModel
from app.models import Turn


class GroupedEvaluationMockClient(MockLLMClient):
    """Test double that honors the evaluator's criterion-scoped JSON schema."""

    async def complete_json(
        self, messages, temperature=None, max_tokens=None, timeout_seconds=None, response_schema=None
    ):
        response = await super().complete(messages, temperature, max_tokens, timeout_seconds)
        try:
            payload = json.loads(response.text)
        except (TypeError, json.JSONDecodeError):
            return response

        criterion_schema = (response_schema or {}).get("properties", {}).get("scores", {}).get("items", {})
        allowed_codes = criterion_schema.get("properties", {}).get("criterion_code", {}).get("enum")
        single_code_schema = (response_schema or {}).get("properties", {}).get("criterion_code", {})
        single_code = single_code_schema.get("enum", [])
        if isinstance(payload, dict) and isinstance(payload.get("scores"), list) and allowed_codes:
            payload = {"scores": [item for item in payload["scores"]
                                if isinstance(item, dict) and item.get("criterion_code") in allowed_codes]}
            text = json.dumps(payload)
        elif isinstance(payload, dict) and isinstance(payload.get("scores"), list) and single_code:
            match = next((item for item in payload["scores"]
                          if isinstance(item, dict) and item.get("criterion_code") in single_code), None)
            if match is None:
                return response
            text = json.dumps(match)
        else:
            return response
        return LLMResponse(
            text=text,
            model=response.model,
            role=response.role,
            usage=response.usage,
            is_mock=response.is_mock,
            raw_response=response.raw_response,
        )


def prepare_completed_hearing(session_id: int, score: float = 88.0) -> "GroupedEvaluationMockClient":
    """Persist a representative six-stage transcript and return a mock evaluator.

    Shared setup for the synchronous and asynchronous completion paths; it does
    not POST. The persisted turns include the Judge's opening/final judgment,
    the minimum student participation, and a genuine opposing-counsel response
    required by the evaluator.
    """
    with SessionLocal() as db:
        session = db.get(SessionModel, session_id)
        session.status = "COMPLETED"
        session.current_stage = 5
        if not db.query(Turn).filter(Turn.session_id == session_id).first():
            completed_hearing = [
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
                    4,
                    (
                        "The delivery record was presented, but its admission status is not recorded, so I do not rely on it as admitted proof. "
                        "I respectfully answer opposing counsel and am ready to address the Court's questions."
                    ),
                ),
                (
                    "judge",
                    5,
                    "Having considered the submissions and evidence, the Court now delivers its final judgment.",
                ),
            ]
            db.add_all(
                [
                    Turn(
                        session_id=session_id,
                        sequence_no=sequence_no,
                        speaker_type=speaker_type,
                        stage_index=stage_index,
                        text=text,
                    )
                    for sequence_no, (speaker_type, stage_index, text) in enumerate(
                        completed_hearing, start=1
                    )
                ]
            )
            db.flush()
        student_turn = (
            db.query(Turn)
            .filter(Turn.session_id == session_id, Turn.speaker_type == "learner")
            .order_by(Turn.sequence_no)
            .first()
        )
        if student_turn is None:
            raise AssertionError(
                "Completed-session fixture requires a saved Student Advocate turn."
            )
        db.commit()

    evaluator = GroupedEvaluationMockClient()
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
                        "score": score,
                        "evidence_id": evidence_ids[code],
                        "decision": "assess",
                        "explanation": (
                            f"Exceptional and well-supported {code} performance."
                            if score >= 90
                            else f"Transcript-based {code} assessment."
                        ),
                        "feedback": "Continue grounding the point in the record.",
                    }
                    for code in REQUIRED_CRITERIA
                ]
            }
        )
    )
    return evaluator


def complete_with_server_evaluation(client, token: str, session_id: int, score: float = 88.0):
    """Prepare a completed-hearing transcript and evaluate it server-side (synchronously)."""
    evaluator = prepare_completed_hearing(session_id, score=score)
    previous_override = app.dependency_overrides.get(get_evaluator_llm_service)
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        return client.post(
            f"/api/v1/sessions/{session_id}/complete",
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_evaluator_llm_service, None)
        else:
            app.dependency_overrides[get_evaluator_llm_service] = previous_override


def mark_completed_for_lock_test(session_id: int) -> None:
    """Set up a completed session fixture when a test only checks completed-session locks."""
    with SessionLocal() as db:
        session = db.get(SessionModel, session_id)
        session.status = "COMPLETED"
        session.current_stage = 5
        if not db.query(Turn).filter(Turn.session_id == session_id).first():
            db.add(
                Turn(
                    session_id=session_id,
                    sequence_no=1,
                    speaker_type="learner",
                    stage_index=4,
                    text="Recorded test transcript.",
                )
            )
        db.commit()
