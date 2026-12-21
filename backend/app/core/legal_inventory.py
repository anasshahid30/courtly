from __future__ import annotations

import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import fitz

SOURCE_CATEGORIES = {
    "PAKISTANI_LEGISLATION",
    "PAKISTANI_RULES_REGULATIONS",
    "PAKISTANI_CASE_LAW",
    "PAKISTANI_TEXTBOOK",
    "PAKISTANI_LEGAL_COMMENTARY",
    "GENERAL_LEGAL_EDUCATIONAL",
    "FOREIGN_JURISDICTION",
    "UNKNOWN",
}
AUTHORITY_LEVELS = {
    "PRIMARY_AUTHORITY",
    "SECONDARY_SOURCE",
    "EDUCATIONAL_MATERIAL",
    "UNVERIFIED",
}
COPYRIGHT_STATUSES = {
    "UNVERIFIED",
    "PERMISSION_CONFIRMED",
    "OWNERSHIP_ONLY",
    "COPYRIGHT_RESTRICTION",
    "PUBLIC_DOMAIN",
}

DEFAULT_MANUAL_FIELDS = {
    "jurisdiction": "UNKNOWN",
    "source_category": "UNCLASSIFIED",
    "authority_level": "UNVERIFIED",
    "copyright_status": "UNVERIFIED",
    "processing_permission": "UNVERIFIED",
    "reviewed": False,
}

DEFAULT_REVIEW_FIELDS = {
    "verified_title": "UNKNOWN",
    "document_type": "UNKNOWN",
    "candidate_jurisdiction": "UNKNOWN",
    "issuing_authority": "UNKNOWN",
    "publication_date": "UNKNOWN",
    "amendment_date": "UNKNOWN",
    "source_url": "",
    "language": "UNKNOWN",
    "ingestion_permission": "UNVERIFIED",
    "verification_status": "NEEDS_REVIEW",
    "verification_date": "",
    "source_provenance_status": "UNVERIFIED",
    "legislative_status": "NOT_APPLICABLE",
    "indexing_permission": "UNVERIFIED",
    "training_permission": "UNVERIFIED",
    "redistribution_permission": "UNVERIFIED",
    "rights_notes": "Processing, indexing, training, and redistribution rights not separately verified.",
    "classification_notes": "Unverified source. Keep out of Pakistani-law retrieval until reviewed.",
}
RIGHTS_STATUSES = {
    "UNKNOWN", "UNVERIFIED", "NEEDS_REVIEW", "VERIFIED", "VERIFIED_NONCOMMERCIAL",
    "RESTRICTED", "NOT_APPLICABLE",
}

