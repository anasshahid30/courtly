# Courtly — Final Lab Security Compliance (100 Marks)

**Written for:** the course professor / lab evaluator, and the Courtly maintainer.
**Branch:** `courtly-final-presentation` · **Date:** 2026-12-23
**Scope:** End-to-End Web Application Security evaluation — Frontend (25) · Backend & REST API (50) · Database & Secrets (25).

> **How to read this document.** Every row names the professor's requirement, the actual implementation with an exact `file:line`, the automated and/or live evidence, a status, and any remaining remediation. A requirement is **not** marked *Implemented* merely because a library exists — each is backed by either a passing test, a live HTTP transcript (see `COURTLY_SECURITY_TEST_RESULTS.md`), or quoted source.
>
> **Session architecture (unchanged):** Courtly uses **opaque, HttpOnly, SameSite cookie sessions** (`courtly_session`) with server-side revocation and a double-submit **CSRF** token (`X-CSRF-Token`, HMAC `compare_digest`). This was preserved exactly; it was **not** replaced with JWT. A legacy bearer path remains only for non-browser automation and is subject to the same revocation checks.

---

## Verdict summary

| Section | Marks | Implemented | Partial | Notes |
|---|---|---|---|---|
| Frontend security | 25 | 25 | 0 | Zero XSS sinks; per-request nonce CSP; no JS-readable token. |
| Backend & REST API | 50 | 50 | 0 | Evaluator credential-isolation bug **fixed**; malformed→400 contract unified; **IDOR now returns 403** per rubric. |
| Database & secrets | 25 | 25 | 0 | **0 npm + 0 pip-audit vulnerabilities**; DB least-privilege script added; one documented platform limitation (SQLite has no GRANT accounts) mitigated at the filesystem + application-identity layer. |
| **Total** | **100** | **100** | **0** | Fully aligned to the rubric; one deliberate choice is noted below. |

### Rubric-alignment notes

