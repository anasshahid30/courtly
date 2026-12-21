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
os.environ["JWT_SECRET"] = "phase8c3-clean-hearing-" + "f" * 40

from app.db import SessionLocal, engine
from app.main import app
from app.models import (
    Objection,
    PresentedEvidence,
    Session,
    SessionCriterionAssessment,
    SessionScore,
    Turn,
)


def call(client, method, path, *, headers=None, body=None, expected=(200,), tag=""):
    start = time.perf_counter()
    response = client.request(method, path, headers=headers, json=body)
    elapsed = time.perf_counter() - start
    try:
        data = response.json()
    except ValueError:
        data = {"text": response.text[:500]}
    print(json.dumps({"tag": tag, "status": response.status_code, "seconds": round(elapsed, 2),
                      "data": data}, ensure_ascii=False, default=str), flush=True)
    if expected is not None and response.status_code not in expected:
        raise RuntimeError(f"{tag}: HTTP {response.status_code}: {response.text[:500]}")
    return data


def ai(tag, data):
    for turn in data.get("turns_generated", []):
        print(json.dumps({"tag": tag, "speaker": turn.get("speaker_type"), "stage": turn.get("stage_index"),
                          "text": turn.get("text"), "metadata": turn.get("metadata")}, ensure_ascii=False), flush=True)


