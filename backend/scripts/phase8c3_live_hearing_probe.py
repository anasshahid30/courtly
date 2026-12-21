from __future__ import annotations

"""Bounded real-model Phase 8C.3 hearing probe on isolated SQLite copies."""

import json
import os
import sqlite3
import sys
import tempfile
import time
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
scratch = Path(tempfile.mkdtemp(prefix="courtly-phase8c3-"))
probe_db = scratch / "courtly_probe.sqlite"
probe_rag = scratch / "courtly_rag_copy.sqlite"
rag_source = BACKEND / "courtly_rag.db"
if rag_source.exists():
    with (sqlite3.connect(f"file:{rag_source.as_posix()}?mode=ro", uri=True) as source,
          sqlite3.connect(probe_rag) as target):
        source.backup(target)

os.environ["DATABASE_URL"] = f"sqlite:///{probe_db.as_posix()}"
os.environ["VECTOR_STORE_PATH"] = str(probe_rag)
os.environ["COURTLY_ENV"] = "development"
os.environ["JWT_SECRET"] = uuid.uuid4().hex + uuid.uuid4().hex

engine_to_dispose = None
events: list[dict] = []


def log(event: str, **data) -> None:
    row = {"event": event, **data}
    events.append(row)
    print(json.dumps(row, ensure_ascii=False, default=str), flush=True)


def request(client, method: str, path: str, *, headers=None, body=None, expected=(200,), tag=""):
    started = time.perf_counter()
    response = client.request(method, path, headers=headers, json=body)
    elapsed = time.perf_counter() - started
    try:
        payload = response.json()
    except ValueError:
        payload = {"raw": response.text[:400]}
    row = {"tag": tag, "method": method, "path": path, "status": response.status_code,
           "seconds": round(elapsed, 2), "body": payload}
    log("http", **row)
    if expected is not None and response.status_code not in expected:
        raise RuntimeError(f"{tag or path}: HTTP {response.status_code}: {response.text[:500]}")
    return response, payload, elapsed


def print_turns(tag: str, payload: dict) -> None:
    for turn in payload.get("turns_generated", []):
        log("ai_turn", tag=tag, speaker=turn.get("speaker_type"), stage=turn.get("stage_index"),
            text=(turn.get("text") or "")[:1000], metadata=turn.get("metadata"),
            sequence_no=turn.get("sequence_no"))


