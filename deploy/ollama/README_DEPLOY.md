# Courtly — deploy the fine-tuned models to local Ollama

Verified adapters (do not confuse with base or experimental copies):

| Model | Adapter SHA-256 | Base |
|---|---|---|
| `courtly-simulation-3b` | `fb24aeb8763f12f4476d6cb08783cc22f0673792500201b1ae3220fd0806a517` | `Qwen/Qwen2.5-3B-Instruct` (Ollama `qwen2.5:3b`) |
| `courtly-evaluator-7b` | `8ba1919a1e7ca8c6d4fd420007d79cb9c40af9eacd4c1a039786ee8d26abd2b3` | `Qwen/Qwen2.5-7B-Instruct` (Ollama `qwen2.5:7b`) |

## 1. Produce the GGUF (on Kaggle — never download 15 GB locally)
Run the two kernels in `kaggle/conversion/` (adapters uploaded as the private datasets
`hajrashahbaz/courtly-eval-7b-adapter` and `hajrashahbaz/courtly-sim-3b-adapter`). Download
from each kernel's Output tab: `*-lora-f16.gguf`, `*-manifest.json`, `*.sha256`.

## 2. Verify the download before deploying
```
sha256sum -c courtly-evaluator-7b.sha256      # must match the manifest produced on Kaggle
```

## 3. Create the Ollama model identities (keep base for rollback)
```
cd deploy/ollama
ollama create courtly-evaluator-7b  -f courtly-evaluator-7b.Modelfile
ollama create courtly-simulation-3b -f courtly-simulation-3b.Modelfile
ollama list        # courtly-*, qwen2.5:3b and qwen2.5:7b all present
```

## 4. Confirm the deployed identity is adapter-derived (not base)
Ask a prompt the base answers differently and confirm the fine-tuned contract/behaviour;
compare against the Kaggle `*-adapter-benchmark.json`. Do NOT accept a base substitution.

## 5. Wire into Courtly (evaluator-only 7B; simulation 3B stays separate)
In `backend/.env` (non-production profile), evaluator-only endpoint — its own key, never the shared one:
```
EVALUATOR_MODE=criterion_7b
LLM_EVALUATOR_PROVIDER=ollama
LLM_EVALUATOR_BASE_URL=http://127.0.0.1:11434/v1
LLM_EVALUATOR_API_KEY=ollama
LLM_EVALUATOR_MODEL=courtly-evaluator-7b
```
Courtroom simulation on the fine-tuned 3B (Judge/Opposing Counsel/Witness/Client):
```
LLM_MODEL=courtly-simulation-3b
```
Restart the stack with the existing presentation launcher.

### Memory note (4 GB VRAM)
7B evaluation ran ~17 s/item against the base `qwen2.5:7b` here; evaluation is not real-time.
Avoid keeping 7B and 3B both resident if VRAM is tight — Ollama unloads idle models
(`OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=0` to force).

## 6. Rollback (instant, non-destructive)
```
# revert .env: EVALUATOR_MODE=legacy ; LLM_MODEL=qwen2.5:3b ; remove LLM_EVALUATOR_* ; restart.
# the base models were never removed, so this fully restores the prior working config.
ollama rm courtly-evaluator-7b courtly-simulation-3b   # optional; only removes the fine-tuned identities
```

## 7. Acceptance before trusting scores
Run `scripts/accept_evaluator.py` (points at `courtly-evaluator-7b`) over full transcripts.
Keep `EVALUATOR_MODE=legacy` for official progression/certificates until the 90/55/15 anchors
are calibrated against human-reviewed hearings.
