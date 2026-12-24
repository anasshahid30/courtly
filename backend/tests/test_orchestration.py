"""
Courtroom Simulation Orchestrator Test Suite (Task 5G).

Tests the coordination of AI Judge, Opposing Counsel, and Witness participants
into a single, stage-aware, deterministic courtroom workflow.
"""

import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.orchestration.rules import (
    get_stage_name,
    is_speaker_permitted,
    is_witness_permitted,
    normalize_objection_type,
    resolve_default_witness,
)
from app.core.orchestration.service import CourtroomOrchestratorService
from app.core.rate_limit import clear_all_rate_limits
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.trial import (
    OBJECTION_HEARSAY,
    OBJECTION_RELEVANCE,
    RULING_OVERRULED,
    RULING_PENDING,
    RULING_SUSTAINED,
    SPEAKER_JUDGE,
    SPEAKER_LEARNER,
    SPEAKER_OPPOSING_COUNSEL,
    SPEAKER_WITNESS,
)
from app.db import SessionLocal
from app.main import app
from app.models import Objection, Session, Turn, User
from app.seed import seed

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_test_environment():
    """Ensure database has seeded cases/levels and clear rate limits before each test."""
    seed()
    clear_all_rate_limits()
    yield
    clear_all_rate_limits()


def register_learner(prefix: str = "orch_test") -> tuple[str, int, User]:
    """Helper to register and login a learner, returning (token, user_id, user_instance)."""
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.dev"
    password = "StrongPassword123!"
    full_name = f"Counsel {prefix.capitalize()}"
    reg_res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert reg_res.status_code == 201
    user_id = reg_res.json()["id"]

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    with SessionLocal() as db:
        user = db.get(User, user_id)
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user.token_payload = payload
        return token, user_id, user


def create_session_for_user(token: str, stage: int = 0, student_side: str = "plaintiff_counsel") -> int:
    """Helper to create a session for the authenticated user and optionally set the stage."""
    res = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_slug": "contract-breach-demo", "student_side": student_side},
    )
    assert res.status_code == 201
    session_id = res.json()["id"]

    if stage != 0:
        with SessionLocal() as db:
            session = db.get(Session, session_id)
            session.current_stage = stage
            db.commit()

    return session_id


def create_guest(case_slug: str = "contract_breach_demo") -> dict:
    """Helper to create a guest session."""
    res = client.post("/api/v1/auth/guest", json={"case_slug": case_slug})
    assert res.status_code == 201
    return res.json()


# ===========================================================================
# 1. Deterministic Procedural Rules Unit Tests
# ===========================================================================

def test_rules_stage_names_and_permitted_speakers():
    """Verify stage names and allowed speakers per courtroom stage."""
    assert get_stage_name(0) == "Preliminary Submissions"
    assert get_stage_name(2) == "Examination-in-Chief"
    assert get_stage_name(3) == "Cross-Examination"
    assert get_stage_name(5) == "Judicial Determination"

    # Stage 0: Learner, Opposing Counsel, Judge
    assert is_speaker_permitted(0, SPEAKER_LEARNER) is True
    assert is_speaker_permitted(0, SPEAKER_OPPOSING_COUNSEL) is True
    assert is_speaker_permitted(0, SPEAKER_JUDGE) is True
    assert is_speaker_permitted(0, SPEAKER_WITNESS) is False

    # Stage 2 & 3: Witness permitted
    assert is_witness_permitted(2) is True
    assert is_witness_permitted(3) is True
    assert is_witness_permitted(0) is False
    assert is_witness_permitted(1) is False
    assert is_witness_permitted(4) is False
    assert is_witness_permitted(5) is False

    # Stage 5: Sole speaker is Judge
    assert is_speaker_permitted(5, SPEAKER_JUDGE) is True
    assert is_speaker_permitted(5, SPEAKER_LEARNER) is False
    assert is_speaker_permitted(5, SPEAKER_OPPOSING_COUNSEL) is False


