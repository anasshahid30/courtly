# Courtly Security Viva Guide

## English

**Why use an HttpOnly cookie?** The browser sends it automatically, but page JavaScript cannot read it. This reduces token theft through many script-injection attacks. The server still checks every session against its database record.

**What happens at logout?** Courtly marks the server-side session revoked and clears the cookie. Replaying a copied old cookie is rejected because its digest points to a revoked session.

**What is CSRF protection?** A browser sends cookies automatically, so a malicious site could try to trigger an action. Courtly requires a session-specific CSRF value on changes and checks the request origin against an exact allowlist.

**Why are there two time limits?** The idle limit ends an abandoned session. The absolute limit ends it even if it stays busy for a long time. Activity cannot extend the absolute deadline.

**Why keep bearer tokens?** Existing command-line and API integrations may use them. The browser application uses cookies; the compatibility bearer path is not the same as a revocable browser session.

**What is still unverified?** Automated tests and local HTTP smoke checks do not prove behavior in a real browser or behind a deployed HTTPS reverse proxy. Those checks need the actual deployment environment.

**What evidence exists for Phase 8S.1?** The focused cookie/session and configuration tests passed 29/29, the full backend suite passed 733 with one skip, and the frontend suite passed 144/144. Tests cover CSRF rejection, session rotation, logout replay, expiry, account isolation, SQL/NoSQL-shaped inputs, stored/reflected XSS response handling, bearer expiry, CORS, and rate limits. These results do not replace a real browser or production TLS check.

## Roman Urdu

**HttpOnly cookie kyun?** Browser cookie khud bhejta hai, lekin webpage ka JavaScript usay parh nahi sakta. Is se script attack mein token chori hone ka risk kam hota hai. Server har request par database session check karta hai.

**Logout par kya hota hai?** Server session ko revoke karta hai aur browser cookie clear hoti hai. Purani copied cookie dobara bheji jaye to server usay reject karta hai.

**CSRF protection kya hai?** Browser cookie har request ke sath bhej sakta hai. Is liye Courtly changes ke liye session-specific CSRF token mangta hai aur request origin ko allowed list se match karta hai.

**Do time limits kyun?** Idle limit bekaar chhori hui session band karti hai. Absolute limit session ko maximum waqt ke baad band karti hai, chahe activity hoti rahe.

**Bearer token kyun rakha?** Purane command-line aur API clients ko support dene ke liye. Browser app cookie use karti hai; bearer token ka revocation behavior browser session jaisa nahi.

**Kya abhi verify nahi hua?** Tests aur local HTTP checks real browser ya deployed HTTPS proxy ka badal nahi. Browser aur actual TLS deployment mein alag verification baqi hai.

**Phase 8S.1 ka saboot kya hai?** Focused cookie/session aur configuration tests 29/29 pass hue, full backend suite mein 733 pass aur 1 skip hua, aur frontend suite 144/144 pass hui. Tests CSRF rejection, session rotation, logout, expiry, account isolation, SQL/NoSQL jaisi input strings, XSS response handling, bearer expiry, CORS aur rate limits cover karte hain. Yeh results real browser ya production TLS check ki jagah nahi lete.
