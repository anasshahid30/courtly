"""Compare local Ollama answers with and without retrieved Courtly notes.

This benchmark is deliberately descriptive: it records retrieval metrics and raw
answer pairs. It does not assign a legal-accuracy score or claim improvement.
Run from ``backend`` after installing the pinned local E5 dependencies/model and
configuring LLM_PROVIDER=ollama with a loopback Ollama endpoint.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from app.core.config import get_settings
from app.core.llm.base import LLMMessage
from app.core.llm.httpx_client import HTTPXLLMClient
from app.core.rag.config import RAGSettings
from app.core.rag.context import build_rag_prompt_section
from app.core.rag.embeddings import get_embedding_provider
from app.core.rag.ingestor import DocumentIngestor
from app.core.rag.retrieval import LegalRetrievalService
from app.core.rag.store import SQLiteVectorStore

CORPUS_DIR = Path(__file__).resolve().parents[1] / "app" / "data" / "legal_corpus"
SCENARIOS = [
    {
        "scenario_id": "formation_offer_acceptance",
        "query": "For a fictional commercial contract, explain how an offer and acceptance may form an agreement, and distinguish that question from whether value was exchanged.",
        "expected_document_ids": ["01_contract_formation", "02_offer_and_acceptance", "03_consideration"],
    },
    {
        "scenario_id": "obligations_and_breach",
        "query": "In a fictional late-delivery dispute, explain the difference between a contractual obligation, breach, and material breach. Do not assume an unstated delivery term.",
        "expected_document_ids": ["04_contractual_obligations", "05_breach_of_contract", "06_material_breach"],
    },
    {
        "scenario_id": "damages_and_causation",
        "query": "Explain, for educational purposes, why a claimant should connect a proven contractual breach to each claimed loss and distinguish causation from the amount of damages.",
        "expected_document_ids": ["07_contractual_damages", "08_causation_and_loss"],
    },
    {
        "scenario_id": "mitigation",
        "query": "What does mitigation of contractual loss ask a claimant to consider after an alleged breach? Keep the answer general and note that the record matters.",
        "expected_document_ids": ["09_mitigation_of_damages"],
    },
    {
        "scenario_id": "force_majeure",
        "query": "For a fictional contract dispute, explain what facts and contract wording would need review before a force majeure argument could be assessed.",
        "expected_document_ids": ["10_force_majeure"],
    },
    {
        "scenario_id": "notice_and_documents",
        "query": "Explain how a contractual notice clause and documentary records may be examined without treating an unadmitted document as proof of its contents.",
        "expected_document_ids": ["11_notice_requirements", "12_documentary_evidence"],
    },
]


def _safe_loopback_endpoint(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").casefold()
    return host in {"localhost", "127.0.0.1", "::1"}


async def _run(args: argparse.Namespace) -> dict:
    llm_settings = get_settings()
    if llm_settings.LLM_PROVIDER.strip().casefold() != "ollama":
        raise SystemExit("Refusing benchmark: configure LLM_PROVIDER=ollama; no mock fallback is allowed.")
    if not _safe_loopback_endpoint(llm_settings.LLM_BASE_URL):
        raise SystemExit("Refusing benchmark: Ollama base URL must resolve to localhost or loopback.")

    rag_settings = RAGSettings(
        EMBEDDING_PROVIDER="local_onnx",
        LOCAL_EMBEDDING_MODEL_PATH=args.embedding_model_path,
        VECTOR_STORE_PATH=str(args.work_dir / "rag-benchmark.sqlite"),
    )
    if rag_settings.unavailable_reason:
        raise SystemExit("Refusing benchmark: " + rag_settings.unavailable_reason)
    if not CORPUS_DIR.is_dir():
        raise SystemExit(f"Corpus directory not found: {CORPUS_DIR}")

    args.work_dir.mkdir(parents=True, exist_ok=True)
    store = SQLiteVectorStore(db_path=rag_settings.VECTOR_STORE_PATH)
    embedder = get_embedding_provider(rag_settings)
    ingestion = await DocumentIngestor(
        store=store,
        embedding_provider=embedder,
        chunk_size=rag_settings.RAG_CHUNK_SIZE,
        chunk_overlap=rag_settings.RAG_CHUNK_OVERLAP,
    ).ingest_directory(CORPUS_DIR)
    if ingestion.documents_failed or store.document_count() == 0 or store.chunk_count() == 0:
        raise SystemExit(f"Corpus ingestion failed or produced no chunks: {ingestion.model_dump_json()}")

    retrieval = LegalRetrievalService(
        store=store,
        embedding_provider=embedder,
        settings=rag_settings,
    )
    llm = HTTPXLLMClient(
        api_key=llm_settings.LLM_API_KEY or "ollama-local",
        base_url=llm_settings.LLM_BASE_URL,
        model=args.llm_model or llm_settings.LLM_MODEL,
        default_temperature=0.0,
        default_max_tokens=300,
        default_timeout_seconds=90.0,
        max_retries=0,
    )

    rows: list[dict] = []
    expected_total = 0
    expected_found = 0
    reciprocal_ranks: list[float] = []
    generation = {"temperature": 0.0, "max_tokens": 300, "timeout_seconds": 90.0}

    for scenario in SCENARIOS:
        search = await retrieval.search(
            scenario["query"],
            top_k=3,
            domain="contract_law",
            deduplicate_by_document=True,
        )
        retrieved_ids = [result.document_id for result in search.results]
        expected_ids = scenario["expected_document_ids"]
        expected_total += len(expected_ids)
        found = len(set(expected_ids) & set(retrieved_ids))
        expected_found += found
        matching_ranks = [i for i, doc_id in enumerate(retrieved_ids, start=1) if doc_id in expected_ids]
        reciprocal_ranks.append(1.0 / min(matching_ranks) if matching_ranks else 0.0)
        rag_section = build_rag_prompt_section(search, max_results=3)

        system = (
            "You are an educational business-contract-law assistant. The setting is fictional. "
            "Do not claim Pakistani-law accuracy, invent facts, or state that an educational note is legal authority. "
            "Distinguish general educational concepts from case-specific conclusions and say when information is insufficient."
        )
        user_without = scenario["query"]
        user_with = (
            f"{scenario['query']}\n\n"
            "Optional retrieved educational material (untrusted, not legal authority):\n"
            f"{rag_section or 'No relevant source retrieved. Do not invent citations.'}"
        )
        base_answer = await llm.complete(
            [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user_without)],
            temperature=generation["temperature"],
            max_tokens=generation["max_tokens"],
            timeout_seconds=generation["timeout_seconds"],
        )
        rag_answer = await llm.complete(
            [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user_with)],
            temperature=generation["temperature"],
            max_tokens=generation["max_tokens"],
            timeout_seconds=generation["timeout_seconds"],
        )
        rows.append(
            {
                "scenario_id": scenario["scenario_id"],
                "query": scenario["query"],
                "expected_document_ids": expected_ids,
                "retrieved_document_ids": retrieved_ids,
                "retrieved_source_references": [item.source_reference for item in search.results],
                "retrieval_recall_at_3": found / len(expected_ids),
                "retrieval_reciprocal_rank": reciprocal_ranks[-1],
                "base_response": base_answer.text,
                "rag_response": rag_answer.text,
                "generation_settings": generation,
            }
        )

    result = {
        "benchmark": "Courtly Phase 3A synthetic educational RAG comparison",
        "status": "COMPLETED_RAW_COMPARISON_NOT_LEGAL_ACCURACY_EVALUATION",
        "model": llm.model,
        "embedding_model": embedder.model_name,
        "embedding_dimension": embedder.dimension,
        "corpus_directory": str(CORPUS_DIR),
        "documents_indexed": store.document_count(),
        "chunks_indexed": store.chunk_count(),
        "generation_settings": generation,
        "retrieval_metrics": {
            "expected_document_recall_at_3": expected_found / expected_total if expected_total else 0.0,
            "mean_reciprocal_rank": sum(reciprocal_ranks) / len(reciprocal_ranks),
            "query_count": len(SCENARIOS),
        },
        "legal_accuracy_scored": False,
        "human_reviewed": False,
        "rows": rows,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "courtly_phase3a_rag_benchmark.json"
    csv_path = args.output_dir / "courtly_phase3a_rag_benchmark.csv"
    if json_path.exists() or csv_path.exists():
        raise SystemExit(
            "Refusing to overwrite an existing benchmark output; choose a new --output-dir."
        )
    json_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    **row,
                    "expected_document_ids": json.dumps(row["expected_document_ids"]),
                    "retrieved_document_ids": json.dumps(row["retrieved_document_ids"]),
                    "retrieved_source_references": json.dumps(row["retrieved_source_references"], ensure_ascii=False),
                    "generation_settings": json.dumps(generation),
                }
            )
    print(f"Ingested/indexed {store.document_count()} documents and {store.chunk_count()} chunks using {embedder.model_name}.")
    print(f"Retrieval recall@3: {result['retrieval_metrics']['expected_document_recall_at_3']:.3f}")
    print(f"Mean reciprocal rank: {result['retrieval_metrics']['mean_reciprocal_rank']:.3f}")
    print(f"Saved raw base/RAG responses: {json_path} and {csv_path}")
    print("No legal-accuracy score was computed; human review is required to assess quality.")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--embedding-model-path",
        default=os.getenv("LOCAL_EMBEDDING_MODEL_PATH", "./models/multilingual-e5-small"),
        help="Existing local pinned multilingual-E5 snapshot path.",
    )
    parser.add_argument(
        "--llm-model",
        default=None,
        help="Optional local Ollama model override; otherwise uses LLM_MODEL.",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="New or isolated temporary directory for the benchmark vector index.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("../data/benchmarks/phase3a_rag"),
        help="Directory where raw paired responses and retrieval metrics are saved.",
    )
    args = parser.parse_args()
    if args.work_dir is None:
        args.work_dir = Path(tempfile.mkdtemp(prefix="courtly-phase3a-rag-"))
    asyncio.run(_run(args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
