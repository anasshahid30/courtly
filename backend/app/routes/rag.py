"""
Courtly RAG API Routes — Search, Status, Document Listing, and Admin Ingestion.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.audit import audit_event
from app.core.legal_inventory import is_pakistani_corpus_eligible
from app.core.legal_pdf import file_sha256
from app.core.rag.config import RAGSettings, get_rag_settings
from app.core.rag.embeddings import EmbeddingError, get_embedding_provider
from app.core.rag.ingestor import DocumentIngestor
from app.core.rag.models import IngestionReport, RetrievalResponse
from app.core.rag.retrieval import LegalRetrievalService, get_retrieval_service
from app.core.rag.store import SQLiteVectorStore, get_vector_store
from app.core.rate_limit import check_rag_rate_limit
from app.core.roles import ROLE_ADMIN
from app.deps import get_current_user, require_role
from app.models import User

router = APIRouter(prefix="/api/v1/rag", tags=["rag"])

_DOC_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,100}$")
_CORPUS_DIR = Path(__file__).resolve().parent.parent / "data" / "legal_corpus"
_REPO_ROOT = Path(__file__).resolve().parents[3]
_LEGAL_INVENTORY = _REPO_ROOT / "data" / "legal_sources" / "inventory_report.json"
_LEGAL_RAW_DIR = _REPO_ROOT / "data" / "legal_sources" / "raw"
_LEGAL_PROCESSED_DIR = _REPO_ROOT / "data" / "legal_sources" / "processed" / "v1"


# ---------------------------------------------------------------------------
# Request / Response Schemas
# ---------------------------------------------------------------------------


class RAGSearchIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000, description="Natural-language legal research query")
    domain: str | None = Field(default=None, max_length=100)
    jurisdiction: str | None = Field(default=None, max_length=100)
    source_type: str | None = Field(default=None, max_length=100)
    document_type: str | None = Field(default=None, max_length=100)
    verification_status: str | None = Field(default=None, max_length=100)
    authority_level: str | None = Field(default=None, max_length=100)
    document_id: str | None = Field(default=None, max_length=100)
    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class RAGIngestTextIn(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=100)
    title: str = Field(..., min_length=1, max_length=200)
    text: str = Field(..., min_length=1, max_length=200_000)
    description: str = Field(default="", max_length=500)
    domain: str = Field(default="contract_law", max_length=100)
    force_reingest: bool = False


class RAGIngestInventoryPdfIn(BaseModel):
    force_reingest: bool = False


class RAGDocumentOut(BaseModel):
    document_id: str
    title: str
    domain: str
    jurisdiction: str
    document_type: str = "unknown"
    issuing_authority: str = ""
    author: str = "UNKNOWN"
    publisher: str = "UNKNOWN"
    source_url: str = ""
    source_location: str = ""
    verification_status: str = "UNVERIFIED"
    ingestion_permission: str = "UNVERIFIED"
    processing_permission: str = "UNVERIFIED"
    indexing_permission: str = "UNVERIFIED"
    copyright_status: str = "UNVERIFIED"
    license_status: str = "UNKNOWN"
    publication_date: str | None = None
    publication_year: str | None = None
    edition: str | None = None
    source_type: str
    authority_level: str
    is_synthetic: bool
    document_hash: str
    ingestion_ts: str
    chunk_count: int = 0


class RAGStatusOut(BaseModel):
    rag_enabled: bool
    rag_available: bool
    rag_mode: str = "unknown"
    is_mock: bool = False
    unavailable_reason: str | None = None
    embedding_provider: str
    embedding_model: str
    embedding_dimension: int
    hybrid_enabled: bool
    document_count: int
    chunk_count: int
    index_compatible: bool
    index_provider: str | None = None
    index_model: str | None = None
    index_dimension: int | None = None
    index_identity: str | None = None


# ---------------------------------------------------------------------------
# Dependency Providers (overridable in tests)
# ---------------------------------------------------------------------------


def get_rag_settings_dep() -> RAGSettings:
    return get_rag_settings()


def get_rag_store_dep(settings: RAGSettings = Depends(get_rag_settings_dep)) -> SQLiteVectorStore:
    return get_vector_store(settings.VECTOR_STORE_PATH)


def get_rag_retrieval_dep(
    store: SQLiteVectorStore = Depends(get_rag_store_dep),
    settings: RAGSettings = Depends(get_rag_settings_dep),
) -> LegalRetrievalService:
    if settings is get_rag_settings() and store is get_vector_store():
        return get_retrieval_service()
    return LegalRetrievalService(store=store, settings=settings)


# ---------------------------------------------------------------------------
# Authenticated RAG endpoints; runtime diagnostics are administrator-only.
# ---------------------------------------------------------------------------


@router.post("/search", response_model=RetrievalResponse)
async def search_legal_knowledge(
    data: RAGSearchIn,
    current_user: User = Depends(get_current_user),
    retrieval_service: LegalRetrievalService = Depends(get_rag_retrieval_dep),
) -> RetrievalResponse:
    """
    Searches indexed legal educational material with optional metadata filters
    and returns ranked passages with traceable source references.
    """
    check_rag_rate_limit(current_user.id)

    cleaned_query = data.query.strip()
    if not cleaned_query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Query cannot be empty or whitespace-only.",
        )

    return await retrieval_service.search(
        query=cleaned_query,
        top_k=data.top_k,
        score_threshold=data.score_threshold,
        domain=data.domain.strip() if data.domain else None,
        jurisdiction=data.jurisdiction.strip() if data.jurisdiction else None,
        source_type=data.source_type.strip() if data.source_type else None,
        document_type=data.document_type.strip() if data.document_type else None,
        verification_status=data.verification_status.strip() if data.verification_status else None,
        authority_level=data.authority_level.strip() if data.authority_level else None,
        document_id=data.document_id.strip() if data.document_id else None,
    )


@router.get("/documents", response_model=list[RAGDocumentOut])
def list_indexed_documents(
    domain: str | None = Query(default=None, max_length=100),
    current_user: User = Depends(get_current_user),
    store: SQLiteVectorStore = Depends(get_rag_store_dep),
) -> list[RAGDocumentOut]:
    """Lists all documents currently indexed in the RAG vector store."""
    _ = current_user
    docs = store.list_documents()
    results: list[RAGDocumentOut] = []
    for doc in docs:
        if domain and doc.get("domain") != domain:
            continue
        chunks = store.get_chunks_for_document(doc["document_id"])
        try:
            extra = json.loads(doc.get("extra_meta") or "{}")
        except (json.JSONDecodeError, TypeError):
            extra = {}
        results.append(
            RAGDocumentOut(
                document_id=doc["document_id"],
                title=doc["title"],
                domain=doc["domain"],
                jurisdiction=doc["jurisdiction"],
                document_type=extra.get("document_type", "synthetic_educational" if doc.get("is_synthetic", 1) else "unknown"),
                issuing_authority=extra.get("issuing_authority", ""),
                author=extra.get("author", "UNKNOWN"),
                publisher=extra.get("publisher", "UNKNOWN"),
                source_url=extra.get("source_url", ""),
                source_location=extra.get("source_location", ""),
                verification_status=extra.get("verification_status", "SYNTHETIC" if doc.get("is_synthetic", 1) else "UNVERIFIED"),
                ingestion_permission=extra.get("ingestion_permission", "UNVERIFIED"),
                processing_permission=extra.get("processing_permission", "UNVERIFIED"),
                indexing_permission=extra.get("indexing_permission", "UNVERIFIED"),
                copyright_status=extra.get("copyright_status", "UNVERIFIED"),
                license_status=extra.get("license_status", "UNKNOWN"),
                publication_date=extra.get("publication_date"),
                publication_year=extra.get("publication_year"),
                edition=extra.get("edition"),
                source_type=doc["source_type"],
                authority_level=doc["authority_level"],
                is_synthetic=bool(doc.get("is_synthetic", 1)),
                document_hash=doc.get("document_hash", ""),
                ingestion_ts=doc.get("ingestion_ts", ""),
                chunk_count=len(chunks),
            )
        )
    return results


@router.get("/status", response_model=RAGStatusOut)
def get_rag_status(
    current_user: User = Depends(require_role(ROLE_ADMIN)),
    settings: RAGSettings = Depends(get_rag_settings_dep),
    store: SQLiteVectorStore = Depends(get_rag_store_dep),
) -> RAGStatusOut:
    """Returns safe operational status for the RAG engine without leaking secrets."""
    _ = current_user
    index_meta = store.get_index_metadata()
    stored_model = index_meta.get("model") if index_meta else None
    stored_dim = index_meta.get("dimension") if index_meta else None
    stored_provider = index_meta.get("provider") if index_meta else None

    index_compatible = True
    expected_dim = settings.effective_embedding_dimension
    expected_model = settings.effective_embedding_model
    expected_provider = settings.effective_embedding_provider

    if stored_dim is not None and (
        stored_dim != expected_dim
        or (stored_model and stored_model != expected_model)
        or (stored_provider and stored_provider != expected_provider)
    ):
        index_compatible = False

    document_count = store.document_count()
    chunk_count = store.chunk_count()
    index_ready = document_count > 0 and chunk_count > 0
    mode = settings.rag_mode
    if mode in ("mock", "real", "local") and (not index_compatible or not index_ready):
        mode = "unavailable"

    return RAGStatusOut(
        rag_enabled=settings.RAG_ENABLED,
        rag_available=settings.is_configured and index_compatible and index_ready,
        rag_mode=mode,
        is_mock=settings.is_mock_provider and settings.RAG_ENABLED,
        unavailable_reason=settings.unavailable_reason
        or (
            None
            if index_compatible and index_ready
            else (
                f"Incompatible index ({stored_model}, {stored_dim}d); "
                f"expected ({expected_model}, {expected_dim}d). Use a backed-up re-index."
                if not index_compatible
                else "Vector index is empty. Index reviewed documents before retrieval."
            )
        ),
        embedding_provider=expected_provider,
        embedding_model=expected_model,
        embedding_dimension=expected_dim,
        hybrid_enabled=settings.RAG_HYBRID_ENABLED,
        document_count=document_count,
        chunk_count=chunk_count,
        index_compatible=index_compatible,
        index_provider=stored_provider,
        index_model=stored_model,
        index_dimension=stored_dim,
        index_identity=index_meta.get("model_identity") if index_meta else None,
    )


# ---------------------------------------------------------------------------
# Administrative Ingestion & Document Management Endpoints (Admin Only)
# ---------------------------------------------------------------------------


@router.post("/admin/seed", response_model=IngestionReport)
async def admin_seed_corpus(
    force: bool = Query(default=False),
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    settings: RAGSettings = Depends(get_rag_settings_dep),
    store: SQLiteVectorStore = Depends(get_rag_store_dep),
) -> IngestionReport:
    """Admin-only endpoint to ingest the bundled synthetic educational corpus."""
    _ = current_admin
    if not settings.is_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=settings.unavailable_reason or "RAG is not configured.",
        )
    if not _CORPUS_DIR.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bundled legal corpus directory not found.",
        )

    try:
        provider = get_embedding_provider(settings)
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    ingestor = DocumentIngestor(
        store=store,
        embedding_provider=provider,
        chunk_size=settings.RAG_CHUNK_SIZE,
        chunk_overlap=settings.RAG_CHUNK_OVERLAP,
    )
    return await ingestor.ingest_directory(_CORPUS_DIR, force_reingest=force)


@router.post("/admin/ingest", response_model=IngestionReport)
async def admin_ingest_text(
    data: RAGIngestTextIn,
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    settings: RAGSettings = Depends(get_rag_settings_dep),
    store: SQLiteVectorStore = Depends(get_rag_store_dep),
) -> IngestionReport:
    """Admin-only endpoint to ingest a validated educational document payload."""
    _ = current_admin
    if not _DOC_ID_PATTERN.match(data.document_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="document_id must contain only alphanumeric characters, hyphens, or underscores.",
        )
    cleaned_text = data.text.strip()
    if not cleaned_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Document text cannot be empty or whitespace-only.",
        )
    if not settings.is_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=settings.unavailable_reason or "RAG is not configured.",
        )

    try:
        provider = get_embedding_provider(settings)
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    audit_event("admin_rag_ingest", "attempt", document_id=data.document_id)
    ingestor = DocumentIngestor(
        store=store,
        embedding_provider=provider,
        chunk_size=settings.RAG_CHUNK_SIZE,
        chunk_overlap=settings.RAG_CHUNK_OVERLAP,
    )
    return await ingestor.ingest_text(
        document_id=data.document_id,
        title=data.title.strip(),
        text=cleaned_text,
        description=data.description.strip(),
        domain=data.domain.strip() or "contract_law",
        force_reingest=data.force_reingest,
    )


@router.post("/admin/inventory/{document_id}/ingest", response_model=IngestionReport)
async def admin_ingest_verified_inventory_pdf(
    document_id: str,
    data: RAGIngestInventoryPdfIn,
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    settings: RAGSettings = Depends(get_rag_settings_dep),
    store: SQLiteVectorStore = Depends(get_rag_store_dep),
) -> IngestionReport:
    """Ingest a reviewed, permitted, verified Pakistani source with page provenance."""
    _ = current_admin
    if not _DOC_ID_PATTERN.fullmatch(document_id):
        raise HTTPException(status_code=422, detail="Invalid document ID.")
    try:
        inventory = json.loads(_LEGAL_INVENTORY.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail="Legal source inventory is unavailable.") from exc
    row = next((item for item in inventory.get("documents", []) if item.get("document_id") == document_id), None)
    if row is None or not row.get("present_on_disk"):
        raise HTTPException(status_code=404, detail="Inventory source is missing.")
    if not is_pakistani_corpus_eligible(row):
        raise HTTPException(
            status_code=409,
            detail="Source is not verified and permitted for the Pakistani-law corpus.",
        )
    source = (_LEGAL_RAW_DIR / row["relative_path"]).resolve()
    if _LEGAL_RAW_DIR.resolve() not in source.parents or file_sha256(source) != row.get("sha256"):
        raise HTTPException(status_code=409, detail="Source path or SHA-256 no longer matches inventory.")
    extracted_dir = _LEGAL_PROCESSED_DIR / document_id
    try:
        manifest = json.loads((extracted_dir / "manifest.json").read_text(encoding="utf-8"))
        page_rows = [
            json.loads(line)
            for line in (extracted_dir / "pages.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=409, detail="PDF has not been successfully extracted.") from exc
    if manifest.get("source_sha256") != row.get("sha256") or not page_rows:
        raise HTTPException(status_code=409, detail="Extraction output is stale or incomplete.")
    if not settings.is_configured:
        raise HTTPException(status_code=503, detail=settings.unavailable_reason or "RAG is not configured.")
    try:
        provider = get_embedding_provider(settings)
        ingestor = DocumentIngestor(
            store=store,
            embedding_provider=provider,
            chunk_size=settings.RAG_CHUNK_SIZE,
            chunk_overlap=settings.RAG_CHUNK_OVERLAP,
        )
        return await ingestor.ingest_extracted_pages(
            document_id=document_id,
            title=row.get("title") or row["filename"],
            pages=page_rows,
            classification=row,
            source_sha256=row["sha256"],
            force_reingest=data.force_reingest,
        )
    except (EmbeddingError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete("/admin/documents/{document_id}")
def admin_delete_document(
    document_id: str,
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    store: SQLiteVectorStore = Depends(get_rag_store_dep),
) -> dict[str, Any]:
    """Admin-only endpoint to delete a document and its indexed chunks."""
    _ = current_admin
    if not _DOC_ID_PATTERN.match(document_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid document_id format.",
        )
    deleted = store.delete_document(document_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found in RAG index.",
        )
    audit_event("admin_rag_delete", "success", document_id=document_id)
    return {"deleted": True, "document_id": document_id}
