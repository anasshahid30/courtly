# Courtly — Fine-Tuned Model Deployment & Integration Report

_Date: 2026-12-24 (updated 2026-12-25) · Branch: `courtly-final-presentation` · Nothing committed or pushed (awaiting approval)._

This report records **what was actually deployed and verified live**, the one real defect found and fixed,
exact files changed, test results, the 7B status, and the genuine remaining blockers. It is not a readiness audit.

---

## 1. Deployment decision (confirmed with the user)

| Model | Role | Where it runs | Status |
|-------|------|---------------|--------|
| **Qwen2.5-3B** fine-tuned (`courtly-simulation-3b`) | Judge, Opposing Counsel, Witness, AI Client | **Local Ollama** (fits RTX 2050 4 GB on-GPU) | ✅ **Deployed & live-integrated** |
| **Qwen2.5-7B** fine-tuned (`courtly-evaluator-7b`) | Legal evaluator only | **Kaggle GPU** via `LLM_EVALUATOR_*` endpoint — served as **NF4 base + fp16 LoRA adapter** (not merged GGUF) | ✅ **GPU acceptance PASSED 0.9375** (see §6); live wiring needs a user-launched tunnel |

Rationale: 11.7 GB RAM + 4 GB VRAM. The 3B Q4 (~2 GB) runs fully on-GPU. The 7B Q4 (4.68 GB) exceeds VRAM and the
laptop download never completes on the available connection, so per the user's Kaggle preference the 7B serves from Kaggle.

---

## 2. 3B simulation — deployed and verified live

**Identity (cryptographic).** Ollama model `courtly-simulation-3b:latest` loads model-layer
`sha256:30ade225f15a6f2e38bc29f318123aca8c21d4abc1f2e21cd561bb79a132bf94` — **identical to the verified merged
GGUF**. Base `qwen2.5:3b` uses a different layer (`sha256:5ee4f07c…`). This proves inference uses the fine-tuned
weights, not the base. Base model retained for rollback.

**Provenance (from Kaggle manifest, fail-closed verified locally).** merged Q4_K_M size `1,929,911,040` bytes,
sha256 `30ade225…` (== manifest); source adapter `fb24aeb8…`; base revision `aa8e7253…` (**disclosed as inferred**,
not conclusively logged at train time); llama.cpp converter commit `1d113fe…`.

**Four-role acceptance vs base** (identical params seed 0 / temp 0.2 / top_p 0.9): all four roles in-character and
substantially divergent from base (divergence 0.49–0.98); no role impersonation. Fine-tuned model is consistently
tighter and more on-role.

**Full six-stage hearing, live on :8001 (disposable account, isolated data):** stages 0→5 all advanced; 17 AI calls
succeeded, every role response `generation_source: llm`; warm latency mean **4.6 s**, max 11.7 s (on-GPU ~37 tok/s).
- Judge admitted exhibits and stayed grounded; Opposing Counsel argued only the defence side and rejected RAG misuse;
  Witness stayed within personal knowledge; AI Client gave a coherent lay narrative.
- **Integrity guards fired correctly:** an over-reaching cross-exam witness answer was refused (HTTP 502, not saved)
  — defensive behaviour, not a crash; the same guard applies to the base model.
- **Final evaluation completed:** `overall_score 80.0`, `provisional: true`, `EARLY_COMPLETED`,
  `assessment_method: legacy` (hybrid evaluator on the 3B — the 7B is correctly **not** active). **Honest partial
  assessment:** 2 of 8 criteria validated, "no pass or progression awarded." Scores stay provisional/separate from
  official progression, as required.

---

## 3. Defect found and fixed

**Stage-1+ Judge returned HTTP 503 "Judicial AI service temporarily unavailable."**
- Root cause (surfaced in-process past the broad `except`): Ollama defaulted the fine-tuned model to a **4096-token
  context**; the mid-hearing judge prompt (transcript + RAG + JSON schema) was **4139 tokens**, overflowing it.
- Fix: `PARAMETER num_ctx 16384` on the fine-tuned model (covers full six-stage hearings; ~0.6 GB KV cache fits the
  4 GB card). Re-verified: the previously-failing stage-1 judge call now returns 200 with a valid structured ruling.
  Model recreated from the **same** verified GGUF layer (`sha256:30ade225…`) — identity preserved.

---

## 4. Exact files changed (uncommitted)

