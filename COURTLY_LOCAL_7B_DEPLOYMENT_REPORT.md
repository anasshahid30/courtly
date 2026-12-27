# Courtly — Local 7B Evaluator Deployment Report (in progress)

**Date:** 2026-12-26 · **Branch:** `courtly-final-presentation`
**Objective:** Run the fine-tuned Qwen2.5-7B evaluator permanently **on the laptop**, preserving
the accepted NF4 + LoRA quality (93.75%), eliminating the temporary Kaggle tunnel dependency.

> **Status: STAGED — one external step pending.** All code, environment, integrity gating, and
> wiring are built and verified. The only missing piece is the **pre-quantized NF4 base checkpoint
> (~4.5 GB)**, which must be produced once on a Kaggle GPU (the exact-fidelity path you chose) and
> downloaded. No fabricated results appear below; local benchmark numbers are intentionally left
> blank until measured on the real local model.

## 1. Hardware feasibility (measured, this machine)

| Resource | Measured | Implication |
|---|---|---|
| RAM | 11.71 GB total, **1.78 GB free** at check | On-the-fly NF4 quant from the 15 GB fp16 base **will OOM** → must load a **pre-quantized** NF4 checkpoint |
| VRAM | RTX 2050 **4 GB** (3962 MiB free when 3B unloaded) | NF4 7B measured ~2.5 GB resident on Kaggle → **fits on-GPU** with the 3B unloaded during evaluation |
| CPU | i5-12450HX (8C/12T) | adequate |
| Disk C: | 66.9 GB free | adequate for the ~4.5 GB checkpoint |
| Pagefile | 18 GB allocated | present |

**Verdict:** feasible **only** via a pre-quantized NF4 checkpoint loaded directly to the GPU, with
**sequential 3B/7B scheduling** (the 7B lazy-loads for evaluation and unloads when idle so the 3B
keeps the GPU during hearings). On-the-fly quantization is not feasible on 12 GB RAM.

## 2. Recovered & verified artifacts

- **Trained LoRA adapter — already local & integrity-verified.**
  `data/training/courtly_7b_verified/extracted/adapter/adapter_model.safetensors`
  sha256 `8ba1919a…abd2b3` (**matches** the manifest and the Dec-25 live gate). Copied to the
  persistent external store `~/courtly-local-eval/models/adapter` (re-verified: MATCH).
  base `Qwen/Qwen2.5-7B-Instruct`, r=16, α=32, 7 target modules.
- **Accepted benchmark (from the real artifacts):** NF4+LoRA **0.9375** acc / macro-F1 **0.9374** /
  schema **1.0** / exact-grounded 0.46875 (vs base NF4 0.78125). Held-out **n=32**.
- **Accepted stack / config:** base rev `a09a3545…`, NF4 (nf4 + double-quant + fp16 compute),
  greedy decode, `max_new_tokens=256`. torch 2.11/transformers 4.48.3/peft 0.14.0/bnb 0.51.0.
- **Held-out set + exact evaluator contract + scoring** recovered from `accept_7b_nf4.ipynb`
  (32 records embedded) → reproducible **locally**, so Kaggle is needed only to mint the base.

## 3. Runtime architecture (built)

```
Hearing  (Judge/Counsel/Witness/Client)  ->  courtly-simulation-3b   (Ollama, local, GPU)
Evaluation (8 advocacy criteria)         ->  courtly-evaluator-7b    (local loopback service)
                                              NF4 base + fp16 LoRA, greedy, schema-constrained
```

- **Local service:** `backend/local_evaluator/serve_local_7b.py` — FastAPI on **127.0.0.1:8100**,
  bearer auth (local-only key), `/health`, `/v1/models`, `/v1/chat/completions`. Lazy-loads the
  model on first request, **unloads after idle** (frees VRAM for the 3B), asks Ollama to release
  the 3B before loading. Schema-constrained decoding via `lm-format-enforcer` with a **503 fail-safe**
  (never silent unconstrained drift). OpenAI-compatible → matches the existing `LLM_EVALUATOR_*` path.
