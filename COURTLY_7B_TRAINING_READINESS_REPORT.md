# COURTLY — 7B TRAINING READINESS REPORT

**Date:** 2026-12-23
**Preserves:** application checkpoint `52ae081` on `courtly-final-presentation`; the working Qwen 3B configuration.
**Restrictions honoured:** no GPU execution, no application behaviour change, no model activation, no deletion/consolidation of adapters, no Git push, no fabricated metrics, no repeated filesystem recovery loops. All Kaggle access was read-only (`kernels list/pull/output`, `datasets list`); no notebook was restarted.

> **Framing correction (carried from the prior report):** the absence of a *recoverable* trained 7B adapter is **not** a claim that dedicated 7B training never happened. This report shows a real 7B QLoRA pipeline exists and was executed on Kaggle; only its output archive is unrecovered, so the resulting adapter is **unverified**, not non-existent.

---

## Task 1 — Final targeted recovery

### 1.1 Notebook sources recovered (`kaggle kernels pull`, source + metadata)
Pulled into `data/training/courtly_7b_recovery/src_*/` (gitignored): `notebook7e35984fd9` (V2.4 eval), `courtly-evaluator-v2-7b-constrained-pilot`, `courtly-evaluator-3b-vs-7b`, and `notebook{cd0e69191f, ffd7d0962f, cdf27dcb32, a14fcaa19e, b20501f74e}`.

### 1.2 Which notebook generates `courtly_7b_results.zip`
**`notebookcd0e69191f`** (last run 2026-12-22 11:57, GPU) and **`notebookcdf27dcb32`** (2026-12-22, GPU) both build the archive. Their embedded `train_kaggle.py` ends with:
```python
save_json(OUT/"manifest.json", files)          # per-file SHA-256 manifest
shutil.make_archive(str(ROOT/"courtly_7b_results"), "zip", OUT)
```
So `courtly_7b_results.zip` is the zipped `results/` directory of a **genuine QLoRA fine-tune of `Qwen/Qwen2.5-7B-Instruct`** (see Task 3). The `.sha256` sidecar (`37cce95a…`) is the whole-archive checksum of one specific completed run.

- **`courtly_7b_results.zip` remains unrecovered.** It is not on disk and not retrievable via `kaggle kernels output` (the five `notebook*` kernels return HTTP 404 for output listing; the constrained-pilot and 3b-vs-7b kernels expose only rendered-HTML logs). Its SHA-256 therefore **could not be verified** against `37cce95a788e786b2be2c6d3797762c686d41d112b63b8a1195f2e7036dbcf5a`.
- **Owned Kaggle datasets inspected** (`kaggle datasets list --mine`): none contains a 7B adapter or the results archive. Largest are `courtly-qlora-v2-adapter` (336 MB, the **3B** adapter), `courtly-phase-2d-1-private-evaluation-inputs` (114 MB), `courtly-evaluator-synthetic-benchmark-v1` (11 KB).
- **Browser Output-tab inspection** was **not available** in this non-interactive session (no authenticated browser). This is the one recovery avenue still open — see "Remaining steps."

### 1.3 Kernel metadata
`notebookcd0e69191f/cdf27dcb32` declare `enable_gpu: true`, no external `dataset_sources` (the dataset is embedded as base64 in the notebook itself). `courtly-evaluator-3b-vs-7b` attaches `courtly-evaluator-synthetic-benchmark-v1`.

---

## Task 2 — V2.4 audit (defensible baseline)

Source: recovered `notebook7e35984fd9.ipynb` + the local `courtly_v24/v24_outputs/` (metrics.json, benchmark.csv, raw_responses.jsonl, reference_diagnostics.csv, synthetic_fixtures.json, failure_analysis.json, runtime.json).

**What A, B, C actually represent.** They are **three evaluator *contract/prompt* variants evaluated over the same 24 synthetic cases** — **not** three advocacy criteria. From the notebook (`mapping = … if mode=='A' else …`; `schema(c, mode=='C')`; `context(c, mode!='A')`):
- **A** — legacy schema (`decision`, `case_record_refs`, `supporting_student_statement_ids`), no ID-namespace context.
- **B** — new ID-namespace schema (`student_turn_refs`/`document_refs`/`case_fact_refs`) with the case's enumerated IDs supplied in context.
- **C** — as B, plus the strictest opportunity-aware JSON-schema constraint (e.g. `maxItems: 0` forces empty reference arrays when there is no opportunity).

