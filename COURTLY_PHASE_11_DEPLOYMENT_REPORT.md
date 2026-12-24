# Courtly — Phase 11: Actual Fine-Tuned Model Deployment

**Date:** 2026-12-24
**Branch:** `courtly-final-presentation`
**Phase 10 commit (approved, committed this phase):** `52c767849ab1a6e3b46da7ed1b7ee69f0f20dbdb`
**Preserved checkpoints:** `f5cc5e5` → `0e7ed02` → `52c7678` (all intact). **Not pushed.**

Legend: **[DONE]** completed & verified · **[LIVE]** executed against a real service ·
**[ARTIFACT]** deployment-ready file produced · **[ASYNC]** real job kicked off, completes
out-of-session · **[BLOCKED]** cannot complete here; exact steps given. No fabricated results.

---

## Task 1 — Both trained adapters verified [DONE]

Verified by SHA-256 and config/geometry; **not** re-trained or re-recovered.

| Model | Role | Adapter file | SHA-256 | Base (from config) | Geometry |
|---|---|---|---|---|---|
| **3B** | courtroom simulation | `Downloads/adapter_model.safetensors` (+2 identical copies) | `fb24aeb8…0806a517` | `Qwen/Qwen2.5-3B-Instruct` | r16/α32, 7 targets |
| **7B** | legal evaluator | `data/training/courtly_7b_verified/extracted/adapter/adapter_model.safetensors` | `8ba1919a…26abd2b3` | `Qwen/Qwen2.5-7B-Instruct` | hidden 3584, 28 layers, r16/α32 |

The other two Downloads copies (`44776c7e…`, `7441da89…`) are the phase2c **partial** and
**experimental** 3B adapters — **not** the final; excluded. Confirmed Phase 10 finding: the
running stack uses **base** `qwen2.5:3b` (not this adapter) — deploying it is Task 3.

## Task 2 — Kaggle conversion [ARTIFACT + ASYNC]

Two executable notebooks + kernel metadata produced in [`kaggle/conversion/`](kaggle/conversion/):

- `convert_3b_to_gguf.ipynb` → `courtly-simulation-3b`
- `convert_7b_to_gguf.ipynb` → `courtly-evaluator-7b`
- `convert_3b.kernel-metadata.json`, `convert_7b.kernel-metadata.json` (GPU + internet on, private)

Each notebook: loads the exact base revision; loads the adapter from an attached dataset;
**verifies compatibility** (asserts `base_model_name_or_path` and layer count before converting);
builds llama.cpp; **investigated and preferred the direct LoRA→GGUF path**
(`convert_lora_to_gguf.py`) which **avoids the 15 GB base download and any merge** and reuses
the base GGUF already in Ollama; offers the merge→`convert_hf_to_gguf`→`llama-quantize Q4_K_M`
path behind `RUN_MERGE=True`; preserves tokenizer/chat template (via the base); benchmarks the
fine-tuned adapter on fixed prompts (to compare against the GGUF after deploy); writes SHA-256 +
`*-manifest.json` for every artifact.

**Execution via authenticated Kaggle CLI** (`hajrashahbaz`) — [LIVE]:
- Adapter datasets uploaded (private): `hajrashahbaz/courtly-eval-7b-adapter` (154 MB) and
  `hajrashahbaz/courtly-sim-3b-adapter` (114 MB) — both created successfully.
- Conversion kernels pushed with GPU + internet and **confirmed RUNNING** on Kaggle at check time:
  - 7B: `hajrashahbaz/convert-7b-to-gguf` — https://www.kaggle.com/code/hajrashahbaz/convert-7b-to-gguf
  - 3B: `hajrashahbaz/convert-3b-to-gguf` — https://www.kaggle.com/code/hajrashahbaz/convert-3b-to-gguf
  - (The kernel slug resolved from the notebook title, not the metadata id; the committed
    `*.kernel-metadata.json` ids were corrected to the real slugs. Check status with
    `kaggle kernels status hajrashahbaz/convert-7b-to-gguf`.)

The heavy GPU conversion runs **on Kaggle, out-of-session**; GGUF artifacts are downloaded from
each kernel's Output tab once the runs finish. No 15 GB download or toolchain was installed on the
laptop (honoured). **These runs were not complete at end of session — the produced GGUF has not
yet been verified**; the deploy/acceptance steps below follow once they finish.

## Task 3 — Deployment [ARTIFACT; local activation BLOCKED on GGUF]

Deployment artifacts produced in [`deploy/ollama/`](deploy/ollama/):

- `courtly-evaluator-7b.Modelfile` — `FROM qwen2.5:7b` + `ADAPTER …-lora-f16.gguf`
- `courtly-simulation-3b.Modelfile` — `FROM qwen2.5:3b` + `ADAPTER …-lora-f16.gguf`
- `README_DEPLOY.md` — exact `ollama create` for both identities, verify-not-base step,
  `.env` wiring (evaluator-only 7B via `LLM_EVALUATOR_*`; simulation via `LLM_MODEL`),
  a 4 GB-VRAM resident-model note, and a non-destructive **rollback**.

**Distinct identities** `courtly-simulation-3b` / `courtly-evaluator-7b` are defined; the base
`qwen2.5:3b` / `qwen2.5:7b` are **kept for rollback**. Local `ollama create` + activation is
**[BLOCKED]** until the Kaggle GGUF is downloaded (async). **No base model is substituted and
claimed as fine-tuned** — the README requires confirming adapter-derived identity before trust.

## Task 4 — Acceptance

