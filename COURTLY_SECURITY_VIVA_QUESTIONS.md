# Courtly — Security Viva Questions & Model Answers

**Written for:** the student defending Courtly in the lab viva (and the examiner marking it).
Each answer points to the exact mechanism and `file:line` so claims are checkable.

---

## A. Session & authentication

**Q1. Why opaque HttpOnly cookie sessions instead of JWT in the browser?**
Because the token must not be readable by JavaScript. An opaque session ID in an `HttpOnly`, `SameSite` cookie cannot be stolen by XSS, and — unlike a stateless JWT — it can be **revoked server-side instantly** (logout, forced sign-out). We keep a bearer path only for non-browser automation, under the same revocation checks. See `app/deps.py`, `app/core/auth_sessions.py`.

**Q2. What happens to a session on logout, and can it be replayed?**
Logout sets `revoked_at` on the session server-side (`app/routes/auth.py:201-202`, `auth_sessions.py:137`). Every subsequent request re-checks `revoked_at` (`app/deps.py:42,74`) and returns `401`. The client then clears state and redirects to login. We demonstrate replay → `401` live.

**Q3. How do you prevent session fixation?**
Login issues a **fresh** session and revokes the previous active one (`auth_sessions.py:88-91`), so a pre-authentication session ID cannot be reused post-login. The live run shows a new cookie on each login.

**Q4. Missing vs malformed vs expired vs revoked session — what does each return?**
All four return `401` from `get_current_user` (`app/deps.py:42,74-78`). We do not distinguish them in the response (no information leak about *why*).

---

## B. Passwords & secrets

**Q5. How are passwords stored?**
Argon2id via `argon2.PasswordHasher()` (`app/routes/auth.py:44`) with defaults `v=19, m=65536 (64 MiB), t=3, p=4` and a unique random salt per hash. The DB stores only `password_hash`; there is no plaintext column. Verified live: hashes begin `$argon2id$v=19$m=65536,t=3,p=4$…`.

**Q6. How do you resist user enumeration and timing attacks on login?**
Unknown accounts are compared against a constant dummy Argon2 hash so the response time is similar whether or not the email exists, and the error message is identical. Combined with per-email rate limiting.

**Q7. Where are secrets, and how do you know none leaked to Git?**
All secrets are env vars loaded by pydantic-settings (`app/core/config.py`). `.env*` is gitignored (`.gitignore:38`, `backend/.gitignore:3-4`); `git ls-files` shows no tracked `.env`; `git log --all -- '*.env'` is empty. `.env.example` holds placeholders only (`JWT_SECRET=replace-with-…`).

**Q8. (Follow-up) You added a separate evaluator endpoint — how do you stop it leaking the main API key?**
If `LLM_EVALUATOR_BASE_URL`/`LLM_EVALUATOR_PROVIDER` targets a *different* endpoint without its own `LLM_EVALUATOR_API_KEY`, the factory raises `LLMConfigurationError` and refuses — the shared `LLM_API_KEY` is never sent to a foreign endpoint (`app/core/llm/factory.py:57`). Localhost/mock/offline are exempt (no credential at risk). Three unit tests cover it.

---

## C. Authorization & IDOR

**Q9. How is authorization enforced server-side?**
Every private route depends on `get_current_user`; role-gated routes add `require_role(ROLE_ADMIN)` (`app/deps.py:188`, `app/routes/admin.py:98`); resource access goes through `get_owned_session`, which scopes the row to `current_user`.

**Q10. What does IDOR on another student's session return, and why?**
An **existing** session owned by another user returns **`403 Forbidden`** with a generic `"You do not have permission to access this resource."`; a **nonexistent** id returns **`404`**; an unauthenticated request returns **`401`**. The `403` body reveals neither the resource's contents nor its owner. We considered returning `404` for the forbidden case as an anti-enumeration measure (a `403` confirms the id exists), but the rubric — and clear authorization semantics — call for `403`; we mitigate the residual enumeration risk with the generic message and by audit-logging every denied access (`audit_event("hearing_access","denied",…)`). Enforced centrally in `get_verified_session` (`app/deps.py`), `get_owned_session` (`app/core/trial.py`) and the context guard.

**Q11. Show a genuine `403`.**
A logged-in non-admin hitting `/api/v1/admin/*` → `403` (RBAC). A state-changing request without the CSRF header → `403`.

---

## D. Input validation & injection

**Q12. Why do malformed bodies return `400` and not FastAPI's `422`?**
The lab requires a consistent `400` contract. We installed a global `RequestValidationError` handler (`app/main.py:157-169`) returning `400` with `{"detail":[{type,loc,msg}]}`. Business-rule validation (e.g. password policy) still raises its own explicit codes. The body never echoes submitted values.

