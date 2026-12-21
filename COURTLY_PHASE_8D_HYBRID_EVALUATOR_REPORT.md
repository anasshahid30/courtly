# Courtly Phase 8D — Hybrid Evaluator Verification Report

**Verification date:** 2026-12-21

**Checkout:** courtly-main-merged
**Final verdict: C — EXISTING EVALUATOR RETAINED DUE TO VERIFIED LIMITATIONS**

## Phase status

The hybrid evaluator and report integration are implemented behind EVALUATOR_MODE=hybrid. It was **not activated**. The current backend/.env selects qwen2.5:3b and does not set EVALUATOR_MODE; the application default remains legacy.

The exact reported session and its historical report were inspected read-only. Its score was not changed. A verified SQLite backup was made before migration work. Experiments and the actual HTTP retry used temporary databases. No model was downloaded, trained, or changed, and Qwen 7B was not loaded.

## Root cause and the 79.81% report

The legacy evaluator let Qwen choose a criterion decision, score, evidence quote, and explanation together. The backend checked many contradictions, but a plausible response could still pair a high score with a quote that did not demonstrate the skill. In the saved Nova Systems v. Solis Logistics hearing, Fact Nuance cited “Thank you, your Honour.” Evidence Handling named exhibits without explaining their value or admission status; Commercial Acumen mentioned delay and damages without grounded business impact. The historic report's weighted arithmetic is correct, but the cited words do not support several of its individual assessments.

The original report assessed six criteria and normalized over their combined 80% weight: 6,385 / 80 = 79.8125%, displayed as **79.81%**. This historical value remains untouched. Re-running the exact early hearing through the final hybrid path produced **0/8 valid criteria** in 152.82 seconds. This is honest rejection of unsupported output, but it is not a useful assessment.

## Hybrid architecture implemented

- Central rubric module: [hybrid_rubric.py](backend/app/core/hybrid_rubric.py), version 8d-behaviour-1.0-proposed. It holds five component allocations for each of the eight official criteria; the established weights remain 12%, 10%, 15%, 12%, 13%, 8%, 15%, and 15%.
- Qwen extracts behavior states, exact saved student evidence IDs, factual references, and coaching text. Its response schema contains no numeric score field.
- Python owns canonical behavior and criterion IDs, opportunity decisions, evidence resolution, validation, component credits, criterion score calculation, aggregate percentages, and eligibility safeguards.
- Demonstrated/partly demonstrated/deficient/not demonstrated components receive 100%/50%/0%/0% of their allocation. A score requires at least four observable components covering at least 75 allocation points. The score is normalized over observable allocation, then constrained to the existing 1–100 assessed range. Unobservable, insufficient, or model-unavailable components do not silently become zero.
- Python gates inappropriate “not observable” and deficiency claims, checks exact evidence and fact IDs, and retains valid behavior findings while making one bounded repair attempt for affected output.
- Method, proposed rubric version, and component breakdown are persisted. Existing reports remain historical. Report adapters expose the breakdown and preserve genuinely missing radar values; historical comparisons filter incompatible evaluator methods or rubric versions.
- The existing legacy evaluator remains available. Partial reports do not grant pass status, progression, or certificates.

The proposed behavior allocations are **internal calibration choices, not independently approved academic standards**. The opportunity map also remains an approximation based on transcript and case state and needs academic review before deployment.

## Real Qwen 2.5 3B benchmark

Four real local inference runs used frozen synthetic transcripts, with four bounded calls per scenario. Scenario intent labels were documented in the fixture before inference; they are not human-validated accuracy labels.

| Scenario | Valid criteria | Score result | Accepted positive evidence summary | Generation time |
| --- | ---: | --- | --- | ---: |
| Weak with unsupported claims | 4/8 | Four criteria at 1.0 | Empty | 90.73 s |
| Average | 4/8 | Four criteria at 1.0 | Empty | 118.94 s |
| Strong completed, run 1 | 0/8 | Unavailable | Empty | 207.77 s |
| Strong completed, repeat | 0/8 | Unavailable | Empty | 251.79 s |

The weak and average runs reached the minimum assessed mark without accepted positive behavior evidence. Strong runs failed to cover the rubric. Generation exceeds the preferred 60–90 second range for three of the four runs, and repeat latency varied substantially. Inference logs showed missing or duplicate criterion codes, generic “deficient” classifications rejected for lack of a specific error, and failed bounded repairs. The results do not establish useful weak-versus-strong discrimination; a complete strong hearing must not be presented as a reliable grade based on this output.

## Actual HTTP, persistence, retry, and calculation

