# Courtly Levels 2–5 Case Validation Report

**Date:** 27 December 2026

## Structural checks

| Level | Version slug | Documents | Witnesses | JSON text words | PDF pages | Extracted PDF characters |
|---|---|---:|---:|---:|---:|---:|
| 2 | `level2_shifa_v_mehran_pk_v2` | 20 | 3 | 9,981 | 27 | 57,995 |
| 3 | `level3_elmwood_partnership_pk_v1` | 23 | 5 | 11,553 | 31 | 68,925 |
| 4 | `level4_indus_v_pakgrid_pk_v1` | 30 | 5 | 12,103 | 39 | 78,680 |
| 5 | `level5_karachi_gateway_v_crescent_pk_v1` | 34 | 6 | 14,193 | 47 | 95,526 |

The bundles open and yield selectable text under PyMuPDF. All four extracted texts contain `FICTIONAL EDUCATIONAL SIMULATION`. These checks establish file readability and content presence, not visual page-layout quality.

## Financial arithmetic

The following independent assertions were executed with the Python runtime in `backend/.venv`; all **18 passed**:

- **Level 2:** 500 × PKR 38,000 = PKR 19,000,000; advance plus balance = PKR 19,000,000; claimed loss components total PKR 2,888,000.
- **Level 3:** revenue totals PKR 14,000,000; ordinary expenses PKR 7,600,000; disputed postings PKR 1,070,000; reported profit PKR 5,330,000; equal profit allocation PKR 2,665,000 each; closing partner accounts and net recorded assets both equal PKR 8,130,000. The maximum-add-back sensitivity is PKR 6,400,000 profit / PKR 9,200,000 partner accounts and is labelled a sensitivity, not an accounting finding.
- **Level 4:** milestone shares total 100% / PKR 84,000,000; claimant schedule totals PKR 18,420,000; respondent counterclaim totals PKR 6,300,000.
- **Level 5:** implementation plus 12 monthly fees equals PKR 120,000,000; recorded paid amount is PKR 68,000,000; currently claimed outstanding items total PKR 12,000,000; claimant loss schedule totals PKR 6,168,000.

Arithmetic is not proof of contractual entitlement, causation, authenticity, or recoverability. The case records preserve those issues as disputed.

## Legal and fictionalization checks

- Legal reference sheets use statutory sections with explicit conditions and source limitations. The register links official sources where located and marks the Pakistan Code review notice, unresolved amendment checks, and the Level 3 case-law repository limitation.
- No reported judgments are cited in Levels 2, 4 or 5. Level 3 cites *Ch. Nazir Ahmed v. Ali Ahmed and another*, Civil Appeal No. 363-L of 2015, decided 23 December 2015, reported as PLD 2016 SC 214 / 2016 CLD 338. Two secondary Pakistani legal repositories reproduce matching case metadata and relevant text. An official Supreme Court copy/printed report and subsequent treatment were not verified.
- Case materials identify all disputes and records as fictional educational simulations. No exhaustive company-name or trademark registry clearance was performed.

## Level 1 regression baseline

SHA-256 values match the recorded baseline:

| File | SHA-256 |
|---|---|
| `backend/app/data/cases/contract_breach_demo.json` | `e64c01dba354fb9a81e1a610e3b9775e6d7d834770b8bf2b08ece6fd18e4fc9a` |
| `backend/app/data/cases/bundles/level1_nova_v_solis.dossier.v1.md` | `5b329f616a1101b4fc2c108f0a4af38553fccfdbb1192e110fdb5725e76a01ce` |
| `backend/app/data/cases/bundles/level1_nova_v_solis.reconciliation.json` | `ec62fcb60978a16f7594ed64c34eb7a06712f776eb0b1b91f0a01f1465c4107d` |

## RAG and backend checks

The index contains 107 student-visible case documents and 310 new chunks. The regression verifies the version routing, delivery, access filtering, and blank-visibility normalization. The full backend result is 850 passed / 1 skipped; the focused case bundle suite is 5 passed. Full results and the exact command are in [COURTLY_CASE_TEST_RESULTS.md](COURTLY_CASE_TEST_RESULTS.md).
