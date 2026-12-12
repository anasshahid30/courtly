# Courtly Phase 9 Final Completion Report

**As of:** 2026-12-06  
**Verdict:** `ENGINEERING_COMPLETE — LEGAL_CORPUS_CLEARANCE_PENDING`  
**Production legal corpus:** blocked. **No Pakistani legal source is approved for ingestion.**

Phase 9N–9S evidence was reused. This completion run closed the safe engineering and synthetic retrieval evaluation work, added a missing production LLM guard, and ran the backend and frontend regression checks. It did not resolve legal questions that require authoritative copies, rights-holder permission, or a qualified Pakistani legal reviewer. The verdict is not a claim of legal-source or legal-answer readiness.

## Source inventory and decision

The canonical directory is `data/legal_sources/raw/`. The existing inventory has 8 PDFs; a read-only hash check matched all 8 stored SHA-256 values, and a temporary seeded rescan inspected all 8 with PyMuPDF: 0 unreadable, 0 duplicate groups, 7 lacking PDF metadata, and 1 unclassified record. The rescan wrote only to a temporary inventory; all 13 checked manual-classification/review fields across all 8 records (104 comparisons) were unchanged. Every original PDF hash below matches `inventory_report.json`.

| Local PDF | Pages | SHA-256 | Jurisdiction / type | Phase 9 disposition |
|---|---:|---|---|---|
| `37-international-business-law-and-regulations-tauseef-adeel-hassan.pdf` | 11 | `21830ccd59ab553d3c38798b0bc122e03ccc2a53e8cd3c45a7969661556d113c` | International/comparative secondary article, 2023; not Pakistani authority | `NEEDS_REVIEW`; publisher states CC BY-NC 4.0. Noncommercial attribution conditions apply; commercial use is restricted absent permission. Exact RAG use and AI training remain pending. |
| `Case Study on Selected Cases by Mr Justice Shabbir Ahmed.pdf` | 103 | `a9ddd01093f7158f502559e41e77877a884b51317b5a9e8da726c72e100cfbe5` | Educational case digest referring to Pakistan, England and India; not primary case material | `NEEDS_REVIEW`; publisher, edition, acquisition source and all intended reuse rights unresolved. |
| `case_studies.pdf` | 24 | `85b392f0d7c2ad649780b5dcd167c13eaec3ed513efb013c3925d0d97520781f` | Educational compilation; jurisdiction and author unverified | `NEEDS_REVIEW`; identity, provenance and all intended reuse rights unresolved. |
| `sale_of_goods_act-_1930-pdf.pdf` | 21 | `ee783e02f571e02573ba60abab1ec25cb0e09931e2ffefa514dac2ae85c50a8f` | Purports to reproduce Pakistan federal Sale of Goods Act, 1930 | `NEEDS_REVIEW`; local copy has transcription defects and Partnership Act material appended as sections 68–70. Amendment history and reuse rights remain unresolved. |
| `The-Company-Act-2017-updated-18.8.2022.pdf` | 418 | `55243877bb5121239167d86cea335c2509b9e1aec91f3b9d0176cb0a7b1e715b` | Pakistan Companies Act, 2017; SECP compilation updated 18 Aug 2022 | `NEEDS_REVIEW`; later schedule notices are listed by SECP, but exact current binary/content comparison and reuse rights remain unresolved. |
| `The-Indian-Contract-Act-1872.pdf` | 100 | `512ce1b2d97af52294ee68783683df0d65e229ca0a143d5a4cd7fea0cefcc29d` | India; ICAI-attributed educational extract | `EXCLUDED` from Pakistani-law retrieval. No Pakistani-law classification or ingestion. |
| `THE-PARTNERSHIP-ACT-1932-adalatonline.pk_.pdf` | 21 | `10b673619590ee624b242c187bb6856c044358b01dce6c50e91a5b292e745c3e` | Purports to reproduce Pakistan Partnership Act, 1932 | `NEEDS_REVIEW`; KP 2021 and Sindh 2023 amendments are evidenced separately; federal/provincial completeness and rights remain unresolved. |
| `toaz.info-business-law-by-khalid-mehmood-cheemapdf-pr_9577501ff271869bc7d376524b1c04c1.pdf` | 370 | `f906df3056f6d89449210358e2b6b3ff0d509a63e50de99a6a24088c2b535593` | Pakistani/general business-law textbook; revised edition 2011 per cover | `NEEDS_REVIEW`, indexing/RAG storage and redistribution `RESTRICTED` by its notice absent written permission. Other uses are not granted by the notice. OCR review: p.5 `UNREADABLE`, p.370 `CORRECT` (blank scan). |

