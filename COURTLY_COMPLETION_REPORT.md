# Courtly Completion Report — December 12, 2026

## Verdict

**Not submission-ready.** The active checkout starts in a real-mode browser, the Level 1 case loads, the six stage controls progress, and Judge, Opposing Counsel, and Witness responses appear. A live Level 1 run exposed severe factual and role quality defects, the Judge did not give a reasoned final judgment, and this run did not obtain a persisted evaluation or progress update. The core definition of done therefore remains unmet.

## Starting environment

- Worktree: `courtly-main-merged` on the existing branch. The worktree already contained extensive tracked and untracked changes before this task; none were reset, staged, committed, or discarded.
- Frontend: Next.js from this checkout at `http://127.0.0.1:3000`, real mode (`NEXT_PUBLIC_USE_MOCKS=false`) pointed to port 8001.
- Backend: port 8001 served `/api/v1/simulations/contract_breach_demo/case-file`, session, transcript, objections, and evidence routes successfully. Read-only inspection confirmed its database was `backend/courtly_demo.db` and contained the existing Courtly case and records.
- AI: the selected backend was configured for local Ollama `qwen2.5:3b` at `http://127.0.0.1:11434/v1` in the existing runtime configuration. Browser responses were produced; this session did not obtain provider-side inference telemetry. No paid service was used.
- A separate backend on port 8000 returned no simulation cases; port 8002 used a temporary test database. Neither was selected.
- I did not start or stop backend processes or alter environment files. Windows process inspection for executable/start-time details was denied in this environment, so those details could not be independently re-established in this run.

## Tasks and verified state

| Area | Result |
|---|---|
| Startup and frontend/backend connection | **Verified in browser.** Home and dashboard rendered. The dashboard's guest path showed one Level 1 case. Chrome Network showed `/api/v1/auth/me` and the `contract_breach_demo` case file returning 200 from port 8001. |
| Authentication and dashboard | **Partially verified.** The guest path reached the case briefing. Registration, password login, logout, token expiry, account isolation, and authenticated dashboard persistence were not retested. |
| Six-stage courtroom | **Progression verified; quality failed.** I submitted at preliminary submissions, opening, witness examination, cross-examination, and closing, then advanced to Stage 5. Responses and transcript entries appeared. The final Judge turn was only “Good morning… proceed with the judicial determination. Counsel, you may begin.” The UI nevertheless marked the hearing concluded. |
| AI participants | **Live output verified, reliability failed.** Elena answered from her stated observation. Marcus claimed to have reviewed transit schedules and dispatch logs although those sources were not in his supplied personal knowledge. Opposing Counsel repeated student submissions and asserted an “immediate notice” contractual term and a June 5 notice date, contradicting the case's agreed 48-hour notice. The Judge returned procedural greetings, not a judgment. |
| Evidence | **Presentation worked; admission label was unsupported.** Tendering EX-01 persisted a `presented_evidence` record. That schema contains `presented_at` but no admission/ruling field. The UI had shown “Admitted.” I changed the two evidence badges in `src/app/courtroom/page.tsx` to “Presented” / “Not presented”; the live browser then displayed “Presented.” No judicial admission ruling was recorded. |
| Evaluation and scoring | **Not verified; failed in this run.** The completed guest session had no `session_scores` rows. There was no saved report for this session. A read-only check found 14 transcript turns and one presented exhibit for the new session. |
| History and progress | **Not verified.** The new guest run did not produce evaluation or progress data. No dashboard refresh showing a new score was demonstrated. Existing records were inspected read-only; this run added a guest session and one presented-evidence record without changing existing scores. |
| Certificates | **Not verified in browser.** No new certificate or eligibility result was created. |
| Levels 2–5 | **Unavailable for gameplay.** The real backend exposed only the Level 1 case; additional seeded level records are not playable cases. |
| Workspace, admin, RAG, voice, responsive polish | **Not fully verified.** The UI advertises browser speech synthesis. This task did not validate speech recognition, admin authorization, durable workspace persistence, or legal corpus grounding. Do not claim an authoritative Pakistani-law corpus. |

## Live session record and integrity

The walkthrough created a new guest session (session ID 5) in `backend/courtly_demo.db`, with 14 turns and one EX-01 presentation. This was an expected write from the expressly requested student journey. Existing sessions and scores were not edited. The new session was marked `COMPLETED` by orchestration, but no score rows were persisted for it. A final judgment placeholder was recorded as a key moment, which is not a meaningful verdict.

