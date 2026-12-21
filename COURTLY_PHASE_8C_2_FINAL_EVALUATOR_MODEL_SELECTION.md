# Courtly Phase 8C.2 — Final Evaluator Model Selection

**Checkout:** `courtly-main-merged`
**Branch:** `courtly-final-presentation`
**Date:** 2026-12-21
**Verdict:** **C — RETAIN 3B DUE TO MEASURED LIMITATIONS**
**Evaluator selection:** `qwen2.5:3b` remains configured by fallback. This is not an endorsement of its evaluation quality; the installed 7B candidate did not complete the frozen evaluation benchmark under the presentation laptop’s available memory.

## Decision summary

Qwen 2.5 7B is installed and produced a genuine short response when run with an explicitly small context and batch. It did not complete one scenario in Courtly’s existing evaluator benchmark. Under the benchmark’s actual 4096-token Ollama context, available system memory fell to 367 MiB while the model loaded. The benchmark was stopped at the 512 MiB safety floor. No scenario result, criterion score, or evidence-grounding result was produced for 7B.

The evidence is insufficient to say whether 7B is more accurate than 3B. The 3B model remains the only completed evaluator benchmark and its honest partial-report fallback must remain enabled. The 3B baseline itself has unstable coverage and at least one semantic evidence explanation defect, so partial reports must not be presented as complete eight-criterion assessments.

## Hardware and Ollama preflight

The backend interpreter is `backend/.venv\Scripts\python.exe` (Python 3.12.10). Ollama answered at `127.0.0.1:11434`; both installed model IDs matched the IDs supplied for this phase. No model was resident before the test. The 7B model was unloaded after the bounded attempts; the 3B model was not loaded during the 7B benchmark.

| Resource / model | Observed state |
| --- | ---: |
| Physical RAM | 11.71 GiB total |
| C: available disk | 70.8 GiB |
| GPU | NVIDIA GeForce RTX 2050, 4096 MiB VRAM |
| Idle GPU memory before and after | 0 MiB used; 3962 MiB free |
| Idle available RAM before 7B test | 3.05–3.36 GiB |
| `qwen2.5:3b` | ID `357c53fb659c`, 1.93 GB, Q4_K_M, 3.1B parameters |
| `qwen2.5:7b` | ID `845dbda0ea48`, 4.68 GB, Q4_K_M, 7.6B parameters |

Windows WMI denied the first RAM query. Memory was read successfully with `GlobalMemoryStatusEx`; GPU memory/utilization came from `nvidia-smi`; model placement and context came from `ollama ps`. The 7B layer split reported by Ollama is CPU/GPU placement, not a CPU-utilization percentage. A low-resolution Windows process CPU delta during the two-token smoke check averaged about 0.2% across logical processors; that short-load number is not representative of a full evaluation.

## Genuine 7B runtime checks

No additional model was downloaded. The tests used synthetic prompts only.

| Attempt | Context / batch | Result | Resource evidence |
| --- | --- | --- | --- |
| Initial short request | 1024 context; eight-token generation | Stopped before a response at the safety floor | 9.35 s elapsed; minimum available RAM 434 MiB; GPU peak 2111 MiB |
| One resource-conscious short request | 512 context, batch 64; eight-token cap; keep-alive 0 | **Passed**; response `READY` | 17.10 s total; 13.57 s model load; 34 prompt tokens, 2 generated tokens; minimum available RAM 750 MiB; GPU peak 2331 MiB, utilization peak 15%; `ollama ps` showed 51% CPU / 49% GPU placement |
| Existing frozen evaluator benchmark | Existing Courtly settings, Ollama context 4096 | **Safely stopped; no complete scenario** | RAM reached 367 MiB; `ollama ps` showed a 5.2 GB loaded model with 55% CPU / 45% GPU placement. The benchmark process was stopped; the model was then unloaded and memory recovered. |

The low-context smoke check proves that 7B can start and generate a tiny response. It does not prove that a complete evaluator prompt fits, can assess eight criteria, or stays under the 90-second target. The existing evaluator client does not expose per-request `num_ctx` or `num_batch`; the successful low-context settings therefore were not the settings used by the frozen evaluation benchmark. A future bounded optimization would need a supported, tested way to configure these Ollama options without truncating the transcript/evidence context. No such source change was made in this phase.

The preferred under-90-second target for a complete evaluation is **unmeasured** for 7B. The 14.26-second smoke response contained only two generated tokens and is not a full-evaluation latency result.

## Comparative benchmark results

The frozen fixture is `backend/tests/fixtures/evaluator_model_benchmark.json`. The existing `backend/scripts/benchmark_evaluator_models.py` disables RAG for both arms, uses the same fixture/case context and current scoring/evidence validation, routes only the evaluator to the requested model, and samples available RAM and GPU memory. The historical 3B results below are reused from `COURTLY_SEPARATE_EVALUATOR_MODEL_REPORT.md`; no duplicate 3B inference was run.

