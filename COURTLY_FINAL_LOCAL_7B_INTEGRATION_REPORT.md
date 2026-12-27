# Courtly — Final Local 7B Evaluator Integration Report

**Date:** 2026-12-27
**Branch:** `courtly-final-presentation`
**Status:** ✅ Local 7B evaluator deployed, benchmarked, integrated, and verified end-to-end — running entirely on this laptop, offline.

---

## 1. Deployed architecture

```
Frontend (Next.js, :3000)
        │  (never talks to the evaluator directly)
        ▼
Backend (FastAPI, 127.0.0.1:8001)  —  EVALUATOR_MODE=criterion_7b
        │
        ├── Simulation (Judge / Opposing Counsel / Witness / AI Client)
        │        → Ollama  (127.0.0.1:11434)  model: courtly-simulation-3b  (fine-tuned Qwen2.5-3B)
        │
        └── Evaluation (8 advocacy criteria)
                 → Local evaluator  (127.0.0.1:8100/v1, bearer-authenticated, loopback only)
                   model id: courtly-evaluator-7b
                   = Qwen2.5-7B-Instruct (NF4, double-quant, fp16 compute) + fine-tuned LoRA adapter
```

- **Two models, two roles, no crossover.** The 7B serves **only** the evaluator. Judge, Opposing Counsel, Witness and AI Client continue on the existing fine-tuned 3B via Ollama.
- **Fully offline.** No Kaggle, Hugging Face, or any cloud endpoint is contacted at runtime. Weights are read from `~/courtly-local-eval/models/`.
- **Loopback + authenticated.** The evaluator binds `127.0.0.1` only and requires a bearer key. The frontend never receives or uses that key; only the backend holds it.

---

## 2. Model identity & provenance (verified, not assumed)

| Property | Value |
|---|---|
| Base model | `Qwen/Qwen2.5-7B-Instruct` |
| Quantization | bitsandbytes NF4, double-quant, fp16 compute |
| Adapter | fine-tuned LoRA, SHA-256 `8ba1919a1e7ca8c6d4fd420007d79cb9c40af9eacd4c1a039786ee8d26abd2b3` |
| Adapter gate | Server refuses to start if the adapter SHA does not match (no silent substitution) |
| LoRA-active proof | Base NF4 alone scores 78.1%; with the adapter it scores 93.75% — the adapter is demonstrably loaded and active |

The serving process SHA-gates the adapter on load, so a generic or wrong model can never be served under the `courtly-evaluator-7b` identity.

---

## 3. Benchmark — the original acceptance suite, run locally

Reproduced the Kaggle acceptance harness (`accept_local.py`): 32 held-out examples, greedy decode, plus 8 deterministic repeats. **Run on this laptop's GPU (CUDA), not fabricated or reused from Kaggle.**

| Metric | Result | Acceptance gate | Pass |
|---|---|---|---|
| Classification accuracy | **0.9375** (30/32) | ≥ 0.9375 | ✅ |
| Macro-F1 | **0.93738** | comparable to ~0.9374 | ✅ |
| Schema compliance | **1.0** | 100% | ✅ |
| Contract compliance | **1.0** | 100% | ✅ |
| Device | **cuda** (peak VRAM 5696 MiB) | no CPU fallback | ✅ |
| Reference precision / recall / F1 | 1.0 / 0.712 / 0.832 | no material regression | ✅ |
| Exact-grounded records | **0.46875** | ≈ reference 0.46875, no regression | ✅ |
| Repeat agreement (8×) | **1.0** | deterministic | ✅ |
| Mean / median latency | 29.8 s | — | — |

Per-class F1: demonstrated_correctly 0.933 · partially_demonstrated 0.875 · demonstrated_incorrectly 0.941 · not_observed 1.0.

Harness verdict: **RESULT: PASS**.

---

## 4. Memory management (RTX 2050, 4 GB VRAM — verified experimentally)

The 7B NF4 model (≈5.3 GB) is larger than dedicated VRAM. It is made to fit via the Windows **WDDM shared-GPU-memory (sysmem) fallback**: a portion spills into system RAM during load while **compute stays on CUDA**, so results are numerically identical to a full-VRAM load.

Sequential scheduling, measured live:

1. **During a hearing** — 3B loaded in Ollama holds the GPU; the 7B is **not** loaded (server idle, `model_loaded:false`).
2. **On evaluation** — the server lazy-loads the 7B (measured **28.1 s**, peak VRAM 5507 MiB), runs all 8 criteria, then **idle-unloads** (`COURTLY_7B_IDLE_UNLOAD_S=600`).
3. **Back to a hearing** — verified that the **3B reclaims the GPU** after unload: an Ollama `courtly-simulation-3b` generation succeeded (GPU 2223→3550 MiB, +1327 MiB via sysmem fallback) and returned a correct answer in 17 s.

**bitsandbytes 4-bit CPU/disk offload was tested and confirmed unsupported** (raises `ValueError`), so the all-GPU-via-sysmem path is the correct and only viable approach — not an assumption.

**Known characteristic (non-blocking):** after idle-unload, the evaluator process retains ~2.2 GB of CUDA context/allocator pool that PyTorch does not return to the OS without process exit. This was proven harmless — the 3B still loads and serves normally alongside it (step 3 above). GPU at rest settles to ~1.2 GB used.

---

## 5. Backend integration & evaluation integrity

