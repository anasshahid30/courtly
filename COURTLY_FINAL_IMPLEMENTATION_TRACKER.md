# COURTLY — Final Implementation Tracker

**Branch:** `courtly-final-presentation` · **Worktree:** `courtly-main-merged`
**Last updated:** 2026-12-27 (autonomous session)
**Author of this tracker:** automated implementation session (honest status — no fabricated completions)

---

## ⚠️ Scope honesty note (read first)

The master prompt (Phases 0–28) is a multi-week engineering program: five 1,500–3,000-word
case dossiers with *verified* Pakistani statute wording, a re-architected RAG pipeline with
*measured* Recall@K/MRR, PDF + QR certificate generation, a full async evaluation-job system,
a completed admin dashboard, 13 documentation files with Mermaid diagrams, and real-model E2E
testing across all five cases. **This cannot be genuinely completed in a single session.**

Per the master prompt's own requirements #16 (distinguish implemented vs verified vs physically
verified) and #17 (do not claim completion while essential functionality is unverified), this
tracker records the **real** state. Items not genuinely done this session are marked as such —
they are not reported as finished.

Classification legend:
- ✅ **Verified** — implemented *and* exercised this session (browser / API / test evidence noted)
- 🟢 **Implemented (unverified this session)** — code present & sound on inspection; not re-run here
- 🟡 **Partial** — present but incomplete against the master-prompt spec
- 🔴 **Missing** — not implemented
- ⛔ **Blocked** — needs external dependency / physical hardware / user action

---

## Phase 0 — Audit baseline

| Area | State | Evidence / note |
|---|---|---|
| Auth & authorization (JWT, Argon2id, roles, ownership) | 🟢 | Routers `auth`, `sessions`; `get_owned_session`; guest JWT `session_id` binding confirmed in session |
| Student dashboard (tabs) | ✅ | Logged in as real account `kent`; tabs Case Library/Hearing History/Progress/Performance/Certificates/Subscription/Profile verified present |
| Five difficulty levels + case identities | 🟢 | L1 Nova Systems, L2 Caldera, L3 Rahman/Elmwood, L4 Harborlink, L5 North Quay — present; Pro gating shown on L3–5 |
| Courtroom six-stage state machine | ✅ | Full real-3B 6-stage drive completed earlier (session 89): 0 submissions ✓ |
| Judge / Opposing Counsel / Witness / Client (3B) | ✅ | Real Ollama `courtly-simulation-3b`; browser submit→judge+counsel orchestration confirmed (session 85) |
| Judge procedural-reopening recovery (502 fix) | ✅ | Root-caused + fixed in `judge/service.py`; verified on real stuck session 88 + regression test added |
| Evidence admission / objections | 🟡 | Services present (`opposing_counsel`, witness recovery); full objection ruling→turn-restore flow not re-verified this session |
| Local 7B evaluator (NF4 + fp16 LoRA, CUDA, 127.0.0.1:8100) | ✅ | Deployed locally; backend criterion_7b eval produced 8/8 criteria (session 87); benchmark 0.9375 |
| Evaluation integrity gating (no premature official score) | ✅ | Phase-1 gating: incomplete hearing → "Overall score: Not available"; "End & evaluate" gated behind readiness |
| Microphone / Faster-Whisper | ⛔ | Pipeline wired; requires attended physical mic test (voice playback already confirmed by user) |
| Webcam / MediaPipe / delivery metrics | ⛔ | localStorage `presentation.analysis.v2` + `delivery.analysis.v1` keys populated for prior sessions; needs attended webcam test |
| AI voice playback | ✅ | User confirmed audible playback during attended test |
| Certificates (eligibility + PDF + QR) | 🟡 | Eligibility rules present; PDF/QR generation not verified this session |
| Subscriptions (Free/Pro, manual upgrade) | 🟢 | Routes present; admin approve/reject not re-verified this session |
| Admin dashboard / appeals / contact mgmt | 🟡 | Contact backend added this session; admin appeals/contact UI not fully verified |
| Legal RAG | 🟡 | Engine present; architecture not re-audited this session; **no measured Recall@K produced** |
| Case study dossiers (1.5–3k words each) | 🔴 | **Not created this session** — large net-new content task |
| Startup / shutdown scripts | 🟡 | See Phase 1 — robust but not idempotent on repeat start |
| Security controls (CSRF, CSP, CORS, rate-limit, prompt-injection) | 🟢 | Present from prior Phase 8S.2 hardening; not re-pentested this session |

**Regression baseline:** backend suite previously **826 passed, 1 skipped**. Re-run this session: _recorded in Phase 25 below._

---

## Phase 1 — Startup / shutdown reliability

**Scripts present:**
- `scripts/start_courtly_local.ps1` — one-command all-services launcher (Ollama → evaluator → backend+frontend)
- `scripts/stop_courtly_local.ps1`
- `scripts/start_courtly_presentation.ps1` / `scripts/stop_courtly_presentation.ps1` — backend+frontend only
- `scripts/start_local_evaluator.ps1` / `scripts/stop_local_evaluator.ps1`

