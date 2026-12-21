"""Permission-gated ingestion tests for licensed, noncommercial secondary sources."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from app.core.legal_inventory import (
    is_noncommercial_licensed_secondary_eligible,
    is_pakistani_corpus_eligible,
)
from app.core.rag.config import RAGSettings
from app.core.rag.context import _format_single_result
from app.core.rag.embeddings import MockEmbeddingProvider
from app.core.rag.ingestor import DocumentIngestor
from app.core.rag.models import RetrievalResult
from app.core.rag.store import SQLiteVectorStore


def _eligible_article() -> dict[str, object]:
    return {
        "present_on_disk": True,
        "jurisdiction": "INTERNATIONAL / COMPARATIVE",
        "source_category": "GENERAL_LEGAL_EDUCATIONAL",
        "authority_level": "SECONDARY_SOURCE",
        "document_type": "JOURNAL_ARTICLE",
        "verification_status": "VERIFIED",
        "copyright_status": "COPYRIGHT_RESTRICTION",
        "license_status": "CC BY-NC 4.0",
        "license_url": "https://creativecommons.org/licenses/by-nc/4.0/",
        "source_url": "https://jssr.pk/index.php/jssr/article/view/122",
        "verified_title": "International Business Law and Regulations",
        "author": "Tauseef Adeel Hassan; Shaukat Hussain Bhatti",
        "issuing_authority": "Journal of Social Sciences Review",
        "publisher": "Journal of Social Sciences Review",
        "relative_path": "37-international-business-law-and-regulations-tauseef-adeel-hassan.pdf",
        "source_provenance_status": "PUBLISHER_RECORD_MATCHES; LOCAL_COPY_CHAIN_UNKNOWN",
        "ingestion_permission": "VERIFIED_NONCOMMERCIAL",
        "processing_permission": "VERIFIED_NONCOMMERCIAL",
        "indexing_permission": "VERIFIED_NONCOMMERCIAL",
        "training_permission": "RESTRICTED",
        "redistribution_permission": "VERIFIED_NONCOMMERCIAL",
        "commercial_use": "RESTRICTED",
        "attribution_requirement": "Credit authors and publisher; link license; indicate changes.",
        "publication_date": "2023-03-30",
        "publication_year": "2023",
        "classification_notes": "Comparative secondary article; not Pakistani legal authority.",
    }


def test_licensed_secondary_gate_is_separate_and_rejects_scope_expansion():
    article = _eligible_article()
    assert is_noncommercial_licensed_secondary_eligible(article)
    assert not is_pakistani_corpus_eligible(article)

    for key, value in (
        ("commercial_use", "ALLOWED"),
        ("training_permission", "VERIFIED_NONCOMMERCIAL"),
        ("license_url", "https://example.org/license"),
        ("indexing_permission", "NEEDS_REVIEW"),
        ("author", "UNKNOWN"),
        ("publisher", "UNKNOWN"),
        ("redistribution_permission", "NEEDS_REVIEW"),
        ("attribution_requirement", ""),
    ):
        altered = {**article, key: value}
        assert not is_noncommercial_licensed_secondary_eligible(altered), key

    statute = {**article, "jurisdiction": "Pakistan", "document_type": "STATUTE"}
    assert not is_noncommercial_licensed_secondary_eligible(statute)


def test_default_rag_paths_are_backend_root_anchored():
    backend_root = Path(__file__).resolve().parents[1]
    settings = RAGSettings(
        _env_file=None,
        LOCAL_EMBEDDING_MODEL_PATH="./models/multilingual-e5-small",
        VECTOR_STORE_PATH="./courtly_rag.db",
    )

    assert settings.LOCAL_EMBEDDING_MODEL_PATH == str(
        backend_root / "models" / "multilingual-e5-small"
    )
    assert settings.VECTOR_STORE_PATH == str(backend_root / "courtly_rag.db")


def test_ingestion_preserves_scope_attribution_and_page_references(tmp_path):
    store = SQLiteVectorStore(str(tmp_path / "licensed-secondary.db"))
    ingestor = DocumentIngestor(store, MockEmbeddingProvider())
    classification = _eligible_article()
    pages = [
        {
            "page_number": 1,
            "source_location": "source PDF p. 1; JSSR printed p. 422",
            "text": "Introduction\nInternational business law examines cross-border commercial activity.",
        },
        {
            "page_number": 2,
            "source_location": "source PDF p. 2; JSSR printed p. 423",
            "text": "Contract enforcement\nComparative systems use different rules for commercial disputes.",
        },
    ]
    report = asyncio.run(
        ingestor.ingest_extracted_pages(
            document_id="jssr-international-business-law",
            title="International Business Law and Regulations",
            pages=pages,
            classification=classification,
            source_sha256="a" * 64,
        )
    )

    assert report.documents_processed == 1
    assert report.chunks_created == 2
    assert store.document_count() == 1
    assert store.chunk_count() == 2

    document = store.list_documents()[0]
    assert document["jurisdiction"] == "INTERNATIONAL / COMPARATIVE"
    assert document["source_type"] == "secondary_educational"
    assert document["authority_level"] == "persuasive"
    metadata = json.loads(document["extra_meta"])
    assert metadata["source_url"] == classification["source_url"]
    assert metadata["source_provenance_status"].endswith("LOCAL_COPY_CHAIN_UNKNOWN")
    assert metadata["license_status"] == "CC BY-NC 4.0"
    assert metadata["license_url"] == classification["license_url"]
    assert metadata["ingestion_permission"] == "VERIFIED_NONCOMMERCIAL"
    assert metadata["processing_permission"] == "VERIFIED_NONCOMMERCIAL"
    assert metadata["indexing_permission"] == "VERIFIED_NONCOMMERCIAL"
    assert metadata["training_permission"] == "RESTRICTED"
    assert metadata["commercial_use"] == "RESTRICTED"

    chunks = store._get_conn().execute(
        "SELECT page_number, extra_meta FROM rag_chunks ORDER BY sequence"
    ).fetchall()
    assert [row["page_number"] for row in chunks] == [1, 2]
    assert [json.loads(row["extra_meta"])["source_location"] for row in chunks] == [
        "source PDF p. 1; JSSR printed p. 422",
        "source PDF p. 2; JSSR printed p. 423",
    ]

    duplicate = asyncio.run(
        ingestor.ingest_extracted_pages(
            document_id="jssr-international-business-law",
            title="International Business Law and Regulations",
            pages=pages,
            classification=classification,
            source_sha256="a" * 64,
        )
    )
    assert duplicate.documents_skipped == 1
    assert duplicate.duplicates_detected == 1
    assert store.document_count() == 1
    assert store.chunk_count() == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"commercial_use": "ALLOWED"},
        {"license_status": "UNKNOWN"},
        {"training_permission": "VERIFIED_NONCOMMERCIAL"},
        {"document_type": "STATUTE", "jurisdiction": "Pakistan"},
    ],
)
def test_unlicensed_or_primary_sources_are_rejected(tmp_path, changes):
    store = SQLiteVectorStore(str(tmp_path / "rejected.db"))
    ingestor = DocumentIngestor(store, MockEmbeddingProvider())
    classification = {**_eligible_article(), **changes}

    with pytest.raises(ValueError, match="not eligible for RAG ingestion"):
        asyncio.run(
            ingestor.ingest_extracted_pages(
                document_id="not-cleared",
                title="Not cleared",
                pages=[{"page_number": 1, "text": "Example section\nText."}],
                classification=classification,
                source_sha256="b" * 64,
            )
        )
    assert store.document_count() == 0
    assert store.chunk_count() == 0


def test_retrieved_source_context_discloses_foreign_status_and_license_link():
    result = RetrievalResult(
        chunk_id="chunk-1",
        document_id="jssr-international-business-law",
        document_title="International Business Law and Regulations",
        passage="Comparative commercial law passage.",
        section="Contract enforcement",
        page_number=2,
        jurisdiction="INTERNATIONAL / COMPARATIVE",
        document_type="JOURNAL_ARTICLE",
        issuing_authority="Journal of Social Sciences Review",
        author="Tauseef Adeel Hassan; Shaukat Hussain Bhatti",
        publisher="Journal of Social Sciences Review",
        source_url="https://jssr.pk/index.php/jssr/article/view/122",
        source_location="source PDF p. 2; JSSR printed p. 423",
        verification_status="VERIFIED",
        ingestion_permission="VERIFIED_NONCOMMERCIAL",
        processing_permission="VERIFIED_NONCOMMERCIAL",
        indexing_permission="VERIFIED_NONCOMMERCIAL",
        copyright_status="COPYRIGHT_RESTRICTION",
        license_status="CC BY-NC 4.0",
        license_url="https://creativecommons.org/licenses/by-nc/4.0/",
        attribution_requirement="Credit both authors and JSSR.",
        training_permission="RESTRICTED",
        commercial_use="RESTRICTED",
        source_provenance_status="Publisher metadata matched; local copy chain unknown.",
        domain="contract_law",
        source_type="secondary_educational",
        authority_level="persuasive",
        is_synthetic=False,
        synthetic_disclaimer="",
        similarity_score=0.8,
        source_reference="International Business Law and Regulations (doc:jssr, p.2, score:0.8000)",
    )
    formatted = _format_single_result(1, result)
    assert "FOREIGN OR NON-PAKISTANI SOURCE (not Pakistani law)" in formatted
    assert "source URL: https://jssr.pk/index.php/jssr/article/view/122" in formatted
    assert "location: source PDF p. 2; JSSR printed p. 423" in formatted
    assert "license: CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/)" in formatted
    assert "training permission: RESTRICTED" in formatted
