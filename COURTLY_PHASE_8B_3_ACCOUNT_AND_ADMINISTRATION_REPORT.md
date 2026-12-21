# Courtly Phase 8B.3 — Account and Administration Report

**Checkout:** `courtly-main-merged`  
**Date:** 2026-12-21  
**Phase status:** **IMPLEMENTED — RUNTIME VERIFICATION PENDING**  
**Data safety:** Tests used isolated databases. The configured demo database was backed up and received only the certificate uniqueness index; a before/after comparison found no changed table row counts. No student records were reset or deleted.

## Summary

The account lifecycle, discoverable student routes, administrator dashboard, profile editing, history, progress, certificate retrieval and certificate claim protection are implemented. Automated and API-level checks pass. The supported browser host and native computer-use pipe were unavailable, so authenticated page interactions, browser console/network inspection, and real device checks could not be performed.

The phase is not marked fully accepted. Administrator views distinguish unavailable evaluations from partial, provisional and complete assessments, but the current schema does not persist a distinct evaluation-failure event. The admin interface therefore does not label an unavailable evaluation as a confirmed failure.

## Confirmed causes

1. Registered access tokens lasted 15 minutes and lived in `sessionStorage`, so closing the browser lost the token and longer hearings could outlast it.
2. The authentication bootstrap ran again on pathname changes and cleared visible account state after any validation error, including transient network or server failures. A report request returning 403, 409, 422 or 502 was not itself proof that credentials had expired.
3. The administrator dashboard endpoint returned a static welcome response. There was no `/admin` page or role-aware navigation to find it.
4. Account profile edits were only reflected in frontend state. There was no persisted profile or password update endpoint.
5. Students had no certificate-list endpoint. Public verification returned the account ID and email, and the database did not guarantee one certificate per account under concurrent claims.
6. Certificate claims did not explicitly reject passed levels with missing scores; the route used zero as a fallback. The claim now reports the missing level without calculating from a substitute value.
7. Existing regressions still expected an exhibit retry to fail with 409 and a frozen benchmark's Stage 1 label to match the newer role-neutral runtime label. Tests now assert the shipped idempotent retry and intentional neutral label mapping; benchmark data was not modified.

## Implemented features

### Authentication and profile

- Configurable JWT lifetime through `ACCESS_TOKEN_EXPIRE_MINUTES` (default 480 minutes; bounded to 1–10,080 minutes). The example environment file documents the setting.
- Account tokens are persisted in `localStorage`; legacy `sessionStorage` tokens migrate when possible. Explicit logout removes both copies.
- Authentication is validated on initial app load rather than on every route change. A network or server failure retains the stored credential and existing account state and retries when the browser returns online. Only a genuine HTTP 401 clears the credential and opens login. Other statuses, including 403, 409, 422 and 502, preserve it.
- `PUT /api/v1/auth/me` persists supported full name and email fields, normalizes email, rejects blank values and returns 409 for an address owned by another account.
- `POST /api/v1/auth/me/password` verifies the current password and stores an Argon2 hash for the replacement. Guests cannot edit a registered profile or change a password.
- `/profile` shows role and subscription, saves profile/password changes through the backend, and identifies browser-local audio preferences. Experience-level and personal legal-interest preferences are not stored by the present schema and are not represented as saved account settings.

### Administrator access and dashboard

- `/admin` is discoverable from administrator navigation. The UI checks the authenticated role, and every data endpoint also enforces administrator authorization server-side.
- `/api/v1/admin/dashboard` reports database-backed user, subscription, hearing, certificate and evaluation-state counts plus recent hearing activity.
- `/api/v1/admin/users` supports name/email search, role, Free/Pro tier and active/expired/scheduled subscription-state filters. It shows practice counts, recent hearing summaries and passed-level counts without passwords or hashes.
- Existing authorized subscription operations remain in use for confirmed Pro assignment and revocation. Account suspension is not exposed because the current user schema has no suspension field.
- `/api/v1/admin/cases` returns all five seeded cases with difficulty, tier, jurisdiction, domain, summary, learning objectives, availability and session assignment count. Case editing remains read-only because there is no safe case-management write contract.
- `/api/v1/admin/sessions` filters by hearing state, evaluation state, level and student/case search. It returns role, stage, score and coverage but excludes transcript text and private client-consultation exchanges.
- `/api/v1/admin/certificates` supports student/code search. Existing appeals remain reviewable; administrators can record one upheld/rejected decision, and the API rejects attempts to rewrite a saved decision with 409.
- Local admin provisioning now requires an exact typed confirmation. No account is promoted automatically and no credentials are hardcoded.

### Student dashboard, hearing history and progress

- `/dashboard` has visible links to the case library, history, performance, progress, certificates, subscription and profile. Real mode continues to use backend cases, sessions and reports.
- `/history` reads owner-scoped saved hearings and offers search, date/level/status filters, resume, transcript, report, evaluation retry and practice-again actions. The history API now includes the student's assigned side and last reached stage. Early-ended sessions remain represented as early, provisional records.
- `/progress` combines server progress with real session history. It shows attempts by level, early/completed/in-progress counts, eligible best scores and certificate eligibility. Historical comparison is limited to completed reports with all eight numeric criteria for the same case.
- Existing subscription access remains independent of academic progress: Free can start Levels 1 and 2 independently; active Pro allows direct access to Levels 1–5.

