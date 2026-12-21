# Courtly Phase 1B — Critical Functionality and Evaluation Stabilisation

**Assessment date:** 2026-12-15  
**Status:** **INCOMPLETE** — real Ollama evaluation and early-ended report persistence were verified on an isolated transcript copy, but the real Judge still fails Stage 5 factual validation and the presentation browser workflow could not be verified.

## Executive summary

Phase 1B addressed two observed reliability failures: the Judge's Stage 5 disposition/factual checks and the evaluator's requirement that every rubric score be supported by a verbatim student quote. The evaluator now receives the exact saved Student Advocate turns in a dedicated prompt section, and the parser remains strict: evidence must be an exact excerpt from a saved student turn. No client-supplied or heuristic scores are accepted.

Actual local Ollama inference with `qwen2.5:3b` produced all eight rubric scores for an isolated copy of an existing Stage 5 transcript. The API persisted an `EARLY_COMPLETED` result and eight criterion rows, returned a retrievable report, and handled a repeated completion request idempotently. The recorded test score was 29.8/100, fail. It belongs only to this disposable test clone; it is not a student's production/demo result and is not human-reviewed.

The complete six-stage path is **not verified**. Real Stage 5 Judge outputs continued to assert unsupported transit conditions or causation. Those outputs were rejected and not persisted. The final-disposition validator was corrected to recognize an explicit denial of damages and injunctive relief, but that correction does not resolve the unsupported factual assertions. No invalid judgment or fabricated fallback was saved.

## Runtime and configuration evidence

- Frontend port 3000 responded HTTP 200; listener previously identified as PID 34880 (`node.exe`).
- Backend port 8001 responded HTTP 200 on `/health`, `/api/v1/health`, and `/openapi.json`; listener PID 39436 was reported as Python 3.14.
- The current configuration checker reported Ollama provider, model `qwen2.5:3b`, endpoint `http://127.0.0.1:11434/v1`, and the merged checkout's `backend/courtly_demo.db` as its configured database target. Secret values were not printed.
- Ollama responded and listed `qwen2.5:3b`; real inference calls were made through the service client and an isolated backend API.
- Windows process metadata restrictions prevented confirming PID 39436's command line, working directory, imported module path, or actual loaded environment. Therefore the port 8001 presentation process is **not proven** to be running the latest merged source or to have loaded the inspected `.env` values.
- Existing presentation processes were not restarted. No browser automation was available, so no live Chrome page, console, microphone, or end-to-end dashboard verification is claimed.

## Judge Stage 5 investigation

The saved test transcript was read from a disposable SQLite backup/clone, not from the demo database. It represented a Level 1 session at Stage 5 with 14 persisted turns, no Judge Stage 5 turn, and no existing evaluation rows. The source database and its student records were not modified.

Repeated actual Qwen Stage 5 generations included findings that the carrier breached environmental protections or that carrier conduct caused the sensor damage, although the supplied record did not establish those propositions. Some responses also failed to state a disposition. The validator rejected these generated responses for unsupported transit-environment findings, unsupported causation, and/or lack of a claim/relief disposition. They were not written to the transcript. One output explicitly denied the requested damages and injunctive relief; the code now recognizes that as a disposition rather than misclassifying it as no ruling. The remaining factual assertions still make the actual response invalid.

The Judge prompt now calls for a concise, stage-appropriate disposition without inventing causation or environmental compliance, avoids re-quoting the latest non-Judge turn when the transcript already contains it, and supplies detected violation categories to one bounded repair attempt. Stage 5 may restate neutral canonical sensor/moisture/quality-test facts, but the advocacy and factual-integrity checks remain active. The actual model still failed those checks in this run. No hardcoded successful response was substituted.

## Evaluator and early-completion verification

The first real evaluator output used ellipses and evidence attributed to Counsel rather than the student. The parser rejected it because rubric evidence was not an exact excerpt from a saved Student Advocate turn. The bounded repair also failed that requirement, and the API saved no score rows for that attempt.

The evaluator prompt was updated to provide a separate, clearly labeled block of saved Student Advocate turns and to require a complete exact quote from that block for every criterion. Parsing remains fail-closed. An actual Ollama prompt probe then produced eight acceptable exact student quotes. On an isolated clone of the transcript, the real API flow returned:

- `POST /api/v1/sessions/1/complete`: HTTP 200, `EARLY_COMPLETED`, score 29.8, `passed: false`, `completed_early: true`, `completed_stage: 5`.
- `GET /api/v1/sessions/1/report`: HTTP 200, with eight criterion rows and the early-completion fields.
- A repeated completion POST returned the saved result without duplicating score rows or invoking another evaluation.
- Database verification found exactly eight distinct criterion rows, 14 transcript turns unchanged, Stage 5 still recorded (no final Judge turn), and no level-progress attempt increment for the guest clone.

