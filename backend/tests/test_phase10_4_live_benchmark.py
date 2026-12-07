import asyncio
import csv
import json
from pathlib import Path

from app.core.config import Settings
from app.core.llm.base import LLMResponse, LLMUsage
from scripts.evaluate_courtroom_real import (
    RecordingLLMClient,
    _blocked_result,
    _real_provider_blocker,
)

RUN_ARTIFACT = (
    Path(__file__).resolve().parents[2]
    / "data/legal_sources/evaluation/runs/courtly_phase10_4_ollama_qwen2_5_3b.json"
)


def test_live_preflight_blocks_mock_and_does_not_fallback_or_call_provider():
    api_key = "test-secret-value"
    settings = Settings(LLM_PROVIDER="mock", LLM_MODEL="gpt-4o-mini", LLM_API_KEY=api_key)
    reason = _real_provider_blocker(settings, allow_live_costs=True)
    assert reason and "no real-model request was made" in reason

    dataset = {
        "dataset_id": "test-courtroom-dataset",
        "version": "1.0.0",
        "scenarios": [
            {"scenario_id": "case-1", "participant": "judge", "stage": {"index": 1}, "level": 1},
            {"scenario_id": "case-2", "participant": "workflow", "stage": {"index": 2}, "level": 1},
        ],
    }
    result = _blocked_result(dataset, settings, reason)
    assert result["status"] == "BENCHMARK_PARTIAL — LIVE_MODEL_BLOCKED"
    assert result["real_model_tested"] is False
    assert result["scenarios_requested"] == len(dataset["scenarios"])
    assert result["scenarios_executed"] == 0
    assert result["scenarios_not_executed"] == len(dataset["scenarios"])
    rows = result["scenario_results"]
    assert [row["scenario_id"] for row in rows] == ["case-1", "case-2"]
    assert [row["evaluated_ai_participant"] for row in rows] == ["judge", "opposing_counsel"]
    assert all(row["status"] == "not_executed" and row["actual_model_output"] is None for row in rows)
    assert result["api_key_configured"] is True
    assert result["api_key_value_recorded"] is False
    assert api_key not in json.dumps(result)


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


def test_saved_review_matches_the_run_and_has_no_fabricated_scores():
    result = json.loads(RUN_ARTIFACT.read_text(encoding="utf-8"))
    rows = result["scenario_results"]
    review_path = RUN_ARTIFACT.with_name(f"{RUN_ARTIFACT.stem}_review.csv")
    with review_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        score_fields = [name for name in reader.fieldnames or () if "_1_to_5" in name]
        review_rows = list(reader)

    assert len(rows) == len(review_rows) == result["scenarios_requested"] == 30
    assert len({row["scenario_id"] for row in rows}) == len(rows)
    assert [row["scenario_id"] for row in review_rows] == [row["scenario_id"] for row in rows]
    assert [row["actual_model_response"] for row in review_rows] == [row["actual_model_output"] for row in rows]
    assert all(row["human_review_status"] == "NOT_REVIEWED" for row in rows)
    assert all(not row["human_review_status"] for row in review_rows)
    assert len(score_fields) == 6
    assert all(not row[field] for row in review_rows for field in score_fields)
    assert all("raw_response" not in row["llm_execution"] for row in rows)
    assert result["api_key_value_recorded"] is False
