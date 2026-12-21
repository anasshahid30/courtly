# Courtly Phase 1C — Viva Notes

Easy-English and Roman Urdu revision notes based on the implementation and checks. These notes distinguish service-test evidence from live-browser proof.

## 0. What the latest live API check showed

The repeating Opposing Counsel error came from the repetition checker. It split a sentence at commas and mistook a supported summary of the agreed facts for copied advocacy. Ollama was available. Once that false positive and the repair prompt were corrected, the actual Counsel service accepted real `qwen2.5:3b` responses. Copying a student's argument is still blocked.

On a disposable guest session, the live API produced Judge and Counsel turns, accepted a presented exhibit, and saved an early evaluation. The report had eight criteria. Repeating the evaluation returned the saved report without adding another set of scores. The disposable result was 38.8/100. It is only a test record and was not reviewed by a person.

**Important data note:** the live test wrote its disposable guest and session to `backend/courtly_demo.db`. The record remains there and was not deleted. The test did not intentionally modify an existing student's session or score.

**Roman Urdu:** Repetition checker comma par sentence ko tukron mein baant kar agreed facts ke sahi summary ko copied argument samajh raha tha. Ollama band nahi tha. Is correction ke baad asli Counsel service ne `qwen2.5:3b` ka jawab accept kiya, aur student ki argument copy karne wali checking ab bhi active hai.

Live API par disposable guest session mein Judge aur Counsel ke turns, ek exhibit, aur early evaluation save hue. Report mein 8 criteria thay. Dobara evaluation maangne par naya score set nahi bana. 38.8/100 sirf test record hai, insani review wala student score nahi.

**Zaroori data note:** live test ne disposable guest/session `backend/courtly_demo.db` mein banaya. Woh record abhi mojood hai aur delete nahi kiya gaya. Kisi purane student session ya score ko jaan-boojh kar change nahi kiya.

## 0.1 What is still not proven

The browser connector reports that its access host is unavailable. The API test is not a browser test. We did not verify the complete six-stage hearing, what the user sees on the Performance page, dashboard refresh, or microphone transcription. We also could not confirm the running backend's exact source checkout from process metadata.

**Roman Urdu:** Browser access ka host unavailable hai, is liye API test ko browser test nahi keh sakte. Poora 6-stage hearing, Performance page, refresh ke baad dashboard, ya microphone transcription verify nahi hui. Running backend ka exact source path bhi process details se confirm nahi ho saka.

## 1. What went wrong in this phase?

The Performance page could throw a synchronous JavaScript error before its error handler got control. Opposing Counsel had a rule that rejected a limited legal concession as though it admitted the whole breach. The Judge's small model sometimes turned disputed ideas into facts or failed to give a final decision at Stage 5.

**Roman Urdu:** Performance page par report function call ka error catch se pehle aa sakta tha. Counsel ka validator ek limited legal baat ko full breach admission samajh raha tha. Judge kabhi disputed baat ko fact bana deta tha ya final decision nahi deta tha.

**Viva Q&A**

1. **Q: Why can HTTP 502 happen when Ollama is running?**  
   **A:** The service can reject generated text after validation. A 502 here did not necessarily mean the model server was offline.
2. **Q: Was every Counsel rejection a false positive?**  
   **A:** No. The first draft repeated an earlier Counsel response and was correctly rejected. The repaired argument triggered an over-broad materiality rule.
3. **Q: Did we remove factual checking?**  
   **A:** No. The validator still rejects unsupported facts and an explicit admission of material breach.

## 2. How does the safe retry work?

The service asks Ollama for a response, validates it, and allows one repair attempt with the violation reasons. If the response is still invalid, the service does not save it. In Stage 5 the repair prompt avoids repeating the rejected answer back to the model.

**Roman Urdu:** Model ka jawab pehle validate hota hai. Sirf ek repair attempt milti hai aur us mein error ki wajah batayi jati hai. Agar doosra jawab bhi ghalat ho, woh transcript mein save nahi hota.

**Viva Q&A**

1. **Q: Why is the retry bounded?**  
   **A:** To avoid loops, repeated cost/time, and multiple accidental turns.
