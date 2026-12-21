# Courtly Phase 8A Final Integration Report

**Checkout:** `courtly-main-merged`<br>
**Phase status:** **PARTIALLY VERIFIED — NOT PRESENTATION READY**<br>
**Scope:** Runtime and application integration stabilization. The approved cinematic design was not redesigned. The evaluator configuration and the user's separate 7B download were left alone.

## Executive result

The merged checkout passes its complete backend and frontend automated suites, TypeScript, Ruff, dependency checks, and production build. A disposable-database runtime smoke test verified the API, authentication, guest sessions, session restoration, history/progress responses, and the main frontend routes. The configured database was backed up before an additive schema repair and all checked databases pass SQLite integrity and foreign-key checks. The existing local E5 RAG provider also completed genuine embedding and retrieval.

The complete university presentation workflow is **not verified**. At final inspection, ports 3000, 8001, and 11434 had no listener. A prior read-only Ollama preflight failed because Ollama was unreachable. Therefore no Qwen inference, live courtroom turn, AI speech, evaluation, or Ollama-backed presentation workflow was exercised. The supported browser helper could not start, and camera/microphone hardware behavior was not tested. No AI output or device functionality is claimed from compilation or mocked tests.

## Runtime configuration and process safety

- The checkout tested was `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged`.
- Backend runtime used the merged checkout's `backend\.venv` on Python 3.12.10. Installed backend requirements passed `pip check`.
- Frontend used the merged checkout's local dependencies, Node 24.21.0, and Next.js 16.4.6. `npm ls --depth=0` passed.
- Backend `.env` remained unchanged. Safe settings observed were `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:3b`, SQLite `backend\courtly_demo.db`, and no evaluator override, so the evaluator falls back to the current model. `NEXT_PUBLIC_USE_MOCKS` was unset, which selects the real frontend service mode.
- The 7B download was not queried, changed, restarted, or interrupted. No model download or Ollama inference was initiated in Phase 8A.
- The final port check showed no listeners on 3000, 8001, or 11434. An earlier listener's executable identity could not be established. No unidentified process was terminated. The temporary backend and production frontend started by the disposable smoke test were stopped by that test's cleanup.
- Added guarded PowerShell startup scripts. The backend script selects the merged `.venv` (or explicit `COURTLY_PYTHON`), validates Python and dependencies, checks port 8001 without killing its owner, runs the configuration preflight, and starts Uvicorn with reload disabled by default. The frontend script checks Node/npm and installed Next.js, rejects explicit mock mode, checks port 3000 and the backend health endpoint, then starts Next.js. Both scripts pass the PowerShell parser.
- The backend preflight correctly refused to start when its configured Ollama endpoint was unreachable. This is the current runtime blocker. Do not use a direct Uvicorn command as a substitute for the real-mode preflight when preparing the demo.

## Defects found and corrections

1. **RAG regression fixtures used an obsolete evaluation field.** Two tests sent `assessment_status`, while the current evaluator contract accepts a single `decision`. Updated the test helper to use `decision: assess`. No validator or expected outcome was weakened. The focused RAG tests and complete backend suite then passed.
2. **The configured demo database was behind the current schema.** Before touching it, created and verified `backend\backups\courtly_demo_phase8a_20261220_185233.sqlite`. On `backend\courtly_demo.db`, added the missing `sessions.student_role` and `session_criterion_assessments.feedback` columns and the missing unique indexes for session turn sequence and session criterion score. Duplicate prechecks were zero. The already-present pending-objection unique index was retained. Both the database and backup pass integrity checks with zero foreign-key violations. No rows were reset or deleted.
3. **Ruff found style errors in the opposing-counsel service and client consultation tests.** Sorted the import and wrapped two concatenated test strings in parentheses without changing their values. Full Ruff now passes.
4. **ESLint initially traversed generated build output.** Added ignores for generated `.next`/verification output, the nested generated worktree directory, and copied MediaPipe WASM output. ESLint now reports zero errors and 50 unused-variable warnings. These warnings remain visible and are not treated as clean lint output.
5. **Windows reload startup was unstable.** A Uvicorn `--reload` attempt failed in multiprocessing named-pipe handoff with `WinError 2`. The guarded backend script now runs without reload by default and offers reload only as an explicit switch. A production-mode runtime smoke test passed without reload.
6. **Test harness issues were corrected.** An initial synthetic auth case used an email domain rejected by validation; changing the harness address removed the expected 422 without application changes. The frontend TypeScript HTTP test could not be run directly by Node due extensionless TS module resolution, so it was compiled to a unique temporary CommonJS directory and then passed. A temporary RAG verification script initially failed to close a copied SQLite handle; explicit handle cleanup resolved the harness issue and the end-to-end retrieval check passed. These were harness issues, not product failures.

## Verification evidence

### Automated checks