**Q13. How are SQL and NoSQL injection prevented?**
SQLAlchemy ORM parameter-binds every value; the few raw statements use `text()` with bound params (`:sid` etc.) — no string interpolation of untrusted input. A SQLi string in `email` fails *format* validation (`400`) and, even if it didn't, would be bound as a literal. An object payload `{"email":{"$ne":null}}` fails type validation (`400`) before any query. There is no MongoDB-style query to inject into.

**Q14. What stops a huge request from exhausting the server?**
`RequestBodyLimitMiddleware` (`app/main.py:96,173`) rejects >1 MB JSON (and >12 MB on upload routes) with `413` before the body is parsed.

---

## E. Headers, CORS, CSRF, CSP

**Q15. Walk through the CSP.**
`src/proxy.ts:35-51`: `default-src 'self'`; `script-src` = `'self'` + per-request nonce + `'strict-dynamic' 'wasm-unsafe-eval'`, no `'unsafe-inline'`; `object-src 'none'`; `base-uri 'self'`; `form-action 'self'`; `frame-ancestors 'none'`; `upgrade-insecure-requests` in HTTPS. Enforced in prod, report-only in dev.

**Q16. What security headers does the app set besides CSP?**
`X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(self), microphone=(self), …`, `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy: same-origin`, `Cache-Control: private, no-store`, and HSTS in HTTPS (`src/proxy.ts:59-65`; backend `app/main.py:190,199`).

**Q17. How is CORS restricted?**
`CORSMiddleware` with an explicit `allow_origins=settings.cors_origins_list` and `allow_credentials=True` (`app/main.py:176-177`). No wildcard with credentials. A hostile origin gets no `Access-Control-Allow-Origin`.

**Q18. How does CSRF protection work with cookie sessions?**
Double-submit: the client fetches a CSRF token (`GET /auth/csrf`) and echoes it in `X-CSRF-Token` on non-safe methods; the server compares with `hmac.compare_digest` (`app/deps.py:90`) and also checks the Origin. A state-changing request without a valid token → `403`.

---

## F. Database integrity

**Q19. What database constraints protect integrity?**
`users`: `NOT NULL` on all columns, PK `id`, **UNIQUE** `ix_users_email`. FK `sessions.user_id → users.id`. Partial/unique indexes enforce one pending objection per session, one score per criterion, one certificate per user (`app/db.py:67-75,108-115,136-144,207-228`).

**Q20. SQLite ignores foreign keys by default — how did you handle that?**
A SQLAlchemy `connect` event listener runs `PRAGMA foreign_keys=ON` on every connection (`app/db.py:11-17`). Verified: through the app engine, `PRAGMA foreign_keys` returns `1`.

**Q21. How do you apply least privilege on SQLite?**
SQLite has no server and no `GRANT`/per-user accounts, so least privilege is enforced by a single application identity opening the file and by filesystem ACLs restricting the DB file to the service account. A GRANT model would require a client/server DB, which is out of scope.

---

## G. Big-picture / trade-offs

**Q22. If an attacker achieved XSS anyway, what would they gain?**
Not the session: the cookie is `HttpOnly` and no token is in web storage. CSP `strict-dynamic` with a per-request nonce makes injecting runnable script hard in the first place. They could act within the current page's authenticated context, but could not exfiltrate the session token or persist it.

**Q23. What is the single biggest residual risk, honestly?**
Rate limiting and session storage are in-process/SQLite — fine for this single-node demo, but a production multi-node deployment would need shared stores (e.g. Redis) and a client/server database for GRANT-based least privilege and horizontal scale. These are deployment upgrades, not code vulnerabilities.

**Q24. How did you handle the dependency vulnerabilities?**
`npm audit` reported 3 (zod high, es-toolkit high, postcss-selector-parser moderate). I did **not** run `npm audit fix --force`. Instead I added targeted `overrides` to patched versions within the compatible range: `es-toolkit ^1.53.1` and `postcss-selector-parser ^7.1.8` (same major), and unified `zod` to `4.6.7`. `zod` is not imported anywhere in our source (0 call sites) and `@hookform/resolvers@5` supports zod 4, so the bump is behaviour-neutral — confirmed by re-running `tsc`, the frontend tests and the production build. Result: `npm audit` → 0 vulnerabilities. For Python I ran a real CVE scan with `pip-audit` in an **isolated** tooling venv (so it adds no dependency to the app) against the backend's frozen packages → no known vulnerabilities. `pip check` only checks dependency consistency, so I report it separately, not as a vulnerability scan.
