"""Run the frozen local Ollama evaluator benchmark without touching a database."""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Self

from app.core.config import Settings
from app.core.evaluation import CourtroomEvaluationService
from app.core.llm import get_llm_client
from app.core.rag.config import rag_settings
from app.core.scoring import CRITERION_WEIGHTS

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "evaluator_model_benchmark.json"


def _matches_schema(value: Any, schema: dict[str, Any]) -> bool:
    expected = schema.get("type")
    allowed_types = expected if isinstance(expected, list) else [expected]
    type_checks = {
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
        "string": lambda item: isinstance(item, str),
        "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "boolean": lambda item: isinstance(item, bool),
        "null": lambda item: item is None,
    }
    if expected is not None and not any(type_checks.get(kind, lambda _item: False)(value) for kind in allowed_types):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, str) and (
        len(value) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", float("inf"))
    ):
        return False
    if isinstance(value, (int, float)) and not isinstance(value, bool) and (
        value < schema.get("minimum", float("-inf")) or value > schema.get("maximum", float("inf"))
    ):
        return False
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", float("inf")):
            return False
        if "items" in schema and not all(_matches_schema(item, schema["items"]) for item in value):
            return False
    if isinstance(value, dict):
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        if any(key not in value for key in required):
            return False
        if schema.get("additionalProperties") is False and set(value) != set(properties):
            return False
        if any(key not in properties or not _matches_schema(item, properties[key]) for key, item in value.items()):
            return False
    return True


class _ResourceSampler:
    def __init__(self) -> None:
        self.samples: list[dict[str, int]] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._sample, daemon=True)

    @staticmethod
    def _available_ram_mib() -> int | None:
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_uint), ("load", ctypes.c_uint), ("total", ctypes.c_ulonglong),
                ("available", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                ("page_available", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                ("virtual_available", ctypes.c_ulonglong), ("extended_available", ctypes.c_ulonglong),
            ]

        try:
            status = MemoryStatus()
            status.length = ctypes.sizeof(MemoryStatus)
            if ctypes.WinDLL("kernel32", use_last_error=True).GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.available / (1024 * 1024))
        except (AttributeError, OSError):
            return None
        return None

    @staticmethod
    def _gpu_used_mib() -> int | None:
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, check=True, timeout=5,
            )
            return int(result.stdout.strip().splitlines()[0])
        except (OSError, ValueError, subprocess.SubprocessError, IndexError):
            return None

    def _sample(self) -> None:
        while not self._stop.is_set():
            sample: dict[str, int] = {}
            ram = self._available_ram_mib()
            gpu = self._gpu_used_mib()
            if ram is not None:
                sample["ram_available_mib"] = ram
            if gpu is not None:
                sample["gpu_used_mib"] = gpu
            if sample:
                self.samples.append(sample)
            self._stop.wait(1.0)

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self._stop.set()
        self._thread.join(timeout=3)

    def summary(self) -> dict[str, int | None]:
        ram = [item["ram_available_mib"] for item in self.samples if "ram_available_mib" in item]
        gpu = [item["gpu_used_mib"] for item in self.samples if "gpu_used_mib" in item]
        return {
            "min_system_ram_available_mib": min(ram) if ram else None,
            "max_gpu_used_mib": max(gpu) if gpu else None,
        }


class _TimedClient:
    def __init__(self, client: Any) -> None:
        self.client = client
        self.calls: list[dict[str, Any]] = []

    async def complete_json(self, *args: Any, **kwargs: Any):
        started = time.perf_counter()
        response = await self.client.complete_json(*args, **kwargs)
        elapsed = time.perf_counter() - started
        try:
            payload = json.loads(response.text)
            schema_ok = _matches_schema(payload, kwargs.get("response_schema", {}))
        except (TypeError, json.JSONDecodeError):
            schema_ok = False
        raw = response.raw_response or {}
        choices = raw.get("choices") or [{}]
        self.calls.append({
            "seconds": round(elapsed, 2),
            "schema_compliant": schema_ok,
            "finish_reason": choices[0].get("finish_reason"),
        })
        return response

    async def complete(self, *args: Any, **kwargs: Any):
        return await self.client.complete(*args, **kwargs)


class _Formatter:
    def __init__(self, case_context: str) -> None:
        self.case_context = case_context

    def format_context_for_prompt(self, context: Any) -> str:
        saved = "\n".join(f"STUDENT: {turn.text}" for turn in context.transcript)
        return f"CASE RECORD: {self.case_context}\nSAVED STUDENT SUBMISSIONS:\n{saved}"