The case-evidence table only records presentation. The UI label fix makes that visible state accurate without implying admission. The previously existing evaluation/score records remain in the database; I did not use this guest run to change any student progress.

## Files changed in this task

- `src/app/courtroom/page.tsx` — evidence status badges now say “Presented” and “Not presented,” reflecting the backend's actual presentation-only record.
- `COURTLY_COMPLETION_REPORT.md` — this report.
- `COURTLY_BROWSER_TEST_LOG.md` — detailed browser actions and results.

All other modified/untracked files in the worktree predated this task. No training data, benchmarks, QLoRA artifacts, production prompts, database files, or environment files were edited.

## Automated checks

- Focused frontend Node tests: **10 passed, 0 failed** (dashboard independent loading, real authentication/dashboard, and session evaluation UI/service tests).
- `npx tsc --noEmit`: **passed**, no diagnostics.
- `git diff --check`: **passed**; Git emitted only an existing LF-to-CRLF advisory for `backend/tests/__init__.py`.
- Backend pytest: **not run**. The shell's Python 3.12 environment has no FastAPI/SQLAlchemy/pytest. The temporary interpreter used by the existing backend process was not accessible to this task process.
- Production build: **not run**; the active Next dev server remained available for browser verification, and this task made only a text-label change.

## Critical blockers before submission

1. The active runtime Judge can mark a session complete after a procedural placeholder instead of a reasoned final judgment.
2. Opposing Counsel materially contradicts agreed facts and repeats student text; the witness can assert unprovided records and causation. These are live inference failures, not just unit-test concerns.
3. The browser journey did not persist an evaluation/report/progress update. The completion interaction did not reach a visible report. Chrome showed a `GET /api/v1/sessions/5/complete` response of 405 after an interaction; I could not establish whether that navigation was the intended UI request or a mis-targeted browser click. The database confirms no evaluation was saved.
4. No authenticated student end-to-end journey, evaluation retry, duplicate protection against the active Ollama process, or dashboard persistence after an evaluated run was demonstrated here.
5. Only Level 1 is playable. Levels 2–5 must remain described as unavailable for sessions. No certificate should be issued from fabricated progress.

## Remaining priorities

- **P0:** Use an accessible backend test environment, then fix and live-test final-judgment validation so orchestration cannot mark a placeholder as completed. Verify actual Ollama outputs against supplied facts and fail visibly when a role response is invalid or unsupported.
- **P0:** Re-run a complete real student session through evaluation, report retrieval, dashboard history/progress, and refresh. Confirm the completion request is a POST and that one request creates exactly one server-generated evaluation.
- **P1:** Exercise login/refresh/invalid-token behavior, certificate ineligible state, and certificate verification in the browser.
- **P1:** Verify objection adjudication and remaining evidence statuses. The current evidence UI now reports presentation only.
- **P2:** Additional playable levels, approved jurisdiction-specific legal corpus, robust speech-to-text, full admin workflows, camera/video, production hardening, and any QLoRA runtime change remain out of scope for this submission window.

## Honest submission-readiness assessment

Courtly is accessible and can demonstrate the Level 1 interface and sequential stage controls, but **it cannot yet honestly be demonstrated as a complete working student journey**: the actual live model produced unsupported assertions, the Judge did not decide the case, and the evaluation/report/progress portion did not persist in this browser run. Do not describe the full platform or all five levels as complete or human-approved.

## Follow-up after evaluator compatibility changes

A second browser click on **View Performance** made the exact bodyless `POST /api/v1/sessions/5/complete` to port 8001. It returned HTTP 502 with `Evaluator must return exactly the eight rubric scores.` The browser did not show a report. Read-only SQLite inspection confirmed session 5 is still `COMPLETED`, stage 5, with zero score rows; student 1's Level 1 progress remains `IN_PROGRESS`, best score 63.4, one attempt.

The source now names all eight criterion codes and uses OpenAI-compatible JSON-object mode for evaluation and its schema-repair request; Judge, Opposing Counsel, and Witness services also have source-level guards for placeholders, fact contradictions/submission echo, and unsupported knowledge/prior-testimony contradictions. Focused tests were added for these guards, JSON mode, and evaluation retry. These changes are not verified in the active server or a real Ollama session. Local end-to-end verification is blocked: the live process on 8001 still returns the old generic error, Python 3.12 has no `pytest`, and the shell cannot connect to Ollama. I did not restart the backend or run live inference. Reloading the backend from this checkout and exercising a real Ollama evaluation POST remain necessary to verify the patch and complete the report/progress checks.

