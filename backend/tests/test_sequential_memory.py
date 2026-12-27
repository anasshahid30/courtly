"""Unit tests for Phase 11 sequential model-residency memory management.

These exercise the gating, model selection, native-base derivation and the
best-effort unload+poll behaviour without a real Ollama server by monkeypatching
``httpx.AsyncClient`` in the module under test.
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from app.core import sequential_memory as sm
from app.core.config import Settings


def _settings(**overrides) -> Settings:
    base = dict(
        JWT_SECRET="x" * 40,
        LLM_PROVIDER="ollama",
        LLM_API_KEY="local",
        LLM_BASE_URL="http://127.0.0.1:11434/v1",
        LLM_MODEL="courtly-simulation-3b",
        EVALUATOR_MODE="criterion_7b",
        EVALUATOR_SEQUENTIAL_MEMORY=True,
        LLM_EVALUATOR_PROVIDER="openai_compatible",
        LLM_EVALUATOR_BASE_URL="http://127.0.0.1:8100/v1",
        LLM_EVALUATOR_API_KEY="evalkey",
        LLM_EVALUATOR_MODEL="courtly-evaluator-7b",
    )
    base.update(overrides)
    return Settings(**base)


# --- pure helpers -----------------------------------------------------------

def test_native_base_strips_v1_suffix():
    assert sm._native_ollama_base("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434"
    assert sm._native_ollama_base("http://127.0.0.1:11434/v1/") == "http://127.0.0.1:11434"
    assert sm._native_ollama_base("http://host:11434") == "http://host:11434"
    assert sm._native_ollama_base("http://host:11434/api") == "http://host:11434"


def test_simulation_models_dedupes_and_excludes_evaluator():
    cfg = _settings(
        LLM_JUDGE_MODEL="courtly-simulation-3b",  # duplicate of LLM_MODEL
        LLM_OPPOSING_COUNSEL_MODEL="other-sim",
        LLM_WITNESS_MODEL="courtly-evaluator-7b",  # equals evaluator -> excluded
    )
    assert sm.simulation_models(cfg) == ["courtly-simulation-3b", "other-sim"]


# --- gating -----------------------------------------------------------------

def test_gate_off_by_default():
    cfg = _settings(EVALUATOR_SEQUENTIAL_MEMORY=False)
    assert sm.should_manage_memory(cfg, evaluation_mode="criterion_7b") is False


def test_gate_off_for_legacy_mode():
    cfg = _settings()
    assert sm.should_manage_memory(cfg, evaluation_mode="legacy") is False


def test_gate_off_without_separate_evaluator_endpoint():
    cfg = _settings(
        LLM_EVALUATOR_PROVIDER=None,
        LLM_EVALUATOR_BASE_URL=None,
        LLM_EVALUATOR_API_KEY=None,
    )
    assert sm.should_manage_memory(cfg, evaluation_mode="criterion_7b") is False


def test_gate_off_for_non_ollama_provider():
    cfg = _settings(LLM_PROVIDER="openai", LLM_BASE_URL="https://api.openai.com/v1")
    assert sm.should_manage_memory(cfg, evaluation_mode="criterion_7b") is False


def test_gate_on_when_fully_configured():
    cfg = _settings()
    assert sm.should_manage_memory(cfg, evaluation_mode="criterion_7b") is True


# --- fake httpx client ------------------------------------------------------

class _FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self._payload = payload or {}
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=None, response=None)

    def json(self):
        return self._payload


class _FakeClient:
    """Records POSTs; serves /api/ps from a scripted residency sequence."""

    def __init__(self, ps_sequence, post_error=False):
        self.ps_sequence = list(ps_sequence)
        self.post_error = post_error
        self.posts: list[dict] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None, timeout=None):
        self.posts.append({"url": url, "json": json})
        if self.post_error:
            raise httpx.ConnectError("refused")
        return _FakeResponse({})

    async def get(self, url, timeout=None):
        if self.ps_sequence:
            names = self.ps_sequence.pop(0)
        else:
            names = []
        return _FakeResponse({"models": [{"name": n} for n in names]})


def test_unload_posts_keep_alive_zero_and_waits_until_free(monkeypatch):
    # Resident on first poll, gone on the second -> loop exits cleanly.
    fake = _FakeClient(ps_sequence=[["courtly-simulation-3b"], []])
    monkeypatch.setattr(sm.httpx, "AsyncClient", lambda *a, **k: fake)
    cfg = _settings(EVALUATOR_SEQUENTIAL_UNLOAD_TIMEOUT=5.0)

    result = asyncio.run(sm.unload_simulation_models(cfg))

    assert fake.posts, "an unload POST should have been issued"
    assert fake.posts[0]["url"] == "http://127.0.0.1:11434/api/generate"
    assert fake.posts[0]["json"] == {"model": "courtly-simulation-3b", "keep_alive": 0}
    assert result["unload_requested"] == ["courtly-simulation-3b"]
    assert result["still_resident"] == []


def test_unload_never_raises_on_http_error(monkeypatch):
    fake = _FakeClient(ps_sequence=[[]], post_error=True)
    monkeypatch.setattr(sm.httpx, "AsyncClient", lambda *a, **k: fake)
    cfg = _settings(EVALUATOR_SEQUENTIAL_UNLOAD_TIMEOUT=0.0)

    result = asyncio.run(sm.unload_simulation_models(cfg))

    # POST failed, so nothing recorded as requested, but the call returns normally.
    assert result["unload_requested"] == []
    assert result["attempted"] == ["courtly-simulation-3b"]


def test_context_manager_inert_when_disabled(monkeypatch):
    called = {"n": 0}

    async def _spy(cfg=None):
        called["n"] += 1
        return {}

    monkeypatch.setattr(sm, "unload_simulation_models", _spy)
    cfg = _settings(EVALUATOR_SEQUENTIAL_MEMORY=False)

    async def _run():
        async with sm.sequential_evaluation_memory(evaluation_mode="criterion_7b", settings=cfg) as prov:
            return prov

    assert asyncio.run(_run()) is None
    assert called["n"] == 0


def test_context_manager_acts_when_enabled(monkeypatch):
    async def _spy(cfg=None):
        return {"unload_requested": ["courtly-simulation-3b"]}

    monkeypatch.setattr(sm, "unload_simulation_models", _spy)
    cfg = _settings()

    async def _run():
        async with sm.sequential_evaluation_memory(evaluation_mode="criterion_7b", settings=cfg) as prov:
            return prov

    prov = asyncio.run(_run())
    assert prov == {"unload_requested": ["courtly-simulation-3b"]}
