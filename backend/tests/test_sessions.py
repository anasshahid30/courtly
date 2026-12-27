import uuid
from datetime import UTC

import pytest
from fastapi.testclient import TestClient

from app.core.scoring import (
    REQUIRED_CRITERIA,
    is_session_passed,
)
from app.db import SessionLocal
from app.main import app
from app.models import UserSubscription
from app.seed import seed
from tests.scoring_helpers import complete_with_server_evaluation

client = TestClient(app)


@pytest.fixture(autouse=True)
def ensure_db_seeded():
    """Ensure database has levels and cases seeded."""
    seed()


def register_and_login(prefix: str = "advocate", password: str = "StrongPassword123!") -> str:
    """Helper to register and login a user with an isolated unique email, returning access token."""
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.legal"
    reg_res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Advocate User"},
    )
    assert reg_res.status_code == 201
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    return login_res.json()["access_token"]


def make_scores_payload(score_val: float) -> list:
    """Generates valid 8-criteria payload with uniform scores."""
    return [
        {
            "criterion_code": code,
            "score": score_val,
            "explanation": f"Evaluation for {code}",
        }
        for code in sorted(REQUIRED_CRITERIA)
    ]


# ------------------------------------------------------------
# Core Scoring Unit Tests
# ------------------------------------------------------------

def test_scoring_overall_84_9_fails():
    """Overall 84.9 does not pass."""
    scores = {code: 84.9 for code in REQUIRED_CRITERIA}
    passed, overall = is_session_passed(scores)
    assert overall == 84.9
    assert passed is False


def test_scoring_overall_85_0_with_no_criterion_below_40_passes():
    """Overall 85.0 passes when no criterion is below 40."""
    scores = {code: 85.0 for code in REQUIRED_CRITERIA}
    passed, overall = is_session_passed(scores)
    assert overall == 85.0
    assert passed is True


def test_scoring_one_criterion_at_39_fails_even_when_overall_is_90():
    """A criterion at 39 fails even with overall 90."""
    # 7 criteria at 95 (weights sum to 92: 92 * 95 = 8740)
    # 1 criterion (empathy_self_control, weight 8) at 39: 8 * 39 = 312
    # Total = (8740 + 312) / 100 = 90.52
    scores = {code: 95.0 for code in REQUIRED_CRITERIA}
    scores["empathy_self_control"] = 39.0

    passed, overall = is_session_passed(scores)
    assert overall >= 90.0
    assert passed is False, "Session with a criterion score at 39 must fail"


# ------------------------------------------------------------
# Sessions API & Lifecycle Tests
# ------------------------------------------------------------

