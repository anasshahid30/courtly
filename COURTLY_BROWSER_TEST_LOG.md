# Courtly Browser Test Log — December 12, 2026

## Environment

- Browser: Chrome, real UI at `http://127.0.0.1:3000/` (active merged checkout).
- API base observed in Chrome Network: `http://127.0.0.1:8001`.
- Mode: real backend; no mock data path intentionally enabled.
- Case: `contract_breach_demo` (Nova Systems v. Solis Logistics).
- Local provider configuration selected for backend: Ollama `qwen2.5:3b`; no direct Ollama telemetry was captured in DevTools.
- Browser was resized/emulated during DevTools inspection; no mobile acceptance test was performed.

## User journey results

| Step | Action | Expected | Actual |
|---|---|---|---|
| 1 | Open Courtly | Landing page loads | **Passed.** Home page rendered in Chrome. |
| 2 | Choose “Try Courtly” / guest | Real dashboard and available case | **Passed with limitation.** Dashboard showed one Level 1 case. Guest path opened the case briefing. Login/registration were not tested. |
| 3 | Load case briefing | Actual Level 1 dossier | **Passed.** The Nova/Solis dispute facts, parties, witnesses, and exhibits rendered. Network request to `/api/v1/simulations/contract_breach_demo/case-file` returned 200. |
| 4 | Enter courtroom | Session starts at preliminary submissions | **Passed.** Stage 1 of 6 rendered and accepted a submission. |
| 5 | Preliminary submission | Judge/Opposing Counsel respond in role | **Failed quality.** Both roles responded, but Opposing Counsel mostly echoed the student and the Judge gave a generic greeting/direction. |
| 6 | Advance to opening and submit | Stage 2/6 and responsive advocacy | **Stage control passed; response quality failed.** Opposing Counsel repeated the student opening, then asserted an immediate-notice term and June 5 notice despite the agreed 48-hour notice. |
| 7 | Advance to direct examination; ask Elena | Witness answers within supplied personal knowledge | **Partially passed.** Elena said she observed moisture on the seals and did not see other details. |
| 8 | Advance to cross-examination; ask Marcus | Witness respects personal-knowledge limits | **Failed.** Marcus claimed personal review of transit schedule and dispatch logs not supplied in his background, and asserted weather caused the delay without a cited record. |
| 9 | Tender EX-01 | Exhibit presentation status is recorded accurately | **Presentation passed; UI label defect found and fixed.** The API-backed state recorded a presentation. The old UI said “Admitted” without any ruling field. After the label-only fix and hot refresh, Chrome displayed “Presented.” |
| 10 | Advance to closing and submit | Opposing closing responds to record | **Stage control passed; response quality failed.** Opposing Counsel again echoed the submission and repeated the unsupported notice claim. |
| 11 | Advance to Stage 5 | Judge gives final, reasoned judgment | **Failed.** Judge recorded only “Good morning… proceed with the judicial determination. Counsel, you may begin.” The UI nonetheless showed “Proceeding Concluded.” |
| 12 | Request evaluation/report | Server saves evaluation and opens report | **Failed/not demonstrated.** A read-only database check found no score rows or report for this session. The browser did not reach a report. A Chrome tab showed `GET /api/v1/sessions/5/complete` → `405 Method Not Allowed` after an interaction; the exact origin of that GET could not be established. |
| 13 | Return to dashboard/refresh and verify progress | New score/history/progress persist | **Not passed.** No evaluation was persisted, so no new progress could be displayed. |
| 14 | Check Levels 2–5 and certificate state | Unavailable levels and ineligibility shown honestly | **Not tested in this walkthrough.** Backend inspection established only Level 1 has a playable case; no certificate was created. |

## Network and console observations

From the real-mode page reload, Chrome Network showed successful 200 responses from port 8001 for:

- `/api/v1/auth/me`
- `/api/v1/simulations/contract_breach_demo/case-file`
- `/api/v1/sessions/5/turns`
- `/api/v1/sessions/5/objections`
- `/api/v1/sessions/5`
- `/api/v1/sessions/5/evidence`

The Network panel showed 43 total requests (8 visible under its active filter). DevTools indicated one console error, but the error details were not captured; this remains unresolved. The panel did not show a successful evaluation request in the inspected reload. The observed GET to `/sessions/5/complete` returned 405 and is not evidence of a successful scoring POST.

## Persistence observations

- Read-only SQLite inspection found new guest session ID 5, status `COMPLETED`, current stage 5, 14 turns, and one EX-01 presentation record.
- No `session_scores` rows existed for session 5; no evaluation or report for it was saved.
- No progress update from this session was found. Existing database rows were not edited by direct SQL.
- The walkthrough did write the new guest session and presented-exhibit record through normal application actions; these are not a successful completion result.

## Not tested

- Student registration, login, logout, refresh with valid/invalid tokens, or user isolation.
- Successful AI final judgment, report retrieval, evaluation retry, duplicate completion, and post-evaluation dashboard refresh.
- Objection submission/ruling, certificate eligibility/verification, admin authorization, workspace persistence, speech recognition, or mobile behavior.
- Backend pytest or production build. Frontend tests and TypeScript were run separately and are recorded in `COURTLY_COMPLETION_REPORT.md`.

## Follow-up: completion endpoint retry and evaluator compatibility change

