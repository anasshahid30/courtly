# Courtly full-system audit

**Audit date:** December 12, 2026 (Asia/Karachi)  
**Scope:** active checkout `courtly-main-merged`; read-only inspection of source, live HTTP endpoints, running processes, and SQLite files. No application, database, training, benchmark, or model files were changed. This report is the only new file.

## A. Executive assessment

**Overall readiness: not ready for a dependable end-to-end student demonstration in the observed environment.** Browser-driven verification was attempted first. The local browser showed `http://127.0.0.1:3000` → `ERR_CONNECTION_REFUSED`; no frontend/Next.js process was listening on 3000 or 3001. The open browser otherwise contained Kaggle and unrelated pages. Therefore no live student actions, frontend network trace, visual/accessibility review, or browser confirmation of the journey could be performed. This is a concrete blocker to demonstrating the application as currently running, not evidence that every frontend feature is broken.

Read-only API checks found backend processes on ports 8000, 8001, and 8002, but they do not serve the same data/API version: port 8000 returned no simulations and its OpenAPI schema omitted `/api/v1/me/sessions`; ports 8001 and 8002 returned the single `contract_breach_demo` case and exposed session-history routing. The adjacent older checkout’s `.env.local` points a real-mode frontend at port 8000, while the active merged checkout has no `.env.local` and defaults to mock mode unless `NEXT_PUBLIC_USE_MOCKS=false` is set. These mismatches are consistent with the earlier empty dashboard/404 symptoms. Process working directories and effective environment variables could not be read reliably, so the active database/provider behind each live process is not conclusively attributed.

The active merged demo database, inspected read-only, contains one case, four users, four sessions, 16 rubric rows, and six progress rows. It retains the known user progress record (Level 1, one attempt, best score 63.4); the associated completed session has eight rubric scores averaging 61.25. Only one playable case exists. Levels 2–5, Pakistani legal corpus/RAG, spoken input, video analysis, and a genuine admin management UI are not available as a complete journey. Source and focused test coverage for server-side transcript evaluation are substantial, but this does not establish a live-browser or live-model success.

### Critical blockers

1. **No running frontend:** local browser connection to port 3000 is refused; a student cannot currently start the observed UI.
2. **Frontend/API configuration can point to the wrong backend:** real-mode API port 8000 returns an empty case list and lacks `/api/v1/me/sessions`, unlike 8001/8002. Active merged checkout defaults to mocks when the env flag is absent.
3. **Live model use is unverified:** Ollama is running and `qwen2.5:3b` is installed, but live backend environment and inference request logs were unavailable. The active checkout defaults to `LLM_PROVIDER=mock` in config/example.
4. **Only Level 1 is playable:** five progress rows are not five playable levels.
5. **No usable legal RAG index and no verified Pakistani primary-source corpus:** all inspected RAG SQLite stores are empty; eligible source PDFs are absent from the active checkout.

## B. Environment, architecture, and evidence boundaries

### Checkout and preservation

- Active checkout: `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged`.
- Branch: branch-name output was not available in the shell result; no branch operation was performed.
- The working tree already had numerous modified and untracked files, including backend runtime/routes/tests, frontend routes/services, and `data/training/`. These were preserved. No staging, commit, checkout, reset, cleanup, deletion, or database write was performed.
- Audit report did not previously exist.

### Running processes and configuration

| Listener | Observed process | Read-only observations |
|---|---|---|
| `127.0.0.1:8000` | Uvicorn `app.main:app` | `/`, health and domains returned 200; `/api/v1/simulations` returned `[]`; OpenAPI lacked `/api/v1/me/sessions`; executable path pointed to an adjacent older checkout venv. |
| `127.0.0.1:8001` | Uvicorn `app.main:app` | `/api/v1/simulations` returned `contract_breach_demo`; OpenAPI included `/api/v1/me/sessions`. |
| `127.0.0.1:8002` | Uvicorn `app.main:app` | Same case availability as 8001. |
| `127.0.0.1:11434` | Ollama `serve` | `/api/tags` listed local `qwen2.5:3b` (Q4_K_M, about 1.93 GB). Model presence does not prove the backend called it. |
| `127.0.0.1:3000`, `:3001` | None observed | Browser to 3000 returned `ERR_CONNECTION_REFUSED`. No Next/node process was observed. |