**Strengths (verified by inspection):** port-ownership checks before binding; worker-PID identity
tied to launch by start-time ticks; owned-process state file scoped to this checkout; backend
`/api/v1/health` + frontend content gating; env overrides restored in `finally`.

**✅ FIXED & VERIFIED (2026-12-27):**

1. **Stale `$LASTEXITCODE` ("evaluator healthy, then startup error"):**
   - `start_local_evaluator.ps1` now does an explicit `exit 0` on the success path (previously it
     fell off the end, leaving a stale native exit code behind).
   - `start_courtly_local.ps1` no longer trusts `$LASTEXITCODE` from the `.ps1` call — it resets it
     and **probes `http://127.0.0.1:<port>/health` directly** to decide evaluator readiness, and
     ends with an explicit `exit 0` so the `.bat` wrapper's `ERRORLEVEL` is reliable.

2. **Idempotent startup + stale-state handling** in `start_courtly_presentation.ps1`:
   - If a prior `owned-processes.json` records a stack that is **alive (PID+path+start-time matched)
     and healthy on the expected ports**, the launcher now **reuses it** and returns (no throw).
   - If the recorded processes are **all dead** (crash / non-clean shutdown), it **clears the stale
     marker and cold-starts**.
   - It still **throws only on a genuine conflict** (different checkout, or a recorded process alive
     but unhealthy) and never terminates an unrelated process.

**Verification (presentation launcher, alternate ports 8011/3010, isolated DB copy, live app untouched):**
- Cycle 1: cold start → healthy (PIDs 31376/18576) → **idempotent re-run reused same PIDs, no throw** → clean stop, ports freed, state file removed.
- Cycle 2: cold start (PIDs 33036/8248) → clean stop, ports freed. ✅ **Two complete start/stop cycles.**
- Stale-state: planted a state file with dead PIDs → launcher printed *"Clearing a stale launcher state … (no recorded process is still alive)"* → cold-started successfully → clean stop. ✅
- All three modified scripts pass `[Parser]::ParseFile` (no syntax errors). Isolated test DB (a copy of real data) deleted afterward.

3. **✅ `START_COURTLY.bat` / `STOP_COURTLY.bat`** created at repo root (forward args; `STOP_COURTLY.bat -StopOllama` to also stop Ollama).

**Files modified:** `scripts/start_local_evaluator.ps1`, `scripts/start_courtly_local.ps1`,
`scripts/start_courtly_presentation.ps1`; **created:** `START_COURTLY.bat`, `STOP_COURTLY.bat`.

**✅ Update 2 — service ADOPTION of unowned-but-healthy services (fixed & verified on DEFAULT ports):**
The first idempotency fix only reused services recorded in `owned-processes.json`; a healthy Courtly
backend already running on 8001 *outside* that state still hit a port-conflict throw. The launcher now
resolves each service independently to exactly one action — **reuse** (launcher-owned, alive, healthy),
**adopt** (unowned but healthy Courtly service on the port — recorded `adopted=true`), **start** (port
free), or **throw** only when the port is held by something that is *not* a healthy Courtly service.
`stop_courtly_presentation.ps1` now **skips `adopted` entries** (never stops a process it only borrowed,
so an in-progress evaluation on an adopted backend is never interrupted). Preflight/build run only for
services actually being started.
- **Verified on the ACTUAL default ports 8001/3000** (not just alternate ports): (1) previously-running
  unowned backend+frontend → **adopt both, start nothing** [the reported bug]; (2) repeated startup →
  reuse; (3) stop → adopted services left running, app stayed healthy; (4) backend missing →
  **start backend + adopt frontend** (start-only-missing); (5) reuse owned backend + adopt frontend;
  (6) stop → owned backend stopped, adopted frontend left running; (7) stale state (dead PIDs) →
  ignored, cold-start backend + adopt frontend. App ended healthy (`/api/v1/health` = ok).
