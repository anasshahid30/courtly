# Courtly — Security Test Results

**Written for:** the professor/evaluator and the Courtly maintainer.
**Branch:** `courtly-final-presentation` · **Recorded:** 2026-12-24
**Principle:** nothing here is asserted without an actual run. The live rehearsal was executed against the **restarted presentation stack** (backend :8001, frontend :3000) using disposable accounts, after a controlled rebuild via the established launcher scripts. Browser-only demonstrations that could not be automated in this session are explicitly marked **PENDING** with exact manual steps.

---

## 1. Automated suites (final)

| Suite | Command | Result |
|---|---|---|
| Backend unit/integration (full) | `pytest -q` (LLM_PROVIDER=mock) | **780 passed, 1 skipped**, 7 deprecation warnings — exit 0 |
| Backend — IDOR-affected files (15) | `pytest tests/test_sessions … test_subscriptions` | **448 passed** — exit 0 |
| Frontend | `node --test src/**/*.test.mjs` | **147 passed, 0 failed** — exit 0 |
| TypeScript | `tsc --noEmit` | **0 errors** — exit 0 |
| Lint | `eslint` | **0 errors, 32 warnings** (pre-existing unused-vars) — exit 0 |
| Production build | `npm run build` | **success** — exit 0 |
| npm dependency audit | `npm audit --omit=dev` | **0 vulnerabilities** (after targeted overrides) |
| Python dependency audit | `pip-audit` in isolated venv | **No known vulnerabilities found** |

The 7 backend warnings are third-party `StarletteDeprecationWarning` for the `HTTP_422_UNPROCESSABLE_ENTITY` constant name — not failures, and unrelated to our `400` contract (our handler sets the numeric status directly).

### Test changes made this phase (and why)
- **IDOR → 403:** `get_verified_session` (`app/deps.py`), `get_owned_session` (`app/core/trial.py`) and the context guard (`app/core/context/service.py`) now return **403** for an existing resource owned by another user, **404** for a nonexistent id, **401** for no auth. ~20 assertions were updated across `test_sessions, test_trial, test_guest_sessions, test_context_engine, test_judge, test_opposing_counsel, test_witness, test_orchestration, test_phase7_realtime, test_reports_and_progress, test_session_evaluation_flow, test_cookie_sessions_security, test_phase_8s2_security`. Nonexistent-resource 404s (e.g. unknown case slug, missing witness id) were left unchanged.
- **400 contract:** the global `RequestValidationError` handler returns `400` with a value-free `{"detail":[{type,loc,msg}]}` (5 assertions updated in an earlier step).
- **Evaluator credential isolation:** 3 tests in `tests/test_llm.py`.

---

## 2. Live rehearsal — restarted presentation stack (:8001/:3000) — 25 / 25 PASS

Controlled restart: `stop_courtly_presentation.ps1` → `start_courtly_presentation.ps1 -Build` (rebuilt the frontend with the updated dependencies; backend reloaded the updated source). Verified after restart:
- Backend `GET /api/v1/health` → `{"status":"ok"}`; frontend `GET /` → `200`.
- **Updated 400 handler loaded:** malformed body `{"email":{"$ne":null},…}` → `400` (old code returned `422`).
- **Evaluator credential-isolation fix loaded** and **IDOR 403 loaded** (same restarted source tree; IDOR 403 confirmed live below).

| Group | Check | Expected | Actual | Result |
|---|---|---|---|---|
| Setup | register A / B / XSS-name | 201 | 201 / 201 / 201 | ✅ |
| Auth | login A / B (cookie) | 200 | 200 / 200 | ✅ |
| **A** | `<script>…</script>` in `full_name` via `/me` | literal, inert | inert JSON string | ✅ |
| **B** | GET `/me` no auth | 401 | 401 | ✅ |
| **B** | GET `/me` malformed cookie | 401 | 401 | ✅ |
| **B** | A reads own session | 200 | 200 | ✅ |
| **B** | **B reads A's EXISTING session (IDOR)** | **403** | **403** | ✅ |
| **B** | IDOR 403 body is a generic "permission" message (no leak) | generic | generic | ✅ |
| **B** | **B reads NONEXISTENT session id** | **404** | **404** | ✅ |
| **B** | normal user → admin dashboard | 403 | 403 | ✅ |
| **B** | revoked session reuse | 401 | 401 | ✅ |
| **B** | logout replay (old cookie) | 401 | 401 | ✅ |
| **C** | rapid failed logins | reach 429 | `401×5 → 429×2` | ✅ |
| **C** | object injection `{"email":{"$ne":null}}` | 400 | 400 | ✅ |
| **C** | SQLi literal in email | 400 (no bypass) | 400 | ✅ |
| **C** | wrong-type password (int) | 400 | 400 | ✅ |
| Add'l | logout without CSRF header | 403 | 403 | ✅ |
| Add'l | hostile origin CORS | no ACAO | ACAO absent | ✅ |
| Add'l | oversized JSON body (>1 MB) | 413 | 413 | ✅ |
| Add'l | new login issues fresh cookie (no fixation) | fresh | fresh | ✅ |
| Add'l | session cookie `HttpOnly` | HttpOnly | HttpOnly | ✅ |
| Err | `400` body safe contract (no trace/paths/secrets) | safe | safe | ✅ |

