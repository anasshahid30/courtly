# Courtly P0 Courtroom Reliability Repair

**Checkout:** `courtly-main-merged`<br>
**Branch observed:** `courtly-final-presentation`<br>
**Status:** Confirmed turn 260 scenario recovered; guarded production rebuild and restart verified. The tested deadlock is fixed. This report does not claim that every possible model or infrastructure failure can be eliminated.

## Root cause

The reported student submission was saved successfully, but Qwen2.5:3b sometimes generated a response that contradicted the case record or made unsupported assertions about contract terms. The factual and role validators correctly rejected those drafts. The service then allowed its one bounded model repair, but a second invalid draft ended the request with HTTP 502. There was no deterministic, validated continuation after the model exhausted its repair.

The failure path had additional defects that made recovery less reliable:

- A retry with an empty request body could pass `None` to validation even though the latest student argument was already saved. The validator then did not receive the actual student issue.
- Several spoken document names and transcript variants were not normalized to the same case documents, so an unpresented-document violation could be missed or recovered inconsistently.
- Duration checks did not cover all written and numeric forms, including another case’s seven-day delivery term.
- In one non-Nova case path, a conditionally initialized document-violation variable was read before assignment, causing an actual HTTP 500 `UnboundLocalError`.
- The initial deterministic response for one absent quality report did not use wording accepted by the strict “not listed or tendered” guard. That attempt correctly persisted nothing but returned HTTP 502.

These were service, validation-context and recovery defects. The latest logs do not implicate the webcam lifecycle or the previously repaired Opposing Counsel UI.

## Recovery architecture and safeguards

Opposing Counsel now has three bounded response layers:

1. **Normal generation:** Qwen retains the case facts, student submission, document scope, stage and party assignment. Existing factual, role, stage, evidence and presentation safeguards still validate its response.
2. **Targeted repair:** If the draft fails, one repair call receives the original submission and context plus the precise rejected claims and corrections. It does not regenerate repeatedly.
3. **Deterministic grounded recovery:** If the repair is still invalid, the recovery builder responds from verified case context and the student’s saved issue. It challenges a claim to be established when the record is incomplete; it does not invent a clause, admission, document contents, date, loss or finding. The fallback itself passes the same applicable response validators before persistence.

The service now uses the latest saved learner turn when the retry body omits a prompt, while preserving an explicit non-empty prompt when one is supplied. Document aliases and delivery-duration forms are normalized for validation. The non-Nova local-variable path is initialized safely.

Persisted provenance is explicit: `llm`, `llm_repair`, `deterministic_recovery`, or `legacy`. The source and recovery reason are returned by the API and transcript paths and exposed by the frontend. A recovery response is not mislabeled as Qwen output. Deterministic procedural recovery does not fabricate academic evidence or marks.

The existing idempotency behavior remains in place: a repeated response request returns the saved response rather than appending another Counsel turn. Student text is saved before Counsel generation, so a failed call does not erase the submission. Existing Judge, Witness, Client, authentication, evidence and webcam behavior were not replaced by fallback templates.

## Real Qwen2.5:3b evidence

All live-inference probes used disposable SQLite files. They invoked the actual FastAPI route and local Ollama model `qwen2.5:3b`; no mock was used for these results. The original saved hearing was read only.

The current `backend/courtly_demo.db` still contains learner turn 260 in session 66, stage 0. Its speech-recognition text mentions the 18-day delay, 1,200 sensors that did not pass quality testing, and requested compensation. The original database had already advanced beyond the failure state stated in the incident: it currently has 10 turns in that session, including 3 learner and 3 Opposing Counsel turns. To test the reported first-response condition without rewriting that record, the exact turn 260 text was inserted as the first learner submission in a fresh disposable hearing.

