import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.client_ip import client_ip
from app.core.config import settings
from app.core.rate_limit import check_expensive_rate_limit
from app.core.security import ALGORITHM, SECRET_KEY
from app.db import SessionLocal
from app.main import app
from app.models import AuthSession, User

ORIGIN = "http://127.0.0.1:3000"
PASSWORD = "SecurityTestPassword123!"


def registered_client(prefix: str) -> tuple[TestClient, str]:
    http = TestClient(app)
    email = f"{prefix}_{uuid.uuid4().hex[:10]}@courtly.dev"
    registration = http.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": "Security Test"},
    )
    assert registration.status_code == 201
    return http, email


def login_with_cookie(http: TestClient, email: str):
    response = http.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
        headers={"Origin": ORIGIN},
    )
    assert response.status_code == 200
    assert "access_token" not in response.json()
    return response


def csrf(http: TestClient) -> str:
    response = http.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return response.json()["csrf_token"]


def test_browser_login_uses_httponly_cookie_and_does_not_return_bearer_secret():
    http, email = registered_client("cookie_login")
    response = login_with_cookie(http, email)
    cookie = response.headers["set-cookie"].lower()
    assert "courtly_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/v1" in cookie
    assert "secure" not in cookie  # explicit local HTTP demo setting
    assert "max-age=" in cookie
    profile = http.get("/api/v1/auth/me")
    assert profile.status_code == 200
    assert "password_hash" not in profile.json()

    with SessionLocal() as db:
        user = db.query(User).filter_by(email=email).one()
        assert user.password_hash.startswith("$argon2id$")
        raw_cookie = http.cookies.get("courtly_session")
        assert raw_cookie
        row = db.query(AuthSession).filter_by(
            session_token_hash=hashlib.sha256(raw_cookie.encode()).hexdigest()
        ).one()
        assert row.session_token_hash != raw_cookie
        assert len(row.session_token_hash) == 64


def test_cookie_mutations_require_csrf_and_trusted_origin():
    http, email = registered_client("cookie_csrf")
    login_with_cookie(http, email)
    payload = {"full_name": "Changed Name"}

    assert http.put("/api/v1/auth/me", json=payload).status_code == 403
    assert http.put(
        "/api/v1/auth/me", json=payload, headers={"X-CSRF-Token": "wrong"}
    ).status_code == 403

    token = csrf(http)
    rejected = http.put(
        "/api/v1/auth/me",
        json=payload,
        headers={"Origin": "https://attacker.invalid", "X-CSRF-Token": token},
    )
    assert rejected.status_code == 403

    accepted = http.put(
        "/api/v1/auth/me",
        json=payload,
        headers={"Origin": ORIGIN, "X-CSRF-Token": token},
    )
    assert accepted.status_code == 200
    assert accepted.json()["full_name"] == "Changed Name"


def test_logout_revokes_server_session_even_if_stolen_cookie_is_replayed():
    http, email = registered_client("cookie_logout")
    login_with_cookie(http, email)
    raw_cookie = http.cookies.get("courtly_session")
    assert raw_cookie
    token = csrf(http)

    response = http.post(
        "/api/v1/auth/logout",
        headers={"Origin": ORIGIN, "X-CSRF-Token": token},
    )
    assert response.status_code == 204

    replay = TestClient(app)
    replay.cookies.set("courtly_session", raw_cookie, path="/api/v1")
    assert replay.get("/api/v1/auth/me").status_code == 401


def test_login_rotates_existing_cookie_session():
    http, email = registered_client("cookie_rotation")
    login_with_cookie(http, email)
    old_cookie = http.cookies.get("courtly_session")
    assert old_cookie
    login_with_cookie(http, email)
    new_cookie = http.cookies.get("courtly_session")
    assert new_cookie and new_cookie != old_cookie

    replay = TestClient(app)
    replay.cookies.set("courtly_session", old_cookie, path="/api/v1")
    assert replay.get("/api/v1/auth/me").status_code == 401
    assert http.get("/api/v1/auth/me").status_code == 200


def test_login_replaces_preexisting_untrusted_cookie_to_prevent_session_fixation():
    http, email = registered_client("cookie_fixation")
    http.cookies.set("courtly_session", "attacker-controlled-session-id", path="/api/v1")

    response = login_with_cookie(http, email)
    issued = response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]

    assert response.status_code == 200
    assert issued and issued != "attacker-controlled-session-id"
    assert http.get("/api/v1/auth/me").status_code == 200


def test_production_cookie_is_secure_when_secure_cookie_setting_is_enabled(monkeypatch):
    http, email = registered_client("cookie_secure")
    monkeypatch.setattr(settings, "SESSION_COOKIE_SECURE", True)

    response = login_with_cookie(http, email)

    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()


def test_expired_idle_session_is_rejected_server_side():
    http, email = registered_client("cookie_expiry")
    login_with_cookie(http, email)
    raw_cookie = http.cookies.get("courtly_session")
    assert raw_cookie
    with SessionLocal() as db:
        row = db.query(AuthSession).filter_by(
            session_token_hash=hashlib.sha256(raw_cookie.encode()).hexdigest()
        ).one()
        row.idle_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()

    assert http.get("/api/v1/auth/me").status_code == 401


def test_expired_absolute_session_is_rejected_server_side():
    http, email = registered_client("cookie_absolute_expiry")
    login_with_cookie(http, email)
    raw_cookie = http.cookies.get("courtly_session")
    assert raw_cookie
    with SessionLocal() as db:
        row = db.query(AuthSession).filter_by(
            session_token_hash=hashlib.sha256(raw_cookie.encode()).hexdigest()
        ).one()
        row.absolute_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()

    assert http.get("/api/v1/auth/me").status_code == 401