**Why B and C reached 100% complete-citation validity (A only 5.6%).** B/C present reference fields as typed ID namespaces with the valid IDs enumerated in context and constrained by schema, so emitted IDs matched the allowed set and the gold set. A's legacy schema allowed free-form field-path strings such as `established_facts[0]`, which the grader counts as invalid-namespace citations → near-total citation failure despite 100% JSON validity.

**What "citation validity" measures.** **Identifier correctness only** — membership of each reference in the case's provided ID list, plus exact set match against the gold references (`output_errors`: `v not in r["case"][key]` ⇒ invalid; `exact &= rs == gold`). It does **not** measure semantic support. `benchmark.csv` even carries a separate `semantic_support` column that is **left blank/uncomputed**, and the pipeline states outright: *"ID validity is not semantic grounding."*

**Does constrained decoding prevent invalid identifiers?** Partially. The JSON-schema/`lm-format-enforcer` constraint guarantees well-formed JSON, the 4-/5-label `classification` enum, array bounds, and the abstention shape. Combined with enumerated-ID context (B/C) it drove ID validity to 100%. But it does **not** guarantee semantic correctness, and mode A demonstrates that a looser contract still emits invalid citations. So constraint prevents *malformed/structurally-invalid* output and, when IDs are enumerated, *invalid identifiers* — but not a wrong-but-valid ID or a weak rationale.

**Ground-truth leakage.** None. The prompt is built from `{criterion, rule, **case}` (student statements, documents, facts); the reference `classification` and gold reference IDs (`target`) are **withheld** from model inputs in both the V2.4 `context()` and the pilot `messages()`. Inputs carry no label signal.

**Errors remaining despite schema compliance.** With JSON/schema at 100%, real quality gaps remain: overall label agreement ≈ **70.8%** (A 62.5%, B/C 75%), macro-F1 ≈ 0.50–0.60. The confusion pattern over-predicts `partially_demonstrated` (precision 0.42 / recall 0.83) and under-recalls `demonstrated_correctly` (recall 0.33). Mode A additionally fails citation grounding (17/18 missing required citations). These are genuine classification/grounding errors, not format errors.

**Are all eight criteria represented?** In **V2.4 — no.** The 24 cases are a narrow probe (case IDs like `EH…`) built to compare contract variants, not to cover the rubric. In the **`notebookcd0e69191f` pilot — yes** (see Task 3): all 8 criteria × 4 labels, enforced.

**Independence / representativeness.** **Weak.** Synthetic, single-author, 24 cases (V2.4); not human-reviewed; `semantic_support` uncomputed. It is a controlled contract/latency baseline, not a representative measure of real student advocacy.

**Defensible baseline statement.** *Stock `Qwen/Qwen2.5-7B-Instruct` under NF4 + constrained decoding, on a synthetic single-author 24-case probe, achieves 100% JSON/schema compliance, ~71% label agreement, and — under the strict ID-namespace contract (B/C) — 100% citation-**identifier** validity and 6/6 correct abstention, with ~6.7 s/item on dual T4. Citation **semantic** support and rubric coverage are unmeasured. This is the base-model ceiling the fine-tune must beat under identical conditions.*

---

## Task 3 — Dedicated 7B training readiness

**The sought `COURTLY_7B_QLORA_PILOT.ipynb` was located in substance** inside `notebookcd0e69191f` and **reconstructed** to `data/training/courtly_7b_pilot/COURTLY_7B_QLORA_PILOT.ipynb` (gitignored; 5 cells; valid nbformat; **not executed**). It bundles the recovered `build_pilot.py`, `evaluator_contract.py`, `train_kaggle.py`, `tests/test_contract.py`, and the `pilot/{train,validation,test}.jsonl` + `dataset_card.json`, and reuses the existing evaluator research rather than starting from scratch.

**Required capabilities — all already present in the recovered pipeline:**

