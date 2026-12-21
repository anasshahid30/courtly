# Courtly Phase 8B.2 — AI Behaviour and Evidence Report

**Checkout:** `courtly-main-merged`  
**Status:** **IMPLEMENTED — TARGETED RUNTIME VERIFIED; FULL BROWSER/HEARING VERIFICATION PENDING**  
**Model exercised:** Ollama `qwen2.5:3b`  
**Data safety:** Live probes used unique disposable SQLite databases and removed them after closing the SQLAlchemy engine. No student database was used, reset, or deleted.

## Summary

The phase addressed side assignment, exhibit retry, AI dialogue formatting, repeated evidence handling, and late frontend responses. Focused backend and frontend checks passed. A real Ollama-backed client endpoint request and a real defendant-side hearing request completed against disposable databases.

This is not a claim that the whole application has passed browser acceptance. The checks used FastAPI's in-process HTTP test client; no physical microphone, camera, TTS playback, browser network panel, or full six-stage hearing was exercised. The latest live hearing run covered the hearing opening, exhibit persistence and retry, and one Counsel/Judge response cycle.

## Root causes found

1. **Party roles were treated as fixed.** Several courtroom prompts and labels described the learner as claimant and the opponent as defendant. The backend also picked the Defendant party as opposing counsel regardless of the saved `student_side`. Defendant learners could receive advice that argued for their own party. Witness selection in the UI similarly assumed one fixed side.
2. **The Defendant-side repair path reused Claimant-specific rules.** When the first model response failed a factual check, the repair could inherit the wrong case-specific assumptions and reject a repaired response for unrelated wording.
3. **Model serialization could reach the spoken transcript.** Plain-text labels such as `Spoken Text:` and markdown emphasis were not consistently stripped. Missing `spoken_text` could also cause serialized JSON to be used as dialogue.
4. **Exhibit retries were not idempotent at the endpoint.** A successful first save followed by a network retry returned HTTP 409, even though the exhibit was already persisted. A client that lost the later orchestration response could also retry without first resynchronizing the saved transcript.
5. **The Judge prompt did not clearly prevent re-tendering.** It could request an exhibit that was already marked presented.
6. **A client assurance answer triggered a narrow model weakness.** Real Qwen output to “Are you truthful?” added irrelevant phrases about “the context” and “information I have.” The prior validator correctly rejected this as off-topic, resulting in a 502 with no saved exchange. A bounded answer normalizer now removes only those appended context qualifications for personal assurance questions.

## Corrections implemented

### Role-aware courtroom behaviour

- Resolve the student's party from the persisted counsel role, then resolve the opposing party from the case data.
- Build a Defendant-student opposing-counsel prompt that explicitly assigns Claimant Counsel to the Claimant and requires a concise response to the latest saved student submission.
- Keep the existing Claimant-specific prompt path for Claimant students. Defendant-side repair now uses the same party-aware instructions and neutral factual validator as its initial response, with one bounded repair attempt.
- Make transcript speaker labels, stage descriptions, and the sidebar reflect the current student side. Opening stage wording is neutral for other case files while retaining case-specific Nova wording where applicable.
- Select the student's own party witness for direct examination and the opposing party witness for cross-examination. Honor a witness identity returned in turn metadata.
- Add a Judge instruction not to ask for exhibits already marked presented; validate this condition against prompt context.

### Evidence, dialogue, and retry handling

- Parse the model's spoken text separately from strategy metadata; strip markdown wrappers and do not turn missing dialogue into serialized JSON.
- Reject unsupported contract terms, unsupported absence claims, and denial of an established delivery deadline in Defendant-side Counsel output. Preserve the established delivery deadline while avoiding unsupported in-transit condition and causation claims.
- Make repeated exhibit submission return the existing persisted exhibit successfully (HTTP 200) instead of an error. The database uniqueness race path re-queries and returns the existing record.
- Resynchronize the transcript after an orchestration retry and reject stale asynchronous responses from a prior active session before applying them to frontend state.
- Keep client consultation separate from courtroom turns so private consultation is not scored as advocacy.
- For a direct truth/honesty question only, trim appended contextual qualifications such as “within the context of…” or “based on…”. Normal evidence validation still runs on the normalized answer; if it remains unsupported or empty, it is rejected and not persisted.

## Real inference and endpoint evidence

These results came from actual Ollama inference through the application endpoint, with temporary databases. They are not mocked model responses.

### Client consultation

- Side: **Defendant Counsel**; assigned client: **Solis Logistics Corp**.
- Question: “Are you truthful?”
- Raw model output: `Yes, I am truthful within the context of our conversation and the information I have.`
- Application response after the narrowly scoped cleanup: **HTTP 201**, **2.22 seconds**; answer: `Yes, I am truthful`.
- Disposable DB check: one client consultation exchange persisted and **zero courtroom turns** were created.
- A preceding unnormalized probe took **4.44 seconds** and returned HTTP 502 after both the initial answer and one bounded repair repeated contextual wording. No consultation exchange was saved. The post-processing correction was then added and the real inference was repeated successfully.

### Defendant-side hearing and exhibits

- Hearing open: **HTTP 200**, **6.95 seconds**; the real Judge turn was returned.
- First `doc-1` exhibit presentation: **HTTP 201**.
- `doc-2` exhibit presentation: **HTTP 201**.
- Duplicate retry for `doc-1`: **HTTP 200**, returning the existing record.
- Persisted evidence list: `['doc-1', 'doc-2']`.
- One saved student submission then triggered a real Counsel/Judge cycle: **HTTP 200**, **11.86 seconds**, speaker types `opposing_counsel` and `judge`.
- Counsel output: “The written delivery requirement is indeed critical. However, the agreed facts establish the condition of the goods upon arrival, not the cause of the delay or the condition of the containers during transit.”
- Disposable DB check after the cycle: four turns and two exhibits persisted.