| Probe | Result | Evidence |
| --- | --- | --- |
| Exact turn 260 transcript as the first student argument | HTTP 200, `generation_source=llm`, 12.41 s | The response addressed the 18-day delay, the 1,200 damaged sensors and the compensation request. The disposable transcript contains exactly one learner turn and one Counsel turn. |
| Correct 18-day delay where Qwen drafted an incorrect 80-day figure | HTTP 200 after bounded repair, 6.84 s | The accepted response corrected the number to eighteen days. |
| Student mistakenly states an 80-day delay against an 18-day record | HTTP 200 after bounded repair, 6.64 s | The accepted response corrected the student’s number against the established record. |
| Quality Inspection Report referenced but absent from the dossier | HTTP 200, `deterministic_recovery` | The fallback identified the report as not listed in the dossier and challenged proof of the alleged defects; no report contents were invented. A later post-fix probe completed in about 4.85 s. |
| Second case, seven-day timing and unpresented-document challenge | HTTP 200, `llm` | No unsupported unpresented-document contents were persisted. |
| Real orchestration with Opposing Counsel and Judge continuation | HTTP 200 | Counsel recovery metadata and the subsequent Judge response were returned by the actual orchestration route. |

The broader earlier real-Qwen route run produced 15 HTTP 200 responses and one HTTP 502. One successful repeated request did not create an additional persisted Counsel turn. The disposable database recorded 14 Counsel turns: 8 first-pass `llm`, 5 `llm_repair`, and 1 `deterministic_recovery`. The one 502 came from the absent-report fallback wording mismatch described above; the wording and recovery path were then corrected and retested with HTTP 200. A separate pre-fix second-case probe also exposed the `UnboundLocalError`; the updated second-case probes returned HTTP 200.

In a post-fix real-inference disposable run, four completed Counsel responses were persisted: 2 `llm`, 1 `llm_repair`, and 1 `deterministic_recovery`; all four route calls returned HTTP 200. The exact turn 260 probe subsequently passed as first-pass Qwen output. These results are evidence for the tested cases, not a guarantee that all future model generations will validate.

## Persistence and production database checks

Before restart, read-only checks found:

- `courtly_demo.db`: `integrity_check=ok`, zero foreign-key violations, 268 turns, zero duplicate `(session_id, sequence_no)` groups.
- `courtly.db`: `integrity_check=ok`, zero foreign-key violations, 4,148 turns, zero duplicate sequence groups.
- `courtly_rag.db`: `integrity_check=ok`, zero foreign-key violations.

The demo database did not yet have the provenance column. The guarded startup added the additive `turns.generation_source` column with default `legacy`; after restart its 268 existing turns all read as `legacy`. Post-restart integrity remains `ok`, foreign-key violations remain zero, the turn count remains 268 and duplicate sequence groups remain zero. No hearing transcript was rewritten or deleted. Startup reported both application and RAG database preflights as passing.

## Verification results

- Complete backend suite: **689 passed, 1 skipped**, 7 existing deprecation warnings, in 201.57 s.
- Final focused Counsel, recovery, session and Judge suite: **204 passed** in 49.67 s.
- Complete frontend Node test suite: **135 passed, 0 failed**.
- TypeScript `npx.cmd tsc --noEmit`: passed.
- Targeted ESLint on the courtroom page and API adapter/type files: passed.
- Ruff on changed Counsel, persistence, route and test files: passed.
- Production frontend build through the guarded launcher: passed; all 16 static pages generated.
- `git diff --check`: passed. Git emitted only existing LF/CRLF working-copy notices.
- Production runtime smoke check after restart: `/api/v1/health` returned `ok`; `http://127.0.0.1:3000/` returned HTTP 200 and Courtly markup. Backend and frontend startup logs showed no errors.
- The checked-in stop launcher matched the recorded process paths, start times and listening ports before stopping the old processes. The corresponding start launcher verified Ollama, Qwen2.5:3b, dependencies and both configured databases before starting the rebuilt application.

The ordinary, non-mutating live smoke checks were GET requests. All generated student submissions for inference were created only in disposable databases. No model was downloaded or trained; no 7B evaluator, Kaggle experiment or backend feature outside this repair was activated.

## Remaining limitations and honest failure behavior

For the confirmed turn 260 first-submission scenario and the post-fix invalid-output cases listed above, a genuine model validation failure no longer blocked continuation: bounded repair or a validated deterministic recovery produced a response. The tested missing-report fallback that previously returned 502 now returns a grounded 200 response.

**A validation failure can still block a hearing in a new edge case** if both Qwen and its bounded repair are invalid and the deterministic recovery itself fails strict validation. The service will return an honest recoverable error rather than persist an unsupported response. Ollama unavailability or timeout can also return a recoverable 503/504. This preserves factual integrity but means this bounded P0 work does not establish universal zero-deadlock behavior for every possible utterance or infrastructure failure. Further 502/503/504 cases should be added to the live benchmark as they are observed.

