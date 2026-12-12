"""Run a reproducible retrieval benchmark against Courtly's synthetic corpus only.

The temporary SQLite index is created under the operating system temp directory;
the configured Courtly RAG database is never opened or modified.
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.core.rag.config import RAGSettings
from app.core.rag.embeddings import MockEmbeddingProvider
from app.core.rag.ingestor import DocumentIngestor
from app.core.rag.retrieval import LegalRetrievalService
from app.core.rag.store import SQLiteVectorStore

CORPUS = BACKEND / "app" / "data" / "legal_corpus"
DATASET = REPO / "data" / "legal_sources" / "evaluation" / "synthetic_retrieval_v1.json"
OUTPUT = REPO / "data" / "legal_sources" / "evaluation" / "synthetic_retrieval_results.json"

CASES = [
    {"id": "SYN-01", "query": "What happens when someone violates a contract?", "relevant": ["05_breach_of_contract", "06_material_breach"]},
    {"id": "SYN-02", "query": "What remedies can an injured party seek after non-performance?", "relevant": ["07_contractual_damages", "05_breach_of_contract"]},
    {"id": "SYN-03", "query": "Can extreme weather excuse a party from contractual obligations?", "relevant": ["10_force_majeure"]},
    {"id": "SYN-04", "query": "Why does a party need to notify the other party about a breach?", "relevant": ["11_notice_requirements"]},
    {"id": "SYN-05", "query": "How can financial losses be connected to a contractual violation?", "relevant": ["08_causation_and_loss", "07_contractual_damages"]},
    {"id": "SYN-06", "query": "What steps should an injured party take to reduce losses?", "relevant": ["09_mitigation_of_damages"]},
]


async def evaluate() -> dict:
    if not CORPUS.is_dir() or not DATASET.parent.is_dir():
        raise SystemExit("Synthetic corpus or evaluation directory is missing")
    settings = RAGSettings(
        COURTLY_ENV="test", EMBEDDING_PROVIDER="mock", RAG_ENABLED=True,
        RAG_HYBRID_ENABLED=True, RAG_SCORE_THRESHOLD=0.0, RAG_TOP_K=10,
    )
    provider = MockEmbeddingProvider()
    per_case = []
    with tempfile.TemporaryDirectory(prefix="courtly-synthetic-rag-") as temp:
        store = SQLiteVectorStore(db_path=str(Path(temp) / "benchmark.sqlite3"))
        try:
            ingestion = await DocumentIngestor(store=store, embedding_provider=provider).ingest_directory(CORPUS)
            if ingestion.documents_failed or ingestion.documents_processed + ingestion.documents_skipped != 12:
                raise RuntimeError(f"Synthetic corpus ingestion did not complete cleanly: {ingestion.model_dump()}")
            retrieval = LegalRetrievalService(store=store, embedding_provider=provider, settings=settings)
            for case in CASES:
                response = await retrieval.search(case["query"], top_k=10, deduplicate_by_document=True)
                ranked = [item.document_id for item in response.results]
                relevant = set(case["relevant"])
                ranks = [i for i, doc in enumerate(ranked, 1) if doc in relevant]
                per_case.append({
                    "id": case["id"], "query": case["query"], "expected_relevant_document_ids": case["relevant"],
                    "retrieved_document_ids": ranked,
                    "recall_at_5": len(set(ranked[:5]) & relevant) / len(relevant),
                    "recall_at_10": len(set(ranked[:10]) & relevant) / len(relevant),
                    "precision_at_5": len(set(ranked[:5]) & relevant) / 5,
                    "reciprocal_rank": 1 / ranks[0] if ranks else 0.0,
                    "source_attribution_valid": all(bool(x.source_reference) and x.document_id in x.source_reference for x in response.results),
                    "synthetic_label_valid": all(x.is_synthetic and "Educational Note" in x.source_reference for x in response.results),
                    "rag_mode": response.rag_mode,
                })
        finally:
            connection = getattr(store._local, "conn", None)
            if connection is not None:
                connection.close()
                store._local.conn = None
    mean = lambda key: round(sum(row[key] for row in per_case) / len(per_case), 4)
    return {
        "benchmark": "Courtly synthetic educational retrieval; not Pakistani legal authority",
        "dataset": DATASET.name,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "embedding_provider": "deterministic mock hash embeddings",
        "index": "temporary SQLite database; deleted after run",
        "corpus_documents": 12,
        "cases": len(per_case),
        "metrics": {key: mean(key) for key in ("recall_at_5", "recall_at_10", "precision_at_5", "reciprocal_rank")},
        "source_attribution_passed": all(r["source_attribution_valid"] for r in per_case),
        "synthetic_label_passed": all(r["synthetic_label_valid"] for r in per_case),
        "legal_accuracy_claimed": False,
        "results": per_case,
    }


def main() -> None:
    DATASET.write_text(json.dumps({
        "dataset_id": "courtly-synthetic-retrieval-v1",
        "purpose": "retrieval plumbing smoke benchmark only; not legal Q&A ground truth",
        "jurisdiction": "not_applicable_synthetic_educational_material",
        "review_status": "MACHINE_DRAFT_NOT_LEGAL_REVIEWED",
        "cases": CASES,
    }, indent=2) + "\n", encoding="utf-8")
    result = asyncio.run(evaluate())
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