The shell could not reliably obtain the backend processes’ current working directories or effective environment. Do not infer which database file each server opened from the command line alone. The active merged checkout’s `.env.local`, root `.env`, and `backend/.env` were absent; `backend/.env.example` documents mock provider defaults and an example Ollama configuration. The active frontend selector is `src/services/index.ts:70` (`NEXT_PUBLIC_USE_MOCKS !== 'false'` means mocks), and `src/services/http/client.ts:40` uses `NEXT_PUBLIC_API_URL` when supplied, otherwise port 8000. In the adjacent older checkout only, `.env.local` set real mode and API port 8000; its backend `.env` selected Ollama/Qwen. Those settings are not proof of the merged checkout or live processes’ effective configuration.

### Evidence labels used below

- **Browser verified:** only the refused connection to local port 3000 and the observed browser tabs. No Courtly page loaded.
- **API verified:** safe GET requests to local ports 8000–8002 and Ollama tags endpoint. No authenticated mutation or new session was made.
- **Database verified:** SQLite opened read-only (`mode=ro`, `query_only=ON`); no writes.
- **Source verified:** current checkout code inspected. Source existence does not prove correct live behaviour.
- **Test evidence:** tests exist and preceding focused work reported 88 backend tests passing in an isolated test setup; no tests were run as part of this read-only audit. That prior test result is not browser verification and is not independently re-run here.

## C. Routes and interaction audit

Routes found in the active frontend include `/`, `/dashboard`, `/courtroom`, `/performance`, `/workspace`, and `/api-test`. Auth is presented by a modal/session bootstrap rather than a dedicated login/register route; certificates are surfaced on dashboard and a public backend verification endpoint; admin controls appear as a dashboard tab. No browser interaction could be exercised because the frontend listener was absent.

| UI route/control | Source-level path and service/API | Audit finding |
|---|---|---|
| Landing / navigation | `src/app/page.tsx`, `src/components/layout/Navbar.tsx` | Implemented in source; not loaded in browser. |
| Login/register/guest | `src/components/auth/AuthModal.tsx`, `src/components/auth/AuthSessionBootstrap.tsx`, `src/services/http/auth.ts`; `/api/v1/auth/{register,login,guest,me}` | Real auth code exists; no live auth flow/browser persistence verified. |
| Dashboard: scenarios | `src/app/dashboard/page.tsx`; `GET /api/v1/simulations` | Real mode calls backend; 8000 returned empty while 8001/8002 returned one case. Merged defaults to mock unless explicitly configured. |
| Dashboard: progress/history/certificate | `src/app/dashboard/page.tsx`, `src/services/http/performance.ts`; `/api/v1/me/progress`, `/api/v1/me/sessions`, `/api/v1/certificates/claim` | Independent loading/error handling and real API services exist in source; no UI observation. Port 8000 schema lacks history endpoint. |
| Courtroom | `src/app/courtroom/page.tsx`, `src/services/http/courtroom.ts`; `/api/v1/sessions`, `/api/v1/sessions/{id}`, `/api/v1/sessions/{id}/turns`, `/api/v1/sessions/{id}/advance`, `/api/v1/sessions/{id}/orchestrate`, `/api/v1/sessions/{id}/complete` | Six-stage orchestration and role service paths exist; not exercised live. |
| Performance/report | `src/app/performance/page.tsx`, `src/services/http/performance.ts`; `/api/v1/sessions/{id}/report` | Real report fetch exists. Real-mode chart still uses hardcoded `historyData`; PDF button handler only shows a toast, not an exported PDF (`page.tsx:108–118, 292`). |
| Workspace/legal research | `src/app/workspace/page.tsx`; RAG status/search/document APIs | UI exists; notes/bookmarks are component state and save is a toast (`page.tsx:48, 122–131, 458–492`), not persisted. RAG index is empty. |
| API test | `src/app/api-test/page.tsx`; `GET /api/v1/simulations` | Diagnostic view exists; port/backend differences are material. Not browser tested. |
| Admin dashboard tab | `src/app/dashboard/page.tsx:865–1009` | Static mock reports/metrics and “wizard opened” toast are present; not a connected management surface. |
| Certificate verification | `/api/v1/certificates/{verification_code}` | Backend public verification route exists; no certificate issued in active demo DB; browser path not tested. |

## D. End-to-end student journey