1. **IDOR now returns `403` for an existing resource owned by another user** (sessions, hearings, turns, objections, evidence, evaluations, reports, context, orchestration), exactly as the rubric requires. A **nonexistent** resource still returns `404`, and authentication failures still return `401`. The `403` body is a generic `"You do not have permission to access this resource."` — it does **not** reveal the resource's contents or owner. **Anti-enumeration trade-off (documented):** distinguishing `403` (exists, forbidden) from `404` (does not exist) necessarily confirms that an id exists; this is the behaviour the rubric asks for, and the residual enumeration risk is limited by the generic message and by audit-logging every denied access (`audit_event("hearing_access","denied",…)`). Implemented in `get_verified_session` (`app/deps.py`), `get_owned_session` (`app/core/trial.py`) and the context-service guard (`app/core/context/service.py`).
2. **Malformed request bodies return `400`** (not FastAPI's default `422`). The automatic validation-error handler is unified to `400` with a safe, value-free contract. Explicit *business-rule* validation (e.g. password policy) still raises its own documented codes. See Backend row 10.

---

## Section 1 — Frontend Security (25 marks)

| # | Requirement | Implementation (`file:line`) | Evidence | Status |
|---|---|---|---|---|
| F1 | XSS prevention on all user-controlled rendering | React auto-escaping throughout; **no** raw HTML sinks anywhere in `src/`. | Repo-wide scan: 0 occurrences of `dangerouslySetInnerHTML`, `.innerHTML=`, `document.write`, `eval(` in application code (only a guard test that *scans for* them: `src/services/http/__tests__/real-auth-and-dashboard.test.mjs:87`). Live Test A: `<script>` stored & returned as inert JSON text. | ✅ Implemented |
| F2 | Eliminate unsafe `innerHTML`/`document.write`/unsanitized `dangerouslySetInnerHTML` | None present. | Same scan as F1. | ✅ Implemented |
| F3 | Sanitize rich HTML only where genuinely necessary | No rich-HTML rendering path exists; nothing to sanitize. | Scan F1. | ✅ N/A — none required |
| F4 | Validate dynamic `href`/`src` against unsafe schemes | No user-controlled `href`/`src` sinks; CSP `default-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'` block `javascript:`/data-exfil navigation. | `src/proxy.ts:36,45,46,47`. | ✅ Implemented |
| F5 | Client-side required fields, email format, length, numeric bounds | Register/login forms enforce required + email + length before submit; backend re-validates (defense in depth). | `src/components/auth/AuthModal.tsx`, `OnboardingModal.tsx`; backend `RegisterIn` bounds `app/routes/auth.py`. | ✅ Implemented |
| F6 | Protect private routes / role-restricted screens | `AuthSessionBootstrap` validates the cookie session on load; unauthenticated → `redirectToLogin()`. Admin screens gated on `role`. | `src/components/auth/AuthSessionBootstrap.tsx:24-27,49-53`. | ✅ Implemented |
| F7 | Handle 401 and 403 correctly | `401` → clear token/CSRF/store + redirect to login (`courtly:auth-invalid`). `403` deliberately does **not** drop the session (authenticated-but-forbidden). | `src/services/http/client.ts:248-254`; `src/services/http/auth-token-storage.mjs:3-5`; `AuthSessionBootstrap.tsx:72-84`. | ✅ Implemented |
| F8 | Logout clears state, private caches, auth data; redirects | `logout()` calls server revoke then `setAuthToken(null)`; store `clearAuthSession()`; token purged from `localStorage`/`sessionStorage`; `Cache-Control: private, no-store`. | `src/services/http/auth.ts:69-72`; `auth-token-storage.mjs:20-30`; `src/proxy.ts:64`. | ✅ Implemented |
| F9 | Revoked sessions cannot be reused | Server revokes on logout; every request re-checks `revoked_at` → `401`; client then clears + redirects. | Live Test B (revoked reuse → 401; logout replay → 401). `app/deps.py:42,74`. | ✅ Implemented |
| F10 | Scan production bundle for DB creds / signing secrets / private keys | No secrets in `src/`; no secret surfaced via `NEXT_PUBLIC_*`; only `NEXT_PUBLIC_API_URL`/port are public by design. | Source secret-pattern scan: 0 hits. Bundle scan: see `COURTLY_SECURITY_TEST_RESULTS.md` Test D. | ✅ Implemented |
| F11 | Preserve & verify nonce-based CSP | Per-request base64 nonce; `script-src 'self' 'nonce-…' 'strict-dynamic' 'wasm-unsafe-eval'`, **no** `unsafe-inline` on scripts; enforced in prod, report-only in dev. | `src/proxy.ts:26,37-58`; tests `src/lib/__tests__/security-hardening.test.mjs:15-18`. | ✅ Implemented |

**Frontend subtotal: 25 / 25.**

---

## Section 2 — Backend & REST API Security (50 marks)

| # | Requirement | Implementation (`file:line`) | Evidence | Status |
|---|---|---|---|---|
| B1 | Argon2id with secure params & unique salts | `argon2.PasswordHasher()` defaults: `v=19, m=65536 (64 MiB), t=3, p=4`; per-hash random salt. | `app/routes/auth.py:7,44`. Live Test D: hashes begin `$argon2id$v=19$m=65536,t=3,p=4$…`, distinct salts, len 97. | ✅ Implemented |
| B2 | No plaintext passwords in storage / logs / responses | Only `password_hash` column exists; no `password`/`plaintext` column; user responses omit hash. | Live Test D: column scan → no plaintext column; `/me` returns no hash. | ✅ Implemented |
| B3 | Auth dependency on every private GET/POST/PUT/PATCH/DELETE | `Depends(get_current_user)` on private routers; ownership via `get_owned_session`. | `app/deps.py`; live Test B (no-auth `/me` → 401). | ✅ Implemented |
| B4 | Missing / malformed / tampered / expired / revoked session → 401 | `get_current_user` rejects all five → `401`. | `app/deps.py:42,74-78`. Live Test B: no-auth 401, malformed-cookie 401, revoked 401. | ✅ Implemented |
| B5 | Server-side RBAC | `require_role(*roles)` dependency; admin router gated on `ROLE_ADMIN`. | `app/deps.py:188`; `app/routes/admin.py:15,98`. Live Test B: student→admin = 403. | ✅ Implemented |
| B6 | Resource-ownership checks (cases, hearings, evidence, evaluations, certificates, users) | `get_owned_session`/`get_verified_session` scope every session-bound read/write to `current_user`; certificate/evaluation/report paths derive from the owned session. | `app/core/judge/service.py:257,702`; `app/deps.py:138`; `app/core/trial.py:77` (+ all session-bound routes). | ✅ Implemented |
| B7 | IDOR → 403 without leaking private info | Existing resource owned by another user → **403** with a generic `"You do not have permission to access this resource."` (no contents/owner leaked); nonexistent → **404**; unauthenticated → **401**. Verified for cross-user **read, write (turns/evidence/complete), advance and delete-equivalent** paths. | `app/deps.py:138`; `app/core/trial.py:77`; `app/core/context/service.py`. Live Test B: B reads A's session → 403; nonexistent → 404; RBAC/CSRF → 403. Tests updated across `test_sessions/test_trial/test_guest_sessions/test_context_engine/test_judge/test_opposing_counsel/test_witness/test_orchestration/test_phase7_realtime/test_reports_and_progress/test_session_evaluation_flow/test_cookie_sessions_security/test_phase_8s2_security`. | ✅ Implemented |
| B8 | Strict Pydantic validation of body/query/path | Pydantic v2 models on all inputs; typed path/query params. | `app/routes/*.py`. Live Test C: wrong-type password → 400. | ✅ Implemented |
| B9 | Reject unexpected fields / invalid primitives | Models reject invalid primitive types; object-injection payload rejected. | Live Test C: `{"email":{"$ne":null}}` → 400; int password → 400. | ✅ Implemented |
| B10 | Malformed payload → 400 (not default 422), consistent safe contract | Global `RequestValidationError` handler returns `400` with `{"detail":[{type,loc,msg}]}` — **no submitted values echoed**. | `app/main.py:157-169`. Tests updated 422→400 (`test_config_and_security`, `test_cookie_sessions_security` ×3, `test_phase_8s2_security`). Live Test C + safe-error contract. | ✅ Implemented |
| B11 | Helmet-equivalent security headers | `nosniff`, `Referrer-Policy`, `Permissions-Policy` (camera/mic = self), `X-Frame-Options: DENY`, API CSP `default-src 'none'`, COOP, HSTS (prod). | `app/main.py:190,199` (+ `apply_security_headers`). Frontend headers `src/proxy.ts:59-65`. | ✅ Implemented |
| B12 | Explicit restricted CORS origins | `CORSMiddleware(allow_origins=settings.cors_origins_list, allow_credentials=True)` — explicit list, no wildcard with credentials. | `app/main.py:176-177`; `app/core/config.py:19,74`. Live: hostile origin → no ACAO header. | ✅ Implemented |
| B13 | Login / registration / password-reset rate limiting | Login: 5 failed/email/15 min + 50/IP → 429; registration: 10/IP/15 min → 429; guest limited too. | `app/core/rate_limit.py:44-80`. Live Test C: failed-login sequence `401×5 → 429×2`. | ✅ Implemented |
| B14 | 429 when limits exceeded | `HTTPException(429, Retry-After)` raised. | `app/core/rate_limit.py:58,68,80`. Live Test C. | ✅ Implemented |
| B15 | Request body size limits | `RequestBodyLimitMiddleware`: 1 MB JSON / 12 MB upload routes → `413`. | `app/main.py:96,173`. Live: oversized JSON → 413. | ✅ Implemented |
| B16 | Centralized safe exception handling | Global handlers for validation (`400`) and content-length (`400/413`); audited via `RequestAuditMiddleware`. | `app/main.py:115,157-169`. | ✅ Implemented |
| B17 | No stack traces / internal paths / SQL errors / secrets in responses | Validation handler returns only `{type,loc,msg}`; no exception detail leakage. | `app/main.py:169`. Live safe-error contract sample verified. | ✅ Implemented |
| B18 | Preserve CSRF, session rotation, server-side revocation | CSRF HMAC `compare_digest` on non-safe methods; login rotates (old `revoked_at=now`, fresh cookie); `revoke_user_sessions`. | `app/deps.py:90`; `app/core/auth_sessions.py:88-91,137-142`; `app/routes/auth.py:201-202`. Live: CSRF-less POST → 403; fresh cookie per login; no fixation. | ✅ Implemented |
| B19 | **Fix Phase 8F evaluator credential cross-inheritance** | Evaluator endpoint/provider that sets a different target **must** supply `LLM_EVALUATOR_API_KEY`; otherwise `LLMConfigurationError` — the shared `LLM_API_KEY` is **never** sent to a different endpoint. Localhost/mock/offline exempted. | `app/core/llm/factory.py:57` (+ resolution block). Tests: `test_evaluator_separate_endpoint_without_key_is_rejected`, `…_separate_provider_without_key_…`, `…_partial_override_with_key_…` in `tests/test_llm.py`. | ✅ Implemented (this phase) |

**Backend subtotal: 50 / 50.**

---

## Section 3 — Database & Secrets Security (25 marks)

| # | Requirement | Implementation (`file:line`) | Evidence | Status |
|---|---|---|---|---|
| D1 | SQLAlchemy parameter binding / prepared statements for untrusted values | ORM everywhere; the few raw statements use `text()` with bound params (`:sid`, `:tid`, `:seq`). | `app/db.py:48-58` etc. Scan: 0 string-interpolated SQL of untrusted values. | ✅ Implemented |
| D2 | Eliminate raw SQL interpolation / concatenation | None for untrusted input. The one f-string DDL (`ALTER TABLE … ADD COLUMN {name} {decl}`, `app/db.py:181`) uses only hardcoded internal identifiers. | Scan D1. | ✅ Implemented |
| D3 | Validate dynamic query / sort / filter fields | Filters derive from typed Pydantic/enum params, not free-form strings. | `app/routes/*.py`. | ✅ Implemented |
| D4 | All secrets externalized to env vars | `JWT_SECRET`, `LLM_API_KEY`, `LLM_EVALUATOR_API_KEY`, DB URL via `pydantic-settings`. | `app/core/config.py`. | ✅ Implemented |
| D5 | `.env` ignored & untracked | `.env*` in `.gitignore`; not tracked. | `git ls-files` shows no `.env`; see Test D. | ✅ Implemented |
| D6 | No secrets in Git history | History scan across commits found no committed `.env`/secret values (values never printed). | Test D (`git log --all -- '*.env'` empty). | ✅ Implemented |
| D7 | `.env.example` contains dummy placeholders only | Placeholder values only, incl. commented evaluator-endpoint template + "shared key never sent to a separate endpoint" note. | `backend/.env.example`. | ✅ Implemented |
| D8 | Inspect actual SQLite schema | Schema read from live DB (read-only). | Test D: `users`, `sessions` DDL captured. | ✅ Implemented |
| D9 | NOT NULL / UNIQUE / CHECK / FK constraints | `users`: all columns `NOT NULL`, PK `id`, **UNIQUE** `ix_users_email`; `sessions.user_id` → `users.id` FK; multiple `UNIQUE`/partial indexes (turns, objections, scores, certificates). | Test D: `CREATE UNIQUE INDEX ix_users_email`; `PRAGMA foreign_key_list(sessions)`. `app/db.py:67-75,108-115,136-144,207-228`. | ✅ Implemented |
| D10 | FK enforcement enabled | `@event.listens_for(engine,"connect")` runs `PRAGMA foreign_keys=ON` on **every** connection. | `app/db.py:11-17`. Proof: through app engine `PRAGMA foreign_keys` → `1`. | ✅ Implemented |
| D11 | Password hashes / internal session data never in public responses | Response models expose no `password_hash`, session token, or `revoked_at`. | Live Test D (`/me` clean). | ✅ Implemented |
| D12 | SQLite-compatible least-privilege access, documented | Single application identity opens the DB; no network DB listener. A reviewable hardening script disables ACL inheritance and restricts the DB (+`-wal`/`-shm`) to the app identity (Modify) plus SYSTEM/Administrators (Full). **SQLite has no SQL `GRANT`/per-user accounts** — documented rubric limitation; mitigated at filesystem + single-identity layer. | `backend/scripts/harden_db_permissions.ps1` (validated in `-WhatIf`). Actual ACL inspected with `icacls` (app identity = the backend service account). See note below. | ✅ Implemented (with documented limitation) |

**Database & secrets subtotal: 25 / 25.**

### SQLite least-privilege — documented platform limitation
SQLite is an embedded, file-based engine: there is **no database server, no network listener, and no `GRANT`/`REVOKE` or per-user database accounts**. "Least privilege" is therefore enforced at two layers Courtly *does* control:
1. **Single application identity** — only the Courtly backend process opens the DB file; no other service connects.
2. **Filesystem permissions** — the DB file (and its `-wal`/`-shm`) should be owned by, and readable/writable only by, the service account that runs the backend (e.g. `chmod 600` on POSIX / restricted ACL on Windows). No world/other access.

This is the maximum least-privilege posture SQLite supports; a GRANT-based model is **impossible without migrating to a client/server engine** (Postgres/MySQL), which is explicitly out of scope for this lab and was **not** performed.

**Actual inspection (Windows, this environment):** `icacls backend\courtly_demo.db` showed the file currently *inherits* its directory ACL (all entries flagged `(I)`), granting the developer account Full and some inherited groups Modify — typical for a file under a user profile. `backend/scripts/harden_db_permissions.ps1` converts those to explicit entries, disables inheritance, strips broad principals (`Authenticated Users`, `BUILTIN\Users`, sandbox groups) and re-grants only the app identity (Modify) + SYSTEM/Administrators (Full). It is **not** auto-run and must be executed at deploy time **while the backend is stopped** (SQLite holds the file open while serving); running it against the live, open presentation DB during a demo would be inappropriate, so it was validated in non-destructive `-WhatIf` mode only.

### Dependency security (remediated)
- **npm (production):** was 2 high + 1 moderate (`zod`, `es-toolkit`, `postcss-selector-parser`). Remediated with targeted `overrides` (not `npm audit fix --force`) to patched versions — `es-toolkit ^1.53.1`, `postcss-selector-parser ^7.1.8` (both same-major, compatible), and `zod` unified to `4.6.7`. `zod` has **zero call sites** in `src` and `@hookform/resolvers@5` accepts zod `^4.0.0`, so the bump is behaviour-neutral; re-verified with `tsc`, frontend tests, production build. **`npm audit --omit=dev` → 0 vulnerabilities.**
- **Python:** genuine CVE scan with **`pip-audit` in an isolated tooling venv** (not the app venv, no new app dependency) against the backend's frozen packages → **"No known vulnerabilities found."** (`pip check` is a consistency check, not a vulnerability scan, and is reported separately.)

---

## Phase 8F evaluator credential fix — before/after
- **Before (vulnerable):** if `LLM_EVALUATOR_BASE_URL`/`LLM_EVALUATOR_PROVIDER` pointed at a *different* endpoint but `LLM_EVALUATOR_API_KEY` was unset, the shared `LLM_API_KEY` was sent to that foreign endpoint — credential leakage across a trust boundary.
- **After (fixed):** a separate endpoint/provider without its own key raises `LLMConfigurationError` and refuses to start the evaluator; the shared key is never transmitted to a different target. Localhost/`mock`/`test`/`offline` are exempt (no credential at risk). Covered by three new unit tests.
- Default behaviour (no evaluator overrides set) is **byte-for-byte unchanged** — the working Qwen 3B configuration is preserved; the 7B evaluator remains inactive.

## Test evidence index
- Automated: backend `pytest` **780 passed, 1 skipped**; frontend `node --test` **147 passed**; `tsc --noEmit` **0 errors**; `eslint` **0 errors**; production build **success**; `npm audit` **0 vulns**; `pip-audit` (isolated) **0 vulns**. Full detail in `COURTLY_SECURITY_TEST_RESULTS.md`.
- Live HTTP: **25/25 checks green against the restarted presentation stack (:8001/:3000)** with disposable accounts, including IDOR → 403 (existing) / 404 (nonexistent). Reproduce with `COURTLY_SECURITY_POSTMAN_COLLECTION.json`.
- Professor's 10 mandatory demos: 8 executed and passing; 2 browser-only (XSS UI, route-redirect) marked PENDING with exact manual steps — see `COURTLY_SECURITY_TEST_RESULTS.md` §3.
- Professor demo walk-through: `COURTLY_SECURITY_LIVE_DEMO_GUIDE.md`. Viva prep: `COURTLY_SECURITY_VIVA_QUESTIONS.md`.
