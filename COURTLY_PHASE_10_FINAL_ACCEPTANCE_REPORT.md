# Courtly — Phase 10: Live Model Deployment & Final Acceptance Report

**Date:** 2026-12-24
**Branch:** `courtly-final-presentation`
**Phase 9 commit (approved, committed this phase):** `0e7ed02246fbf2a83079cb015c329c4622a3ba16`
**Preserved security checkpoint:** `f5cc5e5834e605f1988977762e05d6a421991c8b` (ancestor of `0e7ed02`; intact)
**Not pushed. 7B evaluator not activated for progression/certificates.**

### Legend — every claim is tagged
- **[IMPLEMENTED]** code exists and is unit-tested offline
- **[OFFLINE]** verified by automated suites with mock/stub or recorded artifacts
- **[LIVE]** actually executed against a real running service this session
- **[BLOCKED]** genuinely could not be done in this environment; exact steps given
- No physical-hardware or browser claim is made unless it was actually executed.

---

## Environment (probed, not assumed)

| Fact | Value |
|---|---|
| Ollama | **0.40.25 running**; models: `qwen2.5:3b` (1.9 GB), `qwen2.5:7b` (4.7 GB, **base**) |
| OpenAI-compatible endpoint | `http://127.0.0.1:11434/v1` reachable |
| GPU | RTX 2050, **4096 MiB** (≈3962 MiB free) |
| Presentation stack | `:8001` `{"status":"ok"}`, `:3000` HTTP 200 |
| Live stack LLM config (`backend/.env`) | `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:3b`, `LLM_BASE_URL=.../v1`, `LLM_API_KEY=ollama` |
| 7B conversion toolchain in venv | **absent** (torch/transformers/peft/llama_cpp/safetensors all missing) |
| Fine-tuned 7B adapter | present on disk (`data/training/courtly_7b_verified/extracted/adapter/`), **not deployed** |

---

## Task 1 — Actual 7B inference

**Honest status: the fine-tuned 7B is NOT deployed this session. [BLOCKED]**

- The only 7B in Ollama is the **unmodified base** `qwen2.5:7b`, not our adapter. The task
  explicitly requires the fine-tuned adapter, so the base model does not satisfy it.
- Deploying the adapter requires: install torch/transformers/peft/llama.cpp, obtain base
  FP16 weights (~15 GB), merge adapter, convert → GGUF Q4_K_M, `ollama create`. The venv
  has **none** of that toolchain; this is a Kaggle (GPU) conversion job, as intended.
- Free remote inference as a **live endpoint** remains unavailable without a third-party
  tunnel (platform-bypass / unauthenticated-endpoint risk) — **not done**.

**What WAS verified [LIVE] — transport/contract/endpoint, base model as stand-in:**
Ran the `criterion_7b` integration layer against the **real Ollama endpoint** with
`qwen2.5:7b` (base). Result:

| Check | Result |
|---|---|
| Criteria returned under schema-constrained contract | **8/8** (7 assessed, 1 not_observed, 0 failures) |
| Criterion order preserved | ✅ |
| **Recorded model identity = serving model** | `qwen2.5:7b` recorded in provenance ✅ |
| Authentication (Bearer key) | accepted ✅ |
| Latency | **~17.4 s/criterion** (139 s / 8) on 4 GB GPU + CPU offload |
| Endpoint reliability | exit 0, no transient failures |

This proves the endpoint, auth, strict-JSON contract, provenance and persistence path
work end-to-end. **It is NOT acceptance of the fine-tuned model**: the base model is
uncalibrated and rated 7/8 criteria `demonstrated_correctly` on a strong-but-imperfect
transcript — exactly the over-generosity the fine-tune/calibration must fix. The ~17 s/item
latency is a real datum: a 7B evaluator on this laptop is slow; remote GPU or a lighter
quant matters for a live demo.

---

## Task 2 — Integration correctness