| File | Change |
|------|--------|
| `backend/.env` | `LLM_MODEL=qwen2.5:3b` → `courtly-simulation-3b` (activate fine-tuned 3B; rollback = revert this line) |
| `backend/scripts/check_courtly_dev_config.py` | Preflight now allows `{qwen2.5:3b, courtly-simulation-3b}` and tolerates Ollama's `:latest` tag (was hardcoded to base only) |
| `scripts/start_courtly_presentation.ps1` | Preflight failure message made model-agnostic |
| `deploy/ollama/courtly-simulation-3b.q4.Modelfile` | Added `PARAMETER num_ctx 16384` (+ explanatory comment) |
| `kaggle/acceptance/`, `kaggle/serving/` (new) | 7B merged acceptance + serving notebooks (see §6) |

No application logic, database, security, or dependency changes.

---

## 5. Verification results

- **Backend test suite: 809 passed, 1 skipped** — no regression from the above changes.
- **Multimodal (code + unit tests):** Faster-Whisper 1.2.1 installed and `base.en` model present; delivery-analysis +
  audio-recording tests 14/14; MediaPipe-logging tests 4/4. The evaluation report keeps **legal marks (8 criteria)
  separate from delivery/presentation observations** (`performance/page.tsx` renders them in distinct sections);
  delivery eligibility-gating excludes hidden-tab / AI-speech / paused intervals and withholds pace when evidence is
  insufficient (no unfair penalty for missing sensors).
- **Security:** the evaluator **credential-isolation guard is already implemented** — a separate `LLM_EVALUATOR_*`
  endpoint without its own API key is **refused** rather than inheriting the shared key
  (`backend/app/core/llm/factory.py`). No security regression.

---

## 6. 7B evaluator — status and exact next steps

**Outcome:** GPU acceptance **PASSED** via the NF4-adapter path at **0.9375** (§6b). The merged-Q4 GGUF path was
measured (0.84375) and **superseded** (§6a). Live wiring needs one user action (§6c).

**Provenance verified** (from the Kaggle `convert-7b-to-gguf` manifest): base/training revision `a09a3545…`
(**verified** via runtime.json), adapter `8ba1919a…`, llama.cpp `1d113fe…`, merged Q4 size `4,683,080,224` /
sha256 `1b218667…`. On Kaggle the merged GGUF was mounted and its size + sha256 **matched exactly**. The served
NF4 path uses the **same adapter** (sha256 `8ba1919a…`, byte-verified from dataset `hajrashahbaz/courtly-eval-7b-adapter`)
on **base `Qwen/Qwen2.5-7B-Instruct @ a09a3545`**, so provenance is identical to the merged artifact.

### 6a. Merged-Q4 GGUF acceptance — measured, then SUPERSEDED (84.4%)

The merged-model acceptance kernel (`kaggle/acceptance/`, `accept-7b-merged`) loads the merged GGUF from the
conversion kernel output (fail-closed sha256) and runs the full held-out contract via `llama-server`. It completed
and the merged-Q4 numbers are **honestly measured**: accuracy **0.84375**, macro-F1 **0.8506**, schema 1.0,
exact-grounded 0.4375, abstention 0.75, repeat-agreement 1.0 (identical across a CPU run and a prebuilt-CUDA run —
the score is deterministic/greedy, so device does not change it).

GPU execution for this GGUF path could **not** be achieved on Kaggle: (v3) `cmake -DGGML_CUDA=ON` fails at the
CMake *generate* step under Kaggle's CUDA-13 toolkit; (v6) a prebuilt `b13709-cuda12.8` `llama-server` ran but
offloaded **0 layers** (bundled `cudart` libs were not on `LD_LIBRARY_PATH`), i.e. CPU-only (31.5 s/gen, 0 VRAM).
The acceptance kernel is **fail-closed** (`assert device=="cuda"` *after* saving metrics), so a CPU run is correctly
**not** accepted. This path is **not pursued further** — it is superseded by §6b.

**Why merged-Q4 loses ~9 pts vs the adapter.** In NF4 inference only the *base* is 4-bit while the learned LoRA
deltas stay fp16; merging folds the deltas into the base and then Q4_K_M quantizes **everything, including the
fine-tuning signal**, to 4-bit. Same prompts/contract/greedy decode, so the 0.9375→0.84375 gap is genuine
quantization loss of the trained signal, not a measurement artifact.

### 6b. NF4-adapter acceptance on Kaggle GPU — PASSED, reproduces the reference exactly

Because the 7B runs **only on Kaggle GPU** (T4 15 GB — trivially fits 7B-NF4 ~2.7 GB + fp16 adapter), the GGUF/Q4
path (which existed only to fit local 4 GB VRAM) is unnecessary. Serving the fine-tuned model as **base
Qwen2.5-7B-Instruct 4-bit NF4 + the fp16 LoRA adapter** — the exact recipe that produced the reference numbers —
preserves full quality and avoids GGUF repackaging.