This confirms one grounded, role-consistent live response cycle. It does not establish the quality of every later stage, witness answer, objection, or final judgment.

## Regression and static checks

| Check | Result |
|---|---:|
| Focused backend tests: client consultation, context, Judge, opposing Counsel, orchestration, trial/evidence, Phase 8B.2 role reliability, and playable levels | **269 passed**, 0 failed; 6 FastAPI/Starlette deprecation warnings; 46.69 seconds |
| Focused Node regression suite: courtroom session restoration, side-aware case data, webcam/MediaPipe analysis and projections | **40 passed**, 0 failed |
| TypeScript compile (`tsc --noEmit`) | **Passed** |
| Targeted ESLint | **0 errors**, 1 warning: `useCallback` in `src/app/courtroom/page.tsx` has an unnecessary `activeBackendSessionId` dependency |
| Targeted Ruff | **Passed**, all checks clean |
| SQLite test database integrity (`PRAGMA integrity_check`) | **Passed** (`ok`) |
| `git diff --check` | **Passed**; Git printed existing LF-to-CRLF conversion notices |

The first rerun of the assurance regression test caught a defect in the initial helper placement (`_is_off_topic_for_personal_assurance` returned `None`). Its function body was repaired and the full 269-test focused backend set was rerun successfully. Ruff also found five formatting/lint issues in the touched service/probe/test files; those were fixed and Ruff was rerun cleanly.

The deprecation warnings are emitted by the installed FastAPI/Starlette telemetry integration for the legacy 422 status constant. They did not fail tests and were not hidden. The ESLint warning remains low severity and does not prevent compilation; no browser run was made to test its runtime behavior.

## Remaining limitations and verification backlog

- **Retrieval:** An earlier live run logged `Courtroom RAG retrieval failed open at stage 0:`. The hearing service continues with empty retrieved context on retrieval failure. This phase did not repair the RAG backend, and the final one-turn probe does not prove retrieval succeeded. Model output must therefore be treated as grounded in the saved case and submitted/presented evidence supplied to the prompt, not as verified by external legal retrieval.
- **Full hearing:** No actual six-stage hearing, complete direct/cross examinations, final evaluation, certificate/progression action, or replay/recovery from a dropped browser connection was run live. Focused tests cover the listed role and idempotency defects, but do not substitute for this acceptance run.
- **Browser/devices:** No live browser was inspected. Microphone capture, continuous transcription, webcam/MediaPipe overlay, visual controls, TTS audibility, network panel, and browser console remain pending manual runtime verification.
- **Coverage of the opposite side:** The live hearing probe used Defendant Counsel. Claimant-side behavior is covered by existing tests and prior probes but was not repeated in this final runtime run.
- **Model variability:** The client cleanup is intentionally narrow. Other irrelevant wording or unsupported assertions are still rejected by validators and may yield an honest 502 after the single repair attempt.
- **Production build:** Not run in this bounded phase verification.

### Cumulative outstanding requirements

1. Run browser acceptance as both Claimant and Defendant, including both parties' direct/cross witness flows and every stage.
2. Verify exhibit presentation, dialogue after a dropped request, report persistence/retrieval, progression eligibility, and certificates through the browser/API end to end.
3. Diagnose and rerun the RAG stage-0 retrieval failure; record sources actually supplied to the model.
4. Verify real microphone, Faster-Whisper, camera, MediaPipe landmarks, and audible TTS in a browser with available hardware.
5. Decide whether to remove or justify the `activeBackendSessionId` ESLint dependency warning after checking callback freshness semantics.

## Beginner-friendly viva explanation

### English

Courtly now checks which party the student represents before it asks the AI to respond. If a student is Defendant Counsel, the AI opposing lawyer must speak for the Claimant, and the witness buttons choose the correct side. Evidence retries return the evidence already saved, so a temporary network retry does not create an error or a duplicate. The AI still has the final say on its spoken words, but the backend checks factual rules and allows only one repair attempt. I tested real Ollama responses and stored the test data in a temporary database. One answer needed a small cleanup because the model added irrelevant context after saying it was truthful. The short full hearing and physical browser/device checks are still pending.

### Roman Urdu

Ab Courtly pehle check karta hai ke student kis party ka lawyer hai. Agar student Defendant Counsel ho, to AI opposing lawyer Claimant ki taraf se jawab deta hai, aur witness buttons bhi sahi party ke witness ko select karte hain. Agar network retry ki wajah se exhibit dobara bheja jaye to server wahi pehle se saved exhibit wapas deta hai; duplicate record nahi banta. AI apne alfaaz banata hai, jab ke backend facts aur role ko validate karta hai aur sirf aik martaba correction mangta hai. Maine real Ollama inference aur temporary database ke saath test kiya. Model ne “truthful” kehne ke baad ghair-zaroori context add kiya, is liye us assurance jawab se sirf woh extra jumla hata diya gaya. Mukammal six-stage hearing aur asli browser, microphone, camera aur TTS checks abhi baqi hain.

## Restart commands

From the merged checkout's `backend` folder, the existing guarded development startup script checks the selected interpreter, dependencies, runtime configuration, and port before launching the API on port 8001:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\scripts\start_courtly_dev.ps1 -Port 8001 -Reload
```

In a second PowerShell window:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
npm.cmd run dev
```

## Phase decision

**Phase 8B.2 is implemented and targeted runtime verified, but not fully accepted.** The final real client and one-turn hearing paths passed, all 269 focused backend tests and all 40 focused Node tests passed, and TypeScript/Ruff checks passed. Full browser/device and six-stage verification is still pending, and the observed RAG fail-open issue remains unresolved.
