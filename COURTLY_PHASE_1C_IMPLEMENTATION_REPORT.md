# Courtly Phase 1C — Courtroom, Evaluation, and Runtime Stabilisation

**Assessment date:** 2026-12-15  
**Status:** **INCOMPLETE for live presentation verification.** The targeted service fixes and actual Ollama tests passed on isolated database clones. The active browser/runtime source identity and end-to-end browser journey could not be verified.

## Live recovery update — 2026-12-15

The Counsel 502 was reproduced through the live API on port 8001 and then cleared on a new disposable guest session using the same API. The failure was a validation false positive, not an Ollama outage. The student statement gave one comma-linked summary of agreed facts, followed by a separate argument about causation. The repetition checker split that sentence at commas and treated supported fact overlap as copied advocacy. The prompt also supplied a sample position that echoed the same fact sentence, which encouraged the model to repeat it.

The Counsel prompt and repetition check were adjusted to allow a factual recap when it is supported by the case record. Copying the student's actual legal argument and repeating Counsel's previous answer remain rejected. If repetition is detected, the one bounded repair starts without the rejected draft and includes the presented exhibit's known summary and admission status. Factual and stage checks still run before persistence. The evidence summary is explicitly scoped so the model cannot treat presentation as judicial admission.

On the live API, a new disposable guest session used the Nova Systems case. The Judge begin action returned one instruction. Two learner submissions each received a real `opposing_counsel` response from Ollama `qwen2.5:3b`. The second response addressed the presented receiving report and its stated limits. Each learner turn and Counsel response was persisted once. Early evaluation returned `EARLY_COMPLETED`, the report endpoint returned eight criteria, and repeating completion returned the same saved score without duplicate score rows. The result was 38.8/100 on this disposable guest record, with `passed=false` and `completed_stage=0`. It is an automated test result, not a human-reviewed student result or a claim of legal accuracy.

**Data disclosure:** this live API test used `backend/courtly_demo.db`, because the port 8001 process's database could not be independently inspected before the request. It created disposable guest user ID 21 and session ID 37. That session contains two learner turns, two Counsel turns, Judge turns, one presented evidence item, and eight evaluation rows. The session is marked early-completed at stage 0 and has no level-progress award. Previous disposable guest attempts also remain in the demo database. These records were not deleted. No pre-existing student session or score was intentionally changed.

The current browser inventory again reports that the browser access host is unavailable. The live HTTP response proves the API path worked, but does not prove which source checkout the process imported or what the UI displayed. The full six-stage browser experience, performance page, dashboard refresh, and microphone recognition remain unverified.

### Updated checks

| Check | Result |
| --- | --- |
| Full backend test suite in existing Python 3.14.7 virtual environment, isolated pytest database | **475 passed, 1 skipped, 8 warnings** |
| Frontend Node tests | **40 passed, 0 failed** |
| `npx.cmd tsc --noEmit --incremental false` | **Passed** |
| Ruff on Counsel, Judge, orchestration, context and focused tests | **Passed** |
| `git diff --check` | **Passed**, with existing LF/CRLF notices |
| Real live API interaction and early evaluation through port 8001 | **Passed for the disposable session described above** |
| Live Chrome walkthrough | **Not verified**, browser access host unavailable |

The latest Counsel-specific source and test changes are in `backend/app/core/opposing_counsel/prompts.py`, `backend/app/core/opposing_counsel/service.py`, and `backend/tests/test_opposing_counsel.py`. This update corrects the earlier report's test totals and clarifies that the latest live API check wrote a disposable record to the demo database.

## Summary

Phase 1C addressed three observed failure areas: the Performance page's synchronous report-service error, Opposing Counsel's false-positive rejection on a limited materiality argument, and the Judge's Stage 5 tendency to make unsupported findings or omit a disposition. The changes preserve bounded retries and fail-closed factual validation. No canned successful model turn or hardcoded score was added.

The actual Courtly service path was exercised against local Ollama `qwen2.5:3b` using temporary SQLite clones. A retried Stage 0 Counsel response and a Judge Stage 5 final disposition passed validation and were persisted once. The evaluator then produced eight rubric scores, and the report endpoint returned the saved report; duplicate completion returned the same result without duplicating scores. A prior Phase 1B isolated run also verified early evaluation. None of these clone results is a student's real score or human-reviewed result.

