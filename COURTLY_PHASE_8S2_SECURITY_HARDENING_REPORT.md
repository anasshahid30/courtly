# Courtly Phase 8S.2 Security Hardening Report

Date: 22 December 2026. Scope: `courtly-main-merged`, branch `courtly-final-presentation`. Nothing was staged, committed or pushed.

## Summary

The audit confirmed 20 weaknesses in Courtly. All 20 were corrected and retested. A black-box probe of 24 attacks went from **8 secure / 16 vulnerable** to **24 secure / 0 vulnerable**.

| Check | Before | After |
|---|---|---|
| Security probe | 8/24 | 24/24 |
| Backend tests | 733 passed, 1 skipped | 774 passed, 1 skipped |
| Frontend tests | 144 passed | 147 passed |
| Python dependency findings (pip-audit) | 3 | 0 |
| npm audit findings | 22 (1 critical, 6 high) | 1 high (`zod`, not imported by the application) |
| Student database | 40 users, 68 sessions, 298 turns | identical content hash |

Two matters need the project owner's decision and are **not** fixed: a database file with 6,359 synthetic accounts is tracked in Git, and old build output containing framework keys is in Git history (section 6).

This work is aligned with OWASP guidance. It is not an OWASP certification, and it does not make the application immune to attack.

## 1. How to read the evidence

- **Implemented**: the code exists.
- **Automatically tested**: a regression test covers it.
- **Runtime verified**: observed on a running server or in a real browser.
- **Unverified**: not confirmed; the reason is stated.

## 2. Vulnerabilities found and corrected

Severity is a judgement for this application, not a CVSS score.

| ID | Severity | Vulnerability | Root cause | Correction |
|---|---|---|---|---|
| V1 | High | A stolen session kept working after the victim changed their password | Password change did not revoke other sessions | All other cookie sessions and bearer tokens are revoked |
| V2 | High | Bearer tokens survived logout and password change | The server only checked the token's signature and expiry | Tokens carry an ID recorded as a keyed digest; the server checks revocation on every request |
| V3 | High | A client could bypass IP limits by inventing `X-Forwarded-For` | The left-most, client-controlled address was trusted | The chain is read from the right and stops at the first untrusted address |
| V4 | High | An uploaded FFmpeg script named `.webm` could make the audio decoder open another local file | The decoder guessed the format from content | The format is fixed from the file signature; anything else returns 415 |
| V5 | High | Student text could insert real chat-role tokens such as `<\|im_start\|>` into the model | Text went to the model unescaped | Control tokens are escaped before every model call |
| V6 | Medium | Student text could forge prompt headings such as `=== ESTABLISHED CASE FACTS ===` | Text sat between the same markers the server uses | Forged markers, turn labels and hidden characters are neutralised; saved transcripts are unchanged |
| V7 | Medium | Login CSRF: another website could sign a browser into a guest session | No origin check before the first cookie is issued | Login, registration and guest routes reject untrusted origins |
| V8 | Medium | The previous account's session stayed valid when another account signed in on the same browser | Only sessions of the same user were revoked | Any presented session is revoked |
| V9 | Medium | Unlimited guessing of the current password on the change form | No limit on that route | Five attempts per 15 minutes |
| V10 | Medium | Response time revealed which emails exist (116 ms against 7 ms) | Argon2 ran only for known accounts | Unknown accounts also cost one Argon2 check (148 ms against 143 ms) |
| V11 | Medium | Evaluation had no rate limit, while ordinary hearing reads were blocked | The limit was attached to the wrong route | Moved to the evaluation route |
| V12 | Medium | Duplicate evaluations and parallel AI requests could exhaust the server | No concurrency control | Per-user and global limits; one evaluation at a time per hearing |
| V13 | Medium | Validation errors returned the submitted password | Default error format includes the input | Only the field, error type and message are returned |
| V14 | Medium | JSON bodies up to 12 MB were parsed | One limit for all routes | 1 MB for JSON, 12 MB for audio and administrator ingestion, 30-second receive timeout |
| V15 | Medium | SQLite foreign keys were not enforced | SQLite needs this enabled per connection | Enabled on every connection |
| V16 | Low | `password123` was accepted | Length was the only rule | Offline common-password list; password may not equal the email |
| V17 | Low | Any `Host` header was accepted | No host allowlist | Unknown hosts return 400 |
| V18 | Low | API responses had no Content Security Policy | Not configured | `default-src 'none'` on API responses |
| V19 | Low | Rate-limit memory could grow without bound and was not thread-safe | Attacker-chosen keys were never removed | Locking and pruning |
| V20 | Low | Logout left the last hearing's case file and certificates in browser memory | Only some fields were cleared | All account and hearing data is cleared |

