# Courtly Case Versioning, Migration and Rollback

**Date:** 27 December 2026

## Versioning strategy

New Pakistani cases use versioned slugs rather than replacing the historical Level 2–5 definitions:

| Level | New active slug |
|---|---|
| 2 | `level2_shifa_v_mehran_pk_v2` |
| 3 | `level3_elmwood_partnership_pk_v1` |
| 4 | `level4_indus_v_pakgrid_pk_v1` |
| 5 | `level5_karachi_gateway_v_crescent_pk_v1` |

`backend/app/core/case_versions.py` selects the slug for new hearings. Old slugs remain available for existing session references. The seed path is insert-only; no historical case JSON or user/session rows were rewritten as part of this work. The inspected `backend/courtly_demo.db` already held the active version rows, so no case-row migration was needed. No hearing, progress, account, or evaluation record was deleted.

## RAG indexing change

The case RAG store was intentionally updated. Before indexing, the indexer created `backend/courtly_rag.backup-20261227T071155547111Z.db`. The updated store has 120 documents and 480 chunks, including 107 student-visible case documents. Explicit non-student documents remain excluded. Indexing did not touch model weights or case/session history.

## Rollback

1. Route new hearings back by changing only `ACTIVE_CASE_SLUG_BY_LEVEL` to the previously active slug(s). Keep the new version rows and files while any session may reference them.
2. Do not delete a case definition or database row until a read-only reference check confirms that no historical hearing points to it. Versioned case rows are safer to retain.
3. To roll back the RAG corpus, stop the app/indexer and preserve the current `backend/courtly_rag.db` as a separate backup. Restore the pre-index backup to that path using a file-copy/replace procedure only after confirming the intended target. Do not alter the relational application database to roll back RAG.
4. Verify Level 1 using the three hashes in [the validation report](COURTLY_CASE_VALIDATION_REPORT.md), then rerun the backend suite and the RAG case-isolation benchmark.

No rollback has been performed. The current case versions and RAG index remain active.