Sample `400` body: `{"detail":[{"type":"string_type","loc":["body","email"],"msg":"Input should be a valid string"}]}` — no stack trace, path, SQL text, or submitted value. **Live total: pass = 25, fail = 0.**

> This is the equivalent collection runner the rubric permits (`newman` is not installed and was not added). `COURTLY_SECURITY_POSTMAN_COLLECTION.json` encodes the same requests in demonstration order for Postman.

---

## 3. Professor's 10 mandatory demonstrations — status

| # | Demonstration | Status | Evidence |
|---|---|---|---|
| 1 | XSS payload via **browser UI**, no script execution | **PENDING (browser)** | API proof done (payload stored/echoed inert, §2 Test A; zero HTML sinks in `src`). Manual step below. |
| 2 | Unauthenticated private API → 401 | ✅ DONE | §2 (GET /me no auth → 401) |
| 3 | Authenticated cross-user resource → 403 | ✅ DONE | §2 (B reads A's session → 403) |
| 4 | Rapid failed logins → 429 | ✅ DONE | §2 (`401×5 → 429`) |
| 5 | Malformed object injection → 400 | ✅ DONE | §2 (`{"email":{"$ne":null}}` → 400) |
| 6 | SQL injection cannot bypass auth | ✅ DONE | §2 (SQLi literal → 400, no bypass; ORM param-binding) |
| 7 | DB shows salted Argon2id hashes | ✅ DONE | §4 (live disposable accounts) |
| 8 | Git shows env-file protection | ✅ DONE | §5 |
| 9 | Logout invalidates previous session | ✅ DONE | §2 (revoked reuse → 401; replay → 401) |
| 10 | Protected frontend routes redirect unauthenticated users | **PENDING (browser)** | Guard code verified (`AuthSessionBootstrap.tsx:24-27,49-53`, 401 → `redirectToLogin()`); frontend test `application restoration validates an HttpOnly cookie session…` passes. Manual step below. |

### Exact manual steps for the two browser-only demonstrations
**Demo 1 (XSS):** open `http://127.0.0.1:3000`, register/login a disposable account, and in any free-text field (e.g. onboarding argument, or the display name) enter `<script>alert('XSS')</script>`, save, and reload the page where it is shown. Expected: the literal text `<script>alert('XSS')</script>` is displayed (or nothing), **no alert dialog appears**, and DevTools → Elements shows it as text, not a `<script>` node. (React escapes it; CSP `script-src` has no `unsafe-inline`.)
**Demo 10 (route guard):** in a logged-out browser (or after clicking Logout), navigate directly to `http://127.0.0.1:3000/dashboard` (or `/performance`, `/history`, `/certificates`, `/admin`). Expected: you are redirected to the home page with the login modal open; private content is not shown. DevTools → Application shows no auth token in `localStorage`/`sessionStorage`.

---

## 4. Database & secrets evidence (read-only, live `courtly_demo.db`)

**Argon2id hashes (disposable accounts created during the rehearsal):**
```
sec_a_*@example.com    $argon2id$v=19$m=65536,t=3,p=4$QgB1mhLkr…   len 97
sec_b_*@example.com    $argon2id$v=19$m=65536,t=3,p=4$3qT4IKdIE…   len 97
sec_xss_*@example.com  $argon2id$v=19$m=65536,t=3,p=4$knCEDDaX9…   len 97
```
Distinct salts; `m=64 MiB, t=3, p=4`. No plaintext column (user columns: `id, email, password_hash, full_name, role`).

**Constraints / FK:** `CREATE UNIQUE INDEX ix_users_email`; all `users` columns `NOT NULL`; FK `sessions.user_id → users.id`; FK enforcement `PRAGMA foreign_keys` → `1` through the app engine (`app/db.py:11-17`).
**Raw-SQL scan:** 0 string-interpolated SQL of untrusted values (ORM + `text(:param)` binds only).

**Secret hygiene (no values printed):**
- `.gitignore:38` → `.env*`; `backend/.gitignore:3-4` → `.env` + `!.env.example`.
- Tracked `.env`: **none**. Filename scan of history: **none**.
- **Content-based** history scan (42 commits, `git log -p -S`/regex over diffs): only synthetic **test/benchmark fixtures** (e.g. `"production-super-secret-key-32chars"`, `LLM_API_KEY="ollama-local"`) — **no real secret, private key, or cloud token**.
- `.env.example` sensitive keys are placeholders: `JWT_SECRET=replace-with-…`, `LLM_API_KEY=replace-with-…`.
- Production bundle scan (`.next`): no secrets; only non-sensitive `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_COURTLY_API_PORT`, `NEXT_PUBLIC_USE_MOCKS` embedded.

**SQLite least-privilege:** `icacls backend\courtly_demo.db` showed the file currently inherits its directory ACL (app identity = the backend service account; entries flagged `(I)`). `backend/scripts/harden_db_permissions.ps1` (validated in `-WhatIf`) disables inheritance and restricts the DB + `-wal`/`-shm` to the app identity (Modify) + SYSTEM/Administrators (Full); run at deploy time while the backend is stopped. SQLite has no SQL GRANT/per-user accounts (documented limitation).

---

## 5. Dependency audits (remediated — not just reported)

**npm (production):** previously 2 high + 1 moderate. Remediated with targeted `overrides` in `package.json` (NOT `npm audit fix --force`):

| Package | Was | Now | How | Why safe |
|---|---|---|---|---|
| `zod` | 3.25.76 (high) | **4.6.7** | direct dep bumped + `overrides: {"zod":"$zod"}` unifies the whole tree | 0 call sites in `src`; `@hookform/resolvers@5` peer accepts `^4.0.0`; re-verified by tsc + frontend tests + build |
| `es-toolkit` | 1.52.0 (high, via recharts) | **^1.53.1** | `overrides` | same major; recharts requires `^1.39.3` |
| `postcss-selector-parser` | 7.1.6 (moderate, via shadcn CLI) | **^7.1.8** | `overrides` | same major; build-time tooling |

**Result: `npm audit --omit=dev` → `found 0 vulnerabilities`.** Full tree now resolves zod to 4.6.7 (deduped).

**Python:** genuine CVE scan with **`pip-audit` installed in an isolated tooling venv** (scratchpad; adds no dependency to the app) against the backend's frozen packages → **"No known vulnerabilities found."** `pip check` (`No broken requirements found`) is reported separately as a consistency check, **not** a vulnerability scan.

---

## 6. What was and was NOT verified
- **Verified by actual execution:** all automated suites in §1; the 25 live HTTP checks in §2 against the restarted presentation stack; demos 2–9; read-only DB/secret/ACL evidence; both dependency audits.
- **PENDING (browser-only, not executed here):** demo 1 (XSS through the browser UI) and demo 10 (protected-route redirect) — no browser automation in this session. Their logic is covered (API echo test, zero HTML sinks, route-guard code + passing frontend test), and exact manual steps are in §3. No claim is made that a physical browser test "passed."
- Courtroom simulation, evaluator, webcam/MediaPipe, body-language/facial analysis, speech and RAG code paths were **not modified**; their offline test coverage remains green and the stack restarted healthy.

---

## 7. Environment & cleanup
- Presentation stack restarted via the established launcher; recorded owned processes: backend-parent, backend-worker (:8001), frontend (:3000). Existing `courtly_demo.db`, environment config and the working Qwen 2.5 **3B** model were preserved.
- The rehearsal added clearly-labelled disposable accounts (`sec_a_*`, `sec_b_*`, `sec_xss_*`, `sec_rl_*@example.com`) to `courtly_demo.db` — additive test data only; nothing existing was modified or deleted. They can be removed later if desired.
- The earlier isolated :8010 backend and its DB/audit log were already torn down in the prior phase.