- **Oversized-transcript limitation fixed [DONE].** Replaced the Phase 10 refuse-all with
  **deterministic bounded selection + explicit omission flags**: a long hearing keeps as many
  references as fit the budget (student turns first) and records every set-aside identifier
  (`evidence_bounded`, `omitted_refs`, and an explanation note) — never silent, never refusing a
  normal hearing. Only a single submission larger than the whole budget fails closed. 4 tests
  cover bounded/normal/degenerate paths (29 integration tests pass).
- **Acceptance harness [ARTIFACT]:** [`backend/scripts/accept_evaluator.py`](backend/scripts/accept_evaluator.py)
  runs the evaluator over a full transcript against the deployed model, reporting per-criterion
  classification, score anchor, bounded flag, served-model identity, latency, and the provisional
  weighted overall.
- **Fine-tuned 3B vs base across the four roles, and 7B over full transcripts [BLOCKED]:** both
  require the deployed GGUF; run `accept_evaluator.py` and the agent suites after deployment.
- **Provisional scoring stays out of official progression/certificates** — `EVALUATOR_MODE`
  default remains `legacy`; harness prints a "not for official marking until calibrated" notice.

## Task 5 — Final multimodal rehearsal & attended instructions

Full hearings with the deployed models are **[BLOCKED]** until deployment. Exact **attended**
instructions (to run on the user's machine with camera/mic and a browser):

1. **Deploy** per `deploy/ollama/README_DEPLOY.md`; set the `.env` wiring; restart the stack.
2. **Full hearing:** register a disposable account → client consultation → pick role/case →
   run all six stages (submissions, objections, witness examination, rebuttals) → early + final
   evaluation. Confirm the final report shows all eight legal criteria **and** the separate
   delivery section.
3. **Webcam/MediaPipe:** allow camera; confirm the report's Visual analysis shows face/upper-body
   visibility, head orientation, framing, posture, hand movement (or "Insufficient observations").
4. **Microphone/Whisper:** allow mic; speak a submission; confirm Vocal analysis shows pace,
   pauses, fillers, fluency. Then **deny** mic and confirm metrics read "Insufficient
   observations" (no penalty).
5. **Security browser demos** (from `COURTLY_SECURITY_TEST_RESULTS.md` §3): submit
   `<script>alert('XSS')</script>` in a text field → renders inert; open a protected route logged
   out → redirect to login.
6. **Confirm 7B provenance:** the evaluation report/provenance names `courtly-evaluator-7b`.

**DB permission hardening — inspected safely [DONE], not applied.** `-WhatIf` on the live
`courtly_demo.db` shows it would: disable inheritance; remove `Authenticated Users` + `BUILTIN\Users`;
grant `Hajra Shahbaz:(M)`, `SYSTEM:(F)`, `Administrators:(F)`. **Honest gaps:** (a) the current ACL's
broad principals are actually `CodexSandboxUsers` + two SIDs — **not** in the default removal list, so
full least-privilege needs `-ExtraPrincipalsToRemove "LAPTOP-MB70CIGI\CodexSandboxUsers",<SID>,<SID>`;
(b) must be run **while the backend is stopped** (SQLite holds the file open); (c) grant `-AppIdentity`
to the account the service actually runs as. **Rollback:** `icacls courtly_demo.db /reset` (restores
inherited ACLs) then confirm with `icacls courtly_demo.db`. Not applied this session — approval-gated,
and the backend is running.

---

## Verification (this phase)

| Check | Result |
|---|---|
| Criterion-7B integration tests (incl. bounded-selection rework) | **29 passed** |
| Full backend suite | **809 passed, 1 skipped** (807 + 2 new; zero regressions) |
| Full frontend suite | **147 passed** (Phase 10; no frontend change) |
| Kaggle conversion kernels | **both RUNNING** on GPU at check time (7B + 3B) |
| Live Ollama contract path (base 7b, Phase 10) | 8/8 contract, provenance ✅, ~17 s/item |
| Kaggle CLI | authenticated (`hajrashahbaz`); `kernels list --mine` works |
| Default evaluator mode | **`legacy`** (inert) |

## Files changed this phase

| File | Change |
|---|---|
| `backend/app/core/criterion_evaluation.py` | bounded evidence selection + explicit omission (replaces refuse-all); degenerate-only fail-closed |
| `backend/tests/test_criterion_evaluation.py` | bounded/normal/degenerate tests (29 total) |
| `backend/scripts/accept_evaluator.py` | **new** — full-transcript acceptance harness |
| `kaggle/conversion/*.ipynb`, `*.kernel-metadata.json` | **new** — two executable conversion notebooks + metadata |
| `deploy/ollama/*.Modelfile`, `README_DEPLOY.md` | **new** — Ollama identities, wiring, rollback |
| `COURTLY_PHASE_11_DEPLOYMENT_REPORT.md` | this report |

All uncommitted. Nothing pushed. No app behaviour/DB/security/frontend change; `EVALUATOR_MODE` still `legacy`.

## Remaining blockers & exact next steps
1. Let the Kaggle conversion kernels finish; download `*-lora-f16.gguf` + `*.sha256` + manifest.
2. `ollama create courtly-evaluator-7b` / `courtly-simulation-3b` (per README); verify adapter-derived identity.
3. Run `accept_evaluator.py` over full transcripts (accuracy/grounding/abstention/consistency/latency); compare fine-tuned 3B vs base across the four roles.
4. Calibrate the 90/55/15 anchors against human-reviewed hearings before any official marking.
5. Attended multimodal + browser-security rehearsal (instructions above).
6. Apply DB hardening at deploy (backend stopped, correct principals/identity).
