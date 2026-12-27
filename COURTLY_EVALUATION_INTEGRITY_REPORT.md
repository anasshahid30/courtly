# COURTLY — Phase 1: Evaluation Integrity & Premature Scoring Fix

**Branch:** `courtly-final-presentation`
**Date:** 2026-12-26
**Scope:** Backend evaluation/scoring integrity only. No model deployment,
retraining, UI redesign, or security changes. The fine-tuned 3B simulation
model and the downloaded 7B NF4 artifact were left untouched; the 7B evaluator
was **not** activated or reconfigured during this phase.

---

## 1. The defect (root cause, confirmed against the live database)

A student could see an overall performance percentage for a hearing that never
progressed past the opening stage.

Reproduced from `courtly_demo.db`:

| Session | Status | Stage | Criteria assessed | Old headline shown |
|--------:|--------|------:|-------------------|--------------------|
| **86** | `EARLY_COMPLETED` | 0 | **2 / 8** (radical_clarity 75, unshakable_credibility 85) | **≈79.6 %** |
| 77 | `EARLY_COMPLETED` | 0 | 6 / 8 (2 insufficient_evidence) | provisional mean |

The `≈79.6 %` was a provisional weighted mean over only the two assessed
criteria: `(15×75 + 13×85) / (15+13) = 2230/28 = 79.64`. It was surfaced as the
report's overall score even though the hearing had completed **zero** of the six
procedural stages and six of eight criteria were never observed.

The pass/fail and level-progression logic was already correct (early
completions never advanced progress). The integrity gap was that an **aggregate
percentage** was still computed and displayed for incomplete hearings.

## 2. The fix (single, centralized gate)

A hearing now earns a **final overall percentage and pass/fail only** when it is
a complete six-stage hearing with all eight criteria scored. Every incomplete
hearing (early completion) and every partially-assessed transcript returns
**"Not available"** for the overall score and withholds pass/fail, while keeping
all per-criterion formative feedback, coverage counts, and the honest
Assessed / Insufficient-evidence / Not-observed / Unavailable states.

**New single source of truth — `backend/app/core/scoring.py`:**

- `final_outcome(criterion_rows, *, early) -> (overall, passed)` — returns a real
  overall and pass/fail **iff** `early is False` **and** all eight required
  criteria carry a supported numeric score; otherwise `(None, None)`.
- `INCOMPLETE_HEARING_MESSAGE` — the exact user-facing string required by the
  specification:
  > "Assessment incomplete. Complete the required hearing stages and provide
  > sufficient advocacy evidence to receive a final score."

Every evaluation/display/enforcement path was routed through that one gate, so
no surface can diverge:

- `_assessment_summary` — emits the authoritative `overall_score`, `passed`,
  `provisional`, coverage, and the exact message (incomplete → the message
  above; zero-coverage → "AI assessment was unavailable…"; complete →
  "Complete assessment…").
- `_completion_result` — completion response now takes overall/passed/provisional
  from the gate.
- `complete_session` — progression (`attempts`, `best_score`, `PASSED`) is driven
  by the same gate; incomplete hearings still never advance progress.
- `get_session_report`, `get_my_sessions` — report and history derive
  overall/passed from the gate (both the current and legacy-row branches).
- `admin.py` session listing — admin overall is resolved through the same gate;
  no provisional percentage is shown for incomplete hearings.

**Preserved, not changed:** per-criterion scores, feedback and evidence quotes;
the `not_assessed` / `insufficient_evidence` / `not_observed` states (never
zeroed, never fabricated); the participation-eligibility gate; the 3B/7B/legacy
provenance fields; duplicate-submission and retry protection; `calculate_provisional_score`
(still used by the offline benchmark scripts only, not the app display paths).

**No frontend code changed.** Every surface already renders a null overall
safely — performance page "—" + message + coverage, history "No overall score",
dashboard "No scored assessment yet"/"Provisional result · View feedback",
progress `isComparableComplete` excludes incomplete hearings, admin
"Unavailable", certificates derive only from `best_score` (written only on a
genuine full pass). The backend was the missing half; session 86 now shows
**Overall: Not available · coverage 2/8 · "Assessment incomplete…"** with its two
real criterion scores intact, with no destructive deletion.

