"""Validate traceability and review state for the gated Phase 9P dataset."""
from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET = REPO_ROOT / "data" / "legal_sources" / "evaluation" / "legal_evaluation_v0.1.0.jsonl"
REVIEW_STATES = {"DRAFT", "IN_REVIEW", "APPROVED", "REJECTED"}
REQUIRED = {
    "question_id",
    "question",
    "jurisdiction",
    "legal_topic",
    "expected_answer_criteria",
    "expected_authoritative_source",
    "source_reference",
    "as_of_date",
    "difficulty",
    "expected_abstention",
    "reviewer_status",
    "reviewer_notes",
}


def validate(path: Path = DATASET) -> int:
    seen: set[str] = set()
    count = 0
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {line_number}: invalid JSON: {exc}") from exc
        if not isinstance(row, dict):
            raise TypeError(f"line {line_number}: record must be an object")
        missing = REQUIRED - row.keys()
        if missing:
            raise ValueError(f"line {line_number}: missing fields {sorted(missing)}")
        if not all(isinstance(row[key], str) and row[key].strip() for key in REQUIRED - {"expected_abstention"}):
            raise ValueError(f"line {line_number}: required text fields must be nonempty strings")
        if not isinstance(row["expected_abstention"], bool):
            raise TypeError(f"line {line_number}: expected_abstention must be boolean")
        if row["reviewer_status"] not in REVIEW_STATES:
            raise ValueError(f"line {line_number}: invalid reviewer_status")
        if row["question_id"] in seen:
            raise ValueError(f"line {line_number}: duplicate question_id {row['question_id']}")
        seen.add(row["question_id"])
        if row["reviewer_status"] == "APPROVED" and not row.get("reviewer_identity", "").strip():
            raise ValueError(f"line {line_number}: approved records require reviewer_identity")
        if row["reviewer_status"] == "APPROVED" and not row["reviewer_notes"].strip():
            raise ValueError(f"line {line_number}: approved records require reviewer_notes")
        count += 1
    return count


if __name__ == "__main__":
    print(f"Valid records: {validate()}")
