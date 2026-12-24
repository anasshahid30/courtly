import uuid

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.context import CourtroomContextService
from app.core.rate_limit import clear_all_rate_limits
from app.core.security import ALGORITHM, SECRET_KEY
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


def register_learner(prefix: str = "advocate") -> tuple[str, int, User]:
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
        # Attach token payload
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
# 1. Case Facts Retrieval
# ===========================================================================

def test_case_facts_retrieval():
    """The context engine accurately retrieves established case facts, parties, and legal issues."""
    token, _user_id, user = register_learner("facts")
    session_id = create_session_for_user(token)

    service = CourtroomContextService()
    with SessionLocal() as db:
        ctx = service.build_context(session_id, user, db)

    # Dossier identity
    assert ctx.case.slug == "contract_breach_demo"
    assert ctx.case.title == "Nova Systems v. Solis Logistics"
    assert ctx.case.jurisdiction == "Demo jurisdiction"
    assert ctx.case.domain_slug == "contract"
    assert ctx.case.level_number == 1

    # Agreed facts (uncontested)
    assert len(ctx.case.agreed_facts) == 5
    assert "Master Freight Agreement" in ctx.case.agreed_facts[0]
    assert "1,200 optical sensors" in ctx.case.agreed_facts[3]

    # Legal issues
    assert len(ctx.case.legal_issues) == 3
    assert any("material breach" in issue for issue in ctx.case.legal_issues)

    # Parties
    assert len(ctx.case.parties) == 2
    claimant = next(p for p in ctx.case.parties if p.role.lower() == "claimant")
    assert claimant.name == "Nova Systems Ltd"
    assert claimant.counsel == "Claimant Counsel"

    # Witnesses
    assert len(ctx.case.witnesses) == 2
    assert any(w.name == "Elena Rostova" for w in ctx.case.witnesses)
    assert any(w.name == "Marcus Vance" for w in ctx.case.witnesses)


# ===========================================================================
# 2. Session Metadata Retrieval
# ===========================================================================

def test_session_metadata_retrieval():
    """Session state, stage names, and learner roles are accurately reflected in context."""
    token, user_id, user = register_learner("meta")
    session_id = create_session_for_user(token)

    service = CourtroomContextService()
    with SessionLocal() as db:
        ctx = service.build_context(session_id, user, db)

    assert ctx.session.session_id == session_id
    assert ctx.session.user_id == user_id
    assert ctx.session.status == "IN_PROGRESS"
    assert ctx.session.current_stage == 0
    assert ctx.session.current_stage_name == "Preliminary Submissions"
    assert ctx.session.student_role == "Claimant Counsel"
    assert ctx.session.student_name == user.full_name

    # Advance stage to 1 and verify update
    adv_res = client.post(
        f"/api/v1/sessions/{session_id}/advance",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert adv_res.status_code == 200

    with SessionLocal() as db:
        ctx_adv = service.build_context(session_id, user, db)
    assert ctx_adv.session.current_stage == 1
    assert ctx_adv.session.current_stage_name == "Opening Submissions"


# ===========================================================================
# 3. Transcript Chronological Ordering
# ===========================================================================

def test_transcript_chronological_ordering():
    """Turns are preserved in strict chronological sequence (ascending sequence_no)."""
    token, _user_id, user = register_learner("chrono")
    session_id = create_session_for_user(token)

    # Post multiple turns
    for i in range(1, 4):
        res = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": f"Submission utterance sequence #{i}"},
        )
        assert res.status_code == 201

    service = CourtroomContextService()
    with SessionLocal() as db:
        ctx = service.build_context(session_id, user, db)

    assert len(ctx.transcript) == 3
    seq_numbers = [t.sequence_no for t in ctx.transcript]
    assert seq_numbers == [1, 2, 3]
    for i, t in enumerate(ctx.transcript, start=1):
        assert f"sequence #{i}" in t.text
        assert t.stage_name == "Preliminary Submissions"


# ===========================================================================
# 4. Proper Speaker Role Attribution
# ===========================================================================

