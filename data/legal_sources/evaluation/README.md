# Phase 9P legal evaluation dataset

**Dataset version:** `0.1.0` (empty gated draft). **Status: BLOCKED for legal questions/gold answers.** The verified-source and rights gates have not approved a legal text for use in dataset construction. The source PDFs are not used to generate candidate questions, excerpts or expected answers. `legal_evaluation_v0.1.0.jsonl` is intentionally empty; there are zero records and zero human-approved gold items.

After source eligibility and a qualified legal reviewer are established, add JSON Lines records with unique `question_id`, question, jurisdiction/topic, answer criteria, authoritative source and locator, as-of date/version, difficulty, refusal expectations, reviewer status and notes. Keep drafts distinct from human-approved gold records. Do not promote model-generated answers to gold without review.

Validate the dataset with:

```powershell
python backend/scripts/validate_legal_evaluation.py
```

The validator checks the record schema, unique IDs, nonempty source traceability, allowed review statuses, and refuses an `APPROVED` record without reviewer identity and notes. Passing validation for the current empty file means only that the gated dataset is structurally valid; it is not evidence of legal coverage or quality.

Unblock by obtaining source-specific indexing/RAG rights, completing 9N source/version reconciliation, and assigning a qualified Pakistani legal reviewer to verify citations and expected answer criteria. No 50–100 question target was pursued because no source is presently eligible.
