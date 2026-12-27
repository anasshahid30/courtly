"""
Courtly RAG — Document Ingestion Pipeline.

Responsibility:
  - Load text documents from the filesystem.
  - Clean and chunk them.
  - Generate embeddings.
  - Persist to the vector store with full metadata.
  - Report exactly what happened.

Design:
  - Idempotent: same document can be ingested multiple times safely.
  - Per-document hashing: skip unchanged documents (content-addressed).
  - Per-document error isolation: one bad document does not corrupt others.
  - Returns a detailed IngestionReport for all callers.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.rag.chunker import _make_chunk_id, chunk_document, clean_text
from app.core.rag.embeddings import EmbeddingError, EmbeddingProvider, get_embedding_provider
from app.core.rag.models import AuthorityLevel, DocumentMetadata, IngestionReport, SourceType
from app.core.rag.store import SQLiteVectorStore, get_vector_store

logger = logging.getLogger(__name__)


# ── Supported file extensions ─────────────────────────────────────────────────

SUPPORTED_EXTENSIONS = {".txt", ".md"}


# ── Document loader ───────────────────────────────────────────────────────────

def load_document_text(path: Path) -> str | None:
    """
    Reads a text or Markdown file and returns its content.
    Returns None if the file is empty or unreadable.
    """
    if not path.exists() or not path.is_file():
        return None
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        return None
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, PermissionError) as exc:
        logger.warning("Cannot read %s: %s", path, exc)
        return None


def _document_title(path: Path, text: str) -> str:
    """Use a Markdown source's own H1 for citations when present."""
    if path.suffix.lower() == ".md":
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                return stripped[2:].strip() or path.stem
    return path.stem.replace("_", " ").replace("-", " ").title()


def document_hash(text: str) -> str:
    """SHA-256 of normalised document content for change detection."""
    normalised = clean_text(text)
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


# ── Metadata builder ──────────────────────────────────────────────────────────

def build_metadata(
    document_id: str,
    title: str,
    *,
    description: str = "",
    domain: str = "contract_law",
    section: str | None = None,
    extra: dict[str, Any] | None = None,
    embedding_model: str = "",
    doc_hash: str = "",
) -> DocumentMetadata:
    """Creates DocumentMetadata for a synthetic educational document."""
    extra = extra or {}
    return DocumentMetadata(
        document_id=document_id,
        title=title,
        description=description,
        domain=domain,
        jurisdiction=extra.get("jurisdiction", "educational_synthetic"),
        source_type=SourceType.SYNTHETIC_EDUCATIONAL,
        authority_level=AuthorityLevel.NON_AUTHORITATIVE,
        is_synthetic=True,
        synthetic_disclaimer=(
            "SYNTHETIC EDUCATIONAL MATERIAL — NOT AN ACTUAL LEGAL AUTHORITY. "
            "This document is a fictional educational resource produced for Courtly. "
            "It does not constitute legal advice and must not be cited as authority."
        ),
        section=section,
        document_hash=doc_hash,
        ingestion_timestamp=datetime.now(UTC).isoformat(),
        embedding_model=embedding_model,
        source_hash=doc_hash,
        **{
            k: v
            for k, v in extra.items()
            if k in DocumentMetadata.model_fields and k != "jurisdiction"
        },
    )


# ── Corpus discovery ──────────────────────────────────────────────────────────