def test_proper_speaker_role_attribution():
    """Turns recorded with different speakers are attributed and formatted correctly."""
    token, _user_id, user = register_learner("roles")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        # Create turns from different courtroom participants
        db.add(Turn(session_id=session_id, sequence_no=1, speaker_type="judge", stage_index=0, text="Court is in session."))
        db.add(Turn(session_id=session_id, sequence_no=2, speaker_type="learner", stage_index=0, text="Alex Morgan for the claimant."))
        db.add(Turn(session_id=session_id, sequence_no=3, speaker_type="opposing_counsel", stage_index=0, text="Eleanor Davies for defendant."))
        db.add(Turn(session_id=session_id, sequence_no=4, speaker_type="witness", stage_index=2, text="I examined the cargo upon arrival."))
        db.commit()

        service = CourtroomContextService()
        ctx = service.build_context(session_id, user, db)
        prompt_text = service.format_prompt_context(session_id, user, db)

    assert len(ctx.transcript) == 4
    assert ctx.transcript[0].speaker_type == "judge"
    assert ctx.transcript[1].speaker_type == "learner"
    assert ctx.transcript[2].speaker_type == "opposing_counsel"
    assert ctx.transcript[3].speaker_type == "witness"

    # Verify formatted prompt labels
    assert "PRESIDING JUDGE" in prompt_text
    assert "CLAIMANT ADVOCATE (Student)" in prompt_text
    assert "DEFENDANT ADVOCATE (Opposing Counsel)" in prompt_text
    assert "WITNESS" in prompt_text


# ===========================================================================
# 5. Evidence Distinction (Available vs Presented)
# ===========================================================================

def test_evidence_distinction_available_vs_presented():
    """Evidence distinguishes courtroom presentation from unpresented bundle materials."""
    token, _user_id, user = register_learner("evidence")
    session_id = create_session_for_user(token)

    service = CourtroomContextService()

    # Initially, no evidence has been presented
    with SessionLocal() as db:
        ctx_initial = service.build_context(session_id, user, db)
    assert len(ctx_initial.evidence) == 3
    assert len(ctx_initial.presented_evidence) == 0
    assert len(ctx_initial.unpresented_evidence) == 3
    for ev in ctx_initial.unpresented_evidence:
        assert ev.is_presented is False
        assert ev.presented_at is None

    # Present doc-1 via the real courtroom API endpoint
    pres_res = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )
    assert pres_res.status_code == 201

    # Network retries return the same durable presentation rather than a false failure.
    retry_res = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )
    assert retry_res.status_code == 200
    assert retry_res.json()["id"] == pres_res.json()["id"]
    listed = client.get(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert len(listed.json()) == 1

    with SessionLocal() as db:
        ctx_after = service.build_context(session_id, user, db)
        prompt_text = service.format_prompt_context(session_id, user, db)

    assert len(ctx_after.presented_evidence) == 1
    assert len(ctx_after.unpresented_evidence) == 2

    admitted = ctx_after.presented_evidence[0]
    assert admitted.id == "doc-1"
    assert admitted.title == "Master Freight Agreement"
    assert admitted.is_presented is True
    assert admitted.presented_at is not None

    unpresented_ids = [e.id for e in ctx_after.unpresented_evidence]
    assert "doc-2" in unpresented_ids
    assert "doc-3" in unpresented_ids

    # Prompt check
    assert "-- PRESENTED IN COURTROOM (JUDICIAL ADMISSION STATUS NOT RECORDED) --" in prompt_text
    assert "[PRESENTED; ADMISSION NOT RECORDED] ID: doc-1" in prompt_text
    assert "-- AVAILABLE IN DOCUMENT BUNDLE (NOT YET PRESENTED / NOT ADMITTED) --" in prompt_text
    assert "[UNPRESENTED] ID: doc-2" in prompt_text
    assert "[UNPRESENTED] ID: doc-3" in prompt_text


# ===========================================================================
# 6. Objection Representation and Rulings
# ===========================================================================

def test_objection_representation_and_rulings():
    """Objections are correctly structured and rendered with their respective rulings."""
    token, _user_id, user = register_learner("objections")
    session_id = create_session_for_user(token)

    # Add a turn to object to
    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Opposing witness stated someone said cargo was damaged."},
    )
    assert turn_res.status_code == 201
    turn_id = turn_res.json()["id"]

    # Raise objection via endpoint
    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "turn_id": turn_id,
            "objection_type": "hearsay",
            "grounds": "Statement made out of court offered for the truth of the matter.",
        },
    )
    assert obj_res.status_code == 201

    service = CourtroomContextService()
    with SessionLocal() as db:
        ctx = service.build_context(session_id, user, db)
    assert len(ctx.objections) == 1
    assert len(ctx.pending_objections) == 1
    assert ctx.objections[0].objection_type == "hearsay"
    assert ctx.objections[0].ruling == "pending"

    # Simulate judge ruling on objection in DB
    with SessionLocal() as db:
        obj_record = db.query(Objection).filter(Objection.session_id == session_id).first()
        obj_record.ruling = "sustained"
        obj_record.reasoning = "Hearsay without an applicable exception."
        db.commit()

        ctx_ruled = service.build_context(session_id, user, db)
        prompt_text = service.format_prompt_context(session_id, user, db)

    assert len(ctx_ruled.sustained_objections) == 1
    assert ctx_ruled.sustained_objections[0].ruling == "sustained"
    assert "Hearsay without an applicable exception" in ctx_ruled.sustained_objections[0].reasoning
    assert "Ruling: SUSTAINED" in prompt_text


