import uuid

from fastapi.testclient import TestClient

from app.main import app
from tests.scoring_helpers import complete_with_server_evaluation, mark_completed_for_lock_test

client = TestClient(app)


def register_and_login(prefix: str = "trial_user") -> tuple[str, int]:
    """Helper to register and login a user, returning (token, user_id)."""
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.dev"
    password = "StrongPassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Trial Advocate"},
    )
    user_id = reg.json()["id"]
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    token = login.json()["access_token"]
    return token, user_id


def create_session(token: str, case_slug: str = "contract-breach-demo") -> int:
    """Helper to create a session for testing."""
    res = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_slug": case_slug},
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_learner_can_add_turn_and_fetch_transcript():
    """A learner can append dialogue turns and retrieve the ordered transcript."""
    token, _ = register_and_login("transcript_owner")
    session_id = create_session(token)

    # 1. Add first turn
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "May it please the court, plaintiff is ready for opening statements."},
    )
    assert res1.status_code == 201
    turn1 = res1.json()
    assert turn1["session_id"] == session_id
    assert turn1["sequence_no"] == 1
    assert turn1["speaker_type"] == "learner"
    assert turn1["stage_index"] == 0
    assert "plaintiff is ready" in turn1["text"]

    # 2. Add second turn
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "We intend to demonstrate deliberate breach of section 4.2."},
    )
    assert res2.status_code == 201
    turn2 = res2.json()
    assert turn2["sequence_no"] == 2

    # 3. Retrieve transcript in order
    transcript_res = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert transcript_res.status_code == 200
    transcript = transcript_res.json()
    assert len(transcript) == 2
    assert transcript[0]["sequence_no"] == 1
    assert transcript[1]["sequence_no"] == 2


def test_learner_turn_preserves_recognition_output_exactly():
    token, _ = register_and_login("verbatim_turn")
    session_id = create_session(token)
    recognized = "  Um, I mean—May it please the Court.  "
    response = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": recognized},
    )
    assert response.status_code == 201
    assert response.json()["text"] == recognized


def test_another_user_gets_403_on_same_session():
    """A user attempting to access turns, objections, or advance on another user's existing session gets 403."""
    token_owner, _ = register_and_login("session_owner")
    token_stranger, _ = register_and_login("session_stranger")

    session_id = create_session(token_owner)

    # Stranger attempts to add turn
    res_turn = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token_stranger}"},
        json={"text": "I am an interloper trying to speak."},
    )
    assert res_turn.status_code == 403
    assert "permission" in res_turn.json()["detail"].lower()

    # Stranger attempts to read transcript
    res_transcript = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token_stranger}"},
    )
    assert res_transcript.status_code == 403

    # Stranger attempts to advance stage
    res_advance = client.post(
        f"/api/v1/sessions/{session_id}/advance",
        headers={"Authorization": f"Bearer {token_stranger}"},
    )
    assert res_advance.status_code == 403

    # Stranger attempts to post objection
    res_obj = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token_stranger}"},
        json={"turn_id": 1, "objection_type": "hearsay", "grounds": "Unauthorized"},
    )
    assert res_obj.status_code == 403


def test_turn_on_completed_session_returns_409():
    """Attempting to add a dialogue turn to a COMPLETED session returns 409 Conflict."""
    token, _ = register_and_login("completed_session_advocate")
    session_id = create_session(token)

    # Simulate the persisted completed state; this test covers the turn lock.
    mark_completed_for_lock_test(session_id)

    # Try to add turn to completed session
    res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Your Honor, one final remark after adjournment."},
    )
    assert res.status_code == 409
    assert "not in progress" in res.json()["detail"]


def test_objection_on_turn_from_different_session_returns_422():
    """Raising an objection referencing a turn from a different session returns 422."""
    token, _ = register_and_login("objection_checker")

    # Session 1 with turn
    session1 = create_session(token)
    t1_res = client.post(
        f"/api/v1/sessions/{session1}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Statement made in session 1."},
    )
    turn1_id = t1_res.json()["id"]

    # Session 2
    session2 = create_session(token)

    # Attempt to raise objection in session 2 using turn1_id from session 1
    res = client.post(
        f"/api/v1/sessions/{session2}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "turn_id": turn1_id,
            "objection_type": "hearsay",
            "grounds": "The witness heard this second-hand.",
        },
    )
    assert res.status_code == 422
    assert "does not belong to session" in res.json()["detail"]


