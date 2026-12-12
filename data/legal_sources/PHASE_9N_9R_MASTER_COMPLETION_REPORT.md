# Courtly Phases 9N–9R — Master completion report

**Audit date:** 2026-12-06  
**Overall verdict: PARTIALLY_COMPLETE; real Pakistani legal ingestion and legal-quality evaluation remain BLOCKED.** Phases were handled sequentially and no gate was bypassed. The reports and validation tooling are deliverables, not evidence that unresolved legal or rights decisions have been approved.

## Executive summary

Eight registered PDFs are present in the canonical source directory and all eight open with PyMuPDF. Their current SHA-256 hashes match the inventory, with no exact duplicate groups. All eight remain `NEEDS_REVIEW` and `reviewed=false`. Existing page-level OCR decisions remain 7 `CORRECT`, 1 `UNREADABLE`; no OCR or text extraction was rerun.

Official sources confirm relevant amendment/version gaps for the three prioritized statutes. The local Sale of Goods file has apparent appended Partnership Act sections; the local Partnership copy lacks later province-specific amendment pathways; and the Companies Act 2022 consolidation predates later SECP schedule updates. Exact Gazette-level reconciliation and qualified legal review remain outstanding. Rights approval is absent for indexing/RAG for every source; none qualifies for ingestion. A gated empty evaluation dataset is provided, so no legal retrieval or answer metrics can be calculated.

No source PDF, inventory file, OCR artifact, or RAG database was modified. No source was ingested; no OCR, embedding, model training, external API, paid service, or upload was used.

## Phase statuses

| Phase | Status | Result |
|---|---|---|
| 9N — legislation verification | `PARTIALLY_COMPLETE` | Official source evidence and local hashes/comparison findings documented for three Acts. Exact Gazette-to-local comparison, official binary hashes for Sale/Companies, complete amendment reconciliation, current territorial status and legal review remain open. |
| 9O — rights clearance | `BLOCKED` | All eight evaluated by five use categories; zero sources approved for indexing/RAG. Missing rights evidence and required permissions are listed in `PHASE_9O_RIGHTS_CLEARANCE.md`. |
| 9P — evaluation dataset | `PARTIALLY_COMPLETE` | Versioned empty draft, README, validator and tests added. Zero questions and zero gold answers because no eligible sources or legal reviewer approval exist. |
| 9Q — ingestion | `BLOCKED` | Zero of eight sources eligible; 0 documents/chunks added; no embeddings generated; RAG DB untouched. |
| 9R — legal RAG evaluation | `BLOCKED` | No legal gold dataset, so legal metrics and answer/citation/security/performance evaluation were not run. Independent existing regression tests passed; that does not establish legal quality or production readiness. |

## Sources and document outcomes

The authoritative URLs, amendment evidence, source dates and local-versus-reference findings for the Sale of Goods Act, Partnership Act and Companies Act are recorded in [Phase 9N](PHASE_9N_LEGISLATION_VERIFICATION.md). Official materials include Pakistan Code; Ministry of Law collections; Senate's Acts index; Sindh Laws Gazette; KP Code; Sindh Judicial Academy's province-specific reading compilation; and SECP's Acts/notifications indexes. Pakistan Code's `Under Review` label is treated as a catalogue review marker, not repeal evidence. These resources do not by themselves establish a reuse license for each local reproduction.

Local PDFs in `data/legal_sources/raw/`: 8 present, 8 opened, 8/8 hashes matched to `inventory_report.json`, 0 hash/page-count errors, 0 duplicate groups. The individual hashes are preserved in the inventory and summarized for the three prioritized statutes in Phase 9N. All original PDFs remain byte-identical to the pre-task check.

The finalized OCR review remains: `case_studies.pdf` pages 2, 6, 10, 14, 16 and 22 `CORRECT`; textbook page 5 `UNREADABLE`; textbook page 370 `CORRECT`. The six case-study pages are text-blank pages with vector backgrounds; textbook p.5 is a faint low-contrast scan, not blank; p.370 is a blank scan with shadows. Source review history and the Indian educational extract exclusion remain unchanged.

## Rights decisions

The use-by-use table for all eight documents is in [Phase 9O](PHASE_9O_RIGHTS_CLEARANCE.md). In summary: the JSSR article's CC BY-NC conditions do not support commercial use absent separate permission; exact RAG/training scope remains unclear. The textbook expressly restricts database/retrieval-system storage and reproduction absent prior written permission. The other six sources lack sufficiently specific reuse evidence in this audit. All document approval/review flags remain unchanged. The Indian Contract Act-named PDF remains an ICAI-attributed Indian educational extract and is excluded from Pakistani-law retrieval.