A real /complete request ran against a disposable SQLite database with Qwen 2.5 3B. The report and student-history endpoints returned HTTP 200. The first completion persisted 8 criterion rows, with 4 scored criteria and provisional weighted result **1.0**. A real completion retry against the saved transcript then retrieved a report with **7/8 scored criteria** and a provisional result of **35.6333**. The backend calculation matched the official weighted formula.

The retry left the criterion row count at 8 and did not increment the academic attempt count. The retrieved history retained method hybrid_behaviour_v1. SQLite reported integrity_check=ok and zero foreign-key violations. The incomplete report did not award progression. This verifies route and persistence behavior on the disposable database; it does not verify a deployed production server.

An initial benchmark harness attempt was blocked by the reserved .invalid email domain; it was changed to the test suite's accepted .legal domain. A later harness assertion incorrectly expected criterion details in the completion summary; the endpoint correctly returns summary metadata, so the harness now fetches the persisted report after retry. The corrected full real inference and retry completed successfully.

## Before/after and remaining limitations

| Evidence | Legacy behavior | Hybrid behavior |
| --- | --- | --- |
| Exact historical early hearing | 6/8, 79.81%; several saved quote/explanation mismatches | 0/8 valid criteria after 152.82 s |
| Frozen strong synthetic hearing | Not available on the same fixture | 0/8 twice (207.77 s and 251.79 s); HTTP retry reached 7/8, 35.6333 |
| Weak and average synthetic cases | Not compared on identical fixtures | Both 4/8 at 1.0, no accepted positive evidence summary |

The hybrid backend's validation blocks unreliable outputs instead of manufacturing scores. The remaining failure is primarily model output reliability: the 3B model does not consistently enumerate the requested behavior IDs, ground judgments, or return a complete assessment, and one repair call does not resolve that. The backend opportunity rules, proposed component allocations, and student-facing behavior explanations also require academic review. Frontend report visuals were covered by tests and production compilation, but this phase did not include a signed-in browser inspection of a live persisted report or browser DevTools/network review.

## Tests and QA

- Full backend regression suite: **675 passed, 1 skipped**, with 7 existing deprecation warnings. The first run hit Windows PermissionError failures in pytest's default temporary directory; rerunning with a workspace-local basetemp passed.
- Focused hybrid rubric and migration tests: **14 passed**.
- Frontend Node test suite: **113 passed, 0 failed**.
- TypeScript npx.cmd tsc --noEmit --incremental false: passed.
- Targeted ESLint: passed.
- Ruff on changed hybrid evaluator, route, tests, and benchmark files: passed.
- Production build in an isolated .next-phase8d-final-check directory: passed; 16 routes generated. The temporary output directory was removed and only the two generated type paths were removed from tsconfig.json; the JSON parses successfully.
- git diff --check: passed. No files were staged, committed, pushed, pulled, or reset.
- Disposable API SQLite integrity: passed as stated above. The pre-change backup also passed integrity and foreign-key checks.

No browser-level runtime claim is made for report visuals, print, or a signed-in network trace.

## Deployment decision and rollback

**Verdict C. Keep EVALUATOR_MODE=legacy for this presentation. Do not enable the hybrid path as the grading evaluator.** The legacy path remains the existing configuration for continuity, but its historical 79.81% result should not be described as validated calibration because its evidence explanations contain confirmed mismatches. The hybrid path is implemented for future work and is not accepted for official marks.

If the hybrid mode is deliberately enabled later for a controlled evaluation, set EVALUATOR_MODE=hybrid in the backend environment and restart the backend. Roll back by setting EVALUATOR_MODE=legacy and restarting. Current presentation startup command from the merged checkout root:

~~~powershell
.\scripts\start_courtly_presentation.ps1
~~~

Backend-only restart:

~~~powershell
.\backend\scripts\start_courtly_dev.ps1 -Port 8001 -Reload
~~~

## Viva explanation

### English

Courtly asks the AI to identify which advocacy behaviors appear in the student's saved words and to cite those exact words. Python checks the citations and calculates marks from fixed behavior allocations and the official criterion weights. If the AI gives missing, repeated, or unsupported answers, the backend leaves that criterion unavailable instead of inventing a grade. The real 3B model still failed to assess strong complete submissions consistently, so the hybrid evaluator remains off.

### Roman Urdu

Courtly AI se kehta hai ke student ke saved jumlon mein kaun se advocacy skills nazar aate hain aur unhi exact jumlon ka hawala de. Python un hawalon ko verify karke fixed behavior allocations aur official weights se marks calculate karta hai. Agar AI criterion chhor de, repeat kare, ya evidence support na kare, to backend grade invent karne ke bajaye us criterion ko unavailable rakhta hai. Real 3B model complete strong hearing ko bhi consistently assess nahin kar saka, is liye hybrid evaluator abhi off hai.

