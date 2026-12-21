# Courtly Safe Consolidation Report

**Date:** 2026-12-20  
**Authoritative application checkout:** `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged`  
**Preservation location:** `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-checkout-preservation-20261220`

## Work completed

The merged checkout remains the sole application development base. No source implementation, database, branch, commit, or running process was replaced or reset. A selective comparison found no missing cinematic artwork to transfer: both required image files are already present in the merged checkout at the paths used by the UI, and their SHA-256 hashes match the original checkout. No application files needed copying.

Both complete checkout trees were copied to the external preservation location. Reinstallable dependency folders, framework/build caches, Python bytecode caches, and SQLite files were excluded from those tree copies; the two source directories remain untouched. Robocopy completed both final copy runs with exit code 0 after excluding inaccessible generated pytest scratch directories. Environment files were included in the local preservation copy; no values were printed or added to this report. Backup encryption and ACL hardening were not assessed.

## Backup and manifest verification

- Git branch, HEAD and dirty working-tree snapshots are in `git-state-A.json` and `git-state-B.json`.
- The SQLite API backup script and results are in `sqlite_backup.py` and `database-backup-manifest.json`.
- Ten identified application, demonstration and RAG SQLite databases were backed up through SQLite's backup API. All ten destination snapshots passed `PRAGMA integrity_check` with `ok`; each has a recorded SHA-256 hash. Source databases were not modified.
- The organized research manifest and README are in `research-archive/manifest.json` and `research-archive/README.md`. They cover `ml/courtly_v3` and `data/legal_sources` from Directory A: 516 retained files totaling 975,461,723 bytes. Every retained file matched its external copy by SHA-256. Eight generated `.pyc` files were excluded.
- No backup archive was copied back into either checkout. No SQLite databases were merged.

## Preserved unique research and legal sources

The research archive preserves training, validation and benchmark data, notebooks, QLoRA/model artifacts, configurations, reports, logs, documentation and scripts under `ml/courtly_v3`, alongside original legal-source files and processing artifacts under `data/legal_sources`. The full file-by-file list, source-relative path, size, source hash and backup hash are in the manifest. No adapter was activated and no model was trained.

## Cinematic UI and asset paths

Confirmed files in the merged checkout:

- `public/assets/courtroom/environments/commercial-courtroom.png` (1,924,377 bytes; SHA-256 `A8AC40A5B0C286FBDCF96C0C61DEE66162EF8B9D24D48FEF479B66FBCEF5A697`)
- `public/assets/courtroom/characters/client-representative.png` (2,562,476 bytes; SHA-256 `D135998EB0446231B39FFD154804064A656D52AB167CADAB519474ED90F9CF1F`)
- `public/mediapipe/models/face_landmarker.task`
- `public/mediapipe/models/pose_landmarker_lite.task`
- `public/mediapipe/wasm/vision_wasm_internal.js`, `vision_wasm_internal.wasm`, `vision_wasm_module_internal.js`, and `vision_wasm_module_internal.wasm`
- `src/app/courtroom/page.tsx`, `src/app/globals.css`, and persistent `src/components/courtroom/PresentationAnalysis.tsx`

The page references the walnut scene and client portrait at the confirmed paths. The layout source includes the toolbar, scene, participant labels, transcript, webcam analysis, case content and interaction controls. Source inspection and asset hashes confirm paths and files; this is not a visual browser review. Camera, microphone and real landmark inference were not exercised.

## Database selection and configuration

The intended presentation database is `backend/courtly_demo.db`. It passes integrity check and currently contains five cases, 37 users, 58 sessions, and the `user_subscriptions`, `client_consultation_exchanges`, and `session_criterion_assessments` tables. Its consistent external snapshot is `db-backups/B__backend__courtly_demo.db`. Other database files were preserved independently; no historical account data was imported.