def test_cookie_authenticated_students_cannot_access_each_others_hearings_or_private_consultation():
    owner, owner_email = registered_client("cookie_owner")
    stranger, stranger_email = registered_client("cookie_stranger")
    login_with_cookie(owner, owner_email)
    login_with_cookie(stranger, stranger_email)

    owner_csrf = csrf(owner)
    created = owner.post(
        "/api/v1/sessions",
        json={"case_slug": "contract_breach_demo"},
        headers={"Origin": ORIGIN, "X-CSRF-Token": owner_csrf},
    )
    assert created.status_code == 201
    hearing_id = created.json()["id"]

    # Existing hearing owned by someone else -> 403 (not 404; see ownership policy).
    assert stranger.get(f"/api/v1/sessions/{hearing_id}").status_code == 403
    assert stranger.get(f"/api/v1/sessions/{hearing_id}/client-consultation").status_code == 403


def test_browser_guest_auth_is_cookie_backed_and_preserves_guest_binding():
    http = TestClient(app)
    response = http.post(
        "/api/v1/auth/guest",
        json={"case_slug": "contract_breach_demo"},
        headers={"Origin": ORIGIN},
    )
    assert response.status_code == 201
    assert response.json().get("access_token") is None
    assert http.get("/api/v1/auth/me").json()["role"] == "guest"
    assert csrf(http)


def test_api_security_headers_and_sensitive_response_cache_policy():
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == "camera=(self), microphone=(self), geolocation=()"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"


def test_login_and_registration_reject_unbounded_fields_and_public_roles():
    http = TestClient(app)
    invalid = http.post(
        "/api/v1/auth/register",
        json={"email": f"oversize_{uuid.uuid4().hex[:8]}@courtly.dev", "password": "x" * 257, "full_name": "Student"},
    )
    assert invalid.status_code == 400

    public = http.post(
        "/api/v1/auth/register",
        json={"email": f"role_{uuid.uuid4().hex[:8]}@courtly.dev", "password": PASSWORD, "full_name": "Student", "role": "admin", "subscription": "pro"},
    )
    assert public.status_code == 201
    assert public.json()["role"] == "learner"


def test_sql_and_nosql_style_login_payloads_are_rejected_as_input_not_query_syntax():
    http = TestClient(app)
    sql_payload = http.post(
        "/api/v1/auth/login",
        json={"email": "' OR '1'='1--", "password": PASSWORD},
    )
    nosql_payload = http.post(
        "/api/v1/auth/login",
        json={"email": {"$ne": None}, "password": PASSWORD},
    )
    assert sql_payload.status_code == 400
    assert nosql_payload.status_code == 400


def test_legacy_bearer_client_is_authorized_and_expired_tokens_are_rejected():
    http, email = registered_client("bearer_compat")
    login = http.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200
    token = login.json()["access_token"]
    profile = http.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["email"] == email

    claims = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    claims["exp"] = datetime.now(UTC) - timedelta(seconds=1)
    expired = jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)
    rejected = http.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert rejected.status_code == 401


def test_reflected_xss_payload_is_returned_only_as_json_validation_error():
    payload = '<script>alert("xss")</script>@invalid'
    response = TestClient(app).post(
        "/api/v1/auth/login",
        json={"email": payload, "password": PASSWORD},
    )
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/json")
    assert "text/html" not in response.headers["content-type"]


def test_untrusted_cors_preflight_has_no_allow_origin_grant():
    response = TestClient(app).options(
        "/api/v1/auth/me",
        headers={
            "Origin": "https://attacker.invalid",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_authenticated_expensive_work_limit_returns_429_with_retry_after():
    for _ in range(2):
        check_expensive_rate_limit(987654, "ai_turn", limit=2)
    with pytest.raises(HTTPException) as error:
        check_expensive_rate_limit(987654, "ai_turn", limit=2)
    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "60"


def test_login_ip_limit_applies_across_distinct_email_addresses():
    http = TestClient(app)
    for index in range(50):
        response = http.post(
            "/api/v1/auth/login",
            json={"email": f"missing_{index}_{uuid.uuid4().hex[:5]}@courtly.dev", "password": "wrong"},
        )
        assert response.status_code == 401
    blocked = http.post(
        "/api/v1/auth/login",
        json={"email": f"other_{uuid.uuid4().hex[:8]}@courtly.dev", "password": "wrong"},
    )
    assert blocked.status_code == 429


def test_stored_html_payload_remains_text_in_the_json_profile_contract():
    http, email = registered_client("stored_xss")
    login_with_cookie(http, email)
    token = csrf(http)
    payload = '<img src=x onerror="alert(1)">'
    changed = http.put(
        "/api/v1/auth/me",
        json={"full_name": payload},
        headers={"Origin": ORIGIN, "X-CSRF-Token": token},
    )
    assert changed.status_code == 200
    assert changed.json()["full_name"] == payload
    assert http.get("/api/v1/auth/me").json()["full_name"] == payload


def test_forwarded_client_address_is_trusted_only_from_configured_proxy(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "127.0.0.1,10.0.0.2")

    def request(peer: str) -> Request:
        return Request(
            {
                "type": "http",
                "method": "GET",
                "path": "/",
                "scheme": "http",
                "server": ("127.0.0.1", 8001),
                "client": (peer, 1234),
                "headers": [(b"x-forwarded-for", b"203.0.113.25, 10.0.0.2")],
            }
        )

    assert client_ip(request("127.0.0.1")) == "203.0.113.25"
    assert client_ip(request("198.51.100.10")) == "198.51.100.10"


def test_oversized_request_body_is_rejected_before_json_parsing():
    response = TestClient(app).post(
        "/api/v1/auth/register",
        content=b"{" * (12 * 1024 * 1024 + 1),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413

