# Courtly Phase 8E — Multimodal Delivery Report

**Checkout:** `courtly-main-merged`  
**Branch:** `courtly-final-presentation`  
**Status:** **B — Implemented and automated tests passed; physical camera/microphone inference remains pending.**

## Summary

Phase 8E adds separate, measurement-based visual and vocal delivery observations. Legal advocacy evaluation, progression, certificates, subscriptions, and account rules were not changed. No model was downloaded or run. No backend source, database schema, or student record was changed.

The live camera component retains browser-side MediaPipe processing and now suspends frame scheduling while the page is hidden, clears stale overlays, and resumes on visibility return. The existing microphone stream is reused for amplitude and voice-activity measurements. AI speech, hidden time, and paused intervals are excluded. Session-local aggregates contain measurements and counts only.

## Previous defects and corrections

- **Presence and overlay disagreement:** the live face, pose, and hand labels continue to use the same current inference result as their overlays. Stale landmarks are cleared after loss or tab hiding.
- **Camera resume and duplicate initialization:** hidden pages cancel scheduled inference; returning pages request a fresh frame. The existing start gate and cleanup remain in place. A regression test covers duplicate start attempts and gate release; real camera restart was not exercised here.
- **Frame alignment:** overlays continue to project from intrinsic video dimensions through the same centered `object-cover` transform as the mirrored preview.
- **Unbounded or invalid sample timing:** delivery durations cap each inter-sample contribution at 500 ms for vision and 250 ms for audio. Hidden and paused intervals reset the previous sample timestamp.
- **Audio pause defect found during integration:** the first wiring version discarded silent samples before the pause detector could observe them. Audio eligibility is now based on visible, active, unpaused microphone recording outside AI playback; voice activity is a separate measurement. A regression test confirms silence can form a pause while hidden, paused, and AI intervals are excluded.
- **Missing stage context:** spoken recording aggregates retain the hearing stage at recording start. Camera delivery aggregates retain a bit mask of stages in which eligible speech-linked camera observations occurred; reports show the observed stage numbers.
- **Invalid practice target range:** raising only the minimum pace target could leave the maximum below the minimum. Target sanitisation now keeps the range ordered and has a regression test.

## Architecture and measurements

### Visual delivery

`PresentationAnalysis.tsx` continues to use the existing Face, Pose, and Hand Landmarker tasks. It does not send camera frames or landmark coordinates to the backend. Face, body, and hand tracking controls remain independent from the master overlay toggle.

- Inference is scheduled at roughly 5 frames per second (`200 ms` minimum interval), subject to browser video-frame callbacks and inference runtime.
- Face visibility requires a usable face mesh and visible nose/side-face anchors with confidence at least `0.5`.
- Approximate head orientation is a normalized nose offset from the midpoint of the two side-face landmarks. Provisional left/right boundaries are `-0.22` and `+0.22`. This is not eye contact or attention detection.
- Shoulder alignment uses vertical shoulder difference divided by shoulder width, with an aligned threshold of `0.12`.
- Camera framing uses the normalized face and shoulder positions; it is a geometric check, not a presentation-quality judgment.
- Head-to-shoulder alignment uses a normalized horizontal offset threshold of `0.4`. Torso lean uses shoulder-to-hip displacement divided by torso height, with `0.28` as the provisional upright boundary.
- Hand movement is a descriptive wrist/hand-center displacement proxy (`0.035` normalized frame units). Hand absence is not treated as poor performance.
- Mouth movement is reported descriptively from the supported `jawOpen` blendshape at `0.28`. No emotion, confidence, honesty, personality, intelligence, ability, or psychological state is inferred.
- Reports withhold camera percentages until there are at least 15 valid observations over at least 5 seconds. Each metric also needs at least 15 measured samples.
- Performance summaries retain session-wide camera observations separately from observations during detected student voice activity. Stage presence is retained for delivery observations, but camera metrics are not yet calculated separately for each stage.
- Average inference time and the percentage of samples at or above `100 ms` are observational runtime indicators; they are not model-quality scores.