| Step | Status | Evidence and limitation |
|---|---|---|
| Open app | **BROKEN in observed environment** | Browser to localhost:3000 refused; no frontend listener. |
| Guest, registration, login | **IMPLEMENTED, NOT VERIFIED** | Auth routes and frontend bootstrap exist (`backend/app/routes/auth.py:52–129`; `src/components/auth/AuthSessionBootstrap.tsx`). No browser actions or account changes were made. |
| Dashboard/scenario | **PARTIALLY IMPLEMENTED** | Source has real services; live APIs disagree by port. 8001/8002 expose one case; 8000 exposes none. |
| Start/play case | **IMPLEMENTED, NOT VERIFIED** | One backend case file exists at `backend/app/data/cases/contract_breach_demo.json`; launch was not performed. |
| Six stage hearing / Judge, Opposing Counsel, Witness | **IMPLEMENTED, NOT VERIFIED** | `backend/app/routes/trial.py:410–549` and core role/orchestration modules implement calls and stages. No actual model-backed hearing observed. |
| Finish and evaluation | **IMPLEMENTED, NOT VERIFIED** | Current `POST /sessions/{id}/complete` rejects caller-supplied body and evaluates persisted transcript (`backend/app/routes/sessions.py:197–305`). Focused tests exist; no live evaluation run in this audit. |
| Persist report/progress/history | **PARTIALLY VERIFIED** | Active demo DB has completed session and saved scores/progress (details below); no browser refresh validation. |
| Certificate | **IMPLEMENTED, NOT VERIFIED** | Eligibility/claim/verify endpoints and UI exist; current DB has no certificates and progress is ineligible. |

## E. Backend/API, security, and persistence

- Session routes include creation, ownership-protected retrieval, completion/evaluation, report, progress, history, and appeals (`backend/app/routes/sessions.py:72–106, 164–197, 197–305, 328–436, 508–516`). The score endpoint is server-authoritative in current source: submitted completion body is rejected, transcript must be complete, and the evaluation service is called before rubric results and progress are saved.
- Regression coverage exists in `backend/tests/test_session_evaluation_flow.py`, `backend/tests/test_sessions.py`, `backend/tests/test_evaluation_retry.py`, and report/progress tests. The prior working session reported 88 focused tests passing against isolated test storage. This audit did not rerun those tests and did not attempt production/demo mutations.
- Score uniqueness/integrity is supported by `backend/app/db.py:90–114`; session score model is `backend/app/models.py:77–89`. Existing active database rows were preserved.
- Auth and ownership checks are present in `backend/app/routes/auth.py`, `backend/app/deps.py`, and session/trial routes. No destructive/impersonation security tests were attempted; authorization is not independently verified here.
- `backend/app/main.py:39–46` mounts API routers. Startup/seed logic exists in `backend/app/main.py` and `backend/app/seed.py`; the live server-to-database mapping remains uncertain.

### Read-only active demo DB snapshot

`backend/courtly_demo.db` (180,224 bytes): 4 users, 1 case, 4 sessions, 28 turns, 16 session score rows, 6 level progress rows, 0 certificates, 0 objections, and 0 presented evidence records. Completed session id 1 belongs to user id 1, is `COMPLETED`, has 8 rubric rows averaging 61.25. User 1 has Level 1 `IN_PROGRESS`, one attempt, `best_score=63.4`; Levels 2–5 are `NOT_STARTED`. Session id 4 belongs to user id 4, is completed, has 8 rows averaging 20. Sessions 2 and 3 are in progress. The 63.4 number is the persisted progress best score, not the mean of session 1’s eight rows. No user identity beyond numeric IDs is disclosed. This DB snapshot does not prove that any currently running server is connected to this file.

## F. NLP, agents, and courtroom workflow

- Dedicated Judge, Opposing Counsel, and Witness prompts/services exist in `backend/app/core/{judge,opposing_counsel,witness}/`; context and stage logic in `backend/app/core/context/` and `backend/app/core/orchestration/`; endpoint wrappers in `backend/app/routes/trial.py:410–549`.
- Orchestration supports stage progression and final judgment in `backend/app/core/orchestration/service.py`; six stages are represented as stages 0–5. `src/app/courtroom/page.tsx:703–725` sends the finish/evaluation request.
- Evidence presentation and objections have endpoints (`trial.py:187–392`); evidence rows store presentation, not an admitted/rejected determination (`backend/app/models.py:133–148`). Do not present this as a full evidence-admissibility workflow. Objection categories/rulings exist, but no browser behavior was verified.
- AI role behaviour, latency, consistency, or legal reasoning were not behaviorally evaluated in this audit. The presence of role code and tests is not evidence of successful live inference.

## G. Runtime model and QLoRA