| Frozen scenario | Qwen 2.5 3B baseline | Qwen 2.5 7B |
| --- | --- | --- |
| Strong completed, first run | 5/8; partial weighted 83.75%; 41.64 s; schema 100%; 5/5 accepted evidence IDs resolved to saved student sentences | Not completed; no score or explanation result |
| Weak completed | 8/8; partial weighted 37.40%; 34.20 s; schema 100%; 8/8 exact student sentences | Not completed; no score or explanation result |
| Early ended | 2/8; provisional weighted 82.22%; 43.31 s; schema 100%; 2/2 exact student sentences | Not completed; no score or explanation result |
| Unsupported claims and evidence | 3/8; provisional weighted 81.62%; 34.72 s; schema 100%; 3/3 exact student sentences | Not completed; no score or explanation result |
| Strong completed, repeated | 8/8; partial weighted 84.25%; 30.09 s; schema 100%; 8/8 exact student sentences | Not completed; no score or explanation result |

### Individual criteria

No 7B criterion was assessed or persisted. It would be inaccurate to fill in marks or infer criterion behavior from the `READY` smoke response. The 3B report contains scenario coverage and aggregate percentages, but not a complete scenario-by-scenario score matrix for every criterion. No missing 3B criterion score is reconstructed here.

| Official criterion | Weight | 7B result in this phase |
| --- | ---: | --- |
| Anticipating Counter Moves | 12% | Not assessed; benchmark stopped before a complete scenario |
| Knowing When Not to Fight | 10% | Not assessed; benchmark stopped before a complete scenario |
| Radical Clarity | 15% | Not assessed; benchmark stopped before a complete scenario |
| Commercial Acumen | 12% | Not assessed; benchmark stopped before a complete scenario |
| Unshakable Credibility | 13% | Not assessed; benchmark stopped before a complete scenario |
| Empathy and Self Control | 8% | Not assessed; benchmark stopped before a complete scenario |
| Fact Nuance | 15% | Not assessed; benchmark stopped before a complete scenario |
| Evidence Handling | 15% | Not assessed; benchmark stopped before a complete scenario |

The previous 3B results show some strong-versus-weak separation: the weak completed case was 37.40%, while the repeated strong case was 84.25%. Coverage consistency failed, however: the first strong run assessed 5/8 and the repeat assessed 8/8. The prior report also found an explanation that overstated the commercial consequence of a cited student sentence. Exact sentence matching passed in the baseline, but exact matching did not guarantee that the explanation was semantically supported. The 7B run provides no comparison for schema compliance, explanation quality, coaching, unsupported claims, repair frequency, score consistency, or latency.

## Evaluation policy and data protection

No evaluation policy or application source was changed. The eight official weights, score validation, weighted percentage calculation, evidence resolution, partial report behavior, retries, progression, certificates, and duplicate safeguards remain as before. No production/demo database was used for inference. The benchmark script used its in-memory/fake context and synthetic fixture. No student records, RAG documents, model adapters, datasets, or historical assessments were altered.

The 3B baseline’s all-100% schema compliance and exact sentence resolution are automated/model-output checks, not proof of semantic correctness. The 7B smoke test used a plain prompt, not an evaluator assessment. Pytest results below are mock/disposable regression checks; only the `READY` smoke request was a genuine 7B inference. The frozen 7B evaluation and real 7B session-completion HTTP/database integration are **not verified**.

## Configuration and role routing

Before and after the benchmark, effective configuration remained:

```text
LLM_MODEL=qwen2.5:3b
LLM_EVALUATOR_MODEL=unset (inherits LLM_MODEL)
```

The verified role routing is Judge 3B, Opposing Counsel 3B, Witness 3B, Evaluator 3B. The AI Client receives the default configured LLM client from the shared `get_llm_service` dependency, so it also remains on 3B. No `.env` edit or backend restart was performed. There is no 7B deployment configuration to roll back.

If a future, resource-supported benchmark passes and 7B is explicitly approved, first back up `backend/.env`, then set only `LLM_EVALUATOR_MODEL=qwen2.5:7b`; retain `LLM_MODEL=qwen2.5:3b` and all role-specific courtroom settings. Verify the selected evaluator client before using it. Roll back by restoring the `.env` backup or removing the evaluator override so it inherits 3B. Do not apply this change for the current presentation.

