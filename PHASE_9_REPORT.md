# Courtly Phase 9H–9L Remediation and Final Verification

**Review date:** 2026-12-05  
**Verdict: PHASE 9 IS NOT COMPLETE.** Engineering gates pass, and the eight PDFs have been locally inspected and OCRed where sparse. No PDF is approved for Pakistani-law ingestion because source-copy provenance, current legal status, or intended-use rights remain unresolved. Eight OCR pages also need human visual review. This report does not certify legal accuracy.

## 1. Scope and safety

- Stayed within source inventory, local text extraction/OCR, retrieval engineering, tests, frontend checks, and documentation. Did not begin Phase 9B, fine-tune a model, or change the RAG architecture.
- All PDF parsing and OCR ran locally. No PDF or extracted text was uploaded, and no external extraction or embedding API was called. Public official catalog and license webpages were consulted for verification; citations appear below.
- No PDF contents were extracted before the local Phase 9 pipeline work. During this remediation, page text extraction and Tesseract OCR were performed locally as requested. Original PDFs remain unchanged.
- No legal-source PDF was ingested. `backend/courtly_rag.db` was opened read-only and passed `PRAGMA integrity_check`: 12 existing synthetic educational documents and 90 chunks. No legal-source records were added.

## 2. Canonical directory, source integrity, and inventory

The canonical source directory is `data/legal_sources/raw/`. The scanner reported its resolved absolute path and found **8 PDFs; 8/8 opened and inspected; 0 unreadable; 7 with incomplete descriptive PDF metadata**. The legacy `src/data/raw/` contains eight same-named counterparts. SHA-256 digests match pairwise across all eight canonical/legacy pairs and match the inventory after rescanning. No copy, move, overwrite, or deletion was needed. Duplicate detection found **0 duplicate groups** in the canonical directory; the synthetic test verifies positive duplicate detection. A deleted-file fixture verifies missing files are retained with `DELETED` status. Manual review fields were preserved by a rescan.

The table separates visible document identity from verified status and permissions. A known title or jurisdiction does not establish that the local copy is official, current, or rights-cleared. All records remain `NEEDS_REVIEW`, `reviewed=false`, and ineligible for ingestion.

