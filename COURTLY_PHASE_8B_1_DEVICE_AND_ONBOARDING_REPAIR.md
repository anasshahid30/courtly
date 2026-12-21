# Courtly Phase 8B.1 — Device and Onboarding Repair

**Checkout:** `courtly-main-merged`  
**Phase status:** **IMPLEMENTED — RUNTIME VERIFICATION PENDING**  
**Acceptance:** automated and production-build checks pass; physical microphone, camera, audible TTS, actual Whisper inference, and live landmark alignment remain unverified.

## Scope and evidence limits

The Phase 8A, Continuous Speech Transcription, Advanced Computer Vision, and AI Courtroom Behaviour/TTS reports were reviewed. The changes below stay within the requested jurisdiction, onboarding, microphone, speech coordination, camera analysis, and courtroom usability scope. Evaluator scoring, model selection, RAG documents/database, student records, subscription rules, and progression rules were not changed. No work was staged, committed, pushed, or reset.

The attachment supplied the written task, but no separate screenshot image files were present in the inspectable attachment bundle. The reported visual defects were therefore checked against source code and existing test evidence; screenshot pixels could not be re-reviewed. The supported computer-use browser host was unavailable. Edge and Chrome are installed, but Playwright, Puppeteer, and `@playwright/test` are not installed. A disposable Edge headless attempt returned no DOM or diagnostics. This is not counted as browser verification.

## Confirmed defects and corrections

### 1. Product jurisdiction and legal wording

**Root cause:** product profile, demo content, visible copy, and role prompts had accumulated hard-coded England & Wales/common-law terminology and US federal labels. Some static demo legal sources were comparative authorities without a clear enough warning beside their use.

**Correction:** Pakistan is now the product jurisdiction and Business and Commercial Law the practice focus. Experience labels use student and early-career language. Role prompts treat each matter as a fictional educational simulation and do not assume Pakistani law or invent provisions. Comparative sources retain their true source jurisdiction and are labelled as not Pakistani law; they were not relabelled or moved into the RAG corpus. Product copy states that current retrieval material is not yet a comprehensive, verified Pakistani-law corpus.

**Remaining gap:** authentic Pakistani legal grounding is not established. Courtly should not present a cited rule as Pakistani law until the retrieval corpus and source applicability are independently verified.

### 2. False onboarding audio verification

**Root cause:** the old onboarding success state could be reached without evidence that the browser had captured microphone audio.

**Correction:** onboarding now has explicit device states and requests real `getUserMedia` permission. The user can select an available input, observe a live input meter, record a short test, stop, play it back, retry, and request authenticated Faster-Whisper calibration when signed in. “Verified” requires nonempty recorder output and a measured input signal; transcription verification additionally requires a successful recognition response. Permission denial, missing devices, no speech, unavailable transcription, and failure remain distinct outcomes. Camera testing is optional and text-only continuation stays available. Camera and microphone cleanup are separated, and late permission responses after closing onboarding release their streams.

**Remaining gap:** physical permission granted/denied, real-device recording/playback, and actual recognized speech were not exercised in this environment.

### 3. Courtroom microphone capture and transcription recovery

**Root causes found in the source path:** the microphone control was blocked while AI speech was marked active; a final transcription failure could leave the interface in a state that did not expose the recoverable error; and snapshot assembly used `requestData()` followed by a guessed short wait, which could race MediaRecorder’s delivery of the new chunk. Existing progressive snapshots are still every 10 seconds.

**Correction:** starting capture cancels AI speech safely; microphone controls have visible text and a visible AI speech stop action. MediaRecorder’s delivered timeslice chunks are assembled directly instead of relying on the guessed `requestData()` delay. Transcription calls remain serialized/coalesced, recognized text stays editable, manually edited drafts are protected, and speech is never submitted without an explicit student action. A failed final request exposes an error/retry state. Existing pause/resume/stop/cancel behavior, continuous stream segmentation, request size limits, and the ten-minute active-recording cap remain. The cap and snapshot interval are visible in the interaction UI.

**Latency status:** the requested 2–5 second incremental result has **not** been demonstrated. The 10-second snapshot cadence was retained because no realistic hardware/model latency benchmark was available; lowering it without that measurement could create overlapping or excessive CPU inference. No zero-gap segment-boundary claim is made.

### 4. AI speech and microphone coordination

**Root cause:** the UI treated the AI speaking indicator as a reason to disable the student microphone, although playback can be safely cancelled; a stale speaking state could make that block appear permanent.

**Correction:** the existing FIFO speech service continues to allow one utterance at a time and derives speaking state from browser playback events. Starting microphone capture stops active/queued AI speech first. A labelled Stop AI speech control remains available, and microphone startup is only refused while the AI is still generating a response. Typed input remains available when the microphone is idle.

**Remaining gap:** no physical browser voice/autoplay path was tested, so actual `SpeechSynthesis` voice availability, audible playback, and event timing remain unverified.

### 5. MediaPipe overlay alignment and recovery

**Root cause:** independent live-video inference calls could observe different frames, and choosing the first returned face could draw a background face over the visible student. Overlay freshness and inference failure also needed explicit invalidation.

