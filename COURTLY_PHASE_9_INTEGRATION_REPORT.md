# Courtly — Phase 9: 7B Deployment & Multimodal Integration Report

**Date:** 2026-12-24
**Branch:** `courtly-final-presentation`
**Preserved security checkpoint:** `f5cc5e5834e605f1988977762e05d6a421991c8b` (intact; not modified)
**Status of work:** implemented and tested; **7B evaluator NOT activated** (default `EVALUATOR_MODE=legacy`); **nothing committed or pushed**.

This phase added a reversible, inert-by-default integration layer for the dedicated
fine-tuned 7B evaluator, audited the multimodal pipeline against its actual
implementation, and verified deployment options — without changing production
behaviour, the eight advocacy criteria, or their weights.

---

## Task 1 — Verified artifacts preserved

All recovered artifacts are preserved untouched. Checksums were **recorded, not re-derived destructively**.

| Item | Value |
|---|---|
| Original archive | `C:\Users\Hajra Shahbaz\Downloads\courtly_7b_results.zip` — **597,271,792 bytes** (unchanged) |
| Original sidecar | `courtly_7b_results.sha256` → `37cce95a788e786b2be2c6d3797762c686d41d112b63b8a1195f2e7036dbcf5a` (preserved verbatim) |
| Newly recomputed archive SHA-256 | `4ee39d11324391038976f04f0400a212c1b16d433c7e25d3fe1dd5ffd87ce230` |
| Internal manifest | **37/37 files intact** (0 mismatch, 0 missing) |
| New record file (separate, non-destructive) | `data/training/courtly_7b_verified/CHECKSUMS_PHASE9.txt` |

**Outer-checksum mismatch — NOT conclusively explained.** The byte count matches the
reported size exactly while the outer SHA-256 differs and the internal manifest is
fully intact. A re-zip (different compression/metadata, identical payload) is the
*leading hypothesis*, but this is **not proven**; it could also indicate a different
archive build step. Recorded as an open item. The 3B and 7B adapters and their
research records are all preserved; nothing was deleted or consolidated.

---

## Task 2 — Deployment feasibility (remote-GPU prioritised, free only)

The user has Kaggle GPU access and an RTX 2050 (4 GB VRAM). The 7B NF4 evaluation
peak was **7.85 GiB** (from `comparison.json`), so the model does **not** fit 4 GB
in NF4. Findings, prioritising free resources and a reliable live demo:

| Option | Fit / endpoint | Session & limits | Demo reliability | Verdict |
|---|---|---|---|---|
| **Local GGUF Q4_K_M via Ollama** (partial GPU offload + CPU) | Fits with layer offload; plugs into existing `ollama` provider behind `LLM_EVALUATOR_*` | No session limit; always available offline | **Highest** (no network, no queue) | **Recommended for the live demo** |
| **Kaggle notebook (batch)** | 2×T4 / P100 free | ~30 GPU-h/week; ≤9–12 h/session; **no stable inbound HTTP** | Low as a *live endpoint* | **Use for batch acceptance testing, not serving** |
| **HF Spaces / Inference Endpoint (API-key)** | Real HTTPS endpoint behind a key | Free GPU is queued/limited | Medium (cold starts, queue) | Optional remote fallback; needs its own key |

**Key constraint honoured:** a Kaggle/Colab notebook cannot expose a stable
authenticated inbound HTTP endpoint without a third-party tunnel, which would mean
bypassing platform intent and risks an unauthenticated endpoint — **explicitly out
of scope and not recommended**. The credential-isolation fix (Phase 8F/8S) already
enforces that any separate evaluator endpoint must carry its own
`LLM_EVALUATOR_API_KEY` and never inherits the shared provider key.

**Recommended deployment path:** convert the adapter → merged FP16 → **GGUF
Q4_K_M**, register it as an Ollama model, and point `LLM_EVALUATOR_PROVIDER=ollama`
/ `LLM_EVALUATOR_BASE_URL` / `LLM_EVALUATOR_API_KEY` at it, with
`EVALUATOR_MODE=criterion_7b`. Use **Kaggle for batch acceptance runs** (Task 6),
exporting results as a dataset. GGUF + CPU/partial-GPU offload is the documented
fallback and, for a fixed demonstration slot, actually the most reliable primary.

