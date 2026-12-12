import asyncio
import csv
import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.llm.base import LLMResponse, LLMUsage
from scripts.create_phase10_4_review_template import SCORE_FIELDS, rows_for_dataset
from scripts.evaluate_courtroom import DATASET, validate_dataset
from scripts.evaluate_courtroom_real import (
    RecordingLLMClient,
    _blocked_result,
    _real_provider_blocker,
)


def test_live_preflight_blocks_mock_and_does_not_fallback_or_call_provider():
    settings = Settings(LLM_PROVIDER="mock", LLM_MODEL="gpt-4o-mini", LLM_API_KEY=None)
    reason = _real_provider_blocker(settings, allow_live_costs=True)
    assert reason and "no real-model request was made" in reason

    if not DATASET.is_file():
        pytest.skip("Optional Phase 10.3 benchmark source is not included in source control")
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    validate_dataset(dataset)
    result = _blocked_result(dataset, settings, reason)
    assert result["real_model_tested"] is False
    assert result["scenarios_requested"] == 30
    assert result["scenarios_executed"] == 0
    assert all(row["status"] == "not_executed" for row in result["scenario_results"])
    assert all(row["actual_model_output"] is None for row in result["scenario_results"])
    assert result["api_key_value_recorded"] is False


def test_live_preflight_requires_key_and_explicit_cost_authorization():
    missing_key = Settings(LLM_PROVIDER="openai", LLM_API_KEY=None)
    assert "credential is unavailable" in _real_provider_blocker(missing_key, allow_live_costs=True)

    configured = Settings(LLM_PROVIDER="openai", LLM_API_KEY="test-secret-value")
    assert "explicit --allow-live-costs" in _real_provider_blocker(configured, allow_live_costs=False)
    assert _real_provider_blocker(configured, allow_live_costs=True) is None


def test_live_recorder_keeps_latency_and_usage_but_not_raw_payload():
    class FakeClient:
        async def complete(self, *args, **kwargs):
            return LLMResponse(
                text="fictional response",
                model="fake-live-model",
                usage=LLMUsage(prompt_tokens=9, completion_tokens=4, total_tokens=13),
                raw_response={"api_key": "never-record-this"},
            )

    recorder = RecordingLLMClient(FakeClient())
    response = asyncio.run(recorder.complete([]))
    assert response.text == "fictional response"
    assert recorder.last_call_metadata["outcome"] == "completed"
    assert recorder.last_call_metadata["model"] == "fake-live-model"
    assert recorder.last_call_metadata["tokens"]["total_tokens"] == 13
    assert recorder.last_call_metadata["latency_ms"] >= 0
    assert "raw_response" not in recorder.last_call_metadata
    assert "api_key" not in json.dumps(recorder.last_call_metadata).casefold()


def test_review_template_has_all_scenarios_and_no_fabricated_scores():
    if not DATASET.is_file():
        pytest.skip("Optional Phase 10.3 benchmark source is not included in source control")
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    rows = rows_for_dataset(dataset)
    assert len(rows) == 30
    assert len({row["scenario_id"] for row in rows}) == 30
    assert all(row["human_review_status"] == "NOT_REVIEWED" for row in rows)
    assert all(not row["actual_model_response"] for row in rows)
    assert all(not row[field] for row in rows for field in SCORE_FIELDS)

    path = Path(__file__).resolve().parents[2] / "data/legal_sources/evaluation/real_ai_review_template_v1.csv"
    if not path.is_file():
        pytest.skip("Optional generated Phase 10.4 review template is not included in source control")
    with path.open(newline="", encoding="utf-8") as file:
        saved = list(csv.DictReader(file))
    assert [row["scenario_id"] for row in saved] == [row["scenario_id"] for row in rows]
    assert all(row["human_review_status"] == "NOT_REVIEWED" for row in saved)


def test_blocked_run_artifact_records_no_model_outputs_or_credentials():
    runs = Path(__file__).resolve().parents[2] / "data/legal_sources/evaluation/runs"
    artifacts = sorted(runs.glob("courtroom_eval_v1.0.0_real_*.json"))
    if not artifacts:
        pytest.skip("Optional local Phase 10.4 run artifact is not included in source control")
    result = json.loads(artifacts[-1].read_text(encoding="utf-8"))
    assert result["status"] == "BENCHMARK_PARTIAL — LIVE_MODEL_BLOCKED"
    assert result["scenarios_requested"] == 30
    assert result["scenarios_executed"] == 0
    assert result["scenarios_not_executed"] == 30
    assert all(row["actual_model_output"] is None for row in result["scenario_results"])
    assert "replace-with" not in json.dumps(result).casefold()
    assert result["api_key_value_recorded"] is False
