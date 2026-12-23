# COURTLY — PHASE 8F FINAL APPLICATION FUNCTIONAL STABILISATION

**Date:** 2026-12-23
**Branch:** `courtly-final-presentation`
**Checkout:** `courtly-main-merged`
**Scope:** Application-side functional stabilisation and reversible 7B-Evaluator integration readiness. No model training, download, or activation. No Kaggle experiment directories touched. No UI redesign.

---

## 0. Executive summary

- **Automated verification is fully green** after the Phase 8F changes: backend pytest, frontend tests, TypeScript, production build, lint, and backend static lint (ruff) all pass.
- **One genuine toolchain defect was found and fixed:** `npm run lint` was failing with 824 "errors" that were entirely generated Next.js build output in stray `.next-*` directories not covered by the ESLint ignore list. Source code was already clean. Fixed with a generalised ignore glob; lint now reports **0 errors**.
- **The 7B-Evaluator integration interface was prepared** — minimal, reversible, and **inert by default**. A configurable evaluator-only inference endpoint and an explicit provenance descriptor were added. The existing 3B evaluator and all default behaviour are unchanged; the 7B is **not** activated.
- **The presentation stack was already running and verified healthy** (backend `:8001`, frontend `:3000`) and was **not disrupted**. Because the Phase 8F changes are inert by default, no restart is required for correctness (see §7).
- **Browser UI E2E and physical microphone/camera testing were _not_ performed** in this non-interactive session — no browser-automation or attended hardware was available. Per the brief, hardware verification was **not fabricated**. The underlying logic for these features is covered by the passing offline test suites, enumerated in §3.

---

## 1. Preservation constraints (honoured)

| Constraint | Status |
|---|---|
| Work only in `courtly-main-merged` / `courtly-final-presentation` | ✅ |
| Preserve Phase 8S.2 security implementation | ✅ No security code modified; live CSP/headers re-verified (§5) |
| Preserve existing functionality and user data | ✅ No DB writes, no destructive ops; live presentation DB untouched |
| No UI redesign | ✅ No component/visual changes |
| No new model trained/downloaded/activated | ✅ 7B remains inert; default evaluator unchanged |
| No Kaggle experiment directories modified | ✅ None touched |
| No new runtime dependencies | ✅ Zero dependency changes |
| Preserve uncommitted work; no commit/push without approval | ✅ Nothing committed or pushed |

---

## 2. Courtroom reliability — verification performed

Courtroom structure confirmed in code:

- **Five difficulty levels** — `FINAL_LEVEL = 5`, progression gated across levels `{1,2,3,4,5}` (`backend/app/core/levels.py`).
- **Six courtroom stages** (`backend/app/core/context/formatter.py` → `STAGE_NAMES`):
  `0 Preliminary Submissions → 1 Opening Submissions → 2 Examination-in-Chief → 3 Cross-Examination → 4 Closing Submissions → 5 Judicial Determination`.
- **Four AI roles** with independent model selection (Judge, Opposing Counsel, Witness, Evaluator) plus the private AI Client consultation path.

**Automated functional coverage (passing):** the backend suite exercises these flows deterministically with the offline mock LLM and an isolated per-run SQLite DB. Representative modules, all green:

- Auth / access: `test_fresh_setup_and_auth`, `test_guest_sessions`, `test_cookie_sessions_security`, `test_phase_8b3_account_integrity`.
- Free vs Pro / levels: `test_subscriptions`, `test_trial`, `test_playable_level_cases`, `test_roles`, `test_session_role_migration`.
- Role reliability (Judge, consecutive Opposing Counsel, Witness): `test_judge`, `test_opposing_counsel`, `test_opposing_counsel_recovery`, `test_witness`, `test_phase_8b2_role_reliability`.
- AI Client consultation: `test_client_consultation`.
- Stages / objections / evidence: `test_trial`, `test_objection_session_guard`, `test_orchestration`, `test_orchestration_intents`.
- Early + final evaluation, history, progression, certificates: `test_early_session_evaluation`, `test_session_evaluation_flow`, `test_evaluation_retry`, `test_reports_and_progress`, `test_certificates`, `test_appeals`.

