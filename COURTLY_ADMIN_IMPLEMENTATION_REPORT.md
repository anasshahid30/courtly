# Courtly — Admin Dashboard Implementation Report (Phase 19)

**Date:** 2026-12-27 · **Branch:** `courtly-final-presentation`
*Written for: the project owner. Honest status — verified vs code-complete-but-unverified are distinguished.*

---

## 1. Summary

Phase 19 is large (16 sub-sections + 23 browser tests). This pass **reused** the already-solid admin
backend and made a focused, genuine increment: the **AI model & system-health** feature (explicitly
called out as "an important project demonstration feature"), implemented end-to-end (backend endpoint +
frontend tab) and verified against the live stack. The remaining Phase-19 scope is documented honestly
as not-yet-done.

## 2. Implemented this pass

- **`GET /api/v1/admin/system-health`** (new, `backend/app/routes/admin.py`): admin-only, lightweight,
  non-blocking health of the local stack and both fine-tuned models. **Never loads a model** to answer,
  so a lazy-unloaded 7B reports **"Ready / Idle"**, not "Failed". Reports: backend/db/Ollama/evaluator
  service states; 3B id/runtime/quantization/context-window/presence; 7B id/base/endpoint/residency/
  configured `EVALUATOR_MODE`; and **historical benchmarks clearly labelled** as historical with the
  "benchmark ≠ legal accuracy" caveats. **No secrets, API keys, tokens or filesystem paths are exposed.**
- **Admin "System" tab** (frontend `src/app/admin/page.tsx` + `src/services/http/admin.ts`): service
  status dots, both model cards, and a dashed "historical benchmarks" panel. Refresh button; honest
  loading state. Added `getSystemHealth()` + `AdminSystemHealthResponse` to the admin service.

## 3. Reused (already implemented, confirmed present)

- Backend admin endpoints (`require_role(ROLE_ADMIN)`): `/dashboard`, `/users`, `/sessions`, `/cases`,
  `/certificates`, `/appeals`, `/appeals/{id}/resolve` — all real DB-backed, guests excluded, audit-logged.
- Contact admin: `GET /api/v1/admin/contact-messages`, `POST /api/v1/admin/contact-messages/{id}/status`
  (in `routes/contact.py`).
- Subscription admin: `POST /api/v1/admin/subscriptions/demo-activation` (manual Pro grant — the
  transparent manual upgrade workflow; no payment provider, no invented prices).
- Frontend admin tabs: overview / users / sessions / cases / certificates / appeals (functional, wired to
  the real endpoints; subscription assign-Pro/revoke and appeal uphold/reject work).

## 4. Files changed

- `backend/app/routes/admin.py` — added `system-health` endpoint + helpers (`_strip_v1`, `_probe`).
- `src/services/http/admin.ts` — `getSystemHealth()` + `AdminSystemHealthResponse` + `'system'` tab type.
- `src/app/admin/page.tsx` — System tab (nav entry, state, load branch, render panel).

No database migrations. No schema change. No existing records altered.

## 5. Verification (what was actually run)

| Check | Result |
|---|---|
| `GET /admin/system-health` as admin | ✅ HTTP 200; correct live data (db/ollama/evaluator up; 7B "ready_idle"; mode `criterion_7b`) |
| `GET /admin/dashboard` as admin | ✅ HTTP 200 |
| `GET /admin/system-health` as **learner** | ✅ **HTTP 403** (server-side guard) |
| `GET /admin/dashboard` as **learner** | ✅ **HTTP 403** |
| `GET /admin/system-health` with **no token** | ✅ **HTTP 401** |
| `tsc --noEmit` (whole project) | ✅ exit 0, no type errors |
| Admin System tab visual render (authenticated browser) | ⏳ **not captured** — endpoint + types verified; see limitations |

Backend used: the launcher-started backend on 8001 (loaded the new code). Admin account used: a disposable
`admintest_…@example.com` promoted via the CLI (below) — **no personal record was altered.**

## 6. Admin access procedure (§19)

There is **no hardcoded admin and no default password.** Secure local creation:

1. Register a normal account (UI or `POST /api/v1/auth/register`).
2. Promote it with the management CLI (requires an explicit typed confirmation):
   ```
   cd backend
   .\.venv\Scripts\python.exe -m app.manage make-admin you@example.com --confirm "MAKE ADMIN you@example.com"
   ```
3. Log in normally and open **`http://localhost:3000/admin`**.
   - Approve/deny Pro: **Users** tab → Assign/Revoke Pro. Resolve appeals: **Appeals** tab.
   - Inspect model health: **System** tab. Review hearings/assessments: **Sessions** tab.

A disposable test admin (`admintest_…@example.com`, id 63) was created for this verification. You can
remove or keep it; change its password if you keep it.

## 7. Remaining Phase-19 scope (honestly NOT done this pass)

- Full redesigned admin shell (collapsible sidebar + breadcrumbs + the full 15-item navigation).
- Time-series analytics charts (registrations/hearings/criterion trends) with date-range filters.
- Contact-messages, assessment-detail (radar), academic-progress, certificate-management, audit-log, and
  settings as dedicated admin pages (contact + subscription admin exist as backend endpoints only).
- Persistent subscription **upgrade-request queue** and **audit-log table** (would need DB migrations; the
  current audit trail is file-based via `audit_event`, and subscriptions use a manual admin grant).
- Account suspend/reactivate (the schema currently reports `account_status_management: not_supported`).
- Browser E2E of the admin UI at the four target resolutions, and the **authenticated visual render of the
  System tab** (endpoint + compile are verified; the React render was not screenshotted this pass).

## 8. Startup

```
powershell -ExecutionPolicy Bypass -File scripts\start_courtly_local.ps1   # or START_COURTLY.bat
```