def test_rules_resolve_default_witness():
    """Test default witness resolution for direct vs cross examination."""
    dummy_witnesses = [
        {"id": "wit-1", "name": "Elena Rostova", "role": "Claimant Logistics Manager"},
        {"id": "wit-2", "name": "Marcus Vance", "role": "Defendant Cold Storage Director"},
    ]

    # Stage 2 (Direct) prefers Claimant witness
    w2 = resolve_default_witness(2, dummy_witnesses)
    assert w2 == "wit-1"

    # Stage 3 (Cross) prefers Defendant witness
    w3 = resolve_default_witness(3, dummy_witnesses)
    assert w3 == "wit-2"

    # Non-witness stage returns None
    assert resolve_default_witness(0, dummy_witnesses) is None


def test_rules_objection_normalization():
    """Verify raw objection types are normalized to canonical trial constants."""
    assert normalize_objection_type("hearsay") == OBJECTION_HEARSAY
    assert normalize_objection_type("Irrelevant") == OBJECTION_RELEVANCE
    assert normalize_objection_type("unknown_type") == "other"


# ===========================================================================
# 2. Stage 0 Orchestration Flow (Learner -> Opposing Counsel -> Judge)
# ===========================================================================

def test_orchestration_stage_0_responsive_flow():
    """
    In Stage 0, student submits a preliminary submission.
    Orchestrator generates responsive turns from Opposing Counsel and Presiding Judge.
    """
    token, _user_id, _user = register_learner("stage0")
    session_id = create_session_for_user(token, stage=0)

    # 1. Student submits opening greeting / appearance
    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "May it please the court, my name is Counsel appearing for the Claimant Nova Systems."},
    )
    assert turn_res.status_code == 201
    learner_seq = turn_res.json()["sequence_no"]
    assert learner_seq == 1

    # 2. Call Orchestrator
    orch_res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "May it please the court."},
    )
    assert orch_res.status_code == 200
    data = orch_res.json()

    assert data["session_id"] == session_id
    assert data["current_stage"] == 0
    assert data["current_stage_name"] == "Preliminary Submissions"
    assert len(data["turns_generated"]) >= 1

    # Verify generated turn sequence numbers are strictly monotonic
    for t in data["turns_generated"]:
        assert t["sequence_no"] > learner_seq
        assert t["stage_index"] == 0

    # Verify transcript contains all turns in order
    tr_res = client.get(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"})
    transcript = tr_res.json()
    assert len(transcript) == 1 + len(data["turns_generated"])
    seqs = [t["sequence_no"] for t in transcript]
    assert seqs == sorted(seqs)


def test_call_client_request_is_routed_to_judge_without_inventing_or_activating_a_witness():
    token, _user_id, _user = register_learner("client_rep_request")
    session_id = create_session_for_user(token, stage=0)
    headers = {"Authorization": f"Bearer {token}"}
    begun = client.post(f"/api/v1/sessions/{session_id}/orchestrate", headers=headers, json={"requested_action": "begin"})
    assert begun.status_code == 200
    request = "Your Honour, I would like to call my client to testify."
    saved = client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": request})
    assert saved.status_code == 201

    response = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": request},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["turns_generated"][0]["speaker_type"] == SPEAKER_JUDGE
    judge_text = data["turns_generated"][0]["text"]
    assert "witness examination is not permitted" in judge_text.lower()
    assert "Elena Rostova" in judge_text
    assert "Elena Rostova" in judge_text
    assert all(turn["speaker_type"] != SPEAKER_OPPOSING_COUNSEL for turn in data["turns_generated"])
    transcript = client.get(f"/api/v1/sessions/{session_id}/turns", headers=headers).json()
    assert [turn["speaker_type"] for turn in transcript] == [SPEAKER_JUDGE, SPEAKER_LEARNER, SPEAKER_JUDGE]


@pytest.mark.parametrize(
    ("student_side", "expected_witness"),
    [("plaintiff_counsel", "Elena Rostova"), ("defendant_counsel", "Marcus Vance")],
)
def test_dossier_listed_client_witness_is_invited_and_remains_active_for_direct_questions(student_side, expected_witness):
    token, _user_id, _user = register_learner(f"client_witness_direct_{student_side}")
    session_id = create_session_for_user(token, stage=2, student_side=student_side)
    headers = {"Authorization": f"Bearer {token}"}
    request = "Your Honour, I would like to call my client to testify."
    saved_request = client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": request})
    assert saved_request.status_code == 201
    invitation = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": request},
    )
    assert invitation.status_code == 200
    assert invitation.json()["turns_generated"][0]["speaker_type"] == SPEAKER_JUDGE
    assert expected_witness in invitation.json()["turns_generated"][0]["text"]

    question = "What did you supervise in the procurement process?"
    saved_question = client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": question})
    assert saved_question.status_code == 201
    testimony = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": question},
    )
    assert testimony.status_code == 200
    assert any(turn["speaker_type"] == SPEAKER_WITNESS for turn in testimony.json()["turns_generated"])
    assert any(turn.get("metadata", {}).get("witness_name") == expected_witness for turn in testimony.json()["turns_generated"])


