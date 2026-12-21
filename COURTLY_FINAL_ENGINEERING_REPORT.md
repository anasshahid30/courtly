# Courtly — Final Engineering Report

**Checkout:** `courtly-main-merged`  
**Branch:** `courtly-final-presentation`  
**Date:** 2026-12-21  
**Final readiness:** **READY WITH DOCUMENTED LIMITATIONS**

## Scope and outcome

The overnight pass preserved the existing cinematic UI and application work. It reviewed the completed Phase 8C.3 hearing evidence, exercised the local Whisper no-speech path, ran the final regression gate, built the production frontend, and added a production launcher with ownership-checked shutdown. No Phase 9 work, evaluator-policy change, 7B inference, student-record edit, model download, UI redesign, Git staging, or Git commit was performed.

## Architecture

- **Frontend:** Next.js 16.4.6, React 19, TypeScript, and client components. The production site contains the root, dashboard, courtroom, history, progress, performance, certificates, profile, subscription, client consultation, admin, workspace, and API test routes. The cinematic courtroom remains the current presentation UI.
- **Backend:** FastAPI with SQLAlchemy, bearer-token authentication, route-level ownership/role checks, a configured SQLite demo database, and a separate SQLite RAG store. The API exposes sessions, orchestration, exhibits, objections, reports, profiles, subscriptions, certificates, admin tools, consultation, voice, and retrieval routes.
- **AI roles:** Ollama with `qwen2.5:3b` for Judge, Opposing Counsel, Witness, AI Client, and Evaluator under current configuration. `LLM_EVALUATOR_MODEL` is unset and inherits the default. Qwen 2.5 7B did not complete its frozen evaluator benchmark within the available RAM safety limit. The application retains partial evaluation and backend validation.
- **Retrieval:** Local multilingual E5 embeddings through ONNX Runtime, with a SQLite vector store and hybrid semantic/lexical retrieval. Existing Phase 8C.1 tests and report record retrieval/context integration. The index contains 12 synthetic teaching notes and one international comparative article whose noncommercial restrictions must be respected. It does not establish authoritative Pakistani-law grounding.
- **Speech and vision:** Faster-Whisper `base.en` is configured for local CPU int8 transcription. Browser speech output uses the browser speech synthesis API. MediaPipe Face, Pose, and Hand Landmarker assets are local; actual inference gates and overlays exist in the courtroom. Device-dependent operation needs the attended checks listed below.
- **Assessment:** The server resolves canonical criterion IDs and saved evidence, validates model results, calculates the weighted percentage, persists assessments, and protects progression/certificate eligibility. Missing criteria remain unavailable in honest partial reports.

## Final verification results

| Check | Result |
| --- | --- |
| Full backend pytest suite, corrected fresh basetemp | **648 passed, 1 skipped, 0 failed**, 234.75 s |
| Frontend Node regression suite (`*.test.mjs`) | **108 passed, 0 failed** |
| TypeScript (`npx.cmd tsc --noEmit --incremental false`) | **Passed** |
| Full ESLint (`npm.cmd run lint`) | **0 errors, 32 warnings**; generated production output is now excluded explicitly |
| Full Ruff (`backend`, global installed Ruff CLI) | **Passed** after correcting 27 style findings in four earlier Phase 8C.3 probe scripts |
| Python syntax | **127 app/test/script files compiled in memory**; no `.pyc` files written |
| Dependency checks | `pip check` and `npm ls --depth=0 --omit=optional` passed |
| Case JSON inventory | **5/5** case files parsed; levels 1–5 identified |
| SQLite integrity and FK checks | **4/4** databases reported `integrity_check=ok`, 0 FK violations |
| Production build | **Passed after final frontend corrections**; 16 static routes generated into `.next-courtly-presentation` |
| Live local launcher smoke | Read-only app/RAG DB preflight passed; backend health returned `{"status":"ok"}`; Courtly page returned HTTP 200 using disposable main/RAG DB copies; paired shutdown stopped owned services |
| Git whitespace check | `git diff --check` passed; Git printed existing LF-to-CRLF notices |

The first full pytest attempt reported 57 setup errors because its temporary parent directory did not exist; 591 tests passed in that attempt. Correcting the pytest base to a fresh path under `backend` produced the clean full-suite result above. The final pytest run emitted six FastAPI/Starlette HTTP 422 deprecation warnings and one non-fatal pytest cache permission warning. It did not fail any application test.

The first full ESLint run analyzed Next's generated `.next-courtly-presentation` bundles because that dedicated output directory was absent from the ignore list. The root cause was generated files being linted as source. `.next-courtly-presentation/**` is now excluded in both ESLint and Git ignore rules; the rerun passed with zero errors. The remaining 32 warnings are unused imports/values and legacy mock/service parameters. They are not runtime failures and were not hidden or waived.

Full Ruff initially found import formatting, unused locals, overly broad JSON parse exception handling, and nested context-manager style in previous Phase 8C.3 probe scripts. Those diagnostics were corrected without changing request flow; the complete backend Ruff rerun passed. The backend virtual environment itself does not contain Ruff; the preinstalled Python 3.14 Ruff executable was used, so no dependency was downloaded.

