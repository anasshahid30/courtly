"""
Courtly RAG — Seed Command.

Ingests the synthetic educational corpus from app/data/legal_corpus/.
Safe to run multiple times — unchanged documents are skipped.

Usage:
    cd backend
    python -m app.core.rag.seed
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path


async def run_seed(
    force: bool = False,
    store_path: str | None = None,
    allow_mock: bool = False,
) -> None:
    from app.core.rag.config import get_rag_settings
    from app.core.rag.embeddings import get_embedding_provider
    from app.core.rag.ingestor import DocumentIngestor
    from app.core.rag.store import SQLiteVectorStore

    settings = get_rag_settings()
    reason = settings.unavailable_reason

    if reason:
        raise SystemExit(f"[RAG seed] Refusing to create an index: {reason}")

    provider = get_embedding_provider(settings)
    if provider.provider_name == "mock" and not allow_mock:
        raise SystemExit(
            "[RAG seed] Refusing mock embeddings. Set --allow-mock only for an isolated test/offline index."
        )

    target_path = store_path or settings.VECTOR_STORE_PATH
    store = SQLiteVectorStore(db_path=target_path)

    ingestor = DocumentIngestor(
        store=store,
        embedding_provider=provider,
        chunk_size=settings.RAG_CHUNK_SIZE,
        chunk_overlap=settings.RAG_CHUNK_OVERLAP,
    )

    corpus_dir = Path(__file__).parent.parent.parent / "data" / "legal_corpus"
    if not corpus_dir.exists():
        print(f"[RAG seed] ERROR: Corpus directory not found: {corpus_dir}")
        sys.exit(1)

    print(f"[RAG seed] Ingesting from: {corpus_dir}")
    print(f"[RAG seed] Vector store: {Path(target_path).expanduser().resolve()}")
    print(f"[RAG seed] Embedding model: {provider.model_name}")

    report = await ingestor.ingest_directory(corpus_dir, force_reingest=force)

    print("\n[RAG seed] Ingestion Report")
    print(f"  Documents discovered:  {report.documents_discovered}")
    print(f"  Documents processed:   {report.documents_processed}")
    print(f"  Documents skipped:     {report.documents_skipped}")
    print(f"  Documents failed:      {report.documents_failed}")
    print(f"  Chunks created:        {report.chunks_created}")
    print(f"  Chunks updated:        {report.chunks_updated}")
    print(f"  Duplicates detected:   {report.duplicates_detected}")

    if report.errors:
        print("\n[RAG seed] Errors:")
        for err in report.errors:
            print(f"  - {err}")

    doc_count = store.document_count()
    chunk_count = store.chunk_count()
    print(f"\n[RAG seed] Index status: {doc_count} documents, {chunk_count} chunks")
    print(f"[RAG seed] Persistence: {Path(target_path).expanduser().resolve()}")

    if report.documents_failed > 0:
        print("[RAG seed] COMPLETED WITH ERRORS")
        sys.exit(1)
    else:
        print("[RAG seed] COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Seed the Courtly RAG legal corpus.")
    parser.add_argument(
        "--force", action="store_true",
        help="Re-ingest documents even if content hash is unchanged."
    )
    parser.add_argument(
        "--store-path",
        help="Optional SQLite target (use a temporary path for an isolated test index).",
    )
    parser.add_argument(
        "--allow-mock",
        action="store_true",
        help="Explicitly allow hash embeddings for isolated tests only; never use for real mode.",
    )
    args = parser.parse_args()
    asyncio.run(
        run_seed(force=args.force, store_path=args.store_path, allow_mock=args.allow_mock)
    )