class _ContextService:
    def __init__(self, case_context: str, turns: list[str], stage: int) -> None:
        self.formatter = _Formatter(case_context)
        self.turns = turns
        self.stage = stage

    def build_context(self, **_kwargs: Any) -> Any:
        stage_name = "Opening submissions" if self.stage < 5 else "Closing submissions"
        return SimpleNamespace(
            transcript=[SimpleNamespace(speaker_type="learner", text=text) for text in self.turns],
            is_transcript_truncated=False,
            session=SimpleNamespace(
                student_role="claimant_advocate", current_stage=self.stage, current_stage_name=stage_name,
            ),
            case=SimpleNamespace(
                title="Synthetic Nova delivery dispute", jurisdiction="Pakistan",
                legal_issues=["contract delivery", "testing", "proportionate relief"],
                agreed_facts=["Deadline 10 March", "Delivery 16 March", "3 of 20 units failed testing"],
            ),
            presented_evidence=[],
        )


async def _run_scenario(model: str, case_context: str, scenario: dict[str, Any]) -> dict[str, Any]:
    settings = Settings(
        _env_file=None,
        COURTLY_ENV="development",
        JWT_SECRET="benchmark-only-" + "x" * 48,
        DATABASE_URL="sqlite:///:memory:",
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_BASE_URL="http://127.0.0.1:11434/v1",
        LLM_MODEL="qwen2.5:3b",
        LLM_EVALUATOR_MODEL=model,
        LLM_TIMEOUT_SECONDS=120.0,
    )
    timed = _TimedClient(get_llm_client(settings, agent="evaluator"))
    stage = 1 if scenario["kind"] == "early" else 5
    service = CourtroomEvaluationService(
        timed,
        _ContextService(case_context, scenario["turns"], stage),
        retrieval_service=None,
    )
    with _ResourceSampler() as sampler:
        scores = await service.evaluate(9001, object(), object())
    scored = [item for item in scores if item["assessment_status"] == "assessed"]
    grounded = sum(
        isinstance(item.get("evidence_quote"), str)
        and any(item["evidence_quote"] in turn for turn in scenario["turns"])
        for item in scored
    )
    weights = sum(CRITERION_WEIGHTS[item["criterion_code"]] for item in scored)
    partial = (
        round(sum(CRITERION_WEIGHTS[item["criterion_code"]] * item["score"] for item in scored) / weights, 4)
        if weights else None
    )
    return {
        "model": model,
        "scenario": scenario["name"],
        "assessed_criteria": len(scored),
        "coverage": f"{len(scored)}/8",
        "partial_weighted_percentage": partial,
        "scores": {item["criterion_code"]: item["score"] for item in scored},
        "statuses": {item["criterion_code"]: item["assessment_status"] for item in scores},
        "evidence_exact_quote_count": grounded,
        "evidence_grounding_rate": round(grounded / len(scored), 4) if scored else None,
        "calls": timed.calls,
        "schema_compliance_rate": round(sum(call["schema_compliant"] for call in timed.calls) / len(timed.calls), 4)
        if timed.calls else 0,
        "model_latency_seconds": round(sum(call["seconds"] for call in timed.calls), 2),
        "resources": sampler.summary(),
        "assessment_details": {
            item["criterion_code"]: {
                "evidence_quote": item.get("evidence_quote"),
                "explanation": item.get("explanation"),
                "feedback": item.get("feedback"),
            }
            for item in scored
        },
    }


async def main() -> None:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    rag_settings.RAG_ENABLED = False
    requested_scenarios = {
        name.strip()
        for name in os.environ.get("COURTLY_BENCHMARK_SCENARIOS", "").split(",")
        if name.strip()
    }
    scenarios = [scenario for scenario in fixture["scenarios"] if not requested_scenarios or scenario["name"] in requested_scenarios]
    unknown_scenarios = requested_scenarios - {scenario["name"] for scenario in scenarios}
    if unknown_scenarios:
        raise SystemExit(f"Unknown benchmark scenarios: {', '.join(sorted(unknown_scenarios))}")
    models = sys.argv[1:] or ["qwen2.5:3b", "qwen2.5:7b"]
    for model in models:
        for scenario in scenarios:
            result = await _run_scenario(model, fixture["case_context"], scenario)
            print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