def test_user_registration_initializes_five_levels_not_started():
    """When a user registers, five LevelProgress rows are created, all NOT_STARTED."""
    token = register_and_login("init_progress")
    res = client.get("/api/v1/levels", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    levels = res.json()
    assert len(levels) == 5
    for lvl in levels:
        assert lvl["status"] == "NOT_STARTED"
        assert lvl["best_score"] is None
        assert lvl["attempts"] == 0


def test_existing_user_without_rows_initializes_on_levels_route():
    """For existing users who have missing rows, create them the first time levels route is called."""
    from datetime import datetime, timedelta

    import jwt
    from argon2 import PasswordHasher

    from app.core.security import ALGORITHM, SECRET_KEY
    from app.models import User

    ph = PasswordHasher()
    db = SessionLocal()
    unique_email = f"direct_db_{uuid.uuid4().hex[:8]}@courtly.legal"
    existing_user = User(
        email=unique_email,
        password_hash=ph.hash("Password123!"),
        full_name="Direct DB User",
    )
    db.add(existing_user)
    db.commit()
    db.refresh(existing_user)
    user_id = existing_user.id
    db.close()

    # Generate token directly
    payload = {"sub": str(user_id), "exp": datetime.now(UTC) + timedelta(minutes=15)}
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    # Call /api/v1/levels
    res = client.get("/api/v1/levels", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    levels = res.json()
    assert len(levels) == 5
    for lvl in levels:
        assert lvl["status"] == "NOT_STARTED"


def test_free_access_is_independent_and_pro_can_start_level_five_directly():
    """Free includes Levels 1-2; Pro case access does not depend on earlier assessment results."""
    seed()
    free_token = register_and_login("direct_free_level2")
    free_headers = {"Authorization": f"Bearer {free_token}"}
    level_two = client.post(
        "/api/v1/sessions",
        json={"case_slug": "level2_shifa_v_mehran_pk_v2"},
        headers=free_headers,
    )
    assert level_two.status_code == 201
    free_progress = client.get("/api/v1/me/progress", headers=free_headers).json()
    assert free_progress["levels"][0]["status"] == "NOT_STARTED"
    assert free_progress["levels"][1]["status"] == "IN_PROGRESS"
    blocked = client.post("/api/v1/sessions", json={"case_slug": "level5_karachi_gateway_v_crescent_pk_v1"}, headers=free_headers)
    assert blocked.status_code == 403
    assert "Courtly Pro" in blocked.json()["detail"]

    pro_token = register_and_login("direct_pro_level5")
    pro_headers = {"Authorization": f"Bearer {pro_token}"}
    user_id = client.get("/api/v1/auth/me", headers=pro_headers).json()["id"]
    db = SessionLocal()
    db.add(UserSubscription(user_id=user_id, tier="pro", status="active", source="test"))
    db.commit()
    db.close()

    res_sess = client.post("/api/v1/sessions", json={"case_slug": "level5_karachi_gateway_v_crescent_pk_v1"}, headers=pro_headers)
    assert res_sess.status_code == 201
    assert res_sess.json()["case_slug"] == "level5_karachi_gateway_v_crescent_pk_v1"
    assert res_sess.json()["level_number"] == 5

    res_levels = client.get("/api/v1/levels", headers=pro_headers)
    levels = res_levels.json()
    assert [level["unlocked"] for level in levels] == [False, False, True, True, True]
    assert levels[4]["status"] == "IN_PROGRESS"
    assert all(levels[index]["status"] == "NOT_STARTED" for index in range(4))


def test_session_lifecycle_and_score_updates():
    """
    Tests:
    - POST /api/v1/sessions marks level IN_PROGRESS
    - Failing session keeps level IN_PROGRESS, updates attempts and best_score
    - Passing session sets level to PASSED, updates attempts and best_score
    """
    token = register_and_login("advocate_lifecycle")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Start session on Level 1
    res_sess = client.post(
        "/api/v1/sessions",
        json={"case_slug": "contract_breach_demo"},
        headers=headers,
    )
    assert res_sess.status_code == 201
    session_id = res_sess.json()["id"]

    # Level 1 is IN_PROGRESS
    res_levels1 = client.get("/api/v1/levels", headers=headers)
    assert res_levels1.json()[0]["status"] == "IN_PROGRESS"

    # 2. Complete session with 84.9 (fails)
    res_fail = complete_with_server_evaluation(client, token, session_id, 84.9)
    assert res_fail.status_code == 200
    assert res_fail.json()["passed"] is False

    # Level 1 remains IN_PROGRESS, attempts = 1, best_score = 84.9
    res_levels2 = client.get("/api/v1/levels", headers=headers)
    lvl1 = res_levels2.json()[0]
    assert lvl1["status"] == "IN_PROGRESS"
    assert lvl1["attempts"] == 1
    assert lvl1["best_score"] == 84.9

    # 3. Retry session and complete with 88.0 (passes)
    res_retry = client.post(
        "/api/v1/sessions",
        json={"case_slug": "contract_breach_demo"},
        headers=headers,
    )
    retry_id = res_retry.json()["id"]

    res_pass = complete_with_server_evaluation(client, token, retry_id, 88.0)
    assert res_pass.status_code == 200
    assert res_pass.json()["passed"] is True

    # Level 1 is now PASSED, attempts = 2, best_score = 88.0
    res_levels3 = client.get("/api/v1/levels", headers=headers)
    lvl1_updated = res_levels3.json()[0]
    assert lvl1_updated["status"] == "PASSED"
    assert lvl1_updated["attempts"] == 2
    assert lvl1_updated["best_score"] == 88.0


def test_user_cannot_read_another_users_session():
    """A user cannot read another user's session (existing-but-not-owned returns 403)."""
    token_owner = register_and_login("owner")
    token_stranger = register_and_login("stranger")

    # Owner creates session
    res = client.post(
        "/api/v1/sessions",
        json={"case_slug": "contract_breach_demo"},
        headers={"Authorization": f"Bearer {token_owner}"},
    )
    assert res.status_code == 201
    session_id = res.json()["id"]

    # Owner can read it
    res_owner_read = client.get(
        f"/api/v1/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_owner}"},
    )
    assert res_owner_read.status_code == 200
    assert res_owner_read.json()["id"] == session_id

    # Stranger tries to read an existing session they do not own -> 403
    res_stranger_read = client.get(
        f"/api/v1/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_stranger}"},
    )
    assert res_stranger_read.status_code == 403, "Other user's existing session must return 403"
    # The generic message must not reveal the resource's contents or owner.
    assert "permission" in res_stranger_read.json()["detail"].lower()

    # A genuinely nonexistent session must still return 404 (not 403).
    res_missing = client.get(
        "/api/v1/sessions/999999999",
        headers={"Authorization": f"Bearer {token_stranger}"},
    )
    assert res_missing.status_code == 404, "Nonexistent session must return 404"


def test_complete_session_criterion_validation():
    """Missing or extra criterion codes return 422."""
    token = register_and_login("validation_user")
    headers = {"Authorization": f"Bearer {token}"}

    res_sess = client.post(
        "/api/v1/sessions",
        json={"case_slug": "contract_breach_demo"},
        headers=headers,
    )
    session_id = res_sess.json()["id"]

    # Missing criterion (7 instead of 8)
    incomplete_scores = [
        {"criterion_code": "anticipating_counter_moves", "score": 85.0, "explanation": "test"}
    ]
    res_missing = client.post(
        f"/api/v1/sessions/{session_id}/complete",
        json=incomplete_scores,
        headers=headers,
    )
    assert res_missing.status_code == 422

    # Extra unknown criterion
    extra_scores = make_scores_payload(85.0)
    extra_scores.append({"criterion_code": "unknown_extra_code", "score": 85.0, "explanation": "bad"})
    res_extra = client.post(
        f"/api/v1/sessions/{session_id}/complete",
        json=extra_scores,
        headers=headers,
    )
    assert res_extra.status_code == 422