**Correction:** Face, Pose, and Hand inference now receive one frozen offscreen copy of the eligible video frame. A face candidate is selected by alignment with the pose nose. The overlay maps intrinsic video coordinates through the same object-cover crop as the preview, and video plus overlay are mirrored together. Canvas backing dimensions follow the video; obsolete results are cleared on inference errors and stale inference. A returning detection can restore live state without restarting the camera loop. Existing camera-start and inference gates continue to prevent duplicate streams/loops.

**Remaining gap:** geometry and lifecycle helpers pass deterministic tests, but this does not prove that a real face mesh, pose skeleton, or hand overlay follows a person on this device. Actual detector output, browser DPR/resizing, and loss-and-recovery behavior need a physical-camera check.

### 6. Presentation-analysis measurements

**Root cause:** earlier percentages could use a general frame count for metrics whose landmarks were unavailable or whose task was disabled. This could turn missing observations into misleading low visibility or apparently complete posture values.

**Correction:** each metric now uses its own valid-observation denominator. Disabled tracking categories and absent landmarks remain unavailable. Per-metric values require at least 15 valid observations; otherwise the UI reports insufficient evidence. Summary data includes observation counts and only neutral scalar aggregates. Presentation observations remain separate from the legal advocacy score.

### 7. Courtroom interaction details

**Correction:** microphone controls and Stop AI speech have visible labels; evaluation readiness and status copy are separated for readability; broken encoding in the edited user-facing strings was corrected; camera state/statistic labels and local-processing status are clearer. Existing hearing controls and application logic were retained.

## Files changed

- **Calibration/transcription:** `backend/app/routes/voice.py`, `backend/tests/test_voice_transcription.py`, `src/services/http/courtroom.ts`, `src/components/auth/OnboardingModal.tsx`, `src/components/auth/onboarding-calibration.mjs`, `src/components/auth/onboarding-calibration.d.mts`.
- **Courtroom speech:** `src/app/courtroom/page.tsx`, `src/app/courtroom/continuous-speech.mjs`, `src/app/courtroom/speech-input.mjs`, `src/app/courtroom/__tests__/audio-recording.test.mjs`, `src/app/courtroom/__tests__/continuous-speech.test.mjs`, `src/app/courtroom/__tests__/speech-input.test.mjs`, and `src/lib/courtly-speech.mjs` with its tests/declaration.
- **Camera and analysis:** `src/components/courtroom/PresentationAnalysis.tsx`, `src/components/courtroom/presentation-camera.mjs` and declaration, `src/components/courtroom/presentation-analysis.mjs` and declaration, and the presentation-camera/analysis/assets regression tests.
- **Jurisdiction/copy:** `src/data/product-profile.mjs` and declaration, `src/data/mock-data.ts`, `src/data/level-curriculum.mjs` and declaration, `src/data/learning-levels.ts`, `src/app/page.tsx`, `src/app/dashboard/page.tsx`, `src/app/performance/page.tsx`, `src/app/workspace/page.tsx`, `src/components/courtroom/ObjectionModal.tsx`, `src/components/layout/Footer.tsx`, and Judge/Opposing Counsel/Witness prompt files. Related product-profile and curriculum regression tests were added or updated.
- **Prompt regression:** `backend/tests/test_judge.py` and `backend/tests/test_opposing_counsel.py`.

## Verification results

| Check | Result | Evidence |
|---|---|---|
| Backend focused regression | **PASS** | `test_voice_transcription.py`, `test_judge.py`, and `test_opposing_counsel.py`: **188 passed** in 52.75 seconds, using isolated pytest temporary databases. |
| Frontend focused regression | **PASS** | **51 passed, 0 failed**, covering onboarding capture states, MediaRecorder chunks/snapshots, editable draft protection, TTS queue/error/stop behavior, MediaPipe logging, projection, candidate selection, stale inference, observation coverage, legal profile, and learning levels. |
| TypeScript | **PASS** | `tsc --noEmit --incremental false`. |
| Ruff | **PASS** | Changed voice, prompt, and focused backend test files: all checks passed. |
| Targeted ESLint | **PARTIALLY VERIFIED** | **0 errors, 16 warnings**, all unused-variable warnings in `src/data/mock-data.ts` and `src/services/mock/index.ts`. Warnings were not hidden or suppressed. |
| Production build | **PASS** | Next.js 16.4.6 compiled, completed TypeScript and prerendered all nine routes using a unique temporary `distDir`; the original Next config was restored and temporary build output removed. |
| Production route smoke | **PASS (HTTP only)** | Disposable production server returned `/`, `/courtroom`, and `/performance` with HTTP 200. This does not exercise client actions or devices. |
| Browser console/network and interactive UI | **BLOCKED** | CUA browser host unavailable; the installed Edge headless attempt emitted no DOM/diagnostics. No browser-console or failed-request report is claimed. |
| Physical microphone and Faster-Whisper | **BLOCKED** | No real microphone audio or genuine speech fixture was available; no live authenticated calibration/transcription was run. |
| Camera and actual MediaPipe landmarks | **BLOCKED** | No physical webcam inference was run. Landmark geometry tests are synthetic/deterministic regression evidence only. |
| Audible TTS | **BLOCKED** | No browser voice playback was available to verify audibility or autoplay behavior. |
| Main student database/RAG store | **NOT TOUCHED** | Tests used isolated temporary databases. No student rows, RAG records, or vector index were changed. |
| `git diff --check` | **PASS** | No whitespace errors; Git printed line-ending normalization and global ignore-access warnings. No staging/commit/push occurred. |

