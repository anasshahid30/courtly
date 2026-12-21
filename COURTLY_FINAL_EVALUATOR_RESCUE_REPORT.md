# Courtly Final Evaluator Rescue Report

**Checkout:** `courtly-main-merged`

**Status:** **NOT ACCEPTED — evaluator reliability remains incomplete**

**Phase 8 readiness:** **NOT READY**

## Root cause

The earlier evaluator asked Qwen 2.5 3B to generate both an assessment status and a number. Real responses contradicted those fields, omitted criteria, and made claims that the selected student sentence did not support. Previous JSON Schema variations did not fix those behaviours. The saved partial fallback and strict backend validation correctly prevented invalid entries from becoming scores, but the resulting completed hearings still had only three numeric criteria in the prior real runs.

## Architecture change

- The model now returns one mutually exclusive decision: `assess`, `insufficient_evidence`, or `not_observed`. The backend derives the persisted status. A model supplied `assessment_status` is rejected, and stray score/evidence fields on an unscored decision are discarded.
- The response schema is flat and removes the unreliable `oneOf` cross-field rules. Criterion IDs, evidence ID resolution, score validation, official weights, aggregate math, persistence, coverage, progression, and certificate policy remain server owned.
- Existing valid criterion results are retained. Only missing or invalid criteria receive one bounded repair. If repair still fails, the criterion remains `not_assessed` with no score.
- The eight criterion weights and pass policy were not changed.
- A live response exposed a semantic validation gap: “connects delay to loss” was accepted against a cited sentence that named the dates and requested proportionate relief, but did not state a loss or causal connection. A targeted backend guard now rejects that claim unless the selected saved sentence states the delay, loss, and link. A regression test covers the observed case.

## Actual Ollama inference

Ran the evaluator service against the configured local Ollama endpoint using `qwen2.5:3b`, three independently authored synthetic transcripts, and a test context adapter, then repeated the strong completed case once after the new evidence guard. The model completed all requests with `finish_reason=stop`; each run used two grouped requests and at most one repair per group. No student or production transcript was used.

| Synthetic run | Coverage | Assessed scores | Model time | Requests |
|---|---:|---|---:|---:|
| Strong completed hearing | 5/8 | Counter Moves: unavailable; Knowing When Not to Fight: 85; Radical Clarity: unavailable; Commercial Acumen: 85; Credibility: 85; Empathy: unavailable; Fact Nuance: 80; Evidence Handling: 85 | 39.33 s | 4 |
| Weak completed hearing | 4/8 | Counter Moves: 89; Knowing When Not to Fight: 80; Radical Clarity: 85; Commercial Acumen: unavailable; Credibility: unavailable; Empathy: 89; Fact Nuance: unavailable; Evidence Handling: unavailable | 35.18 s | 4 |
| Early-ended hearing | 5/8 | Counter Moves: 85; Knowing When Not to Fight: 85; Radical Clarity: 85; Commercial Acumen: 85; Credibility: unavailable; Empathy: 85; Fact Nuance: unavailable; Evidence Handling: unavailable | 33.53 s | 4 |
| Strong completed, rerun after the commercial evidence guard | 6/8 | Counter Moves: 85; Knowing When Not to Fight: 85; Radical Clarity: 85; Commercial Acumen: unavailable; Credibility: unavailable; Empathy: 85; Fact Nuance: 80; Evidence Handling: 85 | 42.92 s | 4 |

The first three rows were produced before the new commercial-evidence guard. The post-guard live rerun rejected the unsupported commercial attribution and did not save a commercial score. Its one repair also failed validation after the model wrote a quotation, so Commercial Acumen and Credibility remained unavailable. The guard prevented the unsupported result, but a completed report still did not reach eight of eight. The post-guard partial weighted value is 84.00% (`6300 / 75`), and must not be presented as a complete score.

The shared Knowing When Not to Fight criterion scored 85 in the stronger transcript and 80 in the weaker transcript, a five-point difference. That narrow comparison is directionally reasonable, but the overall provisional percentages are not comparable because the runs assessed different criteria and had different coverage. Using only the returned scored criteria and official weights, the pre-guard normalized partial values are 83.85% for the strong run (`5450 / 65`) and 85.67% for the weak run (`3855 / 45`). They must not be presented as a weak-versus-strong result. The early output also assigned 85 to Empathy from a transcript with no clear conduct supporting that assessment. The model sometimes repeated 85 across unrelated criteria, omitted assessments, and failed its one repair. The output does not meet the eight-of-eight or evidence-reliability requirement.