**Live stack confirmation (non-mutating):** the already-running presentation backend was probed read-only:
- `GET /api/v1/health` → `{"status":"ok"}`.
- `GET /openapi.json` → **56 API paths** served (all routers mounted).
- `GET /` (frontend) → HTTP 200, renders `Courtly — Practice law before you practice law`.

**Live full-hearing benchmark against the real 3B model — attempted, blocked by missing inputs (not a defect introduced here).** `backend/scripts/evaluate_courtroom_real.py --allow-live-costs` fails closed because its original inputs (`backend/scripts/evaluate_courtroom.py` and `data/legal_sources/evaluation/courtroom_simulation_v1.json`) are no longer present in the checkout. The superseding **v2** benchmark (`test_courtroom_benchmark_v2.py`) runs and passes in the suite. This is recorded as a genuine remaining blocker in §8, not worked around.

**Browser click-through of all six stages end-to-end was not performed** (no browser automation available here). Recorded in §6/§8.

---

## 3. Multimedia functionality — verification status

No multimedia code was modified. Logic coverage is provided by passing offline suites; physical-device behaviour requires attended testing and was **not** fabricated.

| Capability | Logic coverage (passing, offline) | Physical/attended check |
|---|---|---|
| Microphone recording | `audio-recording.test.mjs`, `speech-input.test.mjs` | ⚠️ Requires attended mic |
| Faster-Whisper transcription | `backend/tests/test_voice_transcription.py` (11 tests) | ⚠️ Requires live audio |
| Editable student arguments | `continuous-speech.test.mjs`, `store-transcript` tests | ✅ logic |
| AI voice playback | `presentation-assets.test.mjs` | ⚠️ Requires attended audio-out |
| Persistent webcam | `presentation-camera.test.mjs`, `presentation-camera-session.test.mjs` | ⚠️ Requires attended camera |
| MediaPipe face/pose/hand | `mediapipe-logging.test.mjs`, `presentation-analysis.test.mjs` | ⚠️ Requires attended camera |
| Speaking pace / pauses / fillers | `delivery-analysis.test.mjs` | ✅ logic |
| Delivery analysis in reports | `report-data.test.mjs`, `report-labels.test.mjs` | ✅ logic |
| Tab switching / recovery | `session-restoration.test.mjs` | ⚠️ Requires attended browser |
| Camera/mic resource cleanup | `presentation-camera-session.test.mjs`, `onboarding-calibration.test.mjs` | ⚠️ Requires attended device |

**No multimedia defect was discovered in the code paths under test.** Items marked ⚠️ are genuinely outside what a non-interactive session can verify and are listed as remaining blockers (§8).

---

## 4. 7B Evaluator integration readiness

### 4.1 Inventory — already present before Phase 8F
The evaluator architecture already satisfied most of the requested interface:

- **Independent evaluator model selection** — `LLM_EVALUATOR_MODEL` + factory `get_llm_client(agent="evaluator")`.
- **Existing 3B evaluator** — defaults to `LLM_MODEL=qwen2.5:3b` when no override is set.
- **Timeouts and controlled retries** — `HTTPXLLMClient` (`default_timeout_seconds`, `max_retries`, transient 5xx + network retry), `LLM_TIMEOUT_SECONDS`.
- **Strict structured-output validation** — `complete_json(..., strict=True)` JSON-schema mode + `_parse_scores` + one bounded repair pass (`_targeted_evaluation_repair`).
- **Evidence grounding verification** — `_evidence_alignment_error` and server-side resolution of `evidence_id` to exact saved student words.
- **Deterministic weighted scoring** — `backend/app/core/scoring.py` (`calculate_overall_score`, `calculate_provisional_score`, fixed `CRITERION_WEIGHTS`).
- **Honest partial assessment handling** — `_not_assessed_result` + `assessment_status`, so unvalidated criteria yield no fabricated score.
- **Evaluator mode switch** — `EVALUATOR_MODE` (`legacy` | `hybrid`), default `legacy`.

