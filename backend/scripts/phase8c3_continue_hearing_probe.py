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
os.environ["JWT_SECRET"] = "phase8c3-continue-" + "e" * 40

from app.db import SessionLocal, engine
from app.deps import get_opposing_counsel_service, get_orchestrator_service
from app.main import app
from app.models import SessionCriterionAssessment, SessionScore, Turn


class TracedLLM:
    def __init__(self, real):
        self.real = real

    async def complete(self, *args, **kwargs):
        response = await self.real.complete(*args, **kwargs)
        print("RAW_LLM_RESPONSE=" + json.dumps(response.text, ensure_ascii=False), flush=True)
        return response


def record(client, method, path, *, headers=None, body=None, expect=(200,), tag=""):
    started = time.perf_counter()
    response = client.request(method, path, headers=headers, json=body)
    elapsed = time.perf_counter() - started
    try:
        payload = response.json()
    except ValueError:
        payload = {"raw": response.text[:500]}
    print(json.dumps({"tag": tag, "status": response.status_code, "seconds": round(elapsed, 2),
                      "body": payload}, ensure_ascii=False, default=str), flush=True)
    if expect is not None and response.status_code not in expect:
        raise RuntimeError(f"{tag}: HTTP {response.status_code}: {response.text[:500]}")
    return payload


def show(tag, payload):
    for turn in payload.get("turns_generated", []):
        print(json.dumps({"tag": tag, "speaker": turn.get("speaker_type"), "stage": turn.get("stage_index"),
                          "text": turn.get("text"), "metadata": turn.get("metadata")},
                         ensure_ascii=False), flush=True)


app.dependency_overrides[get_opposing_counsel_service] = lambda: __import__(
    "app.core.opposing_counsel.service", fromlist=["OpposingCounselService"]
).OpposingCounselService(llm_client=TracedLLM(__import__(
    "app.core.llm", fromlist=["get_llm_client"]
).get_llm_client(agent="opposing_counsel")))

# The orchestrator owns its own role services, so trace its Counsel client too.
def make_orchestrator():
    from app.core.judge.service import JudgeService
    from app.core.llm import get_llm_client
    from app.core.opposing_counsel.service import OpposingCounselService
    from app.core.orchestration.service import CourtroomOrchestratorService
    from app.core.witness.service import WitnessService
    return CourtroomOrchestratorService(
        judge_service=JudgeService(),
        opposing_counsel_service=OpposingCounselService(llm_client=TracedLLM(get_llm_client(agent="opposing_counsel"))),
        witness_service=WitnessService(),
    )

app.dependency_overrides[get_orchestrator_service] = make_orchestrator

