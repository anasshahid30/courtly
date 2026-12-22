# Courtly Security Viva Guide

## Phase 8S.2: English

**What did you do in one sentence?** I attacked my own application with 24 tests, found that 16 succeeded, fixed the causes, and showed that all 24 are now stopped.

**What was the most serious problem?** A stolen session kept working after the victim changed their password. Now a password change cancels every other session.

**How do you stop one student reading another's hearing?** The server compares the hearing's owner with the signed-in user on every request. Anyone else gets 404, which does not even confirm that the hearing exists.

**What is an IDOR attack?** Changing an ID in a request to reach someone else's record. I tested it on 20 hearing routes with two student accounts.

**Why does login take the same time for unknown emails?** Before, a known email took 116 ms and an unknown one 7 ms, so timing revealed who had an account. Now both do the same Argon2 work.

**Can a student trick the AI into giving full marks?** Student text can no longer imitate system messages or case facts, and scores and weights are controlled by server code. Clever wording can still influence a language model, so I do not claim prompt injection is impossible.

**Why check the audio file's contents?** A file name can lie. I confirmed that a script renamed to `.webm` could make the decoder open another file. Now only real audio signatures are accepted.

**What does the audit log contain?** Who did what, when, and the result. It never contains passwords, tokens, transcripts or private consultations.

**Is the database encrypted?** SQLite does not encrypt by default, and I could not confirm disk encryption on this PC. I report that as a remaining risk.

**Why no MFA for administrators?** Without a tested recovery method, a lost phone could lock out the administrator. I documented a safe plan instead.

**Is Courtly completely secure or OWASP certified?** No. It follows OWASP guidance and was tested against it. No system is completely secure.

## Phase 8S.1: English

**Why use an HttpOnly cookie?** The browser sends it automatically, but page JavaScript cannot read it. This reduces token theft through many script-injection attacks. The server still checks every session against its database record.

**What happens at logout?** Courtly marks the server-side session revoked and clears the cookie. Replaying a copied old cookie is rejected because its digest points to a revoked session.

**What is CSRF protection?** A browser sends cookies automatically, so a malicious site could try to trigger an action. Courtly requires a session-specific CSRF value on changes and checks the request origin against an exact allowlist.

**Why are there two time limits?** The idle limit ends an abandoned session. The absolute limit ends it even if it stays busy for a long time. Activity cannot extend the absolute deadline.

**Why keep bearer tokens?** Existing command-line and API integrations may use them. The browser application uses cookies. Since Phase 8S.2 bearer tokens are recorded on the server too, so logout and password changes cancel them.

**What is still unverified?** Phase 8S.2 tested the main flows in Chrome and HTTPS with a temporary certificate. Still open: a certificate trusted by the operating system, real camera hardware, disk encryption and administrator MFA.

**What evidence exists for Phase 8S.1?** The focused cookie/session and configuration tests passed 29/29, the full backend suite passed 733 with one skip, and the frontend suite passed 144/144. Tests cover CSRF rejection, session rotation, logout replay, expiry, account isolation, SQL/NoSQL-shaped inputs, stored/reflected XSS response handling, bearer expiry, CORS, and rate limits. These results do not replace a real browser or production TLS check.

## Phase 8S.1: Roman Urdu

**HttpOnly cookie kyun?** Browser cookie khud bhejta hai, lekin webpage ka JavaScript usay parh nahi sakta. Is se script attack mein token chori hone ka risk kam hota hai. Server har request par database session check karta hai.

**Logout par kya hota hai?** Server session ko revoke karta hai aur browser cookie clear hoti hai. Purani copied cookie dobara bheji jaye to server usay reject karta hai.

**CSRF protection kya hai?** Browser cookie har request ke sath bhej sakta hai. Is liye Courtly changes ke liye session-specific CSRF token mangta hai aur request origin ko allowed list se match karta hai.

**Do time limits kyun?** Idle limit bekaar chhori hui session band karti hai. Absolute limit session ko maximum waqt ke baad band karti hai, chahe activity hoti rahe.

**Bearer token kyun rakha?** Purane command-line aur API clients ko support dene ke liye. Browser app cookie use karti hai. Phase 8S.2 ke baad bearer token bhi server par record hota hai, is liye logout ya password change par cancel ho jata hai.

**Kya abhi verify nahi hua?** Phase 8S.2 mein main flows Chrome mein aur HTTPS temporary certificate ke sath test hue. Abhi baqi: Windows ka trusted certificate, asli camera hardware, disk encryption aur administrator MFA.

**Phase 8S.1 ka saboot kya hai?** Focused cookie/session aur configuration tests 29/29 pass hue, full backend suite mein 733 pass aur 1 skip hua, aur frontend suite 144/144 pass hui. Tests CSRF rejection, session rotation, logout, expiry, account isolation, SQL/NoSQL jaisi input strings, XSS response handling, bearer expiry, CORS aur rate limits cover karte hain. Yeh results real browser ya production TLS check ki jagah nahi lete.

## Phase 8S.2: Roman Urdu

**Ek jumlay mein kya kiya?** Maine apni application par 24 attack tests chalaye, 16 kamyab hue, un ki wajah theek ki, aur ab 24 ke 24 ruk jate hain.

**Sab se bara masla kya tha?** Password badalne ke baad bhi chori hua session chalta rehta tha. Ab password change par baqi tamam sessions cancel ho jate hain.

**Ek student doosre ki hearing kyun nahi dekh sakta?** Server har request par check karta hai ke hearing isi user ki hai ya nahi. Kisi aur ko 404 milta hai, yani yeh bhi pata nahi chalta ke hearing mojood hai.

**IDOR attack kya hai?** Request mein ID badal kar kisi aur ka record kholne ki koshish. Maine do student accounts se 20 hearing routes par yeh test kiya.

**Ghalat email par bhi login utna hi waqt kyun leta hai?** Pehle mojood email par 116 ms aur ghair mojood par 7 ms lagte thay, is se pata chal jata tha ke account hai ya nahi. Ab dono mein ek jaisa Argon2 kaam hota hai.

**Kya student AI se poore number le sakta hai?** Student ka text ab system message ya case facts ki naqal nahi kar sakta, aur score server ka code control karta hai. Phir bhi alfaaz model par asar daal sakte hain, is liye main yeh dawa nahi karta ke prompt injection namumkin hai.

**Audio file ka content kyun check hota hai?** File ka naam jhoot ho sakta hai. Ek script ko `.webm` naam de kar decoder se doosri file khulwai ja sakti thi. Ab sirf asli audio qabool hoti hai.

**Audit log mein kya hota hai?** Kis ne, kab, kya kiya aur nateeja kya nikla. Password, token, transcript ya private baat cheet kabhi nahi likhi jati.

**Kya database encrypted hai?** SQLite khud encrypt nahi karta, aur is PC ki disk encryption confirm nahi ho saki. Maine isay baqi risk likha hai.

**Administrator ke liye MFA kyun nahi?** Recovery ka tested tareeqa na ho to phone gum hone par administrator lock ho sakta hai. Is liye mehfooz plan likha hai.

**Kya Courtly 100% secure ya OWASP certified hai?** Nahi. Yeh OWASP guidance ke mutabiq banaya aur test kiya gaya hai. Koi system mukammal secure nahi hota.
