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
import re
import sqlite3
import threading
from collections import Counter
from datetime import UTC, datetime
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
_CREATE_INDEX_META_TABLE = """
CREATE TABLE IF NOT EXISTS rag_index_metadata (
    meta_key   TEXT PRIMARY KEY,
    meta_value TEXT NOT NULL
);
"""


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
            conn.execute(_CREATE_INDEX_META_TABLE)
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

    def find_document_by_hash(self, document_hash: str) -> dict[str, str] | None:
        """Find an already-indexed identical source by normalized content hash."""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT document_id, title FROM rag_documents WHERE document_hash = ? "
            "ORDER BY document_id LIMIT 1",
            (document_hash,),
        ).fetchone()
        return dict(row) if row else None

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
            "authority_level, is_synthetic, document_hash, ingestion_ts, extra_meta "
            "FROM rag_documents ORDER BY title"
        ).fetchall()
        return [dict(r) for r in rows]

    def document_count(self) -> int:
        conn = self._get_conn()
        return conn.execute("SELECT COUNT(*) FROM rag_documents").fetchone()[0]

    def chunk_count(self) -> int:
        conn = self._get_conn()
        return conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]

    def get_index_embedding_info(self) -> tuple[str | None, int | None]:
        """
        Returns (embedding_model, vector_dimension) for stored chunks,
        or (None, None) if the index is currently empty.
        """
        meta = self.get_index_metadata()
        if meta is not None and meta.get("dimension") is not None:
            return meta.get("model"), int(meta["dimension"])

        conn = self._get_conn()
        row = conn.execute(
            "SELECT embedding_model, vector FROM rag_chunks LIMIT 1"
        ).fetchone()
        if not row:
            return None, None
        try:
            vec = json.loads(row["vector"])
            dim = len(vec) if isinstance(vec, list) else None
        except (json.JSONDecodeError, TypeError):
            dim = None
        return row["embedding_model"] or None, dim

    def set_index_metadata(
        self,
        *,
        provider: str,
        model: str,
        dimension: int,
        model_identity: str | None = None,
        updated_at: str | None = None,
    ) -> None:
        """Persists index-level embedding provider, model, identity, and dimension."""
        from datetime import UTC, datetime

        conn = self._get_conn()
        identity = model_identity or f"{provider}:{model}:{dimension}"
        ts = updated_at or datetime.now(UTC).isoformat()
        entries = {
            "embedding_provider": provider,
            "embedding_model": model,
            "model_identity": identity,
            "embedding_dimension": str(dimension),
            "updated_at": ts,
        }
        with conn:
            for k, v in entries.items():
                conn.execute(
                    """
                    INSERT INTO rag_index_metadata (meta_key, meta_value)
                    VALUES (?, ?)
                    ON CONFLICT(meta_key) DO UPDATE SET meta_value=excluded.meta_value
                    """,
                    (k, v),
                )

    def get_index_metadata(self) -> dict[str, Any] | None:
        """
        Returns persisted index metadata (provider, model, model_identity, dimension, updated_at),
        falling back to chunk inspection for pre-8.1 indexes, or None if empty.
        """
        conn = self._get_conn()
        rows = conn.execute("SELECT meta_key, meta_value FROM rag_index_metadata").fetchall()
        if rows:
            raw = {r["meta_key"]: r["meta_value"] for r in rows}
            dim_raw = raw.get("embedding_dimension")
            return {
                "provider": raw.get("embedding_provider"),
                "model": raw.get("embedding_model"),
                "model_identity": raw.get("model_identity"),
                "dimension": int(dim_raw) if dim_raw and dim_raw.isdigit() else None,
                "updated_at": raw.get("updated_at"),
            }

        row = conn.execute(
            "SELECT embedding_model, vector FROM rag_chunks LIMIT 1"
        ).fetchone()
        if not row:
            return None
        try:
            vec = json.loads(row["vector"])
            dim = len(vec) if isinstance(vec, list) else None
        except (json.JSONDecodeError, TypeError):
            dim = None
        model = row["embedding_model"] or None
        provider = "mock" if model == "mock-hash-embedding-v1" else ("openai" if model else None)
        identity = f"{provider}:{model}:{dim}" if (provider and model and dim) else None
        return {
            "provider": provider,
            "model": model,
            "model_identity": identity,
            "dimension": dim,
            "updated_at": None,
        }

    def clear_all(self) -> None:
        """Removes all documents, chunks, and index metadata for a clean re-index."""
        conn = self._get_conn()
        with conn:
            conn.execute("DELETE FROM rag_chunks")
            conn.execute("DELETE FROM rag_documents")
            conn.execute("DELETE FROM rag_index_metadata")

    def backup_database(self) -> Path:
        """Create a consistent SQLite backup beside this store before rebuilds."""
        source = Path(self._db_path)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        backup = source.with_name(f"{source.stem}.backup-{timestamp}{source.suffix}")
        target = sqlite3.connect(str(backup))
        try:
            self._get_conn().backup(target)
        finally:
            target.close()
        return backup

    def delete_chunks_after_sequence(self, document_id: str, last_sequence: int) -> None:
        """Remove stale tail chunks after a successful replacement ingestion."""
        conn = self._get_conn()
        with conn:
            conn.execute(
                "DELETE FROM rag_chunks WHERE document_id = ? AND sequence > ?",
                (document_id, last_sequence),
            )

    # ── Chunk operations ──────────────────────────────────────────────────

    def upsert_chunk(self, chunk: DocumentChunk, vector: list[float]) -> bool:
        """
        Inserts or updates a chunk.
        Prevents silently mixing vectors of different dimensions or embedding models.
        Returns True if a new chunk was created, False if updated.
        """
        stored_model, stored_dim = self.get_index_embedding_info()
        incoming_dim = len(vector)
        incoming_model = chunk.metadata.embedding_model
        if stored_dim is not None and incoming_dim != stored_dim:
            raise VectorStoreError(
                f"Incompatible embedding dimension: index uses {stored_dim}d "
                f"('{stored_model}'), got {incoming_dim}d ('{incoming_model}'). "
                "Re-ingest the corpus with --force to rebuild the index."
            )
        if stored_model and incoming_model and incoming_model != stored_model:
            raise VectorStoreError(
                f"Incompatible embedding model: index uses '{stored_model}', "
                f"got '{incoming_model}'. Re-ingest the corpus with --force to rebuild the index."
            )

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
                    json.dumps({
                        "domain": chunk.metadata.domain,
                        "source_location": chunk.metadata.source_location,
                    }),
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
        document_id: str | None = None,
        document_type: str | None = None,
        verification_status: str | None = None,
        case_id: str | None = None,
        case_version: str | None = None,
        permitted_role: str | None = None,
        verified_pakistani_sources_only: bool = False,
        query_text: str | None = None,
        hybrid: bool = False,
        deduplicate_by_document: bool = False,
    ) -> list[dict[str, Any]]:
        """
        Performs cosine-similarity (and optional hybrid lexical) search against stored chunks.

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
            if case_id:
                where_clauses.append(
                    "(d.jurisdiction = ? OR json_extract(d.extra_meta, '$.case_id') = ? "
                    "OR json_extract(d.extra_meta, '$.case_id') IS NULL)"
                )
                params.extend([jurisdiction, case_id])
            else:
                where_clauses.append("d.jurisdiction = ?")
                params.append(jurisdiction)
        if source_type:
            where_clauses.append("d.source_type = ?")
            params.append(source_type)
        if authority_level:
            where_clauses.append("d.authority_level = ?")
            params.append(authority_level)
        if document_id:
            where_clauses.append("d.document_id = ?")
            params.append(document_id)
        if document_type:
            where_clauses.append("json_extract(d.extra_meta, '$.document_type') = ?")
            params.append(document_type)
        if verification_status:
            where_clauses.append("json_extract(d.extra_meta, '$.verification_status') = ?")
            params.append(verification_status)
        if case_id:
            where_clauses.append(
                "(json_extract(d.extra_meta, '$.case_id') IS NULL OR "
                "json_extract(d.extra_meta, '$.case_id') = ?)"
            )
            params.append(case_id)
        if case_version:
            if case_id:
                where_clauses.append(
                    "(json_extract(d.extra_meta, '$.case_id') IS NULL OR "
                    "(json_extract(d.extra_meta, '$.case_id') = ? AND "
                    "json_extract(d.extra_meta, '$.case_version') = ?))"
                )
                params.extend([case_id, case_version])
            else:
                where_clauses.append("json_extract(d.extra_meta, '$.case_version') = ?")
                params.append(case_version)
        if permitted_role:
            where_clauses.extend([
                "lower(coalesce(json_extract(d.extra_meta, '$.visibility'), 'student')) "
                "IN ('student', 'public')",
                "(json_type(d.extra_meta, '$.permitted_roles') IS NULL OR "
                "json_array_length(d.extra_meta, '$.permitted_roles') = 0 OR EXISTS ("
                "SELECT 1 FROM json_each(d.extra_meta, '$.permitted_roles') "
                "WHERE lower(value) = lower(?)))",
            ])
            params.append(permitted_role)
        if verified_pakistani_sources_only:
            where_clauses.extend([
                "lower(d.jurisdiction) = 'pakistan'",
                "lower(json_extract(d.extra_meta, '$.verification_status')) = 'verified'",
                "d.is_synthetic = 0",
            ])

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
                d.extra_meta as doc_extra,
                c.extra_meta as chunk_extra
            FROM rag_chunks c
            JOIN rag_documents d ON c.document_id = d.document_id
            {where_sql}
        """
        rows = conn.execute(sql, params).fetchall()

        # Compute cosine and a query-local BM25-style lexical score.
        lexical_scores = _bm25_scores(query_text or "", rows) if hybrid and query_text else {}
        scored: list[tuple[float, dict[str, Any]]] = []
        for row_index, row in enumerate(rows):
            try:
                vec = json.loads(row["vector"])
            except (json.JSONDecodeError, TypeError):
                continue
            cos_score = _cosine_similarity(query_vector, vec)
            if hybrid and query_text:
                lex_score = lexical_scores.get(row_index, 0.0)
                if row["embedding_model"] == "mock-hash-embedding-v1":
                    score = 1.0 if cos_score >= 0.99 else lex_score
                else:
                    score = min(1.0, 0.75 * max(0.0, cos_score) + 0.25 * lex_score)
            else:
                score = cos_score

            if score >= score_threshold:
                scored.append((score, dict(row)))

        scored.sort(key=lambda x: x[0], reverse=True)

        results: list[dict[str, Any]] = []
        seen_docs: set[str] = set()
        for score, row in scored:
            if deduplicate_by_document:
                if row["document_id"] in seen_docs:
                    continue
                seen_docs.add(row["document_id"])
            row["similarity_score"] = round(score, 4)
            results.append(row)
            if len(results) >= top_k:
                break
        return results