## Restart commands

From the authoritative merged checkout:

```powershell
cd "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop_courtly_presentation.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_courtly_presentation.ps1 -Build
```

The running presentation is available at `http://127.0.0.1:3000/`; API health is at `http://127.0.0.1:8001/api/v1/health`.

No files were staged, committed or pushed.

## P0 orchestration and live-runtime follow-up — 2026-12-21

### Confirmed causes and corrections

- **Judge repeated learner advocacy:** the first real hearing exposed a response that copied the saved learner argument and appended a floor direction. Validation compared prior Judge and Opposing Counsel responses, but did not compare the latest response with the other saved participant turns. `judge_response_violations` now checks recent learner, Counsel, and witness sentences for exact or near copies. One bounded repair is attempted; if that copy persists, the existing stage-aware deterministic recovery is validated before saving. In the final real-model run, the Judge's first response after Counsel was a distinct Qwen response (`generation_source=llm`) and did not contain the learner's sentence.
- **Unclear procedural requests:** stage and action recognition now handles exhibit, objection, stage advance, early closing/judgment, clarification, and witness requests (including common speech-recognition variants). Witness calls before examination produce a saved Judge direction that names the dossier witness and exposes stage advancement. At examination stages, the configured student-side witness and cross-examination witness are resolved against the case party before the real Witness service is called.
- **Unsupported Counsel promises:** the Counsel prompt and validator now receive the actual opposing-side dossier witness and expert list. They reject promises to produce unidentified or wrong-party witnesses and experts while allowing listed opposing witnesses.
- **Camera status mismatch:** raw MediaPipe face and pose detections are now kept separate from confidence-gated geometric measurements. Detection labels therefore represent returned landmarks even when a geometric anchor is too low quality. Overlay and displayed status share the same sampled-frame timestamp. Session-wide and speech-linked denominators are labelled separately; development diagnostics report only reason codes, not images or coordinates. The session-owned stream lifecycle is unchanged: ordinary transcript, evidence, tab, objection, and stage state updates do not request a release.
- **Live probe stopped after a completed judgment:** the orchestration route already completes the session as part of advancing to Stage 5. The probe then issued a second `step`, correctly received HTTP 409 for a completed hearing, and stopped before report retrieval. The probe now uses the judgment returned by Stage 5 advancement and calls `step` only if that response did not complete the session.

### Verification evidence

- Full backend regression suite, using a checkout-local disposable pytest base directory: **701 passed, 1 skipped, 0 failed**, 7 Starlette deprecation warnings, 197.80 s. An initial run using pytest's default Windows temp location produced **57 setup errors** because Python could not scan `AppData\Local\Temp\pytest-of-Hajra Shahbaz` (`PermissionError`); 643 tests passed in that run. The local-base rerun completed cleanly.
- Full frontend Node suite: **137 passed, 0 failed**. Focused camera-owner regressions and the new Judge echo regression pass.
- `npx.cmd tsc --noEmit`, targeted ESLint, and Ruff checks on the changed backend, tests, probe, and courtroom files: **passed**. TypeScript first caught a missing quote in the updated observation-summary JSX; that syntax error was corrected and compilation passed afterward.
- Production build: **passed**, all 16 static pages generated. The guarded launcher then rebuilt the presentation distribution and started it after confirming that its recorded process IDs, paths, and ports belonged to this checkout. No unidentified process was stopped.
- Post-restart HTTP smoke: `/api/v1/health` returned `ok`; `/courtroom` returned HTTP 200 with Courtly markup. The current backend and frontend stderr logs contain no matching traceback, unhandled exception, or error lines.
- A real FastAPI `TestClient` journey used the actual local Ollama `qwen2.5:3b` model and disposable SQLite, with RAG disabled for the probe. Ollama reported only `qwen2.5:3b` loaded (2.2 GB, 100% GPU); no 7B model was loaded. The corrected journey completed with exit code 0 and 75 HTTP events. It covered authentication, private client consultation and idempotent retry, two exhibits, saved arguments and Counsel responses, direct and cross examination, stage advancement, final judgment, completion, report retrieval, repeated completion/report retrieval, an early-ended hearing, and session restoration.
- The completed disposable hearing persisted 20 turns in order, two exhibits, no duplicate `(session_id, sequence_no)` groups, and no private consultation text in the public transcript. The early hearing remained separate. The final run's witness answers did not trigger its conditional hearsay example, so the final database has no objection rows. A preceding real-model run did trigger that route: objection creation returned HTTP 201 and the Judge ruling returned HTTP 200. This path is covered by the backend regressions as well.
- The final run's first report call took **59.11 s** and assessed **3/8** criteria. A repeated completion took **32.02 s** and retried unavailable criteria without adding duplicate criterion rows; the stored coverage became **4/8**. The completed disposable session has eight criterion-state rows, four numeric scores, and four visibly `not_assessed` criteria. The early hearing took **43.82 s** and assessed **1/8**. Report retrieval and repeated retrieval both returned HTTP 200. Partial scores did not advance level progress: attempts remained zero. This is an honest partial-report fallback, not a complete evaluator pass.
- Disposable SQLite integrity: `integrity_check=ok`, zero foreign-key violations, and zero duplicate turn sequence groups. Read-only production database checks also passed for `courtly_demo.db` (287 turns), `courtly.db` (4,148 turns), and `courtly_rag.db`. `courtly_demo.db` had 268 turns in the earlier report; its later session 67 already contained 19 saved turns before this probe. The probe and pytest each used separate disposable databases and did not write these application databases.
- `git diff --check` passed. Git emitted existing LF/CRLF working-copy notices only. No files were staged, committed, pushed, or used to retrain a model.

