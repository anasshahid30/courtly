"""Bounded real-model benchmark for the opt-in hybrid behavior evaluator."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.core.config import settings
from app.core.evaluation import _build_student_evidence_catalog
from app.core.hybrid_evaluation import HybridBehaviourEvaluator
from app.core.llm.factory import get_llm_client
from app.core.scoring import calculate_provisional_score

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "hybrid_evaluator_scenarios.json"


def build_context(scenario: dict[str, Any], case_data: dict[str, Any]) -> tuple[Any, dict[str, str]]:
    turns: list[SimpleNamespace] = []
    sequence = 1
    for text in scenario.get("opponent_turns", []):
        turns.append(SimpleNamespace(
            speaker_type="opposing_counsel", sequence_no=sequence,
            stage_index=scenario.get("hearing_stage", 5), text=text,
        ))
        sequence += 1
    for text in scenario.get("student_turns", []):
        turns.append(SimpleNamespace(
            speaker_type="learner", sequence_no=sequence,
            stage_index=scenario.get("hearing_stage", 5), text=text,
        ))
        sequence += 1
    evidence_bundle = [
        SimpleNamespace(
            **item,
            is_presented=any(
                text.casefold().find(item["title"].casefold()) >= 0
                for text in scenario.get("student_turns", [])
            ),
        )
        for item in case_data["evidence_bundle"]
    ]
    context = SimpleNamespace(
        case=SimpleNamespace(
            title=case_data["title"],
            legal_issues=case_data["legal_issues"],
            agreed_facts=case_data["agreed_facts"],
            disputed_facts=case_data["disputed_facts"],
            party_positions=case_data["party_positions"],
            requested_remedies=case_data["requested_remedies"],
            evidence_bundle=evidence_bundle,
            witnesses=[SimpleNamespace(**item) for item in case_data["witnesses"]],
        ),
        session=SimpleNamespace(
            student_role="Claimant Counsel",
            current_stage_name=f"Stage {scenario.get('hearing_stage', 5) + 1}",
        ),
        transcript=turns,
        presented_evidence=[item for item in evidence_bundle if item.is_presented],
    )
    evidence = _build_student_evidence_catalog(list(scenario.get("student_turns", [])))
    return context, evidence


async def run(ids: list[str]) -> dict[str, Any]:
    if settings.LLM_PROVIDER.casefold() != "ollama":
        raise RuntimeError("This benchmark requires the already configured local Ollama provider.")
    client = get_llm_client(settings, agent="evaluator")
    if getattr(client, "model", None) != "qwen2.5:3b":
        raise RuntimeError("Refusing to load a different or separately configured model for this benchmark.")

    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scenarios = {item["id"]: item for item in payload["scenarios"]}
    rows = []
    for scenario_id in ids:
        scenario = scenarios[scenario_id]
        context, evidence = build_context(scenario, payload["case"])
        evaluator = HybridBehaviourEvaluator(client)
        started = time.perf_counter()
        assessments = await evaluator.evaluate(context, evidence)
        total = time.perf_counter() - started
        coverage = sum(item["assessment_status"] == "assessed" for item in assessments)
        scores = {item["criterion_code"]: item["score"] for item in assessments if item["score"] is not None}
        behaviour_counts: dict[str, int] = {}
        for item in assessments:
            for behaviour in (item.get("behaviour_breakdown") or {}).get("behaviours", []):
                state = behaviour.get("status", "unknown")
                behaviour_counts[state] = behaviour_counts.get(state, 0) + 1
        rows.append({
            "scenario_id": scenario_id,
            "scenario_source": scenario.get("source"),
            "model": getattr(client, "model", "unknown"),
            "criteria_assessed": coverage,
            "criterion_scores": scores,
            "criterion_states": {item["criterion_code"]: item["assessment_status"] for item in assessments},
            "provisional_weighted_score": calculate_provisional_score(assessments),
            "requests": evaluator.request_count,
            "generation_seconds": round(evaluator.model_generation_seconds, 2),
            "validation_seconds": round(evaluator.validation_seconds, 3),
            "total_seconds": round(total, 2),
            "criterion_evidence": {
                item["criterion_code"]: item["evidence_quote"]
                for item in assessments if item.get("evidence_quote")
            },
            "behaviour_status_counts": behaviour_counts,
        })
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    return {"model": getattr(client, "model", "unknown"), "runs": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scenarios",
        nargs="+",
        default=["weak_unsupported_claims", "average", "strong_completed", "reported_session_63_early", "strong_completed"],
        help="Frozen fixture IDs; defaults include the historical case and a repeated strong run.",
    )
    args = parser.parse_args()
    asyncio.run(run(args.scenarios))


if __name__ == "__main__":
    main()
