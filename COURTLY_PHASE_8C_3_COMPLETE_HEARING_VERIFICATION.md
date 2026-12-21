# Courtly Phase 8C.3 — Complete Hearing Verification

**Checkout:** `courtly-main-merged`

**Branch:** `courtly-final-presentation`

**Date:** 2026-12-21

**Acceptance status:** **IMPLEMENTED — RUNTIME VERIFICATION PENDING**

**Scope:** Nova Systems v. Solis Logistics, real Qwen2.5:3b inference, courtroom API and report safeguards.

## Executive result

A six-stage synthetic Nova Systems v. Solis Logistics hearing ran through opening submissions, exhibit presentation, witness examination, cross-examination and objection handling, closing submissions, and a final judgment. Courtly used genuine local Qwen2.5:3b inference. The hearing reached `COMPLETED`; its persisted report remained provisional because only six of the eight official criteria had validated scores. The backend left two scores unavailable and did not award a pass, progression, or certificate.

An early-ended hearing was also completed and retrieved twice. It received two supported assessments and a provisional 83.0% weighted result. Unobserved criteria stayed `not_assessed`. A previously failing early Counsel request recovered on one real retry without adding a duplicate learner turn.

The model remains unreliable as a complete evaluator. This phase does not qualify the eight-criterion report for fully verified presentation use. The browser bridge was unavailable, so real browser rendering, microphone capture, webcam inference, MediaPipe overlays, and browser-console inspection remain unverified.

## Test boundary and data protection

- Work was performed in `courtly-main-merged` on `courtly-final-presentation`.
- All API and inference scenarios used synthetic student submissions and disposable SQLite databases. The RAG check used a safe copy of the local RAG index.
- The existing `backend/courtly_demo.db` and `backend/courtly_rag.db` were opened read-only for integrity checks. No student record, original RAG database, or environment file was changed by this verification.
- The configured courtroom and evaluator model remained `qwen2.5:3b`. Qwen2.5:7b was not loaded or retried.
- The temporary TCP server on port 8137 was stopped after the smoke test; the port was confirmed closed.
- No files were staged, committed, pushed, pulled, merged, or reset. The working tree already contained extensive user work before this phase.

## Hearing and runtime evidence

### Case record used

The case was **Nova Systems v. Solis Logistics** (`contract_breach_demo`). The established chronology was a May 15, 2025 deadline and delivery on June 2, eighteen days late. The record described moisture ingress and quality-test failure in 1,200 sensors on arrival, with notice within 48 hours. The timing and cause of ingress, its connection to the delay, materiality, and the amount of loss were disputed. The exercise used the case's Master Freight Agreement summary, Bill of Lading/Delivery Confirmation summary, notice summary, and the named witnesses Elena Rostova and Marcus Vance.

### Full hearing

The completed hearing used the FastAPI application with real local model clients; it was not an all-mock flow.

| Hearing segment | Observed result |
| --- | --- |
| Opening | Judge opened the hearing; student chronology distinguished the delivery delay from the disputed moisture cause. |
| Exhibits | Agreement and delivery summaries were presented. Duplicate exhibit submission did not create another exhibit record. Counsel responses used the presentation state and RAG educational notes. |
| Direct examination | Elena Rostova described visible moisture on opening and did not claim to know when or how it entered. |
| Cross-examination and objection | Marcus Vance described the warehouse handover as the basis of his knowledge and said he did not personally observe when or how ingress occurred. A hearsay objection was processed and the hearing continued. |
| Closing | Student counsel stated the established facts and expressly left causation, materiality, and loss amount unresolved. |
| Judgment | The Judge found the record did not establish the causal link needed for the general damages claim and denied damages. The session reached `COMPLETED`. |

The first live evaluation request took **39.22 seconds** and validated **3/8** criteria. A subsequent bodyless completion request retried only unavailable criteria while retaining valid results. The final persisted report had eight canonical assessment rows: six assessed and two `not_assessed`. It had six numeric score rows, with no duplicate criterion rows.

