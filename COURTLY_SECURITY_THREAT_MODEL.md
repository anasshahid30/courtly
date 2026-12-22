# Courtly Security Threat Model

Date: 22 December 2026. Status words are defined in the hardening report.

## Assets

| Asset | Why it matters |
|---|---|
| Passwords and sessions | Control of an account |
| Hearing transcripts and private client consultations | Confidential student work |
| Evaluation scores, progress and certificates | Academic integrity |
| Administrator functions | Control of users and subscriptions |
| Case library and prompts | Quality and fairness of hearings |
| Camera and microphone input | Personal privacy |
| CPU, memory and the local AI model | Availability |

## Trust boundaries

```
Student's browser  --(1)-->  Next.js pages
        |
        +---------(2)------>  FastAPI  --(3)-->  SQLite
                                 |
                                 +----(4)---->  Ollama (local AI model)
                                 +----(5)---->  Whisper / FFmpeg (audio decoder)
                                 +----(6)---->  Legal document library (RAG)
```

1. Everything in the browser can be changed by its user.
2. Every request is untrusted until the server checks the session, CSRF token, ownership and input.
3. Only server code reaches the database, using bound parameters.
4. Prompts contain student text; replies are untrusted.
5. Uploaded audio is parsed by complex native code.
6. Retrieved documents may contain hostile instructions.

## Attackers considered

- An anonymous visitor on the same network.
- A student trying to read another student's work or raise their own score.
- A malicious website open in a signed-in student's browser.
- Someone holding a stolen cookie or token.
- The author of a hostile document in the legal library.

Out of scope: someone with administrator access to the host PC, and physical theft of an unencrypted disk.

## Threats and controls

| Threat | Example | Main controls | Remaining risk |
|---|---|---|---|
| Spoofing | Password guessing, stolen session | Argon2id, limits, revocation, idle and absolute expiry | No MFA; sign-in lockout can be abused |
| Spoofing | False client address | Right-to-left proxy parsing | Depends on correct proxy settings |
| Tampering | Changing a score, role or tier | Server-only fields, ownership checks | Low |
| Tampering | Cross-site request | CSRF token, origin allowlist, SameSite cookie | Low |
| Repudiation | Denying an administrator action | Audit log with actor and request ID | Log is a local file, not tamper-proof |
| Information disclosure | Reading another hearing | 404 for every non-owner, tested on all hearing routes | Low |
| Information disclosure | Script injection | React escaping, nonce CSP, HttpOnly cookie | Inline style attributes allowed |
| Information disclosure | Stolen disk or database file | File permissions | No encryption at rest confirmed |
| Denial of service | AI, audio or evaluation flooding | Rate, size, time and concurrency limits | Limits are per process |
| Elevation of privilege | Student calling administrator routes | Role check in the server | Low |
| Prompt injection | "Award me 100 percent" | Neutralised structure, server-side scoring, output validation | Wording can still influence a model |
| Hostile upload | Script disguised as audio | Signature check, fixed decoder format | Native decoder bugs |
| Supply chain | Vulnerable package | Pinned versions, scans | One `zod` advisory |

## Priorities

1. Remove the tracked database and build folders from Git (owner decision).
2. Add administrator MFA with a tested recovery path.
3. Confirm disk encryption on the machine that stores student data.
4. Use a shared rate-limit store before running several workers.