## Verified findings and changes

### Performance report retrieval

The HTTP service barrel exports `getReportOrThrow`, and the actual service method requests the persisted session report. A focused regression test confirms the export, URL and response adaptation. The Performance page now defers the method call through a promise so a synchronous stale-HMR/module error enters its existing user-friendly error state rather than escaping the effect. No mock report is used in real mode.

The source-level defect is guarded and tested. The live `/performance` route was not browser-verified, and the active frontend's imported module version could not be established; therefore the stale-runtime hypothesis is plausible but not proven.

### Opposing Counsel — saved turn #142, Stage 0

A read-only inspection found the saved transcript's latest turn was the learner's opening argument. The first real Qwen output repeated the preceding Counsel response and was correctly rejected by repetition validation. The bounded repair output was:

> The agreed eighteen-day delay is material under the contract facts, and the Claimant must prove the impact of this delay to establish material breach.

The old materiality rule treated that limited legal position as an outright concession of material breach, even though the response expressly left impact and proof to the Claimant. This was a false positive. The actual first draft was still properly rejected for repeating Counsel's prior response.

The Counsel prompt/validator now permits a limited legal concession while continuing to reject an explicit admission of material breach and unsupported factual assertions. Repair remains bounded to one attempt; invalid output is not persisted. The real service test used the saved learner turn from session 29 on an isolated clone. Ollama made two Counsel calls (initial rejected repetition and one repair); the repaired Counsel response passed and was saved once, followed by one Judge acknowledgement. Clone transcript count changed from 5 to 7. The saved learner turn remained present once.

### Judge — Stage 5

Actual Qwen Stage 5 outputs previously asserted unsupported carrier environmental breach/causation and/or failed to decide the claim. Validation rejected those outputs; none was persisted. The prompt now distinguishes agreed facts, disputed propositions, evidence, and unrecorded exhibit admission status; requires a concise final disposition; and prohibits unsupported causation or requested remedies absent from the case record. A Stage 5 JSON-capable request is used where supported. The one repair prompt includes the specific violations without echoing the rejected draft. Stage 5 sampling is set to temperature 0.2 and 450 maximum tokens to reduce repetitive looping. Validators remain active.

On a fresh clone of the Stage 5 fixture, actual `qwen2.5:3b` inference produced a valid final judgment. One Judge turn was saved (14 to 15 transcript turns), and the session became `COMPLETED` at Stage 5. The generated disposition was an educational simulation result, not a legal-accuracy claim. The real model's inference and persistence were verified through the actual Judge/orchestration service path.

### Evaluation and report persistence

Using the completed Stage 5 clone and actual Ollama-backed FastAPI route:

- `POST /api/v1/sessions/1/complete` returned HTTP 200.
- `GET /api/v1/sessions/1/report` returned HTTP 200 with all eight rubric criteria.
- The result was `COMPLETED`, `completed_early=false`, `completed_stage=5`, score 26.1/100, `passed=false`.
- Exactly eight distinct criterion rows were persisted. A repeated completion returned the same saved result without another evaluation or duplicate rows.
- The clone owner's progress increased by one attempt in the clone only.

The 26.1 score is solely an automated test artifact on a disposable clone. It is not a student result, is not human-reviewed, and should not be used to claim model quality. The previous Phase 1B report records a separate actual Ollama early-evaluation test on an isolated clone (eight criteria, report retrieval and duplicate protection); that early test result was 29.8 and likewise is not a student score.

## Tests and checks

| Check | Result |
| --- | --- |
| Focused backend tests: Judge, Counsel, orchestration, context, sessions and evaluation flow | **192 passed**, 1 warning |
| Full backend suite, existing sibling Python 3.14.7 virtual environment, custom user-temp pytest directory | **475 passed, 1 skipped, 8 warnings** in 68.90 seconds |
| First full-suite attempt using `C:\courtly_phase1c_pytest_full_20261215` | **429 passed, 1 skipped, 44 setup errors** because Windows denied creation of that directory; rerun under `%TEMP%` passed |
| Frontend Node tests | **40 passed, 0 failed** |
| `npx.cmd tsc --noEmit --incremental false` | **Passed** |
| Ruff `check backend` | **Passed** |
| `git diff --check` | **Passed**; existing LF/CRLF notices only |
| Production frontend build | **Not run** to avoid sharing/changing `.next` while the active frontend process could not be identified safely |
| Live browser walkthrough | **Blocked**; CUA reported “The browser access host is unavailable” |