## 3. Exact files modified

| File | Change |
|------|--------|
| `backend/app/core/scoring.py` | +`final_outcome()` gate, +`INCOMPLETE_HEARING_MESSAGE` |
| `backend/app/routes/sessions.py` | route `_assessment_summary`, `_completion_result`, `complete_session`, `get_session_report`, `get_my_sessions` through the gate; drop provisional-number display paths |
| `backend/app/routes/admin.py` | admin session overall resolved through the gate |
| `backend/tests/test_early_session_evaluation.py` | updated 3 assertions to the new "Not available" behavior |
| `backend/tests/test_evaluation_integrity.py` | **new** — Phase 1 regression module (unit gate + session-86 end-to-end) |

Diff: 4 files changed +100 / −70 (plus the new test module). No migration — the
overall score is computed, never stored, so the change is fully reversible and
touches no user data.

## 4. Behaviour: before vs after

| Scenario | Overall (before) | Overall (after) | Pass / progression |
|----------|------------------|-----------------|--------------------|
| Incomplete hearing, 2/8 (session 86) | ≈79.6 % | **Not available** + exact message | none (unchanged) |
| Early, all 8 assessable from partial transcript | provisional # | **Not available** + exact message | none (unchanged) |
| Complete 6-stage, partial coverage | provisional # | **Not available** | none |
| Complete 6-stage, 8/8 scored | real % | **real %** (unchanged) | pass/fail + progression (unchanged) |
| Zero coverage (AI unavailable) | Not available | **Not available** ("AI assessment was unavailable…") | none (unchanged) |

## 5. Test results

- **Backend full suite:** `825 passed, 1 skipped` (exit 0, 241 s). The 1 skip and
  7 warnings are pre-existing and unrelated (a Starlette 422 deprecation warning).
- **New regression module** `test_evaluation_integrity.py`: `5 passed`
  - `final_outcome` awards a score only for a complete, non-early 8/8 rubric
  - withholds the score for early even when fully scored
  - withholds the score for partial coverage
  - ignores unobserved rows without zeroing
  - session-86 end-to-end: report + history show **Not available**, the exact
    incomplete message, coverage 2/8, two real criterion scores preserved, six
    unobserved criteria un-zeroed, and no progression/attempt awarded
- **Updated early-evaluation suite** + `test_sessions.py`: `18 passed`
- **Frontend:** `tsc --noEmit` clean (exit 0); evaluation node tests
  (`report-data`, `session-evaluation-flow`, `report-labels`): `18 passed`
- **ESLint:** 243 errors / 34 warnings — **all pre-existing** in frontend
  mock/store/service files untouched by this phase (my changes are backend
  Python, which ESLint does not cover). Not introduced by Phase 1 and out of
  scope under the "do not change unrelated code" constraint.
- **Production build (`next build`):** succeeded (exit 0) — all 14 routes
  compiled to a throwaway dist dir (the live dev server's `.next` was left
  untouched; the throwaway dir was removed after verification). Next 16 does not
  fail the build on the pre-existing ESLint debt.

## 6. Security regression

No authentication, authorization, session, CSRF, CSP, CORS, rate-limit,
prompt-injection, data-ownership, or audit-logging code was touched. The
server-side score-generation contract is unchanged (clients still cannot submit
scores; completion remains bodyless and server-owned). The admin route continues
to exclude transcripts and private client-consultation content.

## 7. Remaining genuine blockers / out of scope

- **7B evaluator activation** — deferred per the Phase 1 instruction. The
  unsloth NF4 base (5,547,254,622 bytes, 1319 tensors, compute_dtype float16) and
  the verified LoRA adapter are on disk; local benchmark + activation remain a
  separate, later step.
- **Pre-existing frontend ESLint debt** (243 errors) — untouched; a separate
  cleanup, not an evaluation-integrity concern.
- **Attended multimodal hardware** (mic/camera/MediaPipe) — unchanged by this
  phase; requires in-person testing as before.

Nothing was committed or pushed. No model was activated, retrained, or
downloaded during this phase.