---

## Task 3 — Evaluator integration contract (implemented + tested)

### The two contracts are genuinely not interchangeable

| | Existing hybrid (`EVALUATOR_MODE=hybrid`) | Fine-tuned 7B pilot |
|---|---|---|
| Granularity | **Behaviour-level** — 5 behaviours/criterion (40 total) | **Criterion-level** — 1 classification/criterion (8 total) |
| Label vocabulary | demonstrated / partially_demonstrated / deficient / not_demonstrated / not_observable / insufficient_evidence | demonstrated_correctly / partially_demonstrated / demonstrated_incorrectly / not_observed |
| Scoring | Python rubric over behaviour credit → 1–100 | (no score emitted) |
| Evidence refs | `evidence_ids` (saved sentences) + `fact_ids` (AF/DF) | `student_turn_refs` (S) + `document_refs` (D) + `case_fact_refs` (F) |
| Criterion code | `empathy_self_control` | `empathy_and_self_control` |

Feeding 7B output into `score_criterion_behaviours` would be wrong. Instead, a
**dedicated adapter** was added.

### What was implemented

**New module** [`backend/app/core/criterion_evaluation.py`](backend/app/core/criterion_evaluation.py):

- Prompts the evaluator **per criterion** under the exact trained contract, through the
  isolated `agent="evaluator"` client (so credential isolation and a separate endpoint apply).
- **Strict structured-output validation** (`validate_classification`): exact key set,
  enum label, non-empty bounded rationale.