## Runtime, data protection, and limitations

The last available runtime evidence was frontend port 3000 PID 34880 and backend port 8001 PID 39436 (Python 3.14), with health endpoints responding HTTP 200. Windows denied process metadata inspection, so command line, working directory, parent/terminal ownership, imported application path and actually loaded environment could not be proven. The browser access host was unavailable. No process was restarted.

The checked-in frontend HTTP client defaults its local API port to 8001 (`NEXT_PUBLIC_COURTLY_API_PORT`, default `8001`) and remaps a local legacy `NEXT_PUBLIC_API_URL` port 8000 to that port. The configuration checker previously reported the merged checkout `.env` values as Ollama, `qwen2.5:3b`, `http://127.0.0.1:11434/v1`, and `backend/courtly_demo.db`, without displaying secret values. These are source/config-file facts, not proof of the live process environment.

The isolated real-model runs used temporary database clones created with SQLite's backup API. The later live API check used `backend/courtly_demo.db` and added the disposable guest/session record disclosed above. No package was installed. The live browser, microphone, real presentation report/dashboard refresh, and presentation process's loaded source remain unverified.

## Phase 1C files changed

- `backend/app/core/opposing_counsel/prompts.py`
- `backend/app/core/opposing_counsel/service.py`
- `backend/tests/test_opposing_counsel.py`
- `backend/app/core/judge/prompts.py`
- `backend/app/core/judge/service.py`
- `backend/tests/test_judge.py`
- `src/app/performance/page.tsx`
- `src/services/http/__tests__/session-evaluation-flow.test.mjs`
- `COURTLY_PHASE_1C_IMPLEMENTATION_REPORT.md`
- `COURTLY_PHASE_1C_VIVA_NOTES.md`

The working tree contains many other pre-existing modified and untracked project files. They were preserved and were not cleaned, staged, reset, or discarded. No claim is made that every pre-existing file in the working tree belongs to Phase 1C.

## Safe next step for live verification

Do not terminate a process by PID until its identity and owning terminal are established. In the terminals that own the existing frontend/backend, confirm they serve ports 3000/8001 and stop them with Ctrl+C. Then, in separate terminals:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\scripts\start_courtly_dev.ps1 -Port 8001
```

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

The backend script refuses to use an occupied port and runs the existing configuration check before Uvicorn. Once the application is accessible in Chrome, verify `/performance`, start a fresh guest session, exercise Stage 0 and Stage 5 paths, conclude/evaluate, retrieve the report, refresh, and verify dashboard persistence. Do not present the clone score as a real learner result.

## Readiness conclusion

**Backend/service reliability improvements: verified by tests and isolated actual Ollama inference. Live Courtly demonstration: not verified.** The presentation server's source identity and browser experience still need direct verification. Do not claim the complete student browser journey is ready based on these service tests.

## Latest Phase 1C live-runtime follow-up — 2026-12-16

### Diagnosis

The conflicting case shown in the reported screen is the frontend mock fixture, not a second case returned by the live backend. `src/data/mock-data.ts` contains the exact James Henderson/Caldwell case and the Exclusive Distribution Agreement/Warehouse Inspection Release exhibits. The read-only backend case list on port 8001 returned only `contract_breach_demo` (Nova Systems v. Solis Logistics). The exact “Submission noted for the record. Continue, Counsel.” acknowledgement is emitted only by the mock branch in `src/app/courtroom/page.tsx`; it is not an Ollama Judge answer. This is strong evidence that the described screen was in mock or stale client state. Because browser access was unavailable, I cannot prove which runtime state the user’s browser actually had.

The real-mode case selector previously accepted any `activeCaseFile` when backend dossier loading failed. A stale mock case could therefore remain visible beside a real session. The selector now requires the dossier’s `simulationId` or `id` to match the session case. A mismatched dossier produces the existing retryable case-load error instead of mixing case facts. Explicit mock mode retains its local fixture and now displays a clear scripted-demo notice. The case-load error now shows the configured API base, which defaults to port 8001, instead of the obsolete 8000 address.

### Read-only runtime evidence

- Port 3000: PID 16872, executable `C:\Program Files\nodejs\node.exe`, start time 2026-12-15 11:56:40. `GET /courtroom` returned HTTP 200 after the source change and included the Nova case loading text.
- Port 8001: PID 41060, executable `C:\Users\Hajra Shahbaz\AppData\Local\Programs\Python\Python314\python.exe`, start time 2026-12-15 11:42:40. Health, OpenAPI, simulation listing, and the Nova case-file endpoint returned HTTP 200.
- Windows denied `Get-CimInstance Win32_Process` for both PIDs. Their command lines, parent PIDs, working directories, owning terminals, imported module paths, and actual process environment could not be established. Neither process was stopped or restarted.
- The frontend source and served Next bundle select the local backend at port 8001 by default. Port 8000 returned an empty simulation list; port 8001 returned the single Nova case. Direct browser network logs were unavailable.
- `backend/.env` defines Ollama, model `qwen2.5:3b`, endpoint `http://127.0.0.1:11434/v1`, and relative database URL `./courtly_demo.db`. Ollama listed `qwen2.5:3b`, and `/api/ps` showed it loaded after the live service calls. The matching new session rows were found in `backend/courtly_demo.db`, confirming the port 8001 API used that database. Since process environment and backend logs were inaccessible, attribution of each inference call to Ollama is strongly supported by configuration, loaded-model evidence, and non-mock-shaped outputs, but not independently proven from a request trace.