# ===========================================================================
# 7. Strict Ownership Isolation
# ===========================================================================

def test_strict_ownership_isolation():
    """A user cannot access or build context for another user's courtroom session."""
    token_a, _user_id_a, _user_a = register_learner("user_a")
    session_a = create_session_for_user(token_a)

    token_b, _user_id_b, user_b = register_learner("user_b")

    service = CourtroomContextService()

    # User B attempting to build context for User A's existing session raises 403
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_info:
            service.build_context(session_a, user_b, db)
        assert exc_info.value.status_code == 403
        assert "permission" in exc_info.value.detail.lower()

    # HTTP endpoint test: User B calling GET /api/v1/sessions/{session_a}/context
    res = client.get(
        f"/api/v1/sessions/{session_a}/context",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res.status_code == 403


# ===========================================================================
# 8. Guest JWT Session Binding Verification
# ===========================================================================

def test_guest_jwt_session_binding_verification():
    """Guests can only access the exact session bound into their JWT token."""
    guest1 = create_guest("contract_breach_demo")
    guest1_token = guest1["access_token"]
    guest1_session_id = guest1["session_id"]
    guest1_id = guest1["guest_id"]

    guest2 = create_guest("contract_breach_demo")
    guest2_session_id = guest2["session_id"]

    service = CourtroomContextService()

    with SessionLocal() as db:
        guest1_user = db.get(User, guest1_id)
        payload1 = jwt.decode(guest1_token, SECRET_KEY, algorithms=[ALGORITHM])
        guest1_user._jwt_claims = payload1
        guest1_user.token_payload = payload1

        # Guest 1 accessing own session -> Success
        ctx = service.build_context(guest1_session_id, guest1_user, db)
        assert ctx.session.session_id == guest1_session_id

        # Guest 1 attempting to build context for Guest 2's session -> Forbidden 403 or 404
        with pytest.raises(HTTPException) as exc:
            service.build_context(guest2_session_id, guest1_user, db)
        assert exc.value.status_code in (403, 404)

    # HTTP endpoint check
    # Own session succeeds
    res_own = client.get(
        f"/api/v1/sessions/{guest1_session_id}/context",
        headers={"Authorization": f"Bearer {guest1_token}"},
    )
    assert res_own.status_code == 200

    # Other session rejected
    res_other = client.get(
        f"/api/v1/sessions/{guest2_session_id}/context",
        headers={"Authorization": f"Bearer {guest1_token}"},
    )
    assert res_other.status_code in (403, 404)


# ===========================================================================
# 9. Missing Case/Session Error Handling
# ===========================================================================

def test_missing_case_and_session_error_handling():
    """Non-existent session and invalid case slug are handled with clean HTTP 404s."""
    _token, _user_id, user = register_learner("missing")
    service = CourtroomContextService()

    with SessionLocal() as db:
        # Non-existent session
        with pytest.raises(HTTPException) as exc1:
            service.build_context(9999999, user, db)
        assert exc1.value.status_code == 404

        # Non-existent user ID
        with pytest.raises(HTTPException) as exc2:
            service.build_context(1, 9999999, db)
        assert exc2.value.status_code == 404

        # Session with missing case in DB
        orphan_session = Session(
            user_id=user.id,
            case_slug="totally_non_existent_case_slug_12345",
            level_number=1,
            status="IN_PROGRESS",
            current_stage=0,
        )
        db.add(orphan_session)
        db.commit()
        db.refresh(orphan_session)

        with pytest.raises(HTTPException) as exc3:
            service.build_context(orphan_session.id, user, db)
        assert exc3.value.status_code == 404
        assert "Case dossier not found" in exc3.value.detail


# ===========================================================================
# 10. Transcript Truncation and Sliding Window
# ===========================================================================

def test_transcript_truncation_and_sliding_window():
    """Sliding window correctly retains recent turns and indicates truncated count."""
    token, _user_id, user = register_learner("sliding")
    session_id = create_session_for_user(token)

    # Add 15 turns directly in DB
    with SessionLocal() as db:
        for i in range(1, 16):
            db.add(
                Turn(
                    session_id=session_id,
                    sequence_no=i,
                    speaker_type="learner" if i % 2 == 1 else "judge",
                    stage_index=0,
                    text=f"Turn content #{i}",
                )
            )
        db.commit()

        service = CourtroomContextService()

        # Window of 5 turns
        ctx_5 = service.build_context(session_id, user, db, max_transcript_turns=5)
        assert ctx_5.total_turn_count == 15
        assert ctx_5.truncated_turn_count == 10
        assert ctx_5.is_transcript_truncated is True
        assert len(ctx_5.transcript) == 5
        # Must contain the 5 most recent turns: 11 to 15
        assert [t.sequence_no for t in ctx_5.transcript] == [11, 12, 13, 14, 15]

        prompt_text = service.format_prompt_context(session_id, user, db, max_transcript_turns=5)
        assert "Showing the most recent 5 of 15 total turns" in prompt_text
        assert "10 earlier turns omitted" in prompt_text

        # Window larger than total turns (e.g. 20) -> No truncation
        ctx_20 = service.build_context(session_id, user, db, max_transcript_turns=20)
        assert ctx_20.total_turn_count == 15
        assert ctx_20.truncated_turn_count == 0
        assert ctx_20.is_transcript_truncated is False
        assert len(ctx_20.transcript) == 15


# ===========================================================================
# 11. Clear Distinction Between Facts and Student Arguments
# ===========================================================================

def test_clear_distinction_between_facts_and_student_arguments():
    """Prompt output unambiguously demarcates established case facts from advocate arguments."""
    token, _user_id, user = register_learner("distinction")
    session_id = create_session_for_user(token)

    # Student makes a contested or partisan assertion
    advocate_argument = "The defendant intentionally diverted the refrigeration units to cut operational costs."
    res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": advocate_argument},
    )
    assert res.status_code == 201

    service = CourtroomContextService()
    with SessionLocal() as db:
        prompt_text = service.format_prompt_context(session_id, user, db)

    # 1. Uncontested case facts have their own explicit section
    assert "=== ESTABLISHED CASE FACTS (UNCONTESTED - BINDING ON ALL PARTICIPANTS) ===" in prompt_text
    assert "The facts listed above are ESTABLISHED AND UNCONTESTED." in prompt_text

    # 2. Student submission is contained within transcript under advocate tag
    assert "CLAIMANT ADVOCATE (Student)" in prompt_text
    assert advocate_argument in prompt_text

    # 3. Explicit legal disclaimer ensures arguments are not treated as established truth
    assert "ADVOCACY BOUNDARY NOTICE: Submissions by the Student Advocate or Opposing Counsel are oral arguments and advocacy positions, NOT established facts." in prompt_text


