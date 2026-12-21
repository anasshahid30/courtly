# Courtly Advanced Computer Vision and Presentation Analysis Report

**Date:** 2026-12-20  
**Checkout:** `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged`  
**Scope:** Local browser Face, Pose and Hand Landmarker improvements in the existing courtroom presentation panel. The cinematic layout, evaluator scoring, AI models, RAG and subscription code were not redesigned or changed.

## Summary

The existing optional camera panel now uses MediaPipe Face Landmarker, Pose Landmarker Lite and Hand Landmarker from local same-origin model/WASM files. Face inference returns the real 478-point face mesh; the overlay draws the tessellation connections supplied by MediaPipe instead of showing a sparse selection of face dots. Pose and up to two hands use actual detector landmarks and connection sets. The face, pose and hand results are not simulated.

The loop checks that video has dimensions and a new frame, schedules inference at a 200 ms minimum interval (about five frames per second), prevents duplicate starts and inference callbacks, and updates React status at most about once a second. The “Track face”, “Track body” and “Track hands” controls pause their respective inference tasks and label their report fields as unavailable; “Show all landmarks” controls the canvas. The canvas redraws independently for current inference output and scales to the webcam's object-cover box and device pixel ratio. Both preview and canvas are mirrored together.

Session observations are aggregate counts/durations in browser local storage under a session-specific key. The implementation does not persist frames or landmark coordinate histories and does not send those observations to the Courtly backend. The performance report reads the same aggregate, in a separate section from legal scoring. Webcam observations do not change any of the eight legal advocacy rubric scores.

## Previous limitations and source-level causes

The original merged implementation had useful Face and Pose inference, camera lifecycle and XNNPACK filtering, but the source showed several limitations:

- Face drawing sampled only every sixteenth landmark, so it did not show the full face mesh. There was no Hand Landmarker model or inference.
- The overlay had a single toggle and did not distinguish face, body and hand layers.
- The session aggregate had face visibility and some shoulder/framing values, but not hand visibility/activity, head direction distribution, head movement, head/shoulder alignment or full tracking coverage.
- Every inference exception stopped the stream and closed models. That made a single transient frame error look like a permanent tracking failure. Ordinary missing landmarks did continue, but there was no explicit recovery regression case.
- The callback polled with `requestAnimationFrame`, and React state was updated on each inference sample. That created unnecessary scheduling and UI updates.
- The current original canvas geometry already approximated the video's `object-cover` scaling and both elements were mirrored. The new mapping helper makes that math explicit and regression-tested.

These are confirmed limitations in source. A particular user's physical webcam freeze/root cause was **not** confirmed: the browser automation host was unavailable and this environment did not have camera access. I have not attributed a physical failure to a specific device or browser.

## Models and local files

| Task | Model / runtime | Local path | Use |
|---|---|---|---|
| Face | MediaPipe Face Landmarker | `public/mediapipe/models/face_landmarker.task` | 478 facial landmarks, real tessellation mesh, approximate face direction |
| Pose | MediaPipe Pose Landmarker Lite | `public/mediapipe/models/pose_landmarker_lite.task` | 33 body points and MediaPipe skeletal connections |
| Hands | MediaPipe Hand Landmarker, float16 version 1, 7,819,105 bytes | `public/mediapipe/models/hand_landmarker.task` | Up to two hands, 21 points each, handedness categories and hand connections |
| WASM | `@mediapipe/tasks-vision` 1.4.0 local files | `public/mediapipe/wasm/` | On-device MediaPipe execution |

The hand task came from Google's version-pinned URL: `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`. Its SHA-256 is pinned in the asset regression test and verified as `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1`. `public/mediapipe/ATTRIBUTION.txt` records the source and digest. Google's Tasks Vision documentation describes the Face, Hand and Pose task interfaces and local task assets: [MediaPipe Tasks Vision](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/web/vision/README.md).

## What the measurements mean

The math describes visible camera geometry only. It is not a medical posture measurement and does not infer confidence, honesty, emotion, personality, competence or legal ability.

