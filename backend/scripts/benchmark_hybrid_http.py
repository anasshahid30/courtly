"""Exercise real hybrid completion and report retrieval against disposable SQLite."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import tempfile
import uuid
from pathlib import Path


def main() -> None:
    temp_directory = tempfile.TemporaryDirectory(prefix="courtly-phase8d-hybrid-http-")
    database_path = Path(temp_directory.name) / "disposable.sqlite"
    os.environ["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
    os.environ["EVALUATOR_MODE"] = "hybrid"
    os.environ["LLM_PROVIDER"] = "ollama"
    os.environ["LLM_MODEL"] = "qwen2.5:3b"
    os.environ["LLM_EVALUATOR_MODEL"] = ""
    os.environ["LLM_API_KEY"] = "local-ollama"
    os.environ["JWT_SECRET"] = secrets.token_hex(32)
    os.environ["COURTLY_ENV"] = "development"

    from fastapi.testclient import TestClient

    from app.core.config import settings
    from app.core.llm.factory import get_llm_client
    from app.core.scoring import calculate_provisional_score
    from app.db import SessionLocal, engine
    from app.deps import get_evaluator_llm_service
    from app.main import app
    from app.models import LevelProgress, SessionCriterionAssessment, Turn
    from app.models import Session as SessionModel

    fixture_path = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "hybrid_evaluator_scenarios.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    scenario = next(item for item in fixture["scenarios"] if item["id"] == "strong_completed")
    evaluator = get_llm_client(settings, agent="evaluator")
    if getattr(evaluator, "model", None) != "qwen2.5:3b":
        raise RuntimeError("Refusing to use a non-3B evaluator model in the HTTP benchmark.")
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator

    result: dict[str, object]
    try:
        with TestClient(app) as client:
            email = f"phase8d-{uuid.uuid4().hex[:12]}@courtly.legal"
            password = "DisposableStrongPassword123!"
            registered = client.post("/api/v1/auth/register", json={
                "email": email, "password": password, "full_name": "Disposable Phase 8D Student",
            })
            if registered.status_code != 201:
                raise RuntimeError(
                    f"Disposable registration failed: HTTP {registered.status_code}: {registered.text[:300]}"
                )
            login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
            if login.status_code != 200:
                raise RuntimeError(f"Disposable login failed: HTTP {login.status_code}")
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            created = client.post("/api/v1/sessions", headers=headers, json={"case_slug": "contract_breach_demo"})
            if created.status_code != 201:
                raise RuntimeError(f"Disposable session creation failed: HTTP {created.status_code}")
            session_id = created.json()["id"]
            ordered_turns = [
                ("judge", "The Court opens the hearing and invites counsel to present saved evidence."),
                ("learner", scenario["student_turns"][0]),
                ("opposing_counsel", scenario["opponent_turns"][0]),
                *[("learner", text) for text in scenario["student_turns"][1:]],
            ]
            with SessionLocal() as db:
                session = db.get(SessionModel, session_id)
                session.status = "COMPLETED"
                session.current_stage = 5
                for sequence_no, (speaker, text) in enumerate(ordered_turns, start=1):
                    db.add(Turn(
                        session_id=session_id, sequence_no=sequence_no,
                        speaker_type=speaker, stage_index=0 if speaker == "judge" else 5,
                        text=text,
                    ))
                db.commit()

            completed = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
            if completed.status_code != 200:
                raise RuntimeError(f"Real hybrid completion failed: HTTP {completed.status_code}: {completed.text[:300]}")
            report_response = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
            history_response = client.get("/api/v1/me/sessions", headers=headers)
            if report_response.status_code != 200 or history_response.status_code != 200:
                raise RuntimeError("Persisted hybrid report or history retrieval failed.")
            report = report_response.json()
            history_item = next(item for item in history_response.json() if item["session_id"] == session_id)
            if report["assessment_method"] != "hybrid_behaviour_v1":
                raise RuntimeError("HTTP report did not preserve hybrid assessment method metadata.")
            expected_overall = calculate_provisional_score(report["criterion_scores"])
            if report["overall_score"] != expected_overall:
                raise RuntimeError("Persisted overall percentage does not match the official weighted formula.")

            with SessionLocal() as db:
                row_count = db.query(SessionCriterionAssessment).filter(
                    SessionCriterionAssessment.session_id == session_id
                ).count()
                progress_before = db.query(LevelProgress).filter(
                    LevelProgress.user_id == registered.json()["id"], LevelProgress.level_number == 1
                ).one().attempts
            retry_needed = any(
                item["assessment_status"] == "not_assessed" for item in report["criterion_scores"]
            )
            replay = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
            final_report_response = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
            with SessionLocal() as db:
                replay_row_count = db.query(SessionCriterionAssessment).filter(
                    SessionCriterionAssessment.session_id == session_id
                ).count()
                progress_after = db.query(LevelProgress).filter(
                    LevelProgress.user_id == registered.json()["id"], LevelProgress.level_number == 1
                ).one().attempts
            if (
                replay.status_code != 200
                or final_report_response.status_code != 200
                or row_count != 8
                or replay_row_count != 8
                or progress_before != progress_after
            ):
                raise RuntimeError("Hybrid replay changed assessment rows or academic attempt count.")
            final_report = final_report_response.json()
            replay_score = final_report.get("overall_score")
            if replay_score != calculate_provisional_score(final_report["criterion_scores"]):
                raise RuntimeError("Retried completion did not return a formula-consistent persisted score.")
            if not retry_needed and replay_score != report["overall_score"]:
                raise RuntimeError("Idempotent completion replay changed the persisted overall score.")

            connection = sqlite3.connect(database_path)
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
            connection.close()
            if integrity != "ok" or foreign_keys:
                raise RuntimeError("Disposable SQLite integrity or foreign-key check failed.")
            result = {
                "database": "disposable temporary SQLite",
                "model": evaluator.model,
                "completion_http": completed.status_code,
                "report_http": report_response.status_code,
                "history_http": history_response.status_code,
                "assessment_method": report["assessment_method"],
                "rubric_version": report["rubric_version"],
                "coverage": report["assessment_coverage"],
                "scored_criteria": report["scored_criteria_count"],
                "overall_score": report["overall_score"],
                "official_weighted_formula_score": expected_overall,
                "criteria_persisted": row_count,
                "duplicate_rows_after_replay": replay_row_count,
                "replay_kind": "real completion retry against saved transcript" if retry_needed else "idempotent completion replay",
                "overall_score_after_replay": replay_score,
                "scored_criteria_after_replay": final_report.get("scored_criteria_count"),
                "completion_retryable": retry_needed,
                "attempt_count_unchanged_on_replay": progress_before == progress_after,
                "historical_retrieval_method": history_item["assessment_method"],
                "sqlite_integrity": integrity,
                "foreign_key_violations": len(foreign_keys),
                "criterion_states": {item["criterion_code"]: item["assessment_status"] for item in report["criterion_scores"]},
            }
            print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        app.dependency_overrides.pop(get_evaluator_llm_service, None)
        engine.dispose()
        temp_directory.cleanup()


if __name__ == "__main__":
    main()