| Check | Result |
|---|---|
| Full backend suite, isolated disposable SQLite and mock LLM | **PASS — 619 passed, 1 skipped, 7 warnings** in 279.83 seconds |
| Focused `tests/test_rag_phase3a.py` | **PASS — 5 passed** |
| Frontend `.test.mjs` suite | **PASS — 94 passed** |
| Frontend TypeScript HTTP client test, compiled then executed | **PASS — 8 passed** |
| TypeScript `tsc --noEmit --incremental false` | **PASS** |
| Targeted/full application ESLint | **PASS WITH WARNINGS — 0 errors, 50 unused-variable warnings** |
| Full Ruff | **PASS** |
| Python syntax and benchmark fixture validation | **PASS** |
| `npm ls --depth=0` | **PASS** |
| Frontend production build | **PASS** — optimized build, TypeScript, and 11 static pages completed |
| `git diff --check` | **PASS** — line-ending notices only |
| Startup scripts PowerShell parser check | **PASS** |

The seven backend warnings are FastAPI/Starlette deprecation warnings around `HTTP_422_UNPROCESSABLE_ENTITY`. They did not fail tests. The ESLint unused-variable warnings remain to be reviewed separately.

### Runtime, API, and database checks

- A disposable backend and production frontend were started in one controlled smoke-test process. Its database URL and JWT secret were temporary overrides. The backend retained the configured Ollama/Qwen selection, but no model completion was requested.
- API health and OpenAPI succeeded. OpenAPI exposed 47 paths. Public cases and subscription plans loaded. Registration, login, `/auth/me`, authenticated session creation/restoration, guest creation/restoration, progress, and history requests succeeded.
- Production frontend root and `/dashboard`, `/courtroom`, `/performance`, `/subscription`, and `/client-consultation` returned HTTP 200. This verifies route delivery, not client-side interaction or the full route matrix.
- SQLite checks reported `integrity_check=ok` and zero foreign-key violations for `backend\courtly_demo.db` (14 tables), its verified backup (14 tables), `backend\courtly.db` (11 tables), and both RAG database files (3 tables each). The populated backend RAG index contains 13 documents and 170 chunks. The root-level RAG database is empty and was left unchanged.
- Genuine local RAG inference used the existing `intfloat/multilingual-e5-small` ONNX model. One query produced 384 finite values with unit L2 norm in 0.074 seconds. A real retrieval against a temporary copy of the persistent index returned three passages in 4.466 seconds: “Material Breach”, “Documentary Evidence and Contract Interpretation”, and “Force Majeure”. The first two were clearly related to the query. The third was adjacent freight context and may be tangential. Each result was marked synthetic educational material. This confirms execution and index compatibility, but is not a relevance benchmark or evidence of Pakistani legal authority.
- MediaPipe public WASM/JS assets matched the installed package byte-for-byte before production build. This checks packaging only, not camera inference.

### Runtime status by feature

| Area | Status | Evidence and limitation |
|---|---|---|
| Backend route registration and selected HTTP flows | **PARTIALLY VERIFIED** | 47 OpenAPI paths and selected auth/session/progress/history smoke checks passed. No exhaustive route-by-route browser test. |
| Main frontend route delivery | **PASS** | Root and five main application routes returned 200 in production runtime. Client-side workflows were not exercised. |
| Ollama/Qwen 3B inference | **BLOCKED** | Ollama preflight could not reach the configured endpoint; current final check found no 11434 listener. No Qwen inference was attempted. |
| Evaluator and saved performance report | **NOT TESTED LIVE** | Mock-backed evaluator/report regressions passed. No real model evaluation, report persistence, or PDF action was performed in this runtime check. |
| Local E5 embeddings and persistent-index retrieval | **PARTIALLY VERIFIED** | Actual ONNX query inference and retrieval from a temporary copy of the existing index succeeded. One of three results may be tangential. Results are synthetic educational sources and retrieval quality was not benchmarked. |
| Courtroom six-stage orchestration and AI roles | **PARTIALLY VERIFIED** | Backend automated role, session, objection, and orchestration regressions passed. No live AI turn was available. |
| Authentication, guest sessions, and session restoration | **PASS FOR TESTED FLOWS** | Automated suites plus disposable HTTP smoke passed. Admin and all account edge cases were not manually browser-verified. |
| All five cases, claimant/defendant choice, Free/Pro entitlements, certificates | **PARTIALLY VERIFIED** | Automated coverage and public case/plan responses passed; no complete interactive entitlement-to-certificate browser journey. |
| Microphone, Faster-Whisper transcription, editing, and controls | **BLOCKED / NOT TESTED ON DEVICE** | No microphone test or actual transcription. Installing the Python package does not prove model weights or device behavior. |
| AI TTS, audible playback, and mic/AI coordination | **NOT TESTED** | No audible runtime test. |
| Camera, real MediaPipe face/pose/hand landmarks, persistence/recovery | **BLOCKED / NOT TESTED ON DEVICE** | No webcam access through the unavailable browser helper. Asset packaging and automated lifecycle tests do not prove live landmarks. |
| Browser console, network panel, and UI interactions | **BLOCKED** | Computer-use helper failed to start twice. HTTP route checks are not browser console verification. |
| Main database integrity and backup | **PASS** | Verified backup precedes additive migration; source and backup pass integrity and FK checks. |

