import json

import pytest

from scripts.validate_legal_evaluation import validate


def test_empty_gated_dataset_is_structurally_valid(tmp_path):
    dataset = tmp_path / "empty.jsonl"
    dataset.write_text("", encoding="utf-8")
    assert validate(dataset) == 0


def test_valid_draft_record_with_traceability(tmp_path):
    dataset = tmp_path / "draft.jsonl"
    row = {
        "question_id": "draft-001",
        "question": "Draft question",
        "jurisdiction": "Pakistan",
        "legal_topic": "example",
        "expected_answer_criteria": "Draft criteria only",
        "expected_authoritative_source": "official source URL",
        "source_reference": "section/page locator",
        "as_of_date": "2026-12-06",
        "difficulty": "easy",
        "expected_abstention": True,
        "reviewer_status": "DRAFT",
        "reviewer_notes": "Not legally reviewed",
    }
    dataset.write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert validate(dataset) == 1


def test_duplicate_ids_rejected(tmp_path):
    dataset = tmp_path / "duplicate.jsonl"
    row = {
        "question_id": "same", "question": "Q", "jurisdiction": "Pakistan",
        "legal_topic": "topic", "expected_answer_criteria": "criteria",
        "expected_authoritative_source": "URL", "source_reference": "section",
        "as_of_date": "2026-12-06", "difficulty": "easy",
        "expected_abstention": False, "reviewer_status": "DRAFT", "reviewer_notes": "draft",
    }
    dataset.write_text(json.dumps(row) + "\n" + json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate question_id"):
        validate(dataset)


def test_approved_requires_reviewer_identity(tmp_path):
    dataset = tmp_path / "unreviewed.jsonl"
    row = {
        "question_id": "approved-001", "question": "Q", "jurisdiction": "Pakistan",
        "legal_topic": "topic", "expected_answer_criteria": "criteria",
        "expected_authoritative_source": "URL", "source_reference": "section",
        "as_of_date": "2026-12-06", "difficulty": "easy",
        "expected_abstention": False, "reviewer_status": "APPROVED", "reviewer_notes": "reviewed",
    }
    dataset.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="reviewer_identity"):
        validate(dataset)
