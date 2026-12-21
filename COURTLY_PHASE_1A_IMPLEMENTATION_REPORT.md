# Courtly Phase 1A — Runtime Recovery & Live Courtroom Stabilisation

**Assessment date:** 2026-12-15
**Overall status:** **INCOMPLETE** — real-model API work improved and was exercised, but the presentation backend on port 8001 was not reloaded and browser automation was unavailable.

## 1. Executive summary

The Courtly backend test suite and frontend checks pass. Real Ollama (`qwen2.5:3b`) calls were made through an isolated backend and temporary SQLite database. The Judge opening was created once; a repeated `begin` request generated no duplicate turn. A real Opposing Counsel response and Judge direction were ultimately persisted once after a bounded regeneration. An early evaluation flow had also been exercised against a temporary database: it persisted the eight rubric criteria and report idempotently without granting progression for an early-ended hearing.

The presentation runtime was left intact. Port 8001 (PID 32448) remains the existing backend, which prior inspection found stale relative to the latest source and running without reload. Its owning terminal could not be controlled safely, so it was not restarted. Port 3000 remains PID 34880. The computer-use browser host reports unavailable, so no live browser journey or browser console check is claimed. **Courtly is not certified ready for a student presentation by this work.**

## 2. Runtime inventory

| Runtime | Evidence and status |
| --- | --- |
| Active checkout | `courtly-main-merged` at the workspace path. The isolated API process was launched from this checkout's `backend` directory with `app.main:app`. |
| Frontend, port 3000 | PID 34880, previously identified as Next.js from the active merged checkout. The configured real-mode API base is `http://127.0.0.1:8001/` (`NEXT_PUBLIC_API_URL`); mock mode is disabled. It was not restarted. Current HTTP/browser rendering was not independently verified because browser automation was unavailable. |
| Presentation backend, port 8001 | PID 32448. Prior inspection identified it as stale relative to the latest backend source and without auto-reload. This turn confirmed that it still listens, but Windows process metadata access did not establish its current executable, working directory, parent, or imported module. Its terminal was not safely accessible; it was not stopped or restarted. |
| Isolated test backend, port 8010 | PID 24876, started for this task from the merged checkout using the existing Python environment. It used `%TEMP%\courtly_phase1a_20261215_api.sqlite` and a separate temporary RAG database, real Ollama settings, and the current source. It was used for API/model verification only. A graceful Ctrl+C was sent through its tool session, but port 8010 still appeared to listen afterward; it may remain active. No force termination was attempted. |
| Python environment | Existing interpreter: `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main\backend\.venv\Scripts\python.exe`; Python 3.14.7 with pytest/FastAPI/Uvicorn and backend dependencies installed. No environment or package was created or installed. |
| Ollama | `http://127.0.0.1:11434` responded, and `/api/tags` listed `qwen2.5:3b`. Real inference was observed through backend services. |
| Presentation database | Current merged-backend settings resolve SQLite to `backend/courtly_demo.db`. This turn did not open or query that file, and did not independently verify PID 32448's open database handle. |
| Ports 8000 and 8002 | Not inspected or touched during this work. |

Windows denied `Get-CimInstance` access for process metadata. `netstat` did identify listeners for 3000 (34880), 8001 (32448), and the isolated 8010 test service (24876). The browser-access host returned `Browsers: Error: The browser access host is unavailable`; no browser test was possible.

## 3. Confirmed root causes and corrections

### Stale presentation backend

The port 8001 backend predates the latest source and did not have auto-reload in the prior process inspection. It remains untouched because its owning terminal/process could not be safely controlled. This is a deployment/runtime mismatch, not a source-code defect that can be resolved by tests alone.

### Judge role and stage failures

Real Stage 0 requests previously returned a Judge HTTP 502 when the generated direction repeated opening language, directed the next turn back to the already-spoken Opposing Counsel, or blurred the speaker after Counsel. `backend/app/core/judge/prompts.py` now emphasizes the active stage, neutral bench directions, and the correct next speaker. Its validator checks stage progression, premature examination, repeated substantive directions, and Counsel-style advocacy while tolerating short conventional phrases. `backend/app/core/judge/service.py` includes the detected validation reason in its single bounded repair request and does not persist an invalid response.

### Counsel repetition and false positive behavior

Captured real Stage 0 Qwen output repeated a prior causation argument on a later, distinct student point; the validator correctly rejected the repeated answer, and the bounded repair had initially repeated it again. The prompt now identifies when causation was already addressed and directs Counsel to answer the separate materiality issue without changing the agreed deadline or inventing contract terms. The service includes a specific alternate-issue instruction on repair. Existing factual, role, and learner-copy checks remain enabled. The observed real repair then generated a distinct materiality argument and passed validation.

