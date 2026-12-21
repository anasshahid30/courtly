# Courtly Separate Evaluator Model Report

**Checkout:** `courtly-main-merged`

**Status:** **IMPLEMENTED — 7B BENCHMARK BLOCKED; CANDIDATE UNAVAILABLE**

**Evaluator deployment:** keep Qwen 2.5 3B until the 7B benchmark passes.

## Model separation

- Added optional `LLM_EVALUATOR_MODEL`. The completion route now uses an evaluator-specific dependency and model selection.
- `LLM_EVALUATOR_MODEL` defaults to `LLM_MODEL`. The example configuration recommends `qwen2.5:7b` as an experimental value.
- Judge, Opposing Counsel, Witness, and Client still resolve through the existing `LLM_MODEL` and role-specific settings. The active `.env` was not edited. With the current `LLM_MODEL=qwen2.5:3b`, these roles continue using 3B.
- The evaluator still uses the existing scoring pipeline, frozen saved transcript, eight official criteria and weights, evidence validation, deterministic calculation, persistence, retry, report, and progression safeguards. No prompt changes, model retraining, or validator weakening were made for this integration.

For deployment, install the candidate first and then set only `LLM_EVALUATOR_MODEL=qwen2.5:7b` in the backend environment. Leave `LLM_MODEL=qwen2.5:3b` and the Judge/Counsel/Witness settings unchanged. Do not enable the 7B evaluator for presentation use until its benchmark and the required live route check pass.

## Hardware and download

| Resource | Observed state before pull |
|---|---|
| Physical RAM | 11.71 GiB total; 3.35 GiB available |
| GPU | NVIDIA GeForce RTX 2050, 4,096 MiB VRAM; 3,962 MiB free |
| Disk | C: 82.43 GiB available of 474.72 GiB |
| Installed Ollama models | `qwen2.5:3b` (1.9 GB) only |
| Ollama loaded models | None before benchmarking |

The official Ollama Qwen 2.5 tags page lists `qwen2.5:7b` at **4.7 GB** with a 32K model context. This is larger than the GPU's VRAM, and available system RAM was below the model file size at inspection time. Expect CPU offload and slower inference. The Ollama FAQ says models are kept loaded by default and that models are queued/unloaded when memory is insufficient; check `ollama ps` during the pilot. [Ollama Qwen 2.5 tags](https://ollama.com/library/qwen2.5/tags), [Ollama memory and model scheduling FAQ](https://docs.ollama.com/faq).

The user authorized the 4.7 GB pull. The first attempt stopped at 19% because the Ollama blob hostname failed DNS resolution. DNS subsequently resolved, and one bounded resume attempt reused the partial blob. The transfer then slowed and stalled repeatedly: the ETA fluctuated as high as 47 minutes, and the pull was stopped at **40% (about 1.9 GB / 4.7 GB)** with an ETA around 22 minutes. `qwen2.5:7b` is not installed; the partial Ollama cache was left intact. No 7B inference has run, and no further pull retries were made.

## Frozen benchmark and 3B baseline

The frozen synthetic transcripts are in `backend/tests/fixtures/evaluator_model_benchmark.json`. They cover strong and weak completed hearings, an early-ended hearing, and a transcript with unsupported contract-penalty/admission assertions. A strong transcript is repeated for consistency. `backend/scripts/benchmark_evaluator_models.py` measures schema conformance, exact saved-sentence resolution, call latency, system RAM availability, and GPU memory while running each evaluator model sequentially.

The 3B baseline used the same frozen transcripts. All recorded raw responses were schema compliant, and every accepted score cited an exact saved student sentence. This measures ID resolution, not full semantic truth: the repeated strong run accepted an 85 Commercial Acumen score based on a sentence mentioning proportionate relief, while the explanation overstated the commercial consequence. Evidence grounding therefore still needs human semantic review.

| Scenario | Coverage | Partial weighted % | Model latency | Schema compliance | Accepted evidence IDs resolved to exact student text |
|---|---:|---:|---:|---:|---:|
| Strong completed, first run | 5/8 | 83.75% | 41.64 s | 100% | 5/5 |
| Weak completed | 8/8 | 37.40% | 34.20 s | 100% | 8/8 |
| Early ended | 2/8 | 82.22% | 43.31 s | 100% | 2/2 |
| Unsupported claims and evidence handling | 3/8 | 81.62% | 34.72 s | 100% | 3/3 |
| Strong completed, repeated | 8/8 | 84.25% | 30.09 s | 100% | 8/8 |

