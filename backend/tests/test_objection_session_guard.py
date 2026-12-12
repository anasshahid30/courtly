"""
Task 6G: Focused tests for Session-Level Pending Objection Guard (DEF-01).

Verifies that:
1. A session may have at most ONE unresolved pending objection at any moment.
2. The check is session-level, preventing duplicate pending objections across:
   - Same type
   - Different type
   - Different turn
   - Different stage
3. Once an objection is resolved (sustained or overruled), new objections are permitted.
4. Separate sessions do not block each other.
5. Repeated conflicting submissions leave no extra records in the database.
6. Existing objection evaluation workflow remains functional.
7. Concurrent submissions are handled safely by application logic and database constraint.
"""

import concurrent.futures

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Objection
from tests.test_trial import create_session, register_and_login

client = TestClient(app)


def _setup_session_with_turns(num_turns: int = 1, prefix: str = "obj_guard") -> tuple[str, int, list[int]]:
    """Helper to register user, create session, and add learner turns."""
    token, _ = register_and_login(prefix)
    session_id = create_session(token)
    turn_ids = []
    for i in range(num_turns):
        res = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": f"Courtroom submission turn {i + 1}."},
        )
        assert res.status_code == 201
        turn_ids.append(res.json()["id"])
    return token, session_id, turn_ids


def test_first_objection_in_session_returns_201():
    """Scenario A: First objection in an empty session returns 201 Created."""
    token, session_id, turn_ids = _setup_session_with_turns(1, "first_obj")
    res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "turn_id": turn_ids[0],
            "objection_type": "hearsay",
            "grounds": "The witness is relaying out-of-court statements without foundation.",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["session_id"] == session_id
    assert data["turn_id"] == turn_ids[0]
    assert data["objection_type"] == "hearsay"
    assert data["ruling"] == "pending"


def test_second_pending_objection_same_type_returns_409():
    """Second pending objection with same type in the same session returns 409 Conflict."""
    token, session_id, turn_ids = _setup_session_with_turns(1, "same_type")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "hearsay", "grounds": "First hearsay objection."},
    )
    assert res1.status_code == 201

    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "hearsay", "grounds": "Second hearsay objection."},
    )
    assert res2.status_code == 409
    assert "already" in res2.json()["detail"].lower()

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 1
    db.close()


def test_second_pending_objection_different_type_returns_409():
    """Scenario B: Second pending objection with different type in the same session returns 409 Conflict."""
    token, session_id, turn_ids = _setup_session_with_turns(1, "diff_type")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "hearsay", "grounds": "Hearsay objection."},
    )
    assert res1.status_code == 201

    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "relevance", "grounds": "Irrelevant testimony."},
    )
    assert res2.status_code == 409
    assert "already" in res2.json()["detail"].lower()

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 1
    db.close()


def test_second_pending_objection_different_turn_returns_409():
    """Scenario C: Second pending objection targeting a different turn in the same session returns 409 Conflict."""
    token, session_id, turn_ids = _setup_session_with_turns(2, "diff_turn")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "hearsay", "grounds": "Objection to turn 1."},
    )
    assert res1.status_code == 201

    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[1], "objection_type": "speculation", "grounds": "Objection to turn 2."},
    )
    assert res2.status_code == 409
    assert "already" in res2.json()["detail"].lower()

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 1
    db.close()


def test_second_pending_objection_different_stage_returns_409():
    """Scenario D: Pending objection from Stage 0 blocks new objection in Stage 1."""
    token, session_id, turn_ids = _setup_session_with_turns(1, "diff_stage")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "leading", "grounds": "Leading objection in stage 0."},
    )
    assert res1.status_code == 201

    # Advance stage to Stage 1
    adv = client.post(
        f"/api/v1/sessions/{session_id}/advance",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert adv.status_code == 200
    assert adv.json()["current_stage"] == 1

    # Add a turn in Stage 1
    t2 = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Opening argument submission in stage 1."},
    )
    assert t2.status_code == 201
    turn_id_s1 = t2.json()["id"]

    # Attempt second objection while first is still pending
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id_s1, "objection_type": "argumentative", "grounds": "Argumentative in stage 1."},
    )
    assert res2.status_code == 409
    assert "already" in res2.json()["detail"].lower()

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 1
    db.close()


def test_new_objection_after_sustained_ruling():
    """Scenario E: Once a pending objection is sustained, a subsequent objection returns 201."""
    token, session_id, turn_ids = _setup_session_with_turns(2, "after_sustained")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "hearsay", "grounds": "Hearsay statement."},
    )
    assert res1.status_code == 201
    obj1_id = res1.json()["id"]

    # Manually resolve obj1 as sustained
    db = SessionLocal()
    obj1 = db.get(Objection, obj1_id)
    obj1.ruling = "sustained"
    obj1.reasoning = "Sustained by Court."
    db.commit()
    db.close()

    # Now submitting a second objection must succeed with 201
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[1], "objection_type": "relevance", "grounds": "Relevance grounds."},
    )
    assert res2.status_code == 201
    assert res2.json()["ruling"] == "pending"

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 2
    db.close()