def test_advance_stops_at_5():
    """Advancing a session increments current_stage by one and caps at 5."""
    token, _ = register_and_login("advance_advocate")
    session_id = create_session(token)

    # Initially current_stage is 0
    # Advance through stages 1 to 5
    for expected_stage in range(1, 6):
        res = client.post(
            f"/api/v1/sessions/{session_id}/advance",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["current_stage"] == expected_stage
        assert data["stage"] == expected_stage

    # 6th advance: must not exceed 5
    res6 = client.post(
        f"/api/v1/sessions/{session_id}/advance",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res6.status_code == 200
    assert res6.json()["current_stage"] == 5

    # 7th advance: remains 5
    res7 = client.post(
        f"/api/v1/sessions/{session_id}/advance",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res7.status_code == 200
    assert res7.json()["current_stage"] == 5


def test_new_objection_has_ruling_pending():
    """A newly created objection has ruling 'pending' and no automatic ruling is made."""
    token, _ = register_and_login("pending_objection_user")
    session_id = create_session(token)

    # Create a turn to object to
    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Mr. Smith told me that he knew the defendant breached the deal."},
    )
    turn_id = turn_res.json()["id"]

    # Raise objection
    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "turn_id": turn_id,
            "objection_type": "hearsay",
            "grounds": "Statement made out of court offered to prove the truth of the matter asserted.",
        },
    )
    assert obj_res.status_code == 201
    objection = obj_res.json()

    assert objection["session_id"] == session_id
    assert objection["turn_id"] == turn_id
    assert objection["objection_type"] == "hearsay"
    assert "out of court" in objection["grounds"]
    assert objection["ruling"] == "pending", "Initial ruling must strictly be 'pending'"
    assert objection["reasoning"] is None, "No reasoning should be auto-generated without AI judge"


def test_whitespace_only_turn_returns_422():
    """Whitespace-only turn submissions must be rejected with 422."""
    token, _ = register_and_login("whitespace_turn")
    session_id = create_session(token)

    res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "   \n\t  "},
    )
    assert res.status_code == 422


def test_invalid_token_on_turn_returns_401():
    """Invalid or expired JWT must be rejected with 401 on turn submission."""
    token, _ = register_and_login("bad_token_turn")
    session_id = create_session(token)

    res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": "Bearer invalid.jwt.token"},
        json={"text": "May it please the Court."},
    )
    assert res.status_code == 401


def test_guest_auth_creates_session_and_bound_jwt():
    """POST /api/v1/auth/guest creates a guest user, Foundation session, and 2h bound JWT."""
    import jwt

    from app.core.security import ALGORITHM, SECRET_KEY
    from app.seed import seed

    seed()
    res = client.post("/api/v1/auth/guest")
    assert res.status_code == 201
    data = res.json()

    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 7200
    assert data["case_slug"] == "contract_breach_demo"
    assert data["level_number"] == 1
    assert data["user"]["role"] == "guest"

    claims = jwt.decode(data["access_token"], SECRET_KEY, algorithms=[ALGORITHM])
    assert claims["role"] == "guest"
    assert claims["is_guest"] is True
    assert claims["session_id"] == data["session_id"]


def test_guest_can_submit_turn_and_retrieve_transcript():
    """A guest with a valid guest JWT can submit turns and retrieve the persisted transcript."""
    from app.seed import seed

    seed()
    guest_res = client.post("/api/v1/auth/guest")
    assert guest_res.status_code == 201
    token = guest_res.json()["access_token"]
    session_id = guest_res.json()["session_id"]

    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Claimant relies on the Master Freight Agreement executed on March 1, 2025."},
    )
    assert turn_res.status_code == 201
    turn_data = turn_res.json()
    assert turn_data["session_id"] == session_id
    assert turn_data["speaker_type"] == "learner"
    assert "Master Freight Agreement" in turn_data["text"]

    transcript_res = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert transcript_res.status_code == 200
    turns = transcript_res.json()
    assert len(turns) == 1
    assert turns[0]["id"] == turn_data["id"]