| Requirement | Evidence in `train_kaggle.py` / contract |
|---|---|
| Qwen2.5-7B-Instruct | `MODEL="Qwen/Qwen2.5-7B-Instruct"` |
| NF4 quantization | `BitsAndBytesConfig(load_in_4bit, nf4, double_quant, fp16 compute)` |
| QLoRA SFT | `prepare_model_for_kbit_training` + `LoraConfig(r=16, α=32, drop=.05, 7 modules)`, 2 epochs, lr 1e-4, cosine, paged_adamw_8bit |
| All 8 advocacy criteria | `CRITERIA` (weights sum = 100); `validate()` requires every split cover all 8×4 |
| Evidence-grounded assessment | typed ID references (`student_turn_refs/document_refs/case_fact_refs`), membership-checked |
| Correct abstention | `not_observed` ⇒ all reference arrays empty, enforced in schema + scoring |
| Strict JSON output | fixed `FIELDS` contract + schema constraint; `schema_compliance`/`contract_compliance` metrics |
| Independent held-out eval | `test` split; group + **case-fingerprint** isolation across splits |
| Base vs fine-tuned, identical conditions | `benchmark(base,"base_nf4")` vs `benchmark(model,"adapter_nf4")`, same prompts + quantized base |
| Checkpoint recovery | `save_strategy="epoch"`, `save_total_limit=2`, `load_best_model_at_end`; OOM fallback 1024→768 |
| Persistent adapter + tokenizer | `model.save_pretrained(OUT/"adapter")` + `tok.save_pretrained(OUT/"adapter")` |
| Training logs + eval metrics | `training_history.json`, `*_metrics.json`, `loss_curve.png` |
| Downloadable archive + SHA-256 manifest | per-file `manifest.json` + `courtly_7b_results.zip` |

**Dataset validation (pure Python, no GPU — run now):** `evaluator_contract.validate()` on the pilot → **0 errors**.
- **Class balance:** train 24/24/24/24, validation 8/8/8/8, test 8/8/8/8 across the 4 labels.
- **Coverage:** all 8 criteria in every split.
- **Isolation:** `group_id` disjoint by construction (train `-01..03`, validation `-04`, test `-05`); cross-split **case-content fingerprint** check passes; unique IDs.
- **Evidence identifiers:** every gold `target` passes `output_errors` (valid `S/D/F` IDs, membership-checked, abstention shape correct).
- **Licensing / provenance:** `dataset_card.json` — *"original fictional authoring, no real students; private use authorized by requester; no external redistribution assumed."*

**Honest limitations (must not be glossed):**
1. **Scale & representativeness.** 160 rows, single author, synthetic; `dataset_card` itself notes *"common author and patterns limit independence."* Adequate for a *pilot*; **not** a production evaluator corpus.
2. **Annotation quality.** Gold labels are author-stipulated, **not human-reviewed** by independent annotators.
3. **Semantic grounding unmeasured.** Metrics score ID correctness, not whether the cited evidence actually supports the rationale.
4. **The last run's adapter is unverified** (Task 1) — readiness is to *(re)produce* a 7B adapter, not to ship an existing one.

---

## Task 4 — Endpoint security review (Phase 8F evaluator endpoint)

**Finding (must fix before any external evaluator endpoint is activated): credential cross-inheritance.**
In `backend/app/core/llm/factory.py` (commit `52ae081`), when the evaluator is redirected to a separate endpoint but **no** evaluator key is set, the API key falls back to the shared key and is sent to the new endpoint:
```python
if agent == "evaluator":
    if (cfg.LLM_EVALUATOR_PROVIDER or "").strip(): provider = ...
    if (cfg.LLM_EVALUATOR_BASE_URL or "").strip(): base_url = cfg.LLM_EVALUATOR_BASE_URL.strip()
    if (cfg.LLM_EVALUATOR_API_KEY or "").strip(): api_key = cfg.LLM_EVALUATOR_API_KEY
    # else: api_key stays = cfg.LLM_API_KEY  ← shared key sent to a DIFFERENT server
```
**Impact.** If `LLM_EVALUATOR_BASE_URL`/`LLM_EVALUATOR_PROVIDER` points at an external host (e.g. a hosted Kaggle/OpenAI-compatible 7B endpoint) while `LLM_EVALUATOR_API_KEY` is left unset, the shared `LLM_API_KEY` — which in a real deployment may be a genuine provider secret — is transmitted in the `Authorization: Bearer` header to that other server. A separate endpoint must never inherit another provider's credential.