- Active source defaults to mock: `backend/app/core/config.py:19,22`, `backend/app/core/llm/factory.py:14–50`, and `backend/.env.example:10–30`. Ollama support exists in the HTTP client/provider abstraction and the example config.
- Ollama process and `qwen2.5:3b` tag are present on this machine. No request was sent to generate a response; actual Courtly inference, configured model, and provider selection in live Uvicorn processes remain **unverified**.
- No active runtime use of PEFT/Transformers/adapter weights was found in the backend runtime search. Therefore the Courtly QLoRA adapter is **not verified as deployed or used** by the application.
- Free local Ollama is a possible runtime option; paid API use is not necessary for the observed local setup, but it must be explicitly configured and validated before demonstration.

## H. RAG and legal research

- RAG routes/services and an educational corpus directory exist (`backend/app/core/rag/`, `backend/app/data/legal_corpus/`); the corpus contains 12 synthetic educational contract-law notes. It is not a verified Pakistani legal authority set.
- Read-only inspection found `rag_documents=0`, `rag_chunks=0`, and no index metadata in each inspected RAG SQLite store. `/api/v1/rag/status` required authentication (401 in unauthenticated read-only check). Thus usable retrieval was not verified and the observed stores are empty.
- `data/legal_sources/README.md` and provenance review describe eight inventoried source PDFs, but the active checkout contains zero PDF files. The provenance/rights audit says these are ineligible for Pakistani corpus ingestion due to provenance/rights and jurisdiction limitations. No verified Pakistani legal corpus is currently available in this checkout.
- Workspace notes and bookmarks are not persisted; the interface must not be represented as durable research storage.

## I. Voice, camera, and video

- Spoken output uses browser `SpeechSynthesis` in `src/lib/audio.ts` and is toggled from `src/app/courtroom/page.tsx:904,1087`. This is text-to-speech only.
- No active source implementation for microphone capture, browser speech recognition, camera, video capture, or video analysis was found. The onboarding microphone check was a success message driven by a timer (source in onboarding component), not an actual permission/capture test. Do not claim speech input or nonverbal witness analysis.
- No browser verification was possible.

## J. Evaluation, feedback, progress, certificate

- Server evaluation uses a persisted transcript and a fixed rubric via `backend/app/core/evaluation.py` and `backend/app/routes/sessions.py:197–305`. Scoring logic/pass thresholds are in `backend/app/core/scoring.py` and `backend/app/core/levels.py:8–36`. This is implemented and has regression tests, but no fresh live inference/evaluation was run here.
- Reports and history routes exist at `/api/v1/sessions/{id}/report`, `/api/v1/me/sessions`, `/api/v1/me/progress`. Dashboard requests are independently managed in `src/app/dashboard/page.tsx:130–160`; history errors are shown separately (`:314–326`). This is source evidence only; port 8000 mismatch is a known live API risk.
- Performance page fetches a persisted report in real mode, but its chart uses local `historyData` regardless of mode and PDF export is a toast (`src/app/performance/page.tsx:108–118,292,382`).
- Certificate backend requires all five levels passed and average best score at least 90% (`backend/app/core/levels.py:17–36`; `backend/app/routes/certificates.py:20–106`). Active DB has no certs and user 1 is ineligible because only Level 1 is attempted/passed status is not attained. The UI is wired to claim and verify (`src/app/dashboard/page.tsx:229–241,333–368`), but not browser-verified.
- Levels 2–5 have seeded progress rows but no corresponding playable case. Only `contract_breach_demo` is present. No fake scores or certificates were created.

## K. Admin, external services, and deployment

- Backend provides role-protected admin dashboard/appeal endpoints (`backend/app/routes/admin.py`); dashboard frontend contains static metrics and mock report/roster controls, including a toast-only scenario wizard (`src/app/dashboard/page.tsx:865–1009`). A genuine student/case/rubric management UI is not established.
- Local Ollama is installed and serving, but actual Courtly connection is not proven. RAG embedding config defaults to mock (`backend/app/core/rag/config.py:37`).
- No deployment configuration was verified in this audit; secret handling, production hosting, HTTPS, model availability, backups, and monitoring remain unverified. Example development config has mock provider defaults and a development secret; production must not use development defaults.

## L. UI and usability findings

These are source/config findings, not visual browser findings:

