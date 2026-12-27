"""Incrementally index approved student case exhibits into Courtly's Legal RAG.

Dry-run is the default. Use --apply to write. A backup of an existing RAG
database is created before any document is inserted or updated.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from app.core.case_versions import ACTIVE_CASE_SLUG_BY_LEVEL
from app.core.rag.config import get_rag_settings
from app.core.rag.embeddings import get_embedding_provider
from app.core.rag.ingestor import DocumentIngestor
from app.core.rag.store import SQLiteVectorStore

CASE_DIR = Path(__file__).resolve().parents[1] / "app" / "data" / "cases"


def load_case_documents() -> list[tuple[dict, dict]]:
    result: list[tuple[dict, dict]] = []
    for level, slug in sorted(ACTIVE_CASE_SLUG_BY_LEVEL.items()):
        if level == 1:
            continue
        path = CASE_DIR / f"{slug}.json"
        if not path.is_file():
            continue
        case = json.loads(path.read_text(encoding="utf-8"))
        for item in case.get("documents", []):
            if not isinstance(item, dict) or not item.get("id"):
                continue
            # Treat an omitted or blank visibility as the public student default.
            # Explicit instructor-only/private labels remain excluded.
            visibility = str(item.get("visibility") or "student").strip().lower()
            if visibility != "student":
                continue
            content = "\n\n".join(filter(None, [item.get("description", ""), item.get("content", "")]))
            if content.strip():
                result.append((case, {**item, "_index_text": content}))
    return result


async def run(*, apply: bool, store_path: str | None, allow_mock: bool) -> int:
    settings = get_rag_settings()
    provider = get_embedding_provider(settings)
    if provider.provider_name == "mock" and not allow_mock:
        raise SystemExit("Refusing mock embeddings for a non-test index. Use --allow-mock only with an isolated test store.")
    target = store_path or settings.VECTOR_STORE_PATH
    store = SQLiteVectorStore(target)
    documents = load_case_documents()
    print(f"Active student case documents discovered: {len(documents)}")
    print(f"Embedding provider: {provider.provider_name} / {provider.model_name}")
    print(f"Target store: {Path(target).resolve()}")
    if not apply:
        print("Dry run only. No documents were indexed. Pass --apply to write.")
        return 0

    target_path = Path(target).resolve()
    backup_path = store.backup_database() if target_path.exists() and target_path.stat().st_size else None
    if backup_path:
        print(f"Created pre-index backup: {backup_path}")
    ingestor = DocumentIngestor(store=store, embedding_provider=provider)
    totals = {"documents_processed": 0, "documents_skipped": 0, "chunks_created": 0, "chunks_updated": 0}
    for case, item in documents:
        slug = case["slug"]
        exhibit_id = str(item["id"])
        source_ref = f"{case.get('case_reference', slug)} / {exhibit_id}"
        report = await ingestor.ingest_text_document(
            document_id=f"{slug}__{exhibit_id.lower().replace('-', '_')}",
            title=f"{case.get('title', slug)} - {item.get('title', exhibit_id)}",
            text=item["_index_text"],
            description=item.get("description", "Fictional student case exhibit."),
            domain=case.get("domain_slug", "contract_law"),
            extra={
                "jurisdiction": "Pakistan",
                "document_type": item.get("document_type", "fictional_case_exhibit"),
                "case_id": slug,
                "case_version": case.get("case_version", "unversioned"),
                "level_number": case.get("level_number"),
                "exhibit_id": exhibit_id,
                "source_reference": source_ref,
                "visibility": "student",
                "permitted_roles": ["student", "claimant_counsel", "defendant_counsel"],
                "evidence_status": "available_unpresented",
                "source_location": f"{slug}.json#{exhibit_id}",
                "verification_status": "SYNTHETIC",
                "classification_notes": "Fictional student case knowledge; not legal authority.",
                "indexing_permission": "INTERNAL_EDUCATIONAL_SYNTHETIC",
            },
        )
        totals["documents_processed"] += report.documents_processed
        totals["documents_skipped"] += report.documents_skipped
        totals["chunks_created"] += report.chunks_created
        totals["chunks_updated"] += report.chunks_updated
        if report.errors:
            raise RuntimeError("; ".join(report.errors))
    print(json.dumps({**totals, "store_documents": store.document_count(), "store_chunks": store.chunk_count()}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write case exhibits to the selected RAG store.")
    parser.add_argument("--store-path", help="Optional isolated SQLite vector store target.")
    parser.add_argument("--allow-mock", action="store_true", help="Permit test-only mock embeddings; use with an isolated store.")
    args = parser.parse_args()
    return asyncio.run(run(apply=args.apply, store_path=args.store_path, allow_mock=args.allow_mock))


if __name__ == "__main__":
    sys.exit(main())