email = "phase8c3-1fde77ed1ff6@courtly.dev"
sid = 1
with TestClient(app, raise_server_exceptions=False) as client:
    login = record(client, "POST", "/api/v1/auth/login", body={"email": email, "password": "StrongPassword123!"},
                   expect=(200,), tag="resume_login")
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    current = record(client, "GET", f"/api/v1/sessions/{sid}", headers=headers, expect=(200,), tag="resume_state")
    if current.get("current_stage") != 1 or current.get("status") != "IN_PROGRESS":
        raise RuntimeError(f"Unexpected resumed hearing state: {current}")

    text = ("The Bill of Lading and Delivery Confirmation summary records moisture damage to outer cartons and "
            "affected serial numbers. It establishes condition on arrival, not when the ingress began or what caused it.")
    saved = record(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
                   body={"text": text}, expect=(201,), tag="saved_evidence_argument")
    reply = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                   body={"user_prompt": text}, expect=(200, 502), tag="evidence_counsel_retry")
    show("evidence_counsel_retry", reply)
    if reply.get("detail"):
        raise RuntimeError("Evidence argument received a retryable AI failure; stopping this run rather than looping.")
    transcript = record(client, "GET", f"/api/v1/sessions/{sid}/turns", headers=headers, expect=(200,), tag="argument_saved_once")
    if sum(t.get("id") == saved["id"] for t in transcript) != 1:
        raise RuntimeError("Saved evidence argument was duplicated")

    advance = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                     body={"requested_action": "advance"}, expect=(200,), tag="stage_2_advance")
    if advance.get("current_stage") != 2:
        raise RuntimeError(f"Expected Stage 2; got {advance}")
    direct_q = "Ms Rostova, what did you personally observe when the containers were opened, and can you say when or how the moisture entered?"
    record(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
           body={"text": direct_q}, expect=(201,), tag="direct_exam_question")
    direct = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                    body={"user_prompt": direct_q, "witness_id": "wit-1"}, expect=(200, 502), tag="real_direct_witness")
    show("real_direct_witness", direct)
    if direct.get("detail"):
        raise RuntimeError("Direct witness inference failed; stopping without fabricating testimony")

    advance = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                     body={"requested_action": "advance"}, expect=(200,), tag="stage_3_advance")
    if advance.get("current_stage") != 3:
        raise RuntimeError(f"Expected Stage 3; got {advance}")
    cross_q = "Mr Vance, you managed the transit schedule and dispatch. What is the basis of your knowledge about the handover, and did you personally observe when moisture entered the containers?"
    record(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
           body={"text": cross_q}, expect=(201,), tag="cross_exam_question")
    cross = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                   body={"user_prompt": cross_q, "witness_id": "wit-2"}, expect=(200, 502), tag="real_cross_witness")
    show("real_cross_witness", cross)
    if cross.get("detail"):
        raise RuntimeError("Cross witness inference failed; stopping without fabricating testimony")
    witness_turn = next((t for t in cross.get("turns_generated", []) if t.get("speaker_type") == "witness"), None)
    objection_exercised = False
    if witness_turn and any(w in witness_turn.get("text", "").lower() for w in ("staff", "warehouse", "told me", "was informed")):
        objection = record(client, "POST", f"/api/v1/sessions/{sid}/objections", headers=headers,
                           body={"turn_id": witness_turn["id"], "objection_type": "hearsay",
                                 "grounds": "The witness attributes the handover account to warehouse staff; the record should establish whether the witness personally observed that exchange."},
                           expect=(201,), tag="valid_hearsay_objection")
        ruling = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                        body={"requested_action": "step"}, expect=(200, 502), tag="real_judge_objection_ruling")
        show("real_judge_objection_ruling", ruling)
        objection_exercised = True
    else:
        invalid = record(client, "POST", f"/api/v1/sessions/{sid}/objections", headers=headers,
                         body={"turn_id": witness_turn["id"] if witness_turn else None,
                               "objection_type": "made_up", "grounds": "test invalid request"},
                         expect=(422,), tag="invalid_objection_rejected")

    advance = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                     body={"requested_action": "advance"}, expect=(200,), tag="stage_4_advance")
    if advance.get("current_stage") != 4:
        raise RuntimeError(f"Expected Stage 4; got {advance}")
    closing = ("The agreed record proves an eighteen-day delay and moisture ingress in 1,200 sensors on arrival, "
               "with notice within forty-eight hours. The agreement and delivery summaries support those facts. "
               "The cause and timing of ingress, materiality of delay, and amount of loss remain disputed; "
               "the Court should decide only what this evidence supports.")
    record(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
           body={"text": closing}, expect=(201,), tag="closing_submission")
    closing_result = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                            body={"user_prompt": closing}, expect=(200, 502), tag="real_closing_exchange")
    show("real_closing_exchange", closing_result)
    if closing_result.get("detail"):
        raise RuntimeError("Closing argument response failed")

    advance = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                     body={"requested_action": "advance"}, expect=(200,), tag="stage_5_advance")
    if advance.get("current_stage") != 5:
        raise RuntimeError(f"Expected Stage 5; got {advance}")
    judgment = record(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                      body={"requested_action": "step"}, expect=(200, 502), tag="real_final_judgment")
    show("real_final_judgment", judgment)
    if judgment.get("detail") or not judgment.get("session_completed"):
        raise RuntimeError("Final judgment did not complete the hearing")

    evaluation = record(client, "POST", f"/api/v1/sessions/{sid}/complete", headers=headers,
                        expect=(200, 502), tag="real_3b_evaluation")
    if not evaluation.get("detail"):
        report = record(client, "GET", f"/api/v1/sessions/{sid}/report", headers=headers,
                        expect=(200,), tag="saved_report")
        record(client, "POST", f"/api/v1/sessions/{sid}/complete", headers=headers,
               expect=(200,), tag="evaluation_duplicate_request")
        record(client, "GET", f"/api/v1/sessions/{sid}/report", headers=headers,
               expect=(200,), tag="report_repeated_retrieval")
        print("REPORT_CRITERIA=" + json.dumps(report.get("criterion_scores", []), ensure_ascii=False), flush=True)

    state = record(client, "GET", f"/api/v1/sessions/{sid}", headers=headers,
                   expect=(200,), tag="completed_session_restore")
    with SessionLocal() as db:
        assessments = db.query(SessionCriterionAssessment).filter_by(session_id=sid).all()
        scores = db.query(SessionScore).filter_by(session_id=sid).all()
        turns = db.query(Turn).filter_by(session_id=sid).order_by(Turn.sequence_no).all()
        print("DB_FINAL=" + json.dumps({"status": state.get("status"), "stage": state.get("current_stage"),
              "assessments": [{"code": a.criterion_code, "status": a.assessment_status, "score": a.score,
                               "evidence": a.evidence_quote, "explanation": a.explanation, "feedback": a.feedback}
                              for a in assessments],
              "scores": [{"code": s.criterion_code, "score": s.score} for s in scores],
              "turns": [{"speaker": t.speaker_type, "stage": t.stage_index, "text": t.text} for t in turns],
              "objection_exercised": objection_exercised}, ensure_ascii=False), flush=True)

engine.dispose()
