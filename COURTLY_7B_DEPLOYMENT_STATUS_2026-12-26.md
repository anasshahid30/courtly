# Courtly — 7B Evaluator Deployment Status (2026-12-26)

**Scope:** Resume the fine-tuned Qwen2.5-7B evaluator deployment on Kaggle GPU and integrate it
into Courtly. No retraining, no local 7B inference, no CPU fallback, no fabricated results.

## Bottom line

The deployment is **blocked by Kaggle GPU availability**, not by any code or config defect.
Everything on the Courtly side is verified ready to connect the moment a GPU session starts.
No fabricated "newly measured" results are reported here.

## 1. Precise blocker (verified live, this session)

Kaggle notebook `hajrashahbaz/serve-7b-adapter` is **queued, not running**:

- Notebook state: *"Session is starting…"* / *"Cell execution is queued"*
- `Waiting for the next available notebook. Your position in the queue is 761.`

Free-tier GPU is saturated. Per instructions, I did **not** burn quota or start a duplicate
session. The serving kernel must reach an allocated GPU before any live load/endpoint step can run.

## 2. Recovered deployment state

- Confirmed architecture (from `COURTLY_7B_LIVE_DEPLOYMENT_FINAL_REPORT.md`, Dec 25):
  - 3B `courtly-simulation-3b` → local Ollama (`http://127.0.0.1:11434/v1`) → Judge/Counsel/Witness/Client.
  - 7B `courtly-evaluator-7b` (Qwen2.5-7B-Instruct NF4 + fp16 LoRA) → Kaggle T4 only → evaluator.
- Reference benchmark (NOT re-measured here): accuracy 93.75%, macro-F1 ≈ 0.937, schema 100%.
- Serving notebook already uses the memory-efficient fix: base weights load from the **local
  Kaggle model mount** (`/kaggle/input/.../qwen2.5/.../7b-instruct/1`), not a 15 GB HF re-download —
  this is what resolved the earlier ~2 h / 302–339-step stall.

## 3. Backend integration — verified ready (no GPU needed)

- `backend/app/core/llm/factory.py`: `agent="evaluator"` resolves to `LLM_EVALUATOR_*`; a separate
  evaluator endpoint/provider **must** carry its own `LLM_EVALUATOR_API_KEY` or configuration is
  refused — **no silent fallback** to the 3B across the endpoint boundary.
- Current safe default: `backend/.env` has `EVALUATOR_MODE=legacy` and **no** `LLM_EVALUATOR_*`
  set (the cloudflared URL changes every session, so stale values are intentionally absent).
- One-command reconnect script present: `scripts/configure-evaluator-endpoint.ps1` (idempotent
  upsert of the 4 keys, backend restart, live probe, `-Activate` flips to `criterion_7b` **only if
  the probe passes**). Probe: `scripts/verify_evaluator_endpoint.py`.

## 4. The "79%" hearing — which model, and how (answered)

Queried `courtly_demo.db`:

- `assessment_method` distinct counts: **`legacy` = 96 rows**, `criterion_classification_7b` = 16 rows.
- The 16 `criterion_classification_7b` rows are the **Dec 25 live-verification** probes (2×8), the only
  time the 7B ever persisted to this DB.
- **Your recent hearing (session 86, EARLY_COMPLETED) was scored by the `legacy` evaluator**, not the
  7B — expected, because `EVALUATOR_MODE=legacy`. Only 2 of 8 criteria had enough evidence to assess
  (`radical_clarity`=75, `unshakable_credibility`=85); the other 6 honestly `not_assessed`. The ~79%
  overall is the aggregate of those two assessed criteria. **No 3B/legacy result was ever mislabeled
  as 7B**, and no official mark was silently substituted.

## 5. Exact reconnection procedure (when a GPU frees up)

1. In the Kaggle notebook (page already open), ensure **Accelerator = GPU T4 ×2** and **Internet = On**,
   and that the `EVALUATOR_API_KEY` Kaggle Secret is attached. Click **Start session** and run all cells.
2. Wait for the last cell to print the `https://<sub>.trycloudflare.com` tunnel URL and
   `Serving NF4 adapter... keep this cell running`. Leave that cell running.
3. On the laptop, from the repo root, with the real key already in the `EVALUATOR_API_KEY` Kaggle
   Secret (never pasted into chat), run **one** command:
   ```powershell
   .\scripts\configure-evaluator-endpoint.ps1 -Url https://<sub>.trycloudflare.com -Activate
   ```
   This writes `LLM_EVALUATOR_PROVIDER=openai_compatible`, `LLM_EVALUATOR_BASE_URL=.../v1`,
   `LLM_EVALUATOR_MODEL=courtly-evaluator-7b`, restarts the backend, runs the live probe, and only
   flips `EVALUATOR_MODE=criterion_7b` if the probe passes (else it reverts to `legacy`).
   - `LLM_EVALUATOR_API_KEY` must already be present in `backend/.env` (the script never touches it).
4. Run a substantive hearing and open the performance report; confirm provenance
   `assessment_method=criterion_classification_7b` on the persisted rows.

## 6. Failure handling (already enforced by design)

If the Kaggle session expires: the 3B courtroom keeps running; the evaluator factory refuses to
cross the endpoint boundary without its own key (no silent 3B substitution for official marks); the
transcript persists; re-run step 5 to reconnect and re-evaluate.

## Remaining limitation

Live GPU allocation is external and cannot be forced. The live load-duration, VRAM, latency and a
fresh end-to-end application assessment can only be captured once the queued session is allocated a GPU.