This proves the backend can evaluate an eligible early-ended transcript with real Ollama and persist/retrieve the report. It does not prove the running browser uses this code or that the live presentation account has the same result. The score is a test artifact, not an actual student's score.

The current report schema contains criterion scores and explanations, overall result, pass/fail, and early-completion metadata. It does not provide separate structured narrative fields for strengths, weaknesses, missed arguments, and action recommendations.

## Files changed for Phase 1B

The following files are part of the Phase 1B implementation work, including changes present in the checkout before this final verification continuation:

- `backend/app/core/evaluation.py` — strict transcript-grounded evidence parsing, timeout/fail-closed behavior, and bounded JSON/schema repair.
- `backend/app/core/judge/prompts.py` — Stage 5 disposition/factual instructions and validation refinements.
- `backend/app/core/judge/service.py` — one bounded Judge repair with specific validation feedback; invalid turns are not persisted.
- `backend/app/core/llm/mock_client.py` — grounded Stage 5 development/test response.
- `backend/tests/test_evaluation_retry.py` — evaluator evidence and repair regressions.
- `backend/tests/test_judge.py` — Stage 5 disposition, factual-integrity, repetition, and persistence regressions.
- `backend/tests/test_early_session_evaluation.py`, `backend/tests/test_session_evaluation_flow.py`, `backend/tests/scoring_helpers.py` — early evaluation and idempotency/integrity coverage.
- `backend/scripts/check_courtly_dev_config.py` — non-secret configuration/model checks.
- `backend/scripts/start_courtly_dev.ps1` — safe development startup checks; refuses an occupied port rather than terminating its owner.
- `src/services/http/courtroom.ts` — explicit report retrieval/error handling.
- `src/app/courtroom/page.tsx` — evaluation loading/error/retry behavior without fabricated results.
- `src/app/performance/page.tsx` — persisted report loading with a neutral failure state.
- `src/services/http/__tests__/session-evaluation-flow.test.mjs` — frontend evaluation/report error regressions.
- `COURTLY_PHASE_1B_IMPLEMENTATION_REPORT.md` — this report.

Other modified and untracked project files predate or are outside this Phase 1B scope and were preserved. No dataset, QLoRA adapter, benchmark, Courtly demo database, student account, or presentation process was modified by this verification. Temporary SQLite clones and test outputs were kept outside the repository.

## Automated verification

| Check | Result |
| --- | --- |
| Backend full suite, existing Python 3.14.7 environment, unique external pytest temp directory | **465 passed, 1 skipped, 8 warnings** in 113.13 seconds |
| First full-suite attempt using pytest's default temp root | **421 passed, 1 skipped, 44 setup errors** because Windows denied access to `%TEMP%\pytest-of-Hajra Shahbaz`; rerun with a new isolated `--basetemp` passed |
| Frontend Node tests | **36 passed, 0 failed** |
| `npx.cmd tsc --noEmit --incremental false` | **Passed** |
| Ruff `check backend` | **Passed** |
| `git diff --check` | **Passed**; Git printed existing LF-to-CRLF working-copy notices only |
| Ruff formatter check | **Not clean** for four extensively modified files (`judge/prompts.py`, `judge/service.py`, `llm/mock_client.py`, and `tests/test_judge.py`). No formatter was applied because it would introduce broad formatting-only changes. |
| Production frontend build / browser automation | **Not run / unavailable**; the active frontend was left untouched and the browser automation host was unavailable |

Tests were run with the existing sibling environment at `courtly-main/backend/.venv` and with bytecode/cache writes disabled where applicable. No packages were installed.

## Remaining blockers and readiness

1. **Stage 5 Judge factual reliability remains a blocker.** Real Qwen still generated unsupported causal or environmental findings, so the Judge correctly returned a retryable validation failure. A complete six-stage hearing cannot be claimed.
2. **The presentation runtime source identity is unknown.** Health checks pass, but Windows restrictions prevented proving what PID 39436 imported. Do not assume the presentation process has these changes loaded.
3. **No browser walkthrough was completed.** Report display, dashboard progress/history after refresh, microphone transcription, speaker animation, and certificate eligibility are not browser-verified in this work.
4. **Evaluation report narrative completeness is limited.** The persisted schema has rubric explanations but not separate structured strengths, weaknesses, missed arguments, or recommendations.

**Readiness verdict:** The isolated backend can perform real early evaluation and persist an idempotent report. Courtly is **not yet verified ready** for an end-to-end six-stage student demonstration because Stage 5 Judge generation still fails real-model factual validation and the active presentation runtime/browser flow remain unverified.