### Vocal delivery

The analyser reuses the current microphone `MediaStream` and Web Audio `AnalyserNode`; it does not open a second microphone stream. Audio samples are read about every `100 ms`.

- Relative RMS and peak amplitude are calculated from real time-domain samples. No physical decibel value is claimed.
- Voice activity uses an RMS floor of `0.012` or `2.5 ×` an adaptive noise estimate. The estimate starts at `0.005`, updates with `0.92 × old + 0.08 × quiet sample`, and is bounded to `0.001–0.05`.
- A meaningful pause is at least `500 ms` of measured silence after voice has begun. A sample gap is capped at `250 ms`; pausing or hiding the page breaks the interval.
- Low input is a relative RMS below `0.015`. Potential digital clipping is a peak at or above `0.98`. Neither is calibrated to microphone loudness in dB.
- Overall speaking pace is `recognized word count × 60,000 / active recording milliseconds`. Articulation rate uses measured voiced milliseconds as the denominator. Pace is withheld unless audio has at least 5 seconds, 15 audio samples, 50% coverage, and 5 recognized words.
- Cumulative Whisper transcript revisions replace the previous text counts, rather than adding overlapping snapshots. Typed text is excluded. Filler and immediate repetition counts are explicitly approximate transcript observations.
- “Completed spoken submissions” counts only a successfully submitted turn whose text exactly matches the unedited Whisper draft. Manually edited and typed submissions are not counted as verified spoken submissions.
- The optional practice-target attainment is a coaching indicator, not an academic grade. It appears only when both user-selected camera-framing and pace targets have reliable measurements. Each target contributes one binary result and the displayed percentage is the mean of those two results. Missing observations stay unavailable.

### Privacy and persistence

- The existing Faster-Whisper route still receives only the audio needed for transcription. The delivery analyser persists no raw audio.
- Camera data is processed locally. Stored camera aggregates contain counts, durations, and runtime timings, not frames, raw landmarks, or biometric templates.
- Vocal aggregates contain per-recording measurements and transcript-derived counts, not transcript text. Aggregates are keyed by the active session ID and reject a mismatched session ID on restore.
- Camera tracking remains independent of legal scoring and does not affect pass status, access, progression, certificates, subscriptions, or account privileges.

## Files changed

- `src/app/courtroom/delivery-analysis.mjs` and `.d.mts`: audio/VAD measurements, transcript statistics, session persistence, target validation, stage metadata, and practice attainment.
- `src/app/courtroom/page.tsx`: sampling from the existing recorder/analyser, pause/visibility handling, AI speech exclusion, and stage association.
- `src/app/courtroom/__tests__/delivery-analysis.test.mjs`: audio, pause, target, privacy, stage, and eligibility regressions.
- `src/components/courtroom/PresentationAnalysis.tsx`: visible-page lifecycle, runtime timings, live delivery sampling, and independent overlay controls.
- `src/components/courtroom/presentation-analysis.mjs` and `.d.mts`: descriptive visual observations, session aggregates, stage presence, and summary coverage.
- `src/components/courtroom/__tests__/presentation-analysis.test.mjs` and `presentation-camera.test.mjs`: hidden-gap recovery, stage presence, recovery after landmark loss, projection, timestamp readiness, and duplicate-start gate tests.
- `src/app/performance/page.tsx`: separate delivery report in successful and unavailable-legal-report paths, user-adjustable framing/pace targets, measurement coverage, and evidence-linked coaching.

No source changes were made to the backend or grading policy. `next build` added its isolated output types to `tsconfig.json`; those build-only entries and formatting changes were removed afterward. Existing uncommitted `tsconfig.json` paths were preserved.

## Verification results