email = "phase8c3-1fde77ed1ff6@courtly.dev"
password = "StrongPassword123!"
with TestClient(app, raise_server_exceptions=False) as client:
    login = call(client, "POST", "/api/v1/auth/login", body={"email": email, "password": password},
                 expected=(200,), tag="auth_login")
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    session = call(client, "POST", "/api/v1/sessions", headers=headers,
                   body={"case_slug": "contract_breach_demo", "student_side": "plaintiff_counsel"},
                   expected=(201,), tag="clean_main_session")
    sid = session["id"]
    print(f"MAIN_SESSION_ID={sid}", flush=True)

    consultation = call(client, "POST", f"/api/v1/sessions/{sid}/client-consultation", headers=headers,
                        body={"request_id": "a8c3e001-0001-4000-8000-000000000001",
                              "question": "When exactly did the moisture damage occur?"},
                        expected=(201,), tag="client_uncertainty")
    private_transcript = call(client, "GET", f"/api/v1/sessions/{sid}/turns", headers=headers,
                              expected=(200,), tag="private_not_in_transcript")
    print(f"CLIENT_PRIVATE_AUDIT={json.dumps({'client': consultation.get('client_name'), 'answer': consultation.get('answer'), 'public_turns': len(private_transcript)}, ensure_ascii=False)}", flush=True)

    started = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                   body={"requested_action": "begin"}, expected=(200,), tag="stage0_begin")
    ai("stage0_begin", started)
    for doc_id in ("doc-1", "doc-2"):
        call(client, "POST", f"/api/v1/sessions/{sid}/evidence", headers=headers,
             body={"evidence_id": doc_id}, expected=(201,), tag=f"present_{doc_id}")
    retry = call(client, "POST", f"/api/v1/sessions/{sid}/evidence", headers=headers,
                 body={"evidence_id": "doc-1"}, expected=(200,), tag="duplicate_exhibit_retry")
    exhibits = call(client, "GET", f"/api/v1/sessions/{sid}/evidence", headers=headers,
                    expected=(200,), tag="exhibit_persistence")

    submissions = [
        (0, "The agreed delivery date was May 15, 2025, and Solis delivered on June 2, eighteen days later. That lateness is established, while the cause and timing of moisture ingress are not."),
        (1, "The Master Freight Agreement summary records a May 15 deadline and humidity-sealed containers. I rely only on that summary and do not infer other contract terms from the missing full text."),
        (1, "The Bill of Lading and Delivery Confirmation summary describes moisture damage to outer cartons and affected serial numbers. It records condition on arrival, not when ingress began or what caused it."),
    ]
    for n, (stage, text) in enumerate(submissions, 1):
        state = call(client, "GET", f"/api/v1/sessions/{sid}", headers=headers, expected=(200,), tag=f"state_before_{n}")
        if state.get("current_stage") != stage:
            advanced = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                            body={"requested_action": "advance"}, expected=(200,), tag=f"advance_to_{stage}")
            if advanced.get("current_stage") != stage:
                raise RuntimeError(f"Expected stage {stage}: {advanced}")
        learner = call(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
                       body={"text": text}, expected=(201,), tag=f"student_submission_{n}")
        response = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                        body={"user_prompt": text}, expected=(200, 502), tag=f"argument_exchange_{n}")
        ai(f"argument_exchange_{n}", response)
        if response.get("detail"):
            raise RuntimeError("Counsel failed factual validation after one repair; saved learner turn retained")
        transcript = call(client, "GET", f"/api/v1/sessions/{sid}/turns", headers=headers,
                          expected=(200,), tag=f"transcript_{n}")
        if sum(t.get("id") == learner["id"] for t in transcript) != 1:
            raise RuntimeError(f"Submission {n} was not persisted exactly once")

    # Stage 2 direct examination of the Claimant witness.
    stage = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                 body={"requested_action": "advance"}, expected=(200,), tag="advance_stage2")
    no_pending = call(client, "POST", f"/api/v1/sessions/{sid}/objections/999/evaluate", headers=headers,
                      expected=(404, 409), tag="no_pending_objection_rejected")
    direct_q = "Ms Rostova, what did you personally observe when the containers were opened, and can you say when or how moisture entered?"
    call(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
         body={"text": direct_q}, expected=(201,), tag="direct_question")
    direct = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                  body={"user_prompt": direct_q, "witness_id": "wit-1"}, expected=(200, 502), tag="direct_witness")
    ai("direct_witness", direct)
    if direct.get("detail"):
        raise RuntimeError("Witness inference failed; no simulated response substituted")

    # Stage 3 cross examination of the Defendant witness; test a supported hearsay objection.
    stage = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                 body={"requested_action": "advance"}, expected=(200,), tag="advance_stage3")
    cross_q = "Mr Vance, you managed transit scheduling and dispatch. What is the basis of your knowledge about the handover, and did you personally observe when moisture entered?"
    call(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
         body={"text": cross_q}, expected=(201,), tag="cross_question")
    cross = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                 body={"user_prompt": cross_q, "witness_id": "wit-2"}, expected=(200, 502), tag="cross_witness")
    ai("cross_witness", cross)
    if cross.get("detail"):
        raise RuntimeError("Cross witness inference failed; no simulated response substituted")
    witness_turn = next((t for t in cross.get("turns_generated", []) if t.get("speaker_type") == "witness"), None)
    objection_id = None
    if witness_turn and any(w in witness_turn.get("text", "").lower() for w in ("staff", "warehouse", "told me", "was informed")):
        objection = call(client, "POST", f"/api/v1/sessions/{sid}/objections", headers=headers,
                         body={"turn_id": witness_turn["id"], "objection_type": "hearsay",
                               "grounds": "The witness attributes the handover account to warehouse staff; the record should establish whether he personally observed the exchange."},
                         expected=(201,), tag="hearsay_objection_create")
        objection_id = objection["id"]
        ruling = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                      body={"requested_action": "step"}, expected=(200,), tag="judge_ruling")
        ai("judge_ruling", ruling)
        objection_after = call(client, "GET", f"/api/v1/sessions/{sid}/objections", headers=headers,
                               expected=(200,), tag="objection_persisted")
        print(f"OBJECTION_RETRY={json.dumps({'id': objection_id, 'status': objection_after[0].get('ruling') if objection_after else None}, ensure_ascii=False)}", flush=True)
    else:
        print("OBJECTION_LIMITATION=No supported hearsay statement was produced by the real witness; no objection was invented.", flush=True)

    stage = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                 body={"requested_action": "advance"}, expected=(200,), tag="advance_stage4")
    closing = ("The agreed record establishes an eighteen-day delay, moisture ingress in 1,200 sensors by arrival, and notice within forty-eight hours. "
               "The summaries support the delivery and arrival-condition facts but do not establish cause or ingress timing. "
               "The contractual significance of the delay and the amount of loss remain for the Court on the evidence actually supplied.")
    call(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
         body={"text": closing}, expected=(201,), tag="closing_submission")
    close_response = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                          body={"user_prompt": closing}, expected=(200, 502), tag="closing_exchange")
    ai("closing_exchange", close_response)
    if close_response.get("detail"):
        raise RuntimeError("Closing stage Counsel/Judge response failed")

    # The advance action into Stage 5 may generate the final Judge turn and close the session in the same response.
    final = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                 body={"requested_action": "advance"}, expected=(200,), tag="advance_and_final_judgment")
    ai("advance_and_final_judgment", final)
    if not final.get("session_completed"):
        final = call(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                     body={"requested_action": "step"}, expected=(200,), tag="final_judgment")
        ai("final_judgment", final)
    if not final.get("session_completed"):
        raise RuntimeError("Stage 5 did not generate a final determination")

    evaluation = call(client, "POST", f"/api/v1/sessions/{sid}/complete", headers=headers,
                      expected=(200, 502), tag="genuine_3b_evaluation")
    if not evaluation.get("detail"):
        report = call(client, "GET", f"/api/v1/sessions/{sid}/report", headers=headers,
                      expected=(200,), tag="saved_report")
        duplicate = call(client, "POST", f"/api/v1/sessions/{sid}/complete", headers=headers,
                         expected=(200,), tag="idempotent_completion_retry")
        repeat = call(client, "GET", f"/api/v1/sessions/{sid}/report", headers=headers,
                      expected=(200,), tag="repeat_report")
        print("REPORT_CRITERIA=" + json.dumps(report.get("criterion_scores", []), ensure_ascii=False), flush=True)
        print(f"EVAL_REPEAT_STABLE={duplicate.get('assessment_coverage') == evaluation.get('assessment_coverage') and repeat.get('assessment_coverage') == report.get('assessment_coverage')}", flush=True)
    restored = call(client, "GET", f"/api/v1/sessions/{sid}", headers=headers, expected=(200,), tag="session_restore")
    call(client, "GET", "/api/v1/auth/me", headers=headers, expected=(200,), tag="account_still_authenticated")

    with SessionLocal() as db:
        saved_turns = db.query(Turn).filter_by(session_id=sid).order_by(Turn.sequence_no).all()
        assessments = db.query(SessionCriterionAssessment).filter_by(session_id=sid).all()
        scores = db.query(SessionScore).filter_by(session_id=sid).all()
        saved_exhibits = db.query(PresentedEvidence).filter_by(session_id=sid).all()
        saved_objections = db.query(Objection).filter_by(session_id=sid).all()
        row = db.get(Session, sid)
        print("FINAL_DB_AUDIT=" + json.dumps({
            "session_id": sid, "status": row.status if row else None, "stage": row.current_stage if row else None,
            "restored_status": restored.get("status"), "turns": len(saved_turns),
            "speakers": [t.speaker_type for t in saved_turns],
            "exhibits": [e.evidence_id for e in saved_exhibits],
            "objections": [{"id": o.id, "type": o.objection_type, "ruling": o.ruling} for o in saved_objections],
            "assessment_coverage": evaluation.get("assessment_coverage"),
            "assessments": [{"code": a.criterion_code, "status": a.assessment_status, "score": a.score,
                             "evidence": a.evidence_quote, "explanation": a.explanation} for a in assessments],
            "scores": [{"code": s.criterion_code, "score": s.score} for s in scores],
            "evidence_count": len(exhibits), "duplicate_evidence_id": retry.get("evidence_id"),
            "objection_exercised": objection_id is not None,
        }, ensure_ascii=False), flush=True)

engine.dispose()
