# Courtly — Evaluator Recovery & Session-77 Root Cause (2026-12-25)

Written for: the project owner, to understand exactly what broke, what was fixed, and
how to restore the fine-tuned 7B when the network allows.

## 1. The reported bug (session 77: "evaluation not working")

Session 77's report showed **AI assessment unavailable, 0 of 8 criteria validated, no
overall score**, with `assessment_method = criterion_classification_7b`. The hearing's
13 saved turns (4 student, 6 judge, 3 opposing) were intact.

**This was not a pipeline bug.** The app was configured for `EVALUATOR_MODE=criterion_7b`,
pointing the evaluator at the Kaggle 7B endpoint. That endpoint was **dead**, so every
criterion correctly **failed closed** → `not_assessed`. The system behaved exactly as
designed: it did **not** fabricate scores and did **not** silently fall back to the 3B.

## 2. Root cause of the dead 7B endpoint

- The configured tunnel host (`…trycloudflare.com`) **no longer resolved in DNS**
  (`getaddrinfo failed`) — the Kaggle GPU kernel/tunnel was gone.
- Two full relaunch attempts tonight (via the browser, `serve-7b-adapter` notebook):
  - Attempt 1: kernel died ~18 min into the NF4 load.
  - Attempt 2: **Run all** restarted cleanly, load progressed healthily
    (1% → 96/339 → 220/339 → **302/339**, steady ~2.0–2.6 s/it) then the
    **kernel died again at 302/339 — ~50 seconds from completing the load.**
- Throughout, the page showed a live network warning: *"Could not connect to the
  reCAPTCHA service. Please check your internet connection."* The same connectivity
  instability is the most likely cause of both the dead tunnel and the repeated
  mid-load kernel reclaims (an interactive Kaggle session needs a persistent connection,
  and the 7B NF4 load takes ~18 min).

**Conclusion:** the live 7B on Kaggle is not reliably achievable on this network right
now. It is a genuine external/network blocker, not a code defect.

## 3. Fix applied — evaluator restored to the working local 3B

To make evaluation functional immediately (no network/GPU dependency), the evaluator was
**explicitly** repointed to the deployed fine-tuned local model. This is a transparent,
documented configuration change — **not** a silent substitution (provenance is recorded).

**File changed:** `backend/.env`
- `EVALUATOR_MODE`: `criterion_7b` → `legacy`
- `LLM_EVALUATOR_API_KEY` / `_PROVIDER` / `_BASE_URL` / `_MODEL`: **commented out**
  (they were pointing at the dead tunnel; the key was still the `YOUR_GENERATED_KEY`
  placeholder). With them cleared, the evaluator agent falls back to the shared local
  config.

**Resolved evaluator provenance now (verified via `describe_evaluator()`):**
```
evaluator_mode = legacy
provider       = ollama
model          = courtly-simulation-3b
base_url       = http://127.0.0.1:11434/v1
uses_separate  = False
```

**Live inference verified** — the local 3B answered an evaluation-style prompt with valid
structured output in 15.4 s:
```json
{"criterion":"evidence_handling","score":2,"rationale":"'Exhibit A' is identified as a document without citation or source, failing to establish its reliability as evidence."}
```
≈15 s/criterion → a full 8-criterion evaluation completes in ~2 min.

Backend was restarted (uvicorn, port 8001) to load the new config; `/health` → `{"status":"ok"}`.

## 4. Microphone-submission fix (earlier this session, verified)

`src/app/courtroom/page.tsx` — the highest-priority courtroom bug: a spoken argument's
recognized text appeared but could not be submitted.
- Added `finalizeInFlightRef` guard; rewrote `handleStudentSubmit` to **finalize the
  recording, then submit** (bounded ≤8 s wait so the full argument + delivery is captured,
  posting exactly once).
- Ungated the Submit button from the `listening` / `processing` states that were trapping it.
- `npx tsc --noEmit` → **0 errors from `src/`** (the only tsc noise is CMake
  `compiler_depend.ts` build artifacts under `data/conversion_recovery/.../llama.cpp/`,
  which are not project code — see §6).

## 5. How to re-enable the fine-tuned 7B (when the network is stable)

1. Start the Kaggle GPU session and run `serve-7b-adapter` (Run all). Wait for the load to
   finish and the tunnel cell to print `LLM_EVALUATOR_BASE_URL=https://<new>.trycloudflare.com/v1`.
2. From the repo:
   ```powershell
   scripts/configure-evaluator-endpoint.ps1 -Url "https://<new>.trycloudflare.com/v1" -Activate
   ```
   This restores the four `LLM_EVALUATOR_*` vars (**with the real API key**, not the
   placeholder), sets `EVALUATOR_MODE=criterion_7b`, restarts the stack, and runs
   `scripts/verify_evaluator_endpoint.py` — it only activates if the live probe passes.
3. A more reliable alternative to the fragile interactive load is a stable network or a
   paid/again-quota GPU session; the merged-Q4 GGUF path exists but scored 0.844 vs the
   NF4 adapter's 0.9375, so the NF4 adapter remains the selected evaluator.

## 6. Recovering session 77 & using the app now

- The stack is up: backend `:8001`, frontend `:3000`, Ollama `:11434`.
- A page reload during this session logged the browser out; the app is at the normal
  **Student Login** screen. (No credentials were entered and no auth was bypassed.)
- **To recover session 77:** log in, open its performance report, and click
  **"Retry unavailable criteria"** — it re-evaluates the *saved* transcript against the
  now-working local 3B and fills in the real scores (no need to repeat the hearing).
  New hearings will evaluate normally.

### Housekeeping note
`data/conversion_recovery/` and `llama.cpp/` (untracked model-conversion artifacts)
contain CMake-generated `*.ts` files that pollute `tsc` / would break `next build`. They
should be added to `.gitignore` / `tsconfig` `exclude`. They are not application code.

## 7. Honest status

| Item | Status |
|---|---|
| Root cause of session 77 0/8 | ✅ Identified: dead 7B endpoint, fail-closed working as designed |
| 7B live on Kaggle | ⛔ Blocked — kernel dies mid-load, network instability (external) |
| Evaluation functional again | ✅ Local fine-tuned 3B (legacy), verified by live inference |
| Mic submission (#1) | ✅ Fixed, typechecks clean |
| Session 77 report recovered | ⏳ One click after login ("Retry unavailable criteria") |
| Courtroom UI polish #2–#6 | ◻ Not done this session |

No training, no local 7B inference, no paid services, no Git push, no fabricated results.
