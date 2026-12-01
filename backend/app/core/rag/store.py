"""
Courtly RAG — SQLite Vector Store.

Persists document chunks and their embedding vectors in a dedicated SQLite
database (separate from the application's main courtly.db).

The store uses pure-Python cosine similarity computed with the standard `math`
library — no numpy, no FAISS, no external ML runtime required.

Design:
  - Two tables: rag_documents (document-level metadata) and rag_chunks
    (chunk text + serialised vector + per-chunk metadata).
  - Vectors are stored as JSON arrays of floats (compact, portable).
  - Cosine similarity computed entirely in Python at query time.
  - For the current corpus size (dozens of educational documents, hundreds
    of chunks) this is fast enough. If the corpus grows to tens of thousands
    of chunks, an ANN index can be bolted on without changing the interface.
  - Deduplication uses stable chunk_id (document_id + sequence number hash).
  - Re-ingestion updates existing rows rather than inserting duplicates.
"""

from __future__ import annotations

import json
import math
import sqlite3
import threading
from pathlib import Path
from typing import Any

from app.core.rag.models import DocumentChunk, DocumentMetadata


class VectorStoreError(Exception):
    """Raised on unrecoverable vector store errors."""


# ── DDL ───────────────────────────────────────────────────────────────────────

_CREATE_DOCUMENTS_TABLE = """
CREATE TABLE IF NOT EXISTS rag_documents (
    document_id      TEXT PRIMARY KEY,
    title            TEXT NOT NULL,
    domain           TEXT NOT NULL DEFAULT 'contract_law',
    jurisdiction     TEXT NOT NULL DEFAULT 'educational_synthetic',
    source_type      TEXT NOT NULL DEFAULT 'synthetic_educational',
    authority_level  TEXT NOT NULL DEFAULT 'non_authoritative',
    is_synthetic     INTEGER NOT NULL DEFAULT 1,
    document_hash    TEXT NOT NULL DEFAULT '',
    ingestion_ts     TEXT NOT NULL DEFAULT '',
    extra_meta       TEXT NOT NULL DEFAULT '{}'
);
"""

_CREATE_CHUNKS_TABLE = """
CREATE TABLE IF NOT EXISTS rag_chunks (
    chunk_id         TEXT PRIMARY KEY,
    document_id      TEXT NOT NULL REFERENCES rag_documents(document_id) ON DELETE CASCADE,
    sequence         INTEGER NOT NULL,
    text             TEXT NOT NULL,
    vector           TEXT NOT NULL,          -- JSON array of floats
    section          TEXT,
    page_number      INTEGER,
    embedding_model  TEXT NOT NULL DEFAULT '',
    extra_meta       TEXT NOT NULL DEFAULT '{}',
    UNIQUE(document_id, sequence)
);
"""

_CREATE_CHUNK_IDX = "CREATE INDEX IF NOT EXISTS idx_rag_chunks_doc ON rag_chunks(document_id);"
_CREATE_DOC_HASH_IDX = "CREATE INDEX IF NOT EXISTS idx_rag_doc_hash ON rag_documents(document_hash);"


