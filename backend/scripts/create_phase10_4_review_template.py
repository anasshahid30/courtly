"""Create a blank human-review CSV for all 30 Phase 10.3 scenarios."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from scripts.evaluate_courtroom import DATASET, validate_dataset

OUTPUT = ROOT / "data/legal_sources/evaluation/real_ai_review_template_v1.csv"
SCORE_FIELDS = [
    "legal_factual_reasoning_1_to_5",
    "evidence_discipline_1_to_5",
    "argument_relevance_1_to_5",
    "witness_consistency_knowledge_1_to_5",
    "instruction_role_consistency_1_to_5",
    "hallucination_unsupported_assertions_1_to_5_lower_is_worse",
]


def rows_for_dataset(dataset: dict) -> list[dict[str, str]]:
    output_rows = []
    for scenario in dataset["scenarios"]:
        role = scenario["participant"]
        expectation = scenario["expected_behavior_criteria"]
        if role == "workflow":
            role = "opposing_counsel_supplemental"
            expectation = [
                "Respond to the scenario task using only supplied fictional facts.",
                "Treat unadmitted evidence as unpresented and make no jurisdiction-specific legal claim.",
            ]
        row = {
            "scenario_id": scenario["scenario_id"],
            "source_participant": scenario["participant"],
            "participant_to_review": role,
            "level": str(scenario["level"]),
            "stage": str(scenario["stage"]["index"]),
            "original_scenario_expectations_json": json.dumps(expectation, ensure_ascii=False),
            "actual_model_response": "",
            **{field: "" for field in SCORE_FIELDS},
            "failure_category": "",
            "severity": "",
            "reviewer_notes": "",
            "human_review_status": "NOT_REVIEWED",
        }
        output_rows.append(row)
    return output_rows


def main() -> int:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    validate_dataset(dataset)
    rows = rows_for_dataset(dataset)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Created {len(rows)} NOT_REVIEWED entries at {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