2. **Q: What happens to an invalid AI response?**  
   **A:** It is rejected and not persisted; the saved student submission remains separate.
3. **Q: Why not insert a fixed Judge sentence as fallback?**  
   **A:** That would pretend the model made a valid decision. The system must show a retryable error instead.

## 3. What did real Ollama testing prove?

On isolated SQLite copies, actual `qwen2.5:3b` completed a Counsel repair and Judge Stage 5 turn through Courtly services. The evaluation endpoint then returned eight real model-generated rubric rows, the report endpoint retrieved them, and repeating completion did not duplicate scores. A previous isolated Phase 1B run also exercised early evaluation.

These were test clones. Their scores and progress are not student records or proof of legal accuracy.

**Roman Urdu:** Isolated database copy par actual Ollama model Courtly service ke zariye chala. Counsel repair aur Judge decision save hue; evaluator ne 8 criteria diye; report mila; repeat request se duplicate scores nahi bane. Ye test clone ka data tha, student ka asli result nahi.

**Viva Q&A**

1. **Q: What does idempotent completion mean?**  
   **A:** Repeating the same completion request returns the saved evaluation instead of creating a second set of scores.
2. **Q: Were the clone's 26.1 or 29.8 scores human-reviewed?**  
   **A:** No. They are disposable automated test artifacts only.
3. **Q: Does this prove Pakistani-law accuracy?**  
   **A:** No. It proves a particular service/persistence path worked with model output, not the correctness of legal analysis.

## 4. What remains unknown?

Windows did not permit reading enough process metadata to prove which checkout the live port 3000/8001 processes imported. The browser tool reported its access host unavailable. Therefore there is no verified Chrome journey, no verified live report/dashboard refresh, and no claim that the currently displayed server has the updated code.

**Roman Urdu:** Windows permissions ki wajah se live process ka exact source path confirm nahi hua. Browser access bhi unavailable tha. Is liye Chrome mein complete student journey verify nahi hui aur live server ke updated code ka dawa nahi kiya ja sakta.

**Viva Q&A**

1. **Q: Did the live browser test pass?**  
   **A:** No. It was blocked by unavailable browser access; only automated and isolated service tests passed.
2. **Q: Why not restart the servers anyway?**  
   **A:** Their owning terminals/source identity were not established, so restarting them could interrupt unrelated work or use the wrong checkout.
3. **Q: What is the next safe step?**  
   **A:** Stop the verified frontend/backend from their own terminals, launch from `courtly-main-merged` using the documented commands, then perform the browser walkthrough.

## 5. Test results to remember