- **Backend isolation preserved:** `factory.py` resolves `agent="evaluator"` to `LLM_EVALUATOR_*`
  and refuses to run without its own key — **no silent 3B fallback** for official marks.
- **Separate env:** `~/courtly-local-eval/.venv` (Python 3.12) with torch-CUDA + transformers 4.48.3
  + peft 0.14.0 + bitsandbytes 0.51.0 + accelerate 1.3.0 + fastapi/uvicorn/lm-format-enforcer. The
  Courtly backend venv is untouched.

## 4. Security

- Loopback-only bind (127.0.0.1); never exposed publicly; no tunnel.
- Local API key generated with a CSPRNG, stored outside the repo (`~/courtly-local-eval/evaluator_api_key.txt`),
  never printed, never committed. Independent of the Kaggle Secret (that blocker is gone locally).
- Adapter SHA-256 fail-closed gate on both the server and the acceptance harness.

## 5. One remaining step (needs a Kaggle GPU once)

1. When the queued `serve-7b-adapter` GPU session allocates, run
   `backend/local_evaluator/kaggle_quantize_save.py` in it → saves `/kaggle/working/qwen25-7b-nf4`
   (~4.5 GB) + `NF4_MANIFEST.json`, and proves it reloads 4-bit.
2. Download that folder to `~/courtly-local-eval/models/qwen25-7b-nf4` (verify against the manifest).
3. Local acceptance: `~/courtly-local-eval/.venv/Scripts/python harness_src/accept_local.py`
   → must reproduce **≥ 0.9375** on GPU (else it reports REVIEW and does not activate).
4. Wire + activate: `powershell scripts/configure-local-evaluator.ps1 -Activate`.

## 6. Benchmark (local) — PENDING measurement
_Blank until the real local model is benchmarked. No values are assumed._

| Metric | Accepted (Kaggle) | Local (measured) |
|---|---|---|
| classification_accuracy | 0.9375 | _pending_ |
| macro_f1 | 0.9374 | _pending_ |
| schema_compliance | 1.0 | _pending_ |
| cold-start / warm latency / peak VRAM | — | _pending_ |

## 7. Start / stop (once the checkpoint is in place)

```powershell
# start local evaluator (lazy-loads on first eval; idle-unloads)
powershell -ExecutionPolicy Bypass -File scripts/start_local_evaluator.ps1
# wire backend + activate after the live probe passes
powershell -ExecutionPolicy Bypass -File scripts/configure-local-evaluator.ps1 -Activate
# stop
powershell -ExecutionPolicy Bypass -File scripts/stop_local_evaluator.ps1
```

## 8. Rollback

- `backend/.env` is backed up (`.env.bak.<timestamp>`) before any change; set `EVALUATOR_MODE=legacy`
  to revert to the existing hybrid/legacy evaluator. The local 3B is never modified.
- Kaggle artifacts (adapter dataset, serving notebook) are left intact.
- No weights/keys/caches are committed to git.

## 9. Files changed / added

- `backend/local_evaluator/serve_local_7b.py` (new) — local loopback evaluator service.
- `backend/local_evaluator/kaggle_quantize_save.py` (new) — one-time NF4 checkpoint producer (Kaggle).
- `scripts/start_local_evaluator.ps1`, `scripts/stop_local_evaluator.ps1`,
  `scripts/configure-local-evaluator.ps1` (new) — launch/stop/wire.
- External (not in git): `~/courtly-local-eval/` (venv, models, harness, key, logs).

## 10. Remaining limitations / blockers

- **The NF4 checkpoint step needs a Kaggle GPU**, currently queued (system-wide GPU saturation).
  Until it allocates and the ~4.5 GB downloads, the local evaluator cannot be benchmarked or activated.
- Inference latency on CPU-offload fallback (if the model does not fully fit the 4 GB GPU) is unmeasured.
- Attended webcam/microphone multimodal tests remain physical/attended.
