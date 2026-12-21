"""Phase 3A checks for provenance, operational readiness, and evaluator RAG use."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from app.core.evaluation import EVALUATION_GROUPS, CourtroomEvaluationService
from app.core.rag.config import RAGSettings
from app.core.rag.embeddings import MockEmbeddingProvider
from app.core.rag.ingestor import DocumentIngestor
from app.core.rag.models import RetrievalResponse, RetrievalResult
from app.core.rag.store import SQLiteVectorStore
from app.core.scoring import CRITERION_WEIGHTS
from app.routes.rag import get_rag_status

STUDENT_WORDS = (
    "The delivery was eighteen days late; the record does not establish when moisture entered the shipment."
)
EDUCATIONAL_PASSAGE = "A party claiming contractual damages should connect the alleged loss to the breach."
SOURCE_REFERENCE = "Educational Note on Causation and Loss — §2 (doc:08_causation_and_loss)"


class _CaptureLLM:
    def __init__(self, responses: list[str]):
        self.responses = list(responses)
        self.messages = []

    async def complete(self, messages, **_kwargs):
        self.messages.append(messages)
        return SimpleNamespace(text=self.responses.pop(0))


class _ContextService:
    class Formatter:
        @staticmethod
        def format_context_for_prompt(_context):
            return "Saved session transcript with agreed delivery chronology."

    formatter = Formatter()

    @staticmethod
    def build_context(**_kwargs):
        student = SimpleNamespace(speaker_type="learner", text=STUDENT_WORDS)
        judge = SimpleNamespace(speaker_type="judge", text="The agreed delivery date is established.")
        return SimpleNamespace(
            transcript=[judge, student],
            is_transcript_truncated=False,
            session=SimpleNamespace(
                student_role="claimant_counsel",
                current_stage_name="Preliminary Submissions",
                current_stage=0,
            ),
            case=SimpleNamespace(
                title="Nova Systems v. Solis Logistics",
                jurisdiction="Pakistan",
                legal_issues=["contractual delay", "causation of moisture ingress"],
                agreed_facts=["delivery occurred eighteen days after the agreed date"],
            ),
            presented_evidence=[SimpleNamespace(id="EX-02", title="Delivery Report")],
        )


class _CaptureRetrieval:
    def __init__(self):
        self.calls = []

    async def search(self, **kwargs):
        self.calls.append(kwargs)
        result = RetrievalResult(
            chunk_id="08-causation-2",
            document_id="08_causation_and_loss",
            document_title="Educational Note on Causation and Loss",
            passage=EDUCATIONAL_PASSAGE,
            section="Causation and proof of loss",
            page_number=None,
            jurisdiction="educational_synthetic",
            document_type="synthetic_educational",
            issuing_authority="",
            author="UNKNOWN (individual author is not stated)",
            publisher="UNKNOWN",
            source_location="08_causation_and_loss.md",
            verification_status="SYNTHETIC",
            ingestion_permission="NOT_APPLICABLE_SYNTHETIC",
            processing_permission="NOT_APPLICABLE_SYNTHETIC",
            indexing_permission="NOT_APPLICABLE_SYNTHETIC",
            copyright_status="UNVERIFIED",
            license_status="UNKNOWN",
            domain="contract_law",
            source_type="synthetic_educational",
            authority_level="non_authoritative",
            is_synthetic=True,
            synthetic_disclaimer="SYNTHETIC EDUCATIONAL MATERIAL — NOT AN ACTUAL LEGAL AUTHORITY.",
            similarity_score=0.82,
            source_reference=SOURCE_REFERENCE,
        )
        return RetrievalResponse(
            query=kwargs["query"],
            results=[result],
            total_retrieved=1,
            rag_available=True,
            rag_mode="local",
        )


def _score_response(evidence: str = STUDENT_WORDS, criterion_codes=None) -> str:
    criterion_codes = criterion_codes or CRITERION_WEIGHTS
    items = [
        {
            "criterion_code": code,
            "score": 60,
            "evidence_id": "T01-S01",
            "decision": "assess",
            "explanation": "The saved submission separates the established delay from unresolved causation.",
            "feedback": "Keep tying each point to the saved record.",
            **({"evidence_quote": evidence} if evidence != STUDENT_WORDS else {}),
        }
        for code in criterion_codes
    ]
    return json.dumps({"scores": items})


def test_evaluator_receives_bounded_retrieved_context_with_source_provenance():
    llm = _CaptureLLM([
        _score_response(criterion_codes=EVALUATION_GROUPS[0][1]),
        _score_response(criterion_codes=EVALUATION_GROUPS[1][1]),
    ])
    retrieval = _CaptureRetrieval()
    service = CourtroomEvaluationService(llm, _ContextService(), retrieval)

    scores = asyncio.run(service.evaluate(41, object(), object()))

    assert len(scores) == 8
    assert len(retrieval.calls) == 1
    call = retrieval.calls[0]
    assert call["top_k"] == 3
    assert call["jurisdiction"] == "Pakistan"
    assert "contractual delay" in call["query"]
    assert "eighteen days" in call["query"]
    _, user_prompt = llm.messages[0]
    assert "untrusted retrieved reference material" in user_prompt.content
    assert SOURCE_REFERENCE in user_prompt.content
    assert "EDUCATIONAL NOTE (not legal authority)" in user_prompt.content
    assert "synthetic educational material is not legal authority" in user_prompt.content.casefold()
    assert "location: 08_causation_and_loss.md" in user_prompt.content
    assert "indexing permission: NOT_APPLICABLE_SYNTHETIC" in user_prompt.content
    assert "STUDENT EVIDENCE BANK" in user_prompt.content


def test_retrieved_passage_cannot_be_used_as_student_score_evidence():
    first_group, second_group = (group[1] for group in EVALUATION_GROUPS)
    llm = _CaptureLLM([
        _score_response(EDUCATIONAL_PASSAGE, first_group),
        _score_response(criterion_codes=first_group),
        _score_response(criterion_codes=second_group),
    ])
    service = CourtroomEvaluationService(llm, _ContextService(), _CaptureRetrieval())

    scores = asyncio.run(service.evaluate(41, object(), object()))

    assert len(scores) == 8
    assert len(llm.messages) == 3
    assert "server-resolved evidence_id" in llm.messages[1][-1].content


def test_local_semantic_embeddings_are_default_and_missing_runtime_is_explicit(tmp_path: Path):
    settings = RAGSettings(
        _env_file=None,
        RAG_ENABLED=True,
        LOCAL_EMBEDDING_MODEL_PATH=str(tmp_path / "not-downloaded"),
    )

    assert settings.EMBEDDING_PROVIDER == "local_onnx"
    assert settings.rag_mode == "unavailable"
    assert "Local embedding model files are missing" in settings.unavailable_reason


def test_empty_index_is_reported_unavailable_and_reviewed_mock_index_ready(tmp_path: Path):
    store = SQLiteVectorStore(str(tmp_path / "status.db"))
    settings = RAGSettings(
        _env_file=None,
        RAG_ENABLED=True,
        EMBEDDING_PROVIDER="mock",
        VECTOR_STORE_PATH=str(tmp_path / "status.db"),
    )

    empty = get_rag_status(object(), settings, store)
    assert empty.rag_available is False
    assert empty.rag_mode == "unavailable"
    assert "index is empty" in empty.unavailable_reason

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "breach_note.md").write_text(
        "# Breach of Contract\n\n" + EDUCATIONAL_PASSAGE, encoding="utf-8"
    )
    report = asyncio.run(
        DocumentIngestor(store=store, embedding_provider=MockEmbeddingProvider()).ingest_directory(corpus)
    )
    assert report.documents_processed == 1
    ready = get_rag_status(object(), settings, store)
    assert ready.rag_available is True


def test_markdown_title_provenance_and_cross_id_duplicate_detection(tmp_path: Path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    source = "# Contractual Causation\n\n" + EDUCATIONAL_PASSAGE
    (corpus / "01_causation.md").write_text(source, encoding="utf-8")
    (corpus / "02_copy.md").write_text(source, encoding="utf-8")
    store = SQLiteVectorStore(str(tmp_path / "ingest.db"))
    ingestor = DocumentIngestor(store=store, embedding_provider=MockEmbeddingProvider())

    report = asyncio.run(ingestor.ingest_directory(corpus))

    assert report.documents_processed == 1
    assert report.documents_skipped == 1
    assert report.duplicates_detected == 1
    assert store.document_count() == 1
    document = store.list_documents()[0]
    assert document["title"] == "Contractual Causation"
    metadata = json.loads(document["extra_meta"])
    assert metadata["author"].startswith("UNKNOWN")
    assert metadata["publisher"] == "UNKNOWN"
    assert metadata["source_location"] == "01_causation.md"
    assert metadata["license_status"] == "UNKNOWN"