## December 13 follow-up — factual guardrails and verification

This addendum supersedes only the earlier test-count and post-evaluation statements where newer evidence below exists; it does not change the recorded historical browser actions.

- The completed real guest session 6 was persisted and evaluated through the browser with local Ollama. Its report showed 60.1% / Not passed and eight criterion rows; the temporary SQLite backup was made through SQLite's backup API and passed integrity checking. Guest dashboard history/progress is not displayed as student history, so this does not verify an authenticated student dashboard journey.
- Session 5 remains completed with its original owner and transcript and zero score rows. Its original guest token is unavailable after the prior secret rotation, and no legitimate owner authentication or recovery path was found. It was not evaluated or reassigned. The existing 63.4 score remains associated with user ID 1, not session 5.
- The backend source now has a repeated-submission / agreed-notice / agreed-late-delivery guard for Opposing Counsel and a contextual check rejecting an unsupported court-cost order from the final Judge response. The final-stage Judge prompt explicitly distinguishes causation from established facts and bars unsupported relief.
- Direct inference-only smoke tests against the local `qwen2.5:3b` endpoint produced a procedural Judge placeholder and an Opposing Counsel echo on first attempts. The existing repair prompt produced a substantive Judge decision but also invented a costs order; the Counsel repair stopped echoing but contradicted the agreed late-delivery fact. The newly added deterministic guards catch the observed cost order and on-time contradiction. This validates guard logic against observed outputs, not that the active HTTP server has loaded the new code or that a full browser run now succeeds.
- Current process evidence: frontend PID 34880 serves port 3000; backend worker PID 21704 (parent PID 33624) serves 8001; Ollama PID 27572 serves 11434 and exposes `qwen2.5:3b`. `/health` returns 200. CIM command lines identify the Python/Uvicorn runtime, but the process working directory and imported module path were not independently established in this check. No process was restarted.
- The verified Python 3.12 environment ran the full backend suite after these changes: **359 passed, 1 skipped, 7 deprecation warnings**; the focused Judge/Counsel suite was **44 passed**. Tests use an isolated temporary SQLite database. `npx tsc --noEmit` completed without diagnostics. `git diff --check` passed with only the existing LF-to-CRLF advisory.
- Existing platform limitation: only Level 1 has a playable case. Levels 2–5 are unavailable. No Pakistani legal corpus, multilingual live-model acceptance, authenticated browser progress journey, certificate eligibility UI walkthrough, or post-change browser rerun was verified. No model training was run.

### Current completion status

**Still not ready to claim a complete, defect-free student journey.** The existing browser run demonstrated a real six-stage guest hearing and persisted evaluation/report, but exposed serious model output defects. Source safeguards now reject the specific output classes observed; the active 8001 server has not been proven to load these latest edits, and the required post-change browser/API run is still outstanding.

### Files changed in the December 13 factual-guardrail pass

- `backend/app/core/opposing_counsel/prompts.py` — detects exact student-submission echoes and explicit contradictions of agreed notice and late-delivery facts; tightens Counsel factual instructions.
- `backend/app/core/opposing_counsel/service.py` — performs one repair attempt and refuses to persist a repeated or fact-contradicting response.
- `backend/app/core/judge/prompts.py` — requires a reasoned stage-5 determination grounded in the admitted record and bars unsupported costs/relief.
- `backend/app/core/judge/service.py` — rejects procedural placeholders and unsupported cost orders before saving the final turn.
- `backend/tests/test_opposing_counsel.py`, `backend/tests/test_judge.py` — regression coverage for observed role, fact, and placeholder failures.

## Evidence-status correction

A source review found that Courtly persists only exhibit presentation (`presented_at`) and no judge-admission status. The shared context formatter previously labeled every presented exhibit `[ADMITTED]`, and the witness context called presented exhibits admitted. That was unsupported by persisted data. The formatter and Judge, Counsel, and Witness prompts now state that presentation is recorded but judicial admission is not. Witness context also states that an exhibit does not expand the witness's personal knowledge. This change does not add an admission workflow or database field.

Regression checks cover shared context, Opposing Counsel, and Witness labeling. The complete backend suite passed **360 tests, 1 skipped, 7 deprecation warnings** immediately before a final wording-only boundary clarification; the focused context/role suite is rerun against the final source separately.

