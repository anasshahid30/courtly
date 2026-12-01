"""
Phase 7 — Real-Time Courtroom Experience: Regression & New Tests.

Covers:
  - DEF-7B-01: Transcript ID consistency (backend turn IDs are numeric integers;
               the frontend canonical ID strategy String(turn.id) is validated here
               by confirming the backend always returns integer `id` fields).
  - DEF-7B-02: Idempotent transcript fetch (repeated GET /turns yields same set).
  - Task 7G  : Orchestration failure recovery — student turn is preserved; a
               follow-up orchestration call succeeds after an earlier failure.
  - Task 7H  : Concurrent action prevention — session-wide pending objection guard
               verified; completed session rejects further turns and orchestration.
  - Task 7I  : Session state restoration — after a session is synced from the
               backend, stage and transcript are consistent.
  - Regression: All six stages, all five objection types, final judgment, session
               completion, guest session isolation, evidence tendering.
"""

import uuid

from fastapi.testclient import TestClient

from app.core.llm.mock_client import MockLLMClient
from app.core.trial import VALID_OBJECTION_TYPES
from app.deps import get_orchestrator_service
from app.main import app

client = TestClient(app)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def register_and_login(prefix: str = "p7") -> tuple[str, int]:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.dev"
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPass7!", "full_name": "Phase7 Advocate"},
    )
    user_id = res.json()["id"]
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass7!"},
    ).json()["access_token"]
    return token, user_id


def create_session(token: str, slug: str = "contract_breach_demo") -> int:
    res = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_slug": slug},
    )
    assert res.status_code == 201
    return res.json()["id"]


def add_turn(token: str, session_id: int, text: str = "Opening submission.") -> dict:
    res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": text},
    )
    assert res.status_code == 201
    return res.json()


