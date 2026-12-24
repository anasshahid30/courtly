# Courtly — Security Live Demo Guide

**Written for:** the professor conducting the live lab evaluation.
**Goal:** demonstrate, in ~15 minutes, that every rubric control is real — with the exact files to open, the exact requests to run, and what each mechanism prevents.

> **Safety:** run the HTTP demo against an **isolated** backend (own SQLite file, `LLM_PROVIDER=mock`), not the live presentation database. Use the disposable accounts the collection creates. Nothing here writes to real student data.

---

## 0. One-time setup (2 min)

```bash
# From the repo root, start a throwaway backend on :8010 (isolated DB, mock LLM)
cd backend
DATABASE_URL="sqlite:///./sec_demo.db" LLM_PROVIDER=mock JWT_SECRET=demo-only-not-a-real-secret \
CORS_ORIGINS="http://localhost:3000" RAG_ENABLED=false \
./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Then in Postman: **Import** `COURTLY_SECURITY_POSTMAN_COLLECTION.json` and `COURTLY_SECURITY_POSTMAN_ENVIRONMENT.example.json`, select the environment, and use **Collection Runner** top-to-bottom. (Or reproduce with the `curl` lines below.)

When finished: `Ctrl-C` the backend and delete `backend/sec_demo.db*`.

---

## 1. Frontend security (25) — files + what to show

| Show this | Open | What it proves |
|---|---|---|
| **Nonce CSP, per request** | `src/proxy.ts:26,37` | Every response gets a fresh base64 nonce; `script-src` allows only `'self'` + that nonce + `'strict-dynamic'`, **never** `'unsafe-inline'`. In the browser DevTools → Network → any document → Response Headers, show `Content-Security-Policy` changing per reload. Prevents injected inline `<script>` from running. |
| **No XSS sinks** | run the scan below | React escapes all output; there is no `dangerouslySetInnerHTML`/`innerHTML`/`document.write` in app code. |
| **No JS-readable token** | `src/services/http/auth-token-storage.mjs:20-30` | The session lives only in the HttpOnly cookie; any token in `localStorage`/`sessionStorage` is actively purged. Even successful XSS cannot read the session. In DevTools → Application → Storage, show both are empty of auth tokens. |
| **401 → redirect/clear; 403 kept** | `src/services/http/client.ts:248-254`, `AuthSessionBootstrap.tsx:72-84` | On 401 the client clears state + redirects to login; 403 does not drop the session. |
| **Logout clears + redirects** | `src/services/http/auth.ts:69-72` | Server revoke, then client state cleared, redirect to login. |

```bash
# XSS-sink scan — expect ONLY the guard test to match, no app-code sinks
grep -rnE "dangerouslySetInnerHTML|\.innerHTML|document\.write|eval\(" src --include=*.tsx --include=*.ts | grep -v __tests__
```

---

## 2. Backend & REST API security (50) — the live run

Run the Postman folders in order. Each row is one request; the "Prevents" column is your talking point.

| # | Request | Expected | Prevents |
|---|---|---|---|
| A | **Test A** → GET `/me` for the XSS-name user | `200`, `full_name` = `"<script>alert('XSS')</script>"` as literal text | Stored XSS — payload is data, never markup. |
| B1 | GET `/me` with bogus cookie | `401` | Unauthenticated access. |
| B2 | GET `/me` with a malformed session | `401` | Tampered/forged sessions. |
| B3 | B reads A's existing session | **`403`** | IDOR — existing resource owned by another user is forbidden with a generic message (no contents/owner leaked). |
| B3b | B reads a nonexistent session id | **`404`** | A genuinely missing resource is `404`, not `403` — the two cases are distinguished. |
| B4 | student → `/admin/overview` | `403` | Privilege escalation (RBAC). |
| B5 | revoked session reuse / logout replay | `401` | Session replay after logout. |
| C1 | login `{"email":{"$ne":null}}` | `400` | NoSQL/object injection — rejected before any query. |
| C2 | login with `' OR '1'='1' --` email | `400` | SQL injection — treated as an invalid literal; ORM binds params regardless. |
| C3 | login with integer password | `400` | Type confusion. |
| C4 | 6+ rapid failed logins | `429` | Credential brute force. |
| D1 | logout without `X-CSRF-Token` | `403` | Cross-site request forgery. |
| D2 | preflight from `https://evil.example.com` | no ACAO for evil origin | Cross-origin credential theft. |
| D3 | 1.1 MB login body | `413` | Resource-exhaustion / oversized payloads. |