There was also no security audit log. One now exists (section 3).

Already secure before this phase, and confirmed again: object ownership on 20 hearing routes, 13 administrator routes, mass assignment, score tampering, certificate claims, forged JWTs, SQL injection and path traversal in path parameters, CORS and CSRF.

## 3. Security mechanisms by layer

**Client side.** Nonce-based CSP without inline scripts; React text escaping with no raw HTML rendering; HttpOnly cookies; no credentials in browser storage; clickjacking protection; `no-store` pages; camera and microphone start only when the student asks, and stop on leaving.

**Server side.** Argon2id; revocable sessions with idle and absolute limits; CSRF tokens; ownership checks in the server; strict input models; request size, rate and concurrency limits; sanitised errors; API documentation disabled in production.

**Database.** Bound parameters through SQLAlchemy; foreign keys enforced; database files ignored by Git going forward. No schema change was made. A backup was taken first, and a restore drill matched. SQLite does **not** encrypt data at rest.

**Network.** Services bind to `127.0.0.1`. HTTPS was verified through Caddy (section 5). The reverse proxy no longer exposes API documentation.

**AI.** Student text, retrieved documents and model output are treated as untrusted. Permissions, scores, weights and progression stay in server code. Models have no database, file or command access. Prompt safeguards reduce injection risk; they cannot remove it.

**Audit log.** JSON lines in `backend/logs/security-audit.log` (configurable, Git-ignored), rotated at 5 MB with 10 files kept. It records sign-ins, refusals, rate limits, revocations, administrator and subscription changes, and cross-account access, each with a request ID. Emails are stored as keyed pseudonyms. Passwords, tokens, transcripts and consultations are never logged; field names that suggest them raise an error.

## 4. Administrator MFA: investigated, not implemented

TOTP was considered and deferred. Courtly has no verified email channel for recovery, and adding MFA needs new login screens and new database tables. Without a tested recovery path it could lock out existing administrators, which the brief forbids. Recommended next step: optional enrolment with printed recovery codes and a command-line reset.

## 5. Verification

| Area | Status |
|---|---|
| 24 probe attacks | Runtime verified and automatically tested |
| 61 API routes against 8 types of visitor | Runtime verified; no unauthorised access |
| Registration, login, guest entry, logout, dashboards, administrator page | Runtime verified in Chrome |
| Hearing, exhibit, consultation, stage advance, camera continuity and release | Runtime verified in Chrome with a **synthetic** camera feed |
| Microphone to Whisper | Runtime verified with a synthetic tone; real speech **not** tested |
| Evaluation with the local model, two simultaneous submissions | Runtime verified: one evaluation, identical results |
| TLS 1.2 and 1.3, redirect, HSTS, `Secure` cookie | Runtime verified with a temporary local certificate authority |
| Certificate trusted by the operating system | **Unverified**; installing one needs approval |
| Witness examination, final judgment, certificate issue | Automatically tested; not walked through in a browser this phase |
| Real webcam and microphone hardware | **Unverified** |
| OWASP ZAP | **Not run** (needs Java or Docker). A custom probe was used instead |
| Disk encryption | **Unverified**; the status query was denied |

## 6. Remaining risks

**Needs an owner decision**

1. `backend/courtly.db` is tracked and present on two remote branches. It holds 6,359 accounts with Argon2 hashes, 159 of them administrators. All use synthetic domains. *Recommended:* stop tracking it, never reuse those passwords, and decide whether to clean the history.
2. Three committed `.next-*` build folders contain Next.js preview and server-action keys (22 scanner findings). *Recommended:* stop tracking them. New builds generate new keys.
3. The `.env` file and demo database inherit write permission for a sandbox user group on this PC. Permissions were not changed.