def test_guest_jwt_session_binding_rejects_other_session():
    """A guest JWT bound to one session cannot access or submit turns to another session."""
    from app.seed import seed

    seed()
    guest_a = client.post("/api/v1/auth/guest").json()
    token_a = guest_a["access_token"]

    # Create a second session for the same guest user via POST /api/v1/sessions
    other_sess = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"case_slug": "contract_breach_demo"},
    )
    assert other_sess.status_code == 201
    other_session_id = other_sess.json()["id"]

    # Attempting to post a turn to the unbound session with token_a must return 403
    res = client.post(
        f"/api/v1/sessions/{other_session_id}/turns",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"text": "Attempting cross-session turn."},
    )
    assert res.status_code == 403


def test_guest_cannot_start_pro_level_session():
    """Guests have default Free access to Levels 1–2, not Pro-only Level 3."""
    from app.db import SessionLocal
    from app.models import Case
    from app.seed import seed

    seed()
    db = SessionLocal()
    try:
        if not db.query(Case).filter(Case.slug == "level_3_demo").first():
            db.add(
                Case(
                    slug="level_3_demo",
                    title="Level 3 Test Case",
                    jurisdiction="Demo",
                    domain_slug="contract",
                    level_number=3,
                    case_json="{}",
                )
            )
            db.commit()
    finally:
        db.close()

    guest = client.post("/api/v1/auth/guest").json()
    res = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {guest['access_token']}"},
        json={"case_slug": "level_3_demo"},
    )
    assert res.status_code == 403


def test_evidence_presentation_and_retrieval():
    """Distinct evidence persists, and duplicate retries return the same record."""
    from app.seed import seed

    seed()
    guest = client.post("/api/v1/auth/guest").json()
    token = guest["access_token"]
    session_id = guest["session_id"]

    # Present valid document from contract_breach_demo
    res = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["session_id"] == session_id
    assert data["evidence_id"] == "doc-1"
    assert data["title"] == "Master Freight Agreement"

    # A retry after the first durable presentation returns the same record.
    dup = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )
    assert dup.status_code == 200
    assert dup.json()["id"] == data["id"]

    second_exhibit = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-2"},
    )
    assert second_exhibit.status_code == 201
    listed = client.get(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert len(listed.json()) == 2

    # Retrieve presented evidence
    list_res = client.get(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) == 2
    assert items[0]["evidence_id"] == "doc-1"
    assert items[1]["evidence_id"] == "doc-2"


def test_evidence_from_another_case_rejected():
    """Presenting an evidence_id not in the active case dossier returns 422."""
    from app.seed import seed

    seed()
    guest = client.post("/api/v1/auth/guest").json()
    res = client.post(
        f"/api/v1/sessions/{guest['session_id']}/evidence",
        headers={"Authorization": f"Bearer {guest['access_token']}"},
        json={"evidence_id": "nonexistent-doc-999"},
    )
    assert res.status_code == 422


def test_evidence_unauthorized_and_guest_binding():
    """Unauthenticated users get 401/403 and a cross-user or unbound-guest access gets 403 on other sessions."""
    from app.seed import seed

    seed()
    guest_a = client.post("/api/v1/auth/guest").json()
    token_a = guest_a["access_token"]
    session_a = guest_a["session_id"]

    # Unauthenticated user
    no_auth = client.post(
        f"/api/v1/sessions/{session_a}/evidence",
        json={"evidence_id": "doc-1"},
    )
    assert no_auth.status_code in (401, 403)

    # Another user accessing an existing session they do not own gets 403
    other_token, _ = register_and_login("other_ev_user")
    other_res = client.post(
        f"/api/v1/sessions/{session_a}/evidence",
        headers={"Authorization": f"Bearer {other_token}"},
        json={"evidence_id": "doc-1"},
    )
    assert other_res.status_code == 403

    # Guest token bound to session_a cannot present on another session owned by same guest
    other_sess = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"case_slug": "contract_breach_demo"},
    ).json()
    cross_res = client.post(
        f"/api/v1/sessions/{other_sess['id']}/evidence",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"evidence_id": "doc-1"},
    )
    assert cross_res.status_code == 403