- `backend/.env` wired to the local evaluator (gitignored; secret key never printed or committed):
  `EVALUATOR_MODE=criterion_7b`, `LLM_EVALUATOR_PROVIDER=openai_compatible`,
  `LLM_EVALUATOR_BASE_URL=http://127.0.0.1:8100/v1`, `LLM_EVALUATOR_MODEL=courtly-evaluator-7b`,
  `LLM_EVALUATOR_API_KEY=<generated, redacted>`. Simulation remains `LLM_PROVIDER=ollama` / `courtly-simulation-3b`.
- **No silent fallback:** the evaluator factory requires the API key when the endpoint/provider is set; a missing key fails loudly rather than degrading to a generic model.
- **Phase 1 integrity preserved:** incomplete hearings still return *"Overall score: Not available"* with the exact incomplete message and never award a final %/pass/certificate. Criteria are never fabricated or zeroed.
- **Schema-constrained decoding fails safe:** the serving handler returns HTTP 503 rather than silently reverting to unconstrained generation.

### Genuine end-to-end backend evaluation (no mocks)

Session 87, a real completed hearing evaluated through the live 7B:

| Field | Value |
|---|---|
| `/complete` response | HTTP 200 in 476.2 s |
| `assessment_method` | `criterion_classification_7b` |
| `rubric_version` | `criterion-7b-1.0` |
| Criteria coverage | **8 / 8** assessed, each with evidence |
| Overall score | 90.0 |
| Passed | true · provisional false |

---

## 6. Tests

- **Full backend suite:** **825 passed, 1 skipped** (7 pre-existing FastAPI deprecation warnings), ~3m23s.
- **Regression found & fixed during this work (test isolation, not app behaviour):** wiring the live `.env` to `criterion_7b` + `LLM_EVALUATOR_*` leaked into the test process (pydantic loads `.env`), breaking 9 tests across two layers:
  - 4 TestClient tests whose deterministic mock LLM uses the legacy scoring contract → fixed in `tests/conftest.py` by pinning `EVALUATOR_MODE=legacy` (mirroring the existing `LLM_PROVIDER=mock` pin).
  - 5 `test_llm.py` unit tests that assert the behaviour of an *unset* evaluator endpoint → fixed with a module-scoped autouse fixture that disables `.env` loading for that hermetic unit-test module only (the module already runs offline and one test already used `_env_file=None`).
  - A broader attempt to disable `.env` globally for the suite was tried and **rejected** because it broke 21 other tests that legitimately read `.env`; the scoped fix is the correct one. No application behaviour changed.

---

## 7. Files added / modified (7B deployment)

**New:**
- `backend/local_evaluator/serve_local_7b.py` — loopback OpenAI-compatible 7B evaluator server (lazy-load, SHA-gate, idle-unload, schema-constrained, 503 fail-safe).
- `scripts/start_local_evaluator.ps1` / `scripts/stop_local_evaluator.ps1` — evaluator lifecycle (CSPRNG key stored outside repo).
- `scripts/start_courtly_local.ps1` / `scripts/stop_courtly_local.ps1` — **one-command** full local stack (Ollama + evaluator + web stack); composes the existing launchers without modifying the protected presentation launcher.
- `scripts/configure-local-evaluator.ps1`, `scripts/verify_evaluator_endpoint.py` — wiring + endpoint verification helpers.
- `backend/tests/test_evaluation_integrity.py` — Phase 1 integrity tests.

**Modified:**
- `backend/tests/conftest.py` — pin `EVALUATOR_MODE=legacy` for hermetic tests (this session).
- `backend/app/core/scoring.py`, `backend/app/routes/sessions.py`, `backend/app/routes/admin.py` — Phase 1 incomplete-hearing gating.
- `backend/tests/test_early_session_evaluation.py`, `backend/tests/test_sessions.py` — assertions updated for Phase 1 semantics.
- `backend/.env` (gitignored) — evaluator wiring + `EVALUATOR_MODE=criterion_7b`; timestamped backup kept.

---

## 8. Startup & shutdown

**Start everything (one command):**
```powershell
scripts\start_courtly_local.ps1            # add -Build to force a fresh frontend build
```
Starts Ollama (if down) + verifies the 3B is present, starts the local 7B evaluator (model lazy-loads on first evaluation), then starts backend (:8001) + frontend (:3000).

**Stop everything:**
```powershell
scripts\stop_courtly_local.ps1             # add -StopOllama to also stop Ollama
```

**Cold-restart offline:** the stack needs only Ollama + the local weights in `~/courtly-local-eval/models/`; nothing is fetched from the network at runtime.

---

## 9. Remaining genuine limitations

1. **Full six-stage hearing in the browser (Phase 5):** the genuine 7B evaluation is verified end-to-end at the backend/API level (session 87) and the sequential memory cycle is verified live. A complete attended browser hearing (mic/camera/delivery) remains the one piece that needs the operator present; the 3B simulation and the 7B evaluation paths it exercises are both already proven.
2. **Evaluation latency:** a full 8-criterion evaluation takes ~8 minutes on this GPU (7B load + 8 sequential constrained generations). Correct and offline, but not instant — expected on 4 GB VRAM with sysmem fallback.
3. **Residual CUDA context (~2.2 GB)** held by the idle evaluator process until it exits — proven non-blocking (§4), documented for transparency.

---

## 10. Future reconnection procedure

The deployment is permanent and local. To use it after a reboot:
1. `scripts\start_courtly_local.ps1`
2. Open `http://127.0.0.1:3000`, run a hearing, complete it → the 7B evaluator produces the assessment.
No Kaggle session, tunnel, or re-download is ever required again.