## Dataset, ingestion and RAG results

- Dataset version `0.1.0`: **0 records; 0 human-approved records**. No candidate question or answer was generated from unapproved material.
- Source candidates: 8; approved for indexing/RAG: 0; ingested: 0.
- New chunks/embeddings: 0. No embedding provider was invoked. The repository's documented local ONNX E5 Small provider (384 dimensions) remains unchanged and unused.
- RAG DB path: `backend/courtly_rag.db`. No DB operation was performed. SHA-256 before and after: `05de20b48308ec20b561b8ceca902f7c04430ea36502a06d5270a18005af1f1e`; file size 860,160 bytes. Prior Phase 9M reports 12 synthetic documents/90 chunks; this phase did not independently query the DB, so those counts are historical baseline values, not fresh post-check counts.
- Retrieval metrics: Recall@5, Recall@10, Precision@5, MRR, correct statute/section/version/jurisdiction rates, answer accuracy, citation accuracy and abstention rates **not calculable** without a traceable, legally reviewed dataset.
- Judge/Opposing Counsel context flow, untrusted-source prompt-injection behavior, WitnessService isolation, latency, memory, concurrency, source replacement/deletion and legal adversarial cases were not re-evaluated in Phase 9R. Do not infer these results from unit-test success.

## Tests and frontend checks

Using the existing `backend/.venv` (no dependencies installed):

- Focused tests: `tests/test_phase9p_evaluation.py`, `tests/test_legal_inventory.py`, `tests/test_legal_pdf.py`, `tests/test_rag.py` — **43 passed, 1 skipped, 0 failed, 0 errors**. Twelve warnings were emitted, mostly existing deprecation and short test JWT-key warnings.
- Full backend suite `python -m pytest tests -q` — **281 passed, 1 skipped, 0 failed, 0 errors** in 50.44 seconds. The 412 warnings include existing short test JWT key and framework deprecation warnings. Tests used an isolated workspace basetemp and did not modify `courtly_rag.db`. The suite did transiently modify tracked `backend/courtly.db` (4,673,536 → 4,886,528 bytes); because the repository was clean before the run and the file is tracked, it was restored from the exact pre-run `HEAD` version. Its working-tree state and byte length now match the verified baseline. This side effect is recorded rather than omitted.
- Frontend TypeScript `tsc --noEmit` — **passed**.
- ESLint — **0 errors, 95 warnings** (existing unused-variable warnings across frontend files).
- Production build `next build` — **passed**; all seven application routes generated. Next.js emitted a repository-root/package-lock location warning.
- Evaluation validator checks schema, unique IDs, source traceability and approval reviewer fields. The current empty gated dataset is structurally valid; validation is not legal evaluation.

## Changed files

1. `data/legal_sources/PHASE_9N_LEGISLATION_VERIFICATION.md`
2. `data/legal_sources/PHASE_9O_RIGHTS_CLEARANCE.md`
3. `data/legal_sources/evaluation/README.md`
4. `data/legal_sources/evaluation/legal_evaluation_v0.1.0.jsonl` (empty by design)
5. `backend/scripts/validate_legal_evaluation.py`
6. `backend/tests/test_phase9p_evaluation.py`
7. `data/legal_sources/PHASE_9Q_INGESTION_REPORT.md`
8. `data/legal_sources/PHASE_9R_RAG_EVALUATION.md`
9. `data/legal_sources/PHASE_9N_9R_MASTER_COMPLETION_REPORT.md`

No inventory file, source PDF, extraction output, OCR review file, RAG code, RAG database or frontend source file was changed.

## Remaining blockers and next action

1. Obtain primary Gazette texts and a qualified Pakistani legal review to reconcile amendments, commencement and provincial scope, then compare those texts precisely to each local statutory PDF.
2. Establish provenance and written, use-specific rights for private indexing, RAG, commercial deployment, training and redistribution; obtain explicit textbook permission for database/retrieval storage.
3. Have a qualified Pakistani legal reviewer prepare and approve source-traceable evaluation questions and answer criteria from sources eligible for the intended use.
4. Only after these gates pass, re-evaluate RAG security/accuracy and perform the pre-ingestion backup, transaction and rollback checks required by Phase 9Q.

**Final acceptance:** Phases 9N–9R are not complete as an end-to-end Pakistani legal pipeline. Phase 9N is partial; 9O, 9Q and legal 9R are blocked; 9P is a validated empty scaffold. No production-readiness claim is made. No Phase 9B work or model training was started.
