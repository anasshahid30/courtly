# Phase 10.2 — AI Intelligence Reliability & Validation

**Date:** 2026-12-06  
**Verdict:** Scoped reliability changes implemented and verification passed.  
**Scope boundary:** No model training, dataset download, legal source ingestion, PDF modification, RAG database change, or architecture replacement was performed.

## Changes and behavior

| Area | Before | After |
|---|---|---|
| Judge objections | Invalid or missing model rulings were inferred from the objection type and/or words in the response; generic reasons could be persisted as rulings. | Rulings must be the `sustained`/`overruled` enum, pair with the matching procedural action, and provide a sufficiently detailed reason sharing a material record term. The prompt now defin es documented, category-specific **simulation heuristics**, explicitly not Pakistani law. Missing, invalid, unsupported, or unresolved rulings leave the objection `pending`, persist a `FACILITATOR_REQUIRED` reason, return `facilitator_required=true`, and block further objection progression until review. No type-only inference remains in the service or mock provider. |
| Participant outputs | Parsers accepted plain text, guessed/defaulted fields, and tolerated unexpected values. | Judge, Opposing Counsel, and Witness require JSON and validate strictly before persistence. Judge actions/rulings/speakers, Opposing Counsel strategies/objections/speakers, and Witness certainty/knowledge-source fields are constrained. Invalid output returns HTTP 502 with no generated turn. Active-stage mismatches and inconsistent Judge action/ruling pairs are rejected. |
| RAG references and authority | Retrieved references were returned without checking generated explicit citation labels; source safety was prompt-only and varied by jurisdiction prompt. | Returned references are nonempty, unique labels from actual results. Explicit `[Reference: …]`, `[Source: …]`, and `(See …)` labels in Judge/Opposing Counsel output must resolve against retrieved labels before persistence. Foreign, synthetic, unverified, and review-pending material is expressly excluded from Pakistani authority; system prompts instruct abstention when jurisdiction-matched verified primary authority is unavailable and state that citation existence is not proof. |
| Progression | Frontend levels used 65/70/75/80/85 while backend seeded and checked 85 for every level. | `shared/learning_levels.json` is the common threshold and guidance source. Backend seeding/checking and frontend display/mock levels now use 65/70/75/80/85 respectively; the 90% certificate average and five-level sequence remain unchanged. `level_passed(score)` retains its backward-compatible level-5 default; callers can supply a level for the corresponding threshold. |
| Level-aware behavior | Participant prompts did not adapt guidance to level. | Judge, Opposing Counsel, and Witness prompts receive level-specific guidance: increasing independence and analytical complexity at advanced levels, without reducing accuracy or authority safeguards. |
| Learning content | Some Level 1–4 materials presented England & Wales instruments and authorities without clear comparative labeling. | Sale of Goods Act 1979, UCTA, Civil Evidence Act 1995, CPR, *Hadley v Baxendale*, and England & Wales/LLP examples are labeled comparative. General courtroom etiquette remains simulation guidance, not a claim about Pakistani court requirements. No replacement Pakistani law was inferred. |

Unresolved objections are recorded as pending rather than silently resolved. The existing route prevents a second pending objection, so the simulation remains blocked at that point until a facilitator/reviewer resolves it through the existing administrative process. A new facilitator resolution UI/API was outside this scoped compatibility change.

## Verification

| Check | Result |
|---|---|
| Full backend suite | **294 passed, 1 skipped, 0 failed, 0 errors** (`pytest -q --disable-warnings`). The skip is the existing optional local embedding smoke test; its local model path is not configured. |
| Focused participant/RAG/orchestration/progression suite during implementation | **119 passed, 1 skipped, 0 failed, 0 errors**. |
| Ruff (`ruff check backend`) | **Passed — all checks passed.** |
| TypeScript (`tsc --noEmit`) | **Passed — exit 0.** |
| ESLint (`npm.cmd run lint`) | **Passed — 0 errors, 95 warnings.** Warnings are the repository’s existing unused-variable warnings. |
| Production frontend build (`npm.cmd run build`) | **Passed.** Next.js compiled, type-checked, generated all 9 static pages, and finalized the build. Next.js warned that a parent-directory `package-lock.json` is outside the current Git repository. |
| `git diff --check` | **Passed.** |

The backend suite used an isolated SQLite database (`backend/phase10_2_tests.db`) and vector store (`backend/phase10_2_vectors.db`); it did not point tests at `courtly_rag.db`. Tracked Python bytecode generated during tests was restored afterward.

## Phase 10.2 files changed

- `backend/app/core/judge/models.py`
- `backend/app/core/judge/prompts.py`
- `backend/app/core/judge/service.py`
- `backend/app/core/levels.py`
- `backend/app/core/llm/mock_client.py`
- `backend/app/core/opposing_counsel/models.py`
- `backend/app/core/opposing_counsel/prompts.py`
- `backend/app/core/opposing_counsel/service.py`
- `backend/app/core/orchestration/models.py`
- `backend/app/core/orchestration/service.py`
- `backend/app/core/rag/context.py`
- `backend/app/core/witness/models.py`
- `backend/app/core/witness/prompts.py`
- `backend/app/core/witness/service.py`
- `backend/app/seed.py`
- `backend/scripts/validate_legal_evaluation.py` (Ruff-only cleanup needed for the requested repository-wide lint run)
- `backend/tests/test_phase10_2_reliability.py` (new)
- `backend/tests/test_judge.py`
- `backend/tests/test_objection_session_guard.py`
- `backend/tests/test_orchestration.py`
- `backend/tests/test_simulations.py`
- `backend/tests/test_trial.py`
- `shared/learning_levels.json` (new common configuration)
- `src/data/learning-levels.ts`
- `src/services/mock/index.ts`
- `PHASE_10_2_AI_RELIABILITY_REPORT.md` (this report)

Several files already had uncommitted changes before Phase 10.2 began, including Phase 9 artifacts and legal-source reports. Those existing changes were retained and are not attributed to Phase 10.2.

## Remaining risks and limitations

- Objection heuristics are an educational simulation policy, not a statement of Pakistani evidence law. Prompt-following and the record-term check cannot prove that a ruling is legally or factually correct; facilitator review remains necessary for uncertain or disputed records.
- Citation validation checks that explicit labels resolve to retrieved references. It does not evaluate whether a cited passage entails or legally supports a generated sentence.
- No rights-cleared Pakistani primary authority corpus is available for the courtroom system to rely on. Authority abstention is instructed in role prompts, but semantic detection of every unsupported legal claim is not implemented.
- The required machine-readable structured format is now enforced. Providers that return plain text or omit required fields will fail closed with no persisted turn; existing provider transport interfaces remain unchanged.
- Lint passes with existing warnings; they were not broadened into unrelated UI cleanup.

**Completion verdict:** Phase 10.2 scoped implementation and required verification are complete. No subsequent phase was started.