def test_call_client_request_after_testimony_gets_judicial_stage_guidance():
    token, _user_id, _user = register_learner("late_client_rep_request")
    session_id = create_session_for_user(token, stage=5)
    headers = {"Authorization": f"Bearer {token}"}
    request = "May I call the representative of Nova Systems?"
    saved = client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": request})
    assert saved.status_code == 201

    response = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": request},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["turns_generated"][0]["speaker_type"] == SPEAKER_JUDGE
    assert "testimony has concluded" in result["turns_generated"][0]["text"]
    with SessionLocal() as db:
        assert db.get(Session, session_id).status == "IN_PROGRESS"


def test_begin_hearing_persists_one_judge_instruction_and_is_idempotent():
    """A fresh hearing gets one model-generated Judge instruction, even on retry."""
    token, _user_id, _user = register_learner("begin_hearing")
    session_id = create_session_for_user(token, stage=0)
    headers = {"Authorization": f"Bearer {token}"}

    first = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"requested_action": "begin"},
    )
    assert first.status_code == 200
    first_data = first.json()
    assert len(first_data["turns_generated"]) == 1
    assert first_data["turns_generated"][0]["speaker_type"] == SPEAKER_JUDGE
    assert first_data["turns_generated"][0]["text"].strip()

    retry = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"requested_action": "begin"},
    )
    assert retry.status_code == 200
    assert retry.json()["turns_generated"] == []

    transcript = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers=headers,
    )
    assert transcript.status_code == 200
    turns = transcript.json()
    assert len(turns) == 1
    assert turns[0]["speaker_type"] == SPEAKER_JUDGE


def test_begin_hearing_rejects_non_preliminary_stage():
    token, _user_id, _user = register_learner("begin_wrong_stage")
    session_id = create_session_for_user(token, stage=1)
    response = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"requested_action": "begin"},
    )
    assert response.status_code == 409


# ===========================================================================
# 3. Pending Objection Priority Handling
# ===========================================================================

def test_orchestration_pending_objection_resolution():
    """
    When a formal objection is pending in the session, the orchestrator immediately
    directs the Presiding Judge to evaluate and rule upon it before standard turn progression.
    """
    token, _user_id, _user = register_learner("pending_obj")
    session_id = create_session_for_user(token, stage=0)

    # Create a turn and a pending objection
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "The opposing witness told someone in the hallway that the temperature spiked."},
    )

    with SessionLocal() as db:
        first_turn = db.query(Turn).filter(Turn.session_id == session_id).first()
        pending_obj = Objection(
            session_id=session_id,
            turn_id=first_turn.id,
            objection_type=OBJECTION_HEARSAY,
            grounds="Counsel is introducing an out of court hallway statement for the truth of the matter.",
            ruling=RULING_PENDING,
        )
        db.add(pending_obj)
        db.commit()
        obj_id = pending_obj.id

    # Orchestrator should evaluate and resolve the pending objection first
    orch_res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert orch_res.status_code == 200
    data = orch_res.json()

    assert data["objection"] is not None
    assert data["objection"]["id"] == obj_id
    assert data["objection"]["ruling"] in (RULING_SUSTAINED, RULING_OVERRULED)
    assert data["active_speaker"] == SPEAKER_JUDGE

    # Objection in DB is now resolved
    with SessionLocal() as db:
        updated_obj = db.get(Objection, obj_id)
        assert updated_obj.ruling != RULING_PENDING