# ===========================================================================
# 12. Offline Execution Without External LLM or Network
# ===========================================================================

def test_offline_execution_no_external_llm_or_network(monkeypatch):
    """The Context Engine executes 100% locally with zero external network or LLM calls."""
    # Ensure any attempt to make network calls or external LLM connections would fail
    import socket

    def guarded_connect(*args, **kwargs):
        raise RuntimeError("Network call attempted during offline context test!")

    monkeypatch.setattr(socket, "create_connection", guarded_connect)

    token, _user_id, user = register_learner("offline")
    session_id = create_session_for_user(token)

    service = CourtroomContextService()
    with SessionLocal() as db:
        ctx = service.build_context(session_id, user, db)
        prompt = service.format_prompt_context(session_id, user, db)

    assert ctx is not None
    assert len(prompt) > 0


# ===========================================================================
# 13. Edge Cases
# ===========================================================================

def test_edge_cases_and_role_directives():
    """Edge cases: empty transcript, all evidence presented, and role-specific prompt directives."""
    token, _user_id, user = register_learner("edge")
    session_id = create_session_for_user(token)

    service = CourtroomContextService()

    # Empty transcript and no evidence presented
    with SessionLocal() as db:
        ctx_empty = service.build_context(session_id, user, db)
        prompt_empty = service.format_prompt_context(session_id, user, db)
    assert len(ctx_empty.transcript) == 0
    assert "(No courtroom dialogue recorded yet.)" in prompt_empty
    assert "(No objections recorded.)" in prompt_empty
    assert "(None. No documentary exhibits have been presented.)" in prompt_empty

    # Present all 3 documents
    for doc_id in ("doc-1", "doc-2", "doc-3"):
        client.post(
            f"/api/v1/sessions/{session_id}/evidence",
            headers={"Authorization": f"Bearer {token}"},
            json={"evidence_id": doc_id},
        )

    with SessionLocal() as db:
        ctx_all_ev = service.build_context(session_id, user, db)
        assert len(ctx_all_ev.presented_evidence) == 3
        assert len(ctx_all_ev.unpresented_evidence) == 0

        # Role directives in formatted prompts
        prompt_judge = service.format_prompt_context(session_id, user, db, target_role="judge")
        assert "=== ROLE DIRECTIVE: PRESIDING JUDGE ===" in prompt_judge

        prompt_opp = service.format_prompt_context(session_id, user, db, target_role="opposing_counsel")
        assert "=== ROLE DIRECTIVE: OPPOSING COUNSEL ===" in prompt_opp

        prompt_witness = service.format_prompt_context(session_id, user, db, target_role="witness")
        assert "=== ROLE DIRECTIVE: WITNESS ===" in prompt_witness