**Necessary fix (documented, not implemented — no behaviour change this phase).** Require an explicit evaluator credential whenever the evaluator crosses an endpoint/provider boundary; refuse fail-open fallback:
```python
if agent == "evaluator":
    sep_endpoint = bool((cfg.LLM_EVALUATOR_BASE_URL or "").strip())
    sep_provider = bool((cfg.LLM_EVALUATOR_PROVIDER or "").strip())
    if (sep_endpoint or sep_provider) and not (cfg.LLM_EVALUATOR_API_KEY or "").strip():
        raise LLMConfigurationError(
            "A separate evaluator endpoint/provider is configured but LLM_EVALUATOR_API_KEY is not set. "
            "Refusing to send the shared LLM_API_KEY to a different endpoint.")
    # only then apply overrides; never fall back to the shared key across an endpoint boundary
```
Supporting hardening: keep the shared key only when base_url **and** provider are unchanged; when `describe_evaluator()` reports `uses_separate_endpoint`, assert `api_key_configured` came from `LLM_EVALUATOR_API_KEY`; and (optional) pin the evaluator client to HTTPS for non-loopback hosts. Add a test asserting the factory raises when a separate endpoint is set without its own key. **This fix must land before Task 3's fine-tuned 7B is served through the evaluator endpoint.**

---

## Readiness verdict

**READY to launch a genuine 7B QLoRA fine-tune — conditionally.** The full pipeline (model, NF4, QLoRA, 8-criteria contract, isolated balanced splits, baseline-vs-tuned eval, checkpointing, adapter/tokenizer export, SHA-256 archive) exists, is recovered, and its dataset passes contract validation with 0 errors. What blocks *trusting a result* is: (a) the previous run's archive is unrecovered/unverified, (b) the credential-inheritance security fix is not yet applied, and (c) the dataset is a small synthetic single-author pilot suitable for a pilot run, not a production evaluator.

## Exact remaining steps to launch genuine 7B QLoRA fine-tuning

1. **Recover/verify the prior archive first (no GPU).** Open the Kaggle **Output** tab of `notebookcd0e69191f` / `notebookcdf27dcb32` in an authenticated browser; if `courtly_7b_results.zip` is there, download and confirm `sha256 == 37cce95a…`. If it matches, the fine-tuned adapter already exists and only needs extraction — **re-training may be unnecessary.**
2. **If not recovered, re-run the pilot on Kaggle GPU** using `data/training/courtly_7b_pilot/COURTLY_7B_QLORA_PILOT.ipynb` (Save Version → Run All, GPU, **Save Output**, and export the results as a Kaggle **Dataset** so the archive is retrievable via CLI next time). No code changes needed to train.
3. **Apply the Task 4 security fix** to `factory.py` (+ test) before wiring any external 7B endpoint through `LLM_EVALUATOR_*`. Requires owner approval (it is an application change, excluded this phase).
4. **Verify the produced adapter** is 7B via tensor geometry (hidden 3584 / intermediate 18944 / 28 layers / KV 512) and that `base_vs_tuned` improves held-out agreement, macro-F1, and citation validity over the Task-2 base-7B ceiling under identical conditions.
5. **Before production**, scale/diversify the dataset and obtain independent human review and a semantic-grounding metric; keep the 3B evaluator as default until the 7B clears acceptance.
6. **Activate** only via the Phase 8F `LLM_EVALUATOR_PROVIDER/BASE_URL/API_KEY/MODEL` (and `EVALUATOR_MODE`) config — evaluator-only, Judge/Opposing-Counsel/Witness/AI-Client unchanged — after steps 1–5. Do not activate in this phase.

---

### Evidence locations (all gitignored; nothing committed)
- Recovered sources: `data/training/courtly_7b_recovery/src_*/`
- Decoded pipeline: `data/training/courtly_7b_recovery/decoded_cd0e69191f/`
- V2.4 outputs (pre-existing): `data/training/courtly_v24/v24_outputs/`
- Reconstructed pilot notebook: `data/training/courtly_7b_pilot/COURTLY_7B_QLORA_PILOT.ipynb`
