from __future__ import annotations

import socket
from pathlib import Path

import fitz
import pytest

from app.core.legal_inventory import scan_inventory, update_classification


def make_pdf(path: Path, title: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Synthetic legal test fixture")
    if title:
        doc.set_metadata({"title": title, "author": "Synthetic Author"})
    doc.save(path)
    doc.close()


def test_empty_source_directory(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    report = scan_inventory(raw, tmp_path / "inventory.json")
    assert report["summary"]["total_pdf_files"] == 0
    assert (tmp_path / "inventory.csv").exists()


def test_one_valid_pdf(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    make_pdf(raw / "one.pdf", "Synthetic title")
    report = scan_inventory(raw, tmp_path / "inventory.json")
    assert report["summary"]["successfully_inspected"] == 1
    assert report["documents"][0]["title"] == "Synthetic title"


def test_multiple_and_nested_pdfs(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    make_pdf(raw / "one.pdf")
    make_pdf(raw / "nested" / "two.pdf")
    report = scan_inventory(raw, tmp_path / "inventory.json")
    assert report["summary"]["total_pdf_files"] == 2


def test_duplicate_content_detection(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    make_pdf(raw / "copy-a.pdf", "Duplicate")
    (raw / "copy-b.pdf").write_bytes((raw / "copy-a.pdf").read_bytes())
    report = scan_inventory(raw, tmp_path / "inventory.json")
    assert report["summary"]["duplicate_groups"] == 1
    assert report["summary"]["duplicate_files"] == 1


def test_invalid_pdf_handling(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "broken.pdf").write_bytes(b"not a pdf")
    report = scan_inventory(raw, tmp_path / "inventory.json")
    assert report["summary"]["failed_or_unreadable"] == 1
    assert report["documents"][0]["scan_status"] == "ERROR"


def test_password_protected_pdf(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    plain = raw / "plain.pdf"
    make_pdf(plain)
    encrypted = raw / "encrypted.pdf"
    doc = fitz.open(plain)
    doc.save(encrypted, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="test")
    doc.close()
    report = scan_inventory(raw, tmp_path / "inventory.json")
    status_by_name = {row["filename"]: row["scan_status"] for row in report["documents"]}
    assert status_by_name["encrypted.pdf"] in {"PASSWORD_PROTECTED", "ERROR"}


def test_missing_metadata(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    make_pdf(raw / "metadata.pdf")
    report = scan_inventory(raw, tmp_path / "inventory.json")
    assert report["summary"]["missing_metadata_documents"] >= 1


def test_repeated_scan_is_consistent(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    make_pdf(raw / "same.pdf", "Same")
    inventory = tmp_path / "inventory.json"
    first = scan_inventory(raw, inventory)
    second = scan_inventory(raw, inventory)
    assert first["summary"] == second["summary"]
    assert second["documents"][0]["document_id"] == first["documents"][0]["document_id"]


def test_modified_file_and_manual_classification_preserved(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    make_pdf(raw / "modified.pdf", "Old")
    inventory = tmp_path / "inventory.json"
    first = scan_inventory(raw, inventory)
    relative_path = first["documents"][0]["relative_path"]
    update_classification(
        inventory,
        relative_path,
        jurisdiction="Pakistan",
        source_category="PAKISTANI_LEGISLATION",
        authority_level="PRIMARY_AUTHORITY",
        verified_title="Verified manual title",
        verification_status="NEEDS_REVIEW",
        verification_date="2026-12-05",
        source_provenance_status="UNVERIFIED_LOCAL_COPY",
        processing_permission="VERIFIED_NONCOMMERCIAL",
        indexing_permission="VERIFIED_NONCOMMERCIAL",
        training_permission="RESTRICTED",
        redistribution_permission="UNVERIFIED",
        rights_notes="Permissions differ by use.",
        reviewed=True,
    )

    make_pdf(raw / "modified.pdf", "New")
    report = scan_inventory(raw, inventory)
    row = report["documents"][0]
    assert row["title"] == "New"
    assert row["jurisdiction"] == "Pakistan"
    assert row["source_category"] == "PAKISTANI_LEGISLATION"
    assert row["verified_title"] == "Verified manual title"
    assert row["verification_status"] == "NEEDS_REVIEW"
    assert row["processing_permission"] == "VERIFIED_NONCOMMERCIAL"
    assert row["indexing_permission"] == "VERIFIED_NONCOMMERCIAL"
    assert row["training_permission"] == "RESTRICTED"
    assert row["redistribution_permission"] == "UNVERIFIED"
    assert row["reviewed"] is True


def test_deleted_file_is_retained(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    make_pdf(raw / "deleted.pdf")
    inventory = tmp_path / "inventory.json"
    scan_inventory(raw, inventory)
    (raw / "deleted.pdf").unlink()
    report = scan_inventory(raw, inventory)
    assert report["documents"][0]["present_on_disk"] is False
    assert report["documents"][0]["scan_status"] == "DELETED"


def test_missing_directory(tmp_path: Path) -> None:
    report = scan_inventory(tmp_path / "missing", tmp_path / "inventory.json")
    assert report["scan_error"]["scan_status"] == "MISSING_DIRECTORY"


def test_no_external_network_calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args, **kwargs):
        raise AssertionError("External network call attempted")

    monkeypatch.setattr(socket, "create_connection", blocked)
    raw = tmp_path / "raw"
    make_pdf(raw / "local.pdf")
    report = scan_inventory(raw, tmp_path / "inventory.json")
    assert report["summary"]["successfully_inspected"] == 1
