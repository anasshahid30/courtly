# Courtly Phase 9A Final Verification Report

**Review date:** 2026-12-05  
**Scope:** Phase 9A Legal Data Inventory & Source Classification only

## Verdict

**Phase 9A acceptance: NOT COMPLETE (blocked).** The canonical collection was scanned successfully, all eight PDFs were inspected and hash-verified, and all 12 Phase 9A inventory tests passed. The required broader backend regression run has eight failures, so the complete verification gate is not green. The failures appear outside the inventory feature and are listed below for follow-up. No Phase 9B work was started.

## Canonical directory and reconciliation

The canonical source directory is `data/legal_sources/raw/`. The scanner default (`backend/scripts/legal_inventory.py`) resolves to that directory and prints the absolute directory before scanning. The documentation in `data/legal_sources/README.md` states that the scanner does not fall back to `src/data/raw/`.

Both the canonical directory and legacy `src/data/raw/` contain the same eight named PDFs. The canonical copies were already present when this task began. No PDF was copied, deleted, renamed, or overwritten during this verification. SHA-256 comparisons between every canonical and legacy file matched, and inventory hashes match the canonical files. This preserves the legacy originals while keeping the canonical collection available; it also means the two existing copies remain on disk.

The default scan reported **8 total, 8 successfully inspected, 0 failed/unreadable**, and wrote `data/legal_sources/inventory.csv` and `data/legal_sources/inventory_report.json` with the canonical source path.

## PDF inventory and SHA-256

| PDF | SHA-256 |
| --- | --- |
| `37-international-business-law-and-regulations-tauseef-adeel-hassan.pdf` | `21830ccd59ab553d3c38798b0bc122e03ccc2a53e8cd3c45a7969661556d113c` |
| `Case Study on Selected Cases by Mr Justice Shabbir Ahmed.pdf` | `a9ddd01093f7158f502559e41e77877a884b51317b5a9e8da726c72e100cfbe5` |
| `case_studies.pdf` | `85b392f0d7c2ad649780b5dcd167c13eaec3ed513efb013c3925d0d97520781f` |
| `sale_of_goods_act-_1930-pdf.pdf` | `ee783e02f571e02573ba60abab1ec25cb0e09931e2ffefa514dac2ae85c50a8f` |
| `The-Company-Act-2017-updated-18.8.2022.pdf` | `55243877bb5121239167d86cea335c2509b9e1aec91f3b9d0176cb0a7b1e715b` |
| `The-Indian-Contract-Act-1872.pdf` | `512ce1b2d97af52294ee68783683df0d65e229ca0a143d5a4cd7fea0cefcc29d` |
| `THE-PARTNERSHIP-ACT-1932-adalatonline.pk_.pdf` | `10b673619590ee624b242c187bb6856c044358b01dce6c50e91a5b292e745c3e` |
| `toaz.info-business-law-by-khalid-mehmood-cheemapdf-pr_9577501ff271869bc7d376524b1c04c1.pdf` | `f906df3056f6d89449210358e2b6b3ff0d509a63e50de99a6a24088c2b535593` |

All eight canonical hashes matched the corresponding legacy file hashes and the inventory records. No original PDF modification was observed during the work.

## Inventory integrity checks

| Check | Result |
| --- | --- |
| Canonical PDFs discovered | **8** |
| Successfully inspected (metadata/page count only) | **8** |
| Inspection failures | **0** |
| Duplicate detection on canonical collection | **0 duplicate files; 0 groups** |
| Duplicate detection positive-path test | **Passed** (synthetic duplicate fixture detected) |
| Missing metadata | **7 documents** lack at least one of title, author, subject, or creator; blank values remain blank |
| Classification state | **8 unclassified**; jurisdiction `UNKNOWN`; authority, copyright, and permission `UNVERIFIED`; reviewed `false` |
| Pre-existing manual classifications | **None present** in the existing eight records |
| Classification retention | **Passed** using a test that assigns manual fields, changes a PDF at the same relative path, and rescans |
| Deleted-file handling | **Passed** using a test; deleted rows remain in inventory as `DELETED` and `present_on_disk=false` |
| Network behavior | **Passed** blocked-network test; scanner uses local files only |

No jurisdiction or authority was assigned from a filename. The scan read PDF metadata and page counts only. No PDF text extraction or OCR was performed. No external API calls were made. `courtly_rag.db` was not modified.

## Test execution

