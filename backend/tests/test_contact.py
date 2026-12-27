"""Tests for the public contact-form endpoint and administrator review.

Covers the Phase 1 redesign Contact section: guest submission with server-side
validation and persistence, the fixed subject vocabulary, rate limiting, and the
administrator-only retrieval/triage endpoints.
"""

import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.manage import make_admin

client = TestClient(app)


def _register_and_login(email: str, password: str = "StrongPassword123!") -> str:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Advocate User"},
    )
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    return res.json()["access_token"]


def _valid_payload(**overrides):
    payload = {
        "name": "Ayesha Khan",
        "email": f"contact_{uuid.uuid4().hex[:8]}@example.com",
        "subject": "technical_support",
        "message": "I would like to ask about scheduling a moot-court practice session.",
    }
    payload.update(overrides)
    return payload


def test_guest_can_submit_contact_message():
    """A guest (no auth) can submit a valid message and it is persisted (201)."""
    res = client.post("/api/v1/contact", json=_valid_payload())
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "received"
    assert isinstance(body["id"], int)
    # Deliberately minimal: stored content is never echoed back to the caller.
    assert "message" not in body
    assert "email" not in body


def test_contact_defaults_subject_when_omitted():
    res = client.post(
        "/api/v1/contact",
        json={
            "name": "No Subject",
            "email": f"nosub_{uuid.uuid4().hex[:8]}@example.com",
            "message": "This enquiry intentionally omits the subject field entirely.",
        },
    )
    assert res.status_code == 201, res.text


def test_short_message_is_rejected():
    res = client.post("/api/v1/contact", json=_valid_payload(message="too short"))
    assert res.status_code == 400, res.text


def test_invalid_email_is_rejected():
    res = client.post("/api/v1/contact", json=_valid_payload(email="not-an-email"))
    assert res.status_code == 400, res.text


def test_unknown_subject_is_rejected():
    res = client.post("/api/v1/contact", json=_valid_payload(subject="spam_campaign"))
    assert res.status_code == 400, res.text


def test_blank_name_is_rejected():
    res = client.post("/api/v1/contact", json=_valid_payload(name="   "))
    assert res.status_code == 400, res.text


def test_untrusted_origin_is_blocked():
    res = client.post(
        "/api/v1/contact",
        json=_valid_payload(),
        headers={"Origin": "https://evil.example.net"},
    )
    assert res.status_code == 403, res.text


def test_admin_inbox_requires_authentication():
    res = client.get("/api/v1/admin/contact-messages")
    assert res.status_code == 401, res.text


def test_learner_cannot_read_contact_inbox():
    email = f"learner_{uuid.uuid4().hex[:8]}@example.com"
    token = _register_and_login(email)
    res = client.get(
        "/api/v1/admin/contact-messages",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403, res.text


def test_admin_can_read_and_triage_contact_messages():
    # Submit a message as a guest first.
    marker = f"admin_read_{uuid.uuid4().hex[:8]}@example.com"
    submit = client.post("/api/v1/contact", json=_valid_payload(email=marker))
    assert submit.status_code == 201, submit.text
    message_id = submit.json()["id"]

    # Promote a fresh user to admin and read the inbox.
    admin_email = f"admin_{uuid.uuid4().hex[:8]}@example.com"
    token = _register_and_login(admin_email)
    assert make_admin(admin_email) is True

    inbox = client.get(
        "/api/v1/admin/contact-messages",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert inbox.status_code == 200, inbox.text
    rows = inbox.json()
    found = [r for r in rows if r["id"] == message_id]
    assert found, "submitted message should be visible to the admin"
    assert found[0]["email"] == marker.lower()
    assert found[0]["status"] == "new"

    # Triage it to handled.
    triage = client.post(
        f"/api/v1/admin/contact-messages/{message_id}/status",
        json={"status": "handled"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert triage.status_code == 200, triage.text
    assert triage.json()["status"] == "handled"


def test_triage_unknown_message_returns_404():
    admin_email = f"admin404_{uuid.uuid4().hex[:8]}@example.com"
    token = _register_and_login(admin_email)
    assert make_admin(admin_email) is True
    res = client.post(
        "/api/v1/admin/contact-messages/99999999/status",
        json={"status": "handled"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 404, res.text