def test_objection_validation_retrieval_and_completed_session():
    """Objections validate grounds/type, can be retrieved, and fail with 409 on completed sessions."""
    from app.seed import seed

    seed()
    token, _ = register_and_login("obj_full")
    session_id = create_session(token)

    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Witness testified about what a third party told him."},
    )
    turn_id = turn_res.json()["id"]

    # Whitespace-only grounds -> 422
    bad_grounds = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "hearsay", "grounds": "   "},
    )
    assert bad_grounds.status_code == 422

    # Invalid objection_type -> 422
    bad_type = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "made_up_type", "grounds": "Improper."},
    )
    assert bad_type.status_code == 422

    # Valid objection -> 201 with ruling='pending'
    ok_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "hearsay", "grounds": "Out-of-court statement."},
    )
    assert ok_res.status_code == 201
    assert ok_res.json()["ruling"] == "pending"

    # Retrieval via GET /objections
    list_res = client.get(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1
    assert list_res.json()[0]["objection_type"] == "hearsay"

    # Complete the session, then verify objection returns 409
    mark_completed_for_lock_test(session_id)

    closed_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "relevance", "grounds": "Late objection."},
    )
    assert closed_res.status_code == 409


def test_guest_objection_session_binding():
    """A guest JWT bound to session A cannot raise or list objections on session B."""
    from app.seed import seed

    seed()
    guest_a = client.post("/api/v1/auth/guest").json()
    token_a = guest_a["access_token"]

    sess_b = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"case_slug": "contract_breach_demo"},
    ).json()

    res = client.post(
        f"/api/v1/sessions/{sess_b['id']}/objections",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"turn_id": 1, "objection_type": "hearsay", "grounds": "Cross-session test."},
    )
    assert res.status_code == 403

    get_res = client.get(
        f"/api/v1/sessions/{sess_b['id']}/objections",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert get_res.status_code == 403


# ===========================================================================
# Task 4C: Backend-Controlled Stage Management Tests
# ===========================================================================


def test_advance_on_completed_session_returns_409():
    """Advancing stage on a COMPLETED trial session returns HTTP 409 Conflict."""
    token, _ = register_and_login("completed_stage_advocate")
    session_id = create_session(token)

    # Complete the session
    comp_res = complete_with_server_evaluation(client, token, session_id, 88.0)
    assert comp_res.status_code == 200

    # Advance must be rejected
    adv_res = client.post(
        f"/api/v1/sessions/{session_id}/advance",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert adv_res.status_code == 409
    assert "Cannot advance stage on a completed or inactive session" in adv_res.json()["detail"]


def test_guest_can_advance_own_session_and_retrieve_persisted_stage():
    """A guest session advances its stage in SQLite and GET /sessions/{id} returns the new current_stage."""
    from app.seed import seed

    seed()
    guest = client.post("/api/v1/auth/guest").json()
    token = guest["access_token"]
    session_id = guest["session_id"]

    # Initial session retrieval: current_stage is 0
    init_res = client.get(
        f"/api/v1/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert init_res.status_code == 200
    assert init_res.json()["current_stage"] == 0

    # Advance stage to 1
    adv_res = client.post(
        f"/api/v1/sessions/{session_id}/advance",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert adv_res.status_code == 200
    assert adv_res.json()["current_stage"] == 1
    assert adv_res.json()["stage"] == 1

    # Persisted check: retrieve session again and confirm current_stage == 1
    after_res = client.get(
        f"/api/v1/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert after_res.status_code == 200
    assert after_res.json()["current_stage"] == 1


def test_guest_cannot_advance_unbound_session_of_same_guest_user():
    """A guest JWT bound to session A is rejected (HTTP 403) when attempting to advance session B, even if session B was created by the same guest identity."""
    from app.seed import seed

    seed()
    guest_a = client.post("/api/v1/auth/guest").json()
    token_a = guest_a["access_token"]
    session_a = guest_a["session_id"]

    # Guest user creates a second session B
    sess_b = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"case_slug": "contract_breach_demo"},
    ).json()
    session_b = sess_b["id"]
    assert session_b != session_a

    # Advancing session B with token_a must be rejected with 403 Forbidden
    adv_res = client.post(
        f"/api/v1/sessions/{session_b}/advance",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert adv_res.status_code == 403
    assert "Guest token is not authorized for this session" in adv_res.json()["detail"]


def test_registered_learner_can_advance_and_read_persisted_stage():
    """Registered learners can advance their session multiple stages and retrieve the persisted stage."""
    token, _ = register_and_login("learner_stage_flow")
    session_id = create_session(token)

    # Advance stage 0 -> 1 -> 2
    for s in (1, 2):
        adv = client.post(
            f"/api/v1/sessions/{session_id}/advance",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert adv.status_code == 200
        assert adv.json()["current_stage"] == s

    # Session retrieval reflects stage 2
    get_res = client.get(
        f"/api/v1/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert get_res.status_code == 200
    assert get_res.json()["current_stage"] == 2


# ===========================================================================
# Task 4D: Real Evidence and Objection Operations Tests
# ===========================================================================


def test_evidence_on_completed_session_returns_409():
    """Presenting evidence on a completed session must return 409 Conflict."""
    token, _ = register_and_login("completed_ev_advocate")
    session_id = create_session(token)

    comp = complete_with_server_evaluation(client, token, session_id, 90.0)
    assert comp.status_code == 200

    res = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )
    assert res.status_code == 409
    assert "not in progress" in res.json()["detail"].lower()


def test_evidence_empty_id_returns_422():
    """Presenting evidence with empty or whitespace-only evidence_id returns 422."""
    token, _ = register_and_login("empty_ev_advocate")
    session_id = create_session(token)

    res = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "   "},
    )
    assert res.status_code == 422


def test_unauthorized_user_cannot_list_evidence():
    """A user cannot list presented evidence from another user's existing session (returns 403)."""
    token_owner, _ = register_and_login("ev_owner_user")
    token_stranger, _ = register_and_login("ev_stranger_user")
    session_id = create_session(token_owner)

    # Owner presents doc-1
    pres = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"evidence_id": "doc-1"},
    )
    assert pres.status_code == 201

    # Stranger tries to read evidence on an existing session they do not own -> 403
    res = client.get(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token_stranger}"},
    )
    assert res.status_code == 403