- Retried the visible **View Performance** action in Chrome against the existing completed session 5. The browser issued `POST http://127.0.0.1:8001/api/v1/sessions/5/complete` with no request body. It again failed with HTTP 502 and response `{detail: "Evaluator must return exactly the eight rubric scores."}`. This is a real failed POST; the earlier `GET .../complete` 405 remains unrelated and is not evidence of the scoring failure.
- The button returned to an enabled state. Chrome did not navigate to a report, and the session remains without persisted score rows. Read-only SQLite inspection after retry found session 5 still `COMPLETED` at stage 5 and zero `session_scores` rows. The existing student 1 Level 1 progress remains `IN_PROGRESS`, best score 63.4, one attempt.
- The current checkout's evaluator parser has stricter diagnostics and a one-time schema repair prompt, but the live server returned its older generic error text. Port 8001 is therefore not serving the edited evaluator implementation; whether this is an older in-memory process or another checkout could not be established because process inspection and local socket access are blocked in this shell. I did not restart or replace the running server.
- The source fix now requests JSON-object response mode through the existing OpenAI-compatible Ollama client for both initial and repair evaluation calls and explicitly lists the eight required rubric codes. This has **not** been exercised against local Ollama: the host shell cannot connect to `127.0.0.1:11434`, the Python environment lacks `pytest`, and port 8001 is serving stale code.
- Source-level safeguards were also added for substantive final judgments, independent/fact-consistent opposing-counsel submissions, and witness knowledge/prior-testimony boundaries. They have not been verified in the active server or a real Ollama session.
- Evaluation, report retrieval, and progress persistence remain **unverified and blocked in the live browser**. Do not claim a completed student journey.

## December 13 inference-only checks

Using the updated prompt builders with the already-running local `qwen2.5:3b` endpoint and no database writes:

- Judge first answer: procedural final-stage placeholder; the application validator rejected it.
- Judge repair answer: produced a reasoned disposition but added an unsupported order assigning proceeding costs. The updated contextual final-judgment validator rejects that relief when costs are absent from the supplied record.
- Opposing Counsel first answer: copied the student's current sentence verbatim; the updated response guard flags it.
- Opposing Counsel repair answer: stopped copying but said delivery was on time despite the agreed late-delivery fact; the updated response guard flags this contradiction.

These were direct inference/prompt checks, not browser/API flow tests. The 8001 process remains running without reload, and its imported source path was not established. Do not treat the browser workflow as fixed until the latest code is loaded and a real browser run verifies the outcome.

## Evidence label integrity follow-up

The backend stores exhibit presentation but no judicial-admission decision. The shared, Judge, Opposing Counsel, and Witness prompt contexts now label presented exhibits as presented with admission status unrecorded. A witness is explicitly told that presentation does not create personal knowledge. Regression tests cover these labels; no database schema or hearing records were changed.

## December 13 post-change browser run — stopped at Stage 2/6

Environment verified before the run:

- Browser: in-app browser at `http://localhost:3000`.
- Frontend PID 34880: Next server from the active merged checkout.
- Backend PID 26100: Uvicorn on 127.0.0.1:8001 from the merged checkout; health 200 and case listing returns `contract_breach_demo`.
- Backend settings: `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:3b`, `LLM_BASE_URL=http://127.0.0.1:11434/v1`. Ollama PID 27572 serves the already installed `qwen2.5:3b` model. No model was trained, downloaded, or replaced.
- Ports 8000/PID 34692 and 8002/PID 24588 were not touched.

| Browser step | Result |
|---|---|
| Fresh guest entry and Level 1 case briefing | **Passed.** `POST /api/v1/auth/guest` returned 201; case file request returned 200; session 11 loaded. |
| Preliminary submissions (UI Stage 1/6) | **Passed with a quality caveat.** Learner turn, Counsel response, and Judge response appeared. |
| Advance to opening submissions | **Passed.** UI displayed Stage 2/6; `POST /api/v1/sessions/11/advance` returned 200. |
| Submit opening | Learner turn saved (`POST /turns` 201); the real orchestration returned 502. A second record-focused submission was saved and orchestration again returned 502. No Counsel turn was persisted for those attempts. |
| Stages 3–6, evaluation, report, refresh persistence, progress, certificate | **Not reached.** The model/guard failure at Stage 2 prevents an honest end-to-end result. |

Refresh check on earlier guest session 8: after reload, the UI returned to the case briefing; choosing Enter restored session 8 and its saved learner turn. This was partial guest transcript restoration only. No evaluated report or progress was available to verify after refresh.

Additional diagnosis: guest session 10 had earlier persisted a Counsel claim that the agreement contains force-majeure provisions, although the supplied contract evidence gives no such clause text. The current prompt explicitly identifies that record limit, and a focused unit test verifies the corresponding guard. Session 11 returned only a generic 502, so the exact guard reason was not established from the browser response. Session 10 is not counted as a successful run. Session 11 remained in progress at backend stage index 1 and has no scores.

The browser traffic was visible in the port 8001 server log, including the guest, case-file, stage-advance, turn, and two failed orchestration requests. A read-only SQLite check after the run passed `integrity_check`; existing session 5 and the user 1 best score of 63.4 remained unchanged. Browser-created guest sessions 7–11 remain present; no cleanup or deletion was performed.

The run verifies that the active browser reached a real Level 1 session and Stage 2. It does **not** verify a full student journey, successful final scoring, a report, progress update, or certificate state.