- **Evidence-identifier grounding**: cited `S`/`D`/`F` refs must be offered identifiers
  (mirrors the pilot's `submitted_reference_validity`); unknown/duplicate refs are
  rejected. `not_observed` must cite nothing; a positive/negative judgement must cite ≥1 student ref.
- **Deterministic, server-owned classification → score mapping** (the model emits **no**
  numbers — Python owns all scoring, as in hybrid):
  `demonstrated_correctly → 90`, `partially_demonstrated → 55`,
  `demonstrated_incorrectly → 15`, `not_observed → no score (abstains)`.
  These are **provisional category anchors**, documented as such, to be calibrated in Task 6.
- **Criterion-code translation** `empathy_and_self_control ↔ empathy_self_control`, so the
  model sees its trained code but results carry the canonical system code.
- **Honest partial handling**: one bounded retry; persistent failure → `not_assessed`
  with **no score** (never a zero); `not_observed` abstains cleanly.
- **Explicit provenance** on every row (`assessment_method=criterion_classification_7b`,
  `rubric_version=criterion-7b-1.0`, model label, `score_owner=deterministic_server_mapping`).
- Emits rows in the **exact pipeline shape** already persisted (`criterion_code`,
  `assessment_status`, `score`, `explanation`, `feedback`, `evidence_quote`,
  `assessment_method`, `rubric_version`, `behaviour_breakdown`).

**Wiring (inert):** `EVALUATOR_MODE` literal extended to add `"criterion_7b"`
([config.py](backend/app/core/config.py)); dispatch branch added in
[evaluation.py](backend/app/core/evaluation.py). **Default remains `legacy`** — verified
at runtime (`EVALUATOR_MODE default = legacy`, all `LLM_EVALUATOR_*` = `None`). The
eight criteria and `CRITERION_WEIGHTS` are unchanged. Judge, Opposing Counsel, Witness,
and AI Client are untouched and keep their existing 3B model.

### Tests — [`backend/tests/test_criterion_evaluation.py`](backend/tests/test_criterion_evaluation.py), 22 passing

Contract validation (valid/malformed/extra keys/bad label/unknown ref/duplicate ref/
abstention rules/blank rationale), deterministic mapping, full 8-criterion `evaluate()`,
criterion-code canonicalisation, bounded-retry recovery, two-failure → `not_assessed`
(no zero), `LLMError` handling, preservation of prior assessments, and a **replay of all
40 recovered real 7B generations** (`adapter_nf4_raw.jsonl`) — every one satisfies the
integration contract. End-to-end demonstration over the real classifications produced a
weighted overall of **85.8** using the unchanged official weights.

---

## Task 4 — Multimodal functionality (audited against actual implementation)

Audited the real code, not keyword matches. **All required capabilities are genuinely
implemented, computed, persisted, and surfaced to the final report**, with correct
unavailable-marking and no forbidden inference.

| Capability | Implementation (verified) | Unavailable handling |
|---|---|---|
| Facial landmark tracking | MediaPipe FaceLandmarker; anchors 1/234/454 geometry | `faceGeometryAvailable=null` when quality low |
| Observable facial movement | `jawOpen` blendshape → descriptive mouth movement | `null` when no blendshape |
| Head orientation / approx. gaze | yaw proxy (nose vs face-width) → left/forward/right | `null` when no face geometry; "not eye contact" stated |
| Body posture & movement | pose 11/12/13/14/23/24 → shoulder align, torso lean, upright, stability | `null` per metric when keypoints absent |
| Hand gestures | HandLandmarker wrists/centres → movement counts | `handVisible=null` when hand tracking off |
| Speaking pace | WPM from recognized words / active duration | `null` unless `reliableSpeech` |
| Pauses & fillers | RMS voicing + ≥500 ms pause detection; filler/repeat counts | `null` unless `reliableAudio`/`reliableSpeech` |
| Fluency / verbal delivery | articulation rate, speech-to-silence, input quality | `null` unless reliable |

- **Genuinely generated:** `derivePresentationObservation` / `buildVocalDeliverySummary`
  compute real geometry and audio statistics with reliability gates
  (`MIN_REPORT_SAMPLES`, `reliableAudio`, etc.).
- **Persisted:** per-session **client-side localStorage**
  (`courtly.presentation.analysis.v2:*`, `courtly.delivery.analysis.v1:*`).
- **Available to the report:** `PresentationReportSection` in
  [performance/page.tsx](src/app/performance/page.tsx) renders every metric above.
- **Separation enforced (stated twice in UI):** "separate from legal advocacy scores
  and do not affect passing, progression, certificates, access, or subscriptions" and
  "No delivery value affects legal evaluator marks."
- **Forbidden inferences refused (in UI copy):** "no emotion, confidence, honesty,
  attention, ability, or personality is inferred."
- **Privacy:** aggregate counts/durations only — "not video, frames, landmarks, or raw
  microphone recordings."

**No missing functionality was found to implement.** The one honest limitation:
delivery/visual metrics persist **client-side only** (not in the backend DB), so they
are tied to the browser/session and are **not** part of the server-authoritative
evaluation record. This is a deliberate, defensible design that reinforces separation
from legal scoring; it is documented here rather than "fixed", because adding backend
persistence would be an out-of-scope architecture change (new tables/endpoints/security
surface) that the task constraints forbid without approval.

---

## Task 5 — Final evaluation report completeness

| Required element | Present? | Source |
|---|---|---|
| All eight legal advocacy criteria | ✅ | 8-criterion radar + list (backend `skillScores`) |
| Criterion scores + explanations | ✅ | per-criterion score + explanation rows |
| Supporting transcript/evidence references | ✅ | `evidence_quote` per criterion |
| Observable facial & body movement feedback | ✅ | Presentation section (Visual analysis) |
| Verbal delivery feedback | ✅ | Presentation section (Vocal analysis) |
| Strengths | ✅ | `buildAssessmentFeedback` |
| Areas for improvement | ✅ | `buildAssessmentFeedback` + measurement-linked coaching |
| Practical recommendations | ✅ | suggestions / coaching list |
| Assessment limitations | ✅ | explicit caveats in both sections |
| Legal vs delivery separation | ✅ | separate sections; UI states non-impact twice |

`not_assessed` criteria remain **visible gaps** ("Missing assessments remain gaps and
are listed as unavailable") with a retry path — never silently zeroed.

---

## Task 6 — Model acceptance testing

### Verified from recovered artifacts (`comparison.json`, deterministic, `repeat_n=8`, `exact_repeat_agreement=1.0`)

| Metric | Base 7B (NF4) | Fine-tuned 7B (NF4) |
|---|---|---|
| Classification accuracy | 0.78125 | **0.9375** |
| Macro-F1 | 0.7920 | **0.9374** |
| Schema / contract compliance | 1.0 / 0.906 | **1.0 / 1.0** |
| Reference precision / recall / F1 | 0.729 / 0.729 / 0.729 | **1.0 / 0.712 / 0.832** |
| Exact-grounded records | 0.25 | **0.469** |
| `not_observed` correct & empty (abstention) | 0.625 | **1.0** |
| Mean latency / item | 5.07 s | **4.20 s** |
| Eval peak VRAM | 5.53 GiB | 7.85 GiB |

### Remaining weaknesses (honest)

- **Evidence recall 0.712** and **exact-grounding 0.469** — the model still misses or
  loosely grounds some citations even at 100% identifier validity. Identifier validity
  is **not** semantic support (the artifact's own caution).
- **`unshakable_credibility`** per-criterion correct **dropped 4→3** after fine-tuning —
  the single regression; worth targeted data.
- `commercial_acumen` stayed at 3/4.

### Done this session vs blocked

- **Done offline:** validated that **all 40 real recovered 7B generations** satisfy the
  new integration contract, and demonstrated the full map→weight→overall chain on them.
- **Blocked (needs the live model):** acceptance testing over **complete courtroom
  transcripts** (not the 32-item synthetic pilot) requires a deployed 7B endpoint, which
  this phase does not activate. **No production-level accuracy is claimed** — the 93.75%
  is a small single-author synthetic pilot signal only.

---

## Task 7 — Working application preserved

- Security checkpoint `f5cc5e5` **intact**; no change to authentication, RBAC, IDOR
  (403/404), input validation (400), security headers, rate limiting, or secrets handling.
- Backend changes are **additive and inert by default**; no agent but the evaluator is
  affected, and only when `EVALUATOR_MODE=criterion_7b` is explicitly set.
- The 7B evaluator is **not activated** and must not be until acceptance tests pass
  against a real endpoint.

### Verification results

| Check | Result |
|---|---|
| New integration tests | **22 passed** |
| Backend full suite | **802 passed, 1 skipped** (780 prior + 22 new; zero regressions) |
| Frontend delivery/presentation node tests | **29 passed** |
| TypeScript (`tsc --noEmit`) | **0 errors** |
| Default evaluator mode | **`legacy`** (inert) |
| Frontend/TS source changed | **none** (so build/lint unchanged; not re-run) |

---

## Exact files changed this phase

| File | Change |
|---|---|
| `backend/app/core/criterion_evaluation.py` | **new** — 7B criterion-classification integration layer |
| `backend/tests/test_criterion_evaluation.py` | **new** — 22 tests incl. real-output replay |
| `backend/app/core/config.py` | `EVALUATOR_MODE` literal + `"criterion_7b"` (default still `legacy`) |
| `backend/app/core/evaluation.py` | dispatch branch for `criterion_7b` |
| `data/training/courtly_7b_verified/CHECKSUMS_PHASE9.txt` | **new** — recorded checksums (gitignored dir) |
| `COURTLY_PHASE_9_INTEGRATION_REPORT.md` | this report |

No application behaviour, database, security, or frontend code was changed.

---

## Remaining blockers & exact next steps

1. **Resolve the archive checksum mismatch** — regenerate the `.sha256` sidecar from the
   current bytes (payload is proven intact via the internal manifest), or locate the
   original packaging step. *Open, not conclusively explained.*
2. **Deploy the 7B as GGUF Q4_K_M via Ollama** (local, partial GPU offload) and point
   `LLM_EVALUATOR_PROVIDER=ollama` / `LLM_EVALUATOR_BASE_URL` / `LLM_EVALUATOR_API_KEY`
   at it; set `EVALUATOR_MODE=criterion_7b`.
3. **Run acceptance testing over full transcripts** on Kaggle (batch), exporting results
   as a dataset — measure accuracy, grounding, abstention, consistency, latency.
4. **Calibrate** the provisional classification→score anchors against real graded
   hearings before trusting the mode for marking.
5. **Target the residual weaknesses** — evidence recall, exact-grounding, and the
   `unshakable_credibility` regression — with additional reviewed data.
6. Only then enable `criterion_7b` in a non-production profile, re-run the full suites,
   and seek approval to commit/push.
