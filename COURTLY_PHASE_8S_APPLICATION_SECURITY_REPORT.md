# Courtly Phase 8S — Application Security Report

## Scope and implementation

This change adds a browser authentication path based on a server-backed, revocable session. The browser receives an opaque `courtly_session` cookie scoped to `/api/v1`, with `HttpOnly`, `SameSite=Lax`, and `Secure` in production. The database stores only a SHA-256 digest of the opaque session id. Idle and absolute expiration are checked server-side; logout revokes the row, and a new browser login rotates the prior session. Existing bearer-token support remains for non-browser/API clients.

Cookie-authenticated mutations require a per-session HMAC-derived CSRF token. Supplied `Origin` values must exactly match configured CORS origins. CORS no longer uses the previous broad LAN regex. Forwarded client IP values are used only when the immediate peer is in `TRUSTED_PROXY_IPS`.

The backend adds security response headers, production HSTS, bounded request bodies, and scoped rate limits on authentication and expensive routes. Authenticated API responses are `no-store`. Registration and selected request fields have explicit bounds. Passwords continue to use Argon2id and database access continues to use SQLAlchemy ORM. A scan found no application raw-HTML rendering sink; that source check is not a substitute for browser security testing.

The frontend no longer stores or sends browser bearer tokens. It clears any legacy local/session storage token and uses credentialed requests with CSRF headers. A Next.js proxy applies nonce-based CSP, including a report-only policy in development. The root layout is dynamically rendered to support a fresh nonce per request.

## Verification

- Focused cookie/session security tests: passed (see final run below).
- Frontend regression suite: **144 passed, 0 failed**.
- TypeScript `tsc --noEmit`: passed.
- Targeted ESLint: passed.
- Targeted Ruff: passed.
- Full backend suite after Phase 8S.1 security tests: **733 passed, 1 skipped, 0 failed** in 187.25s. Seven existing Starlette HTTP 422 deprecation warnings remain. An earlier run produced 672 passes, 1 skip, and 57 setup errors because its output log was incorrectly stored inside pytest's cleanup directory. Moving the log outside `--basetemp` resolved the test invocation defect; no production-code change was needed for those errors.
- `git diff --check`: passed, with only Git line-ending notices.
- The first guarded production build exposed a real Next.js prerender error: root-layout `connection()` was outside Suspense under Cache Components. Moving the dynamic request work inside a Suspense boundary fixed it. The guarded production build then passed, including compilation, TypeScript, and static generation.
- After the guarded restart, `/api/v1/health` and `/courtroom` returned HTTP 200. The API emitted `no-store`, `nosniff`, and `DENY` frame headers; the page emitted nonce CSP, camera/microphone permissions, and `private, no-store`.
- An online SQLite backup was created before restart at `%TEMP%\Courtly\phase8s\courtly-live-before-phase8s-restart.sqlite` (442,368 bytes, integrity `ok`). Before and after restart, counts matched: **39 users, 67 sessions, 287 turns**. Post-restart integrity is `ok`, foreign-key violations are zero, and the additive `auth_sessions` table exists.
- Interactive browser/DevTools verification is unavailable in this environment. TLS termination and installed CA behavior are not verified; Caddy/mkcert are unavailable.

## Phase 8S.1 acceptance matrix

