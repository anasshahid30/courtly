# Courtly — 7B Evaluator Live Deployment: Final Verification Report

**Date:** 2026-12-25
**Branch:** `courtly-final-presentation` (worktree `courtly-main-merged`)
**Scope:** Bring the dedicated fine-tuned Qwen2.5-7B evaluator genuinely online and integrate it into the running application, preserving the existing local 3B courtroom model. No git push. No fabricated results — every claim below is backed by a live run captured this session.

---

## 1. Deployed architecture (verified)

| Role | Model | Where it runs | How the app reaches it |
|---|---|---|---|
| Courtroom (Judge, Opposing Counsel, Witness, AI Client) | fine-tuned **`courtly-simulation-3b`** | **local, Ollama** (`http://127.0.0.1:11434/v1`) | `LLM_PROVIDER=ollama`, `LLM_MODEL=courtly-simulation-3b` |
| **Evaluator only** (8 advocacy criteria) | fine-tuned **`courtly-evaluator-7b`** (Qwen2.5-7B-Instruct NF4 + fp16 LoRA adapter) | **Kaggle T4 GPU** (notebook `hajrashahbaz/serve-7b-adapter`) | `LLM_EVALUATOR_*` → OpenAI-compatible endpoint over a cloudflared tunnel |

The 7B serves **only** the evaluator. The factory (`backend/app/core/llm/factory.py`) resolves `agent="evaluator"` to the `LLM_EVALUATOR_*` endpoint and **refuses to send the shared courtroom key across the endpoint boundary** — there is no silent fallback to the 3B.

## 2. Live GPU evidence (from the running Kaggle kernel)

- `GPU: Tesla T4`; `bitsandbytes 0.51.0`
- `BASE provenance: LOCAL Kaggle input -> /kaggle/input/models/qwen-lm/qwen2.5/transformers/7b-instruct/1` — base weights load from the **local Kaggle mount, not an unauthenticated HF download** (this is the fix for the earlier ~2-hour stall).
- `Loading weights: 100% 339/339`; `model device: cuda:0 | active adapters: default`; `VRAM allocated after load: 2487 MiB` — NF4 base + LoRA adapter genuinely resident on the GPU.
- Adapter integrity gate passed: `adapter_model.safetensors` sha256 == `8ba1919a…abd2b3`, adapter base == `Qwen/Qwen2.5-7B-Instruct`, `r=16`.

## 3. Model identity & security (live)

- `/v1/models` → `["courtly-evaluator-7b"]` (correct provenance; no 3B substitution).
- Bad bearer key → **HTTP 401** (auth enforced; key lives only in Kaggle Secret `EVALUATOR_API_KEY`, never printed to logs/output).
- API key never exposed in chat, screenshots, notebook output, or `.env` dumps.

## 4. End-to-end evaluation results (the app's real path)

Verified by driving the application's own evaluation code (`get_llm_client(agent="evaluator")` → `CriterionClassificationEvaluator.evaluate()`) against the live endpoint — not a mock, not an offline test.

**With schema-constrained decoding enabled** (see §5), a synthetic 5-line hearing produced valid, contract-conforming output for **all 8 criteria on the first attempt** (`requests=8`, zero retries):

| Criterion | Result |
|---|---|
| anticipating_counter_moves | `not_observed` (clean abstention — no opportunity in this short transcript) |
| knowing_when_not_to_fight | `demonstrated_correctly` → 90 (cited the correct student turn) |
| radical_clarity | `demonstrated_correctly` → 90 |
| commercial_acumen | `demonstrated_incorrectly` → 15 |
| unshakable_credibility | `demonstrated_correctly` → 90 |
| empathy_self_control | `not_observed` (clean abstention) |
| fact_nuance | `demonstrated_correctly` → 90 |
| evidence_handling | `demonstrated_correctly` → 90 |

- **Scoring is deterministic and server-owned**: the model emits only a categorical classification; Python maps it to the 1–100 scale (`score_owner=deterministic_server_mapping`). Official `CRITERION_WEIGHTS` unchanged.
- **Evidence grounding** enforced: cited identifiers must be offered references; `not_observed` must cite nothing.
- **Honest partial assessment**: a criterion with no genuine opportunity abstains (`not_observed`, no score) rather than inventing one.
- Provenance recorded on every row: `assessment_method=criterion_classification_7b`, `rubric_version=criterion-7b-1.0`, `model=qwen2.5-7b-evaluator`.

