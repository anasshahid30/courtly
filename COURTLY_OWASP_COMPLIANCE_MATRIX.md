# Courtly OWASP Alignment Matrix

Date: 22 December 2026. This is a self-assessment, **not a certification**.

Status: **T** automatically tested, **R** runtime verified, **P** partial, **U** unverified. V-numbers refer to the hardening report.

## OWASP Top 10 (2021)

| Category | Courtly control | Status |
|---|---|---|
| A01 Broken access control | Ownership and role checks in FastAPI; 61 routes tested against 8 visitor types | T, R |
| A02 Cryptographic failures | Argon2id, keyed digests, TLS 1.2/1.3. No encryption at rest confirmed | P |
| A03 Injection | Bound SQL parameters, React escaping, CSP, no shell use with user input | T, R |
| A04 Insecure design | Threat model, server-controlled scoring, concurrency limits | T |
| A05 Security misconfiguration | Host and CORS allowlists, security headers, documentation off in production | T, R |
| A06 Vulnerable components | pip-audit clean; one npm advisory in an unused package | P |
| A07 Authentication failures | Limits, revocation, expiry, common-password list. No MFA | P |
| A08 Integrity failures | Lockfiles, no unsafe deserialisation. Builds are not signed | P |
| A09 Logging failures | Structured audit log with rotation. No alerting | P |
| A10 Server-side request forgery | No user-supplied URL is fetched; audio decoder cannot open other files | T |

## OWASP API Security Top 10 (2023)

| Category | Courtly control | Status |
|---|---|---|
| API1 Object-level authorisation | Non-owners receive 404 on every hearing route | T, R |
| API2 Broken authentication | Revocable cookies and bearer tokens (V1, V2, V8) | T, R |
| API3 Object property authorisation | Role, tier and score fields are never read from the client | T, R |
| API4 Resource consumption | Size, rate, time and concurrency limits (V11, V12, V14) | T, R |
| API5 Function-level authorisation | Administrator routes return 401 or 403 to others | T, R |
| API6 Sensitive business flows | Registration, guest and evaluation limits | T, R |
| API7 Server-side request forgery | See A10 | T |
| API8 Security misconfiguration | See A05 | T, R |
| API9 Inventory management | Route list generated from the live application | R |
| API10 Unsafe use of APIs | Local model replies are validated before use | T |

## OWASP ASVS Level 2, selected areas

| Area | Position |
|---|---|
| Passwords | Minimum 8 characters, common passwords blocked, Argon2id. MFA not implemented |
| Sessions | New ID at sign-in, server revocation, idle and absolute limits, cookie flags met |
| Access control | Enforced in the server; denied by default |
| Validation and encoding | Typed models, length limits, output escaping |
| Errors and logging | No internal detail returned; no secrets logged |
| Data protection | `no-store` on sensitive responses. Encryption at rest **U** |
| Communications | TLS verified locally. Publicly trusted certificate **U** |
| Files | Type checked by content; temporary audio removed |

ASVS Level 2 is **not fully met**: MFA, encryption at rest and an independent review are outstanding.

## OWASP Top 10 for LLM Applications (2025)

| Category | Courtly control | Status |
|---|---|---|
| LLM01 Prompt injection | Control tokens escaped, forged headings neutralised, permissions outside the model | T, R, P |
| LLM02 Sensitive information disclosure | Each prompt uses only the owner's hearing; private consultation is kept out of the transcript | T, R |
| LLM03 Supply chain | Local model through Ollama. Model file integrity not independently checked | P |
| LLM04 Data and model poisoning | Only administrators can add documents; sources carry verification labels | T |
| LLM05 Improper output handling | Replies are validated and shown as text, never as HTML, SQL or commands | T, R |
| LLM06 Excessive agency | Models have no tools, files, network or database access | Design |
| LLM07 System prompt leakage | No secrets in prompts. Leakage cannot be ruled out | P |
| LLM08 Vector and embedding weaknesses | Retrieved text is sanitised and marked as untrusted | T |
| LLM09 Misinformation | Factual checks, repair and deterministic fallback; synthetic sources labelled | T |
| LLM10 Unbounded consumption | Per-user and global AI limits, timeouts, input length limits | T |