### Final integrity and test check

- Read-only SQLite `integrity_check` returned `ok` for both `backend/courtly_demo.db` and the external SQLite backup at `C:\Users\Hajra Shahbaz\AppData\Local\CourtlyBackups\courtly_demo_after_guest_eval_20261213.db`. Both contain matching counts (6 users, 6 sessions, 24 score rows, 7 level-progress rows, 52 turns). Session 5 remains completed at stage 5 with no scores; session 6 remains completed at stage 5 with eight scores and user 6's Level 1 progress at 60.1 / 1 attempt.
- The final-source focused context/role regression run passed **81 tests**. The complete backend run immediately before the final context wording adjustment passed **360 tests, 1 skipped, 7 deprecation warnings**.
- No demo DB or backup contents were changed by the read-only checks or pytest run.
- The single skipped backend test is `tests/test_rag.py::test_local_e5_model_smoke`, which intentionally skips unless `COURTLY_LOCAL_E5_MODEL_PATH` points to an installed local E5 model; it is an optional local-embedding smoke test, not a session-flow test.

## December 13 post-change runtime and browser verification — incomplete

- Backend PID 26100 serves `127.0.0.1:8001`, launched from the active merged checkout's `backend` directory. Runtime imports resolved to that checkout's `backend/app/main.py`, `backend/app/core/opposing_counsel/prompts.py`, and `backend/app/core/opposing_counsel/service.py`. `/health` returned 200; `/api/v1/simulations` returned the existing `contract_breach_demo` case. The active configuration reports Ollama `qwen2.5:3b` at `http://127.0.0.1:11434/v1`; Ollama PID 27572 exposes that model. This is inference only.
- Frontend PID 34880 served port 3000 from the merged checkout. Browser-originated requests appeared in the 8001 Uvicorn log, establishing that the browser used this backend. Ports 8000 (PID 34692) and 8002 (PID 24588) were left untouched.
- A fresh guest session 11 started in the browser. The case briefing and guest session loaded. Stage 1/6 generated visible Counsel and Judge responses, and the Advance Stage action returned 200, reaching Stage 2/6. The opening submission was saved, but two `/orchestrate` calls returned 502 and no Counsel response was persisted. The hearing did not reach later stages, final evaluation, report retrieval, dashboard persistence, or certificate eligibility.
- A reload during session 8 returned to the case briefing; choosing Enter restored the same guest session and its saved learner turn. This verifies only that partial guest transcript restoration, not report or progress persistence after evaluation.
- An earlier test-only guest session 10 received a Counsel response claiming that the agreement included force-majeure provisions, which the provided case file does not contain. That response was produced before the case-specific prompt limitation and rejection guard were loaded; session 10 is not a valid completed demonstration. The current prompt states that clause text is not supplied, and a focused unit test verifies rejection of that claim. Session 11's generic 502 did not disclose which validation rule fired; no Counsel response was saved for its two failed attempts.
- Read-only SQLite inspection after the browser work returned `integrity_check=ok` (11 users, 11 sessions, 24 score rows, 77 turns). Original session 5 remains completed at stage 5 with zero score rows. The existing user 1 Level 1 progress remains `IN_PROGRESS`, best score 63.4, one attempt; session 6 still has its original eight scores. No existing student record, score, or progress row was changed. New test guest sessions 7–11 were created through the normal guest UI and remain in the database; they were not deleted or rewritten.
- External SQLite backups were made with SQLite's backup API and passed integrity checks. The latest backup, `C:\Users\Hajra Shahbaz\AppData\Local\CourtlyBackups\courtly_demo_pre_caseguard_reload_20261213_111506.db`, predates session 11 and contains 10 users, 10 sessions, 24 score rows, and 72 turns.
- Targeted regression tests for medium-length echo detection, late-delivery paraphrases, the unprovided force-majeure clause, and prompt placement passed (5 passed). The focused service test did not complete in this shell and was interrupted; it is not counted as passing. `git diff --check` produced no whitespace errors (Git emitted an existing LF-to-CRLF advisory and a cache permission warning).

### Current limitation

A full six-stage hearing and the scoring/report/dashboard/certificate portion remain unverified. Real Ollama output at Stage 2 still triggered the server guard twice, so the browser run is blocked before testimony. Do not claim the end-to-end student journey is complete.