The first focused backend rerun exposed one stale prompt assertion expecting old England/US wording. The test was updated to assert the current fictional-simulation rule, then the single test passed and the full focused set passed. The initial Ruff command used a Python installation without Ruff; rerunning the installed Python 3.14 `ruff.exe` passed. An initial PowerShell HTTP request used the legacy parser; retrying with `-UseBasicParsing` returned the three 200 responses above. These were harness/expectation issues, not hidden application failures.

## Acceptance classification

| Feature | Status |
|---|---|
| Pakistan product focus and honest fictional/legal-source wording | **PASS** for application copy and prompt behavior; legal corpus grounding remains incomplete |
| Onboarding capture/state logic and authenticated calibration route | **PARTIALLY VERIFIED** by code/regression tests; actual device and Whisper inference pending |
| Courtroom recording assembly, edit protection, explicit submission, and retry state | **PARTIALLY VERIFIED** by code/regression tests; live decode and 2–5 second latency target pending |
| TTS queue and microphone interruption logic | **PARTIALLY VERIFIED** by regression tests; audible browser playback pending |
| Face/Pose/Hand frame alignment and stale-result recovery | **PARTIALLY VERIFIED** by deterministic helper tests; actual landmarks pending |
| Presentation metric denominators and low-sample availability | **PASS** for tested helper behavior; real observation quality pending |
| Production compile/build and route delivery | **PASS** |
| Full phase acceptance | **IMPLEMENTED — RUNTIME VERIFICATION PENDING** |

## Outstanding verification and device checklist

1. Reattach the three screenshots if pixel-level review is required; they were not available as inspectable image files in this run.
2. Start the merged app with a reachable configured Ollama endpoint (the Phase 8A report recorded that the backend startup guard refused when Ollama was unavailable). Sign in and test the onboarding microphone with permission granted, denied, and with no device.
3. Speak the calibration sentence, stop, play it back, and confirm Faster-Whisper returns the actual words. Repeat with silence and a controlled API failure; confirm explicit no-speech/unavailable/retry states.
4. In a live hearing, speak, pause/resume, cross a 30-second recorder segment boundary, edit the draft during an in-flight snapshot, stop, retry one failed request, and submit exactly once. Measure real first-visible recognition latency. The current snapshot interval is 10 seconds, so the 2–5 second target must not be reported as met until changed and measured.
5. Enable the optional camera while recording. Resize and mirror the preview; compare face mesh, pose and hands to the student. Move out of view and return, then test camera denial/disconnect and confirm no duplicate streams/loops or stale overlays.
6. Hear an AI response, use Stop AI speech, and start the mic during playback. Verify the AI audio is not captured as student speech, typed entry remains usable, and mute/cancel/error clears the speaking state.
7. Inspect browser console, network failures, API logs, and actual MediaPipe/Whisper responses during these steps. These checks are required before moving this phase from partial to fully verified.

## Restart commands

From the merged checkout root, use one PowerShell terminal for the backend:

```powershell
.\backend\scripts\start_courtly_dev.ps1 -Port 8001
```

In a second terminal, use:

```powershell
$env:NEXT_PUBLIC_COURTLY_API_PORT = "8001"
npm run dev
```

Open `http://localhost:3000`. The backend script performs its configured provider preflight; it will refuse startup if its required Ollama endpoint is unreachable. No model setting was changed for this phase.

## Viva explanation

### Beginner-friendly English

“Courtly used to show the microphone as verified before proving that it had captured sound. Now onboarding asks the browser for permission, checks a real input level, records and plays a short test, and can ask the authenticated Whisper service to recognize the words. In the courtroom, audio chunks are joined before transcription, recognized text stays editable, and the student must press Submit. The camera analysis uses local MediaPipe points and reports only observations with enough valid samples; those observations do not change the legal score. Automated checks and the production build passed, but I still need a real microphone, webcam, browser and audible TTS test before claiming full runtime verification.”

### Roman Urdu

“Pehle Courtly microphone ko sound record kiye baghair verified dikha sakta tha. Ab onboarding browser se permission leti hai, asal microphone level check karti hai, chhoti recording karke usay play karti hai, aur login honay par Whisper se alfaaz pehchan sakti hai. Courtroom mein audio chunks jor kar transcription hoti hai, pehchana hua text edit ho sakta hai, aur submit student khud karta hai. Camera analysis MediaPipe ko browser mein chalati hai aur sirf kafi valid observations par feedback deti hai; is se legal score nahi badalta. Automated tests aur production build pass huay, lekin mukammal runtime verification ke liye asli microphone, webcam, browser aur TTS audio test abhi baqi hain.”
