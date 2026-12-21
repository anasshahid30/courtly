# Courtly Continuous Microphone Recording and Speech Transcription Report

**Date:** 2026-12-20  
**Checkout:** `C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged`  
**Scope:** Continuous browser microphone capture and progressive transcription using the existing authenticated Faster-Whisper route. No evaluator, AI model, MediaPipe, database schema, or backend runtime code was changed.

## Changes

The previous microphone path had a 60-second browser timer, rejected recordings over 10 MB, and sent audio for transcription only after the recorder stopped. The existing backend independently enforces 60 seconds and 10 MB per request. Those guards remain unchanged.

The merged courtroom now:

- Records one audio-only microphone stream and splits it into independently assembled MediaRecorder segments at 30-second intervals. The same stream is reused across segments. Each HTTP upload remains under the existing 60-second backend duration and 10 MB byte limits.
- Requests cumulative audio snapshots every 10 seconds while a segment is being recorded, so the existing endpoint can return incremental recognition. The final segment snapshot is queued on stop. Transcription calls are serialized and pending cumulative snapshots for a segment are coalesced.
- Places recognized words in the existing editable submission field. The user must still explicitly submit. If the user edits the draft while recognition is in progress, later results are held in a separate “New recognized words” area and can be appended without replacing the user’s edit.
- Supports pause, resume, stop and cancel. Active recording time is capped at ten minutes; paused time does not count toward that cap. Segment size is also checked against 10 MB.
- Shows a real microphone input level from an `AudioContext` analyser connected to the same audio-only stream. It does not connect to audio output.
- Ignores the endpoint’s expected no-English-speech response for silence. Other request failures retain the queued audio blob in memory and offer a retry action. A later successful request clears the recoverable error.
- Invalidates outstanding responses on cancel/unmount and stops the microphone stream and analyser resources. The camera stays in the existing independent `PresentationAnalysis` component and is not used or stopped by microphone handling.

The existing authenticated endpoint continues to supply case-specific vocabulary as the Faster-Whisper initial prompt. The backend remains `base.en`, CPU INT8, with its existing decoding, validation, request authentication, temporary-file cleanup, and request limits.

## Regression checks

Added focused tests for 30-second segmentation / 10-second snapshot constants, chunk assembly, segment revision ordering and overlap handling, edited-draft protection, and treating no-speech differently from other failures. Updated the existing speech input test to assert that progressive recognition shares the editable draft and does not submit automatically.

- Frontend focused Node tests: **15 passed, 0 failed**.
- Backend `tests/test_voice_transcription.py`: **10 passed, 0 failed**. Tests ran against merged checkout source, using the pre-existing Python environment in the sibling checkout and an isolated temporary SQLite database. No package was installed and no application database was used.
- TypeScript `tsc --noEmit`: **passed**.
- Targeted ESLint for the changed page, speech helper, and tests: **0 errors, 0 warnings**.
- `git diff --check` on changed speech files: **passed** after removing local trailing whitespace.
- Production build: not run.

## Runtime verification and limitations

Real browser microphone capture and actual Faster-Whisper output were **not verified** in this environment. There was no microphone/browser interaction, and no genuine speech fixture was used. Passing helper and endpoint tests do not prove that a browser’s specific MediaRecorder output can be decoded during cumulative snapshots, nor do they measure transcription latency or demonstrate sustained multi-minute recording on a device.

The design relies on each browser’s MediaRecorder implementation emitting cumulative, decodable container data when `requestData()` is called. Browser/container behavior, segment boundaries, permission denial and recovery after a real device interruption need a manual check. A brief recorder restart occurs at each segment boundary; uninterrupted zero-gap capture is not claimed. Retryable audio is held in page memory and will not survive a reload or browser crash.

## Manual device check

1. Start an authenticated live courtroom session and grant microphone permission.
2. Speak for at least 30 seconds. Confirm the meter responds, the editable submission draft updates before stopping, and the recorder continues across a segment boundary.
3. Pause, wait, and resume. Confirm pause duration does not increase the active recording timer and transcription continues.
4. Edit the draft while another snapshot is in flight. Confirm the later recognition does not overwrite the edit and can be appended.
5. Stop and submit manually. Confirm the hearing receives the edited draft once.
6. Test silence, denied permission, a transcription request failure with Retry, Cancel during recording and Cancel during final processing.
7. Keep the webcam panel enabled throughout and verify its stream and landmark overlay continue independently.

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

Open `http://localhost:3000`. The API startup script uses an existing Python environment and does not install packages or create a replacement environment.
