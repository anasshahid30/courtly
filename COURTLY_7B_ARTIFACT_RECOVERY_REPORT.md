# COURTLY — 7B EVALUATOR ARTIFACT RECOVERY REPORT

**Date:** 2026-12-23
**Mode:** Read-only investigation. No application code, database, Git history, or existing artifact was modified. No fine-tuning, GPU experiment, 7B activation, app restart, or Git push was performed. Phase 8F commit `52ae081` and the working Qwen 3B configuration are preserved.
**Investigator scope searched:** the authoritative checkout and sibling checkouts under `…/4th Semester/AI/`, the preservation checkout, `~/Downloads`, and the authenticated Kaggle account `hajrashahbaz` (CLI 2.2.6).

---

## 0. Bottom line

- **No dedicated fine-tuned Qwen2.5-7B evaluator adapter exists anywhere that was searched.** Every adapter located is **Qwen2.5-3B-Instruct**, confirmed independently from LoRA tensor dimensions — not merely from filenames or configs.
- **The only 7B artifact that actually exists is a base-model _evaluation_ run (V2.4), not a fine-tune.** It loaded stock `Qwen/Qwen2.5-7B-Instruct` under NF4 with constrained decoding (lm-format-enforcer) and completed successfully, producing metrics. No LoRA/PEFT adapter was loaded in that run.
- **`courtly_7b_results.zip` (~597 MB, expected SHA-256 `37cce95a…`) was not found on disk and is not recoverable** through available Kaggle outputs. Only its `.sha256` sidecar exists.
- **Dedicated 7B evaluator training status: no evidence it was ever executed.** The 3B QLoRA training, by contrast, demonstrably completed.

---

## 1. Complete artifact inventory

### 1.1 Found — 7B-related
| Artifact | Location | Size | Modified | Notes |
|---|---|---|---|---|
| `courtly_7b_results.sha256` | `~/Downloads/courtly_7b_results.sha256` | ~70 B | — | Contains: `37cce95a788e786b2be2c6d3797762c686d41d112b63b8a1195f2e7036dbcf5a  courtly_7b_results.zip` |
| V2.4 Kaggle run outputs | `…/courtly-main-merged/data/training/courtly_v24/v24_outputs/` | see §5 | 2026-12-21 | metrics.json, benchmark.csv, raw_responses.jsonl, confusion_matrices.png, comparison.png, failure_analysis.json, runtime.json, synthetic_fixtures.json, reference_diagnostics.csv |
| V2.4 artifacts archive | `…/data/training/courtly_v24/v24_artifacts.zip` | 92,895 B | 2026-12-21 | Zip of the nine v24_outputs files above |
| V2.4 execution log | `…/data/training/courtly_v24/notebook7e35984fd9.log` | 70,540 B | 2026-12-23 | Kaggle stream log; maps to kernel `notebook7e35984fd9` |

### 1.2 Found — adapters (all Qwen2.5-3B-Instruct; see §2)
Absolute paths of every `adapter_model.safetensors` located (each **119,801,528 B**):

- `~/Downloads/adapter_model.safetensors` and `adapter_model (1..4).safetensors` (5 files)
- `…/AI/courtly-qlora-v2-adapter/adapter_model.safetensors` + `(1)` + `(2)` (3 files, with tokenizer: `added_tokens.json`, `merges.txt`, `README.md`)
- `…/courtly-main/courtly-main/ml/courtly_v3/reports/phase2c_evidence/checkpoint20_partial/adapter_model.safetensors`
- `…/courtly-main/courtly-main/ml/courtly_v3/reports/phase2c_evidence/experimental_adapter/adapter_model.safetensors`
- `…/courtly-checkout-preservation-20261220/courtly-main/ml/courtly_v3/reports/phase2c_evidence/{checkpoint20_partial,experimental_adapter}/adapter_model.safetensors` (preservation mirror)

`adapter_config.json` (798 B each) accompanies every adapter above; `trainer_state.json` found at `…/ml/courtly_v3/reports/phase2c_evidence/kaggle_export/{full,pilot}/` in both the `courtly-main/courtly-main` and preservation checkouts.

