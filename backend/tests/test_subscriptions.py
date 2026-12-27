import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient

from app.core.auth_sessions import register_bearer_session
from app.core.config import settings
from app.core.scoring import REQUIRED_CRITERIA
from app.core.security import ALGORITHM, SECRET_KEY
from app.db import SessionLocal
from app.main import app
from app.models import Session as SessionModel
from app.models import SessionCriterionAssessment, User, UserSubscription
from app.seed import seed

client = TestClient(app)


def create_user(prefix="subscription"):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.legal"
    password = "StrongPassword123!"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Subscription Learner"},
    )
    assert response.status_code == 201
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return response.json()["id"], token


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def create_admin():
    db = SessionLocal()
    user = User(
        email=f"admin_{uuid.uuid4().hex[:8]}@courtly.legal",
        password_hash="not-used-in-this-test",
        full_name="Courtly Admin",
        role="admin",
    )
    db.add(user)
    db.commit()
    user_id = user.id
    # Issued like a real API token: production mode refuses tokens that cannot be revoked.
    expires_at = datetime.now(UTC) + timedelta(minutes=15)
    token_id = register_bearer_session(user=user, db=db, expires_at=expires_at)
    db.close()
    token = jwt.encode({"sub": str(user_id), "exp": expires_at, "jti": token_id}, SECRET_KEY, algorithm=ALGORITHM)
    return user_id, token


def test_plan_catalog_matches_pro_price_and_entitlements():
    result = client.get("/api/v1/subscriptions/plans")
    assert result.status_code == 200
    data = result.json()
    plans = {item["tier"]: item for item in data["plans"]}
    assert plans["free"]["levels"] == [1, 2]
    assert plans["pro"]["levels"] == [3, 4, 5]
    assert plans["pro"]["price"] == {"amount": 27999, "currency": "PKR"}
    assert data["pricing_configured"] is True
    assert data["payment_provider_enabled"] is False


def test_registered_account_defaults_to_free_and_cannot_self_assign_pro():
    user_id, token = create_user()
    current = client.get("/api/v1/subscriptions/me", headers=headers(token))
    assert current.status_code == 200
    assert current.json()["tier"] == "free"
    assert current.json()["accessible_level_numbers"] == [1, 2]
    unauthorized = client.put(
        f"/api/v1/admin/users/{user_id}/subscription",
        json={"tier": "pro", "active_days": 30},
        headers=headers(token),
    )
    assert unauthorized.status_code == 403


def test_expired_pro_reverts_to_free_for_new_hearings_but_active_session_keeps_dossier_access():
    seed()
    user_id, token = create_user("expired_pro")
    db = SessionLocal()
    db.add(UserSubscription(
        user_id=user_id,
        tier="pro",
        status="active",
        starts_at=datetime.now(UTC) - timedelta(days=10),
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
        source="test",
    ))
    db.commit()
    db.close()

    assert client.get("/api/v1/subscriptions/me", headers=headers(token)).json()["status"] == "expired"
    denied = client.post(
        "/api/v1/sessions",
        json={"case_slug": "level5_karachi_gateway_v_crescent_pk_v1"},
        headers=headers(token),
    )
    assert denied.status_code == 403
    assert client.post(
        "/api/v1/sessions", json={"case_slug": "level2_shifa_v_mehran_pk_v2"}, headers=headers(token)
    ).status_code == 201

    # An in-flight hearing remains usable and its owner can reload case materials.
    db = SessionLocal()
    row = db.get(UserSubscription, user_id)
    row.expires_at = datetime.now(UTC) + timedelta(days=1)
    db.commit()
    db.close()
    created = client.post(
        "/api/v1/sessions",
        json={"case_slug": "level5_karachi_gateway_v_crescent_pk_v1"},
        headers=headers(token),
    )
    assert created.status_code == 201
    session_id = created.json()["id"]
    db = SessionLocal()
    row = db.get(UserSubscription, user_id)
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    db.close()
    assert client.get(
        f"/api/v1/simulations/level5_karachi_gateway_v_crescent_pk_v1/case-file?session_id={session_id}",
        headers=headers(token),
    ).status_code == 200
    assert client.get(
        "/api/v1/simulations/level5_karachi_gateway_v_crescent_pk_v1/case-file", headers=headers(token)
    ).status_code == 403


def test_inactive_pro_reverts_to_free_for_new_hearings():
    user_id, token = create_user("inactive_pro")
    db = SessionLocal()
    db.add(UserSubscription(
        user_id=user_id,
        tier="pro",
        status="cancelled",
        starts_at=datetime.now(UTC) - timedelta(days=5),
        expires_at=datetime.now(UTC) + timedelta(days=20),
        source="test",
    ))
    db.commit()
    db.close()

    current = client.get("/api/v1/subscriptions/me", headers=headers(token)).json()
    assert current["tier"] == "free"
    assert current["status"] == "cancelled"
    assert current["accessible_level_numbers"] == [1, 2]
    denied = client.post(
        "/api/v1/sessions",
        json={"case_slug": "level5_karachi_gateway_v_crescent_pk_v1"},
        headers=headers(token),
    )
    assert denied.status_code == 403


