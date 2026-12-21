from __future__ import annotations

import logging
import os
import re
import tempfile
import time
import uuid
from pathlib import Path

probe_db = Path(tempfile.gettempdir()) / f"courtly-phase8b2-live-{uuid.uuid4().hex}.sqlite"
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
    logging.basicConfig(level=logging.WARNING)
    from fastapi.testclient import TestClient

    from app.db import SessionLocal, engine
    from app.deps import get_llm_service
    from app.main import app
    from app.models import ClientConsultationExchange, Session, Turn
    engine_to_dispose = engine

    if os.environ.get("PHASE8B2_TRACE_LLM") == "1":
        real_llm = get_llm_service()

        class TracedLLM:
            async def complete(self, *args, **kwargs):
                response = await real_llm.complete(*args, **kwargs)
                print(f"REAL_MODEL_OUTPUT={response.text!r}")
                return response

        app.dependency_overrides[get_llm_service] = lambda: TracedLLM()

    with TestClient(app, raise_server_exceptions=False) as client:
        started = time.perf_counter()
        session_ids = []
        side_questions = (
            (("defendant_counsel", ["Are you truthful?"]),)
            if os.environ.get("PHASE8B2_TRACE_LLM") == "1"
            else (
                ("plaintiff_counsel", ["Are you truthful?", "When exactly did the damage occur?"]),
                ("defendant_counsel", ["Are you truthful?"]),
            )
        )
        for side, questions in side_questions:
            email = f"phase8b2-live-{uuid.uuid4().hex[:10]}@courtly.dev"
            password = "StrongPassword123!"
            registration = client.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "full_name": "Synthetic QA Advocate"},
            )
            if registration.status_code != 201:
                raise RuntimeError(f"registration status={registration.status_code} body={registration.text[:300]}")
            login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
            if login.status_code != 200:
                raise RuntimeError(f"login status={login.status_code} body={login.text[:300]}")
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            session_response = client.post(
                "/api/v1/sessions",
                headers=headers,
                json={"case_slug": "contract_breach_demo", "student_side": side},
            )
            if session_response.status_code != 201:
                raise RuntimeError(
                    f"session status={session_response.status_code} body={session_response.text[:300]}"
                )
            session_id = session_response.json()["id"]
            session_ids.append(session_id)
            for question in questions:
                request_started = time.perf_counter()
                result = client.post(
                    f"/api/v1/sessions/{session_id}/client-consultation",
                    headers=headers,
                    json={"request_id": str(uuid.uuid4()), "question": question},
                )
                latency = time.perf_counter() - request_started
                payload = result.json() if result.headers.get("content-type", "").startswith("application/json") else {}
                answer = payload.get("answer", "")
                leaked = bool(re.search(r"\b(?:dossier|case json|system prompt|context window|as an ai)\b", answer, re.IGNORECASE))
                print(
                    f"CLIENT_HTTP side={side} question={question!r} status={result.status_code} "
                    f"latency_seconds={latency:.2f} internal_context_leak={leaked} answer={answer!r} "
                    f"detail={payload.get('detail')!r}"
                )
        with SessionLocal() as db:
            for session_id in session_ids:
                saved = db.query(ClientConsultationExchange).filter_by(session_id=session_id).count()
                turns = db.query(Turn).filter_by(session_id=session_id).count()
                session = db.get(Session, session_id)
                print(
                    f"DISPOSABLE_DB session_id={session_id} student_role={session.student_role if session else None} "
                    f"client_exchanges={saved} courtroom_turns={turns}"
                )
        print(f"SETUP_AND_REQUEST_SECONDS={time.perf_counter() - started:.2f}")
finally:
    if engine_to_dispose is not None:
        engine_to_dispose.dispose()
    if probe_db.exists():
        probe_db.unlink()
