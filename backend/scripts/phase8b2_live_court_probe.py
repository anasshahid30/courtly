from __future__ import annotations

import os
import tempfile
import time
import uuid
from pathlib import Path

probe_db = Path(tempfile.gettempdir()) / f"courtly-phase8b2-court-{uuid.uuid4().hex}.sqlite"
engine_to_dispose = None
os.environ["DATABASE_URL"] = f"sqlite:///{probe_db.as_posix()}"
os.environ["COURTLY_ENV"] = "development"
os.environ["LLM_PROVIDER"] = "ollama"
os.environ["LLM_API_KEY"] = "ollama-local"
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:11434/v1"
os.environ["LLM_MODEL"] = "qwen2.5:3b"
os.environ["LLM_TIMEOUT_SECONDS"] = "90"
os.environ["JWT_SECRET"] = uuid.uuid4().hex + uuid.uuid4().hex

try:
    from fastapi.testclient import TestClient

    from app.db import SessionLocal, engine
    from app.main import app
    from app.models import PresentedEvidence, Session, Turn

    engine_to_dispose = engine
    with TestClient(app, raise_server_exceptions=False) as client:
        email = f"phase8b2-court-{uuid.uuid4().hex[:10]}@courtly.dev"
        registration = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "StrongPassword123!", "full_name": "Synthetic QA Advocate"},
        )
        if registration.status_code != 201:
            raise RuntimeError(f"registration={registration.status_code} {registration.text[:250]}")
        login = client.post(
            "/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"}
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        created = client.post(
            "/api/v1/sessions",
            headers=headers,
            json={"case_slug": "contract_breach_demo", "student_side": "defendant_counsel"},
        )
        if created.status_code != 201:
            raise RuntimeError(f"session={created.status_code} {created.text[:250]}")
        session_id = created.json()["id"]
        with SessionLocal() as db:
            session = db.get(Session, session_id)
            print(f"SESSION side={session.student_role if session else None} database=disposable")

        started = time.perf_counter()
        begin = client.post(
            f"/api/v1/sessions/{session_id}/orchestrate",
            headers=headers,
            json={"requested_action": "begin"},
        )
        begin_s = time.perf_counter() - started
        print(f"BEGIN status={begin.status_code} latency_seconds={begin_s:.2f} body={begin.text[:500]}")
        if begin.status_code != 200:
            raise RuntimeError("The live hearing did not open; stopping the bounded probe.")

        first = client.post(
            f"/api/v1/sessions/{session_id}/evidence", headers=headers, json={"evidence_id": "doc-1"}
        )
        second = client.post(
            f"/api/v1/sessions/{session_id}/evidence", headers=headers, json={"evidence_id": "doc-2"}
        )
        retry = client.post(
            f"/api/v1/sessions/{session_id}/evidence", headers=headers, json={"evidence_id": "doc-1"}
        )
        presented = client.get(f"/api/v1/sessions/{session_id}/evidence", headers=headers)
        print(
            f"EXHIBITS first={first.status_code} second={second.status_code} duplicate_retry={retry.status_code} "
            f"persisted={[item['evidence_id'] for item in presented.json()]}"
        )

        submissions = [
            "The written delivery requirement matters. I rely on the presented Master Freight Agreement for the agreed deadline.",
            "The delivery record shows the arrival condition, but I do not claim that it proves when the moisture entered.",
            "The notice was given within forty-eight hours after delivery. The parties should address what that means for the disputed claim.",
        ]
        if os.environ.get("PHASE8B2_COURT_ONE_ARGUMENT") == "1":
            submissions = submissions[:1]
        for index, text in enumerate(submissions, start=1):
            saved = client.post(
                f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": text}
            )
            if saved.status_code not in (200, 201):
                print(f"SUBMISSION index={index} persist_status={saved.status_code} body={saved.text[:400]}")
                break
            started = time.perf_counter()
            response = client.post(
                f"/api/v1/sessions/{session_id}/orchestrate",
                headers=headers,
                json={"user_prompt": text},
            )
            latency = time.perf_counter() - started
            payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            turns = payload.get("turns_generated", [])
            print(
                f"ARGUMENT index={index} status={response.status_code} latency_seconds={latency:.2f} "
                f"speakers={[turn.get('speaker_type') for turn in turns]} "
                f"counsel={[turn.get('text', '')[:240] for turn in turns if turn.get('speaker_type') == 'opposing_counsel']} "
                f"error={payload.get('detail')!r}"
            )
            if response.status_code != 200:
                break

        with SessionLocal() as db:
            print(
                "PERSISTENCE "
                f"turns={db.query(Turn).filter_by(session_id=session_id).count()} "
                f"exhibits={db.query(PresentedEvidence).filter_by(session_id=session_id).count()}"
            )
finally:
    if engine_to_dispose is not None:
        engine_to_dispose.dispose()
    if probe_db.exists():
        probe_db.unlink()