No inventory approval or review-history field was changed. Exact source URLs, amendment evidence, binary gaps and comparison notes are in [Phase 9S](PHASE_9S_SOURCE_ACQUISITION.md), building on [9N legislation verification](PHASE_9N_LEGISLATION_VERIFICATION.md) and [9O rights clearance](PHASE_9O_RIGHTS_CLEARANCE.md). In particular, Phase 9S records the official 1994 Sale amendment Gazette, the unresolved 1956 repeal effect and 1962 Gazette binary gap, KP and Sindh Partnership amendments, and SECP’s later schedule listings. A fresh read-only official index check on 2026-12-06 confirmed that SECP lists the Third Schedule update dated 29 Dec 2025 (posted 1 Jan 2026), the First Schedule S.R.O.378(I)/2023 item (posted 13 Jan 2026), and a Seventh Schedule update through 20 Apr 2026. The SECP [Acts index](https://www.secp.gov.pk/laws/acts/) and [notifications index](https://www.secp.gov.pk/laws/notifications/) also contain later 2026 regulatory notifications; not every item is a Companies Act amendment. Direct schedule binaries remain unavailable in this audit, so text-level consolidation and hash verification are still open. The [Pakistan Code Sale of Goods record](https://www.pakistancode.gov.pk/english/LGu0xAD?action=null&alp=S&page=1) continues to label the record “Under Review”; that is not treated as repeal. Hosting and public access were not treated as reuse permission.

The separate use register retains original inventory permission fields and normalizes unresolved uses to `PERMISSION_PENDING`; explicit restrictions and the Indian retrieval exclusion remain visible. It does not grant permission. See [PHASE_9_FINAL_SOURCE_REGISTER.json](PHASE_9_FINAL_SOURCE_REGISTER.json). The ingestion manifest records 0 local legal documents ingested and the existing synthetic index baseline: 12 synthetic documents, 90 chunks, 0 legal documents. See [PHASE_9_FINAL_INGESTION_MANIFEST.json](PHASE_9_FINAL_INGESTION_MANIFEST.json).

## OCR review, provenance and integrity

The existing checklist still has 8 reviewed rows: 7 `CORRECT`, 1 `UNREADABLE`, 0 `NEEDS_CORRECTION`. Six `case_studies.pdf` pages (2, 6, 10, 14, 16 and 22) are blank of text with patterned vector backgrounds; textbook page 5 contains faint unreadable scan marks; textbook page 370 is blank paper with edge/binding shadows. Decisions and notes remain in [review_checklist.csv](ocr_review/review_checklist.csv) and [index.md](ocr_review/index.md). No OCR was run, and no source PDF, extraction output, checklist, inventory record or OCR image was changed in this completion task.

All eight raw source hashes match the inventory; all eight were inspected and duplicate detection returned zero groups. The scan does not establish substantive text equivalence, legal currency, complete metadata or rights. The 12 synthetic RAG records retain their educational labels. The Indian Contract Act remains excluded.

## RAG implementation, ingestion and evaluation

The authoritative project database `backend/courtly_rag.db` was read through SQLite read-only mode. It remains 860,160 bytes with SHA-256 `05de20b48308ec20b561b8ceca902f7c04430ea36502a06d5270a18005af1f1e`; it contains 12 documents, 90 chunks and 12 synthetic documents. No legal documents were added, and no database writes occurred. Since no ingestion or migration occurred, a pre-ingestion backup was not applicable and none was created in this run.

A reproducible benchmark now lives at [evaluate_synthetic_rag.py](../../backend/scripts/evaluate_synthetic_rag.py), with six machine-draft query cases in [synthetic_retrieval_v1.json](evaluation/synthetic_retrieval_v1.json) and results in [synthetic_retrieval_results.json](evaluation/synthetic_retrieval_results.json). It ingests only the existing synthetic educational corpus into a temporary SQLite store, uses deterministic mock hash embeddings, deduplicates rankings by document, and removes the temporary store after the run.

| Synthetic-only metric | Result |
|---|---:|
| Recall@5 | 0.7500 |
| Recall@10 | 1.0000 |
| Precision@5 | 0.2333 |
| MRR | 0.5556 |
| Source-reference format check | 6/6 passed |
| Synthetic/educational label check | 6/6 passed |

These scores measure retrieval against synthetic document IDs only. They are **not** legal accuracy, statutory citation accuracy, current-law coverage or Pakistan jurisdiction/version performance. The Phase 9P legal evaluation set remains empty and blocked: 0 legal questions and 0 qualified-human-reviewed gold answers. We did not draft unsupported Pakistani-law answer keys to meet a target count. The existing validator reports `Valid records: 0` for that gated legal dataset.

Existing backend regression tests exercised RAG ingestion, deduplication, retrieval filters, insufficient-context behavior, prompt-injection sanitation, Judge and Opposing Counsel retrieval, and WitnessService isolation. These checks passed as implementation tests against synthetic/test data. Legal citation accuracy, amendment/version selection and answer correctness remain unevaluated without eligible sources and qualified ground truth. The existing local ONNX smoke test was skipped because `COURTLY_LOCAL_E5_MODEL_PATH` is not configured; this benchmark did not use ONNX or an external embedding API.

Production safety now rejects mock/test/offline LLM providers and mock embeddings whenever `COURTLY_ENV=production`, regardless of the old opt-in setting. Regression tests cover both guards; explicit mock-client/provider use remains available for isolated tests. The old `RAG_ALLOW_MOCK_IN_PRODUCTION` setting was removed from configuration and the backend example environment file. The research workspace citation display now includes source provenance, jurisdiction, verification state, and an official/source link when provided by the API.

## Verification results

Commands run from the repo/backend directories as indicated:

| Command | Result |
|---|---|
| `python backend/scripts/evaluate_synthetic_rag.py` (using `backend/.venv`) | Passed; 6 cases, metrics above; temporary-only index. |
| `backend/.venv/Scripts/python.exe -m pytest -q --basetemp ./.phase9_final_pytest_tmp` from `backend`, with `DATABASE_URL=sqlite:///./phase9_final_test.db` and `VECTOR_STORE_PATH=./phase9_final_rag_test.db` | **282 passed, 1 skipped, 0 failed, 0 errors**. Includes legal inventory/PDF, Phase 9P validator, RAG, embedding, security, agent integration and witness-isolation tests. |
| Focused `tests/test_rag.py::test_local_onnx_embedding_semantic_smoke` | 1 skipped because `COURTLY_LOCAL_E5_MODEL_PATH` is not configured. |
| `backend/.venv/Scripts/python.exe scripts/validate_legal_evaluation.py` | Passed structurally; 0 legal records. |
| `backend/.venv/Scripts/ruff.exe check app/core/llm/factory.py tests/test_llm.py scripts/evaluate_synthetic_rag.py` | Passed. |
| `npx.cmd tsc --noEmit` | Passed after frontend provenance update. |
| `npm.cmd run lint` | Passed with 0 errors and 95 warnings (existing warnings elsewhere in the frontend). |
| `npm.cmd run build` | Passed after frontend provenance update; production build generated all 9 routes. Next.js warned that it ignored the outer workspace package lock because it is outside the nested Git repository. |

The first full-suite attempt used the host’s default pytest temp root and hit Windows `PermissionError` in setup for 41 tests (241 passed before errors). The clean rerun used a repo-local `--basetemp` and passed all tests; this was a temp-directory permission issue, not a test assertion failure. Test databases and basetemp were isolated. The tracked application database was unchanged.

## Files changed or added in this completion run

- `backend/app/core/llm/factory.py` — block mock LLM provider in production.
- `backend/app/core/rag/config.py`, `backend/app/core/rag/embeddings.py`, `backend/.env.example` — prohibit production mock embeddings and remove production opt-in.
- `backend/tests/test_llm.py` — regression test for the production mock guard.
- `backend/tests/test_rag.py` — production embedding guard test covers attempted opt-in.
- `src/types/index.ts`, `src/services/http/research.ts`, `src/app/workspace/page.tsx` — carry and display source provenance, jurisdiction, verification state and available source link with citations.
- `backend/scripts/evaluate_synthetic_rag.py` — reproducible temporary-index benchmark.
- `data/legal_sources/evaluation/synthetic_retrieval_v1.json` — six synthetic retrieval cases, explicitly not legal gold data.
- `data/legal_sources/evaluation/synthetic_retrieval_results.json` — machine-readable synthetic metrics and per-case results.
- `data/legal_sources/PHASE_9_FINAL_SOURCE_REGISTER.json` — 8-record source, permission and eligibility register.
- `data/legal_sources/PHASE_9_FINAL_INGESTION_MANIFEST.json` — no-ingestion decision and existing synthetic index manifest.
- `data/legal_sources/PHASE_9_FINAL_COMPLETION_REPORT.md` — this report.

Phase 9N–9S report and evaluation files shown in the working tree were pre-existing deliverables reused here, not changed by this completion run.

## Remaining blockers and next actions

1. Obtain stable, hashable official binaries and Gazette texts still missing in Phase 9S, then complete provision-level comparisons. The Sale Act’s 1956 repeal effect requires qualified legal interpretation; do not infer restoration or continued amendment from current evidence.
2. Establish complete federal/provincial Partnership coverage and Companies Act schedule/amendment state from official sources, with exact effective dates and territorial applicability.
3. Obtain written, use-specific rights clearance or a documented qualified legal conclusion for each source: local storage/indexing, RAG retrieval/context display, commercial use, AI training and redistribution. The textbook has explicit restrictions; do not ingest it without permission.
4. Obtain qualified Pakistani legal review and human-approved answer/citation ground truth before building a legal benchmark. Until then legal evaluation remains blocked.
5. Re-run the ONNX smoke test once a verified local E5 model path is configured. No external API or paid service was used in this run.

No source PDF was modified, uploaded, purchased or redistributed. No OCR, ingestion, embedding generation against legal sources, model training or RAG database write occurred. **Phase 9 is engineering-complete for the safe work completed here; the legal corpus remains blocked pending clearance.**
