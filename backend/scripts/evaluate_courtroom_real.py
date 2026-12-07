"""Run Phase 10.3 scenarios against the configured real provider, fail closed.

The command never falls back to MockLLM. Local Ollama uses a direct loopback
connection. Hosted providers require a credential and --allow-live-costs.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
DATASET = ROOT / "data/legal_sources/evaluation/courtroom_simulation_v1.json"
RUNS_DIR = ROOT / "data/legal_sources/evaluation/runs"
OLLAMA_LOOPBACK_REQUIRED = (
    "Ollama provider is not configured with a loopback local URL; no request was made."
)


def _configured_settings():
    from app.core.config import Settings

    return Settings(_env_file=ROOT / "backend" / ".env")


def _ollama_loopback_url(value: str) -> str | None:
    if any(delimiter in value for delimiter in ("?", "#", "\\")):
        return None
    try:
        url = httpx.URL(value)
        if url.scheme != "http" or url.userinfo or "%" in url.host:
            return None
        if url.port is not None and not 1 <= url.port <= 65535:
            return None
        if url.host == "localhost":
            # Pin the actual destination instead of relying on name resolution.
            return str(url.copy_with(host="127.0.0.1"))
        if ip_address(url.host).is_loopback:
            return str(url)
    except (httpx.InvalidURL, ValueError):
        return None
    return None


def _real_provider_blocker(settings, allow_live_costs: bool) -> str | None:
    provider = (settings.LLM_PROVIDER or "mock").strip().casefold()
    if provider in {"mock", "test", "offline"}:
        return f"Configured provider is '{provider}'; no real-model request was made."
    if provider == "ollama":
        if _ollama_loopback_url(settings.LLM_BASE_URL) is None:
            return OLLAMA_LOOPBACK_REQUIRED
        return None
    if provider not in {"openai", "openai_compatible", "openai-compatible"}:
        return "Configured provider is unsupported for a real benchmark; no request was made."
    api_key = (settings.LLM_API_KEY or "").strip()
    if not api_key or "replace-with" in api_key.casefold():
        return "A non-placeholder provider credential is unavailable; no request was made."
    if not allow_live_costs:
        return "Live provider use may incur cost; rerun only with explicit --allow-live-costs authorization."
    return None


class RecordingLLMClient:
    """Minimal transparent proxy that records only safe usage metadata."""

    def __init__(self, inner):
        self.inner = inner
        self.last_call_metadata: dict[str, Any] | None = None

    async def complete(self, *args, **kwargs):
        started = time.perf_counter()
        try:
            response = await self.inner.complete(*args, **kwargs)
        except Exception as exc:
            self.last_call_metadata = {
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "outcome": "error",
                "error_type": type(exc).__name__,
                "raw_error_omitted": True,
            }
            raise
        usage = response.usage
        self.last_call_metadata = {
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "outcome": "completed",
            "model": response.model,
            "is_mock": response.is_mock,
            "tokens": usage.model_dump() if usage else None,
            "output_text": response.text,
            "estimated_cost_usd": None,
            "cost_note": "Not estimated; no pricing source was consulted.",
        }
        return response


@asynccontextmanager
async def _recording_client_factory(settings, allow_live_costs: bool):
    if settings.LLM_PROVIDER.strip().casefold() != "ollama":
        blocker = _real_provider_blocker(settings, allow_live_costs)
        if blocker:
            raise ValueError(blocker)

        from app.core.llm.factory import get_llm_client

        yield lambda: RecordingLLMClient(get_llm_client(settings))
        return

    from app.core.llm.httpx_client import HTTPXLLMClient

    base_url = _ollama_loopback_url(settings.LLM_BASE_URL)
    if base_url is None:
        raise ValueError(OLLAMA_LOOPBACK_REQUIRED)

    async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as http_client:
        def factory():
            client = HTTPXLLMClient(
                api_key=(settings.LLM_API_KEY or "").strip() or "ollama",
                base_url=base_url,
                model=settings.LLM_MODEL,
                default_temperature=settings.LLM_TEMPERATURE,
                default_max_tokens=settings.LLM_MAX_TOKENS,
                default_timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
                http_client=http_client,
            )
            return RecordingLLMClient(client)

        yield factory


def _blocked_result(dataset: dict[str, Any], settings, reason: str) -> dict[str, Any]:
    rows = [
        {
            "scenario_id": scenario["scenario_id"],
            "participant": scenario["participant"],
            "evaluated_ai_participant": (
                "opposing_counsel" if scenario["participant"] == "workflow" else scenario["participant"]
            ),
            "stage": scenario["stage"]["index"],
            "level": scenario["level"],
            "status": "not_executed",
            "failure_category": "LIVE_MODEL_BLOCKED",
            "reason": reason,
            "actual_model_output": None,
        }
        for scenario in dataset["scenarios"]
    ]
    return {
        "run_id": "courtroom-real-blocked-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "dataset_id": dataset["dataset_id"],
        "dataset_version": dataset["version"],
        "provider": settings.LLM_PROVIDER,
        "configured_model": settings.LLM_MODEL,
        "real_model_tested": False,
        "api_key_value_recorded": False,
        "api_key_configured": bool((settings.LLM_API_KEY or "").strip()) and "replace-with" not in (settings.LLM_API_KEY or "").casefold(),
        "status": "BENCHMARK_PARTIAL — LIVE_MODEL_BLOCKED",
        "blocker": reason,
        "scenarios_requested": len(rows),
        "scenarios_executed": 0,
        "scenarios_not_executed": len(rows),
        "scenario_results": rows,
        "human_review_status": "NOT_REVIEWED",
        "legal_accuracy_claimed": False,
    }


async def _run_live(dataset: dict[str, Any], settings, allow_live_costs: bool) -> dict[str, Any]:
    from scripts.evaluate_courtroom import _run_isolated

    previous = {key: os.environ.get(key) for key in ("DATABASE_URL", "COURTLY_ENV", "RAG_ENABLED", "EMBEDDING_PROVIDER")}
    with tempfile.TemporaryDirectory(prefix=".courtly-phase10-4-", dir=ROOT) as temp_dir:
        db_path = Path(temp_dir) / "isolated_benchmark.sqlite3"
        os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
        os.environ["COURTLY_ENV"] = "test"
        os.environ["RAG_ENABLED"] = "false"
        os.environ["EMBEDDING_PROVIDER"] = "mock"
        try:
            async with _recording_client_factory(settings, allow_live_costs) as factory:
                rows = await _run_isolated(
                    dataset,
                    db_path,
                    llm_client_factory=factory,
                    use_mock_responses=False,
                    include_workflow_ai=True,
                )
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    participant_counts: Counter[str] = Counter()
    level_counts: dict[str, Counter[str]] = {}
    flattened: list[dict[str, Any]] = []
    for row in rows:
        automated = row.get("automated", {})
        supplemental_role = automated.get("supplemental_ai_participant")
        role = supplemental_role or row["participant"]
        if role == "workflow":
            role = None
        if role:
            participant_counts[role] += 1
            level_counts.setdefault(role, Counter())[str(row["level"]) ] += 1
        output = automated.get("supplemental_ai_response") or automated
        flattened.append({
            **row,
            "evaluated_ai_participant": role,
            "actual_model_output": output.get("text") or (
                (output.get("llm_execution") or row.get("llm_execution") or {}).get("output_text")
            ),
            "llm_execution": output.get("llm_execution") or row.get("llm_execution"),
            "human_review_status": "NOT_REVIEWED",
            "failure_category": None if row["status"] == "passed" else "EXECUTION_OR_CONTRACT_FAILURE",
        })
    executed = sum(bool(row.get("llm_execution") and row["llm_execution"].get("outcome") == "completed") for row in flattened)
    failed = [row for row in flattened if row["status"] != "passed"]
    return {
        "run_id": "courtroom-real-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "dataset_id": dataset["dataset_id"],
        "dataset_version": dataset["version"],
        "provider": settings.LLM_PROVIDER,
        "configured_model": settings.LLM_MODEL,
        "real_model_tested": True,
        "api_key_value_recorded": False,
        "status": "BENCHMARK_COMPLETE â€” HUMAN_REVIEW_PENDING" if not failed else "BENCHMARK_PARTIAL â€” CONTRACT_OR_EXECUTION_FAILURE",
        "scenarios_requested": len(rows),
        "model_calls_completed": executed,
        "scenario_failures": failed,
        "results_by_participant": {role: {"scenario_count": count} for role, count in participant_counts.items()},
        "results_by_level": {role: dict(counts) for role, counts in level_counts.items()},
        "human_review_status": "NOT_REVIEWED",
        "legal_accuracy_claimed": False,
        "scenario_results": flattened,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live-costs", action="store_true", help="Explicitly authorize requests to the already configured provider, which may incur provider charges.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    required_inputs = (ROOT / "backend/scripts/evaluate_courtroom.py", DATASET)
    missing = [str(path.relative_to(ROOT)) for path in required_inputs if not path.is_file()]
    if missing:
        parser.error("Missing original benchmark inputs: " + ", ".join(missing))

    settings = _configured_settings()
    from scripts.evaluate_courtroom import validate_dataset

    dataset_bytes = DATASET.read_bytes()
    dataset = json.loads(dataset_bytes)
    validate_dataset(dataset)
    blocker = _real_provider_blocker(settings, args.allow_live_costs)
    if blocker:
        report = _blocked_result(dataset, settings, blocker)
    else:
        report = asyncio.run(_run_live(dataset, settings, args.allow_live_costs))
    report["dataset_sha256"] = __import__("hashlib").sha256(dataset_bytes).hexdigest()
    output = args.output or RUNS_DIR / f"courtroom_eval_v{dataset['version']}_real_{report['run_id'].split('-', 3)[-1]}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "status": report["status"],
        "provider": report["provider"],
        "configured_model": report["configured_model"],
        "scenarios_requested": report["scenarios_requested"],
        "scenarios_executed": report.get("scenarios_executed", report.get("model_calls_completed", 0)),
        "api_key_value_recorded": False,
    }, indent=2))
    return 0 if report["status"].startswith("BENCHMARK_COMPLETE") else 2


if __name__ == "__main__":
    raise SystemExit(main())