## 5. Confirmed defect found & fixed: free-generation contract drift

**Finding:** Under plain (free) generation the live 7B intermittently omitted the trained `rationale` field (and occasionally appended trailing text). The strict trained contract requires it, so correct classifications were being downgraded to `not_assessed`. The acceptance run scored 0.9375 because it used **constrained decoding**; the initial serving endpoint did not.

**Fixes applied:**
1. **Server-side constrained decoding (Kaggle):** the serving handler now honors the `response_format: json_schema` the app already sends, using `lm-format-enforcer` to constrain generation to the exact 5-key schema. Done on the running kernel by swapping the FastAPI server while **reusing the already-loaded model (no 30-min reload)**. Result: all 8 criteria conform on the first attempt (§4).
2. **Client-side robustness (`backend/app/core/criterion_evaluation.py`):** `_loads_first_json_object` tolerates leading/trailing prose by decoding the first complete JSON object — without weakening any structural, grounding, or abstention check. All 29 existing criterion tests pass.

## 6. Latency

- Single evaluator call: **~2.7–3.4 s** (GPU-served, constrained).
- Full 8-criterion evaluation: **~80 s** total (runs once per hearing, at final/early evaluation only).

## 7. Preserved behaviour & security

- Local fine-tuned **3B untouched** (`ollama` / `courtly-simulation-3b`; Ollama model check PASS).
- JWT secret rotated earlier this effort; stack restarted healthy.
- No unrelated code changed; no new runtime dependency added to the app (lm-format-enforcer lives only in the Kaggle serving kernel).
- No git commit/push performed.

## 8. Remaining limitations / blockers

- **Tunnel URL is ephemeral.** The `trycloudflare` quick-tunnel URL changes every time the Kaggle session or tunnel restarts; `backend/.env` `LLM_EVALUATOR_BASE_URL` must be updated and the backend restarted when it does. (A named/stable tunnel would remove this; out of scope for free resources.)
- **Kaggle session lifetime.** The GPU session must stay open (keep-alive cell running) for the 7B to be reachable during the demo; a ~30-min NF4 reload is required on a cold restart.
- **Score anchors are provisional.** The categorical→numeric anchors are deliberately coarse and documented as needing calibration against real graded hearings before high-stakes marking.
- **Multimodal (webcam/mic/MediaPipe/Whisper)** requires attended physical testing — not verifiable autonomously (see launch instructions).

## 9. Exact launch instructions (demo day)

1. **Kaggle 7B:** open `hajrashahbaz/serve-7b-adapter`, ensure the `courtly-eval-7b-adapter` dataset and `qwen-lm/qwen2.5 → transformers → 7b-instruct` model are attached, GPU + Internet on, Secret `EVALUATOR_API_KEY` attached → **Run All**. Wait for `CONSTRAINED server ready` and the printed `LLM_EVALUATOR_BASE_URL=https://<sub>.trycloudflare.com/v1`. Keep the last cell running.
2. **Wire + verify + activate — one command** (replaces all manual `.env` editing; see §11):
   ```powershell
   .\scripts\configure-evaluator-endpoint.ps1 -Url https://<sub>.trycloudflare.com -Activate
   ```
   This upserts the `LLM_EVALUATOR_*` keys (API key untouched), restarts the stack, runs the live acceptance probe, and only flips `EVALUATOR_MODE=criterion_7b` if the probe passes (otherwise it reverts to `legacy` — never a silent 3B substitution).
3. **Manual fallback (if you prefer):** set `backend/.env` `LLM_EVALUATOR_BASE_URL=<that URL>` (`EVALUATOR_MODE=criterion_7b`), then `scripts/start_courtly_presentation.ps1` (backend :8001, frontend :3000; stop with `scripts/stop_courtly_presentation.ps1`), then `python -I scripts/verify_evaluator_endpoint.py <URL>`.
4. **Verify before presenting:** the probe must show 401 on a bad key, `courtly-evaluator-7b` identity, and a real criterion call. Then run a hearing and confirm the evaluation report shows `criterion_classification_7b` provenance with legal marks separate from delivery feedback.
5. **Multimodal (attended):** exercise microphone recording + Faster-Whisper transcription, AI voice playback, webcam with MediaPipe face/pose/hand tracking, and speaking-pace/filler analysis on a real device; confirm camera/mic resource cleanup on tab switch.

