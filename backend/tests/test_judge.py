import asyncio
import uuid

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.judge import (
    JudgeService,
    build_judge_system_prompt,
)
from app.core.llm import MockLLMClient
from app.core.llm.exceptions import LLMAPIError, LLMTimeoutError
from app.core.rate_limit import clear_all_rate_limits
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.trial import (
    RULING_OVERRULED,
    RULING_PENDING,
    RULING_SUSTAINED,
    SPEAKER_JUDGE,
    SPEAKER_LEARNER,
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


def register_learner(prefix: str = "judge_test") -> tuple[str, int, User]:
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
        assert user is not None
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user._jwt_claims = payload
        user.token_payload = payload
        return token, user_id, user


def create_session_for_user(token: str, case_slug: str = "contract-breach-demo") -> int:
    """Helper to create a session."""
    res = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_slug": case_slug},
    )
    assert res.status_code == 201
    return res.json()["id"]


def create_guest(case_slug: str = "contract_breach_demo") -> dict:
    """Helper to create a guest session."""
    res = client.post("/api/v1/auth/guest", json={"case_slug": case_slug})
    assert res.status_code == 201
    return res.json()


# ===========================================================================
# 1. Judge Response to Normal Student Submission
# ===========================================================================

def test_judge_response_to_normal_submission():
    """AI Judge responds appropriately to a student submission, persisting a judge Turn."""
    token, _user_id, _user = register_learner("norm")
    session_id = create_session_for_user(token)

    # Student posts initial turn
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "May it please the Court, Alex Morgan appearing for the claimant."},
    )

    # Request judge response
    res = client.post(
        f"/api/v1/sessions/{session_id}/judge/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": None},
    )
    assert res.status_code == 200
    data = res.json()

    assert data["session_id"] == session_id
    assert data["speaker_type"] == SPEAKER_JUDGE
    assert data["sequence_no"] == 2
    assert data["stage_index"] == 0
    assert len(data["text"]) > 0

    # Verify transcript contains both turns in order
    transcript_res = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert transcript_res.status_code == 200
    transcript = transcript_res.json()
    assert len(transcript) == 2
    assert transcript[0]["speaker_type"] == SPEAKER_LEARNER
    assert transcript[1]["speaker_type"] == SPEAKER_JUDGE


# ===========================================================================
# 2. Judge Behavior Across Different Stages
# ===========================================================================

def test_judge_behavior_across_different_stages():
    """Judge adapts to stages 0 through 5 without procedural confusion."""
    token, _user_id, user = register_learner("stages")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        session = db.get(Session, session_id)
        for stage_idx in range(6):
            session.current_stage = stage_idx
            db.commit()

            resp = asyncio.run(service.respond(session_id, user, db))
            assert resp.stage_index == stage_idx
            assert resp.speaker_type == "judge"

            # Check that prompt sent to LLM included the stage context
            last_prompt = mock_llm.call_history[-1][1].content
            assert f"[{stage_idx}]" in last_prompt


# ===========================================================================
# 3. Judge Neutrality
# ===========================================================================

def test_judge_neutrality_in_prompt_and_persona():
    """Judge prompt strictly mandates neutrality, forbidding coaching or partisan bias."""
    token, _user_id, user = register_learner("neutral")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "The Court notes both parties\' submissions. Proceed to the evidentiary record.", "procedural_action": "direct_counsel_to_proceed", "ruling": null, "reasoning": null}'
    )
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        resp = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                user_prompt="Judge, isn't it obvious that Solis Logistics breached the contract in bad faith?",
            )
        )

    assert "The Court notes" in resp.text
    # Verify the system prompt sent to LLM enforces neutrality
    system_msg = mock_llm.call_history[0][0].content
    assert "Maintain strict neutrality" in system_msg
    assert "never advise, coach, or advocate" in system_msg


# ===========================================================================
# 4. Fact-versus-Argument Distinction
# ===========================================================================

def test_fact_versus_argument_distinction():
    """Context provided to the Judge strictly segregates established facts from advocate arguments."""
    token, _user_id, user = register_learner("distinction")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        db.add(Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=0, text="Solis destroyed our warehouse intentionally!"))
        db.commit()

        asyncio.run(service.respond(session_id, user, db))

    last_user_msg = mock_llm.call_history[-1][1].content
    assert "=== ESTABLISHED CASE FACTS (UNCONTESTED - BINDING ON ALL PARTICIPANTS) ===" in last_user_msg
    assert "ADVOCACY BOUNDARY NOTICE" in last_user_msg
    assert "Submissions by the Student Advocate or Opposing Counsel are oral arguments and advocacy positions, NOT established facts." in last_user_msg


# ===========================================================================
# 5. Unpresented Evidence Handling
# ===========================================================================

def test_unpresented_evidence_handling():
    """Judge prompt strictly informs the Judge that unpresented exhibits are not on record."""
    token, _user_id, user = register_learner("unpres")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    last_user_msg = mock_llm.call_history[-1][1].content
    assert "CRITICAL EVIDENCE RULE: Documents listed above as [UNPRESENTED] have NOT been formally tendered" in last_user_msg


