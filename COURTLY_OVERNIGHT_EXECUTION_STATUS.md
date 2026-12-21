# Courtly Overnight Execution Status

**Authoritative checkout:** `courtly-main-merged`  
**Branch:** `courtly-final-presentation`  
**Started:** 2026-12-21  
**Current phase:** Final report review and morning handoff  
**Constraint:** Preserve all existing work; no Git staging/commit/push/pull/merge/reset. Do not access the sibling `courtly-main` checkout.

## Execution checklist

- [x] Verify checkout/branch, inspect RAM/GPU/disk and database table counts.
- [x] Create a verified source/config/assets backup outside this checkout and SQLite backup-API snapshots of each existing database. Check snapshot integrity and foreign keys.
- [x] Finish reading all prior phase reports and reconcile remaining requirements.
- [x] Phase 8C.3: review existing report and retain its real full/early hearing evidence without repeating long inference runs; latest complete hearing is still only 6/8.
- [x] Phase 8C.4: inspect microphone, Faster-Whisper, TTS, and MediaPipe; run the actual cached-model synthetic no-speech route check and relevant fixture regressions. Physical devices were not activated while user was asleep.
- [x] Phase 8C.5: verify account/admin/subscription/progress/certificate implementation and authorization through the full backend suite without promoting users or editing student records.
- [x] Phase 8C.6: inspect route inventory, HTTP services, report behavior, and frontend regressions; preserve the cinematic UI. No attended browser UI/console/network check was available.
- [x] Phase 8C.7: full backend/frontend tests, syntax, TypeScript, ESLint, Ruff, dependency/case checks, SQLite integrity, production build, isolated HTTP smoke, and Git diff checks completed.
- [x] Phase 8C.7B: guarded production launcher and paired owned-process shutdown created and smoke-tested on disposable database copies.
- [x] Phase 8C.8: morning startup, final engineering, demo, and 146-question English/Roman Urdu viva documents created.
- [ ] Final checklist/report refresh, identify manual morning device/browser checks, and issue three completion beeps.

## Initial findings

- Checkout path resolves to `courtly-main-merged`; branch is `courtly-final-presentation`.
- Working tree contains 300 modified/untracked entries before this task. They are user/previous-agent work and must be preserved.
- Previous Phase 8C.3 report records a real six-stage hearing but only 6/8 validated criteria; early evaluation was 2/8 and provisional. Browser, camera, microphone, MediaPipe, Whisper, and a post-fix live Judge objection sequence remain unverified.
- Phase 8C.2 retains Qwen2.5:3b for all roles; Qwen2.5:7b exceeded the safe memory budget. Do not run 7B.
- Phase 8C.1 RAG runtime was tested with local E5 and a disposable index copy; the index contains 12 synthetic teaching notes plus one international comparative article with noncommercial restrictions. It has no verified Pakistani primary-law coverage.
- `scripts/start_courtly_presentation.ps1` and its paired stop script now perform production startup, readiness checks, process ownership recording, and safe shutdown. The Windows backend creates a separate Uvicorn worker; both parent and worker ownership are tracked.
- Four SQLite files were discovered under `backend`: `courtly_demo.db`, `courtly_rag.db`, `courtly.db`, and `.browser_session.db`. Snapshot and inspect before any related tests or migration.
- WMI RAM inventory is restricted in this environment; use a non-WMI system API and `nvidia-smi` if available.
- Preflight resources: 11.71 GiB physical RAM, 4.21 GiB available; RTX 2050 4096 MiB VRAM with 3962 MiB free; C: 69.39 GiB free. `qwen2.5:3b` and `qwen2.5:7b` are installed; neither was loaded during preflight and 7B will not be used.
- Verified source/config/assets backup: `..\courtly-overnight-backups-20261221\source-verified`, 732 files / 570,571,352 bytes, SHA-256 checks found zero mismatches. Database files are in the separate `sqlite` snapshot directory. An initial slow Robocopy attempt was interrupted and retained under `source-unverified-partial`; it is not the verified backup.
- SQLite backup API snapshots were created for `courtly_demo.db`, `courtly_rag.db`, `courtly.db`, and `.browser_session.db`. Every source and snapshot matched table row counts, had `integrity_check=ok`, and had zero FK violations. `courtly.db` contains 6,359 users, 5,377 sessions, 4,148 turns, 4,608 score rows, and 175 certificates; the active demo DB contains 38 users, 62 sessions, and 246 turns; the RAG DB contains 13 documents / 170 chunks.
- Prior 8A, 8B.1, 8B.2, 8B.3, 8C.1, 8C.2, and 8C.3 reports reviewed. Cumulative known limits include missing verified Pakistani primary-law sources, partial 3B evaluator coverage, browser and physical-device checks, real Whisper speech accuracy, and several reports' older unverified live scenarios.
- Launcher smoke used disposable copies of the demo and RAG databases on ports 8014/3014: Ollama/qwen 3B preflight passed, backend health returned `status=ok`, frontend returned HTTP 200, and the paired shutdown stopped the frontend and its recorded Uvicorn worker. No user database was used.
- Production build passed in the newly created `.next-courtly-presentation` directory and generated 16 routes. Next temporarily changed `tsconfig.json`; it was restored exactly from the verified pre-build snapshot, then TypeScript passed.
- Final regression: backend **648 passed, 1 skipped, 0 failed** (234.75 s); frontend **108 passed, 0 failed**; TypeScript passed; ESLint **0 errors / 32 warnings**; Ruff passed after cleanup of 27 style findings in earlier Phase 8C.3 probe scripts; 127 Python files compiled in memory; package checks passed; all five case JSON files parsed; four SQLite databases passed integrity/FK checks; `git diff --check` passed.
- First full pytest attempt used a temporary path whose parent did not exist (591 passed and 57 setup errors). A fresh backend-local `--basetemp` rerun passed all 648 non-skipped tests. No application fix was required for that invocation error.
- First full ESLint attempt included generated Next bundle output and reported 412 generated-code errors. Added the dedicated generated-output ignore to ESLint and `.gitignore`; rerun passed with zero errors and 33 warnings, then removed the verified redundant Hook dependency, leaving 32 warnings.
- Full Ruff initially found 27 style issues in Phase 8C.3 probe scripts. Import order, unused local names, JSON parse exception scopes, and one nested context manager were corrected; full Ruff passed without changing probe request flow.
- Offline Faster-Whisper check: cached `Systran/faster-whisper-base.en` files were present. The actual authenticated `/api/v1/voice/calibrate` route ran the local CPU `base.en` model against a generated 2-second non-speech 440 Hz WAV and returned the expected 422 `No English speech was detected` in 2.86 seconds; no spoken fixture/transcript was available, and no microphone was opened. No model was downloaded. Local Windows speech synthesis failed with HRESULT `0x80045040`, so this is not English transcription accuracy evidence.

