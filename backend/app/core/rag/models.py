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
    author: str = "UNKNOWN"
    publisher: str = "UNKNOWN"
    source_url: str = ""
    source_location: str = ""
    source_provenance_status: str = "UNVERIFIED"
    verification_status: str = "SYNTHETIC"
    ingestion_permission: str = "NOT_APPLICABLE_SYNTHETIC"
    processing_permission: str = "NOT_APPLICABLE_SYNTHETIC"
    indexing_permission: str = "NOT_APPLICABLE_SYNTHETIC"
    training_permission: str = "UNVERIFIED"
    redistribution_permission: str = "UNVERIFIED"
    commercial_use: str = "UNKNOWN"
    copyright_status: str = "UNVERIFIED"
    license_status: str = "UNKNOWN"
    license_url: str = ""
    attribution_requirement: str = ""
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
    case_id: str | None = None
    case_version: str | None = None
    level_number: int | None = None
    exhibit_id: str | None = None
    visibility: str = "student"
    permitted_roles: list[str] = Field(default_factory=list)
    evidence_status: str | None = None
    source_reference: str = ""
    source_hash: str = ""
    page_number: int | None = None
    effective_date: str | None = None
    publication_date: str | None = None
    publication_year: str | None = None
    edition: str | None = None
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
    license_url: str = ""
    attribution_requirement: str = ""
    training_permission: str = "UNVERIFIED"
    commercial_use: str = "UNKNOWN"
    source_provenance_status: str = "UNVERIFIED"
    publication_date: str | None = None
    publication_year: str | None = None
    edition: str | None = None
    domain: str
    source_type: str
    authority_level: str
    is_synthetic: bool
    synthetic_disclaimer: str
    similarity_score: float
    source_reference: str  # Stable display reference, e.g. "Educational Note on Breach — §3"
    case_id: str | None = None
    case_version: str | None = None
    level_number: int | None = None
    exhibit_id: str | None = None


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