def discover_documents(corpus_dir: Path) -> list[Path]:
    """
    Returns all supported document files in corpus_dir, sorted alphabetically.
    Does not recurse into subdirectories.
    """
    if not corpus_dir.exists() or not corpus_dir.is_dir():
        return []
    files = [
        f for f in corpus_dir.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    return sorted(files)


# ── Ingestion pipeline ────────────────────────────────────────────────────────

class DocumentIngestor:
    """
    Runs the full ingestion pipeline for a list of files.

    Usage:
        ingestor = DocumentIngestor()
        report = await ingestor.ingest_directory(Path("app/data/legal_corpus"))
    """

    def __init__(
        self,
        store: SQLiteVectorStore | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        chunk_size: int = 800,
        chunk_overlap: int = 100,
    ) -> None:
        self._store = store or get_vector_store()
        self._embedding_provider = embedding_provider or get_embedding_provider()
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    async def ingest_text_document(
        self,
        *,
        document_id: str,
        title: str,
        text: str,
        description: str,
        domain: str = "contract_law",
        extra: dict[str, Any] | None = None,
        force_reingest: bool = False,
    ) -> IngestionReport:
        """Incrementally index one canonical text document with explicit metadata."""
        report = IngestionReport(documents_discovered=1)
        await self._ingest_string(
            document_id=document_id,
            title=title,
            text=text,
            description=description,
            domain=domain,
            report=report,
            extra=extra,
            force_reingest=force_reingest,
        )
        return report

    async def ingest_directory(
        self,
        corpus_dir: Path,
        force_reingest: bool = False,
    ) -> IngestionReport:
        """
        Ingests all supported documents in corpus_dir.
        Returns a detailed IngestionReport.
        """
        report = IngestionReport()
        files = discover_documents(corpus_dir)
        report.documents_discovered = len(files)

        stored_model, stored_dim = self._store.get_index_embedding_info()
        if stored_dim is not None and (
            stored_dim != self._embedding_provider.dimension
            or (stored_model and stored_model != self._embedding_provider.model_name)
        ):
            if force_reingest:
                logger.info(
                    "Clearing incompatible RAG index (%s, %sd) before re-ingesting with %s (%sd).",
                    stored_model,
                    stored_dim,
                    self._embedding_provider.model_name,
                    self._embedding_provider.dimension,
                )
                self._store.backup_database()
                self._store.clear_all()
            else:
                raise RuntimeError(
                    f"Incompatible vector index: stored '{stored_model}' ({stored_dim}d), "
                    f"active '{self._embedding_provider.model_name}' "
                    f"({self._embedding_provider.dimension}d). Re-ingest with --force."
                )

        for path in files:
            try:
                await self._ingest_file(path, report, force_reingest=force_reingest)
            except Exception as exc:  # noqa: BLE001
                report.documents_failed += 1
                report.add_error(f"{path.name}: {exc}")
                logger.error("Ingestion failed for %s: %s", path, exc)

        return report

    async def ingest_file(
        self,
        path: Path,
        force_reingest: bool = False,
    ) -> IngestionReport:
        """Ingests a single file. Returns a one-document IngestionReport."""
        report = IngestionReport()
        report.documents_discovered = 1
        try:
            await self._ingest_file(path, report, force_reingest=force_reingest)
        except Exception as exc:  # noqa: BLE001
            report.documents_failed += 1
            report.add_error(f"{path.name}: {exc}")
        return report

    async def ingest_text(
        self,
        document_id: str,
        title: str,
        text: str,
        *,
        description: str = "",
        domain: str = "contract_law",
        force_reingest: bool = False,
    ) -> IngestionReport:
        """
        Ingests a document from an in-memory string.
        Used by tests and by the seed command.
        """
        report = IngestionReport()
        report.documents_discovered = 1
        try:
            await self._ingest_string(
                document_id=document_id,
                title=title,
                text=text,
                description=description,
                domain=domain,
                report=report,
                force_reingest=force_reingest,
            )
        except Exception as exc:  # noqa: BLE001
            report.documents_failed += 1
            report.add_error(f"{document_id}: {exc}")
        return report

    async def ingest_extracted_pages(
        self,
        *,
        document_id: str,
        title: str,
        pages: list[dict[str, Any]],
        classification: dict[str, Any],
        source_sha256: str,
        force_reingest: bool = False,
    ) -> IngestionReport:
        """Index extracted PDF pages only after strict permission checks."""
        from app.core.legal_inventory import (
            is_noncommercial_licensed_secondary_eligible,
            is_pakistani_corpus_eligible,
        )

        is_pakistani_primary_or_secondary = is_pakistani_corpus_eligible(classification)
        is_licensed_secondary = is_noncommercial_licensed_secondary_eligible(classification)
        if not (is_pakistani_primary_or_secondary or is_licensed_secondary):
            raise ValueError(
                "Document is not eligible for RAG ingestion: verify either the reviewed Pakistani-source "
                "requirements or the separate noncommercial licensed-secondary-source requirements."
            )
        if not pages or any(not isinstance(page.get("page_number"), int) for page in pages):
            raise ValueError("Extracted pages must include original integer page numbers.")

        report = IngestionReport(documents_discovered=1)
        content_hash = source_sha256
        if self._store.get_document_hash(document_id) == content_hash and not force_reingest:
            report.documents_skipped = 1
            report.duplicates_detected = 1
            report.documents.append({"id": document_id, "title": title, "status": "skipped_duplicate"})
            return report
        duplicate = self._store.find_document_by_hash(content_hash)
        if duplicate and duplicate["document_id"] != document_id and not force_reingest:
            report.documents_skipped = 1
            report.duplicates_detected = 1
            report.documents.append({
                "id": document_id,
                "title": title,
                "status": "duplicate_content",
                "duplicate_of": duplicate["document_id"],
            })
            return report

        category = classification["source_category"]
        primary = category in {
            "PAKISTANI_LEGISLATION", "PAKISTANI_RULES_REGULATIONS", "PAKISTANI_CASE_LAW"
        }
        source_type = SourceType.PRIMARY_AUTHORITY if primary else SourceType.SECONDARY_EDUCATIONAL
        authority_map = {
            "PRIMARY_AUTHORITY": AuthorityLevel.BINDING,
            "SECONDARY_SOURCE": AuthorityLevel.SECONDARY,
            "EDUCATIONAL_MATERIAL": AuthorityLevel.SECONDARY,
            "UNVERIFIED": None,
        }
        authority = authority_map.get(classification.get("authority_level"))
        if is_licensed_secondary:
            authority = AuthorityLevel.PERSUASIVE
        if authority is None:
            raise ValueError("A reviewed authority level is required before ingestion.")
        metadata = DocumentMetadata(
            document_id=document_id,
            title=title,
            description="Locally extracted legal PDF; page-level source references retained.",
            domain=classification.get("domain", "contract_law"),
            jurisdiction=classification["jurisdiction"],
            source_type=source_type,
            authority_level=authority,
            is_synthetic=False,
            synthetic_disclaimer="",
            document_type=classification.get("document_type", "UNKNOWN"),
            issuing_authority=classification.get("issuing_authority", "UNKNOWN"),
            author=classification.get("author", "UNKNOWN"),
            publisher=classification.get("publisher", "UNKNOWN"),
            source_url=classification.get("source_url", ""),
            source_location=classification.get("relative_path", ""),
            source_provenance_status=classification.get("source_provenance_status", "UNVERIFIED"),
            verification_status=classification.get("verification_status", "UNVERIFIED"),
            ingestion_permission=classification.get("ingestion_permission", "UNVERIFIED"),
            processing_permission=classification.get("processing_permission", "UNVERIFIED"),
            indexing_permission=classification.get("indexing_permission", "UNVERIFIED"),
            training_permission=classification.get("training_permission", "UNVERIFIED"),
            redistribution_permission=classification.get("redistribution_permission", "UNVERIFIED"),
            commercial_use=classification.get("commercial_use", "UNKNOWN"),
            copyright_status=classification.get("copyright_status", "UNVERIFIED"),
            license_status=classification.get("license_status", "UNKNOWN"),
            license_url=classification.get("license_url", ""),
            attribution_requirement=classification.get("attribution_requirement", ""),
            publication_date=classification.get("publication_date"),
            publication_year=classification.get("publication_year"),
            edition=classification.get("edition"),
            classification_notes=classification.get("classification_notes", ""),
            document_hash=content_hash,
            ingestion_timestamp=datetime.now(UTC).isoformat(),
            embedding_model=self._embedding_provider.model_name,
        )

        chunks = []
        sequence = 0
        for page in pages:
            page_text = str(page.get("text", ""))
            page_number = page["page_number"]
            page_metadata = metadata.model_copy(update={
                "page_number": page_number,
                "source_location": page.get("source_location") or metadata.source_location,
            })
            for chunk in chunk_document(
                page_text,
                page_metadata,
                chunk_size=self._chunk_size,
                chunk_overlap=self._chunk_overlap,
            ):
                chunk.sequence = sequence
                chunk.chunk_id = _make_chunk_id(document_id, sequence)
                chunk.metadata.page_number = page_number
                chunks.append(chunk)
                sequence += 1
        if not chunks:
            report.documents_skipped = 1
            report.add_error(f"{document_id}: extraction produced no non-empty chunks.")
            return report

        vectors = await self._embedding_provider.embed_documents([chunk.text for chunk in chunks])
        if len(vectors) != len(chunks):
            raise RuntimeError("Embedding count mismatch for extracted PDF pages.")
        stored_model, stored_dim = self._store.get_index_embedding_info()
        if stored_dim is not None and (
            stored_dim != self._embedding_provider.dimension
            or (stored_model and stored_model != self._embedding_provider.model_name)
        ):
            if not force_reingest:
                raise RuntimeError(
                    f"Incompatible vector index: stored '{stored_model}' ({stored_dim}d), "
                    "active provider differs; use a backed-up forced re-index."
                )
            self._store.backup_database()
            self._store.clear_all()

        self._store.upsert_document(metadata)
        created = 0
        updated = 0
        for chunk, vector in zip(chunks, vectors):
            if self._store.upsert_chunk(chunk, vector):
                created += 1
            else:
                updated += 1
        self._store.delete_chunks_after_sequence(document_id, len(chunks) - 1)
        self._store.set_index_metadata(
            provider=self._embedding_provider.provider_name,
            model=self._embedding_provider.model_name,
            dimension=self._embedding_provider.dimension,
            model_identity=self._embedding_provider.model_identity,
        )
        report.documents_processed = 1
        report.chunks_created = created
        report.chunks_updated = updated
        report.documents.append({
            "id": document_id,
            "title": title,
            "status": "ingested",
            "chunks": len(chunks),
            "pages": len({chunk.metadata.page_number for chunk in chunks}),
        })
        return report

    # ── Internal ──────────────────────────────────────────────────────────

    async def _ingest_file(
        self,
        path: Path,
        report: IngestionReport,
        force_reingest: bool = False,
    ) -> None:
        raw = load_document_text(path)
        if raw is None:
            report.documents_skipped += 1
            return
        if not raw.strip():
            report.documents_skipped += 1
            report.add_error(f"{path.name}: empty document, skipped.")
            return

        document_id = path.stem  # filename without extension = stable ID
        await self._ingest_string(
            document_id=document_id,
            title=_document_title(path, raw),
            text=raw,
            description=f"Loaded from {path.name}",
            domain="contract_law",
            extra={
                "author": "UNKNOWN (individual author is not stated)",
                "publisher": "UNKNOWN",
                "source_location": path.name,
                "copyright_status": "UNVERIFIED",
                "license_status": "UNKNOWN",
                "processing_permission": "NOT_APPLICABLE_SYNTHETIC",
                "indexing_permission": "NOT_APPLICABLE_SYNTHETIC",
            },
            report=report,
            force_reingest=force_reingest,
        )

    async def _ingest_string(
        self,
        document_id: str,
        title: str,
        text: str,
        description: str,
        domain: str,
        report: IngestionReport,
        extra: dict[str, Any] | None = None,
        force_reingest: bool = False,
    ) -> None:
        # 1. Hash the content
        content_hash = document_hash(text)

        # 2. Check for unchanged document
        stored_hash = self._store.get_document_hash(document_id)
        if stored_hash == content_hash and not force_reingest:
            report.documents_skipped += 1
            report.duplicates_detected += 1
            report.documents.append({"id": document_id, "title": title, "status": "skipped_duplicate"})
            return
        duplicate = self._store.find_document_by_hash(content_hash)
        case_scoped = bool((extra or {}).get("case_id"))
        if duplicate and duplicate["document_id"] != document_id and not force_reingest and not case_scoped:
            report.documents_skipped += 1
            report.duplicates_detected += 1
            report.documents.append({
                "id": document_id,
                "title": title,
                "status": "duplicate_content",
                "duplicate_of": duplicate["document_id"],
            })
            return

        # 3. Build metadata
        metadata = build_metadata(
            document_id=document_id,
            title=title,
            description=description,
            domain=domain,
            extra=extra,
            embedding_model=self._embedding_provider.model_name,
            doc_hash=content_hash,
        )

        # 4. Chunk the document
        chunks = chunk_document(
            text=text,
            metadata=metadata,
            chunk_size=self._chunk_size,
            chunk_overlap=self._chunk_overlap,
        )
        if not chunks:
            report.documents_skipped += 1
            report.add_error(f"{document_id}: produced no chunks, skipped.")
            return

        # 5. Generate embeddings in a single batch
        try:
            vectors = await self._embedding_provider.embed_documents([c.text for c in chunks])
        except EmbeddingError as exc:
            raise RuntimeError(f"Embedding failed for {document_id}: {exc}") from exc

        if len(vectors) != len(chunks):
            raise RuntimeError(
                f"Embedding count mismatch for {document_id}: "
                f"expected {len(chunks)}, got {len(vectors)}."
            )

        # 6. Check index compatibility before persisting document metadata
        stored_model, stored_dim = self._store.get_index_embedding_info()
        if stored_dim is not None and (
            stored_dim != self._embedding_provider.dimension
            or (stored_model and stored_model != self._embedding_provider.model_name)
        ):
            if force_reingest:
                self._store.backup_database()
                self._store.clear_all()
            else:
                raise RuntimeError(
                    f"Incompatible vector index: stored '{stored_model}' ({stored_dim}d), "
                    f"active '{self._embedding_provider.model_name}' "
                    f"({self._embedding_provider.dimension}d). Re-ingest with --force."
                )

        # 7. Persist document, chunks, and index metadata
        self._store.upsert_document(metadata)

        new_chunks = 0
        updated_chunks = 0
        for chunk, vector in zip(chunks, vectors):
            is_new = self._store.upsert_chunk(chunk, vector)
            if is_new:
                new_chunks += 1
            else:
                updated_chunks += 1
        self._store.delete_chunks_after_sequence(document_id, len(chunks) - 1)

        self._store.set_index_metadata(
            provider=self._embedding_provider.provider_name,
            model=self._embedding_provider.model_name,
            dimension=self._embedding_provider.dimension,
            model_identity=self._embedding_provider.model_identity,
        )

        report.documents_processed += 1
        report.chunks_created += new_chunks
        report.chunks_updated += updated_chunks
        report.documents.append({
            "id": document_id,
            "title": title,
            "status": "ingested",
            "chunks": len(chunks),
            "new_chunks": new_chunks,
            "updated_chunks": updated_chunks,
        })
        logger.info(
            "Ingested %s: %d chunks (%d new, %d updated)",
            document_id, len(chunks), new_chunks, updated_chunks,
        )
