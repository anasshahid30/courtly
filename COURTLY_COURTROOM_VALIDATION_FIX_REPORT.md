# Courtly — Courtroom Response-Validation 502 Fix

**Date:** 2026-12-27
**Branch:** `courtly-final-presentation`
**Reported symptom:** Recurring HTTP 502 — *"The Judge response did not pass validation (reopens opening submissions after the preliminary hearing has already started)."* Student submission saved as turn 388; the hearing could not progress.

---

## 1. Exact root cause

The affected hearing is **session 88** (`courtly_demo.db`): Stage 0 (preliminary), `IN_PROGRESS`, with two near-identical prior Judge directions on the record ("The Court invites Claimant Counsel to proceed…") and **Opposing Counsel as the latest speaker**.

The Judge pipeline in [`backend/app/core/judge/service.py`](backend/app/core/judge/service.py) does:
1. Generate → validate with `judge_response_violations`.
2. On violation, **one bounded repair** with a violation-specific corrective instruction.
3. On a *second* failure, a **deterministic recovery** substitutes a safe, server-authored neutral direction — **but only when the violation was a repeat** (`repeated_response`). Otherwise it raised a 502.

At Stage 0 with prior Judge turns, the fine-tuned 3B kept emitting "opening submissions" language, which the validator correctly rejects as `reopens opening submissions after the preliminary hearing has already started` ([`prompts.py:644`](backend/app/core/judge/prompts.py#L644)). That violation is **not** a repeat, so the deterministic recovery was skipped and every retry fell straight through to:

```
raise HTTPException(502, "The Judge response did not pass validation (...). No turn was saved; retry the courtroom action.")
```

Because the model deterministically reproduced the same lapse on each retry, the hearing was **bricked** — the student's turns were saved (turns persist independently), but no Judge turn could ever be produced.

**It was not a validator bug and not a data-corruption bug.** The validators were correct; the gap was that the *recovery net* didn't cover this (non-repeat) stage-awareness violation class.

---

## 2. The fix (minimal, validators preserved)

[`backend/app/core/judge/service.py`](backend/app/core/judge/service.py) — broadened the deterministic-recovery trigger so it also fires for the **Stage 0/1 floor-control lapses** a neutral direction legitimately resolves:

- `reopens opening submissions after the preliminary hearing has already started`
- `directs the next submission to …Counsel …; the learner speaks next`
- `recommends Opposing Counsel instead of the learner …`

Guards that keep validation strict:
- Only when **no objection is pending** (an objection needs a real ruling, not floor-control).
- **Never for Stage 5** (the final judgment must be a reasoned decision).
- The recovery text is **re-validated** through `judge_response_violations`; if it still fails, the recoverable 502 is returned (state preserved, retry action given).
- **Deliberately NOT auto-recovered** (they keep their strict 502/retry contract): future-stage narration, witness-examination announcements, and the first-turn "parties already submitted" hallucination.

No validator was removed or weakened. The invalid model output is never persisted; a correct, in-stage, server-authored neutral direction is persisted instead, tagged `generation_source="deterministic_recovery"`.

**Requirements 1–3** (stage/history awareness, no restarting opening, contextual response) were already implemented in [`prompts.py`](backend/app/core/judge/prompts.py) (stage-control block, prior-directions block, latest-turn block, "continuing preliminary hearing" block). The real defect was the recovery gap, now closed.

---

## 3. Equivalent failures across the other participants (req 8)

| Participant | Behaviour on persistent validation failure | Verdict |
|---|---|---|
| **Judge** | was a hard 502 for non-repeat stage-awareness lapses | **FIXED** — graceful recovery added |
| **Opposing Counsel** | already builds a grounded deterministic recovery, re-validates, else recoverable 502 ("your student submission remains saved and can be retried") | OK, no change |
| **Witness** | bounded repair, then recoverable 502 ("no answer was saved. Please retry") — fabricating canned testimony would be wrong | OK, no change (correct by design) |
| **AI Client** | no AI-content validation 502; only a recoverable 409 on idempotency | OK, no change |

No turn or submission is ever duplicated: all four persist atomically only after validation succeeds, and the judge recovery re-checks against prior turns before saving (req 6).

---

## 4. Transcript layout (req 9)

[`src/app/courtroom/page.tsx`](src/app/courtroom/page.tsx) already had **independent scrolling** (`.court-transcript-list { overflow:auto; overscroll-behavior:contain }`) and **auto-scroll to the latest entry** (effect at lines 355–358 scrolling to `scrollHeight` on each transcript change). The missing piece was **adequate height**: the transcript (`flex:1 1 0`) only received leftover space in a fixed-height, non-scrolling column, and the courtroom scene was capped at a large `43vh`, starving it to ~2 visible rows.

Fix in [`src/app/globals.css`](src/app/globals.css): reduced `.court-scene-wrap` `max-height` **43vh → 36vh** (and the ≤1200px breakpoint **38vh → 32vh**). The scene stays prominent; the transcript now gets materially more height while the layout still fits the screen and the input dock stays visible.

---

## 5. Actual test results

- **Unit (mock LLM):** `tests/test_judge.py` — **71 passed**, including a new regression test `test_judge_recovers_when_model_keeps_reopening_opening_submissions` that reproduces session 88's state and asserts graceful recovery (one Judge turn persisted, `next_recommended_speaker=learner`, no 502, no duplicate).
- **Full backend suite:** **826 passed, 1 skipped** (7 pre-existing deprecation warnings), ~6m12s — no regressions from the judge change.
- **Genuine multi-turn, real fine-tuned 3B, all six stages** (live backend, fresh disposable session 89): judge/opposing-counsel/witness responses across Stages 0→5 — **all validated, zero 502s (stages 0–4), zero duplicates**, 10 AI turns, coherent contextual transcript; Stage 5 produced a real reasoned determination. (`multistage_3b_driver.py`, RESULT: PASS.)
- **Recovery of the actual affected hearing (req 11):** ran the fixed `JudgeService.respond` on **session 88** with the real 3B — recovered cleanly (6→7 turns, exactly one Judge turn appended, `generation_source=deterministic_recovery`, floor returned to the Student Advocate). **Transcript preserved; nothing deleted; case not restarted.**

---

## 6. Files changed

- `backend/app/core/judge/service.py` — broadened deterministic recovery to the Stage 0/1 floor-control violation family (guards: no pending objection, never Stage 5, recovery re-validated).
- `backend/tests/test_judge.py` — new regression test for the reopening-recovery path.
- `src/app/globals.css` — `.court-scene-wrap` max-height reduced (desktop + ≤1200px) to give the transcript adequate height.

No model was modified or retrained; the 7B evaluator and its deployment were untouched; no presentation files were changed; nothing was committed or pushed.