### Live API workflow (not a browser test)

A disposable guest flow on port 8001 used case `contract_breach_demo`. The Judge begin action generated and saved one opening. Two substantive learner submissions were saved. Opposing Counsel answered both; the second response addressed the presented Bill of Lading/Delivery Confirmation (`doc-2`) and the limits of what it establishes. A database read-only check found one presented-evidence row and seven ordered transcript turns: three Judge, two learner, and two Counsel.

Bodyless `POST /api/v1/sessions/50/complete` returned HTTP 200 with `EARLY_COMPLETED`, `completed_stage=0`, score 51.7, and `passed=false`. `GET /report` returned all eight rubric criteria. Repeating completion returned the same overall score; the transcript remained seven turns and the database contained exactly eight score rows. The guest owner had no level-progress row, so the early result did not award progression. Guest history and progress endpoints returned 403, consistent with the guest API restriction. This automated disposable score is not a real student's result, not human-reviewed, and not evidence of legal accuracy.

One earlier disposable probe also created guest 30/session 49 and generated only the initial Judge opening. It remains `IN_PROGRESS` at Stage 0 with one Judge turn, no scores, and no progress. It was not deleted. The completed test guest is user 31/session 50. Both sessions are new test records; no existing account, session, score, or progress row was intentionally changed. SQLite `integrity_check` returned `ok` after the checks.

### Verification and remaining limits

| Check | Result |
| --- | --- |
| Courtroom case-selection regression tests | **4 passed** |
| All frontend Node tests | **43 passed, 0 failed** |
| `npx.cmd tsc --noEmit --incremental false` | **Passed** |
| Full backend suite, existing Python 3.14.7 venv, test-owned temporary SQLite DB | **489 passed, 1 skipped, 8 warnings** in 69.81 seconds |
| Ruff `check app tests` | **Passed** |
| `git diff --check` | **Passed**, with existing LF/CRLF notices |
| Live HTTP `/courtroom` route | **HTTP 200**; not a browser walkthrough |
| Live Ollama-backed early evaluation/report/idempotency | **Passed via port 8001 API**; exact process inference trace unavailable |
| Chrome browser, console, network panel, microphone recognition, audio, full six-stage journey, live performance page/dashboard refresh | **Not verified**; the computer-use helper failed to start with “The system cannot find the path specified (os error 3)” |
| Production frontend build | **Not run** to avoid changing `.next` while the active Next process could not be safely identified |

Only the port 3000 and port 8001 endpoints were used for the live workflow; no process was restarted. The port 8000 checks were read-only. Ports 8002 and Ollama were not restarted. No model, dataset, adapter, or database file was reset or deleted. Source changes in this follow-up are limited to `src/app/courtroom/page.tsx`, new `src/app/courtroom/case-data.mjs`, and new `src/app/courtroom/__tests__/case-data.test.mjs`, plus this report and viva notes.

### Manual browser verification still needed