## Findings / changes / test log

| Time / phase | Work and evidence | Status / next step |
|---|---|---|
| 2026-12-21 preflight | Verified merged checkout and branch; counted 300 dirty paths. User requested no physical device activation overnight. | Preserve all existing changes. |
| 2026-12-21 safeguards | Verified source/config/assets snapshot by size and SHA-256; SQLite backup API snapshots of all four DB files passed row-count, integrity, and FK comparison. Captured initial table counts and local resource inventory. | Safe to continue with isolated testing. |
| 2026-12-21 8C.3/8C.4 review | Reviewed cumulative reports; verified offline base.en model inference on non-speech fixture and expected no-speech recovery without touching physical hardware. | Phase 8C.3 success evidence stands; complete evaluator/browser/device checks remain pending. Continue fixture-based multimedia and account/application audit. |
| 2026-12-21 8C.5-8C.7 | Full backend 648/1 skipped, frontend 108/0, TypeScript and full Ruff passed. Full ESLint passed with 0 errors/32 warnings after excluding generated build output and removing one redundant Hook dependency. Final production build generated 16 routes. Four databases and five case JSONs verified. | Automated/runtime gates passed; browser and physical-device acceptance is still pending. |
| 2026-12-21 8C.7B | Production launcher ran with database copies on ports 8014/3014; actual backend readiness and frontend HTTP 200 verified; paired stop returned both ports to stopped state. | Use the launcher from the merged checkout for the presentation. |
| 2026-12-21 8C.8 | Created morning start, final engineering, live demo, and 146-question bilingual viva documents. | Read the morning checklist and use only documented evidence claims. |

## Cumulative outstanding verification

- Live browser UI, visual interactions, browser console, and network inspection remain pending because the browser bridge was unavailable.
- Attended morning device checks: real microphone recording/transcription, webcam, real MediaPipe face/pose/hand inference, tracking recovery, and audible TTS. No physical device was activated unattended.
- Reliable complete eight-criterion evaluator result; current Qwen2.5:3b honest fallback remains partial.
- Post-fix real objection adjudication and any remaining multi-stage/client-side scenarios not covered by existing reports.
- Legal source provenance and rights review for any primary-law retrieval claims. The indexed comparative article has noncommercial restrictions; do not use it for commercial training or claim it is Pakistani law.
- Existing full ESLint has 32 warnings (mostly unused imports/values in legacy UI/mock/service files) despite zero errors; review in a separate cleanup rather than hiding diagnostics.

- No password-reset route exists. The UI now says recovery is not configured instead of claiming an email was sent; a focused regression covers this behavior.
- Final production build after the password-recovery correction passed and generated 16 routes. Repeated launcher smoke passed read-only app/RAG database checks, backend health, and frontend HTTP 200 on isolated database copies; paired shutdown stopped both owned server processes.
