"""Phase 11: sequential model residency for memory-constrained single hosts.

On a laptop/single-host deployment the simulation model (Ollama, e.g. the 3B
``courtly-simulation-3b``) and the dedicated fine-tuned 7B evaluator cannot both
stay resident in memory at once -- loading the 7B while the 3B is still held
drives the machine into memory pressure and the backend process can be OOM-killed
mid-evaluation.

When ``EVALUATOR_SEQUENTIAL_MEMORY`` is enabled, :func:`sequential_evaluation_memory`
unloads the Ollama simulation model(s) immediately before the 7B evaluation runs,
freeing RAM for the evaluator. Ollama transparently reloads the simulation model
on the next courtroom turn, and the 7B evaluator idle-unloads on its own, so the
whole mechanism is reversible and leaves default behaviour unchanged.

Design constraints honoured:

* **Inert by default.** Does nothing unless ``EVALUATOR_SEQUENTIAL_MEMORY`` is
  true AND the evaluator runs on a *separate* endpoint from the simulation model.
  (If they shared an endpoint, unloading would be pointless and could evict the
  evaluator itself.)
* **Best-effort, never fatal.** A failed or slow unload only logs a warning; the
  evaluation still proceeds. Freeing memory is an optimisation, not a correctness
  requirement, and must never turn a working evaluation into a failed one.
* **No new dependency.** Uses the already-present ``httpx`` and the native Ollama
  management API (``/api/generate`` with ``keep_alive: 0`` to unload; ``/api/ps``
  to confirm residency). The configured base URL is the OpenAI-compatible
  ``/v1`` surface, so the ``/v1`` suffix is stripped to reach the native API.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Providers whose models we know how to unload via the native Ollama API.
_OLLAMA_PROVIDERS = frozenset({"ollama"})


def _native_ollama_base(base_url: str) -> str:
    """Return the native Ollama API base from a (possibly ``/v1``) OpenAI base."""
    trimmed = (base_url or "").strip().rstrip("/")
    for suffix in ("/v1", "/api"):
        if trimmed.lower().endswith(suffix):
            trimmed = trimmed[: -len(suffix)]
            break
    return trimmed.rstrip("/")


def simulation_models(cfg: Settings) -> list[str]:
    """Distinct simulation model tags that may be resident in Ollama.

    Covers the shared ``LLM_MODEL`` and any role-specific overrides (judge,
    opposing counsel, witness). The evaluator model is deliberately excluded -- it
    lives on its own endpoint and must not be unloaded here.
    """
    candidates = [
        cfg.LLM_MODEL,
        cfg.LLM_JUDGE_MODEL,
        cfg.LLM_OPPOSING_COUNSEL_MODEL,
        cfg.LLM_WITNESS_MODEL,
    ]
    evaluator = (cfg.LLM_EVALUATOR_MODEL or "").strip()
    seen: list[str] = []
    for name in candidates:
        tag = (name or "").strip()
        if tag and tag != evaluator and tag not in seen:
            seen.append(tag)
    return seen


def _evaluator_uses_separate_endpoint(cfg: Settings) -> bool:
    return bool(
        (cfg.LLM_EVALUATOR_PROVIDER or "").strip()
        or (cfg.LLM_EVALUATOR_BASE_URL or "").strip()
        or (cfg.LLM_EVALUATOR_API_KEY or "").strip()
    )


def should_manage_memory(cfg: Settings, *, evaluation_mode: str) -> bool:
    """Whether to unload the simulation model before this evaluation.

    Requires the feature flag, a real (non-legacy) evaluation that actually loads
    the dedicated model, an Ollama simulation provider, and a separate evaluator
    endpoint so unloading cannot evict the evaluator itself.
    """
    if not cfg.EVALUATOR_SEQUENTIAL_MEMORY:
        return False
    if (evaluation_mode or "legacy").strip().lower() == "legacy":
        return False
    if (cfg.LLM_PROVIDER or "").strip().lower() not in _OLLAMA_PROVIDERS:
        return False
    if not _evaluator_uses_separate_endpoint(cfg):
        return False
    return bool(simulation_models(cfg))


async def _resident_model_names(client: httpx.AsyncClient, base: str) -> set[str]:
    """Return the set of model tags currently resident, or empty on any failure."""
    try:
        response = await client.get(f"{base}/api/ps", timeout=5.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return set()
    return {
        str(entry.get("name") or entry.get("model") or "").strip()
        for entry in payload.get("models", [])
        if (entry.get("name") or entry.get("model"))
    }


async def unload_simulation_models(cfg: Settings | None = None) -> dict[str, object]:
    """Ask Ollama to evict the simulation model(s) from memory immediately.

    Best-effort: returns a small provenance dict describing what happened and
    never raises. ``keep_alive=0`` tells Ollama to unload the model as soon as the
    (empty) request completes.
    """
    cfg = cfg or get_settings()
    models = simulation_models(cfg)
    base = _native_ollama_base(cfg.LLM_BASE_URL)
    result: dict[str, object] = {
        "attempted": list(models),
        "unload_requested": [],
        "still_resident": [],
        "base": base,
        "waited_seconds": 0.0,
    }
    if not models or not base:
        return result

    async with httpx.AsyncClient() as client:
        for model in models:
            try:
                response = await client.post(
                    f"{base}/api/generate",
                    json={"model": model, "keep_alive": 0},
                    timeout=15.0,
                )
                response.raise_for_status()
                result["unload_requested"].append(model)  # type: ignore[union-attr]
            except httpx.HTTPError as exc:
                logger.warning(
                    "Sequential-memory: unload request for simulation model %r failed (%s); "
                    "proceeding with evaluation regardless.",
                    model,
                    type(exc).__name__,
                )

        # Wait (bounded) for the model(s) to actually leave memory so the 7B has
        # room before it loads. A still-resident model after the timeout only logs.
        timeout = float(cfg.EVALUATOR_SEQUENTIAL_UNLOAD_TIMEOUT or 0.0)
        if timeout > 0:
            started = time.perf_counter()
            deadline = started + timeout
            target = set(models)
            while True:
                resident = await _resident_model_names(client, base)
                if not (resident & target):
                    break
                if time.perf_counter() >= deadline:
                    result["still_resident"] = sorted(resident & target)
                    logger.warning(
                        "Sequential-memory: simulation model(s) %s still resident after %.1fs; "
                        "proceeding anyway.",
                        result["still_resident"],
                        timeout,
                    )
                    break
                await asyncio.sleep(0.5)
            result["waited_seconds"] = round(time.perf_counter() - started, 2)

    logger.info(
        "Sequential-memory: unloaded simulation model(s) before 7B evaluation "
        "(requested=%s still_resident=%s waited=%.1fs).",
        result["unload_requested"],
        result["still_resident"],
        result["waited_seconds"],
    )
    return result


@contextlib.asynccontextmanager
async def sequential_evaluation_memory(
    *, evaluation_mode: str, settings: Settings | None = None
) -> AsyncIterator[dict[str, object] | None]:
    """Free simulation memory before a dedicated 7B evaluation, if configured.

    Yields the unload provenance dict when it acted, otherwise ``None``. On exit it
    does nothing: Ollama reloads the simulation model lazily on the next turn and
    the 7B evaluator idle-unloads itself, so no restore step is required.
    """
    cfg = settings or get_settings()
    if not should_manage_memory(cfg, evaluation_mode=evaluation_mode):
        yield None
        return
    provenance = await unload_simulation_models(cfg)
    yield provenance