| Local PDF | Pages | SHA-256 | Content/catalog finding | Review state |
| --- | ---: | --- | --- | --- |
| `37-international-business-law-and-regulations-tauseef-adeel-hassan.pdf` | 11 | `21830ccd59ab553d3c38798b0bc122e03ccc2a53e8cd3c45a7969661556d113c` | Publisher record identifies “International Business Law and Regulations,” Hassan and Bhatti, DOI `10.54183/jssr.v3i1.122`, 2023-03-30. Comparative educational article, not Pakistani authority. [JSSR article](https://jssr.pk/index.php/jssr/article/view/122) | CC BY-NC 4.0: noncommercial indexing/processing and attribution are indicated by the license. Courtly commercial use and AI-training permission are unresolved; ingestion remains `NEEDS_REVIEW`. |
| `Case Study on Selected Cases by Mr Justice Shabbir Ahmed.pdf` | 103 | `a9ddd01093f7158f502559e41e77877a884b51317b5a9e8da726c72e100cfbe5` | Local title/preface identifies a selected-cases study; preface mentions Pakistan, English, and Indian cases. No authoritative publisher/version record found. | Mixed-jurisdiction secondary digest; provenance, edition, and all rights need review. |
| `case_studies.pdf` | 24 | `85b392f0d7c2ad649780b5dcd167c13eaec3ed513efb013c3925d0d97520781f` | Local content includes “CASE STUDY 1 UNIVERSITY BOARD” and judge-ethics material; no verified title page, author, publisher, or jurisdiction. | Identity, provenance, jurisdiction, and all permissions unknown. |
| `sale_of_goods_act-_1930-pdf.pdf` | 21 | `ee783e02f571e02573ba60abab1ec25cb0e09931e2ffefa514dac2ae85c50a8f` | Local heading says Sale of Goods Act, 1930 (III of 1930). Pakistan Code lists the Act and marks it Under Review. [Pakistan Code listing](https://pakistancode.gov.pk/english/LGu0xAD?action=null&alp=S&page=1) | Pakistani statutory text identity supported; current/amended text and local-copy provenance need review. Rights and permissions unverified. |
| `The-Company-Act-2017-updated-18.8.2022.pdf` | 418 | `55243877bb5121239167d86cea335c2509b9e1aec91f3b9d0176cb0a7b1e715b` | SECP page identifies the 18 Aug 2022 Companies Act compilation and its local file size is consistent with the linked PDF. Later schedule amendments exist. [SECP compilation](https://www.secp.gov.pk/document/the-companies-act-2017-updated-18-aug-2022/) | Local edition is not established as current consolidated law; source-copy chain and rights need review. |
| `The-Indian-Contract-Act-1872.pdf` | 100 | `512ce1b2d97af52294ee68783683df0d65e229ca0a143d5a4cd7fea0cefcc29d` | Local title and India Code identify the Indian Contract Act, 1872, Act No. 9. India Code records enactment 1872-04-25 and notes repealed provisions. [India Code](https://www.indiacode.nic.in/handle/123456789/12845) | India jurisdiction; excluded from Pakistani retrieval. Local edition/current text, copy chain, and rights need review. |
| `THE-PARTNERSHIP-ACT-1932-adalatonline.pk_.pdf` | 21 | `10b673619590ee624b242c187bb6856c044358b01dce6c50e91a5b292e745c3e` | Local heading identifies Partnership Act, 1932 (IX of 1932). Pakistan Code listing identifies the Act and marks it Under Review. [Pakistan Code listing](https://pakistancode.gov.pk/english/LGu0xAD?action=primary&alp=P&page=1) | Pakistani statutory text identity supported; current/amended text and local-copy provenance need review. Rights and permissions unverified. |
| `toaz.info-business-law-by-khalid-mehmood-cheemapdf-pr_9577501ff271869bc7d376524b1c04c1.pdf` | 370 | `f906df3056f6d89449210358e2b6b3ff0d509a63e50de99a6a24088c2b535593` | OCR cover identifies *Business Law: B.Com, MBA, LL.B, ACMA & CA Students*, revised edition 2011, Khalid Mehmood Cheema and Arbab Khalid Cheema, Syed Mobin Mahmud & Co. Punjab University catalog supports the bibliographic identity. [Punjab University catalog](https://pu.edu.pk/home/books/0/all/all/207) | Pakistani secondary textbook, not primary authority. Local copy chain and copyright/permissions need review. |

The Company Act 2017 is identified in the local file as the Companies Act; the scanner's PDF metadata is retained as found. Filename text was not used to assign Pakistani jurisdiction or legal authority. Statutory titles above were checked against PDF contents and official catalogs; that identity check does not certify the supplied PDF as an official copy.

## 3. OCR and extracted-page verification

Tesseract **5.4.0.20240606**, English `eng` data, ran locally from `C:\Program Files\Tesseract-OCR\tesseract.exe`. OCR checkpoints are resumable, keyed to source hash, extractor version, and OCR configuration. The scan was completed and extraction rerun after inventory review to refresh classifications in manifests without repeating OCR.

- **1,068 total PDF pages**; 8 extraction jobs completed; 0 extraction failures.
- **376 OCR page attempts completed**: 370 textbook scan pages and 6 sparse case-study pages; 0 OCR execution failures; 0 low-confidence pages; 0 OCR pages still pending.
- **8 pages remain flagged for human review** because OCR added no usable text: six blank/sparse pages in `case_studies.pdf` and two sparse textbook pages. The manifests retain their page numbers and `needs_review` flags.
- Visual review confirmed the textbook cover is legible in OCR and that at least one flagged case-study page is blank. OCR success is not a legal-content accuracy review; the remaining flagged pages still need visual adjudication.
- No original PDF was modified. Inventory SHA-256 values match each canonical file, and all canonical hashes match their same-named legacy counterparts.

Processed text, per-page JSONL, readable Markdown, checkpoints, and manifests are under `data/legal_sources/processed/v1/`. OCR text is derived review data only and is not corpus approval.

## 4. Inventory rights and eligibility

The inventory now records `verified_title`, verification date/status, provenance, legislative status, and separate ingestion, processing, indexing, training, and redistribution permission fields. The JSSR article is limited to noncommercial use under its CC BY-NC 4.0 license; commercial Courtly use and AI training are not treated as permitted. For the seven other PDFs, the relevant owner/license and separate processing/indexing/training/redistribution permissions are not established. Government authorship or public availability was not assumed to establish public-domain status.

All eight have `verification_status=NEEDS_REVIEW` and `reviewed=false`. Even where statutory identity or jurisdiction is established from document content plus an official catalog, local-copy provenance, current legal status, or rights remain unresolved. No file meets the explicit Pakistan ingestion gate. The Indian Act is identified as India and filtered from Pakistani retrieval; the case-study compilation remains jurisdiction `UNKNOWN`; no Pakistan jurisdiction or authority was inferred from filenames.

## 5. Backend tests and regression results

The existing `.venv` was reused. `pytest 9.1.1` and required project dependencies were already installed; no virtual environment recreation or dependency installation was needed. Test databases used isolated scratch paths and did not target `backend/courtly_rag.db` or `backend/courtly.db`.

| Run | Result |
| --- | --- |
| `backend/tests/test_legal_inventory.py`, `test_legal_pdf.py`, `test_rag.py` | **40 passed, 0 failed, 0 skipped, 0 errors**; 11 warnings; 15.33s |
| Full `backend/tests` regression suite | **278 passed, 0 failed, 0 skipped, 0 errors**; 411 warnings; 84.25s |

The full suite includes the test-isolation/path corrections for appeals seeding and subprocess paths, inventory persistence/deletion behavior, duplicate detection, OCR confidence/failure behavior, eligibility, retrieval jurisdiction filters, citations/provenance, prompt-injection sanitization, unsupported retrieval, and authorization. The six former appeal failures were missing seed setup in test isolation; two subprocess tests assumed a fixed checkout path. No failing tests remain in this run. Existing JWT short-secret and framework deprecation warnings remain.

## 6. Frontend validation

- `npx.cmd tsc --noEmit`: passed.
- `npm.cmd run lint`: **0 errors, 95 warnings**. Warnings are existing unused-variable findings elsewhere in the repository.
- `npm.cmd run build`: passed; compiled successfully and generated all 9 static pages. Next.js emitted a nonfatal warning that the parent `package-lock.json` is outside the current repository root.
- Removed remote Google Font fetching from the build path and use local system font stacks instead.

## 7. RAG/model status and evaluation limits

`backend/courtly_rag.db` passes SQLite integrity check and contains **12 documents / 90 chunks**, the existing synthetic educational corpus. It was opened read-only for verification and remains unchanged by this remediation. **Zero of the eight source PDFs were ingested.** The local ONNX E5 embedding implementation uses the pinned `intfloat/multilingual-e5-small` snapshot and CPU inference. Engineering fixtures exercise retrieval and safety behavior, but there is no permission-cleared real-law evaluation corpus and no human-reviewed legal accuracy score. No answer-generation LLM was installed or evaluated; no model was fine-tuned.

## 8. Files changed for Phase 9 work

Implementation and test files:

- `.gitignore`, `backend/.env.example`, `backend/requirements.txt`
- `backend/app/core/legal_inventory.py`, `backend/app/core/legal_pdf.py`
- `backend/app/core/rag/config.py`, `context.py`, `embeddings.py`, `ingestor.py`, `models.py`, `retrieval.py`, `seed.py`, `store.py`
- `backend/app/core/judge/models.py`, `prompts.py`, `service.py`
- `backend/app/core/llm/mock_client.py`
- `backend/app/core/opposing_counsel/models.py`, `prompts.py`, `service.py`
- `backend/app/core/orchestration/service.py`, `backend/app/core/rate_limit.py`, `backend/app/main.py`, `backend/app/routes/rag.py`
- `backend/scripts/download_local_embedding_model.py`, `extract_legal_pdfs.py`, `legal_inventory.py`
- `backend/tests/test_appeals.py`, `test_config_and_security.py`, `test_roles.py`, `test_legal_inventory.py`, `test_legal_pdf.py`, `test_rag.py`
- `backend/RAG_GUIDE.md`, `data/legal_sources/README.md`, `data/legal_sources/inventory.csv`, `data/legal_sources/inventory_report.json`, `data/legal_sources/inventory_audit/`, `data/legal_sources/processed/`
- `eslint.config.mjs`, `src/app/globals.css`, `src/app/layout.tsx`, `src/app/workspace/page.tsx`, `src/services/http/index.ts`, `src/services/http/research.ts`, `src/services/index.ts`, `src/types/index.ts`
- `PHASE_9_REPORT.md`, `PHASE_9A_REPORT.md`

The workspace already reported modified tracked Python bytecode and `backend/courtly.db` when this remediation began. Their provenance is not established here; they were left in place. The production RAG database `backend/courtly_rag.db` is not modified. Existing worktree edits from earlier Phase 9 implementation are included in the source touchpoints above. Generated inventory snapshots and per-document extraction artifacts are stored under the listed `inventory_audit/` and `processed/` directories.

## 9. Remaining blockers and completion verdict

**Phase 9 is not complete.** Before any source can enter a Pakistani-law corpus:

1. A reviewer must resolve acquisition/provenance and rights for each local copy, including commercial processing/indexing, AI training, and redistribution as separate uses.
2. Verify current consolidated statutory text and amendments, especially the Pakistan Code Acts marked Under Review and the 2022 Companies Act compilation with later schedule amendments.
3. Visually review the eight pages still flagged after OCR.
4. Obtain rights-cleared sources and build a human-reviewed legal retrieval/answer evaluation set before making legal-accuracy claims.

No legal source was ingested, no original was changed, and no Phase 9B work was started.