| Official criterion | Weight | Persisted result |
| --- | ---: | ---: |
| Anticipating Counter Moves | 12% | 85, assessed |
| Knowing When Not to Fight | 10% | 85, assessed |
| Radical Clarity | 15% | 85, assessed |
| Commercial Acumen | 12% | Unavailable; no score |
| Unshakable Credibility | 13% | Unavailable; no score |
| Empathy and Self Control | 8% | 80, assessed |
| Fact Nuance | 15% | 80, assessed |
| Evidence Handling | 15% | 80, assessed |

The deterministic weighted result for the six assessed criteria is:

`(85×12 + 85×10 + 85×15 + 80×8 + 80×15 + 80×15) / (12+10+15+8+15+15) = 82.4667%`

The report returned **82.4667%**, coverage **6/8**, and `passed: null`. Evidence quotations resolved to exact saved student sentences. The report remained provisional; there was no progression or certificate eligibility. Repeated GET report requests returned the same payload. A repeated completion POST is a bounded retry when `not_assessed` criteria remain; it can spend another inference call, but the observed retry did not duplicate criterion rows or replace valid scores.

The evaluator logs showed why the remaining two marks stayed blank: model explanations did not justify an unobserved criterion, a commercial attribution exceeded the cited student words, some high scores lacked exceptional-performance evidence, and one repair supplied model-written quotation text. The backend rejected those outputs rather than filling missing values.

### Early-ended hearing and recovery

An early session stopped after the opening segment. One Counsel orchestration attempt had returned 502 after the model and its bounded repair produced invalid output. The student turn remained saved once. After the role guards were corrected, one retry of that same saved turn succeeded in **8.54 seconds** and generated grounded Counsel and Judge turns with RAG citations.

The actual early completion call took **54.65 seconds** and returned `EARLY_COMPLETED`, `completed_early: true`, `provisional: true`, coverage **2/8**, and an overall score of **83.0%**. The two scores were 80 for Knowing When Not to Fight and 85 for Radical Clarity. The other six criteria had no score. Two report GETs matched exactly. Authentication and session restoration both returned 200; the session remained at Stage 0. Level 1 remained `IN_PROGRESS` with zero attempts, and the disposable user had no certificate.

### Client consultation correction

Real client consultation initially exposed a false timing statement: the model said moisture damage “occurred upon the delivery.” The first timing guard missed the article in that phrasing. The guard now catches arrival, delivery, and receipt formulations with optional `the`, `their`, or `its`, while allowing “found on arrival” when occurrence timing is unknown.

In the post-fix real retest, the unsafe first answer was rejected before persistence. One repair returned: “I don't know the exact date when the moisture damage occurred. When the shipment arrived, the sensors were found to have suffered moisture ingress.” The endpoint returned 201, the answer contained no unsupported occurrence-time claim, and the public courtroom transcript still had zero client-consultation turns.

### Real TCP-backed application smoke test

A temporary Uvicorn process ran on `127.0.0.1:8137` with a new disposable database and the safe RAG copy. Through real HTTP requests:

- `GET /health`: 200
- Synthetic registration: 201; login: 200
- Session creation: 201; Judge opening: 200 in 19.27 seconds
- Saved student turn: 201; real Counsel and Judge orchestration: 200 in 9.39 seconds
- Session restoration: 200 with all four turns in saved order

The live Counsel response kept the delay separate from ingress and included three retrieved RAG references. This smoke test exercised a real TCP service, but it was a Stage 0 fragment rather than a second complete hearing.

## Corrections made

- **Counsel factual overreach:** added focused rejection/repair guidance for unsupported claims that Solis's internal logistics caused the delay, that a force-majeure clause was absent when the supplied record does not contain its text, and that the delay caused the sensor damage.
- **Client damage timing:** closed the article/possessive wording gap in `_claims_damage_timing_at_arrival`; added regressions for the exact live failure and for a properly qualified discovery-on-arrival statement.
- **Judge objection grounding:** added a narrow check against describing a witness as personally observing a handover when the saved testimony establishes only second-hand knowledge; added a focused regression.
- **Early recovery:** confirmed that a failed Counsel response does not duplicate the saved learner turn and that a later valid retry can continue the session.

Focused post-fix tests passed. The real client retest and the later safe Counsel retry also passed. The Judge objection correction was covered by the focused regression suite, but a fresh real post-fix objection sequence was not run.

## Verification results

