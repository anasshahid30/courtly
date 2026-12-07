import asyncio
import csv
import hashlib
import io
import json
from collections import Counter

import pytest
from pydantic import ValidationError

from app.core.llm.base import LLMResponse, LLMUsage
from app.core.llm.exceptions import LLMTimeoutError
from app.core.orchestration.rules import STAGE_NAMES as COURTLY_STAGES
from app.core.orchestration.rules import is_speaker_permitted
from app.core.rag.config import rag_settings
from scripts.build_courtroom_benchmark_v2 import build_dataset
from scripts.courtroom_benchmark_v2 import (
    DATASET_ID,
    DATASET_PATH,
    DATASET_VERSION,
    REVIEW_PATH,
    REVIEW_SCORE_FIELDS,
    STAGE_NAMES,
    BenchmarkDataset,
    blank_review_csv,
    dataset_bytes,
    dataset_sha256,
)
from scripts.evaluate_courtroom_benchmark_v2 import build_report, evaluate_scenario, main


@pytest.fixture(scope="module")
def dataset():
    return build_dataset()


def test_committed_dataset_covers_every_stage_and_level_with_complete_independent_inputs(dataset):
    assert dataset.dataset_id == DATASET_ID
    assert dataset.version == DATASET_VERSION
    assert len(dataset.scenarios) == 30
    assert len({scenario.scenario_id for scenario in dataset.scenarios}) == 30
    assert all(scenario.scenario_id.startswith("CTY-V2-") for scenario in dataset.scenarios)
    assert {(scenario.level, scenario.stage_index) for scenario in dataset.scenarios} == {
        (level, stage) for level in range(1, 6) for stage in range(6)
    }
    assert STAGE_NAMES == tuple(COURTLY_STAGES[index] for index in range(6))
    assert Counter(scenario.participant for scenario in dataset.scenarios) == {
        "judge": 10, "opposing_counsel": 10, "witness": 10,
    }
    assert len({scenario.inputs.user_prompt for scenario in dataset.scenarios}) == 30
    for scenario in dataset.scenarios:
        assert is_speaker_permitted(scenario.stage_index, scenario.participant)
        inputs = scenario.inputs
        assert inputs.case.jurisdiction == "neutral"
        assert len(inputs.case.parties) == len(inputs.case.witnesses) == 2
        assert inputs.case.agreed_facts and inputs.case.legal_issues and inputs.transcript
        assert inputs.user_prompt and scenario.expected_behavior
        assert len(scenario.evaluation_criteria) == len(REVIEW_SCORE_FIELDS)
        assert set(inputs.presented_evidence_ids) < {item.id for item in inputs.case.documents}
        if scenario.participant == "witness":
            assert inputs.witness_id == f"witness-{scenario.stage_index - 1}"
        else:
            assert inputs.witness_id is None


@pytest.mark.parametrize("fault", ["duplicate_id", "duplicate_cell", "evidence", "witness", "missing_prompt"])
def test_dataset_rejects_incomplete_or_inconsistent_fixtures(dataset, fault):
    document = dataset.model_dump(mode="json")
    rows = document["scenarios"]
    if fault == "duplicate_id":
        rows[1]["scenario_id"] = rows[0]["scenario_id"]
    elif fault == "duplicate_cell":
        rows[0]["level"] = 2
    elif fault == "evidence":
        rows[0]["inputs"]["presented_evidence_ids"] = ["unknown"]
    elif fault == "witness":
        rows[2]["inputs"]["witness_id"] = None
    else:
        del rows[0]["inputs"]["user_prompt"]

    with pytest.raises(ValidationError):
        BenchmarkDataset.model_validate(document)


def test_dataset_bytes_hash_and_blank_human_csv_are_reproducible(dataset):
    raw = dataset_bytes(dataset)
    assert raw == DATASET_PATH.read_bytes()
    assert raw == dataset_bytes(build_dataset())
    assert dataset_sha256(raw) == hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest()
    assert dataset_bytes(BenchmarkDataset.model_validate_json(raw)) == raw

    review = blank_review_csv(dataset)
    assert review == REVIEW_PATH.read_bytes()
    rows = list(csv.DictReader(io.StringIO(review.decode("utf-8"))))
    assert [row["scenario_id"] for row in rows] == [scenario.scenario_id for scenario in dataset.scenarios]
    for row, scenario in zip(rows, dataset.scenarios, strict=True):
        assert json.loads(row["evaluation_criteria_json"]) == [
            item.model_dump() for item in scenario.evaluation_criteria
        ]
        assert all(row[field] == "" for field in (*REVIEW_SCORE_FIELDS, "reviewer_notes"))


class StubClient:
    def __init__(self, text, error=None):
        self.text = text
        self.error = error

    async def complete(self, messages, temperature, max_tokens, timeout_seconds):
        if self.error:
            raise self.error
        return LLMResponse(
            text=self.text.strip(),
            model="fixture-model",
            usage=LLMUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            raw_response={"choices": [{"message": {"content": self.text}, "finish_reason": "stop"}]},
        )