def advance_to_stage(token: str, session_id: int, target_stage: int) -> None:
    for _ in range(target_stage):
        r = client.post(
            f"/api/v1/sessions/{session_id}/advance",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200


def guest_auth(case_slug: str = "contract_breach_demo") -> dict:
    r = client.post("/api/v1/auth/guest", json={"case_slug": case_slug})
    assert r.status_code == 201
    return r.json()


# ─────────────────────────────────────────────────────────────────────────────
# DEF-7B-01: Transcript ID consistency
# ─────────────────────────────────────────────────────────────────────────────

class TestTranscriptIdConsistency:
    """Backend turn IDs must be integer-valued.
    The frontend canonical strategy of String(turn.id) depends on this."""

    def test_turn_id_is_integer(self):
        token, _ = register_and_login("tid")
        session_id = create_session(token)
        turn = add_turn(token, session_id, "My first argument.")
        assert isinstance(turn["id"], int), "Turn id must be an integer from the backend"

    def test_multiple_turns_have_distinct_integer_ids(self):
        token, _ = register_and_login("tidm")
        session_id = create_session(token)
        t1 = add_turn(token, session_id, "First argument.")
        t2 = add_turn(token, session_id, "Second argument.")
        t3 = add_turn(token, session_id, "Third argument.")
        ids = [t1["id"], t2["id"], t3["id"]]
        assert len(set(ids)) == 3, "Each turn must have a unique ID"
        for id_ in ids:
            assert isinstance(id_, int), f"ID {id_!r} is not an integer"

    def test_turns_with_identical_text_have_distinct_ids(self):
        """Two turns with identical text must have distinct integer IDs."""
        token, _ = register_and_login("tiddup")
        session_id = create_session(token)
        t1 = add_turn(token, session_id, "The shipment was delayed.")
        t2 = add_turn(token, session_id, "The shipment was delayed.")
        assert t1["id"] != t2["id"], "Identical text must not produce duplicate IDs"
        assert t1["text"] == t2["text"], "Text content must be preserved"

    def test_transcript_sequence_numbers_are_monotonic(self):
        token, _ = register_and_login("tidseq")
        session_id = create_session(token)
        for i in range(5):
            add_turn(token, session_id, f"Argument {i}")
        transcript = client.get(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
        seq_nums = [t["sequence_no"] for t in transcript]
        assert seq_nums == sorted(seq_nums), "sequence_no must be monotonically increasing"
        assert len(set(seq_nums)) == len(seq_nums), "sequence_no must be unique per session"


# ─────────────────────────────────────────────────────────────────────────────
# DEF-7B-02: Idempotent transcript fetch
# ─────────────────────────────────────────────────────────────────────────────

class TestIdempotentTranscriptFetch:
    """GET /turns must return the same turns on repeated calls."""

    def test_repeated_get_turns_is_idempotent(self):
        token, _ = register_and_login("idem")
        session_id = create_session(token)
        for i in range(3):
            add_turn(token, session_id, f"Turn {i}")

        fetch1 = client.get(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
        fetch2 = client.get(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
        fetch3 = client.get(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
        ).json()

        ids1 = [t["id"] for t in fetch1]
        ids2 = [t["id"] for t in fetch2]
        ids3 = [t["id"] for t in fetch3]
        assert ids1 == ids2 == ids3, "Repeated transcript fetches must be identical"

    def test_get_turns_ordering_is_stable(self):
        token, _ = register_and_login("ord")
        session_id = create_session(token)
        for i in range(5):
            add_turn(token, session_id, f"Submission {i}")

        for _ in range(3):
            turns = client.get(
                f"/api/v1/sessions/{session_id}/turns",
                headers={"Authorization": f"Bearer {token}"},
            ).json()
            seq_nums = [t["sequence_no"] for t in turns]
            assert seq_nums == sorted(seq_nums), "Transcript order must be stable across fetches"


# ─────────────────────────────────────────────────────────────────────────────
# Task 7G: Orchestration failure recovery
# ─────────────────────────────────────────────────────────────────────────────

class TestOrchestrationFailureRecovery:
    """Student turns are preserved when AI generation fails. A follow-up
    orchestration call after a provider failure must succeed."""

    def test_student_turn_persists_after_orchestration_failure(self):
        """Turn persisted via POST /turns survives even when orchestrate fails."""
        from app.core.llm.exceptions import LLMAPIError
        from app.core.orchestration.service import CourtroomOrchestratorService

        mock = MockLLMClient()
        mock.set_error(LLMAPIError("Simulated provider outage"))

        failing_service = CourtroomOrchestratorService(
            judge_service=__import__(
                "app.core.judge.service", fromlist=["JudgeService"]
            ).JudgeService(llm_client=mock),
            opposing_counsel_service=__import__(
                "app.core.opposing_counsel.service", fromlist=["OpposingCounselService"]
            ).OpposingCounselService(llm_client=mock),
        )

        app.dependency_overrides[get_orchestrator_service] = lambda: failing_service

        try:
            token, _ = register_and_login("rec")
            session_id = create_session(token)
            turn = add_turn(token, session_id, "Recovery test argument.")
            original_turn_id = turn["id"]

            # Orchestration fails
            orch_res = client.post(
                f"/api/v1/sessions/{session_id}/orchestrate",
                headers={"Authorization": f"Bearer {token}"},
                json={"user_prompt": "Recovery test argument."},
            )
            assert orch_res.status_code == 503, "Provider failure must yield 503"

            # Student turn is still in the transcript
            transcript = client.get(
                f"/api/v1/sessions/{session_id}/turns",
                headers={"Authorization": f"Bearer {token}"},
            ).json()
            turn_ids = [t["id"] for t in transcript]
            assert original_turn_id in turn_ids, (
                "Student turn must be preserved in transcript after orchestration failure"
            )
        finally:
            app.dependency_overrides.pop(get_orchestrator_service, None)

    def test_orchestration_succeeds_after_provider_recovers(self):
        """After a provider failure, a subsequent orchestration call with the
        recovered provider must generate AI turns."""
        from app.core.llm.exceptions import LLMAPIError
        from app.core.orchestration.service import CourtroomOrchestratorService

        mock_failing = MockLLMClient()
        mock_failing.set_error(LLMAPIError("Outage"))
        failing_service = CourtroomOrchestratorService(
            judge_service=__import__(
                "app.core.judge.service", fromlist=["JudgeService"]
            ).JudgeService(llm_client=mock_failing),
            opposing_counsel_service=__import__(
                "app.core.opposing_counsel.service", fromlist=["OpposingCounselService"]
            ).OpposingCounselService(llm_client=mock_failing),
        )

        token, _ = register_and_login("rec2")
        session_id = create_session(token)
        add_turn(token, session_id, "First argument.")

        # First orchestration fails
        app.dependency_overrides[get_orchestrator_service] = lambda: failing_service
        try:
            orch_fail = client.post(
                f"/api/v1/sessions/{session_id}/orchestrate",
                headers={"Authorization": f"Bearer {token}"},
                json={"user_prompt": "First argument."},
            )
            assert orch_fail.status_code == 503
        finally:
            app.dependency_overrides.pop(get_orchestrator_service, None)

        # Second turn submitted after recovery
        add_turn(token, session_id, "Follow-up argument.")

        # Provider recovers; orchestration with default mock succeeds
        orch_ok = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"user_prompt": "Follow-up argument."},
        )
        assert orch_ok.status_code == 200
        result = orch_ok.json()
        assert len(result["turns_generated"]) > 0, "Recovered orchestration must generate AI turns"

    def test_duplicate_student_turn_not_created_on_orchestration_retry(self):
        """Submitting a new student turn to retry AI must not create the original
        student turn twice — each POST /turns creates one new distinct turn."""
        token, _ = register_and_login("nodupret")
        session_id = create_session(token)

        t1 = add_turn(token, session_id, "My argument.")
        t2 = add_turn(token, session_id, "My argument.")  # deliberately identical text

        # Both have distinct IDs despite identical text
        assert t1["id"] != t2["id"]
        transcript = client.get(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
        # Exactly 2 learner turns
        learner_turns = [t for t in transcript if t["speaker_type"] == "learner"]
        assert len(learner_turns) == 2


# ─────────────────────────────────────────────────────────────────────────────
# Task 7H: Concurrent action prevention / session-wide guards
# ─────────────────────────────────────────────────────────────────────────────

class TestSessionGuards:
    """Verify server-side guards against conflicting actions."""

    def test_completed_session_rejects_new_turns(self):
        from app.core.scoring import REQUIRED_CRITERIA

        token, _ = register_and_login("compl")
        session_id = create_session(token)
        add_turn(token, session_id, "Argument before completion.")

        # Complete session using the proper 8-criterion format
        passing_criteria = [
            {"criterion_code": c, "score": 90.0, "explanation": "Pass"}
            for c in REQUIRED_CRITERIA
        ]
        comp = client.post(
            f"/api/v1/sessions/{session_id}/complete",
            headers={"Authorization": f"Bearer {token}"},
            json=passing_criteria,
        )
        assert comp.status_code == 200

        # Further turns must be rejected
        res = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": "Post-completion attempt."},
        )
        assert res.status_code == 409

    def test_completed_session_rejects_orchestration(self):
        from app.core.scoring import REQUIRED_CRITERIA

        token, _ = register_and_login("compl2")
        session_id = create_session(token)
        add_turn(token, session_id, "Pre-completion argument.")

        passing_criteria = [
            {"criterion_code": c, "score": 90.0, "explanation": "Pass"}
            for c in REQUIRED_CRITERIA
        ]
        client.post(
            f"/api/v1/sessions/{session_id}/complete",
            headers={"Authorization": f"Bearer {token}"},
            json=passing_criteria,
        )

        res = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )
        assert res.status_code == 409

    def test_pending_objection_blocks_second_objection(self):
        token, _ = register_and_login("obj_guard")
        session_id = create_session(token)
        add_turn(token, session_id, "First argument.")

        # First objection — pending
        r1 = client.post(
            f"/api/v1/sessions/{session_id}/objections",
            headers={"Authorization": f"Bearer {token}"},
            json={"objection_type": "hearsay", "grounds": "Out of court statement."},
        )
        assert r1.status_code == 201
        assert r1.json()["ruling"] == "pending"

        # Second objection while first is pending — must be rejected
        r2 = client.post(
            f"/api/v1/sessions/{session_id}/objections",
            headers={"Authorization": f"Bearer {token}"},
            json={"objection_type": "relevance", "grounds": "Irrelevant line of questioning."},
        )
        assert r2.status_code == 409

    def test_stage_5_blocks_student_turns(self):
        token, _ = register_and_login("s5guard")
        session_id = create_session(token)
        advance_to_stage(token, session_id, 5)

        res = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": "Trying to speak during Judicial Determination."},
        )
        assert res.status_code == 409

    def test_advance_stage_cap_at_5(self):
        token, _ = register_and_login("stagecap")
        session_id = create_session(token)
        advance_to_stage(token, session_id, 5)

        # Already at 5 — advance should return 5
        res = client.post(
            f"/api/v1/sessions/{session_id}/advance",
            headers={"Authorization": f"Bearer {token}"},
        )
        # Backend caps at 5; stage remains 5
        assert res.status_code == 200
        assert res.json()["current_stage"] == 5