## Regression and quality checks

| Check | Result |
|---|---|
| Focused backend evaluator, early evaluation, report flow, scoring/progress, and session migration suites | **75 passed** (includes the new commercial evidence regression) |
| Frontend report/radar/API flow tests | **15 passed** |
| TypeScript `tsc --noEmit --incremental false` | **PASS** |
| Targeted ESLint | **0 errors, 2 existing unused-parameter warnings** in `src/services/http/performance.ts` |
| Ruff on evaluator and focused backend tests | **PASS** |
| Python syntax parse of changed evaluator and focused tests | **PASS** |
| Disposable SQLite integrity check | **PASS** (`PRAGMA integrity_check` returned `ok` on a fresh in-memory application schema); focused backend tests also use a unique disposable SQLite database |
| `git diff --check` | **PASS** with existing LF/CRLF notices |

The focused backend regressions cover partial retry, early evaluation, report retrieval, idempotent replay/duplicate progress prevention, and progression/certificate safeguards. Those route and persistence tests use the test suite's mock LLM and disposable database; actual Ollama was exercised through the evaluator service with a synthetic context adapter, not through a persisted live HTTP evaluation. No demo database or existing student record was read or modified. The computer-use browser helper is unavailable in this environment, so there is no live browser, visual report, browser console, or network-panel verification in this phase.

## Errors found and current state

- **Status/score contradiction:** addressed at the response contract and covered by regression tests.
- **Missing or invalid model criteria:** remain possible; one repair is bounded, and failures stay unavailable rather than receiving fabricated marks.
- **Unsupported evidence explanation:** a commercial delay-to-loss claim escaped the prior semantic guard. The targeted server check and regression were added. A post-change actual inference rerun remains pending.
- **Incomplete completed evaluations:** still reproduced at 5/8 and 4/8 before the last guard, so completed report acceptance fails.
- **Weak/strong discrimination:** only one shared criterion moved in the expected direction. Incomparable partial percentages and unreliable criterion coverage prevent a valid overall comparison.
- **Progression and certificate safety:** regression tests pass, but no complete real-model report was available to verify advancement from an actual eight-of-eight run. Partial or early results must not award progression.

The existing partial-report fallback is preserved. No prompt-only loop, model retraining, model download, evaluator-policy change, or unrelated backend change was performed. The next bounded option is a separately configured evaluator model, evaluated against the same synthetic benchmark before it is used for presentation reports. Keep Qwen 2.5 3B as a fallback only if partial reports are acceptable.

## Viva explanation

### Beginner-friendly English

“The AI was sometimes giving a score and a status that disagreed, or it cited a sentence that did not prove its claim. We changed the AI to choose one assessment decision, and the backend now sets the matching status and checks the evidence. Qwen still missed some criteria, so the system leaves those scores unavailable instead of inventing marks. The report display and safeguards passed their tests, but the real AI did not reliably score all eight criteria. We need to test a separately configured evaluator model before calling this ready.”

### Roman Urdu

“AI kabhi score aur status mein alag baat keh raha tha, aur kabhi aisa sentence cite karta tha jo us ke claim ko prove nahi karta tha. Ab AI sirf aik assessment decision deta hai; backend us decision se status banata aur evidence check karta hai. Qwen abhi bhi kuch criteria miss karta hai, is liye system un ke fake marks dene ke bajaye unhein unavailable rakhta hai. Report aur safety tests pass huay, lekin real AI tamam aath criteria ko bharosemand tareeqay se score nahi kar saka. Ready kehne se pehle alag evaluator model ko test karna hoga.”

## Final decision

**Evaluator rescue: NOT ACCEPTED. Phase 8: NOT READY.** The new decision contract and targeted evidence correction are implemented, focused regressions pass, and one post-guard Ollama run was completed. However, actual coverage was still 6/8 and the repair emitted an invalid quotation. Browser verification also remains unavailable. Do not present the current Qwen partial percentages as complete performance results.