| Check | Result |
| --- | --- |
| Focused client, Counsel, and Judge regression tests | **187 passed** |
| Full backend suite, initial default temp location | **591 passed, 1 skipped, 57 setup errors**; all 57 were `PermissionError` while pytest scanned the restricted user temp root, before affected tests ran |
| Full backend suite, same tests with fresh explicit `--basetemp` | **648 passed, 1 skipped, 0 failed**, 7 non-fatal FastAPI/Starlette deprecation warnings, 214.76 seconds |
| Frontend Node regression tests (`*.test.mjs`) | **107 passed, 0 failed** |
| TypeScript (`tsc --noEmit --incremental false`) | **Passed** |
| Targeted ESLint | **0 errors, 3 warnings**: unnecessary `activeBackendSessionId` dependency in `src/app/courtroom/page.tsx:948`; unused `_userId` and `userId` parameters in `src/services/http/performance.ts:53,82` |
| Ruff on changed backend implementation and tests | **Passed** |
| SQLite integrity and foreign-key checks | **Passed** for demo DB, original RAG DB, disposable hearing DB, and copied RAG DB (`integrity_check=ok`, 0 FK violations); the separate TCP smoke DB also passed |
| `git diff --check` | **Passed**; Git printed existing LF-to-CRLF notices |
| Branch and location | `courtly-final-presentation`; resolved repository root is `courtly-main-merged` |
| Browser attempt | **Blocked:** Computer Use reported an unavailable native pipe and browser access host, with no browser/app surfaces returned |

The initial full-suite setup errors were environmental, not test failures in application code. The same complete suite passed when pytest used a fresh writable temporary base. The 7 backend warnings are deprecations of `HTTP_422_UNPROCESSABLE_ENTITY`; the three ESLint warnings are listed above and were not introduced by the Phase 8C.3 backend corrections.

## Unresolved defects and verification requirements

1. Qwen2.5:3b still does not produce validated assessments for all eight criteria consistently. The complete hearing is a **6/8 partial report**, not a complete rubric result. Do not present the 82.4667% as a fully assessed score.
2. Early hearings may have insufficient evidence; this is represented honestly. The early run produced only 2/8, so its 83.0% is provisional and is not a pass.
3. Repeating completion while criteria are unavailable intentionally retries those criteria. This preserves valid scores and prevents duplicate rows, but a repeated user action can cause another model call and still leave coverage unchanged.
4. A fresh real post-fix Judge objection sequence was not run. Focused unit coverage passes, but this correction is not live-inference verified.
5. The browser bridge was unavailable. No live browser UI, console, network panel, microphone device, camera device, MediaPipe face/pose landmarks, Whisper capture/transcription, or audible browser playback was verified in this run.
6. Qwen2.5:7b remains unverified for a complete evaluation because the prior Phase 8C.2 benchmark hit the 512 MiB RAM safety floor. No new 7B attempt was made.

## Restart commands

Backend PowerShell command:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\scripts\start_courtly_dev.ps1 -Port 8001 -Reload
```

Frontend PowerShell command, in a second terminal:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
npm run dev
```

These commands use the merged checkout's current local configuration. No environment setting was changed for this verification.

## Beginner-friendly viva explanation

**English:** Courtly saves the student's spoken or typed hearing evidence first. The server checks that AI scores use real saved sentences and calculates the weighted result itself. In this run, the Judge and Counsel completed a real hearing, but the evaluator could only validate six of eight skills, so Courtly showed a partial result and did not award a pass or progress.

**Roman Urdu:** Courtly pehle student ki boli ya likhi hui hearing evidence save karta hai. Server check karta hai ke AI score asli saved jumlon par mabni ho, aur weighted percentage khud calculate karta hai. Is run mein Judge aur Counsel ne real hearing mukammal ki, lekin evaluator sirf aath mein se chhe skills validate kar saka; is liye partial result dikhaya gaya aur pass ya progression nahi di gayi.

## Final phase decision

The core six-stage courtroom flow and real local model integration were exercised, defects were corrected and retested, and the full backend/frontend regression gate passed. The phase is **not fully accepted** because the evaluator remained partial and browser/device verification was blocked. Under the required gate, the status is **IMPLEMENTED — RUNTIME VERIFICATION PENDING** until the live browser, microphone, camera, MediaPipe overlay, transcription, and a reliable complete eight-criterion report are verified.
