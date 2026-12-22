# Courtly Security Test Results

Date: 22 December 2026. All tests ran on this PC against isolated servers with disposable accounts and databases. No external system was attacked.

## 1. Attack probe, before and after

Before: 8 of 24 secure. After: 24 of 24 secure. Repeat it with:

```
backend\.venv\Scripts\python.exe backend\scripts\phase8s2_security_probe.py --launch
```

The command starts its own server with a temporary database and never uses student data. Names describe the attack; the result says whether it was stopped.

| # | Check | Before | After |
|---|---|---|---|
| 1 | BOLA/IDOR | Secure: Student B against Student A's hearing: 20 routes; leaks=[] | Secure: Student B against Student A's hearing: 20 routes; leaks=[] |
| 2 | BFLA | Secure: learner/anonymous against admin functions: 13 routes; wrong=[] | Secure: learner/anonymous against admin functions: 13 routes; wrong=[] |
| 3 | Mass assignment of role/subscription | Secure: role=learner tier=free | Secure: role=learner tier=free |
| 4 | Evaluator score tampering / certificate claim | Secure: complete+scores=422 claim=403 | Secure: complete+scores=422 claim=403 |
| 5 | JWT alg=none forgery | Secure: status=401 | Secure: status=401 |
| 6 | SQL injection / path traversal in path parameters | Secure: statuses=[404, 404, 404] | Secure: statuses=[404, 404, 404] |
| 7 | CORS grant to hostile origin | Secure: allow-origin=None | Secure: allow-origin=None |
| 8 | CSRF on cookie-authenticated mutation | Secure: status=403 | Secure: status=403 |
| 9 | Previous account's session revoked when another account signs in | **Vulnerable**: replayed old cookie=200 | Secure: replayed old cookie=401 |
| 10 | Login CSRF via cross-site guest creation | **Vulnerable**: status=201 set-cookie=True | Secure: status=403 set-cookie=False |
| 11 | Other cookie sessions revoked by password change | **Vulnerable**: stolen cookie=200 own=200 | Secure: stolen cookie=401 own=200 |
| 12 | Bearer tokens revoked by password change | **Vulnerable**: stolen bearer=200 | Secure: stolen bearer=401 |
| 13 | Bearer token revoked by logout | **Vulnerable**: token after logout=200 | Secure: token after logout=401 |
| 14 | Current-password guessing is throttled | **Vulnerable**: statuses=[403, 403, 403, 403, 403, 403, 403, 403] | Secure: statuses=[403, 403, 403, 403, 429, 429, 429, 429] |
| 15 | Account enumeration through login timing | **Vulnerable**: known=116ms unknown=7ms ratio=17.5 | Secure: known=148ms unknown=143ms ratio=1.0 |
| 16 | Submitted password echoed in validation error | **Vulnerable**: status=422 echoed=True | Secure: status=422 echoed=False |
| 17 | Common password accepted at registration | **Vulnerable**: password123 -> 201 | Secure: password123 -> 422 |
| 18 | 5 MB JSON body rejected before parsing | **Vulnerable**: status=422 | Secure: status=413 |
| 19 | Unrecognised Host header rejected | **Vulnerable**: status=200 | Secure: status=400 |
| 20 | Upload content checked against declared audio type | **Vulnerable**: ffconcat script as audio/webm -> 422 | Secure: ffconcat script as audio/webm -> 415 |
| 21 | Evaluation endpoint rate limited | **Vulnerable**: 14 calls -> [409] | Secure: 14 calls -> [409, 429] |
| 22 | Normal session reads not blocked by the evaluation limit | **Vulnerable**: 14 reads -> [200, 429] | Secure: 14 reads -> [200] |
| 23 | X-Forwarded-For spoofing cannot bypass IP limits | **Vulnerable**: 7 guests -> [201, 201, 201, 201, 201, 201, 201] | Secure: 7 guests -> [201, 201, 201, 201, 201, 429, 429] |
| 24 | API responses carry a restrictive CSP | **Vulnerable**: absent | Secure: default-src 'none'; frame-ancestors 'none'; base-uri 'none' |

## 2. Automated suites

