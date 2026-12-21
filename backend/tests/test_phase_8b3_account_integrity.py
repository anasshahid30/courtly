import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.core.config import settings
from app.core.security import ALGORITHM, SECRET_KEY
from app.db import SessionLocal, ensure_certificate_user_integrity
from app.main import app
from app.models import LevelProgress

client = TestClient(app)


def register_and_login(prefix: str = "phase8b3_account") -> tuple[str, int, str]:
    email = f"{prefix}_{uuid.uuid4().hex[:10]}@courtly.dev"
    password = "StrongPassword123!"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Account Test"},
    )
    assert registered.status_code == 201
    logged_in = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"], registered.json()["id"], email


def headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_registered_auth_lifecycle_profile_password_and_expiry():
    token, user_id, email = register_and_login("phase8b3_lifecycle")
    claims = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    remaining = claims["exp"] - datetime.now(UTC).timestamp()
    assert abs(remaining - settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60) <= 2
    assert claims["sub"] == str(user_id)

    profile = client.put(
        "/api/v1/auth/me",
        headers=headers(token),
        json={"full_name": "Updated Student", "email": email.upper()},
    )
    assert profile.status_code == 200
    assert profile.json()["full_name"] == "Updated Student"
    assert profile.json()["email"] == email
    assert client.get("/api/v1/auth/me", headers=headers(token)).json()["full_name"] == "Updated Student"

    other_token, _other_id, other_email = register_and_login("phase8b3_duplicate_email")
    duplicate = client.put("/api/v1/auth/me", headers=headers(token), json={"email": other_email})
    assert duplicate.status_code == 409
    assert client.get("/api/v1/auth/me", headers=headers(token)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers(other_token)).status_code == 200

    wrong_password = client.post(
        "/api/v1/auth/me/password",
        headers=headers(token),
        json={"current_password": "wrong-current-password", "new_password": "NewPassword123!"},
    )
    assert wrong_password.status_code == 403
    changed = client.post(
        "/api/v1/auth/me/password",
        headers=headers(token),
        json={"current_password": "StrongPassword123!", "new_password": "NewPassword123!"},
    )
    assert changed.status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers(token)).status_code == 200
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"}
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": "NewPassword123!"}
    ).status_code == 200

    expired = jwt.encode(
        {"sub": str(user_id), "exp": datetime.now(UTC) - timedelta(seconds=5)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    assert client.get("/api/v1/auth/me", headers=headers(expired)).status_code == 401


def test_guest_cannot_mutate_registered_profile_or_claim_certificate():
    guest = client.post("/api/v1/auth/guest", json={"case_slug": "contract_breach_demo"})
    assert guest.status_code == 201
    guest_headers = headers(guest.json()["access_token"])
    assert client.put(
        "/api/v1/auth/me", headers=guest_headers, json={"full_name": "Changed Guest"}
    ).status_code == 403
    assert client.post(
        "/api/v1/auth/me/password",
        headers=guest_headers,
        json={"current_password": "unused", "new_password": "LongEnough123!"},
    ).status_code == 403
    assert client.get("/api/v1/certificates/me", headers=guest_headers).status_code == 403
    assert client.post("/api/v1/certificates/claim", headers=guest_headers).status_code == 403


def test_certificate_retrieval_is_owner_scoped_and_public_verification_omits_email():
    token, user_id, email = register_and_login("phase8b3_certificate_privacy")
    with SessionLocal() as db:
        rows = db.query(LevelProgress).filter(LevelProgress.user_id == user_id).all()
        for row in rows:
            row.status = "PASSED"
            row.best_score = 95.0
            row.attempts = 1
        db.commit()

    claim = client.post("/api/v1/certificates/claim", headers=headers(token))
    assert claim.status_code == 200
    code = claim.json()["verification_code"]
    own_list = client.get("/api/v1/certificates/me", headers=headers(token))
    assert own_list.status_code == 200
    assert [item["verification_code"] for item in own_list.json()["items"]] == [code]

    stranger_token, _stranger_id, _stranger_email = register_and_login("phase8b3_certificate_stranger")
    assert client.get("/api/v1/certificates/me", headers=headers(stranger_token)).json()["items"] == []
    public = client.get(f"/api/v1/certificates/{code}")
    assert public.status_code == 200
    assert public.json()["recipient_name"] == "Account Test"
    assert email not in str(public.json())
    assert "user_id" not in public.json()


def test_certificate_claim_rejects_passed_level_without_a_saved_score():
    token, user_id, _email = register_and_login("phase8b3_missing_score")
    with SessionLocal() as db:
        rows = db.query(LevelProgress).filter(LevelProgress.user_id == user_id).all()
        for row in rows:
            row.status = "PASSED"
            row.best_score = 95.0
            row.attempts = 1
        rows[2].best_score = None
        db.commit()

    response = client.post("/api/v1/certificates/claim", headers=headers(token))
    assert response.status_code == 403
    assert "no saved score: [3]" in response.json()["detail"]


def test_certificate_unique_index_migration_is_idempotent_and_never_deletes_duplicates():
    clean_engine = create_engine("sqlite:///:memory:")
    with clean_engine.begin() as conn:
        conn.execute(text("CREATE TABLE certificates (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL)"))
        conn.execute(text("INSERT INTO certificates (user_id) VALUES (1)"))
    ensure_certificate_user_integrity(clean_engine)
    ensure_certificate_user_integrity(clean_engine)
    indexes = {idx["name"] for idx in inspect(clean_engine).get_indexes("certificates")}
    assert "uq_certificate_user" in indexes

    duplicate_engine = create_engine("sqlite:///:memory:")
    with duplicate_engine.begin() as conn:
        conn.execute(text("CREATE TABLE certificates (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL)"))
        conn.execute(text("INSERT INTO certificates (user_id) VALUES (7), (7)"))
    with pytest.raises(RuntimeError, match="No rows were removed"):
        ensure_certificate_user_integrity(duplicate_engine)
    with duplicate_engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM certificates WHERE user_id = 7")).scalar_one()
    assert count == 2
    clean_engine.dispose()
    duplicate_engine.dispose()