# ===========================================================================
# 4. Witness Examination in Stages 2 and 3
# ===========================================================================

def test_orchestration_stage_2_examination_in_chief():
    """
    In Stage 2 (Examination-in-Chief), orchestrator queries the Claimant witness (Elena Rostova).
    """
    token, _user_id, _user = register_learner("stage2_wit")
    session_id = create_session_for_user(token, stage=2)

    # Learner asks a direct question
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Ms. Rostova, could you describe what you observed upon cargo arrival?"},
    )

    orch_res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "Could you describe what you observed upon cargo arrival?"},
    )
    assert orch_res.status_code == 200
    data = orch_res.json()

    assert data["current_stage"] == 2
    assert len(data["turns_generated"]) >= 1
    wit_turn = data["turns_generated"][0]
    assert wit_turn["speaker_type"] == SPEAKER_WITNESS
    assert wit_turn["metadata"]["witness_name"] == "Elena Rostova"


def test_orchestration_stage_3_cross_examination():
    """
    In Stage 3 (Cross-Examination), orchestrator queries the Defendant witness (Marcus Vance).
    """
    token, _user_id, _user = register_learner("stage3_wit")
    session_id = create_session_for_user(token, stage=3)

    # Learner asks a cross question
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Mr. Vance, isn't it true that the sensor telemetry was disabled during transit?"},
    )

    orch_res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "Isn't it true that telemetry was disabled?"},
    )
    assert orch_res.status_code == 200
    data = orch_res.json()

    assert data["current_stage"] == 3
    assert len(data["turns_generated"]) >= 1
    wit_turn = data["turns_generated"][0]
    assert wit_turn["speaker_type"] == SPEAKER_WITNESS
    assert wit_turn["metadata"]["witness_name"] == "Marcus Vance"


# ===========================================================================
# 5. Stage 5 Judicial Determination & Trial Conclusion
# ===========================================================================

def test_orchestration_stage_5_final_determination():
    """
    In Stage 5 (Judicial Determination), the Judge speaks exclusively, delivers
    the oral judgment, and marks the trial session as COMPLETED.
    """
    token, _user_id, _user = register_learner("stage5_judge")
    session_id = create_session_for_user(token, stage=5)

    orch_res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert orch_res.status_code == 200
    data = orch_res.json()

    assert data["current_stage"] == 5
    assert data["active_speaker"] == SPEAKER_JUDGE
    assert data["session_completed"] is True
    assert data["is_stage_complete"] is True
    assert len(data["turns_generated"]) == 1
    assert data["turns_generated"][0]["speaker_type"] == SPEAKER_JUDGE

    # Session in DB is now COMPLETED
    with SessionLocal() as db:
        session = db.get(Session, session_id)
        assert session.status == "COMPLETED"


def test_orchestration_completed_session_returns_409():
    """
    Subsequent orchestration calls on an already COMPLETED session return 409 Conflict.
    """
    token, _user_id, _user = register_learner("conflict")
    session_id = create_session_for_user(token, stage=5)

    # 1. Complete session via orchestrator
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 200
    assert res1.json()["session_completed"] is True

    # 2. Second call should return 409 Conflict
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 409
    assert "Cannot orchestrate courtroom proceedings" in res2.json()["detail"]


# ===========================================================================
# 6. Session Ownership & Guest JWT Isolation
# ===========================================================================

def test_orchestration_guest_session_isolation():
    """
    A guest user token bound to session A cannot orchestrate an existing session B (returns 403).
    """
    guest1 = create_guest()
    guest2 = create_guest()

    g1_token = guest1["access_token"]
    g2_session_id = guest2["session_id"]

    # Guest 1 attempts to orchestrate Guest 2's existing session
    res = client.post(
        f"/api/v1/sessions/{g2_session_id}/orchestrate",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={},
    )
    assert res.status_code == 403
    assert "permission" in res.json()["detail"].lower()


