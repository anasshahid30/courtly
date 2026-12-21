import asyncio
import csv
import json
import sys
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.core.llm.base import LLMMessage, LLMResponse, LLMUsage
from scripts import evaluate_courtroom_real
from scripts.evaluate_courtroom_real import (
    RecordingLLMClient,
    _blocked_result,
    _real_provider_blocker,
    _recording_client_factory,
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


@pytest.mark.parametrize("provider", ["openai", "openai_compatible", "openai-compatible"])
def test_live_preflight_requires_key_and_explicit_cost_authorization(provider):
    missing_key = Settings(LLM_PROVIDER=provider, LLM_API_KEY=None)
    assert "credential is unavailable" in _real_provider_blocker(missing_key, allow_live_costs=True)

    configured = Settings(LLM_PROVIDER=provider, LLM_API_KEY="test-secret-value")
    assert "explicit --allow-live-costs" in _real_provider_blocker(configured, allow_live_costs=False)
    assert _real_provider_blocker(configured, allow_live_costs=True) is None


def test_remote_factory_requires_cost_authorization():
    settings = Settings(LLM_PROVIDER="openai", LLM_API_KEY="test-secret-value")

    async def create_factory():
        async with _recording_client_factory(settings, allow_live_costs=False):
            pytest.fail("Remote client factory must not start without cost authorization")

    with pytest.raises(ValueError, match="explicit --allow-live-costs"):
        asyncio.run(create_factory())


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "127.0.0.2", "[::1]"])
def test_ollama_preflight_exempts_loopback_without_paid_cost_authorization(host):
    settings = Settings(LLM_PROVIDER="ollama", LLM_BASE_URL=f"http://{host}:11434/v1")
    assert _real_provider_blocker(settings, allow_live_costs=False) is None


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost.example.test:11434/v1",
        "http://127.0.0.1.example.test:11434/v1",
        "http://localhost@remote.example.test/v1",
        "http://user@localhost:11434/v1",
        "http://192.0.2.10/v1",
        "http://[2001:db8::1]/v1",
        "http://[::1%25eth0]/v1",
        "http://0.0.0.0/v1",
        "http://localhost:65536/v1",
        "http://localhost:bad/v1",
        "http://[::1/v1",
        "file://localhost/v1",
        "http://localhost/v1?location=remote.example.test",
        "http://localhost/v1#fragment",
        r"http://localhost\@remote.example.test/v1",
    ],
)
def test_ollama_preflight_rejects_unsafe_or_malformed_endpoints_even_with_cost_opt_in(url):
    settings = Settings(LLM_PROVIDER="ollama", LLM_BASE_URL=url)
    for allow_live_costs in (False, True):
        reason = _real_provider_blocker(settings, allow_live_costs=allow_live_costs)
        assert reason and "loopback" in reason


def test_ollama_factory_pins_localhost_and_disables_proxies_and_redirects(monkeypatch):
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_BASE_URL="http://LOCALHOST:11434/v1",
        LLM_MODEL="qwen2.5:3b",
        LLM_API_KEY=None,
    )
    real_client = httpx.AsyncClient

    def handle(request):
        assert str(request.url) == "http://127.0.0.1:11434/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer ollama"
        assert json.loads(request.content)["model"] == "qwen2.5:3b"
        return httpx.Response(200, json={
            "model": "qwen2.5:3b",
            "choices": [{"message": {"content": "fixture response"}}],
        })

    def make_client(**options):
        assert options == {"trust_env": False, "follow_redirects": False}
        return real_client(transport=httpx.MockTransport(handle), **options)

    monkeypatch.setattr(httpx, "AsyncClient", make_client)

    async def complete():
        async with _recording_client_factory(settings, allow_live_costs=False) as factory:
            return await factory().complete([LLMMessage(role="user", content="fixture")])

    response = asyncio.run(complete())
    assert response.is_mock is False
    assert response.text == "fixture response"


def test_runner_names_missing_inputs_before_loading_provider_settings(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["evaluate_courtroom_real.py"])
    monkeypatch.setattr(evaluate_courtroom_real, "ROOT", tmp_path)
    relative_dataset = "data/legal_sources/evaluation/courtroom_simulation_v1.json"
    monkeypatch.setattr(evaluate_courtroom_real, "DATASET", tmp_path / relative_dataset)

    def unexpected_provider_settings():
        pytest.fail("Missing inputs should block startup before provider configuration is loaded")

    monkeypatch.setattr(evaluate_courtroom_real, "_configured_settings", unexpected_provider_settings)
    with pytest.raises(SystemExit) as error:
        evaluate_courtroom_real.main()

    assert error.value.code == 2
    message = capsys.readouterr().err
    normalized_message = message.replace("\\", "/")
    assert "Missing original benchmark inputs" in message
    assert "backend/scripts/evaluate_courtroom.py" in normalized_message
    assert relative_dataset in normalized_message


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
    assert [row["actual_model_response"].replace("\r\n", "\n") for row in review_rows] == [
        row["actual_model_output"].replace("\r\n", "\n") for row in rows
    ]
    assert all(row["human_review_status"] == "NOT_REVIEWED" for row in rows)
    assert all(not row["human_review_status"] for row in review_rows)
    assert len(score_fields) == 6
    assert all(not row[field] for row in review_rows for field in score_fields)
    assert all("raw_response" not in row["llm_execution"] for row in rows)
    assert result["api_key_value_recorded"] is False