def test_admin_assignment_and_demo_activation_are_restricted(monkeypatch):
    target_id, target_token = create_user("admin_target")
    _admin_id, admin_token = create_admin()
    assignment = client.put(
        f"/api/v1/admin/users/{target_id}/subscription",
        json={"tier": "pro", "active_days": 14},
        headers=headers(admin_token),
    )
    assert assignment.status_code == 200
    assert assignment.json()["tier"] == "pro"
    assert assignment.json()["accessible_level_numbers"] == [3, 4, 5]
    assert client.get("/api/v1/subscriptions/me", headers=headers(target_token)).json()["tier"] == "pro"

    monkeypatch.setattr(settings, "DEMO_SUBSCRIPTIONS_ENABLED", False)
    denied = client.post("/api/v1/admin/subscriptions/demo-activation", headers=headers(admin_token))
    assert denied.status_code == 404
    monkeypatch.setattr(settings, "DEMO_SUBSCRIPTIONS_ENABLED", True)
    monkeypatch.setattr(settings, "COURTLY_ENV", "development")
    activated = client.post("/api/v1/admin/subscriptions/demo-activation", headers=headers(admin_token))
    assert activated.status_code == 200
    assert activated.json()["tier"] == "pro"
    assert activated.json()["source"] == "demo"

    progress = client.get("/api/v1/me/progress", headers=headers(target_token)).json()
    assert progress["overall"] == {"levels_passed": 0, "certificate_eligible": False}
    assert all(level["status"] == "NOT_STARTED" for level in progress["levels"])

    monkeypatch.setattr(settings, "COURTLY_ENV", "production")
    production_denied = client.post("/api/v1/admin/subscriptions/demo-activation", headers=headers(admin_token))
    assert production_denied.status_code == 404


def test_historical_report_remains_accessible_after_pro_expiry():
    user_id, token = create_user("historical_report")
    db = SessionLocal()
    session = SessionModel(
        user_id=user_id,
        case_slug="level5_northquay_port_consortium",
        level_number=5,
        status="COMPLETED",
        current_stage=5,
    )
    db.add(session)
    db.flush()
    for code in REQUIRED_CRITERIA:
        db.add(SessionCriterionAssessment(
            session_id=session.id,
            criterion_code=code,
            assessment_status="assessed",
            score=80,
            explanation="Persisted test assessment.",
            evidence_quote=None,
        ))
    db.add(UserSubscription(
        user_id=user_id,
        tier="pro",
        status="active",
        starts_at=datetime.now(UTC) - timedelta(days=40),
        expires_at=datetime.now(UTC) - timedelta(days=1),
        source="test",
    ))
    session_id = session.id
    db.commit()
    db.close()

    report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers(token))
    assert report.status_code == 200
    assert report.json()["case_slug"] == "level5_northquay_port_consortium"
    assert len(report.json()["criterion_scores"]) == 8


def test_premium_preview_is_public_but_case_file_requires_pro_entitlement():
    preview = client.get("/api/v1/simulations/level5_northquay_port_consortium")
    assert preview.status_code == 200
    assert preview.json()["summary"]
    assert "agreed_facts" not in preview.json()

    user_id, token = create_user("preview_only")
    assert client.get(
        "/api/v1/simulations/level5_northquay_port_consortium/case-file", headers=headers(token)
    ).status_code == 403

    db = SessionLocal()
    db.add(UserSubscription(user_id=user_id, tier="pro", status="active", source="test"))
    db.commit()
    db.close()
    assert client.get(
        "/api/v1/simulations/level5_northquay_port_consortium/case-file", headers=headers(token)
    ).status_code == 200


def test_demo_guest_all_levels_requires_explicit_nonproduction_flag(monkeypatch):
    monkeypatch.setattr(settings, "DEMO_GUEST_ALL_LEVELS", False)
    monkeypatch.setattr(settings, "COURTLY_ENV", "development")
    denied = client.post("/api/v1/auth/guest", json={"case_slug": "level5_karachi_gateway_v_crescent_pk_v1"})
    assert denied.status_code == 403
    monkeypatch.setattr(settings, "DEMO_GUEST_ALL_LEVELS", True)
    allowed = client.post("/api/v1/auth/guest", json={"case_slug": "level5_karachi_gateway_v_crescent_pk_v1"})
    assert allowed.status_code == 201
    monkeypatch.setattr(settings, "COURTLY_ENV", "production")
    production_denied = client.post("/api/v1/auth/guest", json={"case_slug": "level5_northquay_port_consortium"})
    assert production_denied.status_code == 403