### Certificates and performance reports

- `/certificates` displays eligibility rules, backend eligibility, owned certificates and a public verification form. The verification-section link targets the working form. Print / Save as PDF uses the browser print flow.
- `GET /api/v1/certificates/me` returns only the authenticated registered account's certificates. Guests cannot list or claim certificates.
- Public verification no longer exposes `user_id` or email. It returns recipient name, score, code, issue date and verification status.
- The existing eligibility rule remains unchanged: all five levels passed, a saved best score for every level, and a five-score average of at least 90. Missing scores are explicitly rejected. Repeat claims return the existing certificate.
- A unique `certificates.user_id` index prevents concurrent duplicate claims. Migration preflight raises on pre-existing duplicate owners and does not delete rows.
- The performance page still uses `/performance?sessionId=…` and the existing eight-criterion report adapter, radar chart, overall score, transcript action, presentation-analysis section, retry path and print action. This phase did not redesign or claim to improve evaluator model quality.

## Database safety and integrity

Before the migration, an SQLite online backup was created at:

`backend/backups/courtly_demo_phase8b3_pre_migration_20261220_191052.sqlite`

The backup and configured `backend/courtly_demo.db` both passed `PRAGMA integrity_check` (`ok`) and `PRAGMA foreign_key_check` (zero violations). Before creating `uq_certificate_user`, the configured database had zero duplicate certificate owners. After migration, the index was present and integrity checks still passed. Row counts in all 14 tables shared by the backup and configured database were identical. Automated test accounts were isolated from the configured database.

## Verification results

| Check | Result |
|---|---:|
| Full backend suite, checkout-local pytest temp directory | **638 passed, 1 skipped, 0 failed**, 7 deprecation warnings; 194.84 seconds |
| Focused administrator regression after final case-metadata assertions | **4 passed, 0 failed** |
| Frontend Node `.mjs` regression suite | **107 passed, 0 failed** |
| TypeScript (`npx.cmd tsc --noEmit --incremental false`) | **Passed** |
| Targeted ESLint on changed account/admin pages and auth/services | **0 errors, 0 warnings** |
| Targeted Ruff on changed backend code and regressions | **Passed** |
| Isolated Next production build | **Passed**; generated `/admin`, `/certificates`, `/history`, `/profile`, `/progress`, `/dashboard`, `/performance`, `/courtroom` and other routes |
| `git diff --check` | **Passed**; Git printed existing LF-to-CRLF conversion notices |
| Configured SQLite and verified backup | **Passed**; no foreign-key violations |

The full backend test process uses `LLM_PROVIDER=mock` from `backend/tests/conftest.py`. It verifies route, persistence, retry and authorization behavior, not real Ollama inference. An initial full-suite invocation hit Windows permission errors while pytest tried to enumerate the shared system temp directory; rerunning with `--basetemp .pytest-run-phase8b3-20261221` removed those setup errors. The two stale assertions were corrected as described above. The final full suite passed.

## Runtime verification status

**Isolated HTTP/API: PASS.** FastAPI `TestClient` exercised registration, login, token claims/expiry, persisted profile updates, password change, admin authorization and data queries, subscription assignment/revocation, appeals, owned history/report/progress, guest restrictions and certificate claim/list/verify behavior. Certificate migration tests covered idempotency and confirmed duplicate rows are retained if preflight blocks index creation.

**Live browser: BLOCKED.** Computer-use discovery reported the browser access host and native pipe were unavailable. Ports 3000 and 8001 were not listening. No authenticated browser journey, console/network panel, visual layout, refresh/reopen interaction or browser PDF dialog was observed.

**Live AI/device inference: NOT TESTED IN THIS PHASE.** No Ollama call, microphone recording, Faster-Whisper transcription, camera session, MediaPipe landmark inference or audible TTS check was performed. Phase 8B.2 remains the evidence for one real Qwen-backed client and hearing response; its full-hearing and RAG limitations still apply.

## Status by requirement

| Area | Status | Remaining qualification |
|---|---|---|
| Account token preservation and invalid-token handling | **PASS — automated/API** | Browser close/reopen is pending; JWTs expire after the configured lifetime and there is no refresh-token flow. |
| Student dashboard and navigation | **PASS — build/API** | Authenticated page interactions need a browser run. |
| Administrator RBAC and dashboard data | **PASS — automated/API** | Live authenticated admin UI was not inspected. |
| Admin account suspension | **NOT IMPLEMENTED** | No supporting account-status column or safe status endpoint exists. |
| Admin evaluation failure state | **PARTIALLY VERIFIED** | Unavailable, partial, provisional and complete are shown; confirmed failures are not separately persisted. |
| History, ownership and retry actions | **PASS — automated/API** | Full browser journey and page refresh were not run. |
| Progress and subscription independence | **PASS — automated/API** | Visual behavior was not browser-verified. |
| Certificate eligibility, owner listing and privacy | **PASS — automated/API/database** | Browser print/PDF dialog and visual certificate were not exercised. |
| Eight-criterion performance report mapping | **PASS — automated/build** | No new real model assessment was performed; browser rendering is pending. |
| Full Phase 8B.3 browser acceptance | **BLOCKED** | Browser host unavailable. |