### Remaining limitations and acceptance status

- **Evaluator remains partial:** a completed real hearing still produced only 4/8 supported criterion assessments after one retry. The other criteria remain unavailable; no zero marks or substitute percentages were inserted. The dedicated evaluator reliability/model-selection work remains separate and unresolved by this orchestration repair.
- **Physical camera verification is pending:** automated tests simulate stream identity, lifecycle release reasons, and continued observation aggregation. The live browser was not granted a controlled camera fixture during this run, so actual webcam permission, MediaPipe landmarks, overlay alignment, and exhibit-submit camera continuity were not physically re-tested. No webcam success is claimed from compilation or mocks.
- In the real client-consultation probe, request-id retry returned the same saved exchange and the consultation stayed out of the public transcript. The probe's first-person response audit was false and one real answer was very short; no Client behavior change was made because that was outside this bounded repair.
- The final successful journey did not naturally trigger an objection in its second run. Although the earlier live run did return a real objection and ruling, repeatability with a controlled witness answer remains an open manual/runtime check.
- Browser console and failed browser-network requests were not inspected in an attended Courtly browser session. The computer-use inventory reported that its browser access host was unavailable; the only surfaced Chrome window was this ChatGPT conversation, and I did not switch tabs or request camera permission. Server logs and HTTP smoke checks were clean.

**P0 status: IMPLEMENTED — RUNTIME VERIFICATION PENDING.** Backend and frontend regression gates, real 3B orchestration, persistence, and guarded application restart passed. The physical webcam/exhibit scenario remains pending an attended browser with a camera fixture, and the evaluator did not meet full 8/8 coverage.

### Files changed in this P0 follow-up