1. A real-mode frontend pointed at port 8000 would receive no scenario and lacks history route in that API’s OpenAPI, while 8001/8002 expose the Level 1 case. API base must match the intended checkout/server.
2. With no `NEXT_PUBLIC_USE_MOCKS=false`, merged frontend selects mock services. Explicit environment setup is required for a real-mode demo.
3. Performance chart/history and PDF export can imply functionality/data that is static or only a toast (`src/app/performance/page.tsx:108–118,292,382`).
4. Dashboard’s admin tab contains mock metrics/actions (`src/app/dashboard/page.tsx:865–1009`).
5. Workspace notes/bookmarks are not persisted (`src/app/workspace/page.tsx:122–131,458–492`).
6. Browser layout, mobile responsiveness, accessibility, keyboard interaction, loading states, and actual errors were not assessed because the frontend was unavailable.

## M. Test and verification inventory

Relevant existing tests include auth/setup (`backend/tests/test_fresh_setup_and_auth.py`, `backend/tests/test_guest_sessions.py`), evaluation/report/progress (`test_session_evaluation_flow.py`, `test_evaluation_retry.py`, `test_sessions.py`, `test_reports_and_progress.py`, `test_certificates.py`), roles/orchestration (`test_judge.py`, `test_opposing_counsel.py`, `test_witness.py`, `test_trial.py`, `test_phase7_realtime.py`), RAG (`test_rag_*.py`), and frontend MJS tests (`src/app/dashboard/__tests__/dashboard-data.test.mjs`, `src/services/http/__tests__/real-auth-and-dashboard.test.mjs`, `session-evaluation-flow.test.mjs`). `package.json` defines dev/build/start/lint but no standard frontend test script.

No test or build was run during this read-only audit. Prior task context reported focused backend tests passing in an isolated temporary database, but there is no fresh test output here. No browser or model behavior is claimed as verified. Read-only API and SQLite checks above were performed during this audit.

## N. Feature-status matrix

Statuses follow the requested categories. “Verified” is reserved for a live end-to-end observation, not source existence.

| Feature | Status | Basis |
|---|---|---|
| Frontend startup / browser access | **BROKEN** | Browser saw connection refused at localhost:3000; no Next listener. |
| Backend HTTP health | **DONE & VERIFIED** (limited) | GET `/` and `/api/v1/health` returned 200 on ports 8000–8002. Does not verify student flow. |
| Frontend ↔ backend configuration | **BROKEN / PARTIALLY IMPLEMENTED** | Default mock selection plus differing live backend behavior across ports. |
| Registration/login/guest/auth restoration | **IMPLEMENTED, NOT VERIFIED** | Source/routes/tests exist; no browser session test. |
| Real dashboard/scenario list | **PARTIALLY IMPLEMENTED** | 8001/8002 expose one case; 8000 returns none; browser unavailable. |
| Levels 1–5 progression records | **IMPLEMENTED, NOT VERIFIED** | Five-level logic/rows exist. |
| Playable levels 2–5 | **NOT IMPLEMENTED** | Only one case JSON and one returned case. |
| Level 1 case | **IMPLEMENTED, NOT VERIFIED** | Case file exists and API on 8001/8002 returns it. |
| Six courtroom stages | **IMPLEMENTED, NOT VERIFIED** | Routes/orchestrator source and tests; no full run in this audit. |
| Judge / Opposing Counsel / Witness | **IMPLEMENTED, NOT VERIFIED** | Prompt/service modules exist; live outputs not observed. |
| Ollama inference | **BLOCKED / NOT VERIFIED** | Ollama and model tag exist; no Courtly generation observed; active default is mock. |
| QLoRA adapter runtime integration | **NOT IMPLEMENTED (in active runtime)** | No PEFT/adapter loading path found in backend runtime. |
| Evidence and objections | **PARTIALLY IMPLEMENTED** | Presentation/objection routes exist; formal admission status is not modeled. |
| Transcript evaluation/scoring | **IMPLEMENTED, NOT VERIFIED** | Server-authoritative source plus regression tests; no live evaluation here. |
| Report/history/progress persistence | **PARTIALLY IMPLEMENTED** | Persisted records exist; API paths differ across ports, frontend not observed. |
| Certificate issuance/verification | **IMPLEMENTED, NOT VERIFIED** | Threshold and routes/UI exist; zero actual certs and no browser flow. |
| Legal RAG | **BROKEN / PARTIALLY IMPLEMENTED** | Source and synthetic notes exist, but inspected indexes are empty and status auth-gated. |
| Pakistani law corpus | **NOT IMPLEMENTED** | No source PDFs in active checkout; provenance review excludes candidates. |
| Speech output | **IMPLEMENTED, NOT VERIFIED** | Browser SpeechSynthesis source; not tested live. |
| Speech input / transcription | **NOT IMPLEMENTED** | No capture/recognition implementation found. |
| Camera/video capture or analysis | **NOT IMPLEMENTED** | No meaningful implementation found. |
| Student research note/bookmark persistence | **UI ONLY / MOCK** | React state and toast; no backend persistence endpoint. |
| Admin management interface | **UI ONLY / MOCK** | Static dashboard metrics/actions; backend has limited admin endpoints. |
| Deployment readiness | **BLOCKED** | Production environment, hosting, secrets, observability and live app are unverified. |