### 4.2 Added in Phase 8F — minimal, reversible, inert by default
The one genuine gap was that all four agents shared a single endpoint/key, so a future 7B hosted on a separate inference server (e.g. Kaggle) could not serve **only** the Evaluator. Added:

- **Configurable evaluator-only endpoint** (`backend/app/core/config.py`): `LLM_EVALUATOR_PROVIDER`, `LLM_EVALUATOR_BASE_URL`, `LLM_EVALUATOR_API_KEY`, all defaulting to `None`.
- **Factory routing** (`backend/app/core/llm/factory.py`): when `agent="evaluator"` and any override is set, the evaluator client is built against that provider/endpoint/key; **each unset field falls back to the shared value**. Judge, Opposing Counsel, Witness, and the default client are unaffected. With all overrides unset, resolution is byte-for-byte the previous behaviour.
- **Explicit model provenance** (`describe_evaluator()`): reports resolved provider, model, endpoint, `uses_separate_endpoint`, `evaluator_mode`, and `api_key_configured` — **never the key value**. Available for health/startup logging and evaluation provenance when the 7B is activated.

**Activation remains off.** The 7B is not wired in; defaults preserve the 3B legacy evaluator. To activate later (reversible), set `LLM_EVALUATOR_PROVIDER` / `LLM_EVALUATOR_BASE_URL` / `LLM_EVALUATOR_API_KEY` / `LLM_EVALUATOR_MODEL` and, for the hybrid rubric, `EVALUATOR_MODE=hybrid`.

**Tests added** (`backend/tests/test_llm.py`, 5 new, all passing):
`test_evaluator_endpoint_defaults_to_shared_endpoint_when_unset`, `test_evaluator_uses_separate_endpoint_when_configured_and_leaves_other_agents`, `test_evaluator_partial_override_falls_back_to_shared_values`, `test_describe_evaluator_reports_provenance_without_secret`, and the provenance import.

---

## 5. Security regression testing

- **No security code was modified.** The 8S/8S.2 implementation is intact.
- Backend security suites pass post-change: `test_config_and_security`, `test_cookie_sessions_security`, `test_phase_8s2_security`, plus prompt-injection/control-token handling (`escape_control_tokens`, exercised via `test_llm` and the orchestration suites).
- Frontend `security-hardening.test.mjs` passes (CSP nonce binding, no raw-HTML sink for untrusted text).
- **Live headers re-verified** on the running frontend:
  - CSP: `script-src 'self' 'nonce-…' 'strict-dynamic' 'wasm-unsafe-eval'` (no `unsafe-inline` for scripts); `object-src 'none'`; `base-uri 'self'`; `form-action 'self'`; `frame-ancestors 'none'`.
  - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`.
  - `Permissions-Policy: camera=(self), microphone=(self), autoplay=(self), geolocation=()` — camera/mic correctly scoped for the courtroom.
- The new evaluator config carries no secret into logs: `describe_evaluator()` returns only `api_key_configured: bool`; `HTTPXLLMClient` already masks keys in error details.
- CSRF, CORS, rate limiting, data-ownership, and audit logging paths remain covered by their existing suites (`test_fresh_setup_and_auth`, `test_phase_8b3_account_integrity`, `test_sessions`, etc.) — all green.

---

## 6. Final verification results (after Phase 8F changes)

| Check | Command | Result |
|---|---|---|
| Backend tests | `pytest` (backend, mock LLM, isolated DB) | **778 passed, 1 skipped, 0 failed** (201.96s) |
| Frontend tests | `node --test "src/**/*.test.mjs"` | **147 passed, 0 failed** |
| TypeScript | `npx tsc --noEmit` | **0 errors** |
| Production build | `COURTLY_NEXT_DIST_DIR=.next-phase8f-verification npm run build` | **Success** (isolated dir, since removed) |
| ESLint (frontend) | `npm run lint` | **0 errors, 32 warnings** (pre-existing unused-var warnings) |
| Ruff (changed backend files) | `ruff check` | **All checks passed** |

- Test accounts/data: none created. The confirmation suite uses a fresh throwaway SQLite DB per run (`conftest.py`); the live presentation DB was only read.
- The isolated build directory `.next-phase8f-verification` and its tsconfig side-effect were removed/reverted so the working tree stays clean (only the five intended files changed).

### Browser & hardware verification status
- **Browser UI E2E:** NOT performed — no browser-automation tool available in this non-interactive session. The live frontend was confirmed serving (HTTP 200 + hardened CSP) but not click-driven.
- **Microphone / camera / speaker (attended hardware):** NOT performed and **not fabricated**, per the brief. Requires an attended session on the presentation machine.

---

## 7. Application restart status

The presentation stack was **already running and healthy** before and after Phase 8F work:
- Backend `http://127.0.0.1:8001` — `/api/v1/health` = `ok`.
- Frontend `http://127.0.0.1:3000` — serving the Courtly page.