INVENTORY_FIELDS = [
    "document_id", "filename", "relative_path", "file_extension", "file_size_bytes", "verified_title",
    "sha256", "page_count", "title", "author", "subject", "creator",
    "creation_date", "modification_date", "publication_year", "edition",
    "jurisdiction", "source_category", "authority_level", "copyright_status",
    "document_type", "candidate_jurisdiction", "issuing_authority", "publication_date",
    "amendment_date", "source_url", "language", "ingestion_permission",
    "verification_status", "verification_date", "source_provenance_status",
    "legislative_status", "indexing_permission", "training_permission",
    "redistribution_permission", "rights_notes",
    "classification_notes",
    "processing_status", "scan_status", "processing_permission", "reviewed",
    "present_on_disk", "last_scanned_at", "error",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_document_id(relative_path: str) -> str:
    return hashlib.sha256(relative_path.encode("utf-8")).hexdigest()[:24]


def is_pakistani_corpus_eligible(row: dict[str, Any]) -> bool:
    """Require explicit Pakistan classification, review, and permission."""
    return (
        bool(row.get("present_on_disk", True))
        and str(row.get("jurisdiction", "")).casefold() == "pakistan"
        and row.get("verification_status") == "VERIFIED"
        and row.get("ingestion_permission") == "VERIFIED"
        and row.get("processing_permission") == "VERIFIED"
        and row.get("indexing_permission") == "VERIFIED"
        and row.get("copyright_status") in {"PERMISSION_CONFIRMED", "PUBLIC_DOMAIN"}
        and row.get("source_category") in {
            "PAKISTANI_LEGISLATION", "PAKISTANI_RULES_REGULATIONS",
            "PAKISTANI_CASE_LAW", "PAKISTANI_TEXTBOOK",
            "PAKISTANI_LEGAL_COMMENTARY", "GENERAL_LEGAL_EDUCATIONAL",
        }
    )


def is_noncommercial_licensed_secondary_eligible(row: dict[str, Any]) -> bool:
    """Allow only explicitly licensed, noncommercial secondary-source RAG use.

    This is intentionally separate from Pakistani primary-law eligibility. A
    licensed foreign/comparative article may be stored as secondary educational
    material, but it must never be represented as Pakistani law. The complete
    license and permission scope is required; downloading alone is insufficient.
    """
    def has_verified_text(key: str) -> bool:
        return str(row.get(key, "")).strip().casefold() not in {
            "", "unknown", "unverified", "needs_review", "n/a", "none"
        }

    return (
        bool(row.get("present_on_disk", True))
        and str(row.get("jurisdiction", "")).strip().casefold()
        not in {"", "unknown", "pakistan"}
        and row.get("source_category") in {"GENERAL_LEGAL_EDUCATIONAL", "FOREIGN_JURISDICTION"}
        and row.get("document_type") == "JOURNAL_ARTICLE"
        and row.get("authority_level") in {"SECONDARY_SOURCE", "EDUCATIONAL_MATERIAL"}
        and row.get("verification_status") == "VERIFIED"
        and row.get("copyright_status") == "COPYRIGHT_RESTRICTION"
        and row.get("license_status") == "CC BY-NC 4.0"
        and row.get("license_url") == "https://creativecommons.org/licenses/by-nc/4.0/"
        and str(row.get("source_url", "")).startswith("https://")
        and all(has_verified_text(key) for key in (
            "verified_title", "author", "publisher", "issuing_authority", "relative_path",
            "attribution_requirement",
        ))
        and row.get("ingestion_permission") == "VERIFIED_NONCOMMERCIAL"
        and row.get("processing_permission") == "VERIFIED_NONCOMMERCIAL"
        and row.get("indexing_permission") == "VERIFIED_NONCOMMERCIAL"
        and row.get("redistribution_permission") == "VERIFIED_NONCOMMERCIAL"
        and row.get("commercial_use") == "RESTRICTED"
        and row.get("training_permission") == "RESTRICTED"
    )


def _metadata_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return text if text else ""


def _is_missing_directory(raw_dir: Path) -> dict[str, Any]:
    return {
        "scan_status": "MISSING_DIRECTORY",
        "error": f"Source directory does not exist: {raw_dir}",
    }


def load_existing_inventory(inventory_json: Path) -> dict[str, dict[str, Any]]:
    if not inventory_json.exists():
        return {}
    try:
        data = json.loads(inventory_json.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return {
        row["relative_path"]: row
        for row in data.get("documents", [])
        if isinstance(row, dict) and row.get("relative_path")
    }


def scan_inventory(raw_dir: Path, inventory_json: Path) -> dict[str, Any]:
    raw_dir = raw_dir.resolve()
    existing = load_existing_inventory(inventory_json)
    documents: list[dict[str, Any]] = []

    if not raw_dir.exists():
        summary = _is_missing_directory(raw_dir)
        missing_rows = []
        for relative_path, old in existing.items():
            row = dict(old)
            row.update({
                "present_on_disk": False,
                "scan_status": "MISSING_DIRECTORY",
                "last_scanned_at": datetime.now(UTC).isoformat(),
                "error": summary["error"],
            })
            missing_rows.append(row)
        report = {
            "schema_version": 2,
            "raw_directory": str(raw_dir),
            "last_scan_at": datetime.now(UTC).isoformat(),
            "summary": {
                "total_pdf_files": 0, "successfully_inspected": 0,
                "failed_or_unreadable": 1 if not missing_rows else len(missing_rows),
                "duplicate_files": 0, "duplicate_groups": 0, "missing_metadata_documents": 0,
                "unclassified_documents": 0,
            },
            "duplicates": [], "documents": missing_rows,
            "scan_error": summary,
        }
        write_inventory(raw_dir, inventory_json, report)
        return report

    pdf_paths = sorted((p for p in raw_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"), key=lambda p: p.as_posix().lower())
    seen_hashes: dict[str, list[str]] = {}

    for path in pdf_paths:
        relative_path = path.relative_to(raw_dir).as_posix()
        old = existing.get(relative_path, {})
        now = datetime.now(UTC).isoformat()
        row: dict[str, Any] = {
            "document_id": old.get("document_id") or stable_document_id(relative_path),
            "filename": path.name,
            "relative_path": relative_path,
            "file_extension": path.suffix.lower(),
            "file_size_bytes": 0,
            "sha256": "",
            "page_count": None,
            "title": "", "author": "", "subject": "", "creator": "",
            "creation_date": "", "modification_date": "", "publication_year": "", "edition": "",
            **{field: old.get(field, default) for field, default in DEFAULT_MANUAL_FIELDS.items()},
            **{
                field: old.get(
                    field,
                    old.get("processing_permission", default)
                    if field == "ingestion_permission"
                    else default,
                )
                for field, default in DEFAULT_REVIEW_FIELDS.items()
            },
            "processing_status": old.get("processing_status", "NOT_PROCESSED") if old else "NOT_PROCESSED",
            "scan_status": "", "present_on_disk": True,
            "last_scanned_at": now, "error": "",
        }
        try:
            row["file_size_bytes"] = path.stat().st_size
            row["sha256"] = sha256_file(path)
            seen_hashes.setdefault(row["sha256"], []).append(relative_path)
            doc = fitz.open(path)
            if doc.is_encrypted:
                row["scan_status"] = "PASSWORD_PROTECTED"
                row["error"] = "PDF is encrypted or password-protected."
                doc.close()
            else:
                metadata = doc.metadata or {}
                row.update({
                    "page_count": doc.page_count,
                    "title": _metadata_text(metadata.get("title")),
                    "author": _metadata_text(metadata.get("author")),
                    "subject": _metadata_text(metadata.get("subject")),
                    "creator": _metadata_text(metadata.get("creator")),
                    "creation_date": _metadata_text(metadata.get("creationDate")),
                    "modification_date": _metadata_text(metadata.get("modDate")),
                })
                row["publication_year"] = old.get("publication_year", "")
                row["edition"] = old.get("edition", "")
                if path.name.casefold() == "the-indian-contract-act-1872.pdf" and not old.get("candidate_jurisdiction"):
                    row["candidate_jurisdiction"] = "India (apparent from filename; unverified)"
                    row["classification_notes"] = (
                        "Filename suggests an Indian Act. Verify jurisdiction from the document itself; "
                        "exclude from Pakistani-law retrieval unless an authorized reviewer verifies otherwise."
                    )
                row["scan_status"] = "SUCCESS"
                doc.close()
        except (OSError, RuntimeError, ValueError) as exc:
            row["scan_status"] = "ERROR"
            row["error"] = f"{type(exc).__name__}: {exc}"
        documents.append(row)

    for relative_path, old in existing.items():
        if not any(row["relative_path"] == relative_path for row in documents):
            deleted = dict(old)
            deleted.update({
                "present_on_disk": False,
                "scan_status": "DELETED",
                "last_scanned_at": datetime.now(UTC).isoformat(),
                "error": "File no longer exists in the raw source directory.",
            })
            documents.append(deleted)

    duplicate_groups = [paths for paths in seen_hashes.values() if len(paths) > 1]
    duplicates = [
        {"sha256": digest, "file_count": len(paths), "files": paths}
        for digest, paths in seen_hashes.items() if len(paths) > 1
    ]
    documents.sort(key=lambda row: row["relative_path"].lower())

    success = sum(row["scan_status"] == "SUCCESS" for row in documents if row["present_on_disk"])
    failed = sum(row["scan_status"] in {"ERROR", "PASSWORD_PROTECTED", "MISSING_DIRECTORY"} for row in documents if row["present_on_disk"])
    missing_metadata = sum(
        row["present_on_disk"] and not all(row.get(field) for field in ("title", "author", "subject", "creator"))
        for row in documents
    )
    unclassified = sum(row["present_on_disk"] and row["source_category"] in {"UNKNOWN", "UNCLASSIFIED"} for row in documents)

    report = {
        "schema_version": 2,
        "raw_directory": str(raw_dir),
        "last_scan_at": datetime.now(UTC).isoformat(),
        "summary": {
            "total_pdf_files": len(pdf_paths),
            "successfully_inspected": success,
            "failed_or_unreadable": failed,
            "duplicate_files": sum(len(paths) - 1 for paths in duplicate_groups),
            "duplicate_groups": len(duplicate_groups),
            "missing_metadata_documents": missing_metadata,
            "unclassified_documents": unclassified,
        },
        "duplicates": duplicates,
        "documents": documents,
    }
    write_inventory(raw_dir, inventory_json, report)
    return report


def write_inventory(raw_dir: Path, inventory_json: Path, report: dict[str, Any]) -> None:
    inventory_json.parent.mkdir(parents=True, exist_ok=True)
    inventory_csv = inventory_json.with_name("inventory.csv")
    inventory_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with inventory_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=INVENTORY_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in report["documents"]:
            writer.writerow(row)


def update_classification(
    inventory_json: Path,
    document_id_or_path: str,
    *,
    source_category: str | None = None,
    jurisdiction: str | None = None,
    authority_level: str | None = None,
    copyright_status: str | None = None,
    processing_permission: str | None = None,
    publication_year: str | None = None,
    edition: str | None = None,
    document_type: str | None = None,
    issuing_authority: str | None = None,
    publication_date: str | None = None,
    amendment_date: str | None = None,
    source_url: str | None = None,
    language: str | None = None,
    ingestion_permission: str | None = None,
    verification_status: str | None = None,
    verification_date: str | None = None,
    source_provenance_status: str | None = None,
    legislative_status: str | None = None,
    indexing_permission: str | None = None,
    training_permission: str | None = None,
    redistribution_permission: str | None = None,
    rights_notes: str | None = None,
    classification_notes: str | None = None,
    verified_title: str | None = None,
    candidate_jurisdiction: str | None = None,
    reviewed: bool = False,
) -> dict[str, Any]:
    report = json.loads(inventory_json.read_text(encoding="utf-8"))
    matches = [
        row for row in report["documents"]
        if row["document_id"] == document_id_or_path or row["relative_path"] == document_id_or_path
    ]
    if len(matches) != 1:
        raise ValueError("No unique document matched that document ID or relative path.")

    row = matches[0]
    if source_category is not None:
        if source_category not in SOURCE_CATEGORIES:
            raise ValueError(f"Invalid source category: {source_category}")
        row["source_category"] = source_category
    if jurisdiction is not None:
        row["jurisdiction"] = jurisdiction
    if authority_level is not None:
        if authority_level not in AUTHORITY_LEVELS:
            raise ValueError(f"Invalid authority level: {authority_level}")
        row["authority_level"] = authority_level
    if copyright_status is not None:
        if copyright_status not in COPYRIGHT_STATUSES:
            raise ValueError(f"Invalid copyright status: {copyright_status}")
        row["copyright_status"] = copyright_status
    if processing_permission is not None:
        row["processing_permission"] = processing_permission
        row["ingestion_permission"] = processing_permission
    if publication_year is not None:
        row["publication_year"] = publication_year
    if edition is not None:
        row["edition"] = edition
    for field, value in {
        "verified_title": verified_title,
        "document_type": document_type,
        "issuing_authority": issuing_authority,
        "publication_date": publication_date,
        "amendment_date": amendment_date,
        "source_url": source_url,
        "language": language,
        "ingestion_permission": ingestion_permission,
        "verification_status": verification_status,
        "verification_date": verification_date,
        "source_provenance_status": source_provenance_status,
        "legislative_status": legislative_status,
        "indexing_permission": indexing_permission,
        "training_permission": training_permission,
        "redistribution_permission": redistribution_permission,
        "rights_notes": rights_notes,
        "classification_notes": classification_notes,
        "candidate_jurisdiction": candidate_jurisdiction,
    }.items():
        if value is not None:
            row[field] = value
    if row["verification_status"] not in RIGHTS_STATUSES | {"SYNTHETIC", "FOREIGN_JURISDICTION"}:
        raise ValueError("verification_status must use an explicit verification status.")
    for field in (
        "ingestion_permission", "processing_permission", "indexing_permission",
        "training_permission", "redistribution_permission",
    ):
        if row.get(field, "UNVERIFIED") not in RIGHTS_STATUSES:
            raise ValueError(f"{field} must use an explicit permission status.")
    row["reviewed"] = reviewed
    row["last_reviewed_at"] = datetime.now(UTC).isoformat()

    inventory_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_inventory(Path(report["raw_directory"]), inventory_json, report)
    return row