- Not run on default port: frontend *start-on-3000* (would require killing the user's running frontend);
  identical code path exercised by the alternate-port cold cycles. Also modified `stop_courtly_presentation.ps1`.

**Not exercised this session (documented, not claimed):** a full *local-stack* cold cycle via
`start_courtly_local.ps1` (would start a second global 7B evaluator, whose fixed-path pidfile would
clash with the live evaluator on 8100) — the evaluator-health-probe fix is covered by code + the
presentation-launcher cycles; the local launcher composes the same verified presentation launcher.

---

## Phases 2–27 — honest status

- **Phase 2 (case dossiers):** 🟡 **Level 1 dossier done & reconciled** (see below); Levels 2–5 + in-app viewer/PDF pending.
  - ✅ `backend/app/data/cases/bundles/level1_nova_v_solis.dossier.v1.md` — ~2,000-word study dossier
    (overview, narrative, chronology, educational pleadings summaries, exhibit metadata, witness
    knowledge-boundaries, principles-only legal section, scaffolded prep guide, criterion map).
  - ✅ **Constraint 2.5 honored:** authored as a *versioned bundle* that does **not** alter the live
    case JSON or AI/RAG context (default behaviour preserved); introduces **no** new dispositive
    fact/clause/date/quantity; every intentional evidentiary limitation ("not supplied" contract
    text, force-majeure clause, serial numbers, notice timestamp; summary-only witness statements)
    is preserved and turned into explicit teaching points. Jurisdiction left as fictional
    "Demo jurisdiction" — **no unverified statute citations invented** (constraint 2.8).
  - ✅ **Reconciliation verified:** `level1_nova_v_solis.reconciliation.json` — 15/15 canonical
    anchors present, 4/4 limitation markers preserved, 0 canonical names missing, 0 contradictions,
    `reconciled: true`.
  - 🔴 Pending: in-app document viewer (TOC/search/bookmarks/notes) and branded PDF download pipeline.
- **Phase 3 (RAG metrics):** 🟡 engine present; 🔴 no measured Recall@K/MRR produced.
- **Phase 4 (client consultation):** 🟢 present; not re-verified E2E this session.
- **Phase 5–7 (courtroom/participants/evidence/objections):** ✅ core stages + 3B + 502 recovery; 🟡 objection ruling flow not re-verified.
- **Phase 8–9 (mic/Whisper/voice):** ⛔ attended; voice playback ✅.
- **Phase 10 (webcam/MediaPipe):** ⛔ attended.
- **Phase 11–12 (7B evaluator + scoring integrity):** ✅ backend-verified; browser report render pending.
- **Phase 13 (performance report + radar + PDF):** 🟡 report/radar present; PDF export not verified; browser render of a fresh 8-criterion report pending a complete isolated hearing.
- **Phase 14 (async eval UX):** 🟡 synchronous eval works; persistent async job system not built.
- **Phase 15–18 (dashboard/progression/levels/certs/subs):** 🟢/🟡 mixed — see Phase 0 table.
- **Phase 19 (admin):** 🟡 advanced this session — see `COURTLY_ADMIN_IMPLEMENTATION_REPORT.md`.
  - ✅ New **`GET /admin/system-health`** (AI/model + service health; never force-loads a model; idle 7B = "Ready/Idle"; historical benchmarks labelled; no secrets) — live-verified HTTP 200; learner→403, anon→401.
  - ✅ New admin **"System" tab** (`src/app/admin/page.tsx` + `admin.ts`) — `tsc --noEmit` clean. Visual render in an authenticated browser session not yet screenshotted (endpoint+types verified).
  - ✅ Reused existing real admin backend (dashboard/users/sessions/cases/certificates/appeals/resolve) + contact-admin + subscription demo-activation.
  - 🔴 Pending: full sidebar redesign, analytics charts, dedicated contact/assessment-radar/progress/certificate/audit/settings pages, subscription upgrade-request queue + audit-log tables (need migrations), account suspend/reactivate, admin-UI browser E2E at 4 resolutions.
- **Phase 20 (auth/profile):** 🟢.
- **Phase 21 (UI/UX):** ✅ nav + hero + courtroom redesign completed & browser-verified this and prior sessions.
- **Phase 22 (DB integrity):** 🟢 schema present; no migration run this session; **real DB preserved, not reset.**
- **Phase 23 (security):** 🟢 controls present; not re-pentested.
- **Phase 24–25 (E2E + regression):** partial — see Phase 25.
- **Phase 26 (13 docs):** 🔴 not produced this session.
- **Phase 27 (backup):** 🔴 not produced this session.

---

## Phase 25 — regression run (this session)

✅ **826 passed, 1 skipped, 7 warnings in 184.83s** (`pytest -q`, backend `.venv`, 2026-12-27).
Matches the prior baseline exactly — **no regressions** from the judge-recovery fix or any
other change this session. (Warnings are pre-existing Starlette `HTTP_422` deprecation notices,
not failures.) The 1 skip is the long-standing skipped test, unchanged.

Not yet run this session: frontend unit tests, `tsc`, production build, lint, browser E2E across
all five cases, measured RAG retrieval metrics.

---

## Phase 28 — shutdown

**Not performed.** Genuine completion of the authorized scope was not reached this session, and
the master prompt explicitly says: *"Do not shut down merely because … a context limit is reached"*
and *"Do not shut down while there is independent authorized implementation work remaining."*
Both conditions apply, so the computer was left running. Services remain up and all work is saved.

---

## Exact startup / shutdown commands

```powershell
# Start everything (Ollama 3B + local 7B evaluator + backend + frontend):
powershell -ExecutionPolicy Bypass -File scripts\start_courtly_local.ps1
# Stop only Courtly-owned services:
powershell -ExecutionPolicy Bypass -File scripts\stop_courtly_local.ps1
```

---

## Phase 11 — sequential model residency (7B eval OOM) — ✅ VERIFIED

**Problem:** `/complete` OOM-killed the backend on this 12 GB host because Ollama's 3B stayed
resident while the 7B evaluator loaded on top.

**Fix (reversible, inert by default):** `backend/app/core/sequential_memory.py` unloads the Ollama
simulation model(s) (`/api/generate` `keep_alive:0`, polls `/api/ps`) before a dedicated-endpoint
7B evaluation; wrapped around the evaluate call in `app/routes/sessions.py`. New config
`EVALUATOR_SEQUENTIAL_MEMORY` (+ `EVALUATOR_SEQUENTIAL_UNLOAD_TIMEOUT`) in `config.py`; enabled in
live `.env`. Also raised the per-criterion request timeout to a configurable
`EVALUATOR_REQUEST_TIMEOUT_SECONDS` (default 300 s) — the old hardcoded 120 s timed out the
cold-start first call.

**Verified:** backend **survived** a full ~18-min real-3B 6-stage hearing + real-7B `/complete`
(session 91, disposable `e2e_*@example.com`), HTTP 200, no OOM. 11 new unit tests
(`tests/test_sequential_memory.py`) + 122 eval/session tests pass; 29 criterion tests pass.

## 🔴 CRITICAL BLOCKER — deployed 7B evaluator does not produce grounded assessment

Session 91 scored **0/8** despite a clean run. Root causes (from the persisted rows + a faithful
probe + the model's OWN benchmark artifact `~/courtly-local-eval/logs/nf4_7b_local_raw.jsonl`):

- The fine-tuned 7B emits a **canned rationale for every criterion** — literally
  "The student demonstrates the target behavior in context." (demonstrated) /
  "The student addresses the behavior incompletely." (partial) — with inconsistent/degenerate
  evidence citations (all student refs on one criterion, none on another).
- Its grounding guard (correctly) abstains when `student_turn_refs` is empty → `not_assessed`.
- The historical **93.75%** was measured on synthetic single-sentence inputs where the test ID
  encodes the expected label (`<criterion>-05-demonstrated_correctly`). It measured **label
  classification**, NOT evidence-grounded legal reasoning. The boilerplate rationale was present
  even in the benchmark records.

**Implication:** genuine evidence-grounded 7B evaluation (the core of the Levels 2–5 task,
sections 13 & 16) is **not achievable with the current model** without retraining (explicitly
forbidden) or an evaluation-design change (hybrid/deterministic fallback, which alters the
approved architecture). Surfaced to the user; no fabrication. Not marked resolved.

---

## Pakistani Cases (Levels 2–5) — build kickoff (IN PROGRESS)

**Level 1 baseline locked (must not change) — SHA-256:**
- `contract_breach_demo.json` = `e64c01dba354fb9a81e1a610e3b9775e6d7d834770b8bf2b08ece6fd18e4fc9a`
- `bundles/level1_nova_v_solis.dossier.v1.md` = `5b329f616a1101b4fc2c108f0a4af38553fccfdbb1192e110fdb5725e76a01ce`
- `bundles/level1_nova_v_solis.reconciliation.json` = `ec62fcb60978a16f7594ed64c34eb7a06712f776eb0b1b91f0a01f1465c4107d`

**Architecture decisions (from code inspection):**
- Cases = JSON in `backend/app/data/cases/`, seeded **insert-only** into `cases.case_json`
  (`app/seed.py`); runtime reads `case_json` from the DB; frontend picks by `case_slug`.
- **Migration-safe rule:** editing a case in place would retroactively change historical hearings'
  facts (they re-read `case_json`). Therefore Pakistani versions = **new versioned slugs** at the
  same `level_number`; originals (`level2_caldera_*` … `level5_northquay_*`) stay seeded and
  untouched so historical sessions keep their facts. New hearings are pointed at the new slug via
  the frontend case catalog.
- **PDF reality:** `app/core/legal_pdf.py` only *extracts* existing PDFs for RAG. There is **no PDF
  generator** — section 11 (professional downloadable PDFs) needs a generation path built without a
  paid external service. PENDING (design: render from canonical structured case data).

**Done this session:** schema + data-flow mapped; Level 1 checksums recorded; versioned-slug
strategy chosen; verified-legal-sources research dispatched to a subagent (Contract Act 1872, Sale
of Goods Act 1930, Partnership Act 1932, Arbitration Act 1940, Companies Act 2017, QSO 1984, ETO
2002) — **no citations will be written until verified**.

**Pending (honest):** Level 2 canonical case content → verify as template → Levels 3–5; full
document bodies + PDF generation; case-scoped RAG ingestion + metrics; study-environment UI;
AI-participant knowledge checks; evaluation/progression testing (gated by the 7B blocker above);
10 deliverable docs. This is a multi-session build; progress persists here.

---

## Combined evaluator (criterion_7b_assisted) — IMPLEMENTED, live-verification in progress

**Root-cause diagnosis of the "missing performance report" (independent of model quality):**
- Session 77 (user 14) is **not blank** — it currently holds **6/8 assessed** criteria; it is
  `EARLY_COMPLETED` at `stage=0`, so it is a **provisional/early** evaluation (no overall % by
  design — the full report needs `status=COMPLETED` AND `current_stage>=5`).
- Session 69 (user 14) is the only `COMPLETED`/`stage 5` hearing but has **0 evaluation rows**
  (never evaluated) and 1 learner turn.
- So two independent causes: (a) full-report gating requires a genuine six-stage completion; (b)
  the 7B boilerplate/abstention (model quality). They are separate.

**Implementation (opt-in; default behaviour unchanged):** new `EVALUATOR_MODE="criterion_7b_assisted"`.
- Preserves genuine fine-tuned 7B **classification** (never substitutes 3B/deterministic for a
  failed 7B call — an LLM error is still `not_assessed`).
- Deterministic Python: builds stable candidate-evidence IDs; validates the model's selected
  evidence IDs; **rule-selects a real student turn** (keyword-cued, `rule_select_student_evidence`)
  only when the model selected none — never invents evidence.
- Detects the 7B's boilerplate rationales (`_is_boilerplate_rationale`) and does **not** rely on
  them; builds a **rule-generated, evidence-grounded explanation** from the rubric + validated
  evidence, clearly labelled `[Rule-generated]`.
- Deterministic weighted scoring unchanged (classification -> server-owned anchor); 8 criteria,
  85%/40% thresholds, six-stage eligibility all preserved.
- Per-field **provenance** recorded: `classification_provenance=fine_tuned_7b`,
  `evidence_provenance=model_selected|rule_selected|none_abstained`, `explanation_provenance=rule_generated`,
  `score_owner=deterministic_server_mapping`, plus `model_rationale` + `model_rationale_is_boilerplate`.
- Honest partials: `not_observed` still abstains (no score); a criterion with no groundable student
  turn is `not_assessed` — never a fabricated grade.

**Files:** `app/core/criterion_evaluation.py` (rubric/keywords/boilerplate helpers, `assisted` flag,
`_assisted_row`, relaxed `validate_classification(require_student_evidence=...)`),
`app/core/evaluation.py` (dispatch), `app/core/config.py` (mode literal). New tests
`tests/test_criterion_assisted.py` (8) pass; existing `criterion_7b` tests (29) + eval/session
suites unchanged (132 pass total in the combined run).

**Pending (honest):** live end-to-end run of the real 7B through the assisted path on a real
transcript (IN PROGRESS, background); side-by-side comparison vs strict 7B-only; verify the full
performance report renders (percentage/radar/breakdown/quotes/feedback) for a genuinely eligible
hearing; recover an eligible hearing (session 69 is eligible but thin — a fresh completed six-stage
hearing is the honest basis); keep mode default **unchanged** until accuracy/grounding validated.

---

## Pakistani Cases (Levels 2–5) — continuation status (27 December 2026)

This addendum supersedes the earlier **case-build IN PROGRESS** status above for case content, PDFs,
indexing and backend tests. It does not resolve the separate live 7B evaluation blocker documented
above.

### Delivered

| Level | Active version | Documents | Witnesses | Words | PDF pages |
|---|---|---:|---:|---:|---:|
| 2 | `level2_shifa_v_mehran_pk_v2` | 20 | 3 | 9,981 | 27 |
| 3 | `level3_elmwood_partnership_pk_v1` | 23 | 5 | 11,553 | 31 |
| 4 | `level4_indus_v_pakgrid_pk_v1` | 30 | 5 | 12,103 | 39 |
| 5 | `level5_karachi_gateway_v_crescent_pk_v1` | 34 | 6 | 14,193 | 47 |

All four PDFs contain the educational-fiction notice and were text-extracted with PyMuPDF. Their
page counts are 27 / 31 / 39 / 47 and extracted text lengths are 57,995 / 68,925 / 78,680 / 95,526
characters. No visual page-by-page proof was performed.

### Integration and RAG

- Active new-hearing routing lives in `backend/app/core/case_versions.py`; historical case slugs
  remain addressable and the seed path is insert-only.
- Student-visible case documents are exposed through the case-file flow. Blank visibility now
  defaults to `student`; explicitly non-student content remains excluded.
- Case indexing added 107 documents / 310 chunks to the pre-existing 13-document / 170-chunk store.
  Final store: 120 documents / 480 chunks. Pre-index backup:
  `backend/courtly_rag.backup-20261227T071155547111Z.db`.
- 12-query RAG benchmark: result returned 12/12; expected-source recall@5 21/35 (60.0%); curated
  expected-source precision@5 21/60 (35.0%); cross-case-specific leaks 0. Treat this as diagnostic,
  not proof of answer correctness.

### Validation and tests

- Full backend suite: **850 passed, 1 skipped, 7 deprecation warnings**, 294.56 seconds.
- Focused case delivery/index suite: **5 passed**, 27.83 seconds.
- Programmatic financial checks: **18/18 passed** (Levels 2–5 invoice, loss, profit, balance,
  milestone and counterclaim arithmetic).
- Level 1 SHA-256 values continue to match the locked baseline:
  - `contract_breach_demo.json`: `e64c01dba354fb9a81e1a610e3b9775e6d7d834770b8bf2b08ece6fd18e4fc9a`
  - `level1_nova_v_solis.dossier.v1.md`: `5b329f616a1101b4fc2c108f0a4af38553fccfdbb1192e110fdb5725e76a01ce`
  - `level1_nova_v_solis.reconciliation.json`: `ec62fcb60978a16f7594ed64c34eb7a06712f776eb0b1b91f0a01f1465c4107d`

### Source and model limits

- Pakistan Code pages were consulted but mark their content under review. Exact consolidated law and
  amendments still need Gazette/current-law checking before external reliance.
- Level 3 includes *Ch. Nazir Ahmed v. Ali Ahmed and another*, Civil Appeal No. 363-L of 2015,
  decided 23 December 2015, reported PLD 2016 SC 214 / 2016 CLD 338. Two Pakistani secondary legal
  repositories reproduce matching metadata/reasoning; no official Supreme Court copy or printed
  PLD report was accessed and subsequent history remains unchecked. Levels 2, 4 and 5 cite no
  reported judgment.
- The names are presented as fictional; exhaustive registry/trademark clearance was not performed.
- `criterion_7b_assisted` remains opt-in. A prior assisted run reached 8/8 assessed rows, but the
  later three-way comparator failed with hybrid timeouts and 7B API/OOM errors. The failure is not
  an accuracy result. After confirming the stale PID was stopped and port 8100 was free, the local
  evaluator was restarted. Health and authenticated model identity passed, a bad key received 401,
  and one real completion returned `OK` in 34.7 seconds. This is a serving/authentication smoke
  test only. No genuine full six-stage hearing with a verified final performance report was
  demonstrated in this continuation. Keep the current evaluator default unchanged.

### Deliverables

- `COURTLY_PAKISTANI_CASES_IMPLEMENTATION_REPORT.md`
- `COURTLY_CASE_VALIDATION_REPORT.md`
- `COURTLY_CASE_RAG_BENCHMARK.md`
- `COURTLY_CASE_TEST_RESULTS.md`
- `COURTLY_CASE_MIGRATION_AND_ROLLBACK.md`
- `COURTLY_LEGAL_SOURCES_REGISTER.md` (updated source caveats and Level 3 authority note)
- `COURTLY_LEVEL_2_CASE_BUNDLE.pdf` through `COURTLY_LEVEL_5_CASE_BUNDLE.pdf`

## Evaluator reliability hardening (27 December 2026, continuation)

### Root cause of the whole-report evaluation failures (measured)

- GPU is an **NVIDIA RTX 2050 with 4096 MiB total VRAM**. The NF4 7B evaluator loads at
  **~5507 MiB**, i.e. it does not fit in VRAM and spills ~1.5 GB into shared system RAM
  (Windows WDDM). Generation is therefore slow and peak allocations can hit `CUDA out of memory`.
- The earlier "3 criteria failed / whole report incomplete" symptom was **not** model abstention:
  the evaluator server threw `CUDA out of memory` at `enc.to(model.device)`, and an **unhandled
  OOM poisoned the CUDA context so every subsequent request failed** (`LLMAPIError`). A single
  transient OOM thereby failed the entire report.

### Fixes implemented (backend + evaluator server; reversible; default unchanged)

- `backend/local_evaluator/serve_local_7b.py`:
  - Per-request VRAM release (`del enc/out` + `torch.cuda.empty_cache()`), `torch.no_grad()` →
    `torch.inference_mode()`.
  - **CUDA OOM recovery**: catch `torch.cuda.OutOfMemoryError`, free cache + `gc.collect()` +
    `torch.cuda.synchronize()`, retry once, then **fail closed with HTTP 503 while keeping the
    server alive and healthy** for the remaining criteria (no silent degraded/unconstrained result).
- `backend/app/core/criterion_evaluation.py`: fixed a latent **recovery-path provenance-loss bug** —
  on retry, preserved criteria read `behaviour_breakdown_json` but the recovery caller passes the
  already-parsed dict under `behaviour_breakdown`; now accepts both so preserved rows keep their
  provenance/sub-scores.
- Confirmed `/sessions/{id}/complete` already implements **recovery without replaying the hearing**:
  it re-runs only `not_assessed` criteria, preserves validated ones, and is idempotent when complete.
  With the OOM-503 change, a criterion that runs out of memory stays `not_assessed` and is picked up
  on the next `/complete` — the report completes across retries.

### Verified this continuation

- Hardened server survived a full single assisted evaluation (8 sequential 7B calls) on session 91:
  **8/8 assessed**, grounded in real student evidence, boilerplate detected/replaced, **server stayed
  healthy** afterwards. A single evaluation on an idle GPU has enough headroom (0 OOM events); the
  OOM recovery is insurance for the stress/repeated case.
- Unit tests: `test_criterion_assisted.py` (10, incl. 2 new recovery tests), `test_criterion_evaluation.py`
  (29), `test_sequential_memory.py` (11) — all green.
- `EVALUATOR_MODE` default remains `criterion_7b` in committed config. A **temporary** switch to
  `criterion_7b_assisted` is in effect only for the end-to-end validation hearing(s) and is to be
  reverted afterward.

### End-to-end validation — VERIFIED (genuine, isolated accounts)

Two independent genuine six-stage hearings were driven through the LIVE backend API with the real
fine-tuned 3B (every judge/opposing/witness turn a real model call that passed validation), each
reaching `COMPLETED` via the orchestration endpoint, then evaluated by the real local 7B through
`/complete` in `criterion_7b_assisted` mode:

| Session | Account | Hearing | `/complete` | Report |
|---|---|---|---|---|
| 96 | `e2e_88f26154@example.com` | 6 stages → COMPLETED | 245.7 s, no OOM | overall **81%**, **Not passed**, full, 8/8 assessed+grounded |
| 97 | `e2e_cf3388f6@example.com` | 6 stages → COMPLETED | 587.2 s, no OOM | overall **81%**, **Not passed**, full, 8/8 assessed+grounded |

- `Not passed` is correct and honest: `anticipating_counter_moves` classified `demonstrated_incorrectly`
  → 15/100 (< the 40% per-criterion minimum), so the 81% average still fails. No fabricated pass.
- **Report rendering verified in the browser** (`/performance?sessionId=96`): header + 81% + Not passed,
  eight-criterion radar, per-criterion bar chart, evidence-backed per-criterion feedback with cited
  student quotations, Demonstrated Strengths / Areas for Refinement, Print/Save-as-PDF action, saved
  transcript link. Delivery/webcam panels honestly report "insufficient observations / not available"
  (this was an API-driven hearing with no camera/microphone).
- **Persistence verified**: the full report survived a backend restart (re-fetch returned the same
  81%/full/COMPLETED) and appears in `/history` ("Saved hearings … survive sign out and sign in").
- A completion driver gotcha was found and fixed: the Stage-5 final determination must go through
  `POST /sessions/{id}/orchestrate` (which sets `COMPLETED`), not `/judge/respond`; calling `/complete`
  on an `IN_PROGRESS` session yields only a provisional early report.

The committed default remains `EVALUATOR_MODE=criterion_7b`; the assisted mode was enabled only for
these validation hearings and `.env` was reverted afterward (backend restarted, default confirmed).

### Remaining (new request items not yet built)

- Persistent asynchronous evaluation jobs + live per-criterion progress display (items 9–10). Today
  `/complete` is synchronous (minutes on this 4 GB GPU) but reliable and recoverable; an async job
  queue with progress polling is a larger backend+frontend change still to implement.
- Formal three-way accuracy comparison on independently labelled transcripts (hybrid vs strict 7B vs
  assisted) — must run each variant against a fresh GPU (never 18 calls in one server lifetime).
- Downstream items: RAG retrieval benchmarking, case-bundle PDF visual inspection, student document
  viewer, remaining admin dashboard, certificate generation/verification, attended mic/webcam delivery
  testing, final integration + backup.

## Live incident — stuck judge opening + GPU ghost VRAM (27 December 2026)

**Symptom:** a manually started Level 1 hearing sat with the timer running but no judge opening and an
empty transcript (~77 s, no error) — the judge opening request hung.

**Root cause (measured):** the 7B evaluator process held **~3.9 GB ghost VRAM after an idle unload**.
`nvidia-smi` showed 3937 MiB used / 26 MiB free at 0% utilization while the 7B reported
`model_loaded:false` and Ollama had no model resident. On this 4 GB card the bitsandbytes 4-bit
weights are **not** returned to the driver by `gc.collect()` + `torch.cuda.empty_cache()` (Windows/WDDM
keeps the process's reserved VRAM); killing the process freed all 3.9 GB. With only 26 MiB free the 3B
hearing model could not load, so the judge-opening orchestration call blocked until timeout. The
background evaluation cycles had loaded the 7B earlier.

**Immediate recovery:** killed the ghost 7B process → GPU freed (3962 MiB free); verified the 3B judge
opening works through the running app — `POST /orchestrate {requested_action:"begin"}` returned a real
judge turn (HTTP 200, 5.7 s warm / ~27 s cold, `generation_source=llm`).

**Permanent fix:**
- `serve_local_7b.py`: the idle-reaper now **exits the process** after unloading (the only guaranteed
  VRAM release on this hardware), gated by `COURTLY_7B_EXIT_ON_IDLE` (default on). Idle window lowered
  180 s → 60 s. Only fires after an evaluation actually loaded the model (no idle churn).
- `local_evaluator/run_7b_supervised.ps1` (+ a tracked shell supervisor): relaunches a fresh 7B that
  holds ~0 VRAM and lazy-loads on the next evaluation, so the endpoint stays reachable while the GPU is
  returned to the 3B between evaluations. Combined with Phase 11 (unload 3B before loading 7B), the two
  models now cleanly time-share the 4 GB GPU in both directions.

**Frontend findings (no change needed):** the courtroom already auto-triggers the judge opening
(`useEffect → beginHearing → orchestrate {requested_action:'begin'}`, with an `isAwaitingAI` loading
state and a 120 s timeout that surfaces an actionable error), and already uses `/orchestrate` for the
Stage-5 final completion (`handleDeliverFinalJudgment`). The hang was the GPU block, not the frontend.

## Evaluator default changed to `criterion_7b_assisted` (27 December 2026)

Per the verified results, `EVALUATOR_MODE` default is now **`criterion_7b_assisted`** (was `criterion_7b`).

| | `criterion_7b` (strict) | `criterion_7b_assisted` (combined) |
|---|---|---|
| Assessed criteria (real hearings) | abstains on the 7B's degenerate self-citations → **incomplete** | **8/8** assessed + grounded |
| Full report (overall %/pass) | frequently unavailable | **yes** (81%, Not passed, verified ×2) |
| Evidence | model self-citation only (often empty) | model-selected when valid, else rule-selected from real student turns; all validated |
| Explanations | model free-form (repetitive/boilerplate) | rule-generated from rubric + validated evidence; boilerplate detected/replaced |
| Classification | genuine fine-tuned 7B | genuine fine-tuned 7B (preserved) |
| Scores | deterministic mapping | deterministic mapping |

Assisted passed end-to-end verification, evidence-grounding, persistence (restart + history) and
grading-integrity (honest 40%-minimum fail, no fabrication). The strict mode is retained as a
selectable fallback but is not the default because it produces incomplete reports on this 7B.

---

## Asynchronous, resumable evaluation jobs + per-criterion progress

The final evaluation now runs off the HTTP request as a durable background job, so a
student can leave the page while progress and the finished report survive a refresh and a
backend restart. The synchronous `/complete` path is unchanged (opt-in async via
`?defer=true`), so the entire existing test suite still passes.

### Backend
- New `evaluation_jobs` table (one row per hearing: status, criteria_total/completed,
  current_criterion, error_detail, attempts, acknowledged, timestamps). Active DB backed up
  before the table was added. Table auto-creates via `Base.metadata.create_all`.
- `app/core/evaluation_jobs.py`: single background worker per hearing (asyncio task registry
  → no duplicate run), genuine per-criterion progress committed on a short-lived session,
  idempotent retry that preserves already-scored criteria, startup recovery that re-queues
  jobs left `running`/`queued` by a previous process, and the Phase-11 3B↔7B sequential GPU
  memory coordination retained inside the worker.
- `POST /sessions/{id}/complete?defer=true` validates + locks exactly as the sync path, then
  enqueues and returns the job immediately. Persisted 7B `assessment_method` (a contract tag,
  not a dispatch mode) is sanitised to the configured evaluator on retry, so a retry never
  silently drops to the legacy path.
- `GET /sessions/{id}/evaluation` (durable progress), `POST …/evaluation/acknowledge`,
  `GET /me/evaluations/pending` (running + finished-but-unseen, for a one-time "report ready"
  notice). The worker honours the evaluator dependency override so async-path tests inject the
  same mock as the sync path.

### Frontend
- Courtroom "finish" now starts a deferred evaluation and routes to the report page.
- `/performance` polls the status endpoint and shows a live "Criterion N of 8" progress bar
  with the current criterion label, a note that the student may leave, auto-renders the report
  when ready, acknowledges it, and offers "Resume evaluation" on failure (preserving scored
  criteria). TypeScript + ESLint clean.

### Verification
- 5 new async-job tests + full backend suite: **857 passed, 1 skipped**.
- Live end-to-end on the running app (seeded eligible session 102, real fine-tuned 7B,
  `criterion_7b_assisted`): deferred POST returned instantly as `queued`; status endpoint
  showed genuine progress climbing 0→3→6→8 over ~7 min with `current_criterion` advancing;
  finished `succeeded`/`report_ready`, `attempts=1` (no duplicate). The 7B assessed 3/8 and
  honestly abstained on 5 on that short transcript → correct provisional partial report (no
  invented grade), genuine 7B provenance (`criterion_classification_7b`).

---

## Courtroom latency profiling + optimization

Per-call model latency is now logged at the shared LLM client choke point
(`courtly.llm.latency`, labelled by agent) so every model-backed component is measurable.
Measured on the running app, RTX 2050 4 GB, model `courtly-simulation-3b`.

| Component | Server model time | Wall time | Notes |
|---|---|---|---|
| Judge opening — cold model | — | **~22.2 s** | 3B load + first RAG + generation (before pre-warm) |
| Judge opening — pre-warmed | ~5.3 s | **~8.5 s** | model warm; ~3 s is the first (cold) RAG retrieval |
| Judge turn (warm) | 2.4–4.8 s | 4.4–6.6 s | RAG warm after first call |
| Opposing counsel | ~3.3 s | ~3.6 s | little RAG overhead |
| Client consultation | ~1.6 s | ~1.8 s | short responses (max_tokens 240) |
| RAG retrieval — first/cold | — | +~3 s | embedder/index warm-up on first use |
| RAG retrieval — warm | — | ~0.3 s | |
| Witness | not profiled | not profiled | requires an active witness-examination stage; not driven here |
| TTS | browser-side (Web Speech) | — | measured client-side, not a server call |
| Mic transcription | faster-whisper (server) | — | needs attended audio; not fabricated |

**Optimization applied (safe, no behaviour change):** an async startup pre-warm of the
simulation model (`_prewarm_simulation_model`, best-effort, skipped under pytest and for mock
providers, yields to evaluations via the Phase-11 sequential-memory guard). It removes the
one-time cold model load from the first automatic judge opening.

**Before → after (first automatic judge opening):** ~22.2 s → ~8.5 s (~62% faster).

**Honest limitations:** the dominant cost is 3B inference on a 4 GB GPU and is hardware-bound;
warm turns are already ~3–7 s. The first RAG retrieval still adds ~3 s (embedder warm-up) —
a candidate for a future RAG pre-warm. TTS is browser-side and mic transcription needs
attended hardware, so neither was given a fabricated server number.
