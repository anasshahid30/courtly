import uuid

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.manage import make_admin
from app.models import Session as SessionModel
from app.models import User
from app.seed import seed

client = TestClient(app)


def create_account(prefix: str, *, admin: bool = False) -> tuple[str, int, str]:
    seed()
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.dev"
    password = "StrongPassword123!"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": f"{prefix.title()} Student"},
    )
    assert registered.status_code == 201
    if admin:
        assert make_admin(email)
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return login.json()["access_token"], registered.json()["id"], email


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_admin_statistics_user_search_cases_and_session_oversight_are_database_backed():
    student_token, student_id, student_email = create_account("phase8b3_student")
    admin_token, _admin_id, admin_email = create_account("phase8b3_admin", admin=True)
    created = client.post(
        "/api/v1/sessions",
        headers=auth(student_token),
        json={"case_slug": "contract_breach_demo", "student_side": "defendant_counsel"},
    )
    assert created.status_code == 201
    session_id = created.json()["id"]

    overview = client.get("/api/v1/admin/dashboard", headers=auth(admin_token))
    assert overview.status_code == 200
    assert overview.json()["admin_email"] == admin_email
    counts = overview.json()["overview"]
    assert counts["total_registered_users"] >= 2
    assert counts["student_accounts"] >= 1
    assert counts["in_progress_hearings"] >= 1
    assert sum(counts["evaluation_status_counts"].values()) >= 1
    assert counts["evaluation_failures_persisted"] is False

    users = client.get(
        "/api/v1/admin/users",
        params={"q": student_email, "role": "learner", "subscription_tier": "free"},
        headers=auth(admin_token),
    )
    assert users.status_code == 200
    assert users.json()["total"] == 1
    student = users.json()["items"][0]
    assert student["id"] == student_id
    assert student["practice_activity"]["hearing_count"] == 1
    assert student["academic_progress"]["levels_passed"] == 0
    assert "password" not in str(student).lower()
    assert student["account_status_management"] == "not_supported_by_current_schema"

    cases = client.get("/api/v1/admin/cases", headers=auth(admin_token))
    assert cases.status_code == 200
    assert len(cases.json()) == 10  # Five historical rows plus five active Pakistani versions.
    assert {case["level_number"] for case in cases.json()} == {1, 2, 3, 4, 5}
    assert {case["access_tier"] for case in cases.json()} == {"free", "pro"}
    foundation_case = next(case for case in cases.json() if case["level_number"] == 1)
    assert foundation_case["difficulty"] == "beginner"
    assert foundation_case["summary"]
    assert foundation_case["learning_objectives"]

    hearings = client.get(
        "/api/v1/admin/sessions",
        params={"q": student_email, "status": "IN_PROGRESS"},
        headers=auth(admin_token),
    )
    assert hearings.status_code == 200
    assert hearings.json()["total"] == 1
    saved = hearings.json()["items"][0]
    assert saved["session_id"] == session_id
    assert "Defendant" in saved["student_role"]
    assert saved["evaluation_status"] == "not_started"
    assert saved["transcript_included"] is False
    assert saved["private_client_consultation_included"] is False


def test_every_new_admin_data_endpoint_rejects_student_accounts():
    student_token, _, _ = create_account("phase8b3_forbidden")
    headers = auth(student_token)
    for path in (
        "/api/v1/admin/dashboard",
        "/api/v1/admin/users",
        "/api/v1/admin/sessions",
        "/api/v1/admin/cases",
        "/api/v1/admin/certificates",
        "/api/v1/admin/appeals?status=all",
    ):
        response = client.get(path, headers=headers)
        assert response.status_code == 403, path


def test_admin_user_subscription_changes_remain_audited_and_server_authorized():
    student_token, student_id, student_email = create_account("phase8b3_entitlement")
    admin_token, _, _ = create_account("phase8b3_entitlement_admin", admin=True)
    student_before = client.get("/api/v1/subscriptions/me", headers=auth(student_token))
    assert student_before.json()["tier"] == "free"

    pro = client.put(
        f"/api/v1/admin/users/{student_id}/subscription",
        json={"tier": "pro", "active_days": 14},
        headers=auth(admin_token),
    )
    assert pro.status_code == 200
    assert pro.json()["tier"] == "pro"
    assert pro.json()["source"] == "admin"
    assert pro.json()["expires_at"]

    free = client.put(
        f"/api/v1/admin/users/{student_id}/subscription",
        json={"tier": "free", "active_days": 30},
        headers=auth(admin_token),
    )
    assert free.status_code == 200
    assert free.json()["tier"] == "free"
    assert free.json()["source"] == "admin"
    assert free.json()["expires_at"] is None
    active_filter = client.get(
        "/api/v1/admin/users",
        params={"q": student_email, "subscription_status": "active"},
        headers=auth(admin_token),
    )
    assert active_filter.status_code == 200
    assert active_filter.json()["total"] == 1


def test_appeal_decision_is_not_rewritten_after_resolution():
    admin_token, _, _ = create_account("phase8b3_appeal_admin", admin=True)
    with SessionLocal() as db:
        student = User(
            email=f"phase8b3_appeal_owner_{uuid.uuid4().hex[:8]}@courtly.dev",
            password_hash="not-used-in-this-test",
            full_name="Appeal Owner",
        )
        db.add(student)
        db.flush()
        session = SessionModel(user_id=student.id, case_slug="contract_breach_demo", level_number=1)
        db.add(session)
        db.flush()
        from app.models import Appeal

        appeal = Appeal(session_id=session.id, user_id=student.id, reason="Review assessment handling.")
        db.add(appeal)
        db.commit()
        appeal_id = appeal.id

    decision = client.post(
        f"/api/v1/admin/appeals/{appeal_id}/resolve",
        headers=auth(admin_token),
        json={"decision": "upheld", "resolution_note": "Reviewed the saved appeal."},
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "upheld"
    rejected_rewrite = client.post(
        f"/api/v1/admin/appeals/{appeal_id}/resolve",
        headers=auth(admin_token),
        json={"decision": "rejected", "resolution_note": "Attempt to rewrite history."},
    )
    assert rejected_rewrite.status_code == 409
    history = client.get("/api/v1/admin/appeals?status=all", headers=auth(admin_token))
    assert history.status_code == 200
    saved = next(item for item in history.json() if item["id"] == appeal_id)
    assert saved["status"] == "upheld"
    assert saved["resolution_note"] == "Reviewed the saved appeal."
