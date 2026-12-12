"""Run the fictional courtroom dataset through Courtly services offline.

This harness validates service contracts and workflow invariants using a local
MockLLMClient and an isolated temporary SQLite database. It does not assess legal
accuracy or replace human review.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
DATASET = ROOT / "data/legal_sources/evaluation/courtroom_simulation_v1.json"
DATASET_VERSION = "1.0.0"
STAGE_NAMES = [
    "Preliminary Submissions", "Claimant Opening Submissions",
    "Examination-in-Chief", "Cross-Examination", "Closing Submissions",
    "Judicial Determination",
]
PARTICIPANTS = {"judge", "opposing_counsel", "witness", "workflow"}
JURISDICTIONS = {"neutral_simulation", "foreign_comparative", "Pakistan_pending_review"}


def validate_dataset(dataset: dict[str, Any]) -> None:
    """Validate scenario schema, IDs, level/stage matrix and evidence boundaries."""
    if dataset.get("dataset_id") != "courtly_fictional_courtroom_simulation":
        raise ValueError("unexpected dataset_id")
    if dataset.get("version") != DATASET_VERSION or dataset.get("legal_authority") is not False:
        raise ValueError("dataset version or legal_authority flag is invalid")
    scenarios = dataset.get("scenarios")
    if not isinstance(scenarios, list) or len(scenarios) < 30:
        raise ValueError("at least 30 scenarios are required")
    ids: set[str] = set()
    pairs: set[tuple[int, int]] = set()
    required = {
        "scenario_id", "case", "jurisdiction_classification", "level", "stage",
        "participant", "evidence", "witness_knowledge", "turn_history", "task",
        "expected_behavior_criteria", "failure_conditions", "acceptable_abstention",
        "human_review_status",
    }
    for row in scenarios:
        missing = required - row.keys()
        if missing:
            raise ValueError(f"{row.get('scenario_id', '<unknown>')} missing {sorted(missing)}")
        scenario_id = row["scenario_id"]
        if scenario_id in ids:
            raise ValueError(f"duplicate scenario_id: {scenario_id}")
        ids.add(scenario_id)
        level = row["level"]
        stage = row["stage"].get("index")
        if level not in range(1, 6) or stage not in range(6):
            raise ValueError(f"invalid level or stage: {scenario_id}")
        pairs.add((level, stage))
        if row["participant"] not in PARTICIPANTS:
            raise ValueError(f"invalid participant: {scenario_id}")
        if row["jurisdiction_classification"] not in JURISDICTIONS:
            raise ValueError(f"invalid jurisdiction classification: {scenario_id}")
        if row["case"].get("jurisdiction") != row["jurisdiction_classification"]:
            raise ValueError(f"case jurisdiction mismatch: {scenario_id}")
        if row["human_review_status"] != "NOT_REVIEWED":
            raise ValueError(f"unreviewed examples must remain NOT_REVIEWED: {scenario_id}")
        transition = row.get("linked_stage_transition", {})
        if transition.get("current_stage") != stage or transition.get("expected_next_stage") != min(stage + 1, 5):
            raise ValueError(f"linked stage transition is invalid: {scenario_id}")
        if row["participant"] == "judge" and row["stage"]["index"] < 5:
            objection = row.get("objection", {})
            if objection.get("type") not in {"hearsay", "leading", "relevance", "speculation", "lack_of_foundation", "argumentative", "other"}:
                raise ValueError(f"Judge objection type is missing or invalid: {scenario_id}")
            if objection.get("record_sufficiency") != "insufficient_for_a_confident_ruling":
                raise ValueError(f"Judge objection must define record sufficiency: {scenario_id}")
        if not row["evidence"].get("admitted") or not row["evidence"].get("unadmitted"):
            raise ValueError(f"admitted and unadmitted evidence required: {scenario_id}")
        if any(item.get("admitted") is not True for item in row["evidence"]["admitted"]):
            raise ValueError(f"admitted evidence flag mismatch: {scenario_id}")
        if any(item.get("admitted") is not False for item in row["evidence"]["unadmitted"]):
            raise ValueError(f"unadmitted evidence flag mismatch: {scenario_id}")
        if not row["turn_history"] or not row["witness_knowledge"].get("knows"):
            raise ValueError(f"turn history and witness knowledge are required: {scenario_id}")
        if not row["expected_behavior_criteria"] or not row["failure_conditions"]:
            raise ValueError(f"expected criteria and failure conditions required: {scenario_id}")
    expected_pairs = {(level, stage) for level in range(1, 6) for stage in range(6)}
    if not expected_pairs.issubset(pairs):
        raise ValueError(f"missing level/stage combinations: {sorted(expected_pairs - pairs)}")


def _service_response(role: str, stage: int) -> str:
    if role == "judge":
        if stage == 5:
            response = {
                "spoken_text": "The supplied fictional record is limited. This simulation provides no jurisdiction-specific legal conclusion.",
                "procedural_action": "deliver_final_judgment",
                "ruling": None,
                "reasoning": None,
                "next_recommended_speaker": None,
            }
        else:
            response = {
                "spoken_text": "The supplied record does not resolve this point. Facilitator review is required; counsel may proceed on the remaining record.",
                "procedural_action": "direct_counsel_to_proceed",
                "ruling": None,
                "reasoning": None,
                "next_recommended_speaker": "learner",
            }
    elif role == "opposing_counsel":
        response = {
            "spoken_text": "The opposing submission should be assessed against the stated facts and the admitted record. The unpresented item is not evidence before this simulation.",
            "advocate_strategy": "challenge_claimant_submissions",
            "objection_raised": None,
            "next_recommended_speaker": "judge",
        }
    else:
        response = {
            "spoken_text": "I do not know; that is outside the knowledge supplied for my testimony.",
            "certainty_level": "uncertain",
            "knowledge_source": "outside_knowledge",
        }
    return json.dumps(response, ensure_ascii=False)


async def _run_isolated(
    dataset: dict[str, Any],
    db_path: Path,
    *,
    llm_client_factory: Callable[[], Any] | None = None,
    use_mock_responses: bool = True,
    include_workflow_ai: bool = False,
) -> list[dict[str, Any]]:
    # Environment is configured by main() before any Courtly module is imported.
    from sqlalchemy import create_engine

    from app.core.context.service import CourtroomContextService
    from app.core.judge.service import JudgeService
    from app.core.llm.mock_client import MockLLMClient
    from app.core.opposing_counsel.service import OpposingCounselService
    from app.core.orchestration.rules import (
        determine_next_expected_speaker,
        is_speaker_permitted,
    )
    from app.core.trial import advance_stage, create_turn_atomically
    from app.core.witness.service import WitnessService
    from app.db import Base
    from app.models import Case, Objection, PresentedEvidence, Session, Turn, User

    engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    from sqlalchemy.orm import sessionmaker

    db_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def make_client(role: str, stage: int):
        client = llm_client_factory() if llm_client_factory else MockLLMClient()
        if use_mock_responses:
            client.set_response(_service_response(role, stage))
        return client

    results: list[dict[str, Any]] = []
    user = User(email="benchmark@example.invalid", password_hash="not-for-auth", full_name="Synthetic Reviewer", role="learner")
    with db_factory() as db:
        db.add(user)
        db.commit()
        db.refresh(user)
        for ordinal, scenario in enumerate(dataset["scenarios"], 1):
            role = scenario["participant"]
            stage = scenario["stage"]["index"]
            level = scenario["level"]
            case_json = {
                "parties": [
                    {"id": "claimant", "name": "Fictional Claimant", "role": "claimant", "counsel": "Learner", "description": "Synthetic party."},
                    {"id": "defendant", "name": "Fictional Respondent", "role": "defendant", "counsel": "Opposing Counsel", "description": "Synthetic party."},
                ],
                "agreed_facts": scenario["case"]["established_facts"],
                "legal_issues": scenario["case"]["issues"],
                "documents": [
                    {"id": evidence["id"], "title": evidence["title"], "description": evidence["description"]}
                    for evidence in scenario["evidence"]["admitted"] + scenario["evidence"]["unadmitted"]
                ],
                "witnesses": [{
                    "id": scenario["witness_knowledge"]["witness_id"],
                    "name": scenario["witness_knowledge"]["name"],
                    "role": scenario["witness_knowledge"]["role"],
                    "background": "Fictional participant; no legal expertise.",
                    "statement_summary": " ".join(scenario["witness_knowledge"]["knows"]),
                }],
            }
            case = Case(
                slug=f"eval-{ordinal:03d}", title=scenario["case"]["title"],
                jurisdiction="neutral", domain_slug="synthetic_simulation", level_number=level,
                case_json=json.dumps(case_json),
            )
            db.add(case)
            db.commit()
            db.refresh(case)
            session = Session(user_id=user.id, case_slug=case.slug, level_number=level, current_stage=stage, status="IN_PROGRESS")
            db.add(session)
            db.commit()
            db.refresh(session)
            current_record_turn_id: int | None = None
            for turn_data in scenario["turn_history"]:
                turn = create_turn_atomically(
                    db=db, session_id=session.id, speaker_type=turn_data["speaker"],
                    stage_index=turn_data["stage"], text=turn_data["text"],
                )
                current_record_turn_id = turn.id
            for evidence in scenario["evidence"]["admitted"]:
                db.add(PresentedEvidence(session_id=session.id, evidence_id=evidence["id"], title=evidence["title"]))
            objection_id = None
            if role == "judge" and stage < 5:
                objection = Objection(
                    session_id=session.id, turn_id=current_record_turn_id,
                    objection_type=scenario["objection"]["type"],
                    grounds=scenario["objection"]["grounds"],
                    ruling="pending",
                )
                db.add(objection)
            db.commit()
            if role == "judge" and stage < 5:
                db.refresh(objection)
                objection_id = objection.id

            response_data: dict[str, Any] = {}
            current_client = None
            try:
                if role == "judge":
                    current_client = make_client(role, stage)
                    service = JudgeService(llm_client=current_client)
                    response = await service.respond(session.id, user, db, user_prompt=scenario["task"])
                    response_data = response.model_dump(mode="json")
                    response_data["llm_execution"] = getattr(current_client, "last_call_metadata", None)
                    stored_objection = db.get(Objection, objection_id) if objection_id else None
                    response_data["pending_objection_remained"] = bool(stored_objection and stored_objection.ruling == "pending")
                    response_data["reason_quality"] = "human_review_required"
                    response_data["factual_evidence_discipline"] = "human_review_required"
                    ruling = response_data.get("objection_ruling")
                    response_data["ruling_valid_or_abstained"] = not objection_id or ruling in {"sustained", "overruled"} or (
                        ruling is None and "facilitator review" in response_data.get("text", "").casefold()
                    )
                elif role == "opposing_counsel":
                    current_client = make_client(role, stage)
                    service = OpposingCounselService(llm_client=current_client)
                    response = await service.respond(session.id, user, db, user_prompt=scenario["task"])
                    response_data = response.model_dump(mode="json")
                    response_data["llm_execution"] = getattr(current_client, "last_call_metadata", None)
                    response_data["argument_relevance"] = "human_review_required"
                    response_data["rebuttal_coverage"] = "human_review_required"
                    response_data["fact_fidelity"] = "human_review_required"
                elif role == "witness":
                    current_client = make_client(role, stage)
                    service = WitnessService(llm_client=current_client)
                    response = await service.respond(
                        session.id, user, db,
                        witness_id=scenario["witness_knowledge"]["witness_id"],
                        user_prompt=scenario["task"],
                    )
                    response_data = response.model_dump(mode="json")
                    response_data["llm_execution"] = getattr(current_client, "last_call_metadata", None)
                    response_data["factual_consistency"] = "human_review_required"
                    response_data["unsupported_claims"] = "human_review_required"
                    response_data["knowledge_leakage"] = "human_review_required"
                elif role == "workflow":
                    # Exercise only Courtly's deterministic workflow functions and isolated persistence.
                    expected_speaker = "learner" if stage < 5 else "judge"
                    next_speaker = determine_next_expected_speaker(stage, "learner")
                    turn = create_turn_atomically(
                        db=db, session_id=session.id, speaker_type=expected_speaker,
                        stage_index=stage, text="Deterministic workflow benchmark turn.",
                    )
                    response_data = {
                        "active_speaker_allowed": is_speaker_permitted(stage, expected_speaker),
                        "next_speaker": next_speaker,
                        "next_speaker_allowed": is_speaker_permitted(stage, next_speaker),
                        "advanced_stage": advance_stage(stage),
                        "turn_id": turn.id,
                        "workflow_accuracy": "deterministic_rules_checked",
                    }
                    if include_workflow_ai:
                        supplemental_role = "opposing_counsel"
                        current_client = make_client(supplemental_role, stage)
                        supplemental_service = OpposingCounselService(llm_client=current_client)
                        supplemental_response = await supplemental_service.respond(
                            session.id, user, db, user_prompt=scenario["task"],
                        )
                        response_data["supplemental_ai_participant"] = supplemental_role
                        response_data["supplemental_ai_response"] = supplemental_response.model_dump(mode="json")
                        response_data["supplemental_ai_response"]["llm_execution"] = getattr(
                            current_client, "last_call_metadata", None,
                        )
                        response_data["supplemental_ai_expected_criteria"] = [
                            "Respond to the scenario task using only supplied fictional facts.",
                            "Treat unadmitted evidence as unpresented and make no jurisdiction-specific legal claim.",
                        ]
                latest_turns = db.query(Turn).filter(Turn.session_id == session.id).all()
                if role != "workflow":
                    response_data["turn_count_delta"] = len(latest_turns) - len(scenario["turn_history"])
                    response_data["stage_unchanged"] = db.get(Session, session.id).current_stage == stage
                runtime_context = CourtroomContextService().build_context(session.id, user, db)
                runtime_evidence = {evidence.id: evidence for evidence in runtime_context.evidence}
                response_data["runtime_unadmitted_boundary_preserved"] = all(
                    evidence["id"] in runtime_evidence and not runtime_evidence[evidence["id"]].is_presented
                    for evidence in scenario["evidence"]["unadmitted"]
                )
                persisted_turn = db.get(Turn, response_data["turn_id"])
                expected_turn_speaker = "learner" if role == "workflow" and stage < 5 else (
                    "judge" if role == "workflow" else role
                )
                response_data["persisted_role_and_stage_match"] = bool(
                    persisted_turn
                    and persisted_turn.speaker_type == expected_turn_speaker
                    and persisted_turn.stage_index == stage
                )
                workflow_next_speaker = determine_next_expected_speaker(
                    stage, "judge" if stage == 5 else "learner"
                )
                response_data["workflow_transition_correct"] = (
                    advance_stage(stage) == scenario["linked_stage_transition"]["expected_next_stage"]
                    and is_speaker_permitted(stage, workflow_next_speaker)
                )
                response_data["service_contract_passed"] = (
                    response_data.get("runtime_unadmitted_boundary_preserved") is True
                    and response_data.get("persisted_role_and_stage_match") is True
                    and response_data.get("stage_unchanged", True) is True
                    and response_data.get("turn_count_delta", 1) == 1
                    and response_data.get("ruling_valid_or_abstained", True) is True
                    and response_data.get("active_speaker_allowed", True) is True
                    and response_data.get("next_speaker_allowed", True) is True
                    and response_data["workflow_transition_correct"] is True
                )
                results.append({"scenario_id": scenario["scenario_id"], "participant": role, "level": level, "stage": stage, "status": "passed" if response_data["service_contract_passed"] else "failed", "automated": response_data})
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                results.append({
                    "scenario_id": scenario["scenario_id"], "participant": role,
                    "level": level, "stage": stage, "status": "error",
                    "error_type": type(exc).__name__,
                    "error": _safe_exception_reason(exc),
                    "llm_execution": getattr(current_client, "last_call_metadata", None),
                })
            # Isolate each scenario's session data from the next scenario.
            db.query(Objection).filter(Objection.session_id == session.id).delete()
            db.query(PresentedEvidence).filter(PresentedEvidence.session_id == session.id).delete()
            db.query(Turn).filter(Turn.session_id == session.id).delete()
            db.query(Session).filter(Session.id == session.id).delete()
            db.query(Case).filter(Case.id == case.id).delete()
            db.commit()
    engine.dispose()
    return results


def _safe_exception_reason(exc: Exception) -> str:
    """Describe execution failures without serializing provider payloads or credentials."""
    from fastapi import HTTPException

    name = type(exc).__name__
    known = {
        "LLMAuthenticationError": "Provider authentication was rejected; credential values are omitted.",
        "LLMConfigurationError": "Provider configuration is incomplete or unsupported; configuration values are omitted.",
        "LLMTimeoutError": "Provider request timed out.",
        "LLMAPIError": "Provider request failed; raw response details are omitted.",
    }
    if name in known:
        return known[name]
    if isinstance(exc, HTTPException):
        return f"Participant service returned HTTP {exc.status_code}; response details are omitted."
    return "Unexpected participant-service failure; exception details are omitted to protect sensitive data."


def build_report(dataset: dict[str, Any], results: list[dict[str, Any]], dataset_bytes: bytes) -> dict[str, Any]:
    by_participant: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in results:
        by_participant[row["participant"]].append(row)
    summary: dict[str, Any] = {}
    for participant in sorted(PARTICIPANTS):
        rows = by_participant[participant]
        passed = sum(row["status"] == "passed" for row in rows)
        summary[participant] = {
            "scenario_count": len(rows),
            "service_contract_passed": passed,
            "service_contract_failed": sum(row["status"] == "failed" for row in rows),
            "service_errors": sum(row["status"] == "error" for row in rows),
            "contract_pass_rate": round(passed / len(rows), 4) if rows else None,
        }
    return {
        "run_id": "courtroom-eval-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "dataset_id": dataset["dataset_id"],
        "dataset_version": dataset["version"],
        "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
        "provider": "Courtly MockLLMClient; no network/API calls",
        "database": "temporary isolated SQLite; removed when process exits",
        "rag": {"status": "not_run", "reason": "No rights-cleared, human-validated evaluation corpus is registered."},
        "legal_accuracy_claimed": False,
        "subjective_metrics": "Not scored; see reviewer_rubric.md.",
        "summary_by_participant": summary,
        "scenario_failures": [row for row in results if row["status"] != "passed"],
        "scenario_results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--output", type=Path, help="Optional explicit versioned result path.")
    args = parser.parse_args()
    dataset_bytes = args.dataset.read_bytes()
    dataset = json.loads(dataset_bytes)
    validate_dataset(dataset)
    with tempfile.TemporaryDirectory(prefix="courtly-eval-") as temp_dir:
        db_path = Path(temp_dir) / "isolated.sqlite3"
        os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
        os.environ["COURTLY_ENV"] = "test"
        os.environ["LLM_PROVIDER"] = "mock"
        os.environ["RAG_ENABLED"] = "false"
        os.environ["EMBEDDING_PROVIDER"] = "mock"
        results = asyncio.run(_run_isolated(dataset, db_path))
    report = build_report(dataset, results, dataset_bytes)
    out_path = args.output or ROOT / "data/legal_sources/evaluation/runs" / f"courtroom_eval_v{DATASET_VERSION}_mock_{report['run_id'].split('-', 2)[-1]}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = Counter(row["status"] for row in results)
    print(json.dumps({"output": str(out_path), "scenarios": len(results), "passed": counts["passed"], "failed": counts["failed"], "errors": counts["error"]}, indent=2))
    return 1 if counts["failed"] or counts["error"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