## Remaining defects and cumulative verification backlog

1. Add durable evaluation-attempt/failure state only after agreeing on retention and student/admin visibility. Until then, admin records describe no assessment as unavailable rather than failed.
2. Browser-verify register/login, account restoration after refresh and application reopen, early hearing conclusion, same-report retrieval, history navigation and explicit logout.
3. Complete full browser acceptance for both student sides, all six hearing stages, report actions, owner isolation, Free/Pro navigation and admin-only controls.
4. Phase 8B.2 records a stage-0 RAG retrieval fail-open and leaves the full six-stage hearing, witness flows, final evaluation and progression/certificate browser flow pending.
5. Real-device checks from prior voice and presentation-analysis phases remain pending: microphone capture, Faster-Whisper output, camera persistence, real Face/Pose/Hand landmarks, recovery, and audible AI playback.
6. The separate evaluator report records the Qwen2.5:7B candidate as unavailable because its download did not complete. Real Qwen2.5:3B runs did not provide reliable complete eight-criterion coverage; no model-quality claim is made here.
7. The JWT is cleared in the browser on logout but is not server-revoked; it remains valid to a holder until expiry. A refresh-token or revocation design was not added in this bounded phase.

## Access instructions

- Student dashboard: `/dashboard`
- Case library: `/dashboard#case-library`
- Hearing history: `/history`
- Performance report: `/performance?sessionId=<saved-session-id>`
- Progress: `/progress`
- Certificates and verification: `/certificates`
- Profile and settings: `/profile`
- Administrator dashboard: `/admin`

To create an administrator, first register the intended owner account, then run the exact confirmation command from the merged checkout:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\.venv\Scripts\python.exe -m app.manage make-admin "owner@example.com" --confirm "MAKE ADMIN owner@example.com"
```

Use the same normalized lowercase email in both places. A mismatched confirmation exits without changing the role. Then sign in with that account and open `/admin`.

## Manual demonstration checklist

1. Start the merged backend and frontend using the commands below.
2. Register a disposable student; confirm Level 1 and Level 2 can be started independently and Levels 3–5 require Pro.
3. End a Level 1 hearing early, open the provisional report, return to `/dashboard`, open `/history`, refresh, log out, log back in, and open the same saved report.
4. Repeat a report request after a simulated evaluation error and confirm the account remains signed in; only an expired/invalid-token 401 should return to login.
5. Create a disposable admin with the command above; verify `/admin` data and subscription operations. Sign in as an ordinary student and confirm `/admin` and all `/api/v1/admin/*` data endpoints deny access.
6. Assign Pro to a disposable account and start a higher-level case directly. Confirm certificate eligibility remains independent from subscription tier.
7. Verify a saved certificate code and confirm the public view contains no email or account ID. Use Print / Save as PDF if a certificate is eligible.
8. On the presentation machine, separately verify browser console/network behavior, full hearing stages, real Ollama evaluation, mic/transcription, camera/landmarks and audible TTS.

## Restart commands

In the backend terminal:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\scripts\start_courtly_dev.ps1 -Port 8001 -Reload
```

In a second terminal:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
npm.cmd run dev
```

## Beginner-friendly viva explanation

### English

Courtly used to keep a registered login token only for one browser tab and could clear account state after a temporary server problem. It now saves the token across browser restarts, gives it an eight-hour default lifetime, and clears it only after the server returns 401 for invalid credentials or when the student logs out. Hearing state is separate from account authentication. The admin dashboard reads real database records and protects each admin API on the server. Students can see their own hearing history, progress and certificates. Certificate claims still require all five passed levels and an average of at least 90; a missing score is not replaced by zero. Automated checks passed, but the browser host was unavailable, so the real visual journey and devices still need a manual run.

### Roman Urdu

Pehle registered student ka login token sirf aik browser tab mein rehta tha aur temporary server problem par account state clear ho sakti thi. Ab token browser band hone ke baad bhi save rehta hai, default muddat 8 ghantay hai, aur sirf invalid credentials ke 401 response ya student ke logout par clear hota hai. Hearing ki state account login se alag hai. Admin dashboard asli database records dikhata hai aur har admin API server par role check karti hai. Student apni hearing history, progress aur certificates dekh sakta hai. Certificate ke liye paanchon levels pass aur kam az kam 90 ka average zaroori hai; missing score ko zero nahi banaya jata. Automated tests pass huay, lekin browser host available nahi tha, is liye asli visual flow aur devices ki manual checking baqi hai.
