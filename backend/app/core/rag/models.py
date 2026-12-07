"""
Courtly RAG — Pydantic schemas for chunks, retrieval results, and ingestion reports.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# ── Source / Authority Classification ────────────────────────────────────────


class SourceType:
    SYNTHETIC_EDUCATIONAL = "synthetic_educational"
    SECONDARY_EDUCATIONAL = "secondary_educational"
    PRIMARY_AUTHORITY = "primary_authority"


class AuthorityLevel:
    NON_AUTHORITATIVE = "non_authoritative"  # Synthetic / educational
    SECONDARY = "secondary"  # Textbook, commentary
    PERSUASIVE = "persuasive"  # Foreign jurisdictions, academic
    BINDING = "binding"  # Verified statute / judgment


# ── Document Metadata ─────────────────────────────────────────────────────────


class DocumentMetadata(BaseModel):
    """Metadata attached to every ingested document."""

    model_config = ConfigDict(frozen=False)

    document_id: str
    title: str
    description: str = ""
    domain: str = "contract_law"
    jurisdiction: str = "educational_synthetic"
    document_type: str = "synthetic_educational"
    issuing_authority: str = ""
    source_url: str = ""
    verification_status: str = "SYNTHETIC"
    ingestion_permission: str = "NOT_APPLICABLE_SYNTHETIC"
    classification_notes: str = ""
    source_type: str = SourceType.SYNTHETIC_EDUCATIONAL
    authority_level: str = AuthorityLevel.NON_AUTHORITATIVE
    is_synthetic: bool = True
    synthetic_disclaimer: str = (
        "SYNTHETIC EDUCATIONAL MATERIAL — NOT AN ACTUAL LEGAL AUTHORITY. "
        "This document is a fictional educational resource produced for Courtly. "
        "It does not constitute legal advice and must not be cited as authority."
    )
    section: str | None = None
    page_number: int | None = None
    effective_date: str | None = None
    publication_date: str | None = None
    document_hash: str = ""
    ingestion_timestamp: str = ""
    embedding_model: str = ""
    embedding_version: str = "1"


# ── Chunk ─────────────────────────────────────────────────────────────────────


class DocumentChunk(BaseModel):
    """A single retrieved-and-storable unit of a legal document."""

    model_config = ConfigDict(frozen=False)

    chunk_id: str
    document_id: str
    sequence: int  # Zero-indexed position within the document
    text: str
    metadata: DocumentMetadata


# ── Retrieval ─────────────────────────────────────────────────────────────────


class RetrievalResult(BaseModel):
    """A single retrieved passage with source attribution."""

    chunk_id: str
    document_id: str
    document_title: str
    passage: str
    section: str | None
    page_number: int | None
    jurisdiction: str
    document_type: str = "unknown"
    issuing_authority: str = ""
    source_url: str = ""
    verification_status: str = "UNVERIFIED"
    ingestion_permission: str = "UNVERIFIED"
    domain: str
    source_type: str
    authority_level: str
    is_synthetic: bool
    synthetic_disclaimer: str
    similarity_score: float
    source_reference: str  # Stable display reference, e.g. "Educational Note on Breach — §3"


class RetrievalResponse(BaseModel):
    """Container for a retrieval query result set."""

    query: str
    results: list[RetrievalResult]
    total_retrieved: int
    rag_available: bool
    rag_mode: str = "unknown"
    is_mock: bool = False
    unavailable_reason: str | None = None


# ── Ingestion ─────────────────────────────────────────────────────────────────


class IngestionReport(BaseModel):
    """Summary report returned after running the ingestion pipeline."""

    documents_discovered: int = 0
    documents_processed: int = 0
    documents_skipped: int = 0
    documents_failed: int = 0
    chunks_created: int = 0
    chunks_updated: int = 0
    duplicates_detected: int = 0
    errors: list[str] = Field(default_factory=list)
    documents: list[dict[str, Any]] = Field(default_factory=list)

    def add_error(self, msg: str) -> None:
        self.errors.append(msg)