def test_objection_without_turn_id_resolves_to_latest_turn():
    """When turn_id is omitted, objection automatically attaches to the latest turn in session."""
    token, _ = register_and_login("auto_turn_obj_user")
    session_id = create_session(token)

    # Add turn 1
    t1 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "First dialogue utterance."},
    ).json()

    # Add turn 2
    t2 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Second dialogue utterance with improper question."},
    ).json()

    # Submit objection without specifying turn_id
    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "objection_type": "leading",
            "grounds": "Opposing counsel is leading the witness on a crucial issue.",
        },
    )
    assert obj_res.status_code == 201
    data = obj_res.json()
    assert data["turn_id"] == t2["id"]
    assert data["turn_id"] != t1["id"]
    assert data["objection_type"] == "leading"
    assert data["ruling"] == "pending"


def test_objection_with_no_turns_in_session_returns_422():
    """Submitting an objection when no turns exist in the session returns 422."""
    token, _ = register_and_login("no_turn_obj_user")
    session_id = create_session(token)

    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "objection_type": "relevance",
            "grounds": "Premature objection before any dialogue.",
        },
    )
    assert obj_res.status_code == 422
    assert "no turns exist" in obj_res.json()["detail"].lower()


def test_unauthorized_user_cannot_list_objections():
    """A user cannot list recorded objections from another user's existing session (returns 403)."""
    token_owner, _ = register_and_login("obj_owner_user")
    token_stranger, _ = register_and_login("obj_stranger_user")
    session_id = create_session(token_owner)

    # Owner adds turn and objection
    t = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"text": "Dialogue turn for objection."},
    ).json()

    client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"turn_id": t["id"], "objection_type": "hearsay", "grounds": "Hearsay."},
    )

    # Stranger tries to read objections on an existing session they do not own -> 403
    res = client.get(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token_stranger}"},
    )
    assert res.status_code == 403


