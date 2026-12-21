# Courtly Security Demonstration Script

## Preparation

1. Start the merged checkout using `scripts/start_courtly_presentation.ps1`.
2. Use a disposable student account and do not display secrets in the recording.
3. Open browser DevTools Network and Application panels.

## Demonstration

1. Sign in. Show that the response does not contain `access_token`; inspect the `courtly_session` cookie and confirm `HttpOnly`, `SameSite=Lax`, and the `/api/v1` path. In production, confirm `Secure` over HTTPS.
2. Inspect storage and show that no auth token is written to localStorage or sessionStorage.
3. Try an authenticated profile update without `X-CSRF-Token`; show that it is rejected. Retry with the session CSRF token and a trusted origin; show success.
4. Sign out and show the server revocation response. Replay a previously copied cookie from a disposable test session and show it is rejected.
5. Explain that idle and absolute expiration are enforced by the backend and that the absolute deadline cannot be extended by activity.
6. In Network/Headers, inspect CSP and security response headers. Check the browser console for CSP reports and application errors.
7. If deployed behind HTTPS, verify HSTS and `Secure` cookies through the actual TLS proxy. Do not claim TLS verification from a local HTTP session.
8. For the report walkthrough, show the acceptance matrix and point to the tests for session fixation, expired bearer rejection, CSRF failure, account isolation, XSS response handling, rate limits, and CORS rejection. Keep the actual browser console/storage and TLS demonstrations marked pending until run in a browser with a trusted deployment certificate.

## Expected observations

- Browser login returns no bearer token in JSON.
- Auth cookie is inaccessible to JavaScript.
- Unsafe cookie-authenticated requests fail without CSRF protection.
- Server logout invalidates the session.
- Development CSP is report-only; production CSP is enforced.
- The Phase 8S.1 automated suites passed: backend 733 passed, 1 skipped; frontend 144 passed.

## Caution

Use a disposable account for demonstrations. Avoid showing the cookie value, password, CSRF token, database path, or secret configuration values on screen.