| Check | Result |
|---|---:|
| Focused delivery, visual-analysis, and camera helper tests | **33 passed, 0 failed** |
| Complete frontend `.test.mjs` suite | **129 passed, 0 failed** |
| Complete backend pytest suite on a disposable SQLite database | **675 passed, 1 skipped, 0 failed** |
| TypeScript (`tsc --noEmit --incremental false`) | **Passed** |
| Targeted ESLint on changed frontend files | **Passed** |
| Ruff (`ruff check app tests`) | **Passed** |
| Isolated Next.js production build | **Passed**; all application routes compiled |
| SQLite `integrity_check` for `courtly.db`, `courtly_demo.db`, `courtly_rag.db` | **All `ok`**; read-only connections |
| SQLite `foreign_key_check` for the same databases | **0 violations**; read-only connections |
| `git diff --check` | **Passed**; Git printed existing line-ending notices only |

The first full backend attempt reached **618 passed, 1 skipped**, then had **57 setup errors** because pytest tried to scan the restricted Windows user temp directory (`PermissionError`). The suite was rerun with `TEMP`, `TMP`, and `--basetemp` pointed to a new workspace-local disposable directory and completed at **675 passed, 1 skipped**. Eight warnings remain: FastAPI/Starlette 422 deprecation warnings and a pytest cache-write warning caused by the restricted `.pytest_cache` path. No backend source fix was indicated.

## Browser verification and remaining runtime limits

The existing Chrome browser loaded `http://127.0.0.1:3000/courtroom` from the running local application. The case selection, role, difficulty, and docket page rendered. DevTools reported **0 console messages**. Six captured requests had no failed status; the `/api/v1/auth/me` and case-file requests returned `200`.

The check did **not** create a hearing, grant camera/microphone permission, start a recording, or run MediaPipe inference. The camera panel is tied to a session; entering a hearing would create application state outside the disposable test database. No physical webcam, microphone, TTS, or live Faster-Whisper transcription was used. Therefore the following still require the user’s attended device check:

- Actual camera permission, Face/Pose/Hand model loading, and landmark overlay alignment on the user’s camera.
- Actual microphone permission, recording pause/resume/stop/cancel, Whisper output, and confirmation that AI playback is absent from sampled audio.
- Camera and microphone recovery after a real browser tab switch while a hearing is active.
- Scroll recovery after returning to a real active hearing. Source inspection found no global body overflow lock, but the reported browser freeze was not reproduced in an active hearing.
- Runtime performance with all MediaPipe tasks and Whisper on the presentation laptop.

The live browser check only verifies the application route and initial network path. It does not establish camera or microphone functionality. Existing MediaPipe assets are present in `public/mediapipe`; actual inference is pending.

## Urgent live webcam regression repair

The user confirmed that Opposing Counsel now responds successfully; that implementation was left untouched.

### Root cause and scope

The exhibit tender handler itself does not call `MediaStreamTrack.stop()`: it sends the tender request, updates the admitted exhibit IDs, and closes the exhibit dialog. The camera bug was in resource ownership. `PresentationAnalysis` owned the camera stream and its React effect cleanup stopped every track whenever that panel unmounted. A panel teardown caused by a courtroom render transition was therefore treated like the student ending the hearing. The panel is conditionally rendered inside the active courtroom view, so its cleanup could run independently of camera intent.

The user-reported physical-device transition immediately after tender was not reproducible in the available local browser, so I cannot claim the specific render transition observed on that device. Development lifecycle logs now record panel mount/unmount, whether the stream remained owned, and every stream release reason. The confirmed defect is the unsafe cleanup behavior; logs are available to identify any future transition precisely.

### Correction

Camera stream ownership now lives at the stable `CourtroomSession` boundary in `presentation-camera-session.mjs`. `PresentationAnalysis` owns only the preview element, MediaPipe instances, and the single inference loop. Panel unmount cancels scheduled frames, persists observations, detaches its preview, and closes its MediaPipe objects without stopping the session-owned stream. If the panel mounts again during the same hearing, it attaches the existing stream identity and restarts local inference without prompting for permission or opening a duplicate stream.

The owner releases tracks for explicit camera disable, hearing completion, permanent courtroom exit, session change, an ended device track, or acquired-stream startup failure. Pending camera requests are invalidated on hearing end; a late stream result is stopped instead of attached. If the device track ends unexpectedly, the existing observations remain saved, the panel shows a clear error, and the student can explicitly re-enable the camera.

