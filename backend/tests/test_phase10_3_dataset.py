import copy
import json
from pathlib import Path

import pytest

from scripts.evaluate_courtroom import build_report, validate_dataset

ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = ROOT / "data/legal_sources/evaluation/courtroom_simulation_v1.json"


@pytest.fixture
def dataset():
    if not DATASET_PATH.is_file():
        pytest.skip("Optional Phase 10.3 benchmark source is not included in source control")
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))


def test_versioned_dataset_covers_all_levels_and_stages(dataset):
    validate_dataset(dataset)
    assert dataset["scenario_count"] == 30
    assert len(dataset["scenarios"]) == 30
    assert {(row["level"], row["stage"]["index"]) for row in dataset["scenarios"]} == {
        (level, stage) for level in range(1, 6) for stage in range(6)
    }
    assert all(row["jurisdiction_classification"] == "neutral_simulation" for row in dataset["scenarios"])
    assert all(row["human_review_status"] == "NOT_REVIEWED" for row in dataset["scenarios"])
    objection_types = {
        row["objection"]["type"] for row in dataset["scenarios"] if "objection" in row
    }
    assert objection_types == {
        "hearsay", "leading", "relevance", "speculation",
        "lack_of_foundation", "argumentative", "other",
    }


def test_dataset_rejects_duplicate_ids_and_bad_evidence_boundary(dataset):
    duplicate = copy.deepcopy(dataset)
    duplicate["scenarios"][1]["scenario_id"] = duplicate["scenarios"][0]["scenario_id"]
    with pytest.raises(ValueError, match="duplicate scenario_id"):
        validate_dataset(duplicate)

    evidence_mismatch = copy.deepcopy(dataset)
    evidence_mismatch["scenarios"][0]["evidence"]["unadmitted"][0]["admitted"] = True
    with pytest.raises(ValueError, match="unadmitted evidence flag mismatch"):
        validate_dataset(evidence_mismatch)


def test_benchmark_report_separates_contract_metrics_from_human_judgment(dataset):
    sample = [{
        "scenario_id": "sample", "participant": "judge", "level": 1, "stage": 0,
        "status": "passed", "automated": {"service_contract_passed": True},
    }]
    report = build_report(dataset, sample, DATASET_PATH.read_bytes())
    assert report["legal_accuracy_claimed"] is False
    assert report["subjective_metrics"] == "Not scored; see reviewer_rubric.md."
    assert report["rag"]["status"] == "not_run"
    assert report["summary_by_participant"]["judge"]["contract_pass_rate"] == 1.0
    assert report["summary_by_participant"]["opposing_counsel"]["contract_pass_rate"] is None