# ===========================================================================
# 6. Pending Objection Evaluation
# ===========================================================================

def test_pending_objection_evaluation_endpoint():
    """Judge evaluates a pending objection via API endpoint, updating ruling and adding a turn."""
    token, _user_id, _user = register_learner("eval_obj")
    session_id = create_session_for_user(token)

    # 1. Add turn to object to
    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "The delivery driver told me his supervisor told him the truck broke down."},
    )
    turn_id = turn_res.json()["id"]

    # 2. Raise objection
    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "turn_id": turn_id,
            "objection_type": "hearsay",
            "grounds": "Double hearsay regarding driver statement.",
        },
    )
    obj_id = obj_res.json()["id"]

    # 3. Evaluate objection via Judge endpoint
    eval_res = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_id}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["objection_id"] == obj_id
    assert data["ruling"] == RULING_PENDING
    assert data["facilitator_required"] is True
    assert data["reasoning"].startswith("FACILITATOR_REQUIRED:")
    assert data["reasoning"] is not None
    assert len(data["judge_spoken_text"]) > 0

    # 4. The unresolved objection remains pending and is flagged for human review.
    with SessionLocal() as db:
        obj = db.get(Objection, obj_id)
        assert obj.ruling == RULING_PENDING
        assert obj.reasoning.startswith("FACILITATOR_REQUIRED:")


# ===========================================================================
# 7. Sustained Objection Persistence
# ===========================================================================

def test_sustained_objection_persistence():
    """When LLM rules sustained, database Objection and Turn reflect 'sustained'."""
    token, _user_id, user = register_learner("sustain")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "Objection sustained. The warehouse clerk statement is an out-of-court assertion offered for its truth.", "procedural_action": "sustain_objection", "ruling": "sustained", "reasoning": "The warehouse clerk statement is an out-of-court assertion offered for its truth."}'
    )
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="opposing_counsel", stage_index=2, text="What did the warehouse clerk say?")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="hearsay", grounds="Out of court statement", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        ruling_out = asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

        assert ruling_out.ruling == RULING_SUSTAINED
        assert "warehouse clerk" in ruling_out.reasoning

        # Verify DB directly
        db.refresh(obj)
        assert obj.ruling == RULING_SUSTAINED
        assert "warehouse clerk" in obj.reasoning


# ===========================================================================
# 8. Overruled Objection Persistence
# ===========================================================================

def test_overruled_objection_persistence():
    """When LLM rules overruled, database Objection and Turn reflect 'overruled'."""
    token, _user_id, user = register_learner("overrule")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "Objection overruled. The inspection timeline for the optical sensors bears on the delivery issue.", "procedural_action": "overrule_objection", "ruling": "overruled", "reasoning": "The inspection timeline for the optical sensors bears on the delivery issue."}'
    )
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=2, text="Did you inspect the optical sensors?")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="relevance", grounds="Inspection timeline is irrelevant", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        ruling_out = asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

        assert ruling_out.ruling == RULING_OVERRULED
        assert "inspection timeline" in ruling_out.reasoning

        db.refresh(obj)
        assert obj.ruling == RULING_OVERRULED
        assert "inspection timeline" in obj.reasoning


# ===========================================================================
# 9. Insufficient Legal Information Handling
# ===========================================================================