Environment check: the existing `.venv` already had `pytest==9.1.1` and `PyMuPDF==1.26.7`, both declared in `backend/requirements.txt`. No dependency installation or virtual environment recreation was needed.

The initial pytest attempt failed before test setup because pytest could not access its default temporary directory under the user profile. Rerunning with workspace-local `--basetemp` and `-p no:cacheprovider` resolved that environment restriction.

- `python -m pytest backend/tests/test_legal_inventory.py -q --basetemp=backend/.phase9a-test-scratch/pytest-tmp -p no:cacheprovider` — **12 passed, 0 failed, 0 skipped, 0 errors**.
- `python -m pytest backend/tests -q --basetemp=backend/.phase9a-test-scratch/regression-tmp -p no:cacheprovider` — **263 passed, 8 failed, 0 skipped, 0 errors**.

The eight regression failures were six `test_appeals.py` cases, `test_config_and_security.py::test_production_without_jwt_secret_fails_to_start`, and `test_roles.py::test_manage_py_make_admin_cli`. The appeals failures observed unexpected 404 responses / missing session IDs. The latter two subprocess tests could not import `app` or locate the expected `backend/app/manage.py` path from their hard-coded `Downloads\\courtly-main\\courtly-main` location. None concerns the legal inventory module. These existing backend failures remain separate regression limitations; no unrelated application code was changed to address them.

## Files changed in this task

- `data/legal_sources/inventory.csv` — refreshed by the default canonical scan.
- `data/legal_sources/inventory_report.json` — refreshed with canonical directory, current hashes, metadata, and scan results.
- `PHASE_9A_REPORT.md` — this final verification report.

The scanner default and source-directory console message, plus the README's canonical-path/no-fallback documentation, were already present in the working tree and were verified; no edits to those files were necessary. `backend/requirements.txt` already declared the required test and PDF metadata dependencies; no dependency edits were made.

## Remaining limitations

- Seven PDFs have incomplete descriptive metadata; this remains represented as missing rather than inferred.
- All eight records remain unclassified and unreviewed. Copyright status and processing permission are unverified.
- Existing identical copies remain in both canonical and legacy directories to preserve every original; this task did not create additional copies.
- The broader backend regression suite has the eight unrelated failures listed above.

## Scope boundary

No RAG database or architecture changes, PDF text extraction, OCR, embeddings, model fine-tuning, or uploads were performed. Phase 9B was not started.


## Final completion verdict

Inventory-specific verification passed, but Phase 9A is **not marked complete** because the executed backend regression suite has eight failures. Resolve or formally disposition those regression failures, then rerun the backend suite before accepting Phase 9A. No Phase 9A inventory defects were found by the focused tests.

## Post-remediation addendum — 2026-12-05

This addendum supersedes the earlier test-failure and no-OCR statements above. The full backend suite was rerun after fixing test isolation and checkout-path assumptions: **278 passed, 0 failed, 0 skipped, 0 errors** (411 warnings). Focused inventory/PDF/RAG tests passed **40/40**. The canonical scan again found and inspected all eight PDFs; every inventory hash matches its canonical file, and all eight canonical hashes match the legacy copies. Duplicate count remains zero; manual review fields survived the rescan; deleted-file handling is covered by the passing test. No source PDF was changed. The inventory CSV/JSON are now explicitly allowed through `.gitignore` so review data can be tracked.

The subsequent Phase 9H–9L remediation explicitly authorized local OCR, so the earlier Phase 9A restriction against extraction no longer describes the current workspace: Tesseract locally processed 376 pages; eight pages remain flagged for human review. No PDF or extracted text was uploaded. See [PHASE_9_REPORT.md](PHASE_9_REPORT.md) for final source-by-source review, hashes, OCR counts, UI/backend gates, and limitations.

The earlier description of all records as unclassified is also superseded: titles, document types, and jurisdiction fields were updated only where local content and an official catalog supported that classification. Every record remains `NEEDS_REVIEW` with `reviewed=false`; no file has been declared rights-cleared or approved for ingestion. The India Act is identified as Indian law and excluded from Pakistani retrieval. No Pakistani jurisdiction or authority is inferred from filenames.

**Phase 9A.1 inventory acceptance: COMPLETE.** Its required directory reconciliation, hash/inventory integrity, scanner behavior, manual-field preservation, and requested test gates now pass. This accepts the inventory milestone only. **Overall Phase 9 remains incomplete** because legal-copy provenance/current status, rights clearance, eight page reviews, and a human-reviewed legal evaluation set remain unresolved. No Phase 9B work was started.

