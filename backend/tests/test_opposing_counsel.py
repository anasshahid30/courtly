import asyncio
import uuid

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.llm import MockLLMClient
from app.core.llm.exceptions import LLMAPIError, LLMTimeoutError
from app.core.opposing_counsel import (
    OpposingCounselService,
    build_opposing_counsel_system_prompt,
)
from app.core.rate_limit import clear_all_rate_limits
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.trial import (
    SPEAKER_LEARNER,
    SPEAKER_OPPOSING_COUNSEL,
)
from app.db import SessionLocal
from app.main import app
from app.models import Session, Turn, User
from app.seed import seed

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_test_environment():
    """Ensure database has seeded cases/levels and clear rate limits before each test."""
    seed()
    clear_all_rate_limits()
    yield
    clear_all_rate_limits()


def register_learner(prefix: str = "opp_counsel_test") -> tuple[str, int, User]:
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
# 1. Normal Opposing Counsel Response
# ===========================================================================

def test_normal_opposing_counsel_response():
    """Opposing Counsel responds to student submission via API endpoint."""
    token, _user_id, _user = register_learner("norm")
    session_id = create_session_for_user(token)

    # Student posts initial turn
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Claimant asserts that the 18-day delay was an uncured material breach."},
    )

    # Opposing counsel responds
    res = client.post(
        f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": None},
    )
    assert res.status_code == 200
    data = res.json()

    assert data["session_id"] == session_id
    assert data["speaker_type"] == SPEAKER_OPPOSING_COUNSEL
    assert data["sequence_no"] == 2
    assert data["stage_index"] == 0
    assert len(data["text"]) > 0

    # Verify transcript contains both turns
    transcript_res = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert transcript_res.status_code == 200
    transcript = transcript_res.json()
    assert len(transcript) == 2
    assert transcript[0]["speaker_type"] == SPEAKER_LEARNER
    assert transcript[1]["speaker_type"] == SPEAKER_OPPOSING_COUNSEL


# ===========================================================================
# 2. Stage-Aware Responses Across All Six Stages
# ===========================================================================

def test_stage_aware_responses_across_all_stages():
    """Opposing counsel responds in context for stages 0 through 5."""
    token, _user_id, user = register_learner("stages")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        session = db.get(Session, session_id)
        for stage_idx in range(6):
            session.current_stage = stage_idx
            db.commit()

            resp = asyncio.run(service.respond(session_id, user, db))
            assert resp.stage_index == stage_idx
            assert resp.speaker_type == SPEAKER_OPPOSING_COUNSEL

            last_prompt = mock_llm.call_history[-1][1].content
            assert f"[{stage_idx}]" in last_prompt or f"STAGE {stage_idx}" in last_prompt


# ===========================================================================
# 3. Challenging Unsupported Student Arguments
# ===========================================================================

def test_challenging_unsupported_student_arguments():
    """Opposing counsel prompt instructs advocate to challenge student assertions."""
    token, _user_id, user = register_learner("challenge")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "The Claimant has failed to establish that the delay caused the moisture damage.", "advocate_strategy": "dispute_causation", "objection_raised": null, "next_recommended_speaker": "learner"}'
    )
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        resp = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                user_prompt="Solis is entirely liable for all damaged sensors and business disruption.",
            )
        )

    assert "Claimant has failed to establish" in resp.text
    system_prompt = mock_llm.call_history[0][0].content
    assert "Challenge the student's legal and factual arguments firmly" in system_prompt


# ===========================================================================
# 4. Correct Use of Admitted Evidence
# ===========================================================================

def test_correct_use_of_admitted_evidence():
    """When evidence is admitted, prompt identifies it under ADMITTED ON RECORD."""
    token, _user_id, user = register_learner("admitted_ev")
    session_id = create_session_for_user(token)

    # Present doc-1
    client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    user_prompt = mock_llm.call_history[-1][1].content
    assert "-- ADMITTED ON RECORD (FORMALLY PRESENTED) --" in user_prompt
    assert "[ADMITTED] ID: doc-1" in user_prompt