def test_lack_of_foundation_objection_and_stage5_student_turn_guard():
    """
    Task 6J regression checks:
    - lack_of_foundation is accepted as a valid objection type and ruled upon.
    - Student turns are rejected in Stage 5 (Judicial Determination), where only the Judge speaks.
    """
    from app.seed import seed

    seed()
    guest = client.post("/api/v1/auth/guest", json={"case_slug": "contract_breach_demo"}).json()
    token = guest["access_token"]
    session_id = guest["session_id"]

    t_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Exhibit doc-2 establishes moisture damage at arrival."},
    )
    assert t_res.status_code == 201
    turn_id = t_res.json()["id"]

    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "turn_id": turn_id,
            "objection_type": "lack_of_foundation",
            "grounds": "Exhibit has not been authenticated on the record.",
        },
    )
    assert obj_res.status_code == 201
    assert obj_res.json()["objection_type"] == "lack_of_foundation"

    eval_res = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_res.json()['id']}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["ruling"] == "sustained"
    assert "sustained" in eval_res.json()["judge_spoken_text"].lower()

    # Advance to Stage 5 (Judicial Determination)
    for _ in range(5):
        adv = client.post(
            f"/api/v1/sessions/{session_id}/advance",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert adv.status_code == 200

    # Student turn at Stage 5 must be rejected
    s5_turn = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Attempting unauthorized advocacy during judicial determination."},
    )
    assert s5_turn.status_code == 409
    assert "Stage 5" in s5_turn.json()["detail"]


def test_mock_llm_distinct_participant_personas_and_witness_boundaries():
    """
    Verifies offline MockLLMClient produces distinct role-appropriate dialogue for
    Opposing Counsel, Witness Elena Rostova, Witness Marcus Vance, and Judge Stage 5 judgment.
    """
    from app.seed import seed

    seed()
    guest = client.post("/api/v1/auth/guest", json={"case_slug": "contract_breach_demo"}).json()
    token = guest["access_token"]
    session_id = guest["session_id"]

    # Stage 0 -> Opposing Counsel
    oc_res = client.post(
        f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "Claimant seeks damages."},
    )
    assert oc_res.status_code == 200
    assert "Defendant disputes" in oc_res.json()["text"]

    # Advance to Stage 2 -> Witness Elena Rostova (in-bounds and out-of-bounds)
    for _ in range(2):
        client.post(f"/api/v1/sessions/{session_id}/advance", headers={"Authorization": f"Bearer {token}"})

    elena_ok = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1", "user_prompt": "What did you observe on the container seals?"},
    )
    assert elena_ok.status_code == 200
    assert "moisture ingress" in elena_ok.json()["text"]

    elena_oob = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1", "user_prompt": "Who handled fleet dispatch and weather routing?"},
    )
    assert elena_oob.status_code == 200
    assert "I do not know" in elena_oob.json()["text"]
    assert elena_oob.json()["knowledge_source"] == "outside_knowledge"

    # Advance to Stage 3 -> Witness Marcus Vance
    client.post(f"/api/v1/sessions/{session_id}/advance", headers={"Authorization": f"Bearer {token}"})
    marcus_ok = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-2", "user_prompt": "Why was shipment SL-884 delayed?"},
    )
    assert marcus_ok.status_code == 200
    assert "regional weather" in marcus_ok.json()["text"]

    # Advance to Stage 5 -> Final Judicial Determination
    for _ in range(2):
        client.post(f"/api/v1/sessions/{session_id}/advance", headers={"Authorization": f"Bearer {token}"})
    orch5 = client.post(
        f"/api/v1/sessions/{session_id}/orchestrate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert orch5.status_code == 200
    data5 = orch5.json()
    assert data5["session_completed"] is True
    assert "Nova Systems v. Solis Logistics" in data5["turns_generated"][0]["text"]
