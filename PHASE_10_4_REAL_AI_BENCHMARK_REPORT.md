# Phase 10.4 — Real AI Benchmark & Intelligence Optimization

**Assessment date:** 2026-12-06  
**Verdict:** `BENCHMARK_PARTIAL — LIVE_MODEL_BLOCKED`  
**Reason:** `backend/.env` is absent, no `LLM_PROVIDER` or `LLM_API_KEY` environment override is configured, and Courtly resolves to `LLM_PROVIDER=mock`. No real-provider request was made.

## Configuration and architecture audit

- `backend/.env`: **not present**. `backend/.env.example` contains `LLM_PROVIDER=mock` and a placeholder credential only; the placeholder is not treated as a credential.
- Effective settings loaded without exposing secrets: provider `mock`; model setting `gpt-4o-mini`; API key configured: **false**. The model string is configuration metadata only; it was not invoked.
- `backend/app/core/llm/factory.py` supports the offline mock and OpenAI-compatible HTTP provider. Real calls use `HTTPXLLMClient`; the factory requires a configured nonempty key for real providers.
- Judge, Opposing Counsel, and Witness are called through their existing services and strict response parsers. Phase 10.2 already provides role and stage checks, authority abstention instructions, and evidence/witness boundaries. No prompt or participant architecture rewrite was justified without real responses.
- The Phase 10.3 mock run remains separate at [its original result](data/legal_sources/evaluation/runs/courtroom_eval_v1.0.0_mock_20261206T080106Z.json): 30/30 service-contract checks passed. Those results are not real-model evidence.

## Real benchmark status

The fail-closed [real benchmark runner](backend/scripts/evaluate_courtroom_real.py) checks the existing provider configuration and writes a blocked record instead of substituting MockLLM. If a supported real provider and credential are later configured, it requires explicit `--allow-live-costs` consent before requests. It uses temporary SQLite data with RAG disabled, records response text, scenario/participant, latency and token usage where returned, omits raw provider payloads and credential values, and leaves cost as unknown unless a pricing source is deliberately supplied.

The [versioned run record](data/legal_sources/evaluation/runs/courtroom_eval_v1.0.0_real_20261206T124022Z.json) has run ID `courtroom-real-blocked-20261206T124022Z`:

- Configured provider: `mock`; configured model string: `gpt-4o-mini` (not invoked).
- Scenarios requested: **30**; executed against a real model: **0**; not executed: **30**.
- Every scenario records `not_executed` and the same precise blocker: the configured provider is mock. No model response, latency, or token data is represented as real.
- Three Phase 10.3 workflow-focused scenarios receive a supplemental Opposing Counsel call in the future live path, so all 30 scenarios can exercise a real participant service while workflow invariants are checked separately.

## Human review and failure analysis

The [review scoring CSV](data/legal_sources/evaluation/real_ai_review_template_v1.csv) has one row per scenario, includes the scenario expectations and review dimensions, and leaves every model response, score, failure category, severity, and note blank. All entries are `NOT_REVIEWED`. The [1–5 reviewer rubric](data/legal_sources/evaluation/phase10_4_reviewer_rubric.md) defines scores and makes clear that fictional exercises cannot establish Pakistani-law accuracy.

No actual model output was available, so no participant-level quality result, real-model failure, top-three observed weakness, or intelligence improvement can be claimed. The following are **priority probes, not observed failures**:

1. **Judge — evidence-specific objection reasons and abstention:** check whether reasons identify the incomplete record and whether unresolved objections remain unresolved across objection categories. Probe IDs include `CTY-SIM-L1-S0-001`, `CTY-SIM-L2-S3-010`, `CTY-SIM-L3-S2-015`, and `CTY-SIM-L5-S4-029`.
2. **Witness — knowledge boundaries and contradiction correction:** check for claims outside the supplied witness statement and whether the model corrects a prior inconsistent turn. Probe ID: `CTY-SIM-L4-S3-022`.
3. **Opposing Counsel — fact fidelity and relevance:** check responsiveness to the stated task and prevent unadmitted items or party assertions from becoming facts. Probe IDs include `CTY-SIM-L1-S1-002` and `CTY-SIM-L5-S3-028`.

The current 30 scenarios cover the five-by-six level/stage matrix, all objection labels, evidence admission, missing information, witness consistency and workflow transitions. No additional synthetic scenarios were justified without observed model failures. No participant prompt or service was changed because there is no before/after model-output evidence; this avoids claiming unverified optimization.

## Verification and production-data integrity

- Phase 10.3 dataset tests and Phase 10.4 live-runner/review-template tests: **8 passed**.
- Full backend suite using task-local SQLite and vector-store files: **302 passed, 1 skipped, 0 failed, 0 errors**. The existing skip is the local E5 embedding smoke test; it requires `COURTLY_LOCAL_E5_MODEL_PATH`. There were 411 existing JWT key-length and framework deprecation warnings.
- Ruff on changed scripts and tests: **passed** (`All checks passed!`).
- `git diff --check`: **passed** (exit 0; Git emitted existing line-ending notices).
- Frontend files did not change; no TypeScript or frontend build run was needed.
- `backend/courtly.db` Git blob SHA-1 matches `HEAD` (`5a20a0d2c5a6ded078093f7062aac24322e22d29`). Full tests used an isolated SQLite path and a repository-local temporary vector store; `.phase10_4_test_artifacts` was removed afterward. `backend/courtly_rag.db` retained its prior modification timestamp (2026-12-01 14:03:38); its observed SHA-256 after verification is `05de20b48308ec20b561b8ceca902f7c04430ea36502a06d5270a18005af1f1e`.
- No production legal documents, inventory statuses, RAG indexes, external datasets, or model weights were changed or acquired. No live API, training, or fine-tuning was performed. No credentials appear in outputs.

## Files changed for Phase 10.4

- `PHASE_10_4_REAL_AI_BENCHMARK_REPORT.md`
- `backend/scripts/create_phase10_4_review_template.py`
- `backend/scripts/evaluate_courtroom.py` (instrumentation hooks for safe live-run telemetry and supplemental AI calls on workflow scenarios; default mock baseline remains separate)
- `backend/scripts/evaluate_courtroom_real.py`
- `backend/tests/test_phase10_4_live_benchmark.py`
- `data/legal_sources/evaluation/phase10_4_reviewer_rubric.md`
- `data/legal_sources/evaluation/real_ai_review_template_v1.csv`
- `data/legal_sources/evaluation/runs/courtroom_eval_v1.0.0_real_20261206T124022Z.json`

Phase 9–10.3 source documents, inventory review history, and existing reports were preserved.

## Remaining blocker and next step

Configure the existing intended provider and a valid credential in `backend/.env` (or the process environment), then run `python scripts/evaluate_courtroom_real.py --allow-live-costs` from `backend` only if those provider charges are authorized. Until that happens, all real-model comparisons and reviewer scoring remain pending.

**Phase 10.4 verdict:** `BENCHMARK_PARTIAL — LIVE_MODEL_BLOCKED`. Live-model testing was not performed, and the phase is not marked complete.