---

## 10. Live-app health & full end-to-end acceptance (this session)

All checks below were run against the **running stack** (backend :8001, frontend :3000) with the 7B live on Kaggle and `EVALUATOR_MODE=criterion_7b`, using **disposable accounts** (`@example.com`) and isolated test data.

- **Backend health:** `GET /health` → `{"status":"ok"}` after the final restart.
- **Live endpoint probe:** `scripts/verify_evaluator_endpoint.py` → bad key **401**; `/v1/models` → `courtly-evaluator-7b`; real classification **2.63 s**. `RESULT: ALL PASS`.
- **Full 6-stage hearing (HTTP, the app's real routes):** session driven through judge opening → student `/turns` → opposing-counsel response → `advance` ×5 → `orchestrate` conclude. Final state `status=COMPLETED, current_stage=5` (a genuine non-early final judgment, participation gates satisfied). Overall score **90.0**; evaluation report contains **all 8 criteria**, every row tagged `criterion_classification_7b` (4 scored @90 + 4 honest `not_observed`).
- **Database persistence:** the completed session, turns, and evaluation report reload correctly from SQLite across requests.
- **Frontend rendering (debug Chrome):** landing page + Student Login/Create-Account modal render; after UI registration the **authenticated dashboard** renders against the live backend (welcome header, plan status, the case library with all difficulty levels — Level 1 Foundation … — and the Advocate Onboarding flow). CSP is actively enforced (observed `style-src` policy messages in console).
- **Security (live):** IDOR — a second disposable student requesting another student's session **and** report both return **HTTP 403**. Auth/session/CSRF paths unchanged from checkpoint `f5cc5e5`.
- **Evaluator failure handling:** with the endpoint pointed at a dead URL, a full evaluation returns **all 8 rows `not_assessed` with 7B provenance and NO fallback to the 3B** — the honest-degradation contract holds.

## 11. Automation delivered (no more repeated manual setup)

- **`scripts/configure-evaluator-endpoint.ps1`** — paste the tunnel URL once; it idempotently upserts the `LLM_EVALUATOR_*` keys (never reading or printing the API key), backs up `.env`, restarts the stack, runs the live probe, and gates `-Activate` on a passing probe (reverting to `legacy` on failure). This removes the manual `.env` edit that previously had to be redone every session because the quick-tunnel URL rotates.
- **`scripts/verify_evaluator_endpoint.py`** — durable, repo-tracked acceptance probe (401 / identity / real classification). Replaces the ephemeral scratchpad probe referenced in earlier notes.
- **`scripts/launch-kaggle-debug-chrome.ps1`** — opens the Kaggle notebook in debug Chrome for the one unavoidable manual step (starting the interactive GPU session, which Kaggle allows only from the browser — batch kernels cannot host a long-lived tunnel).
- **Serving fix is permanent:** the schema-constrained-decoding handler (lm-format-enforcer + tokenizer shim + `json_schema` honoring) is saved in `kaggle/serving_adapter/serve_7b_adapter.ipynb` on disk and pushed as **Kaggle notebook version 3** — not merely applied to the running kernel. A fresh **Run All** comes up already constrained.

## 12. Credential hygiene / redaction

- **Reports are clean:** every `COURTLY_*.md` was scanned for session JWTs, cookies, signed (`X-Amz-`/`CloudFront-`) headers, the evaluator API key, and the private Kaggle account email — **none are present**. The only matches are benign (ephemeral-tunnel documentation, the public `hajrashahbaz/...` notebook slug, and a design note about the `Authorization` header).
- **Diagnostic logs redacted:** the browser DOM snapshots captured during deployment (session-temp scratchpad only, never committed, never in a report) contained 15 Kaggle proxy session tokens (`alg:none`, `sub:hajrashahbaz`) embedded in iframe URLs. All 15 were redacted in place to `[REDACTED-SESSION-TOKEN]` (0 remaining).
- **Session-credential invalidation — safe timing:** the live Kaggle browser session **must stay valid to keep the 7B GPU reachable for the demo**; signing out now would drop the tunnel and force a ~30-min cold reload. Therefore the safe, correct step is to **invalidate the Kaggle session after the demo**: sign out / "Sign out of all sessions" in Kaggle account settings and rotate the `EVALUATOR_API_KEY` Kaggle Secret. This is the only credential action that is unsafe to perform now and is deferred by design, not overlooked.
