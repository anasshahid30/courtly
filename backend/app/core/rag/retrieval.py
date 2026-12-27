"""
Courtly RAG — Legal Retrieval Service.

The single entry point for all retrieval operations. Accepts a natural-language
query, generates an embedding, queries the vector store, and returns ranked
RetrievalResult objects with full source attribution.

Caller (AI Judge / Opposing Counsel / Research API) never touches the vector
store directly — they only call LegalRetrievalService.search().
"""

from __future__ import annotations

import json
import logging

from app.core.rag.config import RAGSettings, get_rag_settings
from app.core.rag.embeddings import EmbeddingError, EmbeddingProvider, get_embedding_provider
from app.core.rag.models import RetrievalResponse, RetrievalResult
from app.core.rag.store import SQLiteVectorStore, VectorStoreError, get_vector_store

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
        self._store = store or get_vector_store(self._settings.VECTOR_STORE_PATH)
        self._provider = embedding_provider

    def _get_provider(self) -> EmbeddingProvider:
        if self._provider is None:
            self._provider = get_embedding_provider(self._settings)
        return self._provider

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
        document_id: str | None = None,
        document_type: str | None = None,
        verification_status: str | None = None,
        case_id: str | None = None,
        case_version: str | None = None,
        permitted_role: str | None = None,
        deduplicate_by_document: bool = False,
    ) -> RetrievalResponse:
        """
        Retrieves relevant passages for the given query.

        Args:
            query: Natural-language search query.
            top_k: Maximum results (defaults to RAG_TOP_K setting).
            score_threshold: Minimum similarity (defaults to RAG_SCORE_THRESHOLD).
            domain / jurisdiction / source_type / authority_level / document_id: Optional filters.
            deduplicate_by_document: Keep at most one highest-scoring chunk per document.

        Returns:
            RetrievalResponse with ranked results and source metadata.
            If RAG is unavailable, returns an empty response with rag_available=False.
        """
        # Safety checks
        mode = self._settings.rag_mode
        is_mock = mode == "mock"

        if not query or not query.strip():
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                rag_mode=mode,
                is_mock=is_mock,
                unavailable_reason="Empty query provided.",
            )

        reason = self._settings.unavailable_reason
        if reason:
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                rag_mode=mode,
                is_mock=is_mock,
                unavailable_reason=reason,
            )

        try:
            provider = self._get_provider()
        except EmbeddingError as exc:
            logger.warning("RAG embedding provider unavailable: %s", exc)
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                rag_mode="unavailable",
                is_mock=is_mock,
                unavailable_reason=str(exc),
            )

        # Detect incompatible existing index (embedding model or vector dimension mismatch)
        try:
            stored_model, stored_dim = self._store.get_index_embedding_info()
        except (VectorStoreError, Exception) as exc:  # noqa: BLE001
            logger.warning("RAG vector store inspection failed: %s", exc)
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                rag_mode="unavailable",
                is_mock=is_mock,
                unavailable_reason=f"Vector store unavailable: {exc}",
            )

        if stored_dim is not None and (
            stored_dim != provider.dimension
            or (stored_model and stored_model != provider.model_name)
        ):
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                rag_mode="unavailable",
                is_mock=is_mock,
                unavailable_reason=(
                    f"Incompatible vector index: stored embeddings use '{stored_model}' "
                    f"({stored_dim}d), expected '{provider.model_name}' ({provider.dimension}d). "
                    "Re-ingest the corpus with --force."
                ),
            )

        effective_top_k = top_k if top_k is not None else self._settings.RAG_TOP_K
        effective_threshold = (
            score_threshold if score_threshold is not None else self._settings.RAG_SCORE_THRESHOLD
        )

        # Generate query embedding
        try:
            vectors = await provider.embed_queries([query.strip()])
        except EmbeddingError as exc:
            logger.warning("RAG embedding failed for query: %s", exc)
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                rag_mode="unavailable",
                is_mock=is_mock,
                unavailable_reason=f"Embedding generation failed: {exc}",
            )

        query_vector = vectors[0]

        # Search vector store
        try:
            raw_results = self._store.search(
                query_vector=query_vector,
                top_k=effective_top_k,
                score_threshold=effective_threshold,
                domain=domain,
                jurisdiction=jurisdiction,
                source_type=source_type,
                authority_level=authority_level,
                document_id=document_id,
                document_type=document_type,
                verification_status=verification_status,
                case_id=case_id,
                case_version=case_version,
                permitted_role=permitted_role,
                # A courtroom query carries an explicit case scope. It must be
                # able to retrieve the fictional exhibits for that case while
                # still labeling their synthetic status; the stricter
                # verified-source-only mode is reserved for jurisdiction-only
                # legal research queries with no case bundle in scope.
                verified_pakistani_sources_only=bool(
                    jurisdiction
                    and jurisdiction.strip().casefold() == "pakistan"
                    and not case_id
                ),
                query_text=query.strip(),
                hybrid=self._settings.RAG_HYBRID_ENABLED,
                deduplicate_by_document=deduplicate_by_document,
            )
        except (VectorStoreError, Exception) as exc:  # noqa: BLE001
            logger.warning("RAG vector search failed: %s", exc)
            return RetrievalResponse(
                query=query,
                results=[],
                total_retrieved=0,
                rag_available=False,
                unavailable_reason=f"Vector store search failed: {exc}",
            )

        results: list[RetrievalResult] = []
        for row in raw_results:
            try:
                extra = json.loads(row.get("doc_extra") or "{}")
            except (json.JSONDecodeError, TypeError):
                extra = {}
            try:
                chunk_extra = json.loads(row.get("chunk_extra") or "{}")
            except (json.JSONDecodeError, TypeError):
                chunk_extra = {}
            source_ref = extra.get("source_reference") or (
                _build_source_reference(
                    title=row.get("title", "Unknown"),
                    section=row.get("section"),
                    chunk_id=row["chunk_id"],
                    is_synthetic=bool(row.get("is_synthetic", 1)),
                ) + f" (doc:{row['document_id']}" + (
                    f", p.{row['page_number']}" if row.get("page_number") else ""
                ) + f", score:{row['similarity_score']:.4f})"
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
                    document_type=extra.get("document_type", "synthetic_educational" if row.get("is_synthetic", 1) else "unknown"),
                    issuing_authority=extra.get("issuing_authority", ""),
                    author=extra.get("author", "UNKNOWN"),
                    publisher=extra.get("publisher", "UNKNOWN"),
                    source_url=extra.get("source_url", ""),
                    source_location=chunk_extra.get(
                        "source_location", extra.get("source_location", "")
                    ),
                    verification_status=extra.get("verification_status", "SYNTHETIC" if row.get("is_synthetic", 1) else "UNVERIFIED"),
                    ingestion_permission=extra.get("ingestion_permission", "UNVERIFIED"),
                    processing_permission=extra.get("processing_permission", "UNVERIFIED"),
                    indexing_permission=extra.get("indexing_permission", "UNVERIFIED"),
                    copyright_status=extra.get("copyright_status", "UNVERIFIED"),
                    license_status=extra.get("license_status", "UNKNOWN"),
                    license_url=extra.get("license_url", ""),
                    attribution_requirement=extra.get("attribution_requirement", ""),
                    training_permission=extra.get("training_permission", "UNVERIFIED"),
                    commercial_use=extra.get("commercial_use", "UNKNOWN"),
                    source_provenance_status=extra.get("source_provenance_status", "UNVERIFIED"),
                    publication_date=extra.get("publication_date"),
                    publication_year=extra.get("publication_year"),
                    edition=extra.get("edition"),
                    domain=row.get("domain", "contract_law"),
                    source_type=row.get("source_type", "synthetic_educational"),
                    authority_level=row.get("authority_level", "non_authoritative"),
                    is_synthetic=bool(row.get("is_synthetic", 1)),
                    synthetic_disclaimer=(
                        "SYNTHETIC EDUCATIONAL MATERIAL — NOT AN ACTUAL LEGAL AUTHORITY."
                        if bool(row.get("is_synthetic", 1)) else ""
                    ),
                    similarity_score=row["similarity_score"],
                    source_reference=source_ref,
                    case_id=extra.get("case_id"),
                    case_version=extra.get("case_version"),
                    level_number=extra.get("level_number"),
                    exhibit_id=extra.get("exhibit_id"),
                )
            )

        return RetrievalResponse(
            query=query,
            results=results,
            total_retrieved=len(results),
            rag_available=True,
            rag_mode=(
                "mock" if provider.provider_name == "mock"
                else "local" if provider.provider_name == "local_onnx"
                else provider.provider_name
            ),
            is_mock=provider.provider_name == "mock",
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
