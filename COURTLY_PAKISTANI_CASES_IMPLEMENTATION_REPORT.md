# Courtly Pakistani Case Environments: Implementation Report

**Status:** Implemented and backend-verified, with legal-source and live-model limitations recorded below.  
**Date:** 27 December 2026

## Delivered case versions

| Level | Active version | Student documents | Witnesses | Approx. words across JSON text | PDF pages |
|---|---|---:|---:|---:|---:|
| 2 | `level2_shifa_v_mehran_pk_v2` | 20 | 3 | 9,981 | 27 |
| 3 | `level3_elmwood_partnership_pk_v1` | 23 | 5 | 11,553 | 31 |
| 4 | `level4_indus_v_pakgrid_pk_v1` | 30 | 5 | 12,103 | 39 |
| 5 | `level5_karachi_gateway_v_crescent_pk_v1` | 34 | 6 | 14,193 | 47 |

The cases use fictional Pakistan-focused commercial disputes and PKR schedules. They include pleadings, contracts, correspondence, financial/technical records, witnesses with knowledge limits, student preparation materials, and legal reference notes. Each case has a downloadable bundle:

- [Level 2 case bundle](COURTLY_LEVEL_2_CASE_BUNDLE.pdf)
- [Level 3 case bundle](COURTLY_LEVEL_3_CASE_BUNDLE.pdf)
- [Level 4 case bundle](COURTLY_LEVEL_4_CASE_BUNDLE.pdf)
- [Level 5 case bundle](COURTLY_LEVEL_5_CASE_BUNDLE.pdf)

PDFs were parsed with PyMuPDF. Extracted text lengths are 57,995, 68,925, 78,680 and 95,526 characters respectively. Every bundle contains the fictional educational-simulation notice. This was a structural/text extraction check; it was not a page-by-page visual proof.

## Integration

- New hearings select these slugs through `backend/app/core/case_versions.py`; the level order and subscription access rules remain unchanged.
- The case-file endpoint exposes student-visible documents. The bundle indexer normalizes blank visibility to `student`, which brings the Level 4 and 5 documents into the student index while continuing to exclude explicitly non-student material.
- The local RAG store now contains 107 case documents and 310 new chunks alongside its pre-existing 13 documents and 170 chunks: 120 documents and 480 chunks total.
- The index used the already-present local `intfloat/multilingual-e5-small` ONNX model. No model was downloaded or retrained.

## Research and reliability limits

The statutory notes identify relevant Pakistani provisions and distinguish legal propositions from disputed facts. The source register records primary-source gaps. Pakistan Code marks its content under review; exact consolidated wording and current amendments still need Gazette/current-law checking before external legal reliance. Level 3 includes *Ch. Nazir Ahmed v. Ali Ahmed and another*, Civil Appeal No. 363-L of 2015 (23 December 2015), reported as PLD 2016 SC 214 / 2016 CLD 338. Its metadata and reasoning were checked against two Pakistani legal-research repositories, but no official Supreme Court-hosted copy or printed PLD report was accessed, and subsequent history was not checked. The other three levels cite no reported judgment.

The Level 2–5 case names are presented as fictional. Exact-name web searches are not company or trademark clearance; no exhaustive official registry search was completed. The case materials state that no real entity is intended.

The case RAG benchmark has 12/12 query hits at top five, 21/35 expected-source recall (60.0%), 21/60 expected-source precision (35.0%), and no cross-case-specific document leaks. The expected-source set is curated and not exhaustive; the precision figure is diagnostic, not a general relevance score.

`criterion_7b_assisted` remains opt-in. The model still owns classification; evidence selection is constrained to real learner turns and scoring remains server-owned. A prior assisted run reported 8/8 assessed criteria, but the later three-way run failed under evaluator API/OOM errors, so it is not a valid side-by-side comparison. The local evaluator was safely restarted after its stale PID was confirmed stopped; health/model identity passed, an invalid key received HTTP 401, and one real completion returned `OK` in 34.7 seconds. That is only a serving/authentication smoke test. No genuine full six-stage hearing with a verified full performance report was recovered or demonstrated in this continuation. Do not treat the assisted mode as validated for default rollout.

## Verification

- Full backend suite: **850 passed, 1 skipped** in 294.56 seconds; seven deprecation warnings.
- Focused case bundle suite: **5 passed** in 27.83 seconds.
- Programmatic PKR arithmetic assertions: **18 passed** across invoice/payment totals, loss claims, partnership reconciliation, milestones, and counterclaim totals.
- Level 1 case JSON, dossier and reconciliation hashes match their recorded baseline; see the validation report.

See [case validation](COURTLY_CASE_VALIDATION_REPORT.md), [RAG benchmark](COURTLY_CASE_RAG_BENCHMARK.md), [test results](COURTLY_CASE_TEST_RESULTS.md), [migration and rollback](COURTLY_CASE_MIGRATION_AND_ROLLBACK.md), and the [legal sources register](COURTLY_LEGAL_SOURCES_REGISTER.md) for details.