def test_orchestration_unauthorized_access():
    """
    Registered user A cannot orchestrate user B's trial session.
    """
    token_a, _user_id_a, _ = register_learner("user_a")
    token_b, _user_id_b, _ = register_learner("user_b")

    session_a = create_session_for_user(token_a, stage=0)

    # User B attempts to access User A's existing session
    res = client.post(
        f"/api/v1/sessions/{session_a}/orchestrate",
        headers={"Authorization": f"Bearer {token_b}"},
        json={},
    )
    assert res.status_code == 403
    assert "permission" in res.json()["detail"].lower()


# ===========================================================================
# 7. Advance Directive in Orchestration
# ===========================================================================

def test_orchestration_advance_action():
    """
    Sending requested_action='advance' advances the courtroom stage before orchestration.
    """
    token, _user_id, _user = register_learner("advance_test")
    session_id = create_session_for_user(token, stage=1)

    res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"requested_action": "advance"},
    )
    assert res.status_code == 200
    data = res.json()

    # Stage should advance from 1 to 2
    assert data["current_stage"] == 2
    assert data["current_stage_name"] == "Examination-in-Chief"


# ===========================================================================
# 8. Task 6B: Backend Reliability & Sequence Integrity
# ===========================================================================

def test_orchestration_duplicate_stage_2_no_duplicate_witness_turn():
    """
    Repeating /orchestrate in Stage 2 without a new learner question
    must NOT generate a duplicate witness response.
    """
    token, _user_id, _user = register_learner("dup_s2")
    session_id = create_session_for_user(token, stage=2)

    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Ms. Rostova, what was the container seal number?"},
    )

    res1 = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "Ms. Rostova, what was the container seal number?"},
    )
    assert res1.status_code == 200
    assert len(res1.json()["turns_generated"]) == 1

    # Immediate duplicate/retry orchestration without new student turn
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "Ms. Rostova, what was the container seal number?"},
    )
    assert res2.status_code == 200
    assert res2.json()["turns_generated"] == []
    assert res2.json()["next_expected_speaker"] == SPEAKER_LEARNER


def test_orchestration_duplicate_stage_3_no_duplicate_witness_turn():
    """
    Repeating /orchestrate in Stage 3 without a new counsel question
    must NOT generate a duplicate witness response.
    """
    token, _user_id, _user = register_learner("dup_s3")
    session_id = create_session_for_user(token, stage=3)

    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Mr. Vance, you ignored the thermal alarm, correct?"},
    )

    res1 = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert res1.status_code == 200
    assert len(res1.json()["turns_generated"]) == 1

    res2 = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert res2.status_code == 200
    assert res2.json()["turns_generated"] == []


def test_turn_sequence_uniqueness_constraint():
    """
    Database-level UniqueConstraint uq_session_turn_seq rejects duplicate (session_id, sequence_no).
    """
    from sqlalchemy.exc import IntegrityError

    token, _user_id, _user = register_learner("uniq_turn")
    session_id = create_session_for_user(token, stage=0)

    with SessionLocal() as db:
        t1 = Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_LEARNER, stage_index=0, text="First")
        db.add(t1)
        db.commit()

        t2 = Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0, text="Duplicate seq")
        db.add(t2)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_create_turn_atomically_retries_on_conflict():
    """
    create_turn_atomically safely allocates monotonic sequence numbers and retries on IntegrityError.
    """
    from app.core.trial import create_turn_atomically

    token, _user_id, _user = register_learner("atomic_turn")
    session_id = create_session_for_user(token, stage=0)

    with SessionLocal() as db:
        t1 = create_turn_atomically(db, session_id, SPEAKER_LEARNER, 0, "Turn 1")
        t2 = create_turn_atomically(db, session_id, SPEAKER_OPPOSING_COUNSEL, 0, "Turn 2")
        t3 = create_turn_atomically(db, session_id, SPEAKER_JUDGE, 0, "Turn 3")

        assert [t1.sequence_no, t2.sequence_no, t3.sequence_no] == [1, 2, 3]