Current backend startup command, if a restart is needed for other reasons:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\scripts\start_courtly_dev.ps1 -Port 8001 -Reload
```

No restart is required for this result because configuration was not changed.

## Regression and integrity checks

| Check | Result |
| --- | ---: |
| Focused backend LLM/evaluator/role/retry/early/report/certificate tests | **116 passed, 0 failed** |
| Frontend performance/report/session Node tests | **16 passed, 0 failed** |
| TypeScript (`npx.cmd tsc --noEmit --incremental false`) | **Passed** |
| Ruff on LLM/evaluator/scoring files and focused tests | **Passed** |
| `backend/courtly_demo.db` SQLite integrity / FK check | **ok / 0 violations** |
| `backend/courtly_rag.db` SQLite integrity / FK check | **ok / 0 violations**; 13 documents / 170 chunks |
| Existing full-suite baseline from Phase 8C.1 | **646 passed, 1 skipped, 0 failed** |

No source change required a full-suite rerun in this phase; the focused checks above were run against the current code. The 7B benchmark’s safety stop is not a pytest failure. `git diff --check` was run at final review; it passes with the checkout’s existing LF-to-CRLF notices. No files were staged, committed, pulled, pushed, or merged.

## Remaining limitations

1. 7B has no complete evaluator results. Accuracy, evidence-grounded explanations, strong/weak discrimination, consistency, repair rate, saved feedback quality, complete-evaluation latency, weighted persistence, idempotency, progression safety, and actual session-completion integration remain unverified for 7B.
2. Current available RAM is too low for the evaluator benchmark’s 4096-token context without crossing the 512 MiB safety floor. The 512-token smoke configuration is not suitable evidence for a full rubric assessment.
3. Qwen 3B remains an imperfect fallback: it has run-to-run coverage instability and a documented semantic explanation defect. Keep the existing partial/unavailable report states visible; do not label the system’s current full-hearing evaluator quality as accepted.
4. The prior 3B summary does not retain a full individual-criterion matrix, so no criterion-level 3B-versus-7B claim is available.

## Beginner-friendly viva explanation

| Topic | English | Roman Urdu |
| --- | --- | --- |
| Separate AI models | Courtly can route evaluation to a separate model while keeping the Judge, Counsel, Witness, and Client on the courtroom model. | Courtly evaluation ko alag model par bhej sakta hai, jabke Judge, Counsel, Witness aur Client courtroom model par rehte hain. |
| 3B versus 7B | “B” means billions of parameters. 7B has more learned weights than 3B, but more weights also need more memory and do not guarantee better answers. | “B” ka matlab billions of parameters hai. 7B mein 3B se zyada learned weights hain, lekin zyada weights ko zyada memory chahiye aur behtar jawab ki guarantee nahi hoti. |
| Local inference | Ollama runs the model on the laptop and sends the prompt to the local service instead of a hosted AI API. | Ollama model ko laptop par chalata hai aur prompt local service ko bhejta hai, hosted AI API ko nahi. |
| Quantization | Q4_K_M stores weights in a lower-precision format to reduce model size and memory, with possible quality trade-offs. | Q4_K_M weights ko kam precision mein rakhta hai taa-ke model chhota ho aur kam memory le; quality mein trade-off ho sakta hai. |
| CPU/GPU offloading | When the model is too large for VRAM, Ollama places some layers on the GPU and some in system RAM/CPU. This run showed roughly half on each. | Jab model VRAM se bara ho, Ollama kuch layers GPU aur kuch system RAM/CPU par rakhta hai. Is run mein taqreeban aadha har taraf tha. |
| Evaluation reliability | A good report needs valid scores and explanations that match actual student speech; valid JSON alone is not enough. | Achhi report ke liye sahi scores aur aisi explanations chahiye jo student ki asli baat se milti hon; sirf valid JSON kaafi nahi. |
| Evidence grounding | The backend checks that an evidence quote comes from saved student speech, then the reviewer still checks whether the explanation follows from that sentence. | Backend check karta hai ke evidence quote saved student speech se hai; phir bhi dekhna hota hai ke explanation us jumlay se waqai nikalti hai. |
| Model benchmarking | Both models should receive the same frozen transcripts and rubric; then compare coverage, grounding, consistency, and latency. | Dono models ko wahi fixed transcripts aur rubric dena chahiye; phir coverage, evidence grounding, consistency aur latency compare hoti hai. |
| Larger is not automatically better | A larger model may reason better, but if it cannot complete the evaluation safely or consistently on the laptop, it is not ready to deploy there. | Bara model shayad behtar reasoning kare, lekin agar laptop par safely ya consistently evaluation mukammal na kar sake to deployment ke liye ready nahi. |

**Final verdict: C — RETAIN 3B DUE TO MEASURED LIMITATIONS.** Keep the present evaluator routing and honest partial-report safeguards. Reconsider 7B only after a supported resource configuration can complete the frozen evaluation benchmark and the real disposable-database HTTP integration without memory pressure.