Acceptance kernel `kaggle/acceptance_nf4/` (`accept-7b-nf4`, v3 COMPLETE): fail-closed adapter sha256
(`8ba1919a…`), base `Qwen/Qwen2.5-7B-Instruct @ a09a3545` (verified revision), `BitsAndBytesConfig nf4 +
double_quant`, `PeftModel`, greedy in-process generation on GPU, full 32-unique + 8-repeat contract,
**GPU-required** (`assert device=="cuda"` + nonzero VRAM).

| Model (same 32-unique contract, greedy) | Accuracy | Macro-F1 | Grounding | Abstention | Repeat | Device | Latency |
|---|---|---|---|---|---|---|---|
| Base 7B (NF4) | 0.78125 | 0.7920 | 0.25 | — | — | — | — |
| Fine-tuned adapter — reference (pilot) | 0.9375 | 0.93738 | 0.46875 | — | — | — | — |
| **Fine-tuned adapter — GPU acceptance (this run)** | **0.9375** | **0.93738** | **0.46875** | **1.0** | **1.0** | **cuda (2671 MiB)** | **5.8 s** |
| Merged Q4_K_M (superseded) | 0.84375 | 0.8506 | 0.4375 | 0.75 | 1.0 | cpu-only | 31.5 s |

The GPU acceptance is **bit-for-bit identical** to the pilot reference (macro-F1 to 17 digits), with
schema_compliance / contract_compliance / submitted_reference_validity / abstention / repeat-agreement all **1.0**.
This settles both open requirements: **genuine GPU execution** and **quality preserved at 0.9375** (do not confuse
with the merged-Q4 0.84375). Per-class F1: demonstrated_correctly 0.933, partially 0.875, incorrectly 0.941,
not_observed 1.0.

### 6c. Live serving + backend integration — exact steps (needs one user action)

A Kaggle **batch** kernel only exposes its output/logs after it finishes, and the `trycloudflare` URL is
per-session, so the live tunnel cannot be obtained head-less. **You launch the serving kernel in the Kaggle browser
and read the URL** — the only remaining participation point.

1. **Serve:** push `kaggle/serving_adapter/` (`serve-7b-adapter`) and open it in the Kaggle browser (GPU + Internet
   ON). It loads the NF4 base + adapter (fail-closed sha256, GPU-asserted), starts an OpenAI-compatible endpoint with
   a required API key, and opens a cloudflared tunnel. The notebook prints `LLM_EVALUATOR_BASE_URL=<url>/v1` and a
   **masked** key confirmation; the full key is written only to the downloadable output file `evaluator_endpoint.json`
   (never printed). Give me the URL + token (or paste them into `backend/.env`).
2. **Wire** `backend/.env`: `LLM_EVALUATOR_PROVIDER=openai_compatible`, `LLM_EVALUATOR_BASE_URL=<url>/v1`,
   `LLM_EVALUATOR_API_KEY=<token>`, `LLM_EVALUATOR_MODEL=courtly-evaluator-7b`. The credential-isolation guard
   (`factory.py`) refuses a separate evaluator endpoint without its own key, so the shared Ollama key cannot leak.
3. **Verify live** (before flipping the mode): endpoint auth (401 on bad key), model identity via `/v1/models`,
   GPU execution + latency, timeout/retry behaviour. Then set `EVALUATOR_MODE=criterion_7b` and restart the backend.
4. **Full hearing through the 7B:** run a complete six-stage hearing with enough student participation to exercise
   all eight criteria; confirm the final evaluation rows carry `assessment_method: criterion_classification_7b`,
   persist to the DB, and render on `performance/page.tsx` with legal marks kept separate from delivery feedback.
   The provisional category→score anchors in `criterion_evaluation.py` remain **provisional** until calibrated on
   real graded hearings; keep scores separate from official progression/certificates until then.

---

## 7. Attended testing you must perform (hardware / live)

The code paths are verified, but these require a human with a camera/mic and cannot be auto-tested:
- Live webcam capture and real-face/pose/hand MediaPipe tracking.
- Live microphone recording → Faster-Whisper transcription of real speech.
- Browser tab-switch recovery and camera/microphone resource cleanup.
- Keep legal scoring independent from delivery feedback (verified in report structure; confirm visually).

---

## 8. Rollback

- 3B: set `backend/.env` `LLM_MODEL=qwen2.5:3b` and restart — base model is still installed in Ollama.
- 7B: leave `EVALUATOR_MODE=legacy` and `LLM_EVALUATOR_*` unset — the 3B hybrid evaluator continues serving legal
  evaluation. No external endpoint is contacted.