def test_orchestration_witness_id_rejected_in_non_witness_stage():
    """
    Explicitly requesting witness_id in a non-witness stage (e.g. Stage 0) returns 400.
    """
    token, _user_id, _user = register_learner("bad_wit_stage")
    session_id = create_session_for_user(token, stage=0)

    res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1"},
    )
    assert res.status_code == 400
    assert "not permitted" in res.json()["detail"].lower()


def test_orchestration_provider_failure_no_phantom_turn():
    """
    When the LLM provider raises an error, orchestration returns 503/504 and
    persists zero phantom AI turns.
    """
    import asyncio

    from app.core.judge import JudgeService
    from app.core.llm import MockLLMClient
    from app.core.llm.exceptions import LLMTimeoutError
    from app.core.opposing_counsel import OpposingCounselService
    from app.core.witness import WitnessService

    token, _user_id, user = register_learner("prov_fail")
    session_id = create_session_for_user(token, stage=2)

    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Ms. Rostova, please confirm your arrival time."},
    )

    failing_llm = MockLLMClient()
    failing_llm.set_error(LLMTimeoutError("Simulated timeout"))
    orch = CourtroomOrchestratorService(
        judge_service=JudgeService(llm_client=failing_llm),
        opposing_counsel_service=OpposingCounselService(llm_client=failing_llm),
        witness_service=WitnessService(llm_client=failing_llm),
    )

    from fastapi import HTTPException
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(orch.orchestrate_step(session_id, user, db))
        assert exc_info.value.status_code == 504

        turns = db.query(Turn).filter(Turn.session_id == session_id).all()
        assert len(turns) == 1
        assert turns[0].speaker_type == SPEAKER_LEARNER


# ===========================================================================
# 9. Task 6C: Objection Lifecycle Integration & Submission-Loss Prevention
# ===========================================================================

def test_objection_duplicate_pending_returns_409():
    """
    Submitting an identical pending objection on the same turn returns 409 Conflict.
    """
    token, _user_id, _user = register_learner("dup_obj")
    session_id = create_session_for_user(token, stage=0)

    t_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "First submission."},
    )
    turn_id = t_res.json()["id"]

    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "hearsay", "grounds": "Out-of-court statement."},
    )
    assert res1.status_code == 201

    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "hearsay", "grounds": "Duplicate submission."},
    )
    assert res2.status_code == 409


