# Courtly Two-Checkout Comparison and Consolidation Audit

**Audit date:** 2026-12-20 (Asia/Karachi)  
**Scope:** Read-only comparison of `courtly-main` (Directory A) and `courtly-main-merged` (Directory B). This report is the only intended write. No consolidation, database mutation, Git mutation, or process restart was performed.

## Executive summary

Use **Directory B (`courtly-main-merged`) as the authoritative application checkout** for any future integration. It contains the more complete current application integrations: Faster-Whisper, MediaPipe Face/Pose tracking and local assets, session restoration, client consultation, subscription entitlements, role-specific AI integrations, five case dossiers, and the richer RAG setup. Live checks also showed that the frontend on port 3000 serves B's MediaPipe model and the backend on port 8001 exposes B's route set. Process command lines/current directories could not be inspected, so those are strong source fingerprints rather than PID-to-checkout proof.

Directory A contains substantial unique ML and legal-source work (451 files / about 881 MB under `ml/courtly_v3`; 73 legal-source files / about 95 MB under `data/legal_sources`), plus its own cinematic UI changes. Preserve and review these as independent work. Do not replace B with A or copy either SQLite database over the other. Both working trees are dirty, and database schemas and aggregate records differ.

This audit does not authorize consolidation. The proposed sequence is in [Recommended consolidation plan](#recommended-consolidation-plan); wait for explicit approval before executing it.

## Git and working tree comparison

| Item | Directory A: `courtly-main` | Directory B: `courtly-main-merged` |
|---|---|---|
| HEAD | `daf6af006951da761645784bc7f1ae70c9008576` | `1c3daae8ec3370fc49207bc412014f60bc08a4d6` |
| Branch/state | `backend`, tracking `origin2/backend` and `origin/backend` | Detached at `origin2/main` |
| Common base | `c6f1aae2d623beb5a9ced1a5b7c2dbb102fdcfe9` | same |
| Unique commits from merge base | 3 | 4 |
| Tracked modified files | 2 | 166 |
| Untracked files | 446 | 281 |

Remote names/URLs are the same in both clones: `origin` points to `hajrashahbaz18-hue/courtly.git`; `origin2` points to `anasshahid30/courtly.git`. No fetch, checkout, staging, or commit was performed. Directory B has especially extensive uncommitted changes; preserve its complete status, tracked diff, and untracked files before any future operation. Directory A's unique model/source assets are also untracked/working-tree content and need preservation.

## Feature comparison

Statuses describe source evidence, not a claim that every feature was exercised live. “Integrated” does not prove an external model/provider is currently available or selected.

| Area | Directory A | Directory B | Evidence / consolidation note |
|---|---|---|---|
| Core courtroom and stage flow | Partially implemented | Fully implemented in source | B has the newer integrated courtroom page and API flows. Preserve its state management and contracts. |
| Authentication and guest sessions | Partially implemented | Fully implemented in source | Both have auth backend support; B includes richer auth/session flow and guest/session restoration coverage. |
| Session restoration and dashboard | Partially implemented | Fully implemented in source | B includes `src/app/courtroom/session-restoration.mjs` and associated test coverage. |
| Playable case difficulty levels | Partial case inventory (1 dossier in A's `backend/app/data/cases`) | Five dossiers and playable-level coverage | B includes `contract_breach_demo.json` and Level 2–5 cases; preserve all five. Both expose a five-level structure in source. |
| Evidence, objections, certificates, progress | Implemented, earlier integration | Implemented, newer integration | Both have these concepts; B additionally integrates current UI/API flows. Keep B contracts and compare schemas before data migration. |
| Judge, opposing counsel, witness AI | Integrated/configurable, earlier | More complete role-specific integration | Both support provider configuration. B adds role-specific model settings/prompts and newer orchestration. Defaults are mock; real provider execution was not verified. |
| AI Client consultation | Missing or partial | Implemented | B has client consultation modules/routes and database table. |
| Evaluation, rubric and early evaluation | Earlier evaluator work present | Newer evaluation/criterion assessment and retry paths | A has unique Phase 9 research/evaluation work; B has current evaluation route/assessment flow. Preserve both and reconcile deliberately. |
| Faster-Whisper transcription | Missing | Implemented in source | B adds `faster-whisper==1.2.1`, voice route/transcription service, editable submission flow and duration checks. Runtime transcription was not exercised. |
| Microphone recording and audio playback | Partial/earlier | Integrated in source | B has recording, speech-input and audio playback modules. Browser permission/device operation was not verified. |
| MediaPipe Face/Pose | Missing real inference integration | Implemented in source with local model/WASM assets | B has `PresentationAnalysis.tsx`, presentation analysis/camera modules and regression tests. Live landmark inference was not performed in this audit. |
| Real landmark overlays and recovery | Missing or simulated camera presentation | Implemented in source | B is wired to MediaPipe landmarks and persistent camera lifecycle. No camera permissions or live landmark results were verified here. |
| XNNPACK informational log correction | Missing | Implemented in source | B has `mediapipe-logging.mjs` and focused tests. This audit did not recreate the console issue. |
| Subscription entitlements and expiry | Missing | Implemented in source | B has subscription service/routes, model, UI and demo activation/admin flows. |
| RAG and legal corpus | Phase 8 implementation; mock embedding default, 90 chunks in backend RAG DB | Local ONNX E5 configuration; 170 chunks in backend RAG DB | B's configured default is `local_onnx`; A's default is `mock`. Model folder exists in B, but model inference/availability was not verified. A has much larger unique legal-source and ML assets. |
| Cinematic courtroom UI | Original cinematic implementation and generated art in A | Cinematic visual layer integrated with B's functional page and MediaPipe panel | Both contain cinematic work. B's `page.tsx` and `globals.css` are heavily modified. `public/assets/courtroom` did not list image files in the inspected path; confirm exact asset locations and quality during approved consolidation. Do not overwrite B's page/styles wholesale. |
| Performance graphs/reports | Phase 9 reports and model research | Additional Phase 1/3A and browser/evaluation reports | Preserve reports as evidence; verify provenance and reproducibility before treating figures as measured performance. |

### Unique work to preserve

**Directory A:** `ml/courtly_v3` (451 files, approximately 881 MB), `data/legal_sources` (73 files, approximately 95 MB), Phase 9 reports/research, and its original cinematic UI/artwork. Inspect licenses, provenance, model weights, and generated asset paths before transfer.

**Directory B:** Faster-Whisper service and dependency; MediaPipe Face/Pose, local model/WASM files, logging correction and camera lifecycle; five playable case files; client consultation; subscription/entitlement flows; session restoration; richer role-specific AI configuration; local ONNX E5 RAG and populated RAG index; current integrated cinematic UI and related regression tests/reports.

Both configurations default the general LLM provider to `mock`; Qwen/Ollama/OpenAI-compatible providers are options in source/configuration. Neither checkout's active real-model inference was established by this audit. No models were retrained.

## Database comparison (read-only)

Every queried database passed SQLite `integrity_check` with result `ok`. Counts below are aggregate table counts only; no account/session records or secrets were read or included. Multiple database files exist, and local counts are not proof of production ownership.

| Checkout / file | Cases | Users | Sessions | Turns | Certificates | Progress | Evidence | Objections | Scores | Client exchanges | Criterion assessments | Subscriptions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A `backend/courtly.db` | 4 | 6,539 | 5,557 | 4,360 | 175 | 26,250 | 202 | 699 | 4,608 | — | — | — |
| B `backend/courtly_demo.db` | 5 | 37 | 58 | 236 | 0 | 12 | 18 | 0 | 64 | present | 8 | 0 |
| B `backend/courtly.db` | 4 | 6,359 | 5,377 | 4,148 | 175 | 25,440 | 199 | 681 | 4,608 | — | — | — |
| A `backend/courtly_rag.db` | — | — | — | — | — | — | — | — | — | — | — | 90 chunks / 12 docs |
| B `backend/courtly_rag.db` | — | — | — | — | — | — | — | — | — | — | — | 170 chunks / 13 docs |
| A root `courtly_rag.db` | — | — | — | — | — | — | — | — | — | — | — | 0 chunks / 0 docs |
| B root `courtly_rag.db` | — | — | — | — | — | — | — | — | — | — | — | 0 chunks / 0 docs |

Additional queried artifacts: A's `backend/courtly_backup_before_merge.db` passed integrity check and has 3 cases, 774 users, 439 sessions, 69 turns, 64 certificates and 3,280 progress rows (no evidence table). A also has phase/test scratch databases; these are test artifacts, not candidates for production merge. B has `backend/backups/courtly_demo_20261219_013841.db` (360,448 bytes). B's `phase7c-import-only.sqlite` passed integrity check and contains five case definitions but zero users/sessions. A root `courtly.db` is a separate smaller database (3 cases, 249 users, 219 sessions); it is not the configured backend default.

A's backend config/example default is `sqlite:///./courtly.db`; B's is `sqlite:///./courtly_demo.db`. The expected default files exist under each `backend` directory. Effective `.env` overrides, process working directory, and the actual database connected by the live backend could not be proven without reading environment values or process command lines; those values were intentionally not inspected. B's demo DB has the newer feature tables and five-case data, while the large `courtly.db` snapshots have materially different totals. The canonical user/data source remains an unresolved owner decision. Never resolve this by copying one DB over another.

## Running application evidence

- `http://localhost:3000` returned HTTP 200.
- `http://localhost:8001` returned HTTP 200.
- Port 3000's server returned B's `/mediapipe/models/face_landmarker.task` with HTTP 200.
- Port 8001's OpenAPI document exposed B-specific routes, including guest/auth, subscriptions/admin activation, client consultation, RAG, and session transcription.
- Listener PIDs were visible (Node on 3000; Python on 8001), but OS access denied process command-line/current-directory inspection. This audit did not stop or restart either process.
- A live visual browser session and actual camera/microphone inference were not available. Therefore UI appearance, permission behavior, real landmark validity, transcription, audio playback, and active database connection are **not runtime-verified** here.

## Recommended consolidation plan

1. Before any edits, archive both complete working trees and every SQLite DB/WAL/SHM file. Capture `git status --short`, tracked diffs, and explicit untracked-file manifests from each. Keep backups outside either checkout and verify hashes.
2. Treat B as the base. Create a new integration branch/worktree only after approval; do not repoint the detached checkout or discard either existing working tree.
3. Review the divergent commits (three A-only and four B-only from the shared base). Preserve ancestry where practical, but do not assume a clean merge is sufficient because both trees contain extensive uncommitted changes.
4. Keep B's functional courtroom page, store/state management, services, API contracts, camera/MediaPipe lifecycle, logging filter, subscriptions, session restoration, voice, five case dossiers and E5 RAG. Review/port A's cinematic artwork and UI refinements as small component/style changes; resolve B's current UI edits manually, never wholesale replace `courtroom/page.tsx` or `globals.css`.
5. Transfer A's ML/legal-source assets selectively after provenance/license review. Keep large weights/data out of unrelated app changes where possible; document expected paths and setup. Avoid duplicate/conflicting model files.
6. Reconcile dependencies and config deliberately: MediaPipe and Faster-Whisper from B; compare A/B backend settings, mock defaults, local ONNX paths, package lock files and model availability. Keep credentials/environment files out of Git and do not copy `.env` files.
7. Decide the canonical application DB with the owner. Design an explicit schema migration/import with table-by-table IDs, foreign keys, conflict/de-duplication and entitlement/client-assessment handling. Validate on copies; never overwrite either original DB or merge by raw SQLite file copy.
8. Once authorized, run focused tests for auth/guest/session restore, five-level cases, evidence/objections/certificates/progress, client consultation, evaluation/early retry, subscription entitlements, voice, RAG, AI roles and MediaPipe logging/camera lifecycle. Then run TypeScript, targeted lint, production build and browser verification for microphone, real face/pose landmarks, persistent webcam, hearing actions and responsive layout.

## Unresolved risks and decisions

- Which SQLite file is the canonical user/session data source? Existing production-looking DB totals differ.
- Which `.env` and database path are active in the live process? Environment content and process command lines were not accessed.
- A's legal corpus and model weights need provenance/license and reproducibility review.
- B's local ONNX model files exist, but real inference and model loading were not tested.
- Browser camera/microphone access and actual MediaPipe landmark results remain unverified.
- The generated cinematic assets' exact source paths and intended final asset mapping need confirmation during an approved visual integration.
- There are hundreds of untracked files and extensive dirty diffs in both checkouts; accidental loss risk is high without verified archives.

**Audit outcome:** Recommend B as authoritative application checkout, preserve A's unique ML/legal and visual work for selective review, and defer all consolidation/database actions pending explicit approval.