| File | Reason |
| --- | --- |
| `backend/app/core/orchestration/intents.py` | Centralized tolerant intent and witness-name recognition. |
| `backend/app/core/orchestration/service.py` | Applied stage-aware witness, objection, exhibit, advance, and procedural routing. |
| `backend/app/core/judge/prompts.py` | Tightened contextual directions and added recent participant echo validation. |
| `backend/app/core/judge/service.py` | Passed recent transcript text into validation and used one bounded repair plus validated recovery. |
| `backend/app/core/judge/models.py` | Exposed generation provenance for persisted Judge turns. |
| `backend/app/core/opposing_counsel/prompts.py` | Enforced dossier-supported witness and expert commitments. |
| `backend/app/core/opposing_counsel/service.py` | Supplied party-specific authorized witness/expert names to Counsel validation. |
| `backend/tests/test_orchestration_intents.py` | Added intent and ASR-variant regressions. |
| `backend/tests/test_orchestration.py` | Added stage and wrong-party witness regressions. |
| `backend/tests/test_judge.py` | Added the real-observed learner-echo recovery regression. |
| `backend/tests/test_opposing_counsel_recovery.py` | Added unsupported expert and wrong-party witness regressions. |
| `backend/scripts/phase8c3_live_hearing_probe.py` | Corrected Stage 5 completion handling for the real HTTP probe. |
| `src/app/courtroom/page.tsx` | Kept camera panel and witness/session presentation in the persistent courtroom surface. |
| `src/components/courtroom/PresentationAnalysis.tsx` | Used raw landmark presence and aligned overlay/status sampling; retained session-owned stream cleanup. |
| `src/components/courtroom/presentation-analysis.mjs` | Separated raw detection from geometric quality and clarified observation coverage. |
| `src/components/courtroom/presentation-analysis.d.mts` | Matched the analysis helper declarations to the new raw-detection inputs. |
| `src/components/courtroom/__tests__/presentation-analysis.test.mjs` | Added regressions for low-confidence geometry with actual detected landmarks. |
| `COURTLY_P0_COURTROOM_RELIABILITY_REPORT.md` | Recorded the follow-up roots, runtime evidence, regression results, and pending checks. |

The launcher is running the rebuilt application at `http://127.0.0.1:3000/` with the API at `http://127.0.0.1:8001/`. The restart commands above remain current.

## P0 client participation continuation — 2026-12-21

### Client integration and verified behavior

- Added a persistent in-court private consultation surface that uses the dedicated client consultation API. Consultation exchanges are stored separately from public courtroom turns. The public transcript can route explicit client questions into consultation without submitting them to Opposing Counsel.
- Added a separate public **Call Client Representative** path. Natural requests are sent to the Judge for procedural handling; stage restrictions are preserved. A client is treated as a testifying human only when the case dossier identifies a person with a party relationship and relevant witness knowledge. A company name is never promoted to a human witness.
- Kept the data distinction explicit in the API and UI: an expressly named, authorized representative is shown as such; a dossier-listed human party witness is labelled as a witness. In the current Nova Systems / Solis Logistics dossier, Elena Rostova and Marcus Vance are party-linked human witnesses, but the dossier does not establish either as an authorized settlement representative.
- Added narrow client response checks for unsupported concrete facts, remedies, business goals, and settlement authority, plus a single bounded repair. When the dossier does not establish authority, the model is instructed to say so. Private consultation is not copied into public testimony or public transcript state.
- Consultation remains available throughout active hearing stages, including closing, and is unavailable after completion. The separate panel stays mounted while opened or closed; the courtroom page keeps the camera owner as a stable sibling so consultation UI state does not request stream shutdown. Existing camera owner cleanup remains in place for actual disable/end/failure paths.

### Real Qwen3B claimant and defendant retests

Both party contexts were exercised with the installed local `qwen2.5:3b` model through the actual application endpoints and disposable SQLite sessions. The claimant context resolved to Nova Systems Ltd; the defendant context resolved to Solis Logistics Corp.

- Claimant consultation returned a first-person, dossier-grounded remedy request after one bounded repair (about **11.0 s**): it requested contractual relief for delayed delivery and affected sensors. The answer did not assert settlement authority.
- Defendant consultation returned an appropriately uncertain authority answer (about **3.29 s**): it said the representative could not confirm whether authority or an amount had been approved.
- Claimant representative-witness direct examination returned a procurement-intake answer in **3.41 s**. Defendant witness examination returned a grounded limitation about what the witness statement did not say in **6.84 s**, after rejecting an unsupported personal-observation answer with one bounded repair.
- Unsupported remedy/loss/authority examples were rejected and repaired in the bounded probes. Results were not fabricated or substituted. As with any generative model, these examples do not prove every future answer is factually correct.
- A repeated request using the same idempotency key returned the saved exchange without adding a second private exchange. The private answer remained absent from public transcript turns. Claimant and defendant identities remained isolated to their own sessions.

### Regression and runtime verification