def test_orchestration_pending_objection_preserves_subsequent_student_turn():
    """
    If a pending objection exists on Turn 1 and the student posts a new Turn 2 before
    orchestration runs, Case A rules on the pending objection AND Case B responds to Turn 2
    so the student's new submission is not dropped.
    """
    token, _user_id, _user = register_learner("no_drop")
    session_id = create_session_for_user(token, stage=2)

    t1 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Question 1: Did the driver tell you something?"},
    ).json()

    obj = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": t1["id"], "objection_type": "hearsay", "grounds": "Hearsay statement."},
    ).json()

    t2 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Question 2: Ms. Rostova, what did you personally observe on the seal?"},
    ).json()

    orch_res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert orch_res.status_code == 200
    data = orch_res.json()

    # Both the Judge's objection ruling AND the Witness's response to Turn 2 must be generated
    assert data["objection"] is not None
    assert data["objection"]["id"] == obj["id"]
    assert data["objection"]["ruling"] in (RULING_SUSTAINED, RULING_OVERRULED)
    assert len(data["turns_generated"]) == 2
    assert data["turns_generated"][0]["speaker_type"] == SPEAKER_JUDGE
    assert data["turns_generated"][1]["speaker_type"] == SPEAKER_WITNESS

    # Transcript sequence numbers must be strictly 1, 2, 3, 4
    tr_res = client.get(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"})
    turns = tr_res.json()
    seqs = [t["sequence_no"] for t in turns]
    assert seqs == [1, 2, 3, 4]
    assert turns[1]["id"] == t2["id"]


def test_orchestration_ai_raised_objection_flow():
    """
    When Opposing Counsel raises an objection via objection_raised, the orchestrator
    persists the objection, evaluates it via JudgeService, and returns both turns + objection.
    """
    import asyncio
    import json as py_json

    from app.core.judge import JudgeService
    from app.core.llm import MockLLMClient
    from app.core.opposing_counsel import OpposingCounselService
    from app.core.witness import WitnessService

    token, _user_id, user = register_learner("ai_obj_flow")
    session_id = create_session_for_user(token, stage=0)

    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "An unnamed warehouse clerk told me the cooling unit was broken."},
    )

    opp_llm = MockLLMClient()
    opp_llm.set_response(
        py_json.dumps({
            "spoken_text": "Objection! Counsel is relying on inadmissible hearsay from an unnamed clerk.",
            "advocate_strategy": "exclude_hearsay",
            "objection_raised": "hearsay",
            "next_recommended_speaker": "judge",
        })
    )
    judge_llm = MockLLMClient()
    judge_llm.set_response(
        py_json.dumps({
            "spoken_text": "Objection sustained. Counsel will refrain from relying on unverified hearsay.",
            "procedural_action": "sustain_objection",
            "ruling": "sustained",
            "reasoning": "The statement is an out-of-court assertion offered for its truth.",
            "next_recommended_speaker": "learner",
        })
    )

    orch = CourtroomOrchestratorService(
        judge_service=JudgeService(llm_client=judge_llm),
        opposing_counsel_service=OpposingCounselService(llm_client=opp_llm),
        witness_service=WitnessService(llm_client=MockLLMClient()),
    )

    with SessionLocal() as db:
        result = asyncio.run(orch.orchestrate_step(session_id, user, db))

    assert result.objection is not None
    assert result.objection.objection_type == OBJECTION_HEARSAY
    assert result.objection.ruling == RULING_SUSTAINED
    assert len(result.turns_generated) == 2
    assert result.turns_generated[0].speaker_type == SPEAKER_OPPOSING_COUNSEL
    assert result.turns_generated[1].speaker_type == SPEAKER_JUDGE


def test_orchestration_failed_judge_evaluation_recoverable():
    """
    If Judge evaluation fails on a pending objection, the objection stays pending and
    the subsequent student turn remains intact so a retry succeeds cleanly.
    """
    import asyncio

    from fastapi import HTTPException

    from app.core.judge import JudgeService
    from app.core.llm import MockLLMClient
    from app.core.llm.exceptions import LLMTimeoutError
    from app.core.opposing_counsel import OpposingCounselService
    from app.core.witness import WitnessService

    token, _user_id, user = register_learner("obj_retry")
    session_id = create_session_for_user(token, stage=2)

    t1 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "First question."},
    ).json()
    obj = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": t1["id"], "objection_type": "leading", "grounds": "Leading question."},
    ).json()
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Second question: What did you observe?"},
    )

    failing_judge_llm = MockLLMClient()
    failing_judge_llm.set_error(LLMTimeoutError("Judge timeout"))
    orch_fail = CourtroomOrchestratorService(
        judge_service=JudgeService(llm_client=failing_judge_llm),
        opposing_counsel_service=OpposingCounselService(llm_client=MockLLMClient()),
        witness_service=WitnessService(llm_client=MockLLMClient()),
    )

    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(orch_fail.orchestrate_step(session_id, user, db))
        assert exc_info.value.status_code == 504
        assert db.get(Objection, obj["id"]).ruling == RULING_PENDING

    # Retry via HTTP endpoint (healthy MockLLMClient)
    retry_res = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert retry_res.status_code == 200
    data = retry_res.json()
    assert data["objection"]["ruling"] in (RULING_SUSTAINED, RULING_OVERRULED)
    assert len(data["turns_generated"]) == 2


def test_explicit_out_of_stage_witness_request_is_acknowledged_without_counsel_routing():
    token, _user_id, _user = register_learner("witness_request_preliminary")
    session_id = create_session_for_user(token, stage=1)
    headers = {"Authorization": f"Bearer {token}"}
    submission = "Your Honour, I would like to invite Elena Rostova to testify."
    saved = client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": submission})
    assert saved.status_code == 201

    result = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": submission},
    )
    assert result.status_code == 200
    data = result.json()
    assert [turn["speaker_type"] for turn in data["turns_generated"]] == [SPEAKER_JUDGE]
    judge_turn = data["turns_generated"][0]
    assert judge_turn["metadata"]["procedural_action"] == "witness_request_deferred"
    assert judge_turn["metadata"]["generation_source"] == "deterministic_recovery"
    assert "Elena Rostova" in judge_turn["text"]
    assert "Examination-in-Chief" in judge_turn["text"]
    assert "Advance stage" in judge_turn["text"]