Next automatically added the dedicated build's generated type paths to `tsconfig.json`. After the build, `tsconfig.json` was restored exactly from the verified pre-build snapshot, preserving the prior working-tree state. TypeScript passed against that restored config.

## Runtime evidence

### Courtroom and evaluation

The Phase 8C.3 report records a genuine synthetic six-stage Nova Systems v. Solis Logistics hearing using Ollama/Qwen 3B. It reached judgment and persisted a partial evaluation with **6/8** criteria. The earlier early-ended run yielded **2/8** provisional coverage. The full report is not an accepted complete rubric result. Do not describe its weighted number as a fully assessed percentage or claim the evaluator passed an all-eight-criteria benchmark.

The 3B model has demonstrated real generation in that hearing, but remains inconsistent in criterion coverage and has a documented explanation-grounding limitation. The 7B candidate is not selected; it exhausted the memory safety margin before completing an evaluator scenario in Phase 8C.2. No 7B model was loaded during this pass.

### Whisper, TTS, and MediaPipe

The cached local Faster-Whisper `base.en` model was genuinely loaded and called through `/api/v1/voice/calibrate` with a generated two-second 440 Hz non-speech WAV on a disposable database. It returned the expected HTTP 422 message, “No English speech was detected in the recording,” in 2.86 seconds. This confirms model startup and the no-speech error path only. No suitable non-private speech fixture was available. Local Windows speech synthesis could not generate a fixture, and no physical microphone, speaker, or camera was used while the user was asleep.

Automated tests passed for audio capture state, audio segmentation/deduplication, microphone cleanup, speech queue errors, camera gates, MediaPipe logging-filter scope, landmark coordinate projection, alignment, stale tracking, landmark loss/recovery, and coverage calculations. These mocked/focused tests do not prove real device inference. Actual browser console, network, camera frames, landmark overlays, English transcription, and audible playback remain pending.

### Production launcher

The launcher was run from the merged checkout on isolated copies of `courtly_demo.db` and `courtly_rag.db` using ports 8014/3014. Its real configuration check found Ollama and `qwen2.5:3b`; backend health and the frontend route responded. The Windows virtual-environment Python process spawned a separate Uvicorn worker, so the launcher now records the worker PID from its dedicated startup log along with executable path/start time. The matching shutdown verified the listening PID and recorded identity, stopped the frontend and backend worker, and left no listeners. No unrelated process was stopped.

## Data protection and database state

Before tests, verified SHA-256 source/config/assets copies and SQLite backup-API snapshots were created outside the application checkout. The source copy covered 732 files / 570,571,352 bytes with zero SHA mismatch; all four SQLite snapshot integrity/FK checks passed. Final read-only checks still show:

- Demo database: 38 users, 62 sessions, 246 turns; 16 criterion assessment rows and 70 score rows.
- RAG database: 13 documents and 170 chunks.
- Legacy `courtly.db`: 6,359 users, 5,377 sessions, 4,148 turns, 4,608 score rows, and 175 certificates.
- Browser session database: one user and five progress rows, no hearings.

Counts match the overnight preflight inventory. Full tests and launcher smoke used disposable/isolated database contexts; no existing student record was intentionally edited.

## Defects corrected

1. Full ESLint treated the new dedicated production build directory as source and produced thousands of generated-bundle diagnostics. Added exact build-output ignore entries, then reran: **0 lint errors**.
2. The launcher initially recorded only the venv Python parent; on Windows, Uvicorn reported a separate listener worker. Added worker identity recording and safe paired-shutdown handling; tested start, HTTP readiness, and shutdown.
3. Full Ruff identified 27 style defects in Phase 8C.3 synthetic probe scripts. Corrected safe import formatting, unused names, broad JSON decoding catches, and context management; full Ruff passed.
4. The first full pytest invocation used a nonexistent temporary parent. Re-ran with a fresh backend-local pytest base; all 648 non-skipped tests passed.
5. The login dialog claimed password-reset instructions had been sent, but no backend reset endpoint exists. It now reports that recovery is unconfigured; a focused regression test covers the message. The redundant courtroom Hook dependency was removed and the frontend gate rerun.

No evaluator scoring policy, official weights, thresholds, evidence rules, case facts, subscription rules, or certificate policy changed.

## Readiness and remaining limitations

**READY WITH DOCUMENTED LIMITATIONS** for an attended presentation that uses typed input as a fallback and clearly labels partial evaluation. The following are not verified and must not be claimed as live-tested:

- Real camera and microphone access, real MediaPipe face/pose/hand outputs, and recovery on actual hardware.
- Accurate English speech transcription from a real spoken sentence.
- Audible browser AI voice playback.
- Live browser interaction, browser console inspection, and complete network-panel review; the browser bridge was unavailable.
- Reliable complete eight-criterion evaluation; latest documented real 3B full hearing was 6/8.
- Password recovery is not implemented; the login UI now explains this instead of claiming an email was sent.
- A freshly repeated real post-fix objection ruling sequence.
- Verified authoritative Pakistani primary-law corpus coverage. Courtly is an educational practice tool, not legal advice.

Use `COURTLY_MORNING_START_HERE.md` for the startup procedure and attended device checks. Use `COURTLY_LIVE_DEMONSTRATION_SCRIPT.md` for a factual, non-scripted-score presentation.

