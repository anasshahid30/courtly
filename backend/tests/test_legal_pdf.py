from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import fitz

from app.core.legal_inventory import is_pakistani_corpus_eligible
from app.core.legal_pdf import extract_pdf_for_review


def _pdf(path: Path, pages: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open() as document:
        for text in pages:
            page = document.new_page()
            if text:
                page.insert_text((72, 72), text)
        document.save(path)


def test_extraction_preserves_page_numbers_text_and_source_hash(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    _pdf(source, ["Section 1. Synthetic fixture text preserves exact wording for page-level traceability.", "Second page wording is preserved with its original page number."])
    before = source.read_bytes()
    out = tmp_path / "processed" / "doc-1"
    result = extract_pdf_for_review(source, out, document_id="doc-1", enable_ocr=False)

    assert result["status"] == "COMPLETED"
    assert result["page_count"] == 2
    pages = [json.loads(line) for line in (out / "pages.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [page["page_number"] for page in pages] == [1, 2]
    assert "Section 1." in pages[0]["text"]
    assert "Second page" in pages[1]["text"]
    assert source.read_bytes() == before
    assert result["eligible_for_pakistani_law_corpus"] is False
    assert extract_pdf_for_review(source, out, document_id="doc-1", enable_ocr=False) == result


def test_sparse_page_reports_ocr_need_without_claiming_ocr(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "scanned.pdf"
    _pdf(source, [""])
    monkeypatch.setattr("app.core.legal_pdf._tesseract_command", lambda: None)
    result = extract_pdf_for_review(
        source, tmp_path / "processed" / "scan", document_id="scan", enable_ocr=True
    )
    page = json.loads(
        (tmp_path / "processed" / "scan" / "pages.jsonl").read_text(encoding="utf-8")
    )
    assert result["status"] == "COMPLETED_WITH_REVIEW"
    assert result["ocr_required_pages"] == 1
    assert result["ocr_completed_pages"] == 0
    assert page["ocr_status"] == "OCR_REQUIRED_TESSERACT_UNAVAILABLE"


def test_pakistan_corpus_eligibility_requires_explicit_review_and_permission() -> None:
    row = {
        "present_on_disk": True,
        "jurisdiction": "Pakistan",
        "source_category": "PAKISTANI_LEGISLATION",
        "verification_status": "VERIFIED",
        "ingestion_permission": "VERIFIED",
        "processing_permission": "VERIFIED",
        "indexing_permission": "VERIFIED",
        "copyright_status": "PUBLIC_DOMAIN",
    }
    assert is_pakistani_corpus_eligible(row)
    assert not is_pakistani_corpus_eligible({**row, "verification_status": "NEEDS_REVIEW"})
    assert not is_pakistani_corpus_eligible({**row, "jurisdiction": "UNKNOWN"})
    assert not is_pakistani_corpus_eligible({**row, "copyright_status": "UNVERIFIED"})
    assert not is_pakistani_corpus_eligible({**row, "indexing_permission": "VERIFIED_NONCOMMERCIAL"})
    assert not is_pakistani_corpus_eligible({**row, "source_category": "FOREIGN_JURISDICTION"})


def test_ocr_retains_document_page_mapping_and_confidence(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "ocr.pdf"
    _pdf(source, [""])
    monkeypatch.setattr(
        "app.core.legal_pdf._ocr_configuration",
        lambda _enabled: {
            "executable": "fake-tesseract", "version": "fake-v1", "language": "eng",
            "available_languages": ["eng", "osd"], "dpi": 220, "psm": 1,
        },
    )
    tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "5\t1\t1\t1\t1\t1\t10\t10\t50\t20\t91.5\tScanned\n"
        "5\t1\t1\t1\t1\t2\t65\t10\t45\t20\t88.5\tsection\n"
        "5\t1\t1\t1\t1\t3\t112\t10\t20\t20\t90.0\t7\n"
    )
    monkeypatch.setattr(
        "app.core.legal_pdf.subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(stdout=tsv.encode("utf-8")),
    )
    output = tmp_path / "processed" / "ocr"
    result = extract_pdf_for_review(source, output, document_id="ocr-doc")
    page = json.loads((output / "pages.jsonl").read_text(encoding="utf-8"))
    assert result["ocr_completed_pages"] == 1
    assert page["document_id"] == "ocr-doc"
    assert page["page_number"] == 1
    assert page["extraction_method"] == "tesseract_eng"
    assert page["text"] == "Scanned section 7"
    assert page["ocr_mean_confidence"] == 90.0


def test_ocr_failures_are_recorded_and_do_not_fabricate_text(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "ocr-fail.pdf"
    _pdf(source, [""])
    monkeypatch.setattr(
        "app.core.legal_pdf._ocr_configuration",
        lambda _enabled: {
            "executable": "fake-tesseract", "version": "fake-v1", "language": "eng",
            "available_languages": ["eng"], "dpi": 220, "psm": 1,
        },
    )

    def fail(*_args, **_kwargs):
        raise subprocess.CalledProcessError(1, "fake-tesseract")

    monkeypatch.setattr("app.core.legal_pdf.subprocess.run", fail)
    output = tmp_path / "processed" / "failed"
    result = extract_pdf_for_review(source, output, document_id="fail-doc")
    page = json.loads((output / "pages.jsonl").read_text(encoding="utf-8"))
    assert result["ocr_failed_pages"] == 1
    assert page["ocr_status"] == "OCR_FAILED:CalledProcessError"
    assert page["text"] == ""
    assert page["quality"]["needs_review"] is True