**Point out the safe error contract:** every `400` body is `{"detail":[{"type":…,"loc":…,"msg":…}]}` — it never echoes the submitted value, a stack trace, an internal path, or a SQL error. Show one response body live.

### Evaluator credential-isolation fix (rubric item B19)
Open `backend/app/core/llm/factory.py:57`. Explain: if the evaluator is pointed at a *different* endpoint/provider without its own `LLM_EVALUATOR_API_KEY`, the app **refuses to start the evaluator** rather than leak the shared `LLM_API_KEY` to a foreign server. Demonstrate with the unit tests:
```bash
cd backend && ./.venv/Scripts/python.exe -m pytest tests/test_llm.py -k evaluator -q
```

---

## 3. Database & secrets (25) — files + commands

| Show this | Command / file | Proves |
|---|---|---|
| **Argon2id, salted** | query the isolated DB (read-only) | hashes begin `$argon2id$v=19$m=65536,t=3,p=4$…`; each row a different salt; no plaintext column. |
| **Constraints + FK** | `app/db.py:11-17` and `PRAGMA` below | `UNIQUE` email, `NOT NULL`, FK `sessions.user_id → users.id`, and `PRAGMA foreign_keys=ON` on every connection. |
| **No raw SQL interpolation** | scan below | all untrusted values are bound params via ORM / `text(:param)`. |
| **Secrets externalized** | `app/core/config.py` | every secret is an env var. |
| **.env excluded** | `git` commands below | `.env*` gitignored, nothing tracked, nothing in history. |
| **.env.example placeholders** | `backend/.env.example:3,19` | `JWT_SECRET=replace-with-…`, `LLM_API_KEY=replace-with-…`. |

```bash
# Argon2id hashes + constraints (read-only) — point at the isolated demo DB
cd backend && ./.venv/Scripts/python.exe - <<'PY'
import sqlite3; db=sqlite3.connect("sec_demo.db")
print(db.execute("SELECT sql FROM sqlite_master WHERE name='users'").fetchone()[0])
print(db.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND tbl_name='users'").fetchall())
for r in db.execute("SELECT email, substr(password_hash,1,34) FROM users LIMIT 3"): print(r)
PY

# FK enforcement is ON through the app engine
cd backend && DATABASE_URL="sqlite:///./sec_demo.db" PYTHONPATH="." ./.venv/Scripts/python.exe \
  -c "from app.db import engine; from sqlalchemy import text; c=engine.connect(); print('foreign_keys =', c.execute(text('PRAGMA foreign_keys')).scalar())"

# No unsafe SQL interpolation of untrusted values
grep -rnE "(execute|text)\(\s*(f\"|f'|.*%)" backend/app --include=*.py | grep -iv "write_text" || echo "none"

# .env hygiene (no secret values printed)
grep -n "\.env" .gitignore backend/.gitignore
git ls-files | grep -E "\.env" | grep -v example || echo "no tracked .env"
git log --all --oneline -- '*.env' | grep -v example || echo "nothing in history"
```

### SQLite least-privilege (talking point)
SQLite is embedded and file-based: **no server, no network port, no `GRANT`/per-user accounts**. Least privilege is enforced by (1) a single application identity opening the file and (2) filesystem permissions restricting the DB file to the service account (`chmod 600` / restricted ACL). A GRANT model would require migrating to Postgres/MySQL, which is out of scope and was not done.

---

## 4. Points to mention proactively
1. **IDOR returns `403`** for an existing resource owned by another student (generic message, no leak), **`404`** for a nonexistent id, **`401`** for no auth — the cases are deliberately distinguished, and every denial is audit-logged. (Anti-enumeration trade-off documented in the compliance report.)
2. **Malformed bodies return `400`** (not FastAPI's default `422`), with a unified, value-free error contract — per the lab's explicit requirement.
3. **Dependencies:** `npm audit` → **0 vulnerabilities** (fixed via targeted `overrides`, not `--force`); **`pip-audit`** in an isolated venv → **no known vulnerabilities**.

---

## 5. Closing automated evidence (optional, ~2 min)
```bash
cd backend && ./.venv/Scripts/python.exe -m pytest -q          # full backend suite
cd .. && node --test $(find src -name "*.test.mjs")            # frontend tests
npx tsc --noEmit && npx eslint                                  # types + lint
```
All green on this branch — see `COURTLY_SECURITY_TEST_RESULTS.md` for recorded output.
