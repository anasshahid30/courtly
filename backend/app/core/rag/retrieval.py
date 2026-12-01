"""
Courtly RAG — Legal Retrieval Service.

The single entry point for all retrieval operations. Accepts a natural-language
query, generates an embedding, queries the vector store, and returns ranked
RetrievalResult objects with full source attribution.

Caller (AI Judge / Opposing Counsel / Research API) never touches the vector
store directly — they only call LegalRetrievalService.search().
"""

from __future__ import annotations

import logging

from app.core.rag.config import RAGSettings, get_rag_settings
from app.core.rag.embeddings import EmbeddingError, EmbeddingProvider, get_embedding_provider
from app.core.rag.models import RetrievalResponse, RetrievalResult
from app.core.rag.store import SQLiteVectorStore, get_vector_store

logger = logging.getLogger(__name__)


class LegalRetrievalService:
    """
    Retrieves relevant legal educational passages for a given query.

    Thread-safe: each call is stateless beyond the shared store and provider.
    """

    def __init__(
        self,
        store: SQLiteVectorStore | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        settings: RAGSettings | None = None,
    ) -> None:
        self._settings = settings or get_rag_settings()
        self._store = store or get_vector_store()
        self._provider = embedding_provider or get_embedding_provider(self._settings)

    async def search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        score_threshold: float | None = None,
        domain: str | None = None,
        jurisdiction: str | None = None,
        source_type: str | None = None,
        authority_level: str | None = None,
    ) -> RetrievalResponse:
        """
        Retrieves relevant passages for the given query.

        Args:
            query: Natural-language search query.
            top_k: Maximum results (defaults to RAG_TOP_K setting).
            score_threshold: Minimum similarity (defaults to RAG_SCORE_THRESHOLD).
            domain / jurisdiction / source_type / authority_level: Optional filters.

        Returns:
            RetrievalResponse with ranked results and source metadata.
            If RAG is unavailable, returns an empty response with rag_available=False.
        """
        # Safety checks
        if not query or not query.strip():
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                unavailable_reason="Empty query provided.",
            )

        reason = self._settings.unavailable_reason
        if reason:
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                unavailable_reason=reason,
            )

        effective_top_k = top_k if top_k is not None else self._settings.RAG_TOP_K
        effective_threshold = (
            score_threshold if score_threshold is not None else self._settings.RAG_SCORE_THRESHOLD
        )

        # Generate query embedding
        try:
            vectors = await self._provider.embed([query.strip()])
        except EmbeddingError as exc:
            logger.warning("RAG embedding failed for query: %s", exc)
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                unavailable_reason=f"Embedding generation failed: {exc}",
            )

        query_vector = vectors[0]

        # Search vector store
        raw_results = self._store.search(
            query_vector=query_vector,
            top_k=effective_top_k,
            score_threshold=effective_threshold,
            domain=domain,
            jurisdiction=jurisdiction,
            source_type=source_type,
            authority_level=authority_level,
        )

        results: list[RetrievalResult] = []
        for row in raw_results:
            source_ref = _build_source_reference(
                title=row.get("title", "Unknown"),
                section=row.get("section"),
                chunk_id=row["chunk_id"],
                is_synthetic=bool(row.get("is_synthetic", 1)),
            )
            results.append(
                RetrievalResult(
                    chunk_id=row["chunk_id"],
                    document_id=row["document_id"],
                    document_title=row.get("title", "Unknown"),
                    passage=row["text"],
                    section=row.get("section"),
                    page_number=row.get("page_number"),
                    jurisdiction=row.get("jurisdiction", "educational_synthetic"),
                    domain=row.get("domain", "contract_law"),
                    source_type=row.get("source_type", "synthetic_educational"),
                    authority_level=row.get("authority_level", "non_authoritative"),
                    is_synthetic=bool(row.get("is_synthetic", 1)),
                    synthetic_disclaimer=(
                        "SYNTHETIC EDUCATIONAL MATERIAL — NOT AN ACTUAL LEGAL AUTHORITY."
                    ),
                    similarity_score=row["similarity_score"],
                    source_reference=source_ref,
                )
            )

        return RetrievalResponse(
            query=query,
            results=results,
            total_retrieved=len(results),
            rag_available=True,
        )

    async def search_for_courtroom_context(
        self,
        query: str,
        stage: int = 0,
        top_k: int | None = None,
    ) -> RetrievalResponse:
        """
        Convenience wrapper for courtroom-stage-aware retrieval.
        Currently delegates to search(); stage information is passed to allow
        future stage-specific jurisdiction or domain filters.
        """
        return await self.search(
            query=query,
            top_k=top_k,
            domain="contract_law",
        )


# ── Source reference builder ──────────────────────────────────────────────────

def _build_source_reference(
    title: str,
    section: str | None,
    chunk_id: str,
    is_synthetic: bool,
) -> str:
    """
    Builds a stable, human-readable source reference string.

    For synthetic material the reference clearly indicates the educational nature
    so the AI never presents it as an actual legal authority.
    """
    label = "[Educational Note]" if is_synthetic else "[Source]"
    short_id = chunk_id[:8]
    if section:
        return f"{label} {title} — {section} (ref:{short_id})"
    return f"{label} {title} (ref:{short_id})"


# ── Module-level instance ─────────────────────────────────────────────────────

_retrieval_service: LegalRetrievalService | None = None


def get_retrieval_service() -> LegalRetrievalService:
    """Returns a module-level LegalRetrievalService, creating it on first call."""
    global _retrieval_service
    if _retrieval_service is None:
        _retrieval_service = LegalRetrievalService()
    return _retrieval_service