### Regression evidence

Added `presentation-camera-session.test.mjs` coverage verifies:

- Opening and closing exhibits, tendering the first and later exhibits, arguments, Judge and Counsel responses, witness examination, objections, stage changes, case brief, client consultation, tabs, microphone transcription, notes, and a visibility transition preserve stream identity and call no track `stop()`.
- Concurrent camera starts share one acquisition and stream; presentation sample aggregation continues after those ordinary interaction updates.
- Explicit disable stops every stream track once; a later explicit enable can acquire a replacement.
- Hearing conclusion and courtroom exit release tracks.
- Unexpected track loss reports `track-ended` while saved observation data remains available.
- A late camera acquisition after hearing end is stopped and never attached.

These are controlled fake-stream lifecycle tests. They do not constitute physical-camera or MediaPipe inference verification.

| Check after the webcam repair | Result |
|---|---:|
| Focused camera session, camera helper, and presentation analysis tests | **28 passed, 0 failed** |
| Complete frontend `.test.mjs` suite | **135 passed, 0 failed** |
| TypeScript (`tsc --noEmit --incremental false`) | **Passed** |
| Targeted ESLint on the modified camera/session/page files | **Passed** |
| Opposing Counsel implementation diff | **None** |

The backend suite was not rerun for this frontend-only lifecycle correction; its prior Phase 8E result remains **675 passed, 1 skipped, 0 failed**. A live controlled-camera exhibit submission and physical-device retest remain pending. The Phase 8E status therefore remains **B — implemented and automated tests passed; physical camera/microphone runtime verification pending**.

## Two-minute manual device checklist

1. From the merged checkout, start Courtly with the commands below and open `http://127.0.0.1:3000`.
2. Begin a disposable practice hearing; use the webcam panel’s **Enable camera** control and grant camera access in the browser prompt.
3. Confirm a live preview, current tracking status, and aligned face/pose/hand overlays. Toggle each overlay and tracking category independently.
4. Start microphone recording and speak a short sentence, pause for a second, resume, and stop. Confirm the editable Whisper draft appears and is not auto-submitted.
5. While a court AI response is speaking, confirm voice activity and delivery observations do not include that playback.
6. Switch to another browser tab for several seconds, return, and confirm tracking resumes, the microphone interval is excluded while hidden, and page scrolling still works.
7. Complete a practice report and confirm unavailable values remain unavailable and delivery observations are separate from legal scores.

## Exact restart commands

Open two PowerShell terminals in the merged checkout root:

```powershell
.\backend\scripts\start_courtly_dev.ps1
```

```powershell
.\scripts\start_courtly_frontend.ps1
```

Both scripts are guarded: they check their own checkout/runtime and refuse to stop an occupied listener. The frontend expects the backend health endpoint at `127.0.0.1:8001`.

## Viva explanation

### English

Courtly keeps legal advocacy scoring separate from presentation coaching. MediaPipe measures visible camera geometry in the browser. The existing microphone analyser measures relative sound level and voice activity, while Faster-Whisper supplies recognized words for pace and approximate filler counts. The app stores only session-scoped measurements, not camera video or raw recording files. If there is not enough reliable data, the report says it is unavailable instead of assigning zero. These delivery observations never change academic marks.

### Roman Urdu

Courtly mein qanooni advocacy ka score aur presentation coaching alag rakhe gaye hain. MediaPipe browser ke andar camera se face, shoulders aur hands ki visible position measure karta hai. Maujooda microphone analyser awaaz ka relative level aur speech activity naapta hai, aur Faster-Whisper pehchane hue alfaaz se bolne ki raftaar ka andaza deta hai. App sirf session ke aggregate measurements rakhti hai; camera video ya raw recording file save nahi karti. Agar data kafi reliable na ho to report zero dene ke bajaye “unavailable” batati hai. Yeh delivery measurements academic marks ko change nahi karte.