# ===========================================================================
# 5. Handling of Unpresented Evidence
# ===========================================================================

def test_handling_of_unpresented_evidence():
    """Prompt strictly prohibits Opposing Counsel from treating unpresented exhibits as admitted."""
    token, _user_id, user = register_learner("unpres_ev")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "Documents not marked as [ADMITTED] are unpresented" in system_prompt
    assert "Do NOT claim unpresented documents are admitted into evidence" in system_prompt


# ===========================================================================
# 6. No Invented Facts
# ===========================================================================

def test_no_invented_facts():
    """Prompt strictly enforces that established case facts are binding and no facts are invented."""
    token, _user_id, user = register_learner("no_invent")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "NEVER invent or assume case facts, witnesses, or evidence not in the case dossier." in system_prompt
    assert "Case facts under \"ESTABLISHED CASE FACTS\" are settled, uncontested truth." in system_prompt


# ===========================================================================
# 7. No Fabricated Statutes or Case Citations
# ===========================================================================

def test_no_fabricated_statutes_or_citations():
    """Prompt strictly forbids fabricating citations, fictional statutory sections, or fake case law."""
    token, _user_id, user = register_learner("no_citations")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "NEVER fabricate citations, fictional statutory sections, or fake case authorities." in system_prompt


# ===========================================================================
# 8. Jurisdiction-Neutral Behavior by Default
# ===========================================================================

def test_jurisdiction_neutral_behavior_by_default():
    """Opposing counsel operates in a jurisdiction-neutral framework by default."""
    token, _user_id, user = register_learner("jur_neutral")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "No specific national legal jurisdiction" in system_prompt
    assert "Do NOT claim to apply specific national statutory acts" in system_prompt

    # Test dynamic configuration when jurisdiction is provided
    custom_prompt = build_opposing_counsel_system_prompt(
        jurisdiction="State of New York",
        defendant_party="Solis Logistics",
        defendant_counsel="Eleanor Davies",
    )
    assert "State of New York" in custom_prompt
    assert "Apply legal principles recognized in State of New York" in custom_prompt


# ===========================================================================
# 9. Session Ownership Isolation
# ===========================================================================

def test_session_ownership_isolation():
    """User B cannot trigger Opposing Counsel on User A's session."""
    token_a, _user_id_a, _user_a = register_learner("user_a")
    session_a = create_session_for_user(token_a)

    token_b, _user_id_b, _user_b = register_learner("user_b")

    res = client.post(
        f"/api/v1/sessions/{session_a}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {token_b}"},
        json={},
    )
    assert res.status_code == 404


# ===========================================================================
# 10. Guest JWT Session Binding
# ===========================================================================