def test_mixed_opening_argument_and_witness_request_preserves_counsel_and_judge_actions():
    token, _user_id, _user = register_learner("witness_request_mixed")
    session_id = create_session_for_user(token, stage=1)
    headers = {"Authorization": f"Bearer {token}"}
    submission = (
        "The contract required 5,000 sensors and the delivery was late. "
        "I would like Elena Rostova to testify."
    )
    client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": submission})

    result = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": submission},
    )
    assert result.status_code == 200
    generated = result.json()["turns_generated"]
    assert [turn["speaker_type"] for turn in generated] == [SPEAKER_OPPOSING_COUNSEL, SPEAKER_JUDGE]
    assert generated[1]["metadata"]["procedural_action"] == "witness_request_deferred"
    assert "Elena Rostova" in generated[1]["text"]


def test_stage_advance_invites_dossier_witness_and_subsequent_question_reaches_witness_service():
    token, _user_id, _user = register_learner("witness_stage_invite")
    session_id = create_session_for_user(token, stage=1)
    headers = {"Authorization": f"Bearer {token}"}

    advanced = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"requested_action": "advance"},
    )
    assert advanced.status_code == 200
    invitation = advanced.json()["turns_generated"][0]
    assert advanced.json()["current_stage"] == 2
    assert invitation["speaker_type"] == SPEAKER_JUDGE
    assert invitation["metadata"]["procedural_action"] == "witness_invited"
    assert "Elena Rostova" in invitation["text"]

    question = "What did you personally observe when the shipment arrived?"
    client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": question})
    answered = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": question},
    )
    assert answered.status_code == 200
    witness_turns = [turn for turn in answered.json()["turns_generated"] if turn["speaker_type"] == SPEAKER_WITNESS]
    assert len(witness_turns) == 1
    assert witness_turns[0]["metadata"]["witness_name"] == "Elena Rostova"


def test_explicit_wrong_party_witness_is_rejected_in_direct_examination():
    from types import SimpleNamespace

    from fastapi import HTTPException

    service = CourtroomOrchestratorService()
    witnesses = [
        SimpleNamespace(id="elena", name="Elena Rostova", role="claimant witness"),
        SimpleNamespace(id="marcus", name="Marcus Vance", role="defendant witness"),
    ]
    with pytest.raises(HTTPException) as exc_info:
        service._resolve_witness_for_stage(2, "marcus", witnesses, student_side="claimant")
    assert exc_info.value.status_code == 400
    assert "not your party's witness" in exc_info.value.detail


def test_spoken_student_objection_targets_prior_witness_turn_and_gets_one_judge_ruling():
    token, _user_id, _user = register_learner("spoken_objection")
    session_id = create_session_for_user(token, stage=2)
    with SessionLocal() as db:
        target = Turn(
            session_id=session_id,
            sequence_no=1,
            speaker_type=SPEAKER_WITNESS,
            stage_index=2,
            text="I heard that the freight was delayed.",
        )
        db.add(target)
        db.commit()
        db.refresh(target)
        target_id = target.id

    headers = {"Authorization": f"Bearer {token}"}
    utterance = "I object because that statement is hearsay."
    client.post(f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": utterance})
    result = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers=headers,
        json={"user_prompt": utterance},
    )
    assert result.status_code == 200
    data = result.json()
    assert data["objection"]["turn_id"] == target_id
    assert data["objection"]["objection_type"] == OBJECTION_HEARSAY
    assert data["objection"]["ruling"] in (RULING_SUSTAINED, RULING_OVERRULED)
    assert [turn["speaker_type"] for turn in data["turns_generated"]] == [SPEAKER_JUDGE]