- **Face visibility:** a face result must contain the nose and both cheek-side landmarks used by the orientation proxy. A missing face is measured as not visible for that frame, rather than triggering a tracking error.
- **Head direction:** the nose's horizontal position relative to the two face-side points is normalized by face width. Values inside/outside a small threshold are summarized as approximately forward / image-left / image-right. This is not eye-contact detection.
- **Head movement:** adjacent valid normalized head-direction samples are compared; a change of at least 0.18 is counted as observable movement. No earlier landmark sequence is retained.
- **Upper-body visibility:** both shoulders and at least one elbow must exceed the 0.5 visibility/presence threshold. Missing points are unavailable, not poor posture.
- **Shoulder alignment:** the vertical difference between left and right shoulders is divided by shoulder width; a ratio at or below 0.12 is approximately level.
- **Head/shoulder alignment:** pose nose horizontal offset from shoulder midpoint is normalized by shoulder width; a ratio at or below 0.4 is approximately centered.
- **Camera framing:** the face proxy and shoulder midpoint must lie within the configured normalized image region.
- **Torso/posture proxy:** when both hips and shoulders are visible, lateral hip-to-shoulder displacement is normalized by their vertical separation. The `uprightPosturePercent` field remains an approximate, camera-relative proxy.
- **Upper-body movement:** successive shoulder centers are compared. A movement at or below 0.035 of normalized frame distance is counted as position-stable.
- **Hand visibility and activity:** detected hand count is reported only when the hand model ran. Per-hand centers are associated with MediaPipe's handedness category; a center change of at least 0.035 normalized frame distance marks an observable movement frame. No gesture labels or psychological meanings are assigned. Hands outside frame are not sent to legal scoring and do not trigger feedback.
- **Tracking coverage and duration:** coverage is valid inference frames with at least one visible face, pose or hand; duration is measured from successful inference timestamps and capped per gap so a paused tab does not fabricate long tracking time.
- **Smoothing:** live boolean indicators use a five-sample majority window. Session summaries use aggregate counters only.

A report appears only after at least 15 inference samples and five seconds of measured tracking. A measurement with no valid evidence remains “Not available”/“Insufficient evidence” instead of receiving a hardcoded value. Hand percentages use only frames where the hand model was available.

## Camera lifecycle and resource behavior

- Camera access is opt-in. `getUserMedia` requests video only, at an ideal 640×480 and capped ideal frame rate of 20; microphone state is untouched.
- The current camera start gate prevents duplicate stream starts. A second gate protects the inference section. JavaScript inference calls are synchronous, and there is one scheduled video-frame callback (with an animation-frame fallback).
- `requestVideoFrameCallback` is preferred, so the loop sleeps until video produces another frame. Only frames with ready dimensions, a changed timestamp and at least 200 ms since the previous sample are analyzed.
- All three models are loaded from same-origin files. Face and Pose are required; if the hand model fails, the user sees that Hand tracking is unavailable while Face/Pose continue.
- A temporary no-face/no-body/no-hand result does not stop the camera loop. A per-frame exception is reported to the console and shown as a retry state; successful later inference clears the transient message. A failed/ended camera track releases resources and invites the user to enable the camera again.
- Stop and unmount cancel the scheduled callback, remove the track-ended listener, stop all media tracks, detach the video, close the models and clear the canvas. Aggregate session counts are saved; image frames and coordinate arrays are not.

## Privacy

MediaPipe input frames are passed to the local browser task and are not sent to Courtly API routes by this component. Local storage contains only scalar counts, durations and availability-derived percentages; it excludes frame bytes, face templates and complete landmark histories. The section is separate from advocacy evaluation.

**SDK limitation:** MediaPipe's own documentation says Tasks APIs send usage/performance metrics to Google, even though task input is processed on device. The docs do not establish that this app can disable that SDK telemetry. No webcam footage or landmark coordinates are included in Courtly requests by this implementation, but this should not be described as “zero network telemetry.” See the [MediaPipe Tasks Vision privacy notice](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/web/vision/README.md#privacy-notice).

## Tests and verification