| Requirement | Implementation location | Evidence/test | Result | Limitation |
|---|---|---|---|---|
| Browser token confidentiality | `src/services/http/auth-token-storage.mjs`, `src/services/http/client.ts`, `src/services/http/auth.ts` | `auth-token-storage.test.mjs`; `real-auth-and-dashboard.test.mjs`; `session-evaluation-flow.test.mjs` | Pass: no bearer is stored or sent by browser service; legacy keys are removed | Physical browser storage panel unavailable |
| Secure session cookie attributes | `backend/app/core/auth_sessions.py`; production settings in `backend/app/core/config.py` | `test_browser_login_uses_httponly_cookie...`; new secure-cookie test | Pass in automated response checks: HttpOnly, host-only, Path, SameSite, Max-Age; Secure when enabled | Actual production HTTPS cookie delivery pending |
| Session fixation/rotation | `backend/app/core/auth_sessions.py`, `backend/app/routes/auth.py` | `test_login_rotates_existing_cookie_session`; new attacker-cookie replacement test | Pass: login issues a different opaque id and revokes old session | Tested via TestClient, not browser |
| Logout revocation and expiry | `backend/app/deps.py`, `backend/app/routes/auth.py` | logout replay, idle expiry, absolute expiry tests | Pass: revoked/replayed and expired sessions return 401 | Browser logout path not observed manually |
| CSRF and Origin | `backend/app/deps.py`, `backend/app/core/auth_sessions.py` | `test_cookie_mutations_require_csrf_and_trusted_origin` | Pass: absent/wrong token and hostile Origin rejected; valid token/origin accepted | Browser console/network confirmation pending |
| CORS | `backend/app/main.py`, `backend/app/core/config.py` | `test_untrusted_cors_preflight_has_no_allow_origin_grant`; config wildcard/HTTPS tests | Pass: hostile preflight receives no allow-origin; wildcard and insecure production origins rejected | Only configured local HTTP origins used in current demo |
| SQL injection prevention | SQLAlchemy ORM route queries and Pydantic request models | SQL-like login payload returns 422; account/auth route tests | Pass for tested input paths; payload is treated as a string/invalid email, not query syntax | No external database penetration test; code review plus tests only |
| NoSQL injection | No NoSQL database/query layer exists; request models enforce typed email fields | NoSQL-style `{"$ne": null}` email payload returns 422 | Pass for authentication input; no MongoDB dependency found | Not applicable beyond typed request validation |
| Stored XSS | JSON API contracts, React text rendering, no raw HTML sink | `test_stored_html_payload_remains_text_in_the_json_profile_contract`; frontend repository sink scan | Pass: text remains JSON and source scan finds no `dangerouslySetInnerHTML`, `innerHTML`, `insertAdjacentHTML`, or `document.write` | No browser DOM execution test possible |
| Reflected XSS | FastAPI JSON validation responses | New reflected-script email test | Pass: malformed script-shaped value receives JSON 422, not HTML | Additional reflected URL routes not exhaustively fuzzed |
| DOM XSS | React rendering plus `src/services/http/__tests__/real-auth-and-dashboard.test.mjs` source scan | Scan across TS/TSX/JS/JSX | Pass for known dangerous HTML sinks | Static sink scan cannot prove every semantic DOM flow safe |
| Broken access control/account isolation | `backend/app/deps.py` and route ownership checks | Cookie cross-account hearing and private-consultation test; existing route RBAC suites | Pass: stranger receives 404 for another account's hearing/private consultation | Automated disposable DB only |
| Session guest binding | `backend/app/deps.py`, `backend/app/routes/auth.py` | guest cookie binding test | Pass: browser guest identity remains bound to its hearing | Browser refresh not physically exercised |
| Rate limiting | `backend/app/core/rate_limit.py` and scoped route calls | sixth failed login, cross-email login IP, registration, expensive-action tests | Pass: limits reject with 429 and Retry-After where applicable | In-memory limit state is per process; distributed multi-worker quota sharing is not implemented |
| Secret exposure | `backend/app/core/config.py`, `.env.example`, auth responses | auth tests assert no password hash/token in browser response; source/config preflight with values withheld | Pass in tested paths | No external secret scanner or deployed log review was run |
| Bearer API compatibility/expiry | `backend/app/routes/auth.py`, `backend/app/deps.py` | New legacy bearer success and expired-token rejection test | Pass: non-browser client authenticates; expired JWT receives 401 | Bearer revocation differs from server-backed cookie revocation until JWT expiry |
| Security headers and CSP | `backend/app/main.py`, `src/proxy.ts`, `src/app/layout.tsx` | automated header test; production `/courtroom` smoke response | Pass: nonce CSP, frame denial, nosniff, referrer, permissions and no-store observed | CSP console and MediaPipe/audio runtime compatibility pending actual browser |
| TLS, Secure cookie, HSTS | Deployment example `deploy/courtly-local-https.Caddyfile.example`; settings/proxy | Config inspected; TLS utilities unavailable | Not runtime-verified | No Caddy, mkcert, browser host, or installed dev CA. No trust-store changes were attempted. Production TLS proxy remains a deployment requirement |
| Student data preservation | Additive `AuthSession` table | online pre/post backup, SQLite integrity and count comparison | Pass: 39 users, 67 sessions, 287 turns unchanged; zero FK violations | Local SQLite demo only |
| Courtroom feature regression | Existing session, roles, voice, client, RAG, report, subscription and frontend suites | full backend/frontend suites and production build | Pass: existing regression baseline plus targeted additions passed | Representative live camera/microphone/audio workflows still need browser/device verification |

The targeted cookie/session and configuration suites passed **29/29**. Full backend regression passed **733/733**, with one skip. Frontend regression passed **144/144**. TypeScript, targeted ESLint, targeted Ruff, and the guarded production build passed. No application runtime code changed during Phase 8S.1; the running guarded app was not restarted again.

## Runtime and data handling

The app was launched by `scripts/start_courtly_presentation.ps1`; the launcher state identifies this exact merged checkout. Restart used the guarded stop/start scripts. The online pre-restart backup and count comparison confirmed that no existing student row changed. `AuthSession` is an additive table.

## Deployment requirements and limitations

Set a unique secret of at least 32 characters, set `SESSION_COOKIE_SECURE=true`, and list only exact HTTPS origins in `CORS_ORIGINS` for production. Set `TRUSTED_PROXY_IPS` only to actual reverse proxy peer addresses. Terminate TLS at a configured reverse proxy and ensure proxy/header trust matches deployment. The example Caddy config is provided as a starting point, not evidence of a deployed TLS setup.

Legacy non-browser bearer tokens remain available for API compatibility and do not have the same immediate server-side revocation semantics as browser sessions. They should be treated as a compatibility path, not the browser authentication mode.

## Remaining verification

Live browser checks for cookie flags, CSRF behavior, login/logout, idle expiration, CSP console violations, camera/microphone permission behavior, and full UI workflows remain pending because the browser access host and native pipe are unavailable. A local TLS server with an explicitly trusted development certificate was not feasible with the installed toolchain: Caddy, mkcert, OpenSSL, and the Python `cryptography` package are unavailable. No certificate was trusted system-wide and certificate verification was not disabled. Production TLS/HSTS through a real proxy remains pending. The browser login cookie/CSRF/revocation semantics were exercised through backend TestClient regression cases, not a physical browser. The guarded local demo uses HTTP, so production `Secure` cookie and HSTS behavior are not claimed as runtime-verified.

## References

- [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- [OWASP CSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- [OWASP Content Security Policy Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Content_Security_Policy_Cheat_Sheet.html)
- [OWASP HTTP Headers Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html)
- [OWASP CORS Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/CORS_Security_Cheat_Sheet.html)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