An existing case-specific comparison allows accurate, established facts to be repeated where necessary while continuing to compare the advocacy wording. The observed repeated argument was not dismissed as a false positive; it remained rejectable.

### Witness and evaluator

Prior isolated real inference checks found one Stage 2 Witness answer consistent with the case dossier and within the supplied testimony scope. This is a limited sample, not proof of general reliability. The evaluator was not changed in this task. A previous isolated Ollama evaluation generated and persisted eight rubric criteria, returned a retrievable report, and did not award progression for an early-ended session.

## 4. Runtime recovery actions

- Preserved the presentation processes and database; did not stop or restart 3000 or 8001.
- Ran an isolated current-source backend on 8010, from the active merged checkout, using the existing sibling virtual environment and real `qwen2.5:3b` inference.
- Verified its health endpoint returned HTTP 200 and the model was available.
- Added `backend/scripts/start_courtly_dev.ps1`. It checks for an occupied port and refuses to start instead of terminating its owner; validates Ollama/model/configuration without printing secret values; then starts Uvicorn with reload in the foreground.
- The temporary API database contains only disposable test guests/sessions created during isolated tests. `backend/courtly_demo.db`, users, sessions, scores, progress, and certificates were not modified.

## 5. Files changed for this Phase 1A work

- `backend/app/core/judge/prompts.py` — stage-aware neutral response instructions and Judge validation.
- `backend/app/core/judge/service.py` — bounded validation repair using the current stage/last speaker.
- `backend/app/core/opposing_counsel/prompts.py` — prior-argument context and distinct issue selection while preserving fact-integrity constraints.
- `backend/app/core/opposing_counsel/service.py` — targeted repair guidance when a prior argument is repeated.
- `backend/tests/test_judge.py` — regressions for repeated/procedurally misdirected Judge output and bounded repair persistence.
- `backend/tests/test_opposing_counsel.py` — observed Qwen-output regressions for repetition, distinct-issue repair, and persistence.
- `backend/scripts/start_courtly_dev.ps1` — safe, reproducible Windows startup procedure.
- `COURTLY_PHASE_1A_IMPLEMENTATION_REPORT.md` — this evidence report.

Other tracked modifications and untracked files were already present in the working tree. They were preserved; no checkout, reset, clean, stage, or commit was performed.

## 6. Real-model inference and API results

All model calls below were local Ollama inference against the temporary database. These are service/API tests, not browser evidence.

| Action | Result |
| --- | --- |
| Judge `begin` on isolated session 4 | HTTP 200; one non-empty Judge opening persisted; 10.4 seconds. Repeating `begin` generated zero turns. |
| First argument on session 4 | Learner turn and one Counsel turn were saved. Judge orchestration returned HTTP 502 due repetition/stage validation; no invalid Judge turn was written. A subsequent real Judge service call produced “The next submission belongs to the Student Advocate (learner).”, passed validation, and saved exactly one Judge turn in 1.7 seconds. |
| Next student turn, direct actual orchestrator/service on session 4 | First Counsel response repeated the earlier causation response and was rejected (13.9 seconds). One bounded repair produced a distinct materiality argument, passed validation, and persisted once (4.0 seconds). The Judge generated a neutral, correctly directed Student Advocate turn and persisted once (2.5 seconds). Final transcript roles were Judge, learner, Counsel, Judge, learner, Counsel, Judge. |
| HTTP API run on isolated session 5 | Judge opening persisted once. First post-submission orchestration request returned HTTP 502; retrying the already-saved learner turn without resubmitting it succeeded in 1.8 seconds. The final transcript contained one learner turn, one Counsel response, and the Judge opening plus one Judge response. No duplicate learner/Counsel/Judge turns were found. The HTTP retry body did not preserve the exact internal validator reason, so that request's first failure cannot be classified more precisely. |
| Stage 2 Witness | One prior real Ollama query returned testimony consistent with the dossier; repeated and cross-examination behavior was not exhaustively tested in this run. |
| Early evaluation | Prior isolated real-Ollama run generated and persisted all eight rubric criteria; report retrieval and idempotency passed; early completion did not award level progression. It was not rerun against the presentation database. |

These runs demonstrate functioning real inference and recoverability in isolated service paths, but also demonstrate that a first request can still return 502. They do not meet the requirement of an error-free, browser-verified live hearing.

## 7. Automated checks

- Full backend pytest suite, final source: **451 passed, 1 skipped, 8 warnings** (`452` collected); existing deprecation warnings only.
- Focused Judge/Counsel/orchestration/session/context/evaluation suite: **210 passed**, one warning.
- Final focused Counsel suite after the last regression update: **78 passed**, one warning.
- Frontend Node tests: **36 passed, 0 failed**.
- `npx.cmd tsc --noEmit`: passed.
- `npm.cmd run build`: passed; routes compiled successfully.
- `npm.cmd run lint`: **0 errors, 92 warnings**, mostly unused imports/variables and one hook dependency warning already present in the broader working tree.
- Ruff on the six changed Python implementation/test files: passed.
- PowerShell parser on `backend/scripts/start_courtly_dev.ps1`: passed.
- `git diff --check`: to be rerun after report creation.