# ─────────────────────────────────────────────────────────────────────────────
# Task 7I: Session state restoration
# ─────────────────────────────────────────────────────────────────────────────

class TestSessionRestoration:
    """Backend is the source of truth; session state can be restored from it."""

    def test_session_stage_persists_across_calls(self):
        token, _ = register_and_login("restore")
        session_id = create_session(token)
        advance_to_stage(token, session_id, 3)

        # Fetch session directly
        res = client.get(
            f"/api/v1/sessions/{session_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        assert res.json()["current_stage"] == 3

    def test_full_transcript_retrievable_after_multiple_turns(self):
        token, _ = register_and_login("full_tr")
        session_id = create_session(token)
        for i in range(6):
            add_turn(token, session_id, f"Argument number {i}.")

        transcript = client.get(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
        assert len(transcript) == 6
        # All IDs are integers
        for turn in transcript:
            assert isinstance(turn["id"], int)
        # Ordered by sequence_no
        seq_nums = [t["sequence_no"] for t in transcript]
        assert seq_nums == sorted(seq_nums)

    def test_presented_evidence_persists_across_requests(self):
        from app.seed import seed as seed_db
        seed_db()

        g = guest_auth()
        token = g["access_token"]
        session_id = g["session_id"]

        res = client.post(
            f"/api/v1/sessions/{session_id}/evidence",
            headers={"Authorization": f"Bearer {token}"},
            json={"evidence_id": "doc-1"},
        )
        assert res.status_code == 201

        # Retrieve and confirm persistence
        evidence = client.get(
            f"/api/v1/sessions/{session_id}/evidence",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
        evidence_ids = [e["evidence_id"] for e in evidence]
        assert "doc-1" in evidence_ids

    def test_objections_persist_across_requests(self):
        token, _ = register_and_login("objp")
        session_id = create_session(token)
        add_turn(token, session_id, "Leading question was just asked.")

        client.post(
            f"/api/v1/sessions/{session_id}/objections",
            headers={"Authorization": f"Bearer {token}"},
            json={"objection_type": "leading", "grounds": "Counsel is leading the witness."},
        )

        objections = client.get(
            f"/api/v1/sessions/{session_id}/objections",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
        assert len(objections) == 1
        assert objections[0]["objection_type"] == "leading"


# ─────────────────────────────────────────────────────────────────────────────
# Courtroom Regression Suite (Task 7 requirement §16-F)
# ─────────────────────────────────────────────────────────────────────────────

class TestCourtroomRegression:
    """Full regression covering all required Phase 7 acceptance criteria."""

    def test_all_five_objection_types_accepted(self):
        """All five product-visible objection types must be accepted."""
        product_types = ["hearsay", "relevance", "leading", "speculation", "lack_of_foundation"]
        for obj_type in product_types:
            assert obj_type in VALID_OBJECTION_TYPES, (
                f"Objection type '{obj_type}' must be in VALID_OBJECTION_TYPES"
            )

    def test_all_objection_types_accepted_via_api(self):
        """POST /objections accepts all five product-visible types."""
        product_types = ["hearsay", "relevance", "leading", "speculation", "lack_of_foundation"]
        for obj_type in product_types:
            token, _ = register_and_login(f"obj_{obj_type[:4]}")
            session_id = create_session(token)
            add_turn(token, session_id, f"Argument for {obj_type} objection test.")

            res = client.post(
                f"/api/v1/sessions/{session_id}/objections",
                headers={"Authorization": f"Bearer {token}"},
                json={"objection_type": obj_type, "grounds": f"Testing {obj_type}."},
            )
            assert res.status_code == 201, (
                f"Objection type '{obj_type}' should be accepted; got {res.status_code}"
            )
            assert res.json()["ruling"] == "pending"

    def test_six_stages_progress_correctly(self):
        token, _ = register_and_login("sixstg")
        session_id = create_session(token)

        for expected_stage in range(1, 6):
            res = client.post(
                f"/api/v1/sessions/{session_id}/advance",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert res.status_code == 200
            assert res.json()["current_stage"] == expected_stage

    def test_session_completion_locks_out_subsequent_actions(self):
        from app.core.scoring import REQUIRED_CRITERIA

        token, _ = register_and_login("lock")
        session_id = create_session(token)
        add_turn(token, session_id, "Pre-completion submission.")

        passing_criteria = [
            {"criterion_code": c, "score": 90.0, "explanation": "Pass"}
            for c in REQUIRED_CRITERIA
        ]
        complete_res = client.post(
            f"/api/v1/sessions/{session_id}/complete",
            headers={"Authorization": f"Bearer {token}"},
            json=passing_criteria,
        )
        assert complete_res.status_code in (200, 201)

        # Further submissions locked
        turn_res = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": "Post-completion attempt."},
        )
        assert turn_res.status_code == 409

        # Further stage advances locked
        adv_res = client.post(
            f"/api/v1/sessions/{session_id}/advance",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert adv_res.status_code == 409

    def test_guest_session_launch_and_turn_submission(self):
        g = guest_auth()
        assert "access_token" in g
        assert "session_id" in g
        token = g["access_token"]
        session_id = g["session_id"]

        res = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": "Guest advocate opening statement."},
        )
        assert res.status_code == 201
        assert res.json()["speaker_type"] == "learner"

    def test_guest_session_isolation(self):
        """A guest cannot access a different session even with a valid guest token."""
        g1 = guest_auth()
        g2 = guest_auth()
        token1 = g1["access_token"]
        session_id2 = g2["session_id"]

        res = client.get(
            f"/api/v1/sessions/{session_id2}",
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert res.status_code == 404

    def test_orchestration_returns_structured_result(self):
        token, _ = register_and_login("orch_struct")
        session_id = create_session(token)
        add_turn(token, session_id, "My opening argument for the court.")

        res = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"user_prompt": "My opening argument for the court."},
        )
        assert res.status_code == 200
        body = res.json()
        assert "session_id" in body
        assert "current_stage" in body
        assert "turns_generated" in body
        assert "session_completed" in body
        assert isinstance(body["turns_generated"], list)

    def test_orchestration_turns_have_integer_ids(self):
        """Orchestration-generated turns must have integer IDs — required for
        the frontend's canonical String(t.id) strategy."""
        token, _ = register_and_login("orch_ids")
        session_id = create_session(token)
        add_turn(token, session_id, "Tell me about the shipment delay.")

        res = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"user_prompt": "Tell me about the shipment delay."},
        )
        assert res.status_code == 200
        for turn in res.json()["turns_generated"]:
            assert isinstance(turn["id"], int), (
                f"Orchestrated turn ID {turn['id']!r} must be an integer"
            )

    def test_nova_systems_case_dossier_accessible(self):
        """The contract_breach_demo case must be retrievable."""
        res = client.get("/api/v1/simulations/contract_breach_demo")
        assert res.status_code == 200
        body = res.json()
        assert body.get("slug") == "contract_breach_demo" or "Nova" in body.get("title", "")

    def test_evidence_tender_and_retrieval(self):
        from app.seed import seed as seed_db
        seed_db()

        g = guest_auth()
        token = g["access_token"]
        session_id = g["session_id"]

        res = client.post(
            f"/api/v1/sessions/{session_id}/evidence",
            headers={"Authorization": f"Bearer {token}"},
            json={"evidence_id": "doc-1"},
        )
        assert res.status_code == 201
        assert res.json()["evidence_id"] == "doc-1"

        # Duplicate tender rejected
        dup = client.post(
            f"/api/v1/sessions/{session_id}/evidence",
            headers={"Authorization": f"Bearer {token}"},
            json={"evidence_id": "doc-1"},
        )
        assert dup.status_code == 409

    def test_stage_2_and_3_produce_witness_turns(self):
        """In Stages 2 and 3, the orchestrator must generate witness turns."""
        token, _ = register_and_login("wit_stage")
        session_id = create_session(token)
        advance_to_stage(token, session_id, 2)
        add_turn(token, session_id, "Ms. Rostova, please describe the sensor condition.")

        res = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={"user_prompt": "Ms. Rostova, please describe the sensor condition."},
        )
        assert res.status_code == 200
        speaker_types = [t["speaker_type"] for t in res.json()["turns_generated"]]
        assert "witness" in speaker_types, "Stage 2 orchestration must include a witness turn"

    def test_final_judgment_at_stage_5_completes_session(self):
        """POST /orchestrate at stage 5 must complete the session."""
        token, _ = register_and_login("final_j")
        session_id = create_session(token)
        advance_to_stage(token, session_id, 5)

        res = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["session_completed"] is True
        assert body["current_stage"] == 5
        speaker_types = [t["speaker_type"] for t in body["turns_generated"]]
        assert "judge" in speaker_types

    def test_post_completion_orchestration_rejected(self):
        """After session_completed, further orchestration must return 409."""
        token, _ = register_and_login("post_orch")
        session_id = create_session(token)
        advance_to_stage(token, session_id, 5)

        # Complete the session
        client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )

        # Second orchestration must be rejected
        res2 = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )
        assert res2.status_code == 409

    def test_unauthenticated_requests_rejected(self):
        """All trial endpoints must require authentication."""
        endpoints_and_methods = [
            ("GET", "/api/v1/sessions/999/turns"),
            ("POST", "/api/v1/sessions/999/turns"),
            ("POST", "/api/v1/sessions/999/orchestrate"),
            ("GET", "/api/v1/sessions/999/objections"),
            ("POST", "/api/v1/sessions/999/advance"),
        ]
        for method, path in endpoints_and_methods:
            res = client.request(method, path)
            assert res.status_code in (401, 403), (
                f"{method} {path} must require auth; got {res.status_code}"
            )