| Requirement | Status | Evidence |
|---|---|---|
| Real evaluation API / DB persistence / frontend rendering | **[LIVE] transport + [OFFLINE] shape** | Live Ollama run produced rows in the exact persisted shape; the stack renders the same shape (verified Phase 9) |
| Assessment-method provenance | **[IMPLEMENTED]** | every row carries `assessment_method=criterion_classification_7b`, `rubric_version=criterion-7b-1.0`, model label |
| Retry compatibility | **[OFFLINE]** | preserved-assessment test: a prior `criterion_7b` row is reused without re-calling the model |
| Recorded model identity = serving model | **[LIVE]** | `qwen2.5:7b` from the HTTP response recorded in provenance |
| References validated against **each input's** offered evidence (not an answer-derived catalog) | **[IMPLEMENTED/OFFLINE]** | `build_reference_catalog` builds S/D/F from the context; 4 new tests reject hallucinated `S3/D2/F5/S99` identifiers not offered by that input |
| Long transcripts handled without silent evidence loss | **[IMPLEMENTED/OFFLINE]** — **new guard this phase** | `MAX_EVIDENCE_CONTEXT_CHARS=24000`; oversized hearings fail closed → all criteria `not_assessed` with explicit reason; test asserts the model is never called and no silent truncation |
| Semantic evidence support (beyond identifier validity) | **[BLOCKED / documented limitation]** | only identifier membership is validated today; semantic support is **not measured** (matches the pilot artifact's own caution). Path: adopt hybrid-style evidence gates + a semantic check |
| Calibrate 90/55/15 mapping against reviewed hearings | **[BLOCKED]** | no human-reviewed real hearings exist (pilot is 32-item single-author synthetic); mapping stays **provisional** and must not drive official marks |
| Eight criteria & weights preserved | ✅ | `CRITERION_WEIGHTS` unchanged; end-to-end weighted demo used them verbatim |

**Explicitly honoured:** uncalibrated scoring is **not** enabled for official progression or
certificates — `EVALUATOR_MODE` default stays `legacy`.

---

## Task 3 — Courtroom participants (3B)

**Confirmed running model:** `qwen2.5:3b` via Ollama for **all** agents — from the live
`backend/.env` (`LLM_MODEL=qwen2.5:3b`) and `ollama list`. No adapter is applied to the 3B;
no separate evaluator override is set, so the legacy evaluator also uses 3B.

| Agent | Suite | Result |
|---|---|---|
| AI Judge | `test_judge.py` | included in **231 passed** |
| AI Opposing Counsel | `test_opposing_counsel.py` (+ recovery) | ✅ |
| AI Witness | `test_witness.py` | ✅ |
| AI Client | `test_client_consultation.py` | ✅ |

**AI Client consultation workflow (audited):**
- `assigned_client_context` builds the client's **private** context (party name, goals,
  positions) and **deliberately excludes** opponent witness files, legal analysis and RAG.
- Client instructions enter the case context through that assigned party context; answers are
  generated by `generate_client_answer` with anti-impersonation and anti-leak guards (won't
  pose as judge/witness/evaluator, won't reveal the dossier/internal context, won't fabricate
  unprovided dates/amounts/motives/clauses).
- **Client as witness:** supported — `resolve_client_representative` finds a dossier-listed
  party witness and the consultation response exposes `eligible_client_witness_name/role`.
- The client component is intact and not neglected.

---

## Task 4 — Multimodal acceptance

**Logic [OFFLINE] fully verified; physical capture [BLOCKED] (no attended hardware/browser).**

| Capability | Generated | In final report | Unavailable handling |
|---|---|---|---|
| Facial landmarks / movement | ✅ FaceLandmarker + `jawOpen` | ✅ Visual analysis | `null` when quality low |
| Head orientation / approx. gaze | ✅ yaw proxy | ✅ | `null`; "not eye contact" stated |
| Posture / movement | ✅ pose geometry | ✅ | per-metric `null` |
| Hand gestures | ✅ HandLandmarker | ✅ | `handVisible=null` |
| Speaking pace / pauses / fillers / fluency | ✅ RMS + Whisper transcript | ✅ Vocal analysis | `null` unless reliable |

- **Missing/unreliable sensor inputs [OFFLINE]:** covered by the frontend suite (e.g. "does
  not present per-metric percentages from fewer than fifteen valid observations",
  face/pose recovery after landmark loss). Metrics return `null`/"Insufficient observations"
  — never a penalty. (147 frontend tests pass.)
- **Independence [OFFLINE]:** the report states twice that delivery is separate and "No
  delivery value affects legal evaluator marks"; no honesty/personality/emotion inference.
- **Physical webcam/microphone/speaker [BLOCKED]:** not executed — no attended hardware or
  browser automation this session. No claim is made that a physical capture "passed".

**Browser-only persistence — sufficiency assessment (documented, no DB change made):**
Delivery/visual metrics persist in **client-side localStorage** only. For *this project's
final demonstration* that is **sufficient and arguably preferable**: it keeps delivery data
off the server, reinforces separation from legal marks, and needs no schema change. **It is
insufficient** if the project later requires: cross-device/cross-browser report access,
tamper-resistant delivery records, or instructor-side audit of delivery metrics. If any of
those become requirements, a secure backend store (new table keyed by session + owner, behind
the existing auth/ownership checks) would be needed — **not introduced here**, per the
no-DB-change-without-approval constraint.

---

## Task 5 — Complete courtroom rehearsal