- Focused Node tests: **32 passed, 0 failed**. These include session restoration, exact XNNPACK filtering, camera start/inference gate behavior, valid-frame timing, cover-crop/mirror coordinate projection, visibility thresholds, unavailable/disabled measurements, temporary landmark-loss recovery, sample aggregation/privacy and hand-model hash verification.
- TypeScript `tsc --noEmit`: **passed**.
- Targeted ESLint for the changed vision component/helpers/tests and performance report: **0 errors**. It reports 12 existing unused-import/state warnings in `src/app/performance/page.tsx`; those warnings are outside the changed report lines.
- `git diff --check`: **passed**; Git emitted existing line-ending/global-ignore access warnings.
- Local HTTP smoke check: `/courtroom` returned HTTP 200, and `/mediapipe/models/hand_landmarker.task` returned HTTP 200 with 7,819,105 bytes.
- No production build was run. Browser UI interaction, webcam permissions, actual valid Face/Pose/Hand outputs from a physical camera, device frame timing and landmark recovery on a real device remain **unverified**. The CUA browser host was unavailable. HTTP 200 and unit tests are not proof of real webcam inference.

## Manual webcam checklist

1. From the merged checkout, start the API and frontend using the existing README commands and open a real courtroom session.
2. Expand “Camera & delivery”, enable the camera and grant the browser camera permission. Confirm the status changes from permission/model loading to observed landmark state.
3. Check face mesh, shoulder/elbow/wrist/hip skeleton and hand connections against the mirrored preview while moving the camera or resizing the window.
4. Move out of view, return, move each hand independently and cover/reveal the upper body. Confirm unavailable periods are labelled, the loop continues and detection resumes without disabling/re-enabling the camera.
5. While tracking remains active, present evidence, switch courtroom tabs, submit an argument, receive an AI response, advance a stage and use microphone controls. Check that the camera stream is not duplicated or stopped by those actions.
6. Disable and re-enable the camera. Separately test denied permission/no camera, then verify the courtroom remains usable and user-facing errors are clear.
7. Track for at least five seconds, stop the camera, and inspect the performance report. Confirm only neutral aggregate observations are shown and legal rubric scores are unchanged.
8. Inspect browser network/storage in developer tools: model/WASM loads are local same-origin, no video/frame uploads occur, and session storage contains scalar aggregate fields only. Account for MediaPipe SDK usage metrics described above.

## Files changed

- `src/components/courtroom/PresentationAnalysis.tsx` — local Face/Pose/Hand loading, full overlays, tracking controls/status, frame scheduling, recovery and aggregate summary display.
- `src/components/courtroom/presentation-analysis.mjs` and `.d.mts` — observable measurement, smoothing, session aggregate and summary types.
- `src/components/courtroom/presentation-camera.mjs` and `.d.mts` — frame eligibility, object-cover projection, visibility and availability helpers.
- `src/app/performance/page.tsx` — presentation-only aggregate metrics in the existing report section.
- `public/mediapipe/models/hand_landmarker.task` and `public/mediapipe/ATTRIBUTION.txt` — pinned local hand model and provenance.
- `src/components/courtroom/__tests__/presentation-analysis.test.mjs`
- `src/components/courtroom/__tests__/presentation-camera.test.mjs`
- `src/components/courtroom/__tests__/presentation-assets.test.mjs`

## Remaining limitations

- Real webcam inference and performance on the RTX 2050 laptop have not been measured. The target is approximately five samples per second; if the three local models take longer, the browser naturally processes fewer frames. There is no measured FPS/latency claim here.
- Inference calls currently run synchronously in the browser main thread. The lower sample rate, local lightweight Pose model, no-overlap scheduling and one-second UI updates limit work, but a slower laptop may still experience brief UI stalls. A worker-based pipeline would need real-device testing before adoption.
- The visible hand movement count is motion frequency, not semantic gesture classification.
- The report is browser-local and session-scoped. Clearing browser storage or using a different browser/device removes access to it; no server-synced report was added.
- The hand tracking model failure is isolated from face/pose tracking, but automatic model download/retry is not performed at runtime; the model ships locally with the app.

**Viva explanation:** “The browser asks for camera access only after the student enables it. MediaPipe reads each eligible frame locally and returns face, body and hand points. We draw those points over the mirrored preview using the same crop calculation as the video. We keep short smoothing state in memory and save only counters and time for a session. When landmarks disappear, the value becomes unavailable and inference keeps running. These observations are educational feedback and never change the legal argument score.”