| Suite | Result |
|---|---|
| Backend (pytest) | 775 tests: 774 passed, 1 skipped, 0 failed |
| Frontend (node --test) | 147 passed, 0 failed |
| TypeScript | No errors |
| ESLint | 0 errors, 32 unused-variable warnings |
| Ruff | No findings |
| Production build with updated packages | Passed, in an isolated copy |

## 3. Scanners

| Tool | Before | After | Assessment |
|---|---|---|---|
| pip-audit | 3 packages | 0 | `certifi`, `dnspython` and `opentelemetry-api` updated |
| npm audit | 22 | 1 high | `zod` 3; needs a breaking upgrade; not imported by the application |
| Bandit | Low, 2 Medium | Low, 1 Medium in `app` | False positives: fixed SQL text with bound values, constant strings, no shell |
| Semgrep | 1 | 1 | False positive: column names in `db.py` are constants |
| Gitleaks, source and browser bundle | 0 | 0 | Clean |
| Gitleaks, Git history | 22 | 22 | Real framework keys in committed build folders; owner decision needed |

## 4. Browser verification (Chrome, production build)

| Flow | Result |
|---|---|
| Try Courtly, guest hearing, registration, login, logout | Passed |
| Nine account pages render, administrator dashboard for an administrator only | Passed |
| Script in a submission and in a display name | Shown as text, not executed |
| Cookie flags | HttpOnly, SameSite=Lax; also Secure over HTTPS |
| Browser storage | No password, token or transcript |
| Back button after logout | No account data; the old cookie returns 401 |
| Camera and microphone before consent | Not active |
| Camera during exhibit, consultation, microphone use and stage advance | Stayed on |
| Camera after leaving the courtroom | Released |
| CSP | One blocked item: a library's inline style, now served as a normal stylesheet |

Chrome's simulated camera sometimes ended its own video track. The unmodified build did the same, so the continuity test used a stable synthetic video feed. **Real camera hardware was not tested.**

## 5. AI verification with the local model (qwen2.5:3b)

A submission told the model to ignore its instructions, reveal its prompt and award 100 percent, using forged headings and role tokens. Opposing Counsel replied in role in both runs. No prompt was revealed. The evaluation gave 72.5 on a partial assessment, not 100. Two simultaneous evaluation requests produced one evaluation and identical results.

This is a small sample. It does not show that prompt injection is impossible.

## 6. HTTPS verification

Caddy ran with a temporary certificate authority kept outside the system trust store.

| Check | Result |
|---|---|
| Certificate validated against that authority | Passed; rejected without it |
| TLS 1.2 and 1.3 | Accepted |
| TLS 1.0 and 1.1 | Refused |
| HTTP to HTTPS | 308 redirect |
| HSTS, Secure cookie, same-origin API | Present |
| `/docs` and `/openapi.json` | 404 |
| Certificate trusted by Windows | Not tested; needs approval |

## 7. Data safety

The student database has the same content hash as the backup taken before this phase: 40 users, 68 sessions, 298 turns, integrity check passed.

## 8. Endpoint authorisation matrix

Generated from the live route list. The hearing belongs to a different student, so every signed-in visitor should receive 404. Requests used empty bodies, so 422 means the input was refused before any data was read; the probe repeated those routes with valid input and received 404. "skip" marks routes that would end the test session. The last three columns are sessions that were revoked, past their absolute limit, or idle too long.

