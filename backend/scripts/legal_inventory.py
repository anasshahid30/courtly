from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.legal_inventory import (  # noqa: E402
    AUTHORITY_LEVELS,
    COPYRIGHT_STATUSES,
    SOURCE_CATEGORIES,
    RIGHTS_STATUSES,
    scan_inventory,
    update_classification,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INVENTORY = REPO_ROOT / "data" / "legal_sources" / "inventory_report.json"
DEFAULT_DATA_RAW = REPO_ROOT / "data" / "legal_sources" / "raw"


def default_raw_dir() -> Path:
    return DEFAULT_DATA_RAW


def print_document(row: dict) -> None:
    print(f"{row['document_id']}  {row['relative_path']}")
    print(f"  category={row['source_category']}  jurisdiction={row['jurisdiction']}  authority={row['authority_level']}")
    print(f"  title={row.get('title') or 'UNKNOWN'}  pages={row.get('page_count') or 'UNKNOWN'}  status={row['scan_status']}")


def command_scan(args: argparse.Namespace) -> int:
    raw_dir = Path(args.raw_dir).resolve() if args.raw_dir else default_raw_dir()
    inventory_json = Path(args.inventory).resolve() if args.inventory else DEFAULT_INVENTORY
    print(f"Scanning source directory: {raw_dir}")
    report = scan_inventory(raw_dir, inventory_json)
    summary = report["summary"]
    print(json.dumps(summary, indent=2))
    if report.get("scan_error"):
        print(f"Scan error: {report['scan_error']['error']}", file=sys.stderr)
    for duplicate in report["duplicates"]:
        print("Duplicate:")
        for filename in duplicate["files"]:
            print(f"  - {filename}")
    for row in report["documents"]:
        if row["scan_status"] in {"ERROR", "PASSWORD_PROTECTED", "MISSING_DIRECTORY"}:
            print(f"Error: {row['filename']}: {row['error']}", file=sys.stderr)
    return 1 if report.get("scan_error") or summary["failed_or_unreadable"] else 0


def load_report(inventory_json: Path) -> dict:
    if not inventory_json.exists():
        raise SystemExit("Inventory not found. Run the scanner first.")
    return json.loads(inventory_json.read_text(encoding="utf-8"))


def command_list(args: argparse.Namespace) -> int:
    inventory_json = Path(args.inventory).resolve() if args.inventory else DEFAULT_INVENTORY
    report = load_report(inventory_json)
    for row in report["documents"]:
        if args.unclassified and row["source_category"] not in {"UNKNOWN", "UNCLASSIFIED"}:
            continue
        print_document(row)
    return 0


def command_view(args: argparse.Namespace) -> int:
    inventory_json = Path(args.inventory).resolve() if args.inventory else DEFAULT_INVENTORY
    report = load_report(inventory_json)
    matches = [
        row for row in report["documents"]
        if row["document_id"] == args.document or row["relative_path"] == args.document
    ]
    if len(matches) != 1:
        raise SystemExit("No unique document matched that ID or relative path.")
    print(json.dumps(matches[0], indent=2, ensure_ascii=False))
    return 0


def command_update(args: argparse.Namespace) -> int:
    inventory_json = Path(args.inventory).resolve() if args.inventory else DEFAULT_INVENTORY
    row = update_classification(
        inventory_json,
        args.document,
        source_category=args.source_category,
        jurisdiction=args.jurisdiction,
        authority_level=args.authority_level,
        copyright_status=args.copyright_status,
        processing_permission=args.processing_permission,
        publication_year=args.publication_year,
        edition=args.edition,
        document_type=args.document_type,
        issuing_authority=args.issuing_authority,
        publication_date=args.publication_date,
        amendment_date=args.amendment_date,
        source_url=args.source_url,
        language=args.language,
        ingestion_permission=args.ingestion_permission,
        verification_status=args.verification_status,
        verification_date=args.verification_date,
        source_provenance_status=args.source_provenance_status,
        legislative_status=args.legislative_status,
        indexing_permission=args.indexing_permission,
        training_permission=args.training_permission,
        redistribution_permission=args.redistribution_permission,
        rights_notes=args.rights_notes,
        verified_title=args.verified_title,
        classification_notes=args.classification_notes,
        candidate_jurisdiction=args.candidate_jurisdiction,
        reviewed=args.reviewed,
    )
    print("Updated:")
    print_document(row)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Courtly local legal PDF inventory")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan = subparsers.add_parser("scan", help="Scan PDF files and update inventory")
    scan.add_argument("--raw-dir", help="Override the source directory")
    scan.add_argument("--inventory", help="Override the inventory JSON path")
    scan.set_defaults(func=command_scan)

    for name, help_text in (("list", "View all documents"), ("unclassified", "View unclassified documents")):
        sub = subparsers.add_parser(name, help=help_text)
        sub.add_argument("--inventory", help="Override the inventory JSON path")
        sub.set_defaults(func=command_list, unclassified=name == "unclassified")

    view = subparsers.add_parser("view", help="Inspect one document's inventory metadata")
    view.add_argument("document", help="Document ID or relative path")
    view.add_argument("--inventory", help="Override the inventory JSON path")
    view.set_defaults(func=command_view)

    update = subparsers.add_parser("update", help="Set manual classification and review fields")
    update.add_argument("document", help="Document ID or relative path")
    update.add_argument("--source-category", choices=sorted(SOURCE_CATEGORIES))
    update.add_argument("--jurisdiction")
    update.add_argument("--authority-level", choices=sorted(AUTHORITY_LEVELS))
    update.add_argument("--copyright-status", choices=sorted(COPYRIGHT_STATUSES))
    update.add_argument("--processing-permission")
    update.add_argument("--publication-year")
    update.add_argument("--edition")
    update.add_argument("--document-type")
    update.add_argument("--verified-title")
    update.add_argument("--issuing-authority")
    update.add_argument("--publication-date")
    update.add_argument("--amendment-date")
    update.add_argument("--source-url")
    update.add_argument("--language")
    update.add_argument("--ingestion-permission", choices=sorted(RIGHTS_STATUSES))
    update.add_argument("--indexing-permission", choices=sorted(RIGHTS_STATUSES))
    update.add_argument("--training-permission", choices=sorted(RIGHTS_STATUSES))
    update.add_argument("--redistribution-permission", choices=sorted(RIGHTS_STATUSES))
    update.add_argument("--verification-status", choices=sorted(RIGHTS_STATUSES | {"SYNTHETIC", "FOREIGN_JURISDICTION"}))
    update.add_argument("--verification-date")
    update.add_argument("--source-provenance-status")
    update.add_argument("--legislative-status")
    update.add_argument("--rights-notes")
    update.add_argument("--classification-notes")
    update.add_argument("--candidate-jurisdiction")
    update.add_argument("--reviewed", action="store_true")
    update.add_argument("--inventory", help="Override the inventory JSON path")
    update.set_defaults(func=command_update)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
