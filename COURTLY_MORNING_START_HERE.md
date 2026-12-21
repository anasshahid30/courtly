# Courtly — Morning Start Here

**Use the `courtly-main-merged` folder.** The startup check expects the merged backend, its `.venv`, Ollama, and `qwen2.5:3b`.

## Start

Open PowerShell and run:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\start_courtly_presentation.ps1"
```

`-ExecutionPolicy Bypass` applies to this new PowerShell process only. The launcher checks Node/npm, backend packages, Ollama, the configured model, and occupied ports. It uses the already-built production frontend when available; otherwise it builds into `.next-courtly-presentation`. It starts the backend without reload and the production frontend.

Open:

- Courtly: <http://127.0.0.1:3000>
- Backend health: <http://127.0.0.1:8001/api/v1/health>
- API documentation: <http://127.0.0.1:8001/docs>

Stop only the services started by this launcher:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\stop_courtly_presentation.ps1"
```

The launcher records process IDs, executable paths, start times, and ports in `%TEMP%\Courtly\presentation\owned-processes.json`; it checks the listening port before stopping a server. Logs are in `%TEMP%\Courtly\presentation\logs`. If a port was already in use, the launcher leaves its owner alone; inspect it before deciding what to do.

## Models and safe verification

```powershell
ollama list
ollama ps
```

For this presentation all roles use **`qwen2.5:3b`**. The 7B candidate is installed but failed to complete the evaluator benchmark within the laptop memory safety limit; do not load it for the demo. The earlier benchmark saw available RAM fall to 367 MiB. No model is downloaded by the launcher.

## Account and administrator access

Use a registered presentation account. If the account already has the administrator role, choose **Admin Login** and use that account's own credentials. Courtly has no hardcoded production administrator credentials.

If an administrator account is genuinely needed, create a separate presentation account first. From `backend`, replace both sample email occurrences below with that exact approved account email:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\.venv\Scripts\python.exe -m app.manage make-admin "approved-presentation-email@example.edu" --confirm "MAKE ADMIN approved-presentation-email@example.edu"
```

This changes the selected account's role in the active configured database. Do not use an existing student's email. If unsure which database the backend uses, stop and check `backend/.env` locally; do not paste secrets into the presentation. Demo Pro access can be assigned by an administrator; there is no payment processor configured.

## Microphone, camera, and AI voice

After creating a new account, the onboarding dialog opens. On step 3:

1. Select the intended microphone if the browser offers a device list.
2. Record the displayed test sentence and check that the input meter moves.
3. Play back the recording. If signed in, try the short Faster-Whisper verification.
4. The optional camera preview requests video only. Stop it when finished.
5. Use the AI voice test and listen for actual sound from the laptop.

The Courtroom microphone can record and edit speech before explicit submission. If recording, recognition, or permissions fail, use typed submissions. Camera analysis is optional; a hearing can continue with the camera off. Browser speech playback depends on an available voice and the laptop's audio output. An overnight synthetic non-speech WAV test confirmed the local Faster-Whisper model loads and rejects silence/no-speech correctly; it did **not** verify English recognition accuracy. The browser camera, real microphone, real landmark overlays, and audible speech still need an attended morning check.

Password recovery is not configured in this build. The login dialog now reports that limitation instead of claiming a reset email was sent.

In a hearing, the **Camera & delivery** panel appears on the right. Turn the camera on only after the presenter grants permission. Confirm a fresh tracking status and visible landmarks; a camera stream by itself is not proof that inference succeeded. No frames are uploaded by the presentation analysis component. In **Profile and settings**, the AI speech playback preference can be turned on or off.

## Launch a hearing

The **Forgot password** link is informational only in this build: no password-recovery endpoint is configured. It reports that limitation instead of claiming an email was sent.

1. Sign in and open **Dashboard**.
2. Start a case. For the prepared demo choose **Nova Systems v. Solis Logistics**.
3. Select the claimant or defendant side and start the hearing.
4. Use typed or edited speech. Present an exhibit before relying on it; presentation does not mean the Judge admitted it.
5. Complete the hearing when ready. Read the assessment coverage. If criteria are unavailable, explain that the report is partial and show the unavailable criteria as unavailable.

## Ten to fifteen minute check

- [ ] `ollama list` shows `qwen2.5:3b`; `ollama ps` does not show 7B.
- [ ] Run the startup command and wait for the launcher's two ready URLs.
- [ ] Open the site and sign in; confirm the dashboard appears.
- [ ] Test typed submission first, then one short microphone recording and playback.
- [ ] If available, verify one short transcription; type instead if it is delayed or wrong.
- [ ] Enable the AI voice test and confirm it is audible.
- [ ] Request camera access, check the live preview and real landmark status, then turn the camera off if it is distracting.
- [ ] Launch the Nova case, confirm the right student side, and check the three exhibit names.
- [ ] Complete only if time permits; explain partial assessment coverage without implying a full score.
- [ ] If demonstrating admin, use only a preapproved administrator account and avoid changing another student's records.
- [ ] At the end, stop with the paired shutdown command.

## Known presentation limits

- The last genuine full hearing used the 3B model and produced a **6/8 partial evaluation**. It is not a complete eight-criterion score. An early hearing produced 2/8 provisional coverage.
- No attended browser console/network review, physical microphone/camera check, real webcam landmark inference, verified English speech transcript, or audible TTS check was possible overnight.
- The local RAG index contains 12 synthetic teaching notes and one international comparative article with noncommercial restrictions. It does not establish verified Pakistani primary-law coverage; do not present it as legal advice.
- If the AI is slow, use typed input, shorten the demonstration, or show a saved synthetic report while saying which parts were actually evaluated.