`backend/.env` contains the requested demo DB, Ollama provider and Qwen model configuration, and the local Ollama tags endpoint lists `qwen2.5:3b`. Secrets were not printed. This confirms the intended local file values and model availability, but not the effective settings loaded by the live backend: the merged checkout has no `.venv` at its root or under `backend`, the available global Python 3.12 lacks `pydantic` and `faster_whisper`, and process command-line/current-directory inspection is unavailable. Thus I cannot confirm the live backend's database connection or effective settings. If the live process points elsewhere, no configuration was changed; investigate it before changing runtime state.

The Faster-Whisper implementation uses `base.en`, and a corresponding local cache directory exists. The dependency is unavailable in the inspected global Python environment, so transcription readiness in the intended merged Python environment remains unverified. E5 ONNX assets exist under `backend/models/multilingual-e5-small`; model inference was not run.

## Git safety and strategy

Directory B remains detached at `1c3daae8ec3370fc49207bc412014f60bc08a4d6` with extensive pre-existing uncommitted work. Directory A remains on `backend` at `daf6af006951da761645784bc7f1ae70c9008576` with its pre-existing dirty work. Snapshots are outside both repositories. Nothing was staged, committed, pushed, reset, cleaned, merged, or checked out. `git diff --check` completed without whitespace errors; it emitted line-ending and inaccessible global-ignore warnings.

For later version control, preserve both originals and use a new worktree/branch based on B after confirming the backups and database ownership. Review the three A-only and four B-only commits and port only explicitly selected work. Do not switch or merge the current dirty checkouts in place.

## Focused verification

- MediaPipe logging, camera lifecycle, and session restoration frontend tests: **18 passed, 0 failed** (`node --test` on the three focused test files).
- TypeScript: `tsc --noEmit` **passed**.
- Targeted ESLint for courtroom page, presentation component and MediaPipe lifecycle/logging modules: **passed**.
- `git diff --check`: **passed**, with line-ending/global-ignore warnings noted above.
- Database backup integrity: **10/10 passed**.
- Research/legal SHA-256 source-to-backup matching: **516/516 passed**.
- Asset integrity: both referenced cinematic images exist and match A by SHA-256.
- Existing endpoints: frontend port 3000 and backend port 8001 returned HTTP 200. The live frontend served the MediaPipe face model; this does not prove camera inference or loaded application configuration.
- No production build, audio/camera test, actual landmark inference, Faster-Whisper transcription, or live Ollama completion was run.

## Startup commands

From the merged checkout, use separate PowerShell terminals.

Backend (from `courtly-main-merged\backend`):

```powershell
python scripts/check_courtly_dev_config.py
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

Frontend (from `courtly-main-merged`):

```powershell
$env:NEXT_PUBLIC_COURTLY_API_PORT = "8001"
npm.cmd run dev -- --port 3000
```

The frontend command uses the project's documented script and MediaPipe asset pre-hook. The backend command requires the merged checkout's Python environment to be available. It is currently absent; the global Python environment cannot import the backend dependencies, so the backend startup command was not run. I did not create an environment or install packages. The backend README documents venv creation and dependency setup if the owner chooses to restore it.

## Remaining defects and limitations

1. No Python virtual environment is present in the merged checkout; the inspected global Python lacks `pydantic` and Faster-Whisper. Do not claim the backend dependency setup or speech transcription is ready until the intended venv is restored and checked.
2. The actual live backend process's working directory, loaded environment and connected DB could not be confirmed. `backend/.env` points at the intended demo configuration, but that does not prove the currently running process loaded it.
3. Browser camera/microphone permissions, actual face/pose landmarks, landmark recovery, live transcription and real Ollama responses remain unverified.
4. The cinematic assets and references are present and hash-matched, but no live visual browser inspection was performed.
5. The external backup folder is local and includes environment files; report content contains no secret values. Encryption and ACL restrictions were not verified.

**Result:** The merged checkout remains authoritative, the unique research/legal assets and all identified databases have verified preservation copies outside both checkouts, cinematic image references resolve, and focused frontend checks pass. No model, database, Git history, or application integration was replaced.
