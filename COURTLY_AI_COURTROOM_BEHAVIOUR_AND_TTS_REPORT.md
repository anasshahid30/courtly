# Courtly AI Courtroom Behaviour and TTS Report

**Date:** 2026-12-20  
**Checkout:** `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged`  
**Phase status:** **IMPLEMENTED — RUNTIME VERIFICATION PENDING**

This phase improved real-model courtroom behaviour, persisted party selection, grounded client answers, and queued browser speech playback. The application was exercised against local Ollama and an isolated temporary SQLite database. Browser audio, camera, and microphone hardware were not available for live verification, so the phase is not marked fully accepted.

## Confirmed root causes and corrections

### Opposing Counsel and Judge recovery

The small local model sometimes produced a response that did not match the persisted evidence state. The prior validation path could treat a mention of a quality inspection report as reliance on that report even when the student explicitly said they did not rely on it. It also did not consistently distinguish an exhibit listed in a case bundle from one presented in the current hearing. In some invalid-response cases, only one repair was attempted even though a later bounded response could be valid. An exception in the final recovery path referred to an unavailable local `stage_name` value.

The prompt and service now use the evidence index's authoritative presented/unpresented status, keep presentation distinct from admission, and do not demand a report when the student disclaims reliance. Invalid-response repair is bounded to two attempts and targets the specific validator violation. A failed final response remains an error and is not persisted; the student's submission stays saved. The recovery path no longer references the undefined variable. The validator recognizes concise “not tendered” responses for unpresented exhibits.

Real Qwen output remains variable. A prior runtime run returned HTTP 502 after the bounded repair path; the later three-submission run succeeded. This is an observed reliability limitation, not hidden by the successful run.

### Student party selection

The courtroom passed `selectedRole` to its HTTP service, but the service sent only `case_slug`; backend context then hard-coded Claimant Counsel. A defendant session could therefore show one side in the UI while AI context and client consultation represented the other side.

Session creation now sends `student_side`, validates that the selected side exists in the case, persists the matching counsel, returns the side during session restoration, and builds AI context from the persisted counsel. A startup migration adds `sessions.student_role` to an existing database with the backward-compatible default `Claimant Counsel`. No existing session choice or data is rewritten. API callers omitting `student_side` continue to create claimant-side sessions.

### AI Client grounding

Real Qwen consultation initially cited Bill of Lading and Delivery Confirmation contents that were not supplied to the consultation. A defendant-side answer also invented a “force majeure clause” and speculated about its wording, despite the prompt saying document summaries are not document contents and forbidding invented clauses.

Client answer validation now rejects narrow patterns for claims about unavailable bundle document contents and contract clauses. It then makes one bounded repair request that repeats the relevant source limits. If that answer is also invalid, the route returns a recoverable error without saving an exchange. This does not replace model output with a scripted answer.

## Behaviour and integration

- **Judge:** Existing role-specific opening and procedural orchestration remain connected to saved session state. One real opening was generated. Exhibit acknowledgement for an already-presented exhibit was not directly exercised against Ollama in this run.
- **Opposing Counsel:** Prompt and repair handling were corrected for exhibit state, explicit non-reliance, causation, materiality, and breach checks. Three consecutive substantive student submissions received saved Counsel and Judge responses in a real-model session. Duplicate transcript IDs were not observed in that run.
- **Witness:** A real Level 2 witness response was generated for Nadia Qureshi in the Caldera Medical Supply case and saved as one witness turn. It answered within the observed shipment/condition facts and stated uncertainty about when moisture entered the containers. Direct and cross-examination across multiple turns were not both exercised live.
- **AI Client:** Real claimant and defendant consultations were exercised. The claimant response used the correct Nova Systems identity and agreed facts. The defendant session restored as `defendant_counsel`, selected Solis Logistics Corp, and produced a grounded response after the correction. Consultation records remained separate from scored courtroom turns.
- **Hearing orchestration:** The existing orchestrator still chooses the next participant; the model does not directly advance session state. Deterministic regression tests passed. A complete six-stage live trial was not run.
- **Context and isolation:** Existing context remains bounded and session-scoped. Unit/integration regressions passed. Real cross-session contamination checks were not run.

## Text-to-speech

AI speech now uses the browser's native `SpeechSynthesis` API. A FIFO queue ensures only one utterance plays at a time. The speaking indicator begins on the browser's actual `onstart` event, not when text is merely queued. Queue failures advance to the next item and report playback as unavailable. Mute and stop cancel active and queued speech. Available English voices are selected by participant role when the browser provides distinct choices; platform availability determines the result. The AI Client consultation page has auto-play, replay, mute, and stop controls, and leaving the page cancels its playback.

Microphone startup checks whether AI playback is queued or speaking and tells the student to wait. It does not silently stop an active recording. The MediaPipe camera remains independent. Automated tests cover queue order, non-overlap, actual-start status, errors, mute/stop, voice selection, and microphone coordination. **Audible playback and autoplay/voice behavior were not tested in a real browser.** This engine is platform speech, not a neural voice service.

## Actual Ollama runtime evidence

Provider identity was checked as `HTTPXLLMClient`, model `qwen2.5:3b`, pointed at local Ollama `http://127.0.0.1:11434/v1`. Each scenario used a disposable session and temporary SQLite database.