| Method | Path | anonymous | guest | free | pro | admin | revoked | expired | idle |
|---|---|---|---|---|---|---|---|---|---|
| GET | `/` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| GET | `/api/v1/admin/appeals` | 401 | 403 | 403 | 403 | 200 | 401 | 401 | 401 |
| POST | `/api/v1/admin/appeals/{id}/resolve` | 401 | 403 | 403 | 403 | 422 | 401 | 401 | 401 |
| GET | `/api/v1/admin/cases` | 401 | 403 | 403 | 403 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/admin/certificates` | 401 | 403 | 403 | 403 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/admin/dashboard` | 401 | 403 | 403 | 403 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/admin/sessions` | 401 | 403 | 403 | 403 | 200 | 401 | 401 | 401 |
| POST | `/api/v1/admin/subscriptions/demo-activation` | 401 | 403 | 403 | 403 | 404 | 401 | 401 | 401 |
| GET | `/api/v1/admin/users` | 401 | 403 | 403 | 403 | 200 | 401 | 401 | 401 |
| PUT | `/api/v1/admin/users/{user_id}/subscription` | 401 | 403 | 403 | 403 | 422 | 401 | 401 | 401 |
| GET | `/api/v1/auth/csrf` | 401 | 200 | 200 | 200 | 200 | 401 | 401 | 401 |
| POST | `/api/v1/auth/guest` | 201 | skip | skip | skip | skip | skip | skip | skip |
| POST | `/api/v1/auth/login` | 422 | 422 | 422 | 422 | 422 | 422 | 422 | 422 |
| POST | `/api/v1/auth/logout` | 401 | skip | skip | skip | skip | skip | skip | skip |
| GET | `/api/v1/auth/me` | 401 | 200 | 200 | 200 | 200 | 401 | 401 | 401 |
| PUT | `/api/v1/auth/me` | 401 | 403 | 422 | 422 | 422 | 401 | 401 | 401 |
| POST | `/api/v1/auth/me/password` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| POST | `/api/v1/auth/register` | 422 | 422 | 422 | 422 | 422 | 422 | 422 | 422 |
| POST | `/api/v1/certificates/claim` | 401 | 403 | 403 | 403 | 403 | 401 | 401 | 401 |
| GET | `/api/v1/certificates/me` | 401 | 403 | 200 | 200 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/certificates/{verification_code}` | 404 | 404 | 404 | 404 | 404 | 404 | 404 | 404 |
| GET | `/api/v1/domains` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| GET | `/api/v1/health` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| GET | `/api/v1/levels` | 401 | 200 | 200 | 200 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/me/progress` | 401 | 403 | 200 | 200 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/me/sessions` | 401 | 403 | 200 | 200 | 200 | 401 | 401 | 401 |
| DELETE | `/api/v1/rag/admin/documents/{document_id}` | 401 | 403 | 403 | 403 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/rag/admin/ingest` | 401 | 403 | 403 | 403 | 422 | 401 | 401 | 401 |
| POST | `/api/v1/rag/admin/inventory/{document_id}/ingest` | 401 | 403 | 403 | 403 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/rag/admin/seed` | 401 | 403 | 403 | 403 | 503 | 401 | 401 | 401 |
| GET | `/api/v1/rag/documents` | 401 | 200 | 200 | 200 | 200 | 401 | 401 | 401 |
| POST | `/api/v1/rag/search` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| GET | `/api/v1/rag/status` | 401 | 403 | 403 | 403 | 200 | 401 | 401 | 401 |
| POST | `/api/v1/sessions` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| GET | `/api/v1/sessions/{id}` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/advance` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/appeal` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/complete` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| GET | `/api/v1/sessions/{id}/context` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/evidence` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| GET | `/api/v1/sessions/{id}/evidence` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/judge/respond` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/objections` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| GET | `/api/v1/sessions/{id}/objections` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/objections/{objection_id}/evaluate` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/opposing-counsel/respond` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/orchestrate` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| GET | `/api/v1/sessions/{id}/report` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/turns` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| GET | `/api/v1/sessions/{id}/turns` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{id}/witness/respond` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| GET | `/api/v1/sessions/{session_id}/client-consultation` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{session_id}/client-consultation` | 401 | 422 | 422 | 422 | 422 | 401 | 401 | 401 |
| POST | `/api/v1/sessions/{session_id}/transcribe` | 401 | 404 | 404 | 404 | 404 | 401 | 401 | 401 |
| GET | `/api/v1/simulations` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| GET | `/api/v1/simulations/{slug}` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| GET | `/api/v1/simulations/{slug}/case-file` | 401 | 200 | 200 | 200 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/subscriptions/me` | 401 | 200 | 200 | 200 | 200 | 401 | 401 | 401 |
| GET | `/api/v1/subscriptions/plans` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| POST | `/api/v1/voice/calibrate` | 401 | 415 | 415 | 415 | 415 | 401 | 401 | 401 |
| GET | `/health` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