Use the terminal that owns the existing frontend listener. Stop it there with Ctrl+C; do not terminate by PID if the terminal owner is unknown. Start the frontend from the merged checkout with mock mode explicitly off:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
$env:NEXT_PUBLIC_USE_MOCKS = 'false'
$env:NEXT_PUBLIC_COURTLY_API_PORT = '8001'
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Keep the already-running 8001 backend if it is healthy; do not start a second backend against the same database. If the 3000 terminal cannot be identified, use an available frontend port such as 3001 rather than killing an unknown process. In Chrome, open the resulting URL, confirm the scripted-demo banner is absent, verify the case says Nova Systems v. Solis Logistics, then start a fresh guest session. In DevTools Network, confirm requests target port 8001. Submit two substantive arguments, present `doc-2`, observe Counsel/Judge turns, conclude early, open the persisted report, refresh it, and verify no duplicate scores. Test microphone only with permission granted; otherwise use the explicit text fallback. The complete six-stage browser journey and all voice behavior remain unverified.

**Updated readiness conclusion:** the live backend API completed a real early-evaluation/report persistence flow and the backend suite is green. The specific mock-versus-real/case-mixing source issue has a regression guard and the current HTTP page route responds. **Courtly is not yet browser-verified or ready to claim as a complete live student demonstration.** The remaining blocker is a browser walkthrough against the intended frontend/backend process pair, including microphone and the full six-stage path.

## 2026-12-16 follow-up — Counsel reliability, speech input, and report clarity

This addendum records the latest Phase 1C follow-up. It does not replace earlier findings.

### Changes and diagnosis

- Browser speech recognition no longer submits automatically when recognition ends. Finalized speech is shown as an editable draft; the student must explicitly submit it. Typed entry remains available. The exact recognized text is preserved rather than rewritten. This is covered by frontend unit tests, but browser microphone permission and live recognition were not verified in this run.
- The saved turn-220 reproduction showed that Qwen could echo a prior Counsel position during both its first response and its bounded repair. That was a genuine duplicate-response failure, not a repetition-validator false positive. The retry now uses a concise issue summary rather than replaying the full learner wording. The original student turn remains persisted once.
- The Counsel service now supplies the case document index to response validation. Targeted factual/relevance checks reject unsupported delay excuses, invented contract protections or remedies, unsupported admissions, incorrect document-tender attribution, and pivots that fail to address a named document or causation issue. A rejected draft gets at most one repair; invalid output is not persisted. The checks preserve the case's established late-delivery, moisture-ingress, and failed-testing facts.
- Repeated routine Judge directions to let the learner proceed are treated as procedural floor control, not duplicate substantive rulings. Substantive repetition checks remain active.
- Report labels and chart presentation use readable criterion names; values still come from the existing report response.

### Verification

| Check | Result |
| --- | --- |
| Focused Counsel, context, orchestration, and Judge tests | **197 passed, 1 deprecation warning** |
| Frontend speech/report Node tests | **10 passed** |
| `npx.cmd tsc --noEmit --incremental false` | **Passed** |
| Real Ollama inference through the application TestClient/API path, isolated temporary SQLite DB | **Three consecutive learner → Counsel → Judge cycles returned HTTP 200 using Ollama `qwen2.5:3b`. Three learner turns and three Counsel turns were persisted once; the transcript integrity check passed. Rejected drafts were repaired at most once.** |
| Saved original session 52 / turn 220 and `backend/courtly_demo.db` | **Preserved; reproduction used a SQLite backup/temporary database.** |
| Browser microphone recognition and actual Chrome session | **Not verified in this run.** |
| Whisper/faster-whisper comparative benchmark | **Not run: the existing environment has no installed package or cached model checkpoint. No package or model was downloaded or added.** |
| Ruff | **Passed** for the changed Counsel/Judge modules and tests. |
| `git diff --check` | **Passed after this addendum**; Git emitted line-ending notices only. |

The Ollama run exercised the actual backend API, orchestration, prompt, validator, and persistence path; it was not a prompt-only simulation. It was not a browser test. A valid response is not guaranteed for every utterance: if the model's single repair still fails validation, the service must return a retryable error and save no Counsel turn.

### Readiness statement

Counsel completed three consecutive model-backed API cycles in the isolated test database, and focused code tests passed. Chrome microphone recognition, the full live browser journey, and a Whisper comparison remain unverified. Do not present those as completed or claim the microphone network failure is resolved based only on these checks.