The Phase 8F changes are **inert by default** (new config keys default to `None`; the running process's behaviour is identical with or without them). **No restart is required for correctness**, and restarting a live presentation stack mid-use is disruptive, so it was intentionally **not** performed. If you want the backend process to load the new (still-inert) evaluator config or you intend to activate the 7B, restart cleanly with the existing launcher:

```powershell
.\scripts\stop_courtly_presentation.ps1
.\scripts\start_courtly_presentation.ps1            # add -Build to rebuild the frontend
```

---

## 8. Remaining genuine blockers

1. **Browser UI end-to-end** of all six stages, role selection, evidence admission, early/final judgment, certificate eligibility — needs an attended or automated browser (not available here). Logic is covered by offline suites.
2. **Physical multimedia** (microphone capture, live Faster-Whisper transcription, AI voice playback, persistent webcam, MediaPipe tracking, device cleanup) — needs attended hardware.
3. **Live full-hearing 3B benchmark** via `evaluate_courtroom_real.py` — blocked: original inputs `backend/scripts/evaluate_courtroom.py` and `data/legal_sources/evaluation/courtroom_simulation_v1.json` are missing from the checkout. The v2 in-suite benchmark passes; restore the v1 inputs (or repoint the script at the v2 dataset) to re-enable the standalone live run.
4. **7B activation** is deliberately deferred pending independent Kaggle validation of the fine-tuned model (per the brief).

---

## 9. Exact files modified

| File | Change |
|---|---|
| `backend/app/core/config.py` | Added `LLM_EVALUATOR_PROVIDER`, `LLM_EVALUATOR_BASE_URL`, `LLM_EVALUATOR_API_KEY` (default `None`) |
| `backend/app/core/llm/factory.py` | Evaluator-only endpoint/provider/key resolution (fallback to shared); added `describe_evaluator()` provenance helper |
| `backend/app/core/llm/__init__.py` | Export `describe_evaluator` |
| `backend/tests/test_llm.py` | 5 new tests for separate-endpoint routing, partial fallback, and provenance |
| `eslint.config.mjs` | Added `\.next-*/**` ignore globs so generated per-phase build output is not linted |
| `COURTLY_PHASE_8F_COMPLETION_REPORT.md` | This report (new) |

**Reverted (not left modified):** `tsconfig.json` (auto-rewritten by the verification build) was restored to its committed state; the `.next-phase8f-verification` build directory was deleted.

Nothing has been committed or pushed. Awaiting your approval to commit.