def run() -> None:
    global engine_to_dispose
    from fastapi.testclient import TestClient

    from app.db import SessionLocal, engine
    from app.main import app
    from app.models import ClientConsultationExchange, Objection, PresentedEvidence, Session, Turn

    engine_to_dispose = engine
    with TestClient(app, raise_server_exceptions=False) as client:
        email = f"phase8c3-{uuid.uuid4().hex[:12]}@courtly.dev"
        password = "StrongPassword123!"
        _, _registration, _ = request(
            client, "POST", "/api/v1/auth/register",
            body={"email": email, "password": password, "full_name": "Synthetic QA Advocate"},
            expected=(201,), tag="disposable_registration")
        _, login, _ = request(client, "POST", "/api/v1/auth/login",
                              body={"email": email, "password": password}, expected=(200,), tag="disposable_login")
        headers = {"Authorization": f"Bearer {login['access_token']}"}
        request(client, "GET", "/api/v1/auth/me", headers=headers, expected=(200,), tag="auth_before_hearing")
        _, created, _ = request(client, "POST", "/api/v1/sessions", headers=headers,
                                body={"case_slug": "contract_breach_demo", "student_side": "plaintiff_counsel"},
                                expected=(201,), tag="main_session_create")
        sid = created["id"]
        log("session", id=sid, student_role=created.get("student_role"), database="disposable SQLite")

        questions = [
            "Can you explain what happened?",
            "What exactly are you concerned about?",
            "Are you being completely truthful with me?",
            "Is there anything you have not told me?",
            "What outcome do you want?",
            "What evidence do you have?",
            "When exactly did the moisture damage occur?",
        ]
        first_request_id = str(uuid.uuid4())
        first_answer = None
        for index, question in enumerate(questions):
            request_id = first_request_id if index == 0 else str(uuid.uuid4())
            _, answer, _elapsed = request(
                client, "POST", f"/api/v1/sessions/{sid}/client-consultation", headers=headers,
                body={"request_id": request_id, "question": question}, expected=(201,),
                tag=f"client_question_{index + 1}")
            if index == 0:
                first_answer = answer
        _, duplicate_answer, _ = request(
            client, "POST", f"/api/v1/sessions/{sid}/client-consultation", headers=headers,
            body={"request_id": first_request_id, "question": questions[0]}, expected=(200,),
            tag="client_idempotent_retry")
        _, consultation, _ = request(client, "GET", f"/api/v1/sessions/{sid}/client-consultation",
                                     headers=headers, expected=(200,), tag="client_history")
        _, before_turns, _ = request(client, "GET", f"/api/v1/sessions/{sid}/turns", headers=headers,
                                     expected=(200,), tag="private_consultation_not_public")
        log("client_audit", client_name=consultation.get("client_name"), exchanges=len(consultation.get("exchanges", [])),
            transcript_turns=len(before_turns), duplicate_reused=(duplicate_answer.get("exchange_no") == first_answer.get("exchange_no")),
            all_answers_first_person=all((x.get("answer", "").lower().find("i ") >= 0) for x in consultation.get("exchanges", [])))

        _, begun, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                              body={"requested_action": "begin"}, expected=(200,), tag="stage_0_judge_opening")
        print_turns("judge_opening", begun)

        for doc_id in ("doc-1", "doc-2"):
            request(client, "POST", f"/api/v1/sessions/{sid}/evidence", headers=headers,
                    body={"evidence_id": doc_id}, expected=(201,), tag=f"present_{doc_id}")
        request(client, "POST", f"/api/v1/sessions/{sid}/evidence", headers=headers,
                body={"evidence_id": "doc-1"}, expected=(200,), tag="exhibit_duplicate_retry")
        request(client, "GET", f"/api/v1/sessions/{sid}/evidence", headers=headers,
                expected=(200,), tag="exhibit_persistence")

        arguments = [
            (0, "The agreed dates show delivery on June 2, 2025, eighteen days after May 15. I ask the Court to distinguish that delay from the moisture issue, whose timing and cause are not established by the agreed facts."),
            (1, "The Master Freight Agreement summary states a May 15 deadline and humidity-sealed containers. I rely on the presented agreement, but I do not claim the bundle supplies any additional clause text."),
            (1, "The bill of lading summary records moisture damage to outer cartons and affected serial numbers. It supports condition on arrival, not when or how moisture entered; that causal gap still needs proof."),
        ]
        for index, (stage, argument) in enumerate(arguments, start=1):
            state = request(client, "GET", f"/api/v1/sessions/{sid}", headers=headers,
                            expected=(200,), tag=f"before_argument_{index}")[1]
            if state.get("current_stage") != stage:
                _, advanced, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                         body={"requested_action": "advance"}, expected=(200,),
                                         tag=f"advance_to_stage_{stage}")
                if advanced.get("current_stage") != stage:
                    raise RuntimeError(f"expected stage {stage}, got {advanced.get('current_stage')}")
            _, saved, _ = request(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
                                  body={"text": argument}, expected=(201,), tag=f"student_argument_{index}")
            _, orchestrated, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                         body={"user_prompt": argument}, expected=(200,),
                                         tag=f"counsel_response_{index}")
            print_turns(f"argument_exchange_{index}", orchestrated)
            if not any(t.get("speaker_type") == "opposing_counsel" for t in orchestrated.get("turns_generated", [])):
                raise RuntimeError(f"No Opposing Counsel response after student submission {index}")
            # The route saved the learner turn once; repeated retrieval must not duplicate it.
            _, transcript, _ = request(client, "GET", f"/api/v1/sessions/{sid}/turns", headers=headers,
                                       expected=(200,), tag=f"transcript_after_argument_{index}")
            if sum(t.get("id") == saved.get("id") for t in transcript) != 1:
                raise RuntimeError(f"student submission {index} did not persist exactly once")

        # Stage 2 direct examination: questions distinguish arrival condition from unknown cause/time.
        _, _advance2, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                 body={"requested_action": "advance"}, expected=(200,), tag="advance_to_direct")
        direct_q = "Ms Rostova, what did you personally observe when the containers were opened, and can you say when or how the moisture entered?"
        _, _direct_saved, _ = request(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
                                     body={"text": direct_q}, expected=(201,), tag="direct_question")
        _, direct, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                               body={"user_prompt": direct_q, "witness_id": "wit-1"}, expected=(200,),
                               tag="direct_witness")
        print_turns("direct_witness", direct)

        # Stage 3 cross examination of the carrier witness, without asserting unknown facts.
        _, _advance3, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                 body={"requested_action": "advance"}, expected=(200,), tag="advance_to_cross")
        cross_q = "Mr Vance, you managed the transit schedule and dispatch. What is the basis of your knowledge about the handover, and did you personally observe when moisture entered the containers?"
        _, _cross_saved, _ = request(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
                                    body={"text": cross_q}, expected=(201,), tag="cross_question")
        _, cross, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                              body={"user_prompt": cross_q, "witness_id": "wit-2"}, expected=(200,),
                              tag="cross_witness")
        print_turns("cross_witness", cross)
        witness_turn = next((t for t in cross.get("turns_generated", []) if t.get("speaker_type") == "witness"), None)
        objection_data = None
        if witness_turn and any(word in witness_turn.get("text", "").lower() for word in ("staff", "warehouse", "told me", "was informed")):
            _, objection_data, _ = request(
                client, "POST", f"/api/v1/sessions/{sid}/objections", headers=headers,
                body={"turn_id": witness_turn["id"], "objection_type": "hearsay",
                      "grounds": "The witness attributes the handover account to warehouse staff; the record should establish whether the witness personally observed that exchange."},
                expected=(201,), tag="hearsay_objection")
            _, ruling, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                   body={"requested_action": "step"}, expected=(200,), tag="judge_objection_ruling")
            print_turns("objection_ruling", ruling)

        # Stage 4 closing and stage 5 genuine judicial determination.
        _, _advance4, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                 body={"requested_action": "advance"}, expected=(200,), tag="advance_to_closing")
        closing = ("The agreed record proves an eighteen-day delay and moisture ingress in 1,200 sensors on arrival, "
                   "with notice within forty-eight hours. The agreement and delivery summaries support those facts. "
                   "The cause and timing of ingress, materiality of delay, and amount of loss remain disputed; "
                   "the Court should decide only what this evidence supports.")
        _, _closing_saved, _ = request(client, "POST", f"/api/v1/sessions/{sid}/turns", headers=headers,
                                      body={"text": closing}, expected=(201,), tag="closing_submission")
        _, closing_result, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                       body={"user_prompt": closing}, expected=(200,), tag="closing_response")
        print_turns("closing_exchange", closing_result)
        _, advance5, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                body={"requested_action": "advance"}, expected=(200,), tag="advance_to_judgment")
        if advance5.get("session_completed"):
            judgment = advance5
        else:
            _, judgment, _ = request(client, "POST", f"/api/v1/sessions/{sid}/orchestrate", headers=headers,
                                     body={"requested_action": "step"}, expected=(200,), tag="final_judgment")
        print_turns("final_judgment", judgment)
        if not judgment.get("session_completed"):
            raise RuntimeError("Stage 5 did not close the session after its Judge determination")

        # Genuine 3B evaluator, no response fabrication; one bounded call.
        _, evaluated, _ = request(client, "POST", f"/api/v1/sessions/{sid}/complete", headers=headers,
                                  expected=(200, 502), tag="genuine_evaluation")
        if evaluated.get("assessment_coverage") is not None or evaluated.get("criterion_scores") is not None:
            _, _report, _ = request(client, "GET", f"/api/v1/sessions/{sid}/report", headers=headers,
                                   expected=(200,), tag="report_retrieval")
            _, _duplicate_complete, _ = request(client, "POST", f"/api/v1/sessions/{sid}/complete",
                                               headers=headers, expected=(200,), tag="completion_idempotency")
            _, _report_again, _ = request(client, "GET", f"/api/v1/sessions/{sid}/report", headers=headers,
                                         expected=(200,), tag="repeated_report_retrieval")

        # Separate early-ended hearing, followed by authenticated session restoration.
        _, early_created, _ = request(client, "POST", "/api/v1/sessions", headers=headers,
                                      body={"case_slug": "contract_breach_demo", "student_side": "plaintiff_counsel"},
                                      expected=(201,), tag="early_session_create")
        early_id = early_created["id"]
        _, _early_begin, _ = request(client, "POST", f"/api/v1/sessions/{early_id}/orchestrate", headers=headers,
                                    body={"requested_action": "begin"}, expected=(200,), tag="early_judge_opening")
        early_texts = [
            "The agreed delivery date was May 15 and delivery occurred on June 2, eighteen days later. I do not suggest the delay proves the cause of moisture ingress.",
            "The delivery summary records affected goods on arrival. The time and cause of moisture ingress and the amount of any loss remain unproved on this record.",
        ]
        for i, text in enumerate(early_texts, start=1):
            request(client, "POST", f"/api/v1/sessions/{early_id}/turns", headers=headers,
                    body={"text": text}, expected=(201,), tag=f"early_submission_{i}")
            _, early_exchange, _ = request(client, "POST", f"/api/v1/sessions/{early_id}/orchestrate", headers=headers,
                                           body={"user_prompt": text}, expected=(200,), tag=f"early_counsel_{i}")
            print_turns(f"early_exchange_{i}", early_exchange)
        _, early_eval, _ = request(client, "POST", f"/api/v1/sessions/{early_id}/complete", headers=headers,
                                   expected=(200, 502), tag="early_provisional_evaluation")
        if early_eval.get("assessment_coverage") is not None:
            request(client, "GET", f"/api/v1/sessions/{early_id}/report", headers=headers,
                    expected=(200,), tag="early_report_retrieval")
        request(client, "GET", "/api/v1/auth/me", headers=headers, expected=(200,), tag="auth_after_early_conclusion")
        request(client, "GET", f"/api/v1/sessions/{early_id}", headers=headers, expected=(200,), tag="session_restoration")

        with SessionLocal() as db:
            main_turns = db.query(Turn).filter(Turn.session_id == sid).order_by(Turn.sequence_no).all()
            main_exhibits = db.query(PresentedEvidence).filter_by(session_id=sid).all()
            main_objections = db.query(Objection).filter_by(session_id=sid).all()
            consultations = db.query(ClientConsultationExchange).filter_by(session_id=sid).count()
            main_session = db.get(Session, sid)
            log("db_audit", session_id=sid, turns=len(main_turns), exhibits=[x.evidence_id for x in main_exhibits],
                objections=[{"type": x.objection_type, "ruling": x.ruling, "turn_id": x.turn_id} for x in main_objections],
                client_exchanges=consultations, status=main_session.status, stage=main_session.current_stage,
                private_consults_in_transcript=any("client consultation" in t.text.lower() for t in main_turns))
        log("summary", main_session_id=sid, early_session_id=early_id,
            evaluation_coverage=evaluated.get("assessment_coverage"),
            evaluation_status=evaluated.get("report_status") or evaluated.get("status"),
            objection_exercised=objection_data is not None,
            main_database=str(probe_db), rag_copy=str(probe_rag), event_count=len(events))


try:
    run()
finally:
    if engine_to_dispose is not None:
        engine_to_dispose.dispose()
    # Keep disposable DB and copy until the parent records their integrity; only test data is inside.
    print(f"DISPOSABLE_ARTIFACTS={scratch}", flush=True)
