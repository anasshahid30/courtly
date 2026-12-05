# Courtly Legal Sources

`raw/` is the canonical source directory. Keep original PDFs unchanged. The scanner prints the resolved directory and scans only that directory; it does not silently fall back to `src/data/raw/`.

The eight existing PDFs were reconciled into `raw/` before this pipeline work. Their SHA-256 hashes matched their corresponding legacy copies. The legacy copies are retained as originals; do not recopy files without checking hashes first.

## Inventory and review

From the repository root:

```powershell
.\.venv\Scripts\python.exe backend\scripts\legal_inventory.py scan
.\.venv\Scripts\python.exe backend\scripts\legal_inventory.py list
.\.venv\Scripts\python.exe backend\scripts\legal_inventory.py unclassified
```

The machine and CSV inventory files record hashes, PDF metadata, status, and review fields. Blank/unknown values remain unknown. Filename hints are not verified jurisdiction or authority classifications. India Code and the local title confirm the Indian Contract Act is Indian legislation, so it is excluded from Pakistani retrieval. Legal identity, source provenance, current legal status, and rights are tracked as separate fields.

Manual classifications survive rescans for matching relative paths. Deleted files are retained as `DELETED` inventory rows. Keep a copy of `inventory.csv` and `inventory_report.json` before bulk edits.

## Local extraction

Extraction is local, page-based, versioned, and non-destructive. It writes derived files under `processed/v1/<document_id>/`; it never changes source PDFs.

```powershell
.\.venv\Scripts\python.exe backend\scripts\extract_legal_pdfs.py
```

Each processed document has `pages.jsonl`, `document.md`, and a manifest containing source hash, page count, text-quality findings, OCR configuration, confidence, failures, and page-level review status. Tesseract 5.4.0 (English `eng` data) was installed locally at `C:\Program Files\Tesseract-OCR\tesseract.exe`. The run OCRed 376 pages (370 textbook scan pages and 6 sparse case-study pages); it reported zero execution failures and zero low-confidence pages. Eight pages remain flagged because OCR did not add usable text (six blank/sparse case-study pages and two sparse textbook pages). Inspect those pages visually before relying on them. The run is resumable and cached by source hash, extractor version, and OCR configuration. Extraction for review does not imply permission to ingest or redistribute.

## Pakistani retrieval eligibility

Official catalogs support the identity of the Pakistan Code Acts and the SECP 2022 Companies Act compilation. Pakistan Code marks the Sale of Goods Act and Partnership Act Under Review, and later schedule amendments mean the local 2022 Companies Act compilation is not established as current. The India Code record confirms that the Indian Contract Act is foreign legislation. The local case digest, educational compilation, textbook, and JSSR article are classified from visible contents and publisher/catalog records where available; source-copy chains and/or complete rights remain unresolved. The JSSR article is CC BY-NC 4.0, which does not establish commercial use or AI training permission for Courtly. All eight remain ineligible for Pakistani corpus ingestion. Possession of a PDF does not establish copyright or processing permission.

The scanner and extraction pipeline were rerun after manual review fields were recorded. The inventory preserves them by relative path. All eight raw files are unchanged: canonical and legacy SHA-256 values match pairwise, and the canonical scanner found zero duplicate groups. No PDF contents were sent to external services, and no original was modified.
