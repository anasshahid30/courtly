# Courtly Final Stabilisation Report

**Date:** 19 December 2026  
**Checkout:** `courtly-main-merged`

## Result

Automated checks are green after correcting stale test assumptions and lint errors. The live app is **not ready for a verified end-to-end demonstration**: port 8001 is serving an API that does not match the current merged source, and browser verification was unavailable. No student sessions, scores, progress, or source database contents were changed.

## Confirmed findings and limited fixes

- Fixed one JSX lint error by escaping the apostrophe in the Client Consultation empty state.
- Updated the evaluator RAG tests to supply the current two four-criterion response groups and to assert the current retrieved-reference wording. The evaluator implementation was not changed.
- Updated the guest access test to check denial for Level 3. The current Free plan intentionally permits Levels 1–2; the prior Level 2 denial expectation was stale.
- Applied targeted Ruff import/style fixes and moved fake audio stream lists to per-instance test setup. No AI, scoring, subscription, or presentation behavior was changed.

## Automated verification

| Check | Result |
|---|---|
| Backend suite, existing Python environment | **605 passed, 1 skipped**, 7 warnings |
| Frontend Node tests | **67 passed**, 15 test files |
| TypeScript | **Passed** (`tsc --noEmit --incremental false`) |
| ESLint | **0 errors**, 66 existing warnings |
| Ruff (`app tests`) | **Passed** |
| Python dependency check | **Passed**, no broken requirements |
| Node dependencies | **Passed**; Node 24.21.0, Next 16.4.6, React 19.3.0, MediaPipe Tasks Vision 1.4.0 |
| `git diff --check` | **Passed**; Git printed line-ending and global-ignore permission warnings only |

The first backend run used Windows’ inaccessible default pytest temp directory. The final runs used unique temp directories outside the repository and completed normally. A production Next build was not run because the existing Next dev server is using `.next/dev`; building into the same output directory could disrupt it.

## Live runtime evidence

- Port **3000** responds HTTP 200; listener PID **43400** is `node.exe` at `C:\Program Files\nodejs\node.exe`.
- Port **8001** responds HTTP 200 at `/api/v1/health`; listener PID **38736** is `python.exe` at `C:\Users\Hajra Shahbaz\AppData\Local\Programs\Python\Python314\python.exe`.
- `Get-CimInstance Win32_Process` returned **Access denied**. Parent PIDs, command lines, working directories, imported modules, and owning terminals could not be established. Do not assume either listener belongs to this checkout.
- The live API returns five simulation records, including the existing Nova Systems Level 1 case. Its OpenAPI document has 43 paths and **does not expose** `/api/v1/subscriptions/plans` or the voice transcription route. The live subscription-plan request returns **404**. The current merged source registers both routers in `backend/app/main.py` (lines 46 and 51). This confirms that the API currently served on 8001 does not match the current merged route set; whether it is stale code or another checkout cannot be established from available process metadata.
- The frontend source defaults its local API port to **8001** in `src/services/http/client.ts:58`; an effective process-level override could not be checked.
- The active checkout’s backend config checker passes with Ollama, model `qwen2.5:3b`, and endpoint `http://127.0.0.1:11434/v1`. Ollama is reachable and reports the configured model installed. **No inference was run in this stabilization pass.** A prior disposable evaluation attempt reported in the preceding work failed rubric-schema validation; actual AI scoring is therefore still unverified.

## Database and AI data status

- Configured student DB: `backend/courtly_demo.db`. Read-only SQLite `quick_check` returned `ok`.
- That DB does not contain the `user_subscriptions` table defined by the current source. The current source creates its declared tables at startup, but the live process’s DB target is unknown. This is another reason not to claim the running backend matches the checkout. No migration or startup was triggered during this audit.
- A SQLite backup-API backup was created outside the repository and passed `integrity_check`:  
  `C:\Users\Hajra Shahbaz\.codex\visualizations\2026\12\09\01a25b50-3f45-7432-8972-397142d807b1\courtly_demo_pre_phase8_20261219_094234_0a921252.sqlite`
- Local RAG DB `backend/courtly_rag.db` passed read-only `integrity_check`; it contains **13 documents and 170 chunks**. The live RAG status endpoint returned 401 without authentication, so the running process’s active retrieval state was not confirmed.
- Faster-Whisper and PyAV packages are installed. MediaPipe frontend dependency is present. Unit tests cover request/recording logic and landmark aggregation; no real microphone, camera, model asset, or speech-recognition browser session was verified.

## Browser and demonstration status

**Not verified.** The Windows Computer Use helper failed to start with `The system cannot find the path specified`. No browser navigation, login, guest creation, permission prompt, session, transcript, evaluation, or report request was made. The live server was not stopped or restarted.

The five-case simulation list is visible through the API, but live subscription access, voice transcription, authenticated dashboard/history, courtroom interaction, persisted evaluation, and certificate flows remain unverified on the running services. Do not present these as browser-tested.

## Files changed by this stabilization pass

- `src/app/client-consultation/page.tsx`
- `backend/app/core/client_consultation.py`
- `backend/app/core/whisper_transcription.py`
- `backend/app/main.py`
- `backend/app/routes/voice.py`
- `backend/tests/test_licensed_secondary_rag.py`
- `backend/tests/test_rag_phase3a.py`
- `backend/tests/test_trial.py`
- `backend/tests/test_voice_transcription.py`

The worktree already contained substantial modifications and untracked work. Those were preserved; no Git staging, commit, reset, branch change, or cleanup was performed. No production database, account, session, model, or evaluation record was modified.

## Safe reload instructions

The repository’s startup script refuses to start if port 8001 is occupied. Since the current listener’s owning terminal could not be identified, first stop it gracefully with **Ctrl+C in the terminal that owns PID 38736**. Do not kill it by process name. Then, in a fresh PowerShell terminal:

```powershell
Set-Location 'C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend'
.\scripts\start_courtly_dev.ps1 -Port 8001
```

The script selects an existing environment, checks the real-mode configuration and Ollama model, and starts the merged checkout. It does not install dependencies. Startup imports the app, runs its schema creation/seed path, and can change the database schema; the external backup above is available if that startup is authorized. Confirm `/api/v1/subscriptions/plans` and the voice route appear in `/openapi.json` before relying on them. Port 3000 already responds, so do not restart the frontend unless its owning terminal is identified and a restart is necessary.

## Remaining blockers

1. Identify and safely reload the port 8001 process from the merged checkout; current route evidence shows a source/runtime mismatch.
2. Resolve the missing `user_subscriptions` table for the configured DB through the normal backed-up startup path.
3. Re-run one actual Ollama evaluation only after the intended backend is loaded; current AI scoring has no successful inference evidence in this pass.
4. Repeat the real browser journey, microphone permission/transcription, and optional camera checks. These were not verified here.