_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as",
    "and", "or", "but", "if", "then", "than", "that", "this", "these",
    "what", "when", "where", "which", "who", "how", "why", "does", "do",
    "did", "can", "could", "would", "should", "may", "might", "will",
    "into", "under", "about", "between", "through", "such", "there",
    "their", "they", "it", "its", "have", "has", "had", "not", "no",
    "party", "parties", "important", "happens", "relationship", "work", "purpose",
    # A frequent generic verb that otherwise matches the stem of "formation"
    # and gives unrelated questions (for example, about natural forms) a false
    # lexical boost.
    "form", "forms",
}


def _stem_token(token: str) -> str:
    """Lightweight suffix stemmer so inflected legal terms match cleanly."""
    for suffix in ("ations", "ation", "ments", "ment", "ities", "ity", "ings", "ing", "ies", "ed", "es", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def _tokenize_terms(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {_stem_token(w) for w in words if len(w) >= 3 and w not in _STOPWORDS}


def _lexical_similarity(query: str, passage: str, title: str = "", section: str = "") -> float:
    """
    Pure-Python keyword overlap score in [0.0, 1.0], boosting matches in
    document titles and section headings.
    """
    q_terms = _tokenize_terms(query)
    if not q_terms:
        return 0.0

    p_terms = _tokenize_terms(passage)
    title_terms = _tokenize_terms(f"{title} {section}")

    passage_hits = len(q_terms & p_terms)
    title_hits = len(q_terms & title_terms)

    if passage_hits == 0 and title_hits == 0:
        return 0.0

    recall = passage_hits / len(q_terms)
    title_bonus = 0.25 * (title_hits / len(q_terms))
    return min(1.0, recall * 0.85 + title_bonus)


def _bm25_scores(query: str, rows: list[sqlite3.Row]) -> dict[int, float]:
    """Returns normalized BM25-style scores for the current filtered candidate set."""
    terms = _tokenize_terms(query)
    if not terms or not rows:
        return {}
    doc_terms = [Counter(_tokenize_terms(row["text"] or "")) for row in rows]
    lengths = [sum(counts.values()) for counts in doc_terms]
    average_length = sum(lengths) / max(1, len(lengths))
    document_frequency = {
        term: sum(term in counts for counts in doc_terms) for term in terms
    }
    k1, b = 1.5, 0.75
    scores: dict[int, float] = {}
    for index, (row, counts, length) in enumerate(zip(rows, doc_terms, lengths)):
        raw = 0.0
        for term in terms:
            frequency = counts.get(term, 0)
            if not frequency:
                continue
            df = document_frequency[term]
            inverse_frequency = math.log1p((len(rows) - df + 0.5) / (df + 0.5))
            denominator = frequency + k1 * (1 - b + b * length / max(average_length, 1))
            raw += inverse_frequency * frequency * (k1 + 1) / denominator
        title_terms = _tokenize_terms(f"{row['title'] or ''} {row['section'] or ''}")
        raw += 0.5 * len(terms & title_terms)
        scores[index] = raw / (raw + 2.0) if raw else 0.0
    return scores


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