## O. Prioritized completion roadmap

| Priority / task | Status and evidence | Dependencies | Complexity | Feasible by Dec 14? |
|---|---|---|---|---|
| **P0: Start the existing frontend and verify browser access** | Currently refused at port 3000; no Next process. | Node dependencies and correct active checkout. Avoid sharing `.next` with any existing server. | Low | Yes, if dependencies/config work. |
| **P0: Align frontend API URL, real-mode flag, backend process, and DB** | 8000 empty/no history route vs 8001/8002 one case/history route; merged default is mock. | Confirm which intended backend process/DB is authoritative; no destructive DB operations. | Medium | Yes; essential before demo. |
| **P0: Verify actual Ollama-backed courtroom and scoring flow** | Ollama/model installed, but live provider defaults mock unless explicitly configured; no generation observed. | Correct backend env, model reachability, available case, complete six-stage session. | Medium | Possible, but must be done with a safe demo account/session. |
| **P0: Run a real student journey and inspect persisted report/progress after refresh** | DB contains existing records but no browser proof; frontend unavailable. | P0 app/API alignment; preserve existing DB. | Medium | Yes if above pass. |
| **P1: Clearly disclose single playable Level 1 and certificate ineligibility** | One case; levels 2–5 have no cases; certificate requires all five. | Demo presentation/copy only; do not fabricate. | Low | Yes. |
| **P1: Remove or clearly label misleading static performance/admin UI and PDF toast** | Hardcoded chart, mock admin metrics, toast-only export. | Product decision. | Low–Medium | Likely; only if core flow already verified. |
| **P1: Make workspace persistence claims accurate** | Notes/bookmarks are not persisted. | Backend persistence, if required. | Medium | Limited disclosure feasible; full persistence may not be. |
| **P2: Populate verified Pakistani legal corpus and functioning index** | No ingestible PDFs/index; provenance issues. | Rights-cleared primary sources, ingestion/embedding setup. | High | No, not responsibly within deadline. |
| **P2: Add Levels 2–5 cases and complete curricula** | No case files/content. | New validated scenarios, orchestration and assessment. | High | No. |
| **P2: Speech input, camera/video analysis, full admin management, QLoRA runtime** | Not implemented or not integrated. | New features and validation. | High | No; defer. |

## P. Final recommendation

### What currently has evidence

- The backend responds on three local ports; only 8001/8002 returned the Level 1 case in this audit.
- The active merged demo database retains its completed session, eight stored rubric rows, and Level 1 best progress score of 63.4. Inspection was read-only.
- The current source includes real authentication, six-stage courtroom orchestration, role services, transcript-based server scoring, reports/progress/certificate endpoints, and related tests.
- Local Ollama and `qwen2.5:3b` are present, but Courtly’s live use of them was not demonstrated.

### What can honestly be demonstrated now

At audit time, **no complete student journey can be claimed as browser-verified**, because the frontend refused the browser connection. A read-only GET of the case list worked on ports 8001/8002, but that is not a student demo. Do not present Levels 2–5 as playable, RAG as populated, Pakistani-law accuracy as established, the QLoRA adapter as deployed, or speech/video capabilities as implemented.

### Submission gate

Before the presentation, start the active merged frontend once, explicitly configure real mode and the backend port that serves the intended database and `/api/v1/me/sessions`, verify Ollama provider/model from the actual running backend configuration, then complete one real Level 1 student flow in the browser and confirm the report/progress after refresh. Keep the existing database intact. If any of those checks fail, disclose that the demonstration is limited to the parts actually verified; do not substitute mock data or invent completion.

**Verdict:** source and backend components are substantial, but the full student journey is **not verified end to end** and the current observed environment is not demo-ready. This is a mixed source/API/database audit with a browser connection check, not a completed browser-driven audit of every interaction.
