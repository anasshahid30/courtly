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

from app.core.rag.chunker import chunk_document, clean_text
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
        jurisdiction="educational_synthetic",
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
        **{k: v for k, v in extra.items() if hasattr(DocumentMetadata, k)},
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

    async def ingest_directory(self, corpus_dir: Path) -> IngestionReport:
        """
        Ingests all supported documents in corpus_dir.
        Returns a detailed IngestionReport.
        """
        report = IngestionReport()
        files = discover_documents(corpus_dir)
        report.documents_discovered = len(files)

        for path in files:
            try:
                await self._ingest_file(path, report)
            except Exception as exc:  # noqa: BLE001
                report.documents_failed += 1
                report.add_error(f"{path.name}: {exc}")
                logger.error("Ingestion failed for %s: %s", path, exc)

        return report

    async def ingest_file(self, path: Path) -> IngestionReport:
        """Ingests a single file. Returns a one-document IngestionReport."""
        report = IngestionReport()
        report.documents_discovered = 1
        try:
            await self._ingest_file(path, report)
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

    # ── Internal ──────────────────────────────────────────────────────────

    async def _ingest_file(self, path: Path, report: IngestionReport) -> None:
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
            title=path.stem.replace("_", " ").replace("-", " ").title(),
            text=raw,
            description=f"Loaded from {path.name}",
            domain="contract_law",
            report=report,
        )

    async def _ingest_string(
        self,
        document_id: str,
        title: str,
        text: str,
        description: str,
        domain: str,
        report: IngestionReport,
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

        # 3. Build metadata
        metadata = build_metadata(
            document_id=document_id,
            title=title,
            description=description,
            domain=domain,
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
            vectors = await self._embedding_provider.embed([c.text for c in chunks])
        except EmbeddingError as exc:
            raise RuntimeError(f"Embedding failed for {document_id}: {exc}") from exc

        if len(vectors) != len(chunks):
            raise RuntimeError(
                f"Embedding count mismatch for {document_id}: "
                f"expected {len(chunks)}, got {len(vectors)}."
            )

        # 6. Persist document and chunks
        self._store.upsert_document(metadata)

        new_chunks = 0
        updated_chunks = 0
        for chunk, vector in zip(chunks, vectors):
            is_new = self._store.upsert_chunk(chunk, vector)
            if is_new:
                new_chunks += 1
            else:
                updated_chunks += 1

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