def test_new_objection_after_overruled_ruling():
    """Scenario E2: Once a pending objection is overruled, a subsequent objection returns 201."""
    token, session_id, turn_ids = _setup_session_with_turns(2, "after_overruled")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "speculation", "grounds": "Speculation grounds."},
    )
    assert res1.status_code == 201
    obj1_id = res1.json()["id"]

    # Manually resolve obj1 as overruled
    db = SessionLocal()
    obj1 = db.get(Objection, obj1_id)
    obj1.ruling = "overruled"
    obj1.reasoning = "Overruled by Court."
    db.commit()
    db.close()

    # Second objection succeeds
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[1], "objection_type": "argumentative", "grounds": "Argumentative grounds."},
    )
    assert res2.status_code == 201
    assert res2.json()["ruling"] == "pending"

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 2
    db.close()


def test_pending_objection_in_separate_session_does_not_block():
    """Scenario F: A pending objection in Session A does not block creation in Session B."""
    token_a, session_a, turn_ids_a = _setup_session_with_turns(1, "sess_a")
    token_b, session_b, turn_ids_b = _setup_session_with_turns(1, "sess_b")

    # Create pending objection in Session A
    res_a = client.post(
        f"/api/v1/sessions/{session_a}/objections",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"turn_id": turn_ids_a[0], "objection_type": "hearsay", "grounds": "Session A hearsay."},
    )
    assert res_a.status_code == 201

    # Session B should succeed independently
    res_b = client.post(
        f"/api/v1/sessions/{session_b}/objections",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"turn_id": turn_ids_b[0], "objection_type": "hearsay", "grounds": "Session B hearsay."},
    )
    assert res_b.status_code == 201
    assert res_b.json()["session_id"] == session_b


def test_repeated_submission_after_conflict_leaves_no_extra_record():
    """Repeated conflicting submissions leave exactly one objection record in the database."""
    token, session_id, turn_ids = _setup_session_with_turns(1, "repeated_conflict")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "hearsay", "grounds": "Initial objection."},
    )
    assert res1.status_code == 201

    # Attempt 3 duplicate submissions with different types
    for obj_type in ["relevance", "speculation", "leading"]:
        res = client.post(
            f"/api/v1/sessions/{session_id}/objections",
            headers={"Authorization": f"Bearer {token}"},
            json={"turn_id": turn_ids[0], "objection_type": obj_type, "grounds": f"Conflicting {obj_type}."},
        )
        assert res.status_code == 409

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 1
    assert objs[0].objection_type == "hearsay"
    assert objs[0].ruling == "pending"
    db.close()


def test_existing_objection_evaluation_workflow_passes():
    """An unresolved ruling remains pending and blocks later objections pending review."""
    token, session_id, turn_ids = _setup_session_with_turns(2, "eval_workflow")
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[0], "objection_type": "hearsay", "grounds": "Evidentiary defect."},
    )
    assert res1.status_code == 201
    obj_id = res1.json()["id"]

    # Evaluate the objection via the endpoint
    eval_res = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_id}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert eval_res.status_code == 200
    eval_data = eval_res.json()
    assert eval_data["ruling"] == "pending"
    assert eval_data["facilitator_required"] is True
    assert eval_data["judge_turn_id"] is not None
    assert eval_data["reasoning"] is not None

    # Insufficient record information is retained transparently for human review.
    db = SessionLocal()
    db_obj = db.get(Objection, obj_id)
    assert db_obj.ruling == "pending"
    assert db_obj.reasoning.startswith("FACILITATOR_REQUIRED:")
    db.close()

    # A second objection cannot advance the session while facilitator review is pending.
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_ids[1], "objection_type": "relevance", "grounds": "New relevance challenge."},
    )
    assert res2.status_code == 409
    assert "already pending" in res2.json()["detail"]


def test_concurrent_objection_submissions_produce_at_most_one_pending():
    """
    Submitting overlapping concurrent objection requests results in exactly one 201
    and all others 409, with only one objection persisted in the database.
    """
    token, session_id, turn_ids = _setup_session_with_turns(2, "concurrent_sub")

    def submit_obj(turn_id: int, obj_type: str):
        c = TestClient(app)
        return c.post(
            f"/api/v1/sessions/{session_id}/objections",
            headers={"Authorization": f"Bearer {token}"},
            json={"turn_id": turn_id, "objection_type": obj_type, "grounds": f"Concurrent {obj_type}"},
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(submit_obj, turn_ids[0], "hearsay")
        f2 = executor.submit(submit_obj, turn_ids[1], "speculation")
        r1 = f1.result()
        r2 = f2.result()

    statuses = [r1.status_code, r2.status_code]
    assert 201 in statuses, f"Expected at least one 201, got {statuses}"
    assert 409 in statuses, f"Expected at least one 409, got {statuses}"

    db = SessionLocal()
    objs = db.query(Objection).filter(Objection.session_id == session_id).all()
    assert len(objs) == 1
    assert objs[0].ruling == "pending"
    db.close()