### 1.3 NOT found anywhere searched
- `courtly_7b_results.zip` (the ~597 MB archive named by the sha256 sidecar)
- `COURTLY_7B_QLORA_PILOT.ipynb`
- `COURTLY_7B_OVERNIGHT_COMPLETION_REPORT.md`
- Any `adapter_model.safetensors` / `adapter_config.json` / `trainer_state.json` / checkpoint whose geometry or config is 7B

---

## 2. Verified model identities

### 2.1 Config evidence
Every `adapter_config.json` inspected declares:
`"base_model_name_or_path": "Qwen/Qwen2.5-3B-Instruct"`, `peft_type: LORA`, `r: 16`, `lora_alpha: 32`, `lora_dropout: 0.05`, target modules `{q,k,v,o,gate,up,down}_proj`.

### 2.2 Independent tensor-dimension verification (does not trust filename or config)
Parsed the `.safetensors` headers directly for all three distinct weight files. All three are identical in geometry:

| Property | Observed | Qwen2.5-3B | Qwen2.5-7B |
|---|---|---|---|
| hidden_size (q/k/v/gate/up `lora_A` in-dim; `down` `lora_B` out-dim) | **2048** | 2048 ✓ | 3584 ✗ |
| intermediate_size (gate/up `lora_B` out; `down` `lora_A` in) | **11008** | 11008 ✓ | 18944 ✗ |
| KV projection out-dim (`k_proj`/`v_proj` `lora_B`) | **256** (GQA 2×128) | 256 ✓ | 512 ✗ |
| layer count (max layer index + 1) | **36** | 36 ✓ | 28 ✗ |
| tensor count | **504** (= 36 × 7 × 2) | consistent ✓ | — |

**Conclusion: all located adapters are Qwen2.5-3B-Instruct LoRA adapters. None is a 7B adapter.** This matches, and independently corroborates, the prior note that these are 3B — they must not be mistaken for a dedicated 7B evaluator.

### 2.3 The one genuine 7B artifact — V2.4 is base-model evaluation, not a fine-tune
`data/training/courtly_v24/v24_outputs/runtime.json`:
```
model: Qwen/Qwen2.5-7B-Instruct   revision: a09a35458c702b33eeacc393d103063234e8bc28
quantization: NF4   gpus: 2× Tesla T4 (14.56 GiB)   model_load: 134.2 s
torch 2.11.0+cu130, transformers 4.57.1, bitsandbytes 0.51.0, lm-format-enforcer 0.11.3
```
The execution log and runtime contain **no `adapter`/`lora`/`peft`/`from_pretrained(adapter)` references** — only base-model load plus constrained decoding. This is the stock 7B instruct model evaluated as a judge/evaluator with schema enforcement, consistent with the kernel title *“Courtly Evaluator V2 — 7B Constrained Pilot.”*

---

## 3. Duplicate file groups (SHA-256)

### Adapter weights — 3 distinct files, 11 copies
| Group hash | Identity (3B) | Copies |
|---|---|---|
| `fb24aeb8763f12f4476d6cb08783cc22f0673792500201b1ae3220fd0806a517` | **courtly-qlora-v2 3B adapter** (deployed as `courtly-qwen2.5-3b-v2-adapter`) | `~/Downloads/adapter_model.safetensors`, `(1)`, `(2)`; `courtly-qlora-v2-adapter/adapter_model.safetensors`, `(1)`, `(2)` (6) |
| `44776c7e41f907690223ef81083b0e813ac2257d03eaae0c6ff56251c5567400` | **phase2c checkpoint-20-partial 3B** | `~/Downloads/adapter_model (3).safetensors`; `…/phase2c_evidence/checkpoint20_partial/…` (+ preservation mirror) |
| `7441da890c3483edd51776e310f71be18cbd524f96d01144c80c5245b01fe4ab` | **phase2c experimental 3B** | `~/Downloads/adapter_model (4).safetensors`; `…/phase2c_evidence/experimental_adapter/…` (+ preservation mirror) |