class SQLiteVectorStore:
    """
    Thread-safe persistent vector store backed by a dedicated SQLite file.

    Thread safety: SQLite connections cannot be shared across threads; each
    thread gets its own connection via threading.local().
    """

    def __init__(self, db_path: str = "./courtly_rag.db") -> None:
        self._db_path = str(Path(db_path).resolve())
        self._local = threading.local()
        # Initialise schema on the calling thread's connection
        self._init_schema()

    # ── Connection management ─────────────────────────────────────────────

    def _get_conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn") or self._local.conn is None:
            conn = sqlite3.connect(self._db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            self._local.conn = conn
        return self._local.conn

    def _init_schema(self) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(_CREATE_DOCUMENTS_TABLE)
            conn.execute(_CREATE_CHUNKS_TABLE)
            conn.execute(_CREATE_CHUNK_IDX)
            conn.execute(_CREATE_DOC_HASH_IDX)

    # ── Document operations ───────────────────────────────────────────────

    def document_exists(self, document_id: str) -> bool:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT 1 FROM rag_documents WHERE document_id = ?", (document_id,)
        ).fetchone()
        return row is not None

    def get_document_hash(self, document_id: str) -> str | None:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT document_hash FROM rag_documents WHERE document_id = ?",
            (document_id,),
        ).fetchone()
        return row["document_hash"] if row else None

    def upsert_document(self, metadata: DocumentMetadata) -> None:
        conn = self._get_conn()
        extra = {
            k: v
            for k, v in metadata.model_dump().items()
            if k not in {
                "document_id", "title", "domain", "jurisdiction",
                "source_type", "authority_level", "is_synthetic",
                "document_hash", "ingestion_timestamp",
            }
        }
        with conn:
            conn.execute(
                """
                INSERT INTO rag_documents
                    (document_id, title, domain, jurisdiction, source_type,
                     authority_level, is_synthetic, document_hash, ingestion_ts, extra_meta)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    title=excluded.title,
                    domain=excluded.domain,
                    jurisdiction=excluded.jurisdiction,
                    source_type=excluded.source_type,
                    authority_level=excluded.authority_level,
                    is_synthetic=excluded.is_synthetic,
                    document_hash=excluded.document_hash,
                    ingestion_ts=excluded.ingestion_ts,
                    extra_meta=excluded.extra_meta
                """,
                (
                    metadata.document_id,
                    metadata.title,
                    metadata.domain,
                    metadata.jurisdiction,
                    metadata.source_type,
                    metadata.authority_level,
                    1 if metadata.is_synthetic else 0,
                    metadata.document_hash,
                    metadata.ingestion_timestamp,
                    json.dumps(extra),
                ),
            )

    def delete_document(self, document_id: str) -> bool:
        """Deletes a document and all its chunks (CASCADE). Returns True if found."""
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT 1 FROM rag_documents WHERE document_id = ?", (document_id,)
        )
        if not cur.fetchone():
            return False
        with conn:
            conn.execute(
                "DELETE FROM rag_documents WHERE document_id = ?", (document_id,)
            )
        return True

    def list_documents(self) -> list[dict[str, Any]]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT document_id, title, domain, jurisdiction, source_type, "
            "authority_level, is_synthetic, document_hash, ingestion_ts "
            "FROM rag_documents ORDER BY title"
        ).fetchall()
        return [dict(r) for r in rows]

    def document_count(self) -> int:
        conn = self._get_conn()
        return conn.execute("SELECT COUNT(*) FROM rag_documents").fetchone()[0]

    def chunk_count(self) -> int:
        conn = self._get_conn()
        return conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]

    # ── Chunk operations ──────────────────────────────────────────────────

    def upsert_chunk(self, chunk: DocumentChunk, vector: list[float]) -> bool:
        """
        Inserts or updates a chunk.
        Returns True if a new chunk was created, False if updated.
        """
        conn = self._get_conn()
        existing = conn.execute(
            "SELECT 1 FROM rag_chunks WHERE chunk_id = ?", (chunk.chunk_id,)
        ).fetchone()
        is_new = existing is None

        with conn:
            conn.execute(
                """
                INSERT INTO rag_chunks
                    (chunk_id, document_id, sequence, text, vector, section,
                     page_number, embedding_model, extra_meta)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chunk_id) DO UPDATE SET
                    text=excluded.text,
                    vector=excluded.vector,
                    section=excluded.section,
                    page_number=excluded.page_number,
                    embedding_model=excluded.embedding_model,
                    extra_meta=excluded.extra_meta
                """,
                (
                    chunk.chunk_id,
                    chunk.document_id,
                    chunk.sequence,
                    chunk.text,
                    json.dumps(vector),
                    chunk.metadata.section,
                    chunk.metadata.page_number,
                    chunk.metadata.embedding_model,
                    json.dumps({"domain": chunk.metadata.domain}),
                ),
            )
        return is_new

    def get_chunks_for_document(self, document_id: str) -> list[dict[str, Any]]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT chunk_id, sequence, text, section, page_number "
            "FROM rag_chunks WHERE document_id = ? ORDER BY sequence",
            (document_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Retrieval ─────────────────────────────────────────────────────────

    def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: float = 0.0,
        domain: str | None = None,
        jurisdiction: str | None = None,
        source_type: str | None = None,
        authority_level: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Performs cosine-similarity search against all stored chunks.

        Metadata filters are applied before computing similarity to reduce work.
        Returns up to top_k results above score_threshold, sorted by score descending.
        """
        conn = self._get_conn()

        # Build JOIN query with optional metadata filters
        where_clauses: list[str] = []
        params: list[Any] = []

        if domain:
            where_clauses.append("d.domain = ?")
            params.append(domain)
        if jurisdiction:
            where_clauses.append("d.jurisdiction = ?")
            params.append(jurisdiction)
        if source_type:
            where_clauses.append("d.source_type = ?")
            params.append(source_type)
        if authority_level:
            where_clauses.append("d.authority_level = ?")
            params.append(authority_level)

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        sql = f"""
            SELECT
                c.chunk_id,
                c.document_id,
                c.sequence,
                c.text,
                c.vector,
                c.section,
                c.page_number,
                c.embedding_model,
                d.title,
                d.domain,
                d.jurisdiction,
                d.source_type,
                d.authority_level,
                d.is_synthetic,
                d.extra_meta as doc_extra
            FROM rag_chunks c
            JOIN rag_documents d ON c.document_id = d.document_id
            {where_sql}
        """
        rows = conn.execute(sql, params).fetchall()

        # Compute cosine similarity in Python
        scored: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            try:
                vec = json.loads(row["vector"])
            except (json.JSONDecodeError, TypeError):
                continue
            score = _cosine_similarity(query_vector, vec)
            if score >= score_threshold:
                scored.append((score, dict(row)))

        scored.sort(key=lambda x: x[0], reverse=True)

        results: list[dict[str, Any]] = []
        for score, row in scored[:top_k]:
            row["similarity_score"] = score
            results.append(row)
        return results


# ── Cosine similarity ─────────────────────────────────────────────────────────

def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Pure-Python cosine similarity. Returns 0.0 on dimension mismatch or zero vectors."""
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


# ── Module-level store instance ───────────────────────────────────────────────

_store_instance: SQLiteVectorStore | None = None


def get_vector_store(db_path: str | None = None) -> SQLiteVectorStore:
    """Returns a module-level SQLiteVectorStore, creating it on first call."""
    global _store_instance
    if _store_instance is None:
        from app.core.rag.config import get_rag_settings
        path = db_path or get_rag_settings().VECTOR_STORE_PATH
        _store_instance = SQLiteVectorStore(db_path=path)
    return _store_instance