def test_guest_jwt_session_binding():
    """Guest token bound to session 1 cannot trigger Opposing Counsel on session 2."""
    guest1 = create_guest("contract_breach_demo")
    guest2 = create_guest("contract_breach_demo")

    guest1_token = guest1["access_token"]
    guest1_session_id = guest1["session_id"]
    guest2_session_id = guest2["session_id"]

    # Own session -> 200
    res_own = client.post(
        f"/api/v1/sessions/{guest1_session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_own.status_code == 200

    # Other session -> 403 or 404
    res_other = client.post(
        f"/api/v1/sessions/{guest2_session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_other.status_code in (403, 404)


# ===========================================================================
# 11. Successful Turn Persistence
# ===========================================================================

def test_successful_turn_persistence():
    """Generated turn is committed to database and queryable."""
    token, _user_id, _user = register_learner("persist_success")
    session_id = create_session_for_user(token)

    res = client.post(
        f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "We submit that Solis is liable."},
    )
    assert res.status_code == 200
    turn_id = res.json()["turn_id"]

    with SessionLocal() as db:
        turn = db.get(Turn, turn_id)
        assert turn is not None
        assert turn.session_id == session_id
        assert turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
        assert len(turn.text) > 0


# ===========================================================================
# 12. Correct Opposing Counsel Speaker Type
# ===========================================================================

def test_correct_speaker_type():
    """Turn model accurately stores speaker_type as 'opposing_counsel'."""
    token, _user_id, user = register_learner("speaker_type")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        resp = asyncio.run(service.respond(session_id, user, db))

    assert resp.speaker_type == "opposing_counsel"
    with SessionLocal() as db:
        turn = db.get(Turn, resp.turn_id)
        assert turn.speaker_type == SPEAKER_OPPOSING_COUNSEL


# ===========================================================================
# 13. Monotonic Turn Sequence Numbers
# ===========================================================================

def test_monotonic_turn_sequence_numbers():
    """Turns alternate between student and opposing counsel with monotonic sequence numbers."""
    token, _user_id, _user = register_learner("monotonic")
    session_id = create_session_for_user(token)

    # 1. Turn 1: student
    r1 = client.post(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"}, json={"text": "First claimant argument"})
    assert r1.json()["sequence_no"] == 1

    # 2. Turn 2: opposing counsel
    r2 = client.post(f"/api/v1/sessions/{session_id}/opposing-counsel/respond", headers={"Authorization": f"Bearer {token}"}, json={})
    assert r2.json()["sequence_no"] == 2

    # 3. Turn 3: student
    r3 = client.post(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"}, json={"text": "Second claimant argument"})
    assert r3.json()["sequence_no"] == 3

    # 4. Turn 4: opposing counsel
    r4 = client.post(f"/api/v1/sessions/{session_id}/opposing-counsel/respond", headers={"Authorization": f"Bearer {token}"}, json={})
    assert r4.json()["sequence_no"] == 4


# ===========================================================================
# 14. LLM Provider Timeout and Failure Handling
# ===========================================================================

def test_provider_timeout_and_failure_handling():
    """Timeout returns 504 and API failure returns 503."""
    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    token, _user_id, user = register_learner("provider_err")
    session_id = create_session_for_user(token)

    # Timeout
    mock_llm.set_error(LLMTimeoutError("LLM response timed out"))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_to:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_to.value.status_code == 504

    # API error
    mock_llm.set_error(LLMAPIError("LLM service unavailable"))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_api:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_api.value.status_code == 503


# ===========================================================================
# 15. No Accidental Persistence When Generation Fails
# ===========================================================================

def test_no_accidental_persistence_when_generation_fails():
    """If LLM generation fails, no Turn is persisted in the database."""
    mock_llm = MockLLMClient()
    mock_llm.set_error(LLMTimeoutError("Failed generation"))
    service = OpposingCounselService(llm_client=mock_llm)

    token, _user_id, user = register_learner("no_accidental")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        turns_before = db.query(Turn).filter(Turn.session_id == session_id).count()

        with pytest.raises(HTTPException):
            asyncio.run(service.respond(session_id, user, db))

        turns_after = db.query(Turn).filter(Turn.session_id == session_id).count()
        assert turns_after == turns_before


# ===========================================================================
# 16. Role-Specific Information Boundaries
# ===========================================================================

def test_role_specific_information_boundaries():
    """Opposing counsel prompt receives role-appropriate framing representing Defendant."""
    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    token, _user_id, user = register_learner("role_bounds")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    user_prompt = mock_llm.call_history[-1][1].content
    # Role directive must clearly identify client as Defendant
    assert "=== ROLE DIRECTIVE: OPPOSING COUNSEL ===" in user_prompt
    assert "representing Solis Logistics Corp" in user_prompt
    # Must instruct that student submissions are arguments, not facts
    assert "ADVOCACY BOUNDARY NOTICE: Submissions by the Student Advocate or Opposing Counsel are oral arguments" in user_prompt
