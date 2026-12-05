from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.legal_pdf import extract_pdf_for_review  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
INVENTORY = REPO_ROOT / "data" / "legal_sources" / "inventory_report.json"
RAW_DIR = REPO_ROOT / "data" / "legal_sources" / "raw"
OUTPUT_DIR = REPO_ROOT / "data" / "legal_sources" / "processed" / "v1"


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract canonical legal PDFs page by page for local review.")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--inventory", type=Path, default=INVENTORY)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--no-ocr", action="store_true", help="Never invoke Tesseract OCR.")
    args = parser.parse_args()

    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    if not args.raw_dir.is_dir():
        raise SystemExit(f"Canonical source directory does not exist: {args.raw_dir.resolve()}")
    rows = [row for row in inventory.get("documents", []) if row.get("present_on_disk")]
    print(f"Source directory: {args.raw_dir.resolve()}")
    print(f"Review output directory: {args.output_dir.resolve()}")
    results = []
    for row in rows:
        source = (args.raw_dir / row["relative_path"]).resolve()
        if args.raw_dir.resolve() not in source.parents:
            raise SystemExit(f"Unsafe source path in inventory: {row['relative_path']}")
        destination = args.output_dir / str(row["document_id"])
        result = extract_pdf_for_review(
            source,
            destination,
            document_id=row["document_id"],
            classification=row,
            enable_ocr=not args.no_ocr,
        )
        results.append(result)
        print(
            f"{row['filename']}: {result.get('status')} "
            f"pages={result.get('page_count', 0)} low_text={result.get('pages_with_low_text', 0)} "
            f"ocr_completed={result.get('ocr_completed_pages', 0)} "
            f"ocr_failed={result.get('ocr_failed_pages', 0)} "
            f"ocr_low_confidence={result.get('ocr_low_confidence_pages', 0)} "
            f"ocr_remaining={result.get('ocr_required_pages', 0)} "
            f"pakistan_corpus_eligible={result.get('eligible_for_pakistani_law_corpus', False)}"
        )

    summary = {
        "documents": len(results),
        "completed": sum(result.get("status", "").startswith("COMPLETED") for result in results),
        "failed": sum(result.get("status") == "FAILED" for result in results),
        "ocr_completed_pages": sum(result.get("ocr_completed_pages", 0) for result in results),
        "ocr_failed_pages": sum(result.get("ocr_failed_pages", 0) for result in results),
        "ocr_low_confidence_pages": sum(result.get("ocr_low_confidence_pages", 0) for result in results),
        "ocr_required_pages": sum(result.get("ocr_required_pages", 0) for result in results),
        "pages_with_low_text": sum(result.get("pages_with_low_text", 0) for result in results),
        "pakistani_corpus_eligible": sum(
            result.get("eligible_for_pakistani_law_corpus", False) for result in results
        ),
    }
    print(json.dumps(summary, indent=2))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
