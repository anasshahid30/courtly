"""Local, page-preserving PDF extraction for legal-source review."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import fitz

from app.core.legal_inventory import is_pakistani_corpus_eligible

EXTRACTOR_VERSION = "1.1"
MIN_PAGE_TEXT_CHARS = 40
OCR_DPI = 220
OCR_PSM = 1
MIN_OCR_CONFIDENCE = 45.0


def _tesseract_command() -> str | None:
    configured = os.environ.get("COURTLY_TESSERACT_CMD", "").strip()
    if configured:
        return str(Path(configured).expanduser().resolve()) if Path(configured).is_file() else None
    found = shutil.which("tesseract")
    if found:
        return found
    windows_default = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    return str(windows_default) if windows_default.is_file() else None


def _ocr_configuration(enable_ocr: bool) -> dict[str, Any]:
    executable = _tesseract_command() if enable_ocr else None
    language = os.environ.get("COURTLY_TESSERACT_LANG", "eng").strip() or "eng"
    version = "unavailable"
    languages: list[str] = []
    if executable:
        try:
            version_result = subprocess.run(
                [executable, "--version"], capture_output=True, text=True,
                check=True, timeout=15,
            )
            version = (version_result.stdout or version_result.stderr).splitlines()[0]
            lang_result = subprocess.run(
                [executable, "--list-langs"], capture_output=True, text=True,
                check=True, timeout=15,
            )
            languages = (lang_result.stdout or "").splitlines()[1:]
            languages = [item.strip() for item in languages if item.strip()]
        except (OSError, subprocess.SubprocessError, IndexError):
            version = "unavailable"
            languages = []
    return {
        "executable": executable,
        "version": version,
        "language": language,
        "available_languages": languages,
        "language_available": language in languages,
        "configuration_error": (
            None if not executable or language in languages
            else f"Tesseract language data '{language}' is not installed."
        ),
        "dpi": OCR_DPI,
        "psm": OCR_PSM,
    }


def _ocr_rows_to_text_and_confidence(tsv: str) -> tuple[str, float | None]:
    grouped: dict[tuple[str, str, str, str], list[str]] = {}
    confidences: list[float] = []
    reader = csv.DictReader(io.StringIO(tsv), delimiter="\t")
    for row in reader:
        if row.get("level") != "5":
            continue
        token = (row.get("text") or "").strip()
        if not token:
            continue
        key = tuple(row.get(name, "0") for name in (
            "page_num", "block_num", "par_num", "line_num"
        ))
        grouped.setdefault(key, []).append(token)
        try:
            confidence = float(row.get("conf", "-1"))
            if confidence >= 0:
                confidences.append(confidence)
        except (TypeError, ValueError):
            pass
    lines = [" ".join(words) for words in grouped.values()]
    mean_confidence = sum(confidences) / len(confidences) if confidences else None
    return "\n".join(lines), round(mean_confidence, 2) if mean_confidence is not None else None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_pdf_for_review(
    source: Path,
    output_dir: Path,
    *,
    document_id: str,
    classification: dict[str, Any] | None = None,
    enable_ocr: bool = True,
) -> dict[str, Any]:
    """Extract page text without modifying the source PDF.

    The output is for review only. Callers must separately verify source
    classification and permission before any corpus ingestion.
    """
    source = source.resolve()
    source_hash = file_sha256(source)
    manifest_path = output_dir / "manifest.json"
    checkpoint_path = output_dir / "pages.checkpoint.jsonl"
    checkpoint_meta_path = output_dir / "checkpoint.json"
    ocr_config = _ocr_configuration(enable_ocr)
    ocr_fingerprint = hashlib.sha256(
        json.dumps(ocr_config, sort_keys=True).encode("utf-8")
    ).hexdigest()
    classification_fingerprint = hashlib.sha256(
        json.dumps(classification or {}, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if manifest_path.is_file():
        try:
            previous = json.loads(manifest_path.read_text(encoding="utf-8"))
            if (
                previous.get("source_sha256") == source_hash
                and previous.get("extractor_version") == EXTRACTOR_VERSION
                and previous.get("ocr_fingerprint") == ocr_fingerprint
                and previous.get("status", "").startswith("COMPLETED")
            ):
                previous["classification"] = classification or {}
                previous["classification_fingerprint"] = classification_fingerprint
                previous["eligible_for_pakistani_law_corpus"] = is_pakistani_corpus_eligible(
                    classification or {}
                )
                _atomic_write(manifest_path, json.dumps(previous, indent=2, ensure_ascii=False) + "\n")
                return previous
        except (OSError, json.JSONDecodeError):
            pass

    output_dir.mkdir(parents=True, exist_ok=True)
    tesseract = ocr_config["executable"] if ocr_config.get("language_available", True) else None
    language = ocr_config["language"]
    cached_rows: dict[int, dict[str, Any]] = {}
    try:
        checkpoint_meta = json.loads(checkpoint_meta_path.read_text(encoding="utf-8"))
        if (
            checkpoint_meta.get("source_sha256") == source_hash
            and checkpoint_meta.get("extractor_version") == EXTRACTOR_VERSION
            and checkpoint_meta.get("ocr_fingerprint") == ocr_fingerprint
        ):
            for line in checkpoint_path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                cached_rows[int(row["page_number"])] = row
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        cached_rows = {}
    _atomic_write(
        checkpoint_meta_path,
        json.dumps({
            "source_sha256": source_hash,
            "extractor_version": EXTRACTOR_VERSION,
            "ocr_fingerprint": ocr_fingerprint,
            "classification_fingerprint": classification_fingerprint,
        }, indent=2) + "\n",
    )
    if not cached_rows:
        checkpoint_path.write_text("", encoding="utf-8")

    page_rows: list[dict[str, Any]] = []
    page_texts: list[str] = []
    try:
        with fitz.open(source) as pdf:
            if pdf.is_encrypted:
                raise ValueError("Encrypted PDF cannot be inspected without a password.")
            metadata = pdf.metadata or {}
            for index, page in enumerate(pdf):
                page_number = index + 1
                if page_number in cached_rows:
                    cached = cached_rows[page_number]
                    page_rows.append(cached)
                    page_texts.append(cached["text"])
                    continue
                text = page.get_text("text", sort=True) or ""
                method = "pymupdf"
                nonspace = sum(not character.isspace() for character in text)
                needs_ocr = nonspace < MIN_PAGE_TEXT_CHARS
                ocr_status = "NOT_NEEDED"
                ocr_confidence = None
                if needs_ocr:
                    if not enable_ocr:
                        ocr_status = "DISABLED"
                    elif not tesseract:
                        ocr_status = (
                            "OCR_REQUIRED_TESSERACT_UNAVAILABLE"
                            if not ocr_config.get("executable")
                            else "OCR_REQUIRED_LANGUAGE_UNAVAILABLE"
                        )
                    else:
                        try:
                            image = page.get_pixmap(dpi=OCR_DPI, alpha=False, annots=False).tobytes("png")
                            tsv = subprocess.run(
                                [tesseract, "stdin", "stdout", "-l", language,
                                 "--psm", str(OCR_PSM), "tsv"],
                                input=image,
                                capture_output=True,
                                text=False,
                                check=True,
                                timeout=180,
                            ).stdout.decode("utf-8-sig", errors="replace")
                            ocr, ocr_confidence = _ocr_rows_to_text_and_confidence(tsv)
                            if sum(not c.isspace() for c in ocr) > nonspace:
                                text = ocr
                                method = f"tesseract_{language}"
                                ocr_status = (
                                    "LOW_CONFIDENCE_REVIEW"
                                    if ocr_confidence is None or ocr_confidence < MIN_OCR_CONFIDENCE
                                    else "COMPLETED"
                                )
                            else:
                                ocr_status = "COMPLETED_NO_IMPROVEMENT"
                        except (OSError, subprocess.SubprocessError) as exc:
                            ocr_status = f"OCR_FAILED:{type(exc).__name__}"
                text = text.replace("\r\n", "\n").replace("\r", "\n")
                page_texts.append(text)
                page_rows.append({
                    "document_id": document_id,
                    "page_number": page_number,
                    "text": text,
                    "extraction_method": method,
                    "ocr_status": ocr_status,
                    "ocr_mean_confidence": ocr_confidence,
                    "quality": {
                        "character_count": len(text),
                        "non_whitespace_characters": sum(not c.isspace() for c in text),
                        "replacement_character_count": text.count("\ufffd"),
                        "ocr_mean_confidence": ocr_confidence,
                        "hyphenated_line_endings": sum(
                            1 for line in text.splitlines() if line.rstrip().endswith("-")
                        ),
                        "needs_review": (
                            len(text.strip()) < MIN_PAGE_TEXT_CHARS
                            or text.count("\ufffd") > 0
                            or ocr_status == "LOW_CONFIDENCE_REVIEW"
                            or ocr_status.startswith("OCR_FAILED")
                        ),
                    },
                })
                with checkpoint_path.open("a", encoding="utf-8", newline="\n") as checkpoint:
                    checkpoint.write(json.dumps(page_rows[-1], ensure_ascii=False) + "\n")
                    checkpoint.flush()
                    os.fsync(checkpoint.fileno())
            metadata_summary = {
                key: str(metadata.get(key) or "")
                for key in ("title", "author", "subject", "creator", "creationDate", "modDate")
            }
    except (
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        UnicodeError,
        subprocess.SubprocessError,
    ) as exc:
        report = {
            "document_id": document_id,
            "source_file": source.name,
            "source_sha256": source_hash,
            "extractor_version": EXTRACTOR_VERSION,
            "status": "FAILED",
            "error": f"{type(exc).__name__}: {exc}",
            "ocr_config": ocr_config,
            "ocr_fingerprint": ocr_fingerprint,
            "classification_fingerprint": classification_fingerprint,
            "completed_at": datetime.now(UTC).isoformat(),
        }
        _atomic_write(manifest_path, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        return report

    safe_classification = classification or {}
    verified_pakistan = is_pakistani_corpus_eligible(safe_classification)
    jsonl = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in page_rows)
    markdown = "\n\n".join(
        f"## Page {row['page_number']}\n\n{row['text']}" for row in page_rows
    ) + "\n"
    _atomic_write(output_dir / "pages.jsonl", jsonl)
    _atomic_write(output_dir / "document.md", markdown)
    low_text_pages = sum(row["quality"]["needs_review"] for row in page_rows)
    report = {
        "document_id": document_id,
        "source_file": source.name,
        "source_sha256": source_hash,
        "extractor_version": EXTRACTOR_VERSION,
        "ocr_config": ocr_config,
        "ocr_fingerprint": ocr_fingerprint,
        "classification_fingerprint": classification_fingerprint,
        "status": "COMPLETED_WITH_REVIEW" if low_text_pages else "COMPLETED",
        "page_count": len(page_rows),
        "pages_with_low_text": low_text_pages,
        "ocr_required_pages": sum(
            row["ocr_status"].startswith("OCR_REQUIRED_") for row in page_rows
        ),
        "ocr_completed_pages": sum(
            row["ocr_status"] in {
                "COMPLETED", "COMPLETED_NO_IMPROVEMENT", "LOW_CONFIDENCE_REVIEW"
            }
            for row in page_rows
        ),
        "ocr_failed_pages": sum(row["ocr_status"].startswith("OCR_FAILED") for row in page_rows),
        "ocr_low_confidence_pages": sum(row["ocr_status"] == "LOW_CONFIDENCE_REVIEW" for row in page_rows),
        "ocr_no_improvement_pages": sum(row["ocr_status"] == "COMPLETED_NO_IMPROVEMENT" for row in page_rows),
        "total_extracted_characters": sum(len(text) for text in page_texts),
        "average_characters_per_page": round(
            sum(len(text) for text in page_texts) / len(page_texts), 2
        ) if page_texts else 0,
        "pdf_metadata": metadata_summary,
        "classification": safe_classification,
        "eligible_for_pakistani_law_corpus": verified_pakistan,
        "outputs": ["pages.jsonl", "document.md"],
        "completed_at": datetime.now(UTC).isoformat(),
    }
    _atomic_write(manifest_path, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    checkpoint_path.unlink(missing_ok=True)
    checkpoint_meta_path.unlink(missing_ok=True)
    return report


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)