Tests used the existing sibling Python environment, `PYTHONDONTWRITEBYTECODE=1`, pytest cache disabled, and temporary SQLite databases under `%TEMP%`.

## 8. Live browser verification

**BLOCKED / NOT TESTED.** The computer-use service reported the browser-access host unavailable and listed no browser tabs. No claims are made about:

- current dashboard/case preparation rendering in Chrome;
- the six-stage browser journey or active-speaker UI;
- voice/microphone permission, transcription, or speech output;
- report/history/progress persistence after browser refresh;
- certificate eligibility UI or browser console/network logs.

The frontend process is configured to call port 8001, but the browser could not verify that the running frontend and stale backend function together.

## 9. Acceptance checklist

| Criterion | Status | Evidence / remaining gap |
| --- | --- | --- |
| Correct latest backend running on intended port 8001 | **BLOCKED** | Stale PID 32448 remains. No safe terminal handle; not restarted. |
| Frontend targets intended backend | **PARTIAL** | Config points to port 8001; current browser/API integration not verified. |
| Real Ollama reachable and model installed | **PASS** | Ollama tags endpoint listed `qwen2.5:3b`; actual calls were made. |
| Judge, Counsel, Witness role behavior | **PARTIAL** | Actual Judge and Counsel service responses passed after bounded retry; one Stage 2 Witness sample passed. Browser panel attribution and broad reliability unverified. |
| Stage 0/1 interactions recover without transcript corruption | **PARTIAL** | Isolated tests and real calls show one persisted response after retry; first-call HTTP 502 occurred. |
| Witness factual boundaries | **PARTIAL** | One real response and automated regressions; not exhaustive. |
| Safe retry for invalid AI generation | **PASS (service/API scope)** | Invalid Counsel/Judge outputs were not persisted; existing saved learner turn was retried without duplication. |
| Eligible early evaluation uses real Ollama and persists report | **PASS (isolated API scope)** | Prior isolated run saved all eight criteria and report; no mock/hardcoded score. |
| Evaluation report/history survives real browser refresh | **NOT TESTED** | Browser-access host unavailable. |
| No early stage completion/progression fabricated | **PASS (isolated API/database scope)** | Early evaluation remained early-completed and did not create progress. |
| Existing presentation database/user data preserved | **PASS** | No read/write/open of `backend/courtly_demo.db` during this task; tests used temp DBs. |
| Full six-stage, case-file, and microphone journey | **NOT TESTED** | No live browser; do not treat backend tests as equivalent. |

## 10. Startup commands

Do not start a second backend while port 8001 is occupied. First use the terminal that owns the current 8001 process to stop it gracefully. If that terminal cannot be reached, identify the owner manually; the startup script below will refuse to start on an occupied port.

In PowerShell, from a new terminal:

```powershell
Set-Location 'C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend'
$env:COURTLY_PYTHON = 'C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main\backend\.venv\Scripts\python.exe'
.\scripts\start_courtly_dev.ps1 -Port 8001
```

The script uses the checkout's existing `backend/.env` and inherited settings; it does not print `LLM_API_KEY`/JWT values, create an environment, install packages, or touch the database. It checks that `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:3b`, the configured Ollama endpoint, and the model are available before starting. Keep it in the foreground and use Ctrl+C in that same terminal for a graceful stop. Start/reuse the frontend only after verifying its own port and `NEXT_PUBLIC_API_URL` configuration.

## 11. Working tree and data preservation

The active checkout was already extensively modified and had untracked files before this work. The initial status reported 144 existing changed entries. This task did not stage or commit anything, switch branches, reset, clean, delete, or revert files. Build output was generated by Next.js; no source dataset, adapter, benchmark, user account, or presentation database was edited. Temporary test records were confined to `%TEMP%` SQLite files.

## 12. Remaining blockers and next actions

1. Safely reload the latest merged backend on port 8001 from its owning terminal; do not kill PID 32448 blindly.
2. Reconfirm the actual `DATABASE_URL` file handle for that server without opening or changing user data.
3. With browser access restored, perform a fresh isolated guest journey through Stage 0, a valid Witness stage, early evaluation, report retrieval, refresh, and dashboard history/progress.
4. Resolve any observed first-request 502 based on captured role-specific validator details; bounded user retry presently recovers the isolated calls but is not equivalent to flawless inference.
5. Verify voice/microphone behavior only in a browser with explicit permission and actual transcription.

No further review phase, model training, new dataset preparation, or model replacement was started.