| Scenario | Result | Observed latency |
|---|---|---:|
| Level 1 Judge opening | Saved successfully. “The hearing is now in session. Counsel, you may proceed with your opening submissions.” | 59.67 sec (cold run) |
| Three consecutive Level 1 submissions | Three Counsel + Judge response batches saved; 9 transcript turns with 9 unique IDs, including 3 Counsel turns. | 18.23 sec, 8.53 sec, 7.27 sec |
| Level 2 witness | Nadia Qureshi response saved as a witness turn; identity and uncertainty were checked against the case. | 26.34 sec |
| Claimant client consultation | Real answer returned and one exchange persisted; follow-up GET returned it. First version had unsupported document attribution, which triggered the correction below. | 9.78 sec initial; 4.25 sec after correction |
| Defendant client consultation | Session creation and restoration returned Defendant Counsel; consultation represented Solis Logistics Corp. After the clause check, the answer discussed the dossier's force majeure and notice disputes without asserting an invented clause. | 3.24 sec after correction |

Representative corrected claimant answer: “The delivery of 5,000 optical sensors was scheduled for May 15, 2025, in humidity-sealed containers. However, Solis Logistics delivered the consignment on June 2, 2025, which was 18 days past the agreed deadline. Upon arrival, it was discovered that 1,200 of the sensors had suffered moisture ingress and failed quality assurance testing.”

Representative defendant answer: “Solis Logistics is contesting liability, arguing that the delay in delivery was due to force majeure events and that timely notice of the damaged goods was not provided.” The case dossier describes those as the defendant's position; the answer did not assert a specific clause after the correction.

The first runtime launch without `LLM_API_KEY` failed during harness setup because the local provider factory requires a bearer-key value. The rerun used `ollama-local`; no application code was changed for this configuration issue.

## Tests and checks

- Backend role/client/migration focus: **6 passed, 0 failed** after the final grounding and role changes.
- Full focused backend regression set (Opposing Counsel, orchestration, real-time phase 7, Judge, Witness, Client Consultation, and session-role migration): **273 passed, 0 failed** in 95.52 seconds.
- Frontend Node regressions for voice queue, continuous speech, speech input, and recording cleanup: **20 passed, 0 failed**.
- Targeted ESLint and `tsc --noEmit`: **passed** for changed courtroom/client/audio/service adapter files.
- `git diff --check`: **passed**. Git emitted existing line-ending notices and a warning that the user's global ignore file could not be read in the sandbox.
- Production build: **not run**.

Earlier verification iterations found and corrected stale retry-count expectations, a `stage_name` NameError in final repair, and a test fake that replaced rather than queued its response. The suite was updated to exercise the bounded production behavior; no validator was weakened. An initial test command used the wrong test path, and the first real-runtime launch omitted the local provider key; both were corrected before the successful runs above.

## Outstanding verification and limitations

- **Manual browser verification pending:** audible Judge, Counsel, Witness, and Client playback; voice availability; autoplay restrictions; stop/mute; error recovery; and playback/status timing.
- **Physical device verification pending:** microphone recording and actual Faster-Whisper output, TTS/microphone overlap prevention, camera permissions, actual Face/Pose/Hand landmarks, landmark recovery, and camera persistence while navigating or presenting evidence. Prior vision and transcription reports already mark these checks pending; those limitations remain outstanding.
- Live Ollama verification still needs the Judge's acknowledgement of an already-presented exhibit, an incorrect student factual assertion, both witness direct and cross-examination, a real invalid-response recovery, and session isolation. Mocked regression coverage is not presented as live proof.
- Qwen 2.5 3B has variable output and latency. Bounded repairs can still end in HTTP 502 rather than fabricate success.
- Voice distinctions depend on browser-provided voices. No external TTS service or neural voice was added.
- A defendant-side session role migration is now part of startup. Existing records default to Claimant Counsel; historical sessions cannot infer a prior UI-only side selection because it was never stored.

## Restart commands

From the merged checkout root, start the API in one PowerShell terminal:

```powershell
.\backend\scripts\start_courtly_dev.ps1 -Port 8001
```

In a second terminal from the same root, start Next.js:

```powershell
$env:NEXT_PUBLIC_COURTLY_API_PORT = "8001"
npm run dev
```

Open `http://localhost:3000`. The API applies the additive session-role migration at startup.

## Beginner-friendly architecture explanation

The browser sends the student's chosen side when it creates a hearing. The API checks that the case has that party and saves the matching counsel name with the session. When Judge, Counsel, Witness, or Client context is built, the API uses the saved hearing state and the case dossier as the source of truth. If the small model writes about an exhibit or contract clause the client interview was not given, the application asks once for a corrected answer; if it still fails, it reports an error and does not save that answer. The browser puts voice responses in a one-at-a-time queue and marks a participant as speaking only when the browser reports that audio actually started.

## Files changed for this phase

- `backend/app/core/opposing_counsel/prompts.py`
- `backend/app/core/opposing_counsel/service.py`
- `backend/app/core/client_consultation.py`
- `backend/app/core/context/service.py`
- `backend/app/db.py`
- `backend/app/main.py`
- `backend/app/models.py`
- `backend/app/routes/sessions.py`
- `backend/tests/test_opposing_counsel.py`
- `backend/tests/test_client_consultation.py`
- `backend/tests/test_session_role_migration.py`
- `src/lib/audio.ts`
- `src/lib/courtly-speech.mjs`
- `src/lib/courtly-speech.d.mts`
- `src/lib/__tests__/courtly-speech.test.mjs`
- `src/app/courtroom/page.tsx`
- `src/app/client-consultation/page.tsx`
- `src/services/http/courtroom.ts`
- `src/services/http/adapters.ts`
