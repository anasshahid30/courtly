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
os.environ["JWT_SECRET"] = "phase8c3-early-" + "a" * 40

from app.db import SessionLocal, engine
from app.main import app
from app.models import Session, SessionCriterionAssessment, Turn


def req(client, method, path, *, headers=None, body=None, expected=(200,), tag=""):
    started = time.perf_counter()
    response = client.request(method, path, headers=headers, json=body)
    elapsed = time.perf_counter() - started
    try:
        data = response.json()
    except ValueError:
        data = {"text": response.text[:500]}
    print(json.dumps({"tag": tag, "status": response.status_code, "seconds": round(elapsed, 2),
                      "data": data}, ensure_ascii=False, default=str), flush=True)
    if expected is not None and response.status_code not in expected:
        raise RuntimeError(f"{tag}: HTTP {response.status_code}: {response.text[:500]}")
    return data


def show(tag, data):
    for turn in data.get("turns_generated", []):
        print(json.dumps({"tag": tag, "speaker": turn.get("speaker_type"), "stage": turn.get("stage_index"),
                          "text": turn.get("text"), "metadata": turn.get("metadata")}, ensure_ascii=False), flush=True)


with TestClient(app, raise_server_exceptions=False) as client:
    login = req(client, "POST", "/api/v1/auth/login",
                body={"email": "phase8c3-1fde77ed1ff6@courtly.dev", "password": "StrongPassword123!"},
                expected=(200,), tag="login")
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    client_session = req(client, "POST", "/api/v1/sessions", headers=headers,
                         body={"case_slug": "contract_breach_demo", "student_side": "plaintiff_counsel"},
                         expected=(201,), tag="client_retest_session")
    client_sid = client_session["id"]
    client_result = req(client, "POST", f"/api/v1/sessions/{client_sid}/client-consultation", headers=headers,
                        body={"request_id": "a8c3e001-0002-4000-8000-000000000002",
                              "question": "When exactly did the moisture damage occur?"},
                        expected=(201,), tag="client_timing_retest")
    transcript = req(client, "GET", f"/api/v1/sessions/{client_sid}/turns", headers=headers,
                     expected=(200,), tag="private_client_not_public")
    print("CLIENT_RETEST=" + json.dumps({"answer": client_result.get("answer"), "public_turns": len(transcript),
        "unsupported_timing": "damage occurred upon delivery" in client_result.get("answer", "").lower()}, ensure_ascii=False), flush=True)

    early = req(client, "POST", "/api/v1/sessions", headers=headers,
                body={"case_slug": "contract_breach_demo", "student_side": "plaintiff_counsel"},
                expected=(201,), tag="early_session")
    early_sid = early["id"]
    beginning = req(client, "POST", f"/api/v1/sessions/{early_sid}/orchestrate", headers=headers,
                    body={"requested_action": "begin"}, expected=(200,), tag="early_judge_opening")
    show("early_judge_opening", beginning)
    early_texts = [
        "The agreed deadline was May 15, and the delivery arrived on June 2, eighteen days later. The cause of the delay and its relationship to the moisture ingress remain disputed.",
        "The record establishes moisture ingress and failed quality testing on arrival, but not when the ingress began or the amount of loss. I ask the Court to separate those facts from the unresolved causal link.",
    ]
    for index, text in enumerate(early_texts, start=1):
        req(client, "POST", f"/api/v1/sessions/{early_sid}/turns", headers=headers,
            body={"text": text}, expected=(201,), tag=f"early_student_{index}")
        response = req(client, "POST", f"/api/v1/sessions/{early_sid}/orchestrate", headers=headers,
                       body={"user_prompt": text}, expected=(200, 502), tag=f"early_counsel_{index}")
        show(f"early_counsel_{index}", response)
        if response.get("detail"):
            raise RuntimeError("Early hearing counsel response failed after bounded repair")

    early_evaluation = req(client, "POST", f"/api/v1/sessions/{early_sid}/complete", headers=headers,
                           expected=(200, 502), tag="early_evaluation")
    if not early_evaluation.get("detail"):
        early_report = req(client, "GET", f"/api/v1/sessions/{early_sid}/report", headers=headers,
                           expected=(200,), tag="early_report")
        print("EARLY_REPORT_STATUS=" + json.dumps({"status": early_report.get("completion_status"),
              "completed_early": early_report.get("completed_early"),
              "provisional": early_report.get("provisional"),
              "coverage": early_report.get("assessment_coverage"),
              "criteria": [{"code": c.get("criterion_code"), "status": c.get("assessment_status"), "score": c.get("score")}
                           for c in early_report.get("criterion_scores", [])]}, ensure_ascii=False), flush=True)
    auth = req(client, "GET", "/api/v1/auth/me", headers=headers, expected=(200,), tag="auth_preserved_after_early_conclusion")
    restored = req(client, "GET", f"/api/v1/sessions/{early_sid}", headers=headers, expected=(200,), tag="early_session_restored")
    with SessionLocal() as db:
        row = db.get(Session, early_sid)
        assessments = db.query(SessionCriterionAssessment).filter_by(session_id=early_sid).all()
        turns = db.query(Turn).filter_by(session_id=early_sid).all()
        print("EARLY_DB_AUDIT=" + json.dumps({"session_id": early_sid, "status": row.status if row else None,
            "current_stage": row.current_stage if row else None, "completed_early": restored.get("completed_early"),
            "turns": len(turns), "assessments": [{"code": a.criterion_code, "status": a.assessment_status,
                                                   "score": a.score} for a in assessments],
            "auth_role": auth.get("role")}, ensure_ascii=False), flush=True)

engine.dispose()
