from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)
os.environ["DATABASE_URL"] = r"sqlite:///C:/Users/HAJRAS~1/AppData/Local/Temp/courtly-phase8c3-3axmt4tv/courtly_probe.sqlite"
os.environ["VECTOR_STORE_PATH"] = r"C:/Users/HAJRAS~1/AppData/Local/Temp/courtly-phase8c3-3axmt4tv/courtly_rag_copy.sqlite"
os.environ["COURTLY_ENV"] = "development"
os.environ["JWT_SECRET"] = "phase8c3-resume-trace-" + "d" * 40

from app.core.llm import get_llm_client
from app.core.opposing_counsel.service import OpposingCounselService
from app.core.orchestration.service import CourtroomOrchestratorService
from app.deps import get_orchestrator_service
from app.main import app


class TracedLLM:
    def __init__(self, real):
        self.real = real

    async def complete(self, *args, **kwargs):
        response = await self.real.complete(*args, **kwargs)
        print("RAW_LLM_RESPONSE=" + json.dumps(response.text, ensure_ascii=False), flush=True)
        return response


app.dependency_overrides[get_orchestrator_service] = lambda: CourtroomOrchestratorService(
    opposing_counsel_service=OpposingCounselService(
        llm_client=TracedLLM(get_llm_client(agent="opposing_counsel"))
    )
)

with TestClient(app, raise_server_exceptions=False) as client:
    email = "phase8c3-1fde77ed1ff6@courtly.dev"
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"})
    print(f"LOGIN={login.status_code}", flush=True)
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    started = time.perf_counter()
    response = client.post("/api/v1/sessions/1/orchestrate", headers=headers, json={"requested_action": "step"})
    print(f"RETRY_STATUS={response.status_code} LATENCY={time.perf_counter()-started:.2f} BODY={response.text}", flush=True)
    transcript = client.get("/api/v1/sessions/1/turns", headers=headers)
    print("TRANSCRIPT=" + transcript.text, flush=True)