### Adapter configs — 2 distinct files
| Group hash | Copies |
|---|---|
| `7d2bdb2d6285983def94e9888131a4076b37ca7affd6157a79dd42aa022ca9b5` | `~/Downloads/adapter_config.json`; `courtly-qlora-v2-adapter/adapter_config.json` (v2 group) |
| `4bf1fb7c2cc78f7b995ef974c19510f87fea999d9971f85573fb648c6463447f` | `~/Downloads/adapter_config (1).json`, `(2).json`; both phase2c configs (+ preservation mirrors) |

All five Downloads weight files therefore map cleanly onto three known 3B training artifacts; nothing is unaccounted for and nothing is 7B.

---

## 4. Actual training status

| Training effort | Status | Evidence |
|---|---|---|
| **3B QLoRA — pilot** (`courtly_v3` phase2c) | **Successfully completed** | `kaggle_export/pilot/trainer_state.json`: epoch 1.0, `global_step 12 / max_steps 12`, final `eval_loss 0.665` |
| **3B QLoRA — full** (`courtly_v3` phase2c) | **Successfully completed** | `kaggle_export/full/trainer_state.json`: epoch ≈1.0, `global_step 67 / max_steps 67`, final `eval_loss 0.0407` |
| **3B v2 adapter** (deployed) | **Successfully completed & in use** | `courtly-qlora-v2-adapter/` holds weights + tokenizer; referenced by the app as `courtly-qwen2.5-3b-v2-adapter` |
| **Dedicated Qwen2.5-7B evaluator fine-tune** | **Never executed — no evidence found** | No 7B adapter, 7B config, 7B checkpoint, or 7B `trainer_state.json` exists in any searched location |
| **Qwen2.5-7B base-model constrained _evaluation_ (V2.4)** | **Successfully completed** | `runtime.json` + execution log show a full run to nbconvert completion; metrics produced (§5) |

**Supported conclusion:** The 3B training pipeline completed and is deployed. For the **7B evaluator**, only a *base-model evaluation pilot* was run (and completed); a *dedicated 7B fine-tune* shows **no artifact evidence of ever having been executed**. The `courtly_7b_results.zip` that might contain additional 7B outputs is missing and could not be verified (§6).

---

## 5. Available evaluation metrics (V2.4 base-7B constrained pilot)

24 items per criterion, three criteria (A, B, C); reference-vs-model agreement:

| Criterion | Agreement | Macro-F1 (5 labels) | JSON valid | Schema | Complete-citation validity | Correct abstention | Mean latency |
|---|---|---|---|---|---|---|---|
| A | 15/24 = **62.5%** | 0.504 | 100% | 100% | 5.6% | 4/6 | 7.36 s |
| B | 18/24 = **75.0%** | 0.597 | 100% | 100% | 100% | 6/6 | 6.43 s |
| C | 18/24 = **75.0%** | 0.597 | 100% | 100% | 100% | 6/6 | 6.20 s |
| **Overall** | **51/72 ≈ 70.8%** | ~0.57 | **100%** | **100%** | — | 16/18 | ~6.7 s |

Peak GPU ≈ 2.0 / 3.6 GiB across the two T4s. **Structured-output discipline is perfect (100% JSON + schema).** Criterion A’s citation grounding is weak (5.6% complete-citation validity, 17/18 missing required citations) and is the clear quality gap. Supporting files: `benchmark.csv`, `raw_responses.jsonl`, `failure_analysis.json` (list of per-item failures), `confusion_matrices.png`, `comparison.png`.

---

## 6. Missing artifacts & recovery attempts

| Missing artifact | Recovery attempted | Result |
|---|---|---|
| `courtly_7b_results.zip` (~597 MB, SHA-256 `37cce95a…`) | Filesystem sweep (checkouts, Downloads, project parent); Kaggle `kernels output` | **Not on disk; not in any retrievable Kaggle output.** Only the `.sha256` sidecar exists; archive contents unverified |
| `COURTLY_7B_QLORA_PILOT.ipynb` | Filesystem sweep | Not found |
| `COURTLY_7B_OVERNIGHT_COMPLETION_REPORT.md` | Filesystem sweep | Not found |

**Kaggle `kernels output` recovery (read-only, no notebook restarted, downloaded into `data/training/courtly_7b_recovery/`):**

