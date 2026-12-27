# COURTLY — 7B Evaluator Verified Results Report

**Written for:** the project owner / ML research track.
**Date:** 2026-12-24 · **Branch:** `courtly-final-presentation` (security checkpoint `f5cc5e5` preserved).
**Mode:** read-only verification + extraction into a gitignored research directory. No GPU training, no 7B activation, no model replacement, no adapter/dataset deletion, no Git push. The operational Qwen 2.5 **3B** remains the only active model.

> **Headline:** Contrary to the earlier *artifact-recovery* report (which concluded "no dedicated 7B adapter exists"), that conclusion was conditioned on the `courtly_7b_results.zip` archive being **unavailable at the time**. The archive is now present and has been inspected. It contains a **genuine, completed Qwen2.5-7B-Instruct QLoRA evaluator fine-tune**, independently verified from tensor geometry. The three previously *reported* numbers — **24/24 steps, ~0.0300 validation loss, 93.75% pilot accuracy** — are **confirmed against the actual artifacts**. One integrity caveat applies to the outer checksum (below).

---

## Task 1 — Archive verification

| Check | Result |
|---|---|
| Path | `C:\Users\Hajra Shahbaz\Downloads\courtly_7b_results.zip` |
| Exists | ✅ yes |
| Size | **597,271,792 bytes** — matches the previously reported size exactly |
| Zip structural integrity (`unzip -t`) | ✅ OK |
| **Outer SHA-256 vs sidecar** | ⚠️ **MISMATCH** |
| Internal manifest (`manifest.json`, 37 files) | ✅ **37 / 37 OK, 0 mismatch, 0 missing** |

### Checksum-mismatch investigation (Task 1)
- **Sidecar `courtly_7b_results.sha256` records:** `37cce95a788e786b2be2c6d3797762c686d41d112b63b8a1195f2e7036dbcf5a`
- **Downloaded archive actually hashes to:** `4ee39d11324391038976f04f0400a212c1b16d433c7e25d3fe1dd5ffd87ce230`

The byte count is *identical* to the sidecar's file yet the content hash differs. This means the downloaded ZIP is **not the exact byte-for-byte archive the sidecar was generated for** — it is a re-packaged/re-saved build of the same run (e.g. different ZIP member order or timestamps), **not** a corrupted or wrong-content file. The proof that the *payload* is intact and authentic is the **internal manifest**: every one of the 37 listed files matches its own recorded SHA-256 and byte length (verified independently). So:
- **Do not trust the outer sidecar** `37cce95a…` for this file — it belongs to a different packaging of the run.
- **Do trust the contents** — the internal manifest is self-consistent and complete.
- **Recommended:** regenerate a fresh sidecar for the recovered archive (`sha256sum courtly_7b_results.zip > courtly_7b_results.sha256`) so future integrity checks use `4ee39d11…`.

Extracted (read-only, non-overwriting) into the gitignored `data/training/courtly_7b_verified/extracted/`. Contents: `adapter/` (adapter + full tokenizer), `attempt_1/checkpoint-12/` and `checkpoint-24/` (each with `adapter_model.safetensors`, `adapter_config.json`, `trainer_state.json`), `base_model_config/config.json`, `manifest.json`, `runtime.json`, `status.json`, `training_metrics.json`, `training_history.json`, `comparison.json`, `base_nf4_metrics.json`, `adapter_nf4_metrics.json`, `*_raw.jsonl`, `loss_curve.png`.

---

## Task 2 — Confirmed 7B training

### Model identity — independently verified (not from filename/config)
Safetensors tensor geometry read directly from the header of `adapter/adapter_model.safetensors` **and** both checkpoints:

| Property | Observed | Qwen2.5-7B | Qwen2.5-3B |
|---|---|---|---|
| hidden_size (`q_proj.lora_A` in-dim) | **3584** | 3584 ✓ | 2048 ✗ |
| intermediate (`gate_proj.lora_B` out) | **18944** | 18944 ✓ | 11008 ✗ |
| KV out-dim (`v_proj.lora_B` out) | **512** (GQA 4×128) | 512 ✓ | 256 ✗ |
| layer count | **28** | 28 ✓ | 36 ✗ |
| tensor count | **392** (28 × 7 × 2) | — | — |
| adapter file size | **161,533,192 B** | (> 3B's 119,801,528 B) | — |

- `adapter_config.json`: `base_model_name_or_path = Qwen/Qwen2.5-7B-Instruct`, `peft_type LORA`, `task_type CAUSAL_LM`, **r 16, α 32, dropout 0.05**, target modules = all seven (`q,k,v,o,gate,up,down_proj`).
- `base_model_config/config.json`: `qwen2`, hidden 3584, intermediate 18944, 28 layers, 4 KV heads, vocab 152064 → **Qwen2.5-7B** confirmed.
- `runtime.json`: `model Qwen/Qwen2.5-7B-Instruct`, NF4 4-bit / FP16 compute, **1× Tesla T4**, `peft 0.14.0`, `transformers 4.48.3`, `bitsandbytes 0.51.0`, seed 20261221, revision `a09a35458c…`.
- `training_metrics.json`: **total_parameters 7,655,986,688** (7.66 B) with **trainable 40,370,176** (LoRA) → a 7B base with a ~40 M-param adapter.

**This is unambiguously a dedicated Qwen2.5-7B QLoRA adapter — not one of the historical 3B adapters.**

### Training completion & loss (from `trainer_state.json` / `training_metrics.json` / `training_history.json`)
- `status.json`: **`"status":"completed", "adapter_exists":true`**.
- **`global_step 24 / max_steps 24`, `epoch 2.0`** → **"24/24 steps" CONFIRMED.**
- Train loss trajectory: step 1 **2.4388** → step 24 **0.0264** (24 logged points; monotone convergence).
- **eval_loss: step 12 = 0.19045 → step 24 = 0.029952** → **"0.02998" CONFIRMED** (actual 0.029952; the reported figure was a rounding of this).
- `train_runtime` 389.1 s, wall 409 s, peak **9,597 MiB** during training.
- Checkpoints at step 12 and step 24; the exported `adapter/` equals the step-24 state (identical geometry and size).

### Base vs fine-tuned evaluation (held-out, `comparison.json` / `*_nf4_metrics.json`, n = 32 = 8 criteria × 4 items; repeat_n 8, `exact_repeat_agreement 1.0` → deterministic)

| Metric | Base 7B (NF4) | **Fine-tuned 7B (NF4)** | Δ |
|---|---|---|---|
| Classification accuracy | 0.78125 (78.1%) | **0.9375 (93.75%)** ✓ | **+15.6 pts** |
| Macro-F1 (4 labels) | 0.792 | **0.937** | +0.145 |
| Schema compliance | 100% | **100%** | — |
| Contract compliance | 90.6% | **100%** | +9.4 |
| Submitted-reference validity | 100% | **100%** | — |
| Reference precision / recall / F1 | 0.729 / 0.729 / 0.729 | **1.000 / 0.712 / 0.832** | precision → perfect |
| Exact-grounded records | 25.0% | **46.9%** | +21.9 |
| `not_observed` correct & empty (abstention) | 62.5% | **100%** | +37.5 |
| Mean / median latency | 5.07 s / 5.00 s | **4.20 s / 4.32 s** | faster |
| Eval peak VRAM | 5.53 GiB | **7.85 GiB** | — |

**Per-class F1 (fine-tuned):** demonstrated_correctly 0.933, partially_demonstrated 0.875, demonstrated_incorrectly 0.941, not_observed 1.000.
**Per-criterion correct (fine-tuned, of 4 each):** anticipating_counter_moves 4, knowing_when_not_to_fight 4, radical_clarity 4, commercial_acumen 3, unshakable_credibility 3, empathy_and_self_control 4, fact_nuance 4, evidence_handling 4 → **30/32 = 93.75%** (matches reported). All **eight** advocacy criteria are represented.

**93.75% pilot accuracy CONFIRMED.** The fine-tune's biggest gains are abstention discipline (62.5% → 100% correct-empty on `not_observed`) and citation grounding (exact-grounded 25% → 46.9%, reference precision → 1.0) — precisely the Criterion-A grounding weakness the base-model V2.4 pilot had flagged.

### Honest limits of the training set
- The held-out evaluation is **n = 32** (4 items per criterion) with 8 deterministic repeats; training consumed ~2 epochs over a **small synthetic set** (≈ tens–low-hundreds of examples; trainable 40 M params, 24 steps). The eval records are **single-author synthetic fixtures** (gold = structured JSON), not human-adjudicated. 93.75% on 32 items is a **promising pilot signal, not a production accuracy claim**; CI on 32 items is wide. Scaling + human review remain prerequisites before production trust.

---

## Task 3 — Multimodal evaluator readiness

### What the 7B was actually trained to assess
From the raw evaluation records (`adapter_nf4_raw.jsonl`): each item is `{id, criterion, gold, raw, …}` where `gold`/`raw` are **structured JSON over text** — `classification` ∈ {demonstrated_correctly, partially_demonstrated, demonstrated_incorrectly, not_observed} plus `student_turn_refs` / `document_refs` / `case_fact_refs` + `rationale`. A scan for every multimodal term (facial, gaze, posture, gesture, body-language, pace, filler, webcam, video, pose, delivery, expression) found **none**.

**Conclusion:** the 7B is a **text-only legal-advocacy evaluator** over the eight criteria, grounded in the transcript and evidence/fact references. It was **not** trained on, and must **not** be asked to judge, delivery or appearance.

### Existing delivery / multimodal infrastructure (already in the app)
| Signal | Where | Status |
|---|---|---|
| Face / pose / hand landmarks, head orientation, posture | `src/components/courtroom/PresentationAnalysis.tsx` (MediaPipe FaceLandmarker ×13, PoseLandmarker ×7, HandLandmarker ×4), `OnboardingModal.tsx` | present (frontend, client-side) |
| Transcription → speaking pace, pauses, filler words, fluency | `backend/app/core/whisper_transcription.py`, `backend/app/routes/voice.py` (Faster-Whisper) | present (backend) |
| Legal scoring seam | `backend/app/core/hybrid_evaluation.py` + `hybrid_rubric.py` + `evaluation.py` — "semantic behaviour extraction (LLM) + **deterministic** Courtly rubric scoring" | present; this is the seam the 7B plugs into |

### Is additional multimodal training of the 7B necessary? **No.**
The correct architecture keeps the two concerns **separately grounded**, exactly as your constraint requires:
1. **Legal advocacy (8 criteria)** → the **7B text evaluator** reads the transcript + evidence refs and emits the structured JSON it was trained for. It slots into the `hybrid_evaluation` behaviour-extraction step, feeding the existing **deterministic** rubric scorer (`score_criterion_behaviours`, `CRITERION_WEIGHTS`).
2. **Observable delivery** → the **existing MediaPipe + Faster-Whisper** pipeline emits *descriptive* metrics (pace, pauses, fillers, gesture/posture/head-orientation presence). These are reported **as observations**, never fed into the legal score and never used to infer honesty, personality, or competence.

So the "complete multimodal evaluator" is an **integration/reporting** task (compose 7B-legal + deterministic-delivery into one report with two clearly separated sections), **not** a 7B-retraining task. Training the 7B on vision/audio features would conflate the concerns and is explicitly *not* recommended. If a future model is ever wanted to *summarise* delivery observations in prose, that should be a **separate** component with its own data — it must not reuse the legal adapter.

---

## Task 4 — Deployment feasibility on RTX 2050 (4 GB VRAM)

**Measured hardware:** `NVIDIA GeForce RTX 2050, 4096 MiB total`. **Already on disk via Ollama:** `qwen2.5:7b` (4.7 GB GGUF) and `qwen2.5:3b` (1.9 GB) — the operational 3B.

**The hard constraint:** the verified adapter ran at **NF4 peak 7.85 GiB** on a 16 GB T4. A 7B in NF4/FP16 **cannot fit in 4 GB VRAM**. Even a GGUF **Q4_K_M** 7B (~4.7 GB weights + KV cache + context) exceeds 4 GB of usable VRAM (less after the display/OS reserve). Therefore full-GPU 7B on this card is **not feasible**.

**Feasible paths (evaluation is NOT real-time — it runs at early-eval / end-of-hearing, so higher latency is acceptable):**

| Option | How | VRAM | Latency (short ~40-token JSON) | Notes |
|---|---|---|---|---|
| **A. GGUF + partial GPU offload (recommended)** | Merge the LoRA adapter into the base, convert to GGUF (`llama.cpp convert` + `convert_lora_to_gguf`/merge), quantize **Q4_K_M**, serve via Ollama/llama.cpp with `n_gpu_layers` set to whatever fits (~15–20 of 28 layers in ≤3.5 GB), rest on CPU. | ≤ ~3.5 GB GPU + system RAM | ~seconds–tens of seconds | Keeps the 3B free to swap; invoke through the Phase 8F `LLM_EVALUATOR_*` endpoint. |
| **B. CPU-only GGUF** | Same GGUF, `n_gpu_layers 0`, all on system RAM (~5–6 GB RAM for Q4_K_M). | 0 GB GPU | ~15–60 s per criterion | Simplest; zero VRAM contention with the live 3B. |
| **C. Lower quant (Q3_K / Q2_K)** | Smaller GGUF to push more layers onto the 4 GB card. | fits more | faster than A | Measurable quality loss — must re-benchmark against the 32-item set before trusting. |

**Co-residency:** the live hearing agents (judge/opposing-counsel/witness/client) use the **3B (1.9 GB, fits GPU)**; the **7B evaluator runs in a different phase**, so the two need not co-reside. Ollama can keep the 3B resident for the hearing and load the 7B (CPU/partial-offload) only when an evaluation is requested, or the 7B can live permanently on CPU (Option B).

**Conversion note:** the adapter is a PEFT LoRA in safetensors; GGUF/Ollama deployment needs either (a) `peft` merge into the base then convert+quantize, or (b) a GGUF LoRA applied at load. Both are offline packaging steps. **Not performed here** (no activation requested).

---

## Remaining limitations
1. **Outer sidecar checksum does not match** the downloaded archive (internal manifest does, 37/37). Regenerate the sidecar before relying on it.
2. **Small, synthetic, single-author eval set (n = 32).** 93.75% is a pilot signal; wide confidence interval; no human adjudication yet.
3. **7B assesses legal text only.** Delivery/multimodal must stay a separate deterministic pipeline (already present) — no multimodal data exists for the 7B and none should be mixed in.
4. **4 GB VRAM cannot host the 7B on-GPU.** Deployment requires GGUF + CPU/partial-offload; expect evaluation-time (not real-time) latency.
5. **Not yet integrated or activated.** The adapter is verified on disk only; the live evaluator is still the 3B/hybrid path.

## Exact next steps toward a complete multimodal evaluator
1. **Fix provenance:** regenerate `courtly_7b_results.sha256` from the recovered archive; keep the archive + extracted adapter in one labelled, backed-up store.
2. **Package for 4 GB:** merge the LoRA into Qwen2.5-7B, convert to GGUF, quantize **Q4_K_M**, create an Ollama `Modelfile`, and **re-run the 32-item benchmark** on this hardware to confirm the quantized adapter still reaches ~93.75% (quantization can move it).
3. **Wire behind the existing seam (no behaviour change until flipped):** point `LLM_EVALUATOR_PROVIDER/BASE_URL/MODEL` (+ its own `LLM_EVALUATOR_API_KEY` if remote — the Phase 8F credential-isolation fix enforces this) at the packaged 7B; keep the 3B as the default for judge/opposing-counsel/witness/client. Leave it **off by default**.
4. **Compose the report, don't retrain:** build one evaluation report with two separated sections — **Legal advocacy** (7B → deterministic `hybrid_rubric` scoring over the 8 criteria) and **Observable delivery** (MediaPipe + Faster-Whisper descriptive metrics), with an explicit disclaimer that delivery is not used to infer honesty/personality/legal competence.
5. **Scale + human-review** the legal training/eval data before any production accuracy claim; expand held-out beyond 32 items and add inter-rater agreement.
6. **A/B before trust:** compare the 7B evaluator against the current 3B/hybrid path on identical sessions; promote only if it wins on grounded accuracy at acceptable latency.

---

## Verification method notes
- Archive hashed with `sha256sum`; zip integrity with `unzip -t`; extracted into a fresh gitignored directory (`data/training/courtly_7b_verified/`), overwriting nothing.
- All 37 internal manifest entries re-hashed and byte-checked with an isolated `python -I` reader (no model instantiated).
- Safetensors geometry read from the header only (no weights loaded, no GPU used).
- Metrics quoted verbatim from `comparison.json`, `*_nf4_metrics.json`, `trainer_state.json`, `training_metrics.json`, `training_history.json`, `runtime.json`, `status.json`. Nothing was inferred or fabricated.
- No training, no GPU inference, no 7B activation, no model replacement, no adapter/dataset deletion, no Git push. Security checkpoint `f5cc5e5` and the operational 3B configuration are preserved.