## Errors and remaining limitations

- **Blocking:** local Ollama was unreachable. The configured 3B model's live availability and response behavior are therefore unknown in this Phase 8A runtime. The 7B download remains under the user's separate control.
- **Blocking:** actual browser interaction and physical camera/microphone verification are unavailable in this environment. No real landmarks, transcription, TTS, or recovery behavior may be claimed.
- **Outstanding warnings:** seven backend deprecations and 50 ESLint unused-variable warnings remain. Neither is a test failure, but lint is not warning-free.
- **Coverage limit:** production smoke covered selected API flows and frontend routes. It did not run every API route or complete each of the six hearing stages with live role inference.
- **Evidence boundary:** RAG retrieved synthetic educational material. Courtly must not present it as authoritative Pakistani legal grounding.
- No stage, commit, push, reset, environment-file edit, dataset change, model retraining, or 7B download operation was performed in this phase.

## Exact startup commands

From a fresh PowerShell terminal, start the backend:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
.\backend\scripts\start_courtly_dev.ps1
```

Open a second PowerShell terminal for the frontend:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
.\scripts\start_courtly_frontend.ps1
```

The backend script intentionally refuses to start when Ollama is unreachable or the configured `qwen2.5:3b` model cannot be confirmed. Resolve that service availability before a live presentation. The frontend script also requires the backend health endpoint to respond. Both scripts refuse duplicate port ownership and leave existing processes untouched. Reload is disabled by default because the tested Windows reload handoff failed.

## Manual browser and device checklist

When Ollama is available and the browser/device environment is ready, verify these items in the running application and inspect browser console, network requests, and backend logs:

- [ ] Register, log in, refresh, restore the session, and log out. Test guest entry and its restoration separately.
- [ ] Visit dashboard, admin-only view with an authorized account, all five case dossiers, claimant and defendant choices, Free/Pro access, profile/settings, and subscription pages. Confirm denied access remains a legitimate denial.
- [ ] Create a hearing, progress through all six stages, refresh at intermediate stages, and confirm the same session and case return.
- [ ] Submit edited speech once and confirm it is saved once. Present evidence and confirm persistence and acknowledgment. Test opposing counsel, judge, witness personal-knowledge boundaries, objection/ruling flow, private client consultation, final judgment, and eligible early evaluation.
- [ ] Complete an evaluation only with real saved student evidence. Refresh and retrieve the report, check score/coverage/evidence consistency, historical comparison, presentation analysis, and Print/Save as PDF. Confirm unavailable criteria remain visibly unavailable.
- [ ] Grant microphone permission and test record, progressive transcription, edit, pause, resume, stop, cancel, and explicit submission. Confirm ongoing recording survives transcript and navigation updates.
- [ ] Grant camera permission and confirm live face/pose/hand landmarks, coordinate alignment, tracking status, temporary landmark-loss recovery, and no duplicate streams or loops. Present an exhibit and navigate transcript/sidebar while confirming the camera remains mounted.
- [ ] Confirm AI TTS is audible and does not overlap microphone capture. Inspect network and console for failures, retry behavior, unhandled exceptions, and duplicate requests.
- [ ] Exercise progress, history, report navigation, progression eligibility, and certificate safeguards with valid and ineligible cases.

## Presentation readiness decision

**Not ready to declare presentation-ready.** Automated quality gates and the selected disposable runtime smoke passed, and local RAG retrieval was genuinely exercised. Live Ollama/3B inference is blocked by the unavailable service. Browser console and physical device verification remain pending. Complete the checklist above with the intended presentation machine before relying on AI turns, transcription, camera overlays, TTS, evaluation, or certificate behavior in the presentation.

## Viva notes

### Beginner-friendly English

“We checked Courtly in the merged project folder. The backend and frontend tests passed, and we fixed outdated test data and missing database fields after saving a verified backup. We also ran the local search model and retrieved real passages from a copy of Courtly’s saved index. The app is not fully presentation-ready yet because Ollama was unavailable, so we could not test real AI courtroom answers. Camera, microphone, speech playback, and the browser console still need a live check on the presentation computer.”

### Roman Urdu

“Hum ne Courtly ko merged project folder mein check kiya. Backend aur frontend tests pass huay. Purane test data aur database ke kuch missing fields theek kiye, aur database change se pehle verified backup banaya. Local search model chala kar Courtly ke saved index ki copy se asal passages bhi retrieve kiye. App ko abhi presentation-ready nahi keh sakte kyun ke Ollama available nahi tha, is liye real AI courtroom jawab test nahi huay. Camera, microphone, speech playback aur browser console ko presentation computer par live check karna abhi baqi hai.”