| Kernel ref | Last run | Output recovery |
|---|---|---|
| `hajrashahbaz/courtly-evaluator-v2-7b-constrained-pilot` | 2026-12-21 06:12 | **Log only** (no persisted data files; results were HTML-rendered, not saved as output files) |
| `hajrashahbaz/courtly-evaluator-3b-vs-7b` | 2026-12-21 00:46 | **Log only** |
| `hajrashahbaz/notebook7e35984fd9` (V2.4) | 2026-12-21 12:42 | Outputs already present locally in `courtly_v24/` (not re-downloaded) |
| `hajrashahbaz/notebookcd0e69191f` | 2026-12-22 11:57 | **HTTP 404** on output listing — outputs not retained/available |
| `hajrashahbaz/notebookffd7d0962f` | 2026-12-22 00:56 | **HTTP 404** |
| `hajrashahbaz/notebookcdf27dcb32` | 2026-12-22 01:07 | **HTTP 404** |
| `hajrashahbaz/notebooka14fcaa19e` | 2026-12-22 00:43 | **HTTP 404** |
| `hajrashahbaz/notebookb20501f74e` | 2026-12-21 07:44 | **HTTP 404** |

Per guidance, the 404s are **not** interpreted as proof of deletion or training failure — only that `kernels output` has no retrievable saved output for those sessions. `kaggle kernels list --mine` succeeds and all six priority kernels are listed.

---

## 7. Remaining blockers

1. **The 597 MB `courtly_7b_results.zip` is unaccounted for.** Its sidecar hash is known, but the archive is neither on disk nor in any retrievable Kaggle output, so its contents (and whether they include a real 7B adapter) **cannot be verified**.
2. **Five Kaggle kernels return 404 for outputs.** If those runs produced the missing archive, the output was not persisted as a downloadable kernel output (e.g. written to `/kaggle/working` but not saved, or saved only as HTML).
3. **The constrained-pilot and 3b-vs-7b kernels saved results only as rendered HTML**, so their structured numbers are not recoverable as data files via the CLI.

---

## 8. Recommended next steps (no action taken)

1. **Locate `courtly_7b_results.zip` out-of-band** — check the Kaggle *Output* tab of `courtly-evaluator-v2-7b-constrained-pilot` and the five `notebook*` kernels in the browser, any attached Kaggle **Datasets**, and cloud/removable backups. If found, verify against `37cce95a…` before trusting it.
2. **Re-export, don’t re-run** — if a kernel’s working directory still holds the archive, save it as a **Kaggle Dataset** (or “Save version → keep output”) so `kaggle datasets download` / `kernels output` can retrieve it without consuming GPU.
3. **Treat the current 7B result as a _base-model_ baseline.** The V2.4 numbers (100% schema, ~71% agreement, weak Criterion-A citation grounding) describe stock Qwen2.5-7B-Instruct under constraint — useful as a baseline, but **not** a fine-tuned evaluator.
4. **Decide the 7B path explicitly:** either (a) deploy the **base-7B constrained** evaluator (already feasible, no training), wiring it through the Phase 8F `LLM_EVALUATOR_*` endpoint added at commit `52ae081`; or (b) actually **fine-tune** a dedicated 7B evaluator — which the evidence shows has **not** yet been done — targeting the Criterion-A citation-grounding gap.
5. **Preserve** all three distinct 3B adapters and the V2.4 outputs (consolidate the 11 scattered copies into one labelled store) and keep the `.sha256` to validate the archive if it resurfaces.

---

## 9. Verification method notes

- Hashes computed with `sha256sum`; safetensors geometry read from the file header only (no weights loaded, no model instantiated) via an isolated `python -I` reader.
- Kaggle access used read-only commands (`kernels list`, `kernels output`) under the already-authenticated `hajrashahbaz` account; no notebook was started, no GPU consumed, no authentication bypassed.
- Recovery downloads were written only to the gitignored `data/training/courtly_7b_recovery/` tree; no existing artifact was overwritten or deleted. The Git working tree of `courtly-final-presentation` remains clean at commit `52ae081`.