| Aspect | Status |
|---|---|
| Six-stage flow, roles, evidence, objections, witness exam, rebuttals, progress, certificate eligibility | **[OFFLINE]** covered by passing suites (`test_session_evaluation_flow.py`, `test_orchestration.py`, stage/progress/certificate suites) with the 3B agents |
| Live 3B hearing behaviour | **[LIVE, earlier]** the Phase 8 live rehearsal exercised the running 3B stack |
| **Final evaluation genuinely generated by the fine-tuned 7B** | **[BLOCKED]** — the fine-tuned 7B is not deployed; cannot be verified this session |

A full manual 6-stage click-through for the demo should be done attended; the application
logic for every stage is exercised by the green offline suites.

---

## Task 6 — Final security verification

- **Security checkpoint `f5cc5e5` preserved** — it is an ancestor of the Phase 9 commit; no
  auth/RBAC/IDOR/validation/headers/rate-limit/secrets change this phase.
- **SQLite filesystem permission enforcement — verified, and the honest result is: NOT yet
  enforced on the dev DB.** `icacls backend/courtly_demo.db` shows **fully inherited `(I)`**
  ACLs: owner / SYSTEM / Administrators have Full; and `CodexSandboxUsers` plus two local SIDs
  hold **Modify**. Inheritance is not disabled. The reviewable `harden_db_permissions.ps1`
  (disables inheritance, strips broad principals; `-WhatIf` validated in the prior phase) is a
  **deploy-time** action and was **deliberately not applied** to the live demo DB — applying it
  could lock out the sandbox account the app runs under. SQLite has no GRANT, so this ACL is the
  only least-privilege mechanism; enforcement is a documented, approval-gated deploy step.
- **Browser security demos (XSS via UI, protected-route redirect) — [BLOCKED]:** no browser
  automation is enabled in this non-interactive session. Exact manual steps remain in
  `COURTLY_SECURITY_TEST_RESULTS.md` §3. No claim is made that they passed in a browser.
- **Regression suites [OFFLINE/LIVE]:** backend full suite and full frontend suite re-run — see
  the verification table below.

---

## Verification results (this phase)

| Check | Result |
|---|---|
| Criterion-7B integration tests (incl. 5 new: 4 ref-grounding + 1 long-transcript guard) | **27 passed** |
| Four 3B agent suites (judge/opposing/witness/client) | **231 passed** |
| Live Ollama `criterion_7b` contract run (base 7b) | **8/8 contract, provenance ✅, ~17 s/item** |
| Full backend suite (after guard edits) | **807 passed, 1 skipped** (802 + 5 new; zero regressions) |
| Full frontend suite (`node --test`, 29 files) | **147 passed** |
| TypeScript `tsc --noEmit` | **0 errors** (Phase 9; no further TS change) |
| Default evaluator mode | **`legacy`** (inert) |

---

## Files changed this phase

| File | Change |
|---|---|
| `backend/app/core/criterion_evaluation.py` | long-transcript fail-closed guard (`MAX_EVIDENCE_CONTEXT_CHARS`, `_oversized_row`) |
| `backend/tests/test_criterion_evaluation.py` | +5 tests (per-input ref grounding ×4, oversized-transcript guard) |
| `COURTLY_PHASE_10_FINAL_ACCEPTANCE_REPORT.md` | this report |

Phase 9 code (`0e7ed02`) is committed; the above Phase 10 changes are **uncommitted** pending approval. Nothing pushed. No DB/security/frontend/model change.

---

## Remaining blockers (ranked) & exact next steps

1. **Deploy the fine-tuned 7B (the headline blocker).** On Kaggle GPU: merge adapter into
   `Qwen/Qwen2.5-7B-Instruct`, convert → GGUF **Q4_K_M** (llama.cpp), download; locally
   `ollama create courtly-eval-7b -f Modelfile`; set `LLM_EVALUATOR_PROVIDER=ollama`,
   `LLM_EVALUATOR_BASE_URL=http://127.0.0.1:11434/v1`, `LLM_EVALUATOR_API_KEY=<key>`,
   `LLM_EVALUATOR_MODEL=courtly-eval-7b`, `EVALUATOR_MODE=criterion_7b` in a **non-production** profile.
2. **Acceptance over full transcripts** (not the 32-item pilot) on the deployed model: accuracy,
   grounding, abstention, consistency, latency. No production accuracy claim until then.
3. **Add semantic evidence-support checking** (beyond identifier validity).
4. **Calibrate the 90/55/15 anchors** against human-reviewed hearings before any official marking.
5. **Browser demos** (XSS, protected-route redirect) — run attended via `COURTLY_SECURITY_TEST_RESULTS.md` §3.
6. **Enforce DB least-privilege at deploy** via `harden_db_permissions.ps1` (approval-gated).
7. Only then enable `criterion_7b` outside production, re-run suites, and seek commit/push approval.