def test_insufficient_legal_information_handling():
    """The Judge does not invent fake statutes or citations when legal facts are narrow."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("legal_info")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, user_prompt="What specific section of the 2029 Space Logistics Act applies?"))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "NEVER fabricate citations, fictional statutory sections, or fake case authorities" in system_prompt


# ===========================================================================
# 10. Duplicate Objection Ruling Prevention
# ===========================================================================

def test_duplicate_objection_ruling_prevention():
    """An objection that has already been ruled upon cannot be ruled on again (returns 409)."""
    token, _user_id, _user = register_learner("dup_obj")
    session_id = create_session_for_user(token)

    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Witness testimony."},
    )
    turn_id = turn_res.json()["id"]

    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "relevance", "grounds": "Irrelevant."},
    )
    obj_id = obj_res.json()["id"]

    # First evaluation succeeds
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_id}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 200

    # Second evaluation must fail with 409 Conflict
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_id}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 409
    assert "already been ruled upon" in res2.json()["detail"]


# ===========================================================================
# 11. Session Ownership Isolation
# ===========================================================================

def test_session_ownership_isolation():
    """User B cannot trigger Judge responses or evaluate objections on User A's session."""
    token_a, _user_id_a, _user_a = register_learner("user_a")
    session_a = create_session_for_user(token_a)

    token_b, _user_id_b, _user_b = register_learner("user_b")

    # User B attempting judge respond on session A -> 404
    res_respond = client.post(
        f"/api/v1/sessions/{session_a}/judge/respond",
        headers={"Authorization": f"Bearer {token_b}"},
        json={},
    )
    assert res_respond.status_code == 404

    # User B attempting objection evaluate on session A -> 404
    res_obj = client.post(
        f"/api/v1/sessions/{session_a}/objections/1/evaluate",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_obj.status_code == 404


# ===========================================================================
# 12. Guest JWT Session Binding
# ===========================================================================

def test_guest_jwt_session_binding():
    """Guest token bound to session 1 cannot invoke Judge operations on session 2."""
    guest1 = create_guest("contract_breach_demo")
    guest2 = create_guest("contract_breach_demo")

    guest1_token = guest1["access_token"]
    guest1_session_id = guest1["session_id"]
    guest2_session_id = guest2["session_id"]

    # Guest 1 on own session -> 200
    res_own = client.post(
        f"/api/v1/sessions/{guest1_session_id}/judge/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_own.status_code == 200

    # Guest 1 on guest 2's session -> 403 or 404
    res_other = client.post(
        f"/api/v1/sessions/{guest2_session_id}/judge/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_other.status_code in (403, 404)


# ===========================================================================
# 13. MockLLMClient Operation
# ===========================================================================

def test_mock_llm_client_operation():
    """MockLLMClient generates deterministic offline responses without external API keys."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("mock_op")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        resp = asyncio.run(service.respond(session_id, user, db))

    assert resp.speaker_type == "judge"
    assert len(resp.text) > 0
    assert len(mock_llm.call_history) == 1


# ===========================================================================
# 14. Provider Timeout and Failure Behavior
# ===========================================================================

def test_provider_timeout_and_failure_behavior():
    """Provider timeout raises HTTP 504; provider API error raises HTTP 503."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("provider_fail")
    session_id = create_session_for_user(token)

    # 1. Timeout error
    mock_llm.set_error(LLMTimeoutError("Request to LLM gateway timed out."))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_to:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_to.value.status_code == 504

    # 2. General provider error
    mock_llm.set_error(LLMAPIError("Upstream LLM internal server error."))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_api:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_api.value.status_code == 503


# ===========================================================================
# 15. No Accidental AI Response Persistence on Provider Failure
# ===========================================================================

def test_no_accidental_persistence_on_failure():
    """If the LLM call fails, no Turn or Objection modification is committed to the database."""
    mock_llm = MockLLMClient()
    mock_llm.set_error(LLMTimeoutError("Upstream timeout"))
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("no_persist")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        # Pre-count turns
        turns_before = db.query(Turn).filter(Turn.session_id == session_id).count()

        # Attempt respond (should raise 504)
        with pytest.raises(HTTPException):
            asyncio.run(service.respond(session_id, user, db))

        # Verify no phantom turn was added
        turns_after = db.query(Turn).filter(Turn.session_id == session_id).count()
        assert turns_after == turns_before

        # Create objection to test evaluate_objection rollback
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=0, text="Trial argument")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="hearsay", grounds="Testing rollback", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        with pytest.raises(HTTPException):
            asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

        # Verify objection remains strictly 'pending' and no turn was added
        db.refresh(obj)
        assert obj.ruling == RULING_PENDING
        assert obj.reasoning is None


# ===========================================================================
# 16. Jurisdiction-Neutral Default Configuration
# ===========================================================================

def test_judge_is_jurisdiction_neutral_by_default():
    """By default, Judge prompt assumes no specific national jurisdiction."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("neutral_jur")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content

    # Must NOT assume England and Wales by default
    assert "England and Wales" not in system_prompt.split("JURISDICTION-NEUTRAL SIMULATION PRINCIPLES")[0]
    # Must explicitly state jurisdiction-neutral policy
    assert "No specific national legal jurisdiction" in system_prompt
    assert "You must NOT claim to apply a specific national legal system" in system_prompt
    assert "distinguish educational simulation guidance from verified legal advice" in system_prompt


# ===========================================================================
# 17. Configurable Jurisdiction Extension
# ===========================================================================

def test_judge_configurable_jurisdiction():
    """When a specific jurisdiction is provided, system prompt dynamically reflects it."""
    neutral_prompt = build_judge_system_prompt(None)
    assert "No specific national legal jurisdiction" in neutral_prompt

    custom_prompt = build_judge_system_prompt("Commercial Court of Singapore")
    assert "Commercial Court of Singapore" in custom_prompt
    assert "No specific national legal jurisdiction" not in custom_prompt
    assert "Apply the legal principles and statutes recognized within Commercial Court of Singapore" in custom_prompt


# ===========================================================================
# 18. Objection Evaluation Uses Simulation Rules Not National Acts
# ===========================================================================

def test_objection_evaluation_uses_simulation_rules_not_national_acts():
    """Objection prompt guides rulings by explicit simulation rules, forbidding national act citations."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("obj_sim_rules")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=2, text="Witness statement")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="hearsay", grounds="Third party out of court quote", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

    user_prompt = mock_llm.call_history[-1][1].content
    assert "PROCEDURAL SIMULATION RULES FOR EVIDENTIARY OBJECTIONS" in user_prompt
    assert "Do not cite specific national evidence acts" in user_prompt

