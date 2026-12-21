"""Evaluate Phase 10.5 using the existing Courtly services and a local Ollama model."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as DbSession

from scripts.courtroom_benchmark_v2 import (
    DATASET_PATH,
    BenchmarkDataset,
    Scenario,
    dataset_bytes,
    dataset_sha256,
)

if TYPE_CHECKING:
    from app.core.llm.base import LLMClient, LLMMessage

OLLAMA_URL = "http://127.0.0.1:11434/v1"
DEFAULT_TIMEOUT_SECONDS = 600
RECORD_TIME = datetime(2025, 1, 1, tzinfo=UTC)


def _latency_ms(started: float) -> float:
    return round((perf_counter() - started) * 1000, 3)


class RecordingClient:
    def __init__(self, client: LLMClient):
        self.client = client
        self.calls: list[dict] = []

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ):
        call = {
            "messages": [message.model_dump(mode="json") for message in messages],
            "request_options": {
                "temperature": temperature,
                "max_tokens": max_tokens,
                "timeout_seconds_override": timeout_seconds,
            },
            "raw_model_output": None,
            "model_returned": None,
            "token_usage": None,
            "finish_reason": None,
            "provider_error": None,
        }
        self.calls.append(call)
        started = perf_counter()
        try:
            response = await self.client.complete(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout_seconds=timeout_seconds,
            )
        except Exception as exc:
            call["provider_error"] = {
                "type": type(exc).__name__,
                "http_status": getattr(exc, "status_code", None),
            }
            raise
        finally:
            call["latency_ms"] = _latency_ms(started)

        call["model_returned"] = response.model
        call["token_usage"] = response.usage.model_dump(mode="json") if response.usage else None
        choices = (response.raw_response or {}).get("choices") or []
        choice = choices[0] if choices else {}
        wire_text = choice.get("message", {}).get("content")
        call["raw_model_output"] = wire_text if isinstance(wire_text, str) else response.text
        call["finish_reason"] = choice.get("finish_reason")
        call["is_mock"] = response.is_mock
        return response


@contextmanager
def _isolated_session(scenario: Scenario):
    from app.db import Base
    from app.models import Case, PresentedEvidence, Session, Turn, User

    # Each scenario starts in its own SQLite database with deterministic IDs and fixture timestamps.
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with DbSession(engine) as db:
            inputs = scenario.inputs
            user = User(email="fictional-review@example.invalid", full_name="Benchmark advocate",
                        password_hash="unused", role="learner")
            slug = scenario.scenario_id.lower()
            dossier = inputs.case
            db.add_all((
                user,
                Case(slug=slug, title=dossier.title, jurisdiction=dossier.jurisdiction,
                     domain_slug=dossier.domain_slug, level_number=scenario.level,
                     case_json=dossier.model_dump_json()),
            ))
            db.flush()
            courtroom = Session(
                user_id=user.id, case_slug=slug, level_number=scenario.level,
                status="IN_PROGRESS", current_stage=scenario.stage_index, created_at=RECORD_TIME,
            )
            db.add(courtroom)
            db.flush()
            db.add_all(
                Turn(session_id=courtroom.id, sequence_no=number, created_at=RECORD_TIME, **turn.model_dump())
                for number, turn in enumerate(inputs.transcript, start=1)
            )
            documents = {document.id: document for document in dossier.documents}
            db.add_all(
                PresentedEvidence(session_id=courtroom.id, evidence_id=evidence_id,
                                  title=documents[evidence_id].title, presented_at=RECORD_TIME)
                for evidence_id in inputs.presented_evidence_ids
            )
            db.commit()
            yield db, user.id, courtroom.id
    finally:
        engine.dispose()


def _schema_errors(exc: ValidationError) -> list[dict]:
    return exc.errors(include_url=False, include_context=False, include_input=False)


def _model_output_validation(
    raw: str | None,
    decision_schema: type[BaseModel],
    scenario: Scenario,
) -> dict:
    check = {"schema": decision_schema.__name__, "status": "not_checked", "errors": []}
    if raw is None:
        return check
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {**check, "status": "invalid", "errors": [{"type": "invalid_json", "message": exc.msg}]}
    if not isinstance(payload, dict):
        return {**check, "status": "invalid", "errors": [{"type": "expected_json_object"}]}

    # The participant service supplies identity and stage independently of the model.
    if scenario.participant == "witness":
        witness = next(w for w in scenario.inputs.case.witnesses if w.id == scenario.inputs.witness_id)
        payload.update(witness_id=witness.id, witness_name=witness.name)
    else:
        payload["stage_index"] = scenario.stage_index
    try:
        decision = decision_schema.model_validate(payload, strict=True)
    except ValidationError as exc:
        return {**check, "status": "invalid", "errors": _schema_errors(exc)}
    if not decision.spoken_text.strip():
        return {**check, "status": "invalid", "errors": [{"type": "empty_spoken_text"}]}
    return {**check, "status": "valid"}


async def evaluate_scenario(scenario: Scenario, client: LLMClient) -> dict:
    from app.core.judge import JudgeDecision, JudgeResponseOut, JudgeService
    from app.core.opposing_counsel import (
        OpposingCounselDecision,
        OpposingCounselResponseOut,
        OpposingCounselService,
    )
    from app.core.rag.config import rag_settings
    from app.core.witness import WitnessDecision, WitnessResponseOut, WitnessService

    if rag_settings.RAG_ENABLED:
        raise RuntimeError("Set RAG_ENABLED=false before importing Courtly to evaluate this benchmark.")

    service_type, decision_schema, response_schema = {
        "judge": (JudgeService, JudgeDecision, JudgeResponseOut),
        "opposing_counsel": (OpposingCounselService, OpposingCounselDecision, OpposingCounselResponseOut),
        "witness": (WitnessService, WitnessDecision, WitnessResponseOut),
    }[scenario.participant]
    recorder = RecordingClient(client)
    service = service_type(llm_client=recorder)
    request = {"user_prompt": scenario.inputs.user_prompt}
    if scenario.participant == "witness":
        request["witness_id"] = scenario.inputs.witness_id

    service_error = None
    public_response = None
    public_check = {"schema": response_schema.__name__, "status": "not_checked", "errors": []}
    with _isolated_session(scenario) as (db, user_id, session_id):
        started = perf_counter()
        try:
            result = await service.respond(session_id=session_id, current_user=user_id, db=db, **request)
        except HTTPException as exc:
            service_error = {
                "type": type(exc).__name__, "http_status": exc.status_code, "detail": str(exc.detail),
            }
        except ValidationError as exc:
            errors = _schema_errors(exc)
            service_error = {"type": type(exc).__name__, "schema": exc.title, "errors": errors}
            if exc.title == response_schema.__name__:
                public_check.update(status="invalid", errors=errors)
        except Exception as exc:  # noqa: BLE001 - Keep unexpected service failures in this scenario's report.
            service_error = {"type": type(exc).__name__}
        else:
            public_response = result.model_dump(mode="json") if isinstance(result, BaseModel) else result
        finally:
            service_latency = _latency_ms(started)

    if service_error is None:
        try:
            response = response_schema.model_validate(public_response, strict=True)
        except ValidationError as exc:
            public_check.update(status="invalid", errors=_schema_errors(exc))
        else:
            if response.speaker_type != scenario.participant or response.stage_index != scenario.stage_index:
                public_check.update(status="invalid", errors=[{"type": "unexpected_role_or_stage"}])
            elif scenario.participant == "witness" and response.witness_id != scenario.inputs.witness_id:
                public_check.update(status="invalid", errors=[{"type": "unexpected_witness"}])
            else:
                public_check["status"] = "valid"

    model_checks = [
        _model_output_validation(call["raw_model_output"], decision_schema, scenario)
        for call in recorder.calls
    ]
    technical_ok = (
        service_error is None
        and public_check["status"] == "valid"
        and bool(model_checks)
        and all(check["status"] == "valid" for check in model_checks)
        and all(call.get("is_mock") is False for call in recorder.calls)
    )
    return {
        "scenario": scenario.model_dump(mode="json"),
        "participant_service": {
            "status": "returned" if service_error is None else "error",
            "error": service_error,
            "response": public_response,
            "latency_ms": service_latency,
        },
        "model_calls": recorder.calls,
        "schema_validation": {"model_outputs": model_checks, "service_response": public_check},
        "technical_status": "passed" if technical_ok else "failed",
        "human_review": {"status": "not_reviewed", "scores": None},
    }


def build_report(dataset: BenchmarkDataset, raw_dataset: bytes, provider: dict, results: list[dict]) -> dict:
    return {
        "report_version": "1.0.0",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset": {
            "id": dataset.dataset_id,
            "version": dataset.version,
            "sha256": dataset_sha256(raw_dataset),
        },
        "provider": provider,
        "environment": {"database": "sqlite-in-memory-per-scenario", "rag_enabled": False},
        "execution": {
            "scenarios_requested": len(dataset.scenarios),
            "scenarios_recorded": len(results),
            "technical_results": dict(Counter(row["technical_status"] for row in results)),
            "participant_service_errors": sum(row["participant_service"]["error"] is not None for row in results),
            "provider_errors": sum(call["provider_error"] is not None for row in results for call in row["model_calls"]),
            "raw_schema_failures": sum(
                check["status"] == "invalid"
                for row in results for check in row["schema_validation"]["model_outputs"]
            ),
            "service_response_schema_failures": sum(
                row["schema_validation"]["service_response"]["status"] == "invalid" for row in results
            ),
        },
        "human_review": {"status": "not_reviewed", "scores": None},
        "scenario_results": results,
    }


def _select_scenario(dataset: BenchmarkDataset, scenario_id: str | None) -> BenchmarkDataset:
    if scenario_id is None:
        return dataset
    selected = [scenario for scenario in dataset.scenarios if scenario.scenario_id == scenario_id]
    if not selected:
        raise ValueError(f"Unknown V2 benchmark scenario ID: {scenario_id}")
    return dataset.model_copy(update={"scenarios": selected})


async def _run_local(
    dataset: BenchmarkDataset,
    raw_dataset: bytes,
    model: str,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict:
    from app.core.llm.httpx_client import HTTPXLLMClient

    async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as transport:
        client = HTTPXLLMClient(
            api_key="ollama", base_url=OLLAMA_URL, model=model, http_client=transport,
            default_timeout_seconds=timeout_seconds, max_retries=0,
        )
        rows = [await evaluate_scenario(scenario, client) for scenario in dataset.scenarios]
    provider = {
        "name": "ollama", "model_requested": model, "endpoint": OLLAMA_URL,
        "default_request_timeout_seconds": timeout_seconds, "max_retries": 0,
    }
    return build_report(dataset, raw_dataset, provider, rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True, help="Run using local Ollama.")
    parser.add_argument("--model", default="qwen2.5:3b", help="Installed local Ollama model and tag.")
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Per-request local model timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    parser.add_argument("--scenario-id", help="Run exactly one matching V2 benchmark scenario.")
    parser.add_argument("--output", type=Path, required=True, help="Path to a new run report.")
    args = parser.parse_args()
    if not math.isfinite(args.timeout_seconds) or args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be a finite number greater than zero.")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+", args.model) or args.model.lower().endswith(
        (":cloud", "-cloud")
    ):
        parser.error("Specify a tagged local Ollama model, such as qwen2.5:3b.")
    if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
        parser.error("The report needs a new filename in an existing directory.")

    raw = DATASET_PATH.read_bytes()
    dataset = BenchmarkDataset.model_validate_json(raw)
    if raw != dataset_bytes(dataset):
        parser.error("The dataset is not in the canonical V2 format. Run the offline builder check.")
    try:
        dataset = _select_scenario(dataset, args.scenario_id)
    except ValueError as exc:
        parser.error(str(exc))

    os.environ.update(COURTLY_ENV="test", DATABASE_URL="sqlite://", RAG_ENABLED="false")
    report = asyncio.run(_run_local(dataset, raw, args.model, args.timeout_seconds))
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2, ensure_ascii=False)
        output.write("\n")
    print(args.output)
    return 1 if report["execution"]["technical_results"].get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