The weak transcript scored lower than the repeated strong transcript (37.40% vs 84.25%), but the first strong run only assessed 5/8. The five scores common to both strong runs were unchanged, while coverage changed from 5/8 to 8/8. The weak transcript's 8/8 contained four scores of 3, corresponding to its unsupported commercial, credibility, fact-nuance, and evidence claims. The early-ended transcript left six criteria unavailable. The adversarial transcript left five unavailable. Qwen 3B therefore shows useful discrimination in this fixture, but its run-to-run coverage is not stable enough for acceptance.

During the 3B benchmark, `ollama ps` showed a 4,096-token context and the model fully on GPU. Sampled GPU use peaked at about 2,157 MiB; minimum available system RAM ranged from 2,182 to 2,548 MiB. The 7B run is needed to determine actual offload, peak memory, latency, coverage, and evidence quality on this hardware.

## 7B benchmark and integration status

**Not run:** `qwen2.5:7b` had not finished downloading at report time. The benchmark comparison is therefore incomplete. No claims are made about 7B coverage, scoring quality, latency, schema compliance, or memory use.

The HTTP endpoint check is conditional on the 7B candidate passing the benchmark. Since that condition has not been met, no real 7B HTTP evaluation was attempted and no extra disposable database was created for a live model call. The backend regression tests still cover retry, report retrieval, weighted scoring, persistence, duplicate prevention, progression, and certificate rules with disposable databases and mock model responses.

## Regression checks

| Check | Result |
|---|---|
| Backend LLM, early evaluation, session evaluation flow, evaluator retry, and client consultation suites | **99 passed** |
| Frontend report, radar, and API flow tests | **15 passed** |
| TypeScript `tsc --noEmit --incremental false` | **PASS** |
| Targeted ESLint | **0 errors; 2 unused-parameter warnings** in the existing performance service |
| Ruff on changed backend code and benchmark runner | **PASS** |
| Python syntax and frozen JSON fixture validation | **PASS** |
| SQLite schema integrity on a fresh in-memory application schema | **PASS** (`PRAGMA integrity_check` = `ok`) |

The `.env` file and existing student database were left untouched. The local Qwen 3B model remains installed. No changes were staged, committed, or pushed.

## Errors and remaining limits

- The first benchmark script invocation as a file could not import the backend package. Running it as a module (`python -m scripts.benchmark_evaluator_models`) resolved the path issue.
- Ruff initially found style issues in the new benchmark runner; those were corrected and Ruff now passes.
- The candidate download had a DNS failure and its one resume attempt was stopped at 40% after repeated slow/stalled transfer. The network transfer is the blocker; the application remains on the installed 3B fallback.
- 3B schema compliance and exact evidence ID resolution passed, but 3B semantic grounding and coverage vary. Do not promote it as a complete evaluator based on one 8/8 run.
- 7B runtime may be slow or memory constrained because the quantized weights exceed available VRAM and presently available RAM. Its measured latency and memory determine whether deployment is reasonable.
- No 7B result or real 7B HTTP persistence/replay evidence exists yet.

## Deployment recommendation

Keep the default courtroom model at `qwen2.5:3b`. Use the evaluator-specific variable for the candidate only after it is installed, then benchmark the frozen scenarios sequentially and inspect `ollama ps`. If the 7B model does not achieve supported 8/8 on the strong completed case, distinguish weak from strong, remain consistent on repeated strong runs, and stay within acceptable latency and memory, keep the honest partial-report fallback and do not enable 7B for the presentation.

If the candidate passes, use a disposable database and the real `/api/v1/sessions/{id}/complete` endpoint to verify persisted criteria, report retrieval, weighted score, retry of unavailable criteria, and idempotent replay before changing the deployment environment.

## Viva explanation

### Beginner-friendly English

“Courtly now has a separate setting for the evaluator model. The Judge, Counsel, Witness, and Client still use the existing 3B model. The evaluator can use a different model without changing the scoring rules or evidence checks. The computer has only 4 GB of graphics memory, so the 7B model needs CPU help and may be slow. The download was stopped before completion, so we have not tested or approved the 7B model.”

### Roman Urdu

“Courtly mein evaluator model ke liye ab alag setting hai. Judge, Counsel, Witness aur Client abhi bhi purana 3B model use karte hain. Evaluator alag model use kar sakta hai, jabke scoring rules aur evidence checks wahi rehte hain. Computer ki graphics memory sirf 4 GB hai, is liye 7B model ko CPU ki madad lag sakti hai aur woh slow ho sakta hai. Download mukammal honay se pehle rok diya gaya, is liye 7B ko abhi test ya approve nahi kiya.”

## Final status

**Model separation: implemented and regression-tested. Candidate comparison and deployment: blocked because the 7B download did not complete.** No success claim is made without real 7B inference evidence.