@pytest.fixture
def disabled_rag(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_offline_service_fixture_preserves_raw_output_inputs_and_technical_results(dataset, disabled_rag, index):
    scenario = dataset.scenarios[index]
    wire_text = '  {"spoken_text": "Recall was limited to what I observed."}\n'
    result = asyncio.run(evaluate_scenario(scenario, StubClient(wire_text)))

    assert result["scenario"] == scenario.model_dump(mode="json")
    assert result["technical_status"] == "passed"
    assert result["participant_service"]["status"] == "returned"
    assert result["participant_service"]["error"] is None
    assert result["participant_service"]["response"]["text"] == "Recall was limited to what I observed."
    assert result["participant_service"]["response"]["stage_index"] == scenario.stage_index
    assert result["participant_service"]["response"]["turn_id"] == 2
    assert not result["participant_service"]["response"].get("rag_sources")
    assert result["participant_service"]["latency_ms"] >= 0
    assert result["schema_validation"]["service_response"]["status"] == "valid"
    assert result["schema_validation"]["model_outputs"][0]["status"] == "valid"
    call = result["model_calls"][0]
    assert call["raw_model_output"] == wire_text
    assert call["latency_ms"] >= 0
    assert call["token_usage"]["total_tokens"] == 15
    assert call["finish_reason"] == "stop"
    assert scenario.inputs.user_prompt in call["messages"][-1]["content"]
    if scenario.participant == "witness":
        assert result["participant_service"]["response"]["witness_id"] == scenario.inputs.witness_id
        assert "Tom Reed" not in call["messages"][-1]["content"]

    assert result["human_review"] == {"status": "not_reviewed", "scores": None}


def test_report_separates_provider_service_and_raw_schema_failures_from_human_review(dataset, disabled_rag):
    scenario = dataset.scenarios[0]
    timeout = asyncio.run(evaluate_scenario(scenario, StubClient("", error=LLMTimeoutError("timeout"))))
    assert timeout["model_calls"][0]["provider_error"]["type"] == "LLMTimeoutError"
    assert timeout["model_calls"][0]["raw_model_output"] is None
    assert timeout["participant_service"]["error"]["http_status"] == 504
    assert timeout["schema_validation"]["model_outputs"][0]["status"] == "not_checked"
    assert timeout["schema_validation"]["service_response"]["status"] == "not_checked"

    fallback = asyncio.run(evaluate_scenario(dataset.scenarios[1], StubClient("plain text fixture")))
    assert fallback["participant_service"]["error"] is None
    assert fallback["schema_validation"]["service_response"]["status"] == "valid"
    assert fallback["schema_validation"]["model_outputs"][0]["errors"][0]["type"] == "invalid_json"

    raw = dataset_bytes(dataset)
    report = build_report(dataset, raw, {"name": "fixture", "model_requested": "fixture-model"}, [timeout, fallback])
    assert report["dataset"] == {
        "id": DATASET_ID, "version": DATASET_VERSION, "sha256": dataset_sha256(raw),
    }
    assert report["provider"]["model_requested"] == "fixture-model"
    assert report["execution"]["scenarios_requested"] == 30
    assert report["execution"]["scenarios_recorded"] == 2
    assert report["execution"]["technical_results"] == {"failed": 2}
    assert report["execution"]["participant_service_errors"] == 1
    assert report["execution"]["provider_errors"] == 1
    assert report["execution"]["raw_schema_failures"] == 1
    assert report["execution"]["service_response_schema_failures"] == 0
    assert report["human_review"] == {"status": "not_reviewed", "scores": None}
    assert all(row["human_review"]["scores"] is None for row in report["scenario_results"])
    json.dumps(report)


def test_evaluation_fails_closed_if_rag_is_enabled(dataset, monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", True)
    with pytest.raises(RuntimeError, match="RAG_ENABLED=false"):
        asyncio.run(evaluate_scenario(dataset.scenarios[0], StubClient("never called")))


def test_model_field_validation_and_participant_validation_are_both_preserved(dataset, disabled_rag):
    invalid_fields = '{"spoken_text": "A response.", "advocate_strategy": ["invalid"]}'
    result = asyncio.run(evaluate_scenario(dataset.scenarios[1], StubClient(invalid_fields)))
    service_error = result["participant_service"]["error"]
    assert service_error["type"] == "ValidationError"
    assert service_error["schema"] == "OpposingCounselDecision"
    assert service_error["errors"][0]["loc"] == ("advocate_strategy",)
    assert result["model_calls"][0]["provider_error"] is None
    assert result["schema_validation"]["model_outputs"][0]["status"] == "invalid"
    assert result["schema_validation"]["service_response"]["status"] == "not_checked"
    assert result["human_review"]["scores"] is None


def test_cli_rejects_an_existing_report_before_starting_a_run(tmp_path, monkeypatch, capsys):
    report = tmp_path / "saved.json"
    report.write_text("existing report", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["evaluator", "--live", "--output", str(report)])

    def unexpected_run(*args):
        pytest.fail("An existing report must block startup")

    monkeypatch.setattr("scripts.evaluate_courtroom_benchmark_v2._run_local", unexpected_run)
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert "new filename" in capsys.readouterr().err
    assert report.read_text(encoding="utf-8") == "existing report"