**Known limitations**

- Rate and concurrency limits live in one process. Several workers would need a shared store such as Redis.
- Someone who knows an email can lock its sign-in for 15 minutes with five wrong passwords.
- Registration still says when an email is already registered. It is limited to 10 attempts per 15 minutes per address.
- Changing an email does not ask for the password again.
- Guest entry is limited to five per 15 minutes per address. A class sharing one network could reach this; registered accounts are not affected.
- Delivery measurements stay in browser storage after logout. They contain no credentials and never affect scores.
- Development mode still accepts older bearer tokens without an ID, because existing tests create them. Production refuses them.
- `zod` 3 has a high advisory; the fix is a breaking major version. The application does not import it.
- Inline style attributes are still allowed because interface libraries need them. Inline scripts are not.

**Existing behaviour noticed, not changed**

- The sign-in window opens by itself on the landing page for signed-out visitors.
- In the courtroom, "Enable camera" and "Call Client Representative" show very pale text on white.

## 7. Modified files

| File | Reason |
|---|---|
| `backend/app/core/audit.py` (new) | Audit log |
| `backend/app/core/password_policy.py` (new) | V16 |
| `backend/app/core/prompt_safety.py` (new) | V5, V6 |
| `backend/app/core/resource_guard.py` (new) | V12 |
| `backend/app/core/auth_sessions.py`, `backend/app/deps.py` | V1, V2, V8 |
| `backend/app/core/client_ip.py` | V3 |
| `backend/app/core/config.py` | Settings for hosts, audit log and limits |
| `backend/app/core/rate_limit.py` | V9, V19, certificate lookup limit |
| `backend/app/core/whisper_transcription.py`, `backend/app/routes/voice.py` | V4 |
| `backend/app/core/context/formatter.py`, `judge/prompts.py`, `witness/prompts.py`, `opposing_counsel/service.py`, `rag/context.py`, `llm/httpx_client.py` | V5, V6. Ordinary text is unchanged |
| `backend/app/core/trial.py`, `backend/app/manage.py`, `routes/admin.py`, `routes/subscriptions.py`, `routes/rag.py` | Audit events |
| `backend/app/db.py` | V15 |
| `backend/app/main.py` | V13, V14, V17, V18, request IDs, documentation off in production |
| `backend/app/routes/auth.py` | V1, V2, V7 to V10, V16, single-line names |
| `backend/app/routes/sessions.py`, `trial.py`, `client_consultation.py` | V11, V12, write limits |
| `backend/app/routes/certificates.py` | Lookup limit, audit event |
| `backend/requirements.txt`, `package-lock.json` | Compatible security updates |
| `src/proxy.ts`, `next.config.ts` | Tighter CSP, opener policy, no framework banner, no MIME sniffing |
| `src/lib/store.ts` | V20 |
| `src/app/layout.tsx` | Serves notification styles that the CSP was blocking |
| `src/app/profile/page.tsx` | Tells the student that other sessions were signed out |
| `src/app/courtroom/page.tsx` | Response bodies no longer reach the production console |
| `deploy/courtly-local-https.Caddyfile.example`, `scripts/start_courtly_presentation.ps1` | Documentation not proxied; no server banner; uvicorn no longer rewrites client addresses |
| `.gitignore` | Logs, backups and build folders |
| `backend/scripts/phase8s2_security_probe.py` (new) | Repeatable attack probe |
| `backend/tests/test_phase_8s2_security.py`, `src/lib/__tests__/security-hardening.test.mjs` (new) | 41 and 3 regression tests |
| `backend/tests/conftest.py` | Keeps test events out of the real log |

**Three existing test files were adjusted; no assertion was removed.** The proxy test now lists its second proxy as trusted. The voice tests use realistic file signatures. The subscription test issues its administrator token the way the application does, because production refuses tokens that cannot be revoked.

Evaluator scoring, rubric weights, model settings, subscription rules, certificate rules and AI role instructions were not changed.

## 8. Applying the changes

1. Stop the running Courtly servers; they still use the old code.
2. Run `npm ci` to install the updated packages.
3. Run `scripts/start_courtly_presentation.ps1 -Build`.
4. Bearer tokens issued before this change expire on their own; browser sessions continue.