- Full backend regression suite on final source: **710 passed, 1 skipped, 0 failed** in 303.66 s. Seven existing Starlette deprecation warnings remain; no client-related failure was reported.
- Focused consultation/orchestration tests: **49 passed** in 53.47 s.
- Full frontend Node test suite: **142 passed, 0 failed**.
- TypeScript `tsc --noEmit`: passed. Targeted ESLint for courtroom/client consultation files: passed. Ruff for changed client/orchestration backend and tests: passed. `git diff --check`: passed (only existing Git LF/CRLF notices).
- Guarded stop matched the existing launcher state and stopped only its recorded frontend and backend worker. The guarded production build passed TypeScript and generated all 16 static pages. Startup reported Ollama, application DB, and RAG DB preflights as passing; Qwen2.5:3b remained the configured courtroom model.
- After restart, `/api/v1/health` returned **200 / `ok`** and `/courtroom` returned **200** with Courtly markup. Backend and frontend stderr tails contained startup information only, with no traceback or error lines.
- Read-only `courtly_demo.db` check after restart: `integrity_check=ok`, **0** foreign-key violations, **287** turns, **5** consultation exchange rows, and **0** duplicate turn sequence groups. These rows pre-existed this resumed verification; the new inference tests used disposable databases. No historical student rows were edited by this work.

### Files changed for this client continuation

| File | Reason |
| --- | --- |
| `backend/app/core/client_consultation.py` | Added dossier-grounded client prompt/validation and bounded repair behavior. |
| `backend/app/core/context/models.py` | Added optional client representative and party witness context fields. |
| `backend/app/core/context/service.py` | Resolved representative/witness context from the matching case dossier. |
| `backend/app/core/orchestration/intents.py` | Separated private client questions from public requests to call a client witness. |
| `backend/app/core/orchestration/service.py` | Enforced human witness eligibility, party identity, Judge routing, and stage-aware follow-up. |
| `backend/app/routes/client_consultation.py` | Exposed separate, idempotent private consultation exchanges and client identity metadata. |
| `backend/app/routes/trial.py` | Allowed the narrowly recognized client witness request to receive Judge guidance at the completed-stage boundary. |
| `backend/tests/test_client_consultation.py` | Covered claimant/defendant context, private persistence, idempotency, grounding, and settlement-authority boundaries. |
| `backend/tests/test_orchestration_intents.py` | Covered natural client consultation and testimony intent distinctions. |
| `backend/tests/test_orchestration.py` | Covered witness eligibility, party routing, stage restrictions, and duplicate prevention. |
| `src/app/courtroom/client-consultation-intent.mjs` | Classified explicitly directed private client questions separately from public advocacy. |
| `src/app/courtroom/__tests__/client-consultation-intent.test.mjs` | Added request-routing regressions. |
| `src/app/courtroom/__tests__/client-participation.test.mjs` | Covered persistent panel/camera sibling and separate private API path. |
| `src/app/courtroom/page.tsx` | Added client participation controls while preserving the stable courtroom/camera component tree. |
| `src/components/courtroom/PrivateClientConsultationPanel.tsx` | Added private, in-court consultation history and interaction UI. |
| `src/services/http/client-consultation.ts` | Added typed HTTP client for consultation exchanges and dossier identity metadata. |
| `COURTLY_P0_COURTROOM_RELIABILITY_REPORT.md` | Recorded this continuation’s actual inference, regression, restart, and runtime evidence. |

### Remaining runtime verification and acceptance

- The controlled physical webcam/exhibit flow was not re-run in an attended browser during this continuation. Automated lifecycle coverage verifies the panel/persistent camera component structure and existing stream-owner regressions, but does **not** establish physical-device continuity while the user opens consultation, calls a client witness, submits exhibits, or changes visibility. Browser permission revocation, OS camera interruption, and live MediaPipe overlay behavior remain unverified here.
- The Qwen3B retests are bounded examples, not exhaustive proof of factual accuracy. If the model and its single repair both fail strict validation, the application must keep its recoverable failure path rather than save unsupported client claims.
- Browser console and browser network-panel inspection were not available in this resumed run. HTTP smoke checks and server stderr were clean.

**Client participation status: IMPLEMENTED — RUNTIME VERIFICATION PENDING.** Real claimant/defendant inference, private/public isolation, idempotency, automated regression suites, TypeScript/lint/build, guarded restart, health, and read-only DB checks passed. Physical camera continuity and attended browser inspection remain explicit gaps.