- Backend focused suite: **192 passed**.
- Full backend suite: **473 passed, 1 skipped** (custom directory under the user's temporary folder). The first attempt had 44 setup errors because Windows denied a `C:\` temp directory; the rerun passed.
- Frontend Node suite: **38 passed**.
- TypeScript, Ruff, and `git diff --check`: **passed**.
- Production build and live browser walkthrough: **not run / blocked**.

## 6. Latest live checks — 16 December 2026

### What caused the screen to look like a different case?

The name James Henderson and the two exhibit titles in the reported screen are from the frontend's local mock fixture. The live API on port 8001 listed only the Nova Systems v. Solis Logistics case. The generic sentence “Submission noted for the record. Continue, Counsel.” is also a scripted response in the mock courtroom branch. So the screenshot points to mock or stale client state; it does not prove that the backend mixed two case databases. I could not open the browser to prove which state the actual tab had.

I fixed a related source problem: a real hearing could use any old case file still in browser state if its case request failed. Real sessions now show only a dossier whose ID matches that session. If it does not match, Courtly shows the existing retryable loading error. When scripted demo mode is active, the courtroom now labels it clearly. The backend error screen also uses the configured API address instead of suggesting the old port 8000.

**Roman Urdu:** James Henderson aur exhibit ke naam frontend ke mock data mein hain. Port 8001 ka live API sirf Nova Systems v. Solis Logistics case deta hai. “Submission noted for the record…” bhi mock screen ka fixed jawab hai. Is liye screenshot mock ya purani client state ka strong ishara hai; is se yeh sabit nahi hota ke backend ne do databases mila diye. Browser nahi khul saka, is liye main actual tab ka mode confirm nahi kar saka.

Real session ab kisi purani ya doosri case file ko nahi dikhata. Agar backend se isi session ka case na mile, screen retryable error dikhati hai. Mock demo mode active ho to uski wazeh nishani nazar aati hai.

### What worked through the live API?

A new disposable guest and session were created on the real port 8001 API. The Judge opening appeared; two student turns were saved; Counsel answered both; the second response referred to the presented receiving report. Ending at Stage 0 generated a report with eight criteria, and repeating completion did not add another score set. The record was marked `EARLY_COMPLETED`, remained at stage 0, and did not get a progress row. Its 51.7 score is only a disposable automated test result, not a student result and not a human-reviewed legal assessment.

Two new test records remain in `backend/courtly_demo.db`: guest 30/session 49 is an unfinished Stage 0 probe with just the opening; guest 31/session 50 is the early-evaluation test. Neither was deleted. SQLite integrity check passed. Guest history/progress endpoints returned 403, so those UI pages were not verified with guest access.

**Roman Urdu:** Asal port 8001 API par naya disposable guest session chala. Judge ne opening di, student ki do baatein save huin, Counsel ne dono ka jawab diya, aur doosre jawab mein presented report ka zikr tha. Stage 0 par end karne se 8 criteria wali report bani; dobara complete karne se duplicate scores nahi bane. Session Stage 0 par early complete raha aur progress award nahi hua. 51.7 sirf test ka score hai, student ka asli score ya insani qanooni review nahi.

Database mein do naye test records baqi hain: session 49 sirf opening ke saath incomplete probe hai; session 50 early-evaluation test hai. Dono delete nahi kiye. SQLite integrity check pass hua.

### Easy-English viva answers

1. **Mock mode vs real mode:** Mock mode uses local example data and scripted turns. Real mode sends the session to the backend; the backend is configured for Ollama. The demo banner makes the scripted mode visible.
2. **Speech recognition vs AI inference:** The browser microphone turns sound into text. The courtroom model responds only after a finalized submission reaches the backend. A microphone icon alone does not mean the model heard or answered anything.
3. **Frontend state vs database:** The frontend can temporarily retain old case information. The backend database is authoritative for the saved case, transcript, evidence presentation, and evaluation. The new matching guard prevents a stale case from being shown for another session.
4. **HTTP success vs model output:** HTTP 200 means an endpoint completed its operation. It does not by itself prove which model produced the content. Here, `.env` specifies Ollama/Qwen, Ollama showed Qwen loaded, and live Judge/Counsel/evaluator requests worked. Process environment and inference logs could not be read, so I cannot show a direct per-request model trace.
5. **Unit/component tests vs end-to-end:** The 43 Node tests and TypeScript check validate source behavior. The live API test exercised backend persistence. Neither replaces clicking through the Chrome UI. The live browser, console, mic, audio, performance-page refresh, and complete six-stage route remain unverified.

**Roman Urdu:**

1. **Mock aur real mode:** Mock mode local example case aur scripted jawab use karta hai. Real mode backend ko request bhejta hai; backend config Ollama ke liye hai. Banner batata hai ke scripted demo chal raha hai.
2. **Speech recognition aur AI:** Browser microphone awaaz ko text mein badalta hai. Final text backend tak jane ke baad hi courtroom AI jawab deta hai. Sirf mic icon ka matlab yeh nahi ke AI ne suna ya jawab diya.
3. **Frontend state aur database:** Browser purani case file kuch der rakh sakta hai. Saved case, transcript, evidence aur report ke liye backend database asal record hai. Naya ID check doosri case ko dikhne se rokta hai.
4. **HTTP success aur model jawab:** HTTP 200 ka matlab endpoint ne kaam kiya; yeh akela nahi batata ke kis model ne text banaya. `.env` mein Ollama/Qwen hai, Ollama ne Qwen loaded dikhaya, aur live requests chali. Process environment aur inference logs nahi parh sake, is liye har request ka direct model trace sabit nahi.
5. **Tests aur browser journey:** 43 Node tests aur TypeScript source check karte hain. Live API test backend persistence check karta hai. Dono Chrome mein click karke test karne ka badal nahi. Browser, console, mic, audio, report refresh aur tamam 6 stages abhi verify nahi hue.

### Safe manual demo startup

The port 8001 service is already active and returned real API results; do not start a duplicate backend. The frontend listener's owning terminal could not be identified. If you can reach its terminal, stop it there with Ctrl+C, then run:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
$env:NEXT_PUBLIC_USE_MOCKS = 'false'
$env:NEXT_PUBLIC_COURTLY_API_PORT = '8001'
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

If port 3000 is occupied and its owner is unknown, use an available frontend port such as 3001. Then open `http://127.0.0.1:3000` (or `:3001`) in Chrome. Confirm there is no scripted-demo banner, the case is Nova Systems v. Solis Logistics, and the browser Network panel shows the session requests going to port 8001. Use a fresh guest session; do not reuse sessions 49 or 50 for a presentation. Complete two substantive submissions, present `doc-2`, request early evaluation, open and refresh the report, and check that no extra score rows appear. Test microphone permission and speech separately; if recognition fails, use the visibly labeled typed fallback.

**Readiness:** backend APIs and persisted early evaluation are verified; the courtroom is not yet verified as a complete browser demonstration. Do not claim the six-stage journey or voice works until it is checked in Chrome.

## 2026-12-16 update for the viva

### Easy English

- **Why did Counsel return 502?** Sometimes Qwen repeated an earlier argument or added a fact that the case file did not support. The validator was correctly blocking unsafe replies. The repair prompt now focuses on the point that needs an answer, and it can retry only once. If the repaired reply is still unsafe, it is not saved.
- **Was turn 220 a validator mistake?** No. The saved transcript showed the model repeating earlier Counsel wording, including in its repair. That was a real repetition problem. The test used a protected copy, so the original student session was not changed.
- **Did the corrected Counsel work?** Yes, in an isolated real-Ollama API test: three student submissions each received one saved Counsel turn and a Judge turn. The session transcript integrity check passed. This proves the backend service path for those test inputs, not every possible argument.
- **Did we test the microphone in Chrome?** No. Unit tests confirm the frontend leaves recognized speech in a draft for the student to review and submit. A real microphone/browser test is still required. Whisper was not benchmarked because this computer has no installed package or cached model.
- **Can we claim the whole courtroom is browser-ready?** No. This run did not verify the complete Chrome journey or live microphone permission and recognition.

### Roman Urdu

- **Counsel ko 502 kyun mila?** Kabhi Qwen pehli Counsel baat dobara bol raha tha ya case file se bahar naya fact keh raha tha. Validator ne sahi tor par aise jawab roke. Ab repair prompt sirf us nuqte par focus karta hai jiska jawab chahiye, aur sirf ek retry hoti hai. Agar naya jawab bhi unsafe ho to save nahi hota.
- **Kya turn 220 validator ki ghalti thi?** Nahi. Saved transcript mein model ne pehli Counsel wording dobara use ki, repair mein bhi. Yeh asli repetition problem thi. Test protected copy par hua, is liye asal student session nahi badla.
- **Kya Counsel ab chala?** Haan, isolated database ke saath real Ollama API test mein teen student submissions par ek ek Counsel turn save hua aur Judge ne jawab diya. Transcript integrity check pass hua. Is se un test inputs ka backend path verify hua, har mumkin argument nahi.
- **Kya Chrome microphone test hua?** Nahi. Unit tests yeh dikhate hain ke pehchani hui speech draft mein rehti hai aur student usay dekh kar submit karta hai. Asal browser microphone test abhi baqi hai. Whisper benchmark nahi hua kyun ke installed package ya cached model nahi tha.
- **Kya poora courtroom browser-ready sabit hua?** Nahi. Is run mein complete Chrome journey ya live microphone permission aur recognition verify nahi hui.
