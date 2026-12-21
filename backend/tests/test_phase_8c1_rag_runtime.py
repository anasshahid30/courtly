"""Focused Phase 8C.1 regressions for RAG fail-open diagnostics and relevance."""

from __future__ import annotations

import asyncio
import logging

import pytest

from app.core.rag.config import RAGSettings
from app.core.rag.context import retrieve_prompt_rag_context
from app.core.rag.models import RetrievalResponse, RetrievalResult
from app.core.rag.store import _tokenize_terms


def _result() -> RetrievalResult:
    return RetrievalResult(
        chunk_id="chunk-1",
        document_id="08_causation_and_loss",
        document_title="Causation and Loss",
        passage="A claimant should connect a breach to each claimed loss.",
        section="Causation",
        page_number=None,
        jurisdiction="educational_synthetic",
        domain="contract_law",
        source_type="synthetic_educational",
        authority_level="non_authoritative",
        is_synthetic=True,
        synthetic_disclaimer="Synthetic teaching note; not legal authority.",
        similarity_score=0.82,
        source_reference="Educational Note (doc:08_causation_and_loss)",
    )


class _Retrieval:
    def __init__(self, response=None, error: Exception | None = None, delay: float = 0):
        self.response = response
        self.error = error
        self.delay = delay

    async def search(self, **kwargs):
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.response


def _response(*results: RetrievalResult, available: bool = True) -> RetrievalResponse:
    return RetrievalResponse(
        query="synthetic query",
        results=list(results),
        total_retrieved=len(results),
        rag_available=available,
        rag_mode="local" if available else "unavailable",
    )


def test_runtime_defaults_leave_cold_e5_headroom_and_reject_low_scores():
    settings = RAGSettings(_env_file=None)

    assert settings.RAG_RETRIEVAL_TIMEOUT_SECONDS == 10.0
    assert settings.RAG_SCORE_THRESHOLD == 0.70


def test_generic_form_does_not_create_a_lexical_formation_match():
    assert "form" not in _tokenize_terms("How do volcanoes form over oceans?")
    assert "form" in _tokenize_terms("commercial contract formation")


def test_success_diagnostics_include_sources_scores_and_no_query(caplog):
    caplog.set_level(logging.INFO, logger="app.core.rag.context")
    private_query = "Synthetic private transcript phrase 7621"

    context, sources = asyncio.run(
        retrieve_prompt_rag_context(_Retrieval(_response(_result())), private_query, stage=2)
    )

    assert "Causation and Loss" in context
    assert len(sources) == 1
    assert "status=success stage=2" in caplog.text
    assert "08_causation_and_loss" in caplog.text
    assert "0.82" in caplog.text
    assert "context_ready=true" in caplog.text
    assert private_query not in caplog.text


@pytest.mark.parametrize(
    ("response", "expected_status"),
    [
        (_response(), "status=no_results"),
        (_response(available=False), "status=unavailable"),
    ],
)
def test_no_results_and_unavailable_are_distinct(caplog, response, expected_status):
    caplog.set_level(logging.INFO, logger="app.core.rag.context")

    context, sources = asyncio.run(
        retrieve_prompt_rag_context(_Retrieval(response), "synthetic query", stage=0)
    )

    assert (context, sources) == ("", [])
    assert expected_status in caplog.text


def test_timeout_is_classified_and_fail_open_without_exception_message(caplog):
    caplog.set_level(logging.WARNING, logger="app.core.rag.context")
    private_query = "Private student transcript 7621"

    context, sources = asyncio.run(
        retrieve_prompt_rag_context(
            _Retrieval(_response(_result()), delay=0.03),
            private_query,
            stage=0,
            timeout_seconds=0.001,
        )
    )

    assert (context, sources) == ("", [])
    assert "status=timeout stage=0 error_type=TimeoutError" in caplog.text
    assert "latency_ms=" in caplog.text
    assert private_query not in caplog.text


def test_real_failure_logs_type_but_not_exception_content(caplog):
    caplog.set_level(logging.WARNING, logger="app.core.rag.context")
    private_query = "Private student transcript 7621"
    private_error = "student transcript and credential details must not be logged"

    context, sources = asyncio.run(
        retrieve_prompt_rag_context(
            _Retrieval(error=RuntimeError(private_error)), private_query, stage=1
        )
    )

    assert (context, sources) == ("", [])
    assert "status=failed stage=1 error_type=RuntimeError" in caplog.text
    assert private_query not in caplog.text
    assert private_error not in caplog.text


def test_context_construction_failure_also_fails_open(caplog, monkeypatch):
    import app.core.rag.context as rag_context

    caplog.set_level(logging.WARNING, logger="app.core.rag.context")

    def fail_context(*_args, **_kwargs):
        raise RuntimeError("synthetic formatter failure")

    monkeypatch.setattr(rag_context, "build_rag_prompt_section", fail_context)
    context, sources = asyncio.run(
        rag_context.retrieve_prompt_rag_context(
            _Retrieval(_response(_result())), "synthetic query", stage=3
        )
    )

    assert (context, sources) == ("", [])
    assert "status=context_failed stage=3 error_type=RuntimeError" in caplog.text
