# PHASE_10_1_AI_INTELLIGENCE_AUDIT

**Audit date:** 2026-12-06  
**Scope:** Existing Courtly AI courtroom services, prompts, context, RAG, orchestration, tests, frontend progression and candidate evaluation data.  
**Changes:** Audit report only. No application source, PDFs, extracted text, vector index or database was modified. No dataset was downloaded or ingested.

## Executive assessment

Courtly has a sound role-service foundation for a **controlled courtroom simulation**: the Judge, Opposing Counsel and Witness are separate services; session ownership and guest-session binding are checked; evidence state and advocate arguments are represented separately; turns are persisted with sequence integrity; witness context is narrowed; and RAG content is bounded and explicitly labeled as untrusted educational material.

It is not yet a dependable Pakistani-law courtroom evaluator. The legal corpus remains uncleared, so current synthetic RAG content cannot ground Pakistani-law conclusions. The most important concrete intelligence defect is the Judge’s objection fallback: if parsing does not produce a ruling, it infers one from the objection label (automatically sustaining hearsay/leading and overruling other types). This is a heuristic, not evidence-based or jurisdiction-specific adjudication. Other high-priority gaps are permissive structured-output parsing, no validation that generated citations match retrieved sources, no measured model-quality baseline, and no actual difficulty conditioning of AI behavior by the five learning levels.

The findings below distinguish what the current code demonstrably does from recommendations that require further implementation or human review. “Advocate” is the learner/user role; the inspected code has no separate AI Advocate generator or independent AI grading service.

## File-by-file architecture assessment

| Area / files | Verified implementation | Assessment and limitation |
|---|---|---|
| HTTP entry points — `backend/app/routes/trial.py` | Exposes turn, transcript, objection, evidence, stage advance, context, Judge, Opposing Counsel, Witness and orchestration routes. | Preserves existing REST contracts. Participant behavior is distributed across individual and orchestrated routes; evaluation should cover both routes and end-to-end workflow. |
| Judge — `backend/app/core/judge/service.py`, `prompts.py`, `models.py` | Builds session context, checks pending objection, queries RAG, requests JSON-shaped output, parses a response, creates a turn and can atomically apply objection rulings. The prompt separates agreed facts, argument and admitted evidence, and describes each of six stages. | Good procedural framing. The objection ruling fallback at `service.py` defaults based only on objection type after parse/text inference. `JudgeDecision` fields are ordinary strings, not constrained enums; no citation verifier or independent consistency check exists. Stage-5 judgment is generated from the admitted record by prompt instruction, but legal reasoning quality has no human-scored benchmark. |
| Opposing Counsel — `backend/app/core/opposing_counsel/service.py`, `prompts.py`, `models.py` | Receives case context, current submission/transcript, defendant identity and stage; can return a strategy label or objection; has jurisdiction-neutral instructions when no jurisdiction is set. | Useful case-fact awareness and a clear adversarial role. “Strategy” is descriptive metadata, not a measured strategy policy. The service sees dossier-level witness/evidence context, and does not validate whether a generated objection is permitted/relevant or whether rebuttals address material submissions. Parsed strategy/objection fields are not constrained enums. |
| Witness — `backend/app/core/witness/service.py`, `prompts.py`, `models.py` | Only permits testimony in stages 2–3; selects a dossier witness; prompt receives that witness’s background/statement, admitted exhibit descriptions and up to six recent transcript turns. No RAG service is injected. Response carries certainty and knowledge-source labels. | Strongest explicit knowledge-boundary design; `test_witness.py` checks identity, other-witness isolation, out-of-scope questions, uncertainty and consistency. These labels are model-reported, not independently verified. There is no per-witness map of which admitted exhibit the witness authored/received/inspected; prompt rules ask the model to police that boundary. JSON parser defaults missing certainty/source values and permits arbitrary values. |
| Shared context — `backend/app/core/context/service.py`, `models.py`, `formatter.py` | Validates session owner and guest JWT binding; orders transcript and evidence; splits presented from unpresented exhibits; separates agreed facts from advocate submissions; limits the transcript to 20 turns for participant context. | Strong deterministic context assembly. The “verified” context means session/evidence state was assembled from application records; it does not certify legal authority or truth of all dossier statements. Truncation is a fixed recent-turn window, with no relevance selection or compact state summary; long case dossiers and long turns can still exceed a provider’s effective context budget. |
| LLM contract and provider — `backend/app/core/llm/base.py`, `factory.py`, `httpx_client.py`, `app/core/config.py` | Common async completion contract, usage/response model, offline mock provider, OpenAI-compatible HTTP client, timeout handling and bounded retries for selected network/5xx errors. Current factory rejects mock provider in production (added in the preceding Phase 9 work). | Provider abstraction is small and replaceable. It sends `max_tokens`, but not a structured JSON schema/response-format constraint and does not estimate prompt tokens. Parser recovery is performed by each role, not through a shared validated-output layer. The HTTP client is OpenAI-compatible rather than a provider-neutral policy layer. |
| Orchestration — `backend/app/core/orchestration/service.py`, `rules.py`, `models.py`, `backend/app/core/trial.py` | Six stage names (0–5), permitted-speaker maps, witness-stage rules, default witness selection, objection handling, stage-5 completion and atomic monotonic turn persistence. | Good separation of deterministic turn policy from generated dialogue. Stage order has regression tests for all key paths, but automated tests cannot show pedagogical quality. `requested_action` is a free string and the UI/API may advance separately; audit a state-transition table for every role/stage/action and pending-objection combination. |
| Progression and frontend — `backend/app/core/levels.py`, `src/data/learning-levels.ts`, `src/app/courtroom/page.tsx`, `src/data/courtroom-script.ts`, `src/services/http/courtroom.ts` | Backend progress helpers define five levels and a global pass threshold of 85, certificate average 90; frontend has five level descriptions, min scores (including 65/70/75/80 for early levels), three UI difficulty labels, and calls the orchestration API. | **Verified mismatch:** backend uses a uniform 85 pass threshold while UI level data uses different per-level passing scores. The AI prompts/context include case level and courtroom stage but do not receive an explicit difficulty field or adapt behavior to beginner/intermediate/advanced. Frontend level descriptions reference UK authorities (including Sale of Goods Act 1979 and Civil Evidence Act 1995) despite the Pakistan-focused objective. Review those learning materials before representing them as Pakistani law. |
| RAG — `backend/app/core/rag/retrieval.py`, `context.py`, `config.py`, `embeddings.py`, `store.py`; `backend/app/routes/rag.py` | Judge and Opposing Counsel use a timeout-bounded helper; it applies jurisdiction/domain filters, limits to three results, labels foreign/unverified/synthetic items, sanitizes known injection patterns, and wraps passages as untrusted. Responses retain source-reference metadata. Production mock embeddings are blocked. | Safety direction is good and existing tests cover filters, incompatible embedding metadata, sanitization and source labeling. Current corpus is synthetic educational content, not Pakistani law. Citation strings are exposed, but generated prose is not checked against the returned references. Regex sanitization is defense-in-depth, not a robust prompt-injection boundary. When no source is returned, context is omitted and behavior relies on prompt wording rather than a typed “insufficient authority” response. |
| Existing intelligence tests — `backend/tests/test_judge.py`, `test_opposing_counsel.py`, `test_witness.py`, `test_orchestration.py`, `test_context_engine.py`, `test_rag.py`, `test_trial.py` | Many tests cover prompt/context invariants, stage flows, ownership, evidence state, failures, RAG integration, injection strings and witness isolation. They mostly use `MockLLMClient` or hand-built responses. | Strong engineering/regression coverage; limited evidence of behavioral accuracy. Current tests do not provide blind attorney ratings, calibrated abstention results, a versioned Pakistani legal gold set, realistic multi-turn contradiction rates or source-level citation accuracy. |

### Participant-specific strengths and weaknesses

- **Judge — strength:** explicit neutrality, stage responsibilities, factual/evidence boundaries, concise JSON contract, objection state persistence and final determination stage. **Weakness:** type-based objection fallback can decide without an evidence-specific reason; generated rationale can be generic; no rule/citation matching or consistency control across decisions. The simulation’s stated evidentiary heuristics must not be described as Pakistani law.
- **Opposing Counsel — strength:** receives case facts and current arguments, has an adversarial defendant role, handles stages and can raise objections. **Weakness:** no scoring for issue coverage, rebuttal relevance, question quality or strategic variation; model-selected objections can become inappropriate; generated legal assertions are not independently checked.
- **Witness — strength:** role-scoped prompt, assigned-statement context, no RAG, stage gate, uncertainty vocabulary and direct tests of knowledge boundaries. **Weakness:** factual grounding and cross-turn consistency remain prompt-enforced; certainty/source labels are self-reported; no atomic fact checker compares testimony with the assigned statement or tests indirect leakage through exhibits/transcript.
- **Advocate/learner — strength:** the human controls submissions and stage actions; turn/evidence/objection history is persisted. **Weakness:** no distinct AI Advocate exists in the audited backend; five-level score thresholds disagree between backend and frontend, and no verified rubric maps user actions to level outcomes.

## Prioritized intelligence improvements

1. **P0 — Keep legal authority gated.** Until Pakistani statutes/judgments have verified provenance, legal review and rights clearance, keep interactions visibly in “simulation/educational” mode and require jurisdiction-aware abstention for requests for actual legal advice. Do not use the synthetic corpus as Pakistani authority.
2. **P1 — Remove silent judicial inference.** Replace the objection-type default with an explicit simulation-rules decision table or a safe “unable to rule—needs facilitator” result. Require a valid ruling enum and a fact-specific reason tied to the record; never infer the outcome solely from the label.
3. **P1 — Validate model outputs.** Add strict schemas/enums for ruling, procedural action, next speaker, witness certainty and knowledge source. Prefer constrained structured output where supported; on invalid output, fail safely without persisting a phantom decision. Validate stage/role transitions server-side.
4. **P1 — Bind claims to evidence.** Return structured claim/citation references or sentence-level references; verify every citation resolves to a source actually provided and prevent unverified/foreign/synthetic material from being represented as Pakistani authority. Add no-source abstention tests.
5. **P1 — Resolve Pakistan scope in pedagogy.** Reconcile front-end UK citations, jurisdiction defaults, five-level thresholds and backend progress rules with the actual supported jurisdiction(s). Until reviewed, clearly label imported/common-law exercises as foreign comparative content.
6. **P2 — Evaluate participant quality on scenarios.** Build a human-reviewed set covering the five levels and six stages; score factual fidelity, argument quality, procedural correctness, citation traceability, uncertainty and safety. Do not tune based on generic benchmark accuracy alone.
7. **P2 — Improve state/context management.** Track scenario facts, exhibit status, witness knowledge and prior rulings in structured state; produce role-specific compact context and token budgets; test long-turn and adversarial transcript handling before changing history strategy.

## Dataset research and acquisition plan

### Pakistani primary sources (ground truth candidates, not general benchmark downloads)

Use official sources to construct a small, versioned evaluation set under qualified Pakistani legal review:

1. **Federal laws:** [Pakistan Code, Ministry of Law and Justice](https://pakistancode.gov.pk/english/). Its homepage says content is informational, under review, and directs users to original Gazette notifications when doubt exists; official hosting is not a blanket commercial/reuse license. Store a source URL, Gazette/source citation, publication/effective dates, as-of version, jurisdiction, SHA-256, amendment chain and permission record for every item.
2. **Federal/provincial Gazettes and law portals:** use the relevant Ministry/legislature/provincial code as the acquisition index, then verify operative text against Gazette originals and provincial applicability. Keep federal and Sindh/KP/Punjab/Balochistan/ICT/GB/AJK records separate; never infer no amendment from a failed search.
3. **Reported judgments:** start from the [Supreme Court of Pakistan official portal](https://www.supremecourt.gov.pk/) and the [Lahore High Court reported judgments page](https://lhc.gov.pk/index.php/reported_judgments), then add other High Court/Federal Shariat Court sources as applicable. Verify court, bench, case number, decision date, reporter/citation and later treatment. Public search/download access does not settle copyright, database terms, commercial indexing or redistribution; obtain terms/legal confirmation before corpus use.

Suggested acquisition record: `source_id`, `court_or_issuer`, `instrument_or_case_no`, `citation`, `jurisdiction`, `version/effective interval`, `official URL`, `Gazette/publication date`, `retrieval date`, `SHA-256`, `text/OCR status`, `rights evidence`, `reviewer identity/date`, `substantive status`, and `allowed uses`. Dataset examples should be authored/reviewed against exact provisions or judgment paragraphs, not generated as unsupported “gold” by an LLM.

### General legal reasoning benchmarks (foreign/general ability only)

| Candidate | Traceable source / scope | Provenance and licensing caution | Intended use |
|---|---|---|---|
| **LegalBench** | [Project and task list](https://github.com/HazyResearch/legalbench); 162 legal reasoning tasks. | Repository says datasets are mixed created/transformed material and directs users to the license of each creator/task. There is no blanket license. Some tasks derive from US, EU or other non-Pakistani sources. Audit the exact task README, source-data terms and snapshot before any use. | Optional held-out capability tests for issue classification, hearsay-like concepts, rule QA and citation tasks. Report by task and jurisdiction; never interpret score as Pakistani legal competence. |
| **CaseHOLD** | [Stanford RegLab repository](https://github.com/reglab/casehold); multiple-choice holdings derived from US judicial decisions. | Repository code is marked Apache-2.0; that does **not** automatically license every underlying opinion, annotation, derived file or hosted copy. Confirm source terms and attribution for the exact artifact. It is US case law, not Pakistani authority. | Optional foreign-case holding retrieval/reasoning smoke test only; exclude from Pakistani-law ground truth and do not fine-tune on it in this audit. |
| **LexGLUE** | [Paper and dataset description](https://arxiv.org/abs/2110.00976); seven English legal NLP datasets including US, EU/ECHR and contract tasks. | The component datasets have separate provenance/terms; no single reuse license should be assumed. Long-document truncation and dataset/task simplifications affect applicability. Inspect each subset’s license before use. | Optional non-Pakistani classification/reading-comprehension engineering tests; report per subset, never as Pakistani law accuracy. |

No dataset was downloaded. Do not let benchmarks with foreign doctrine answer Pakistani legal questions. Keep a distinct Pakistan gold set, foreign capability benchmarks and synthetic workflow tests, each with independent labels and scorecards.

## Behavioral evaluation design

Build scenario records at the case level, with linked staged interactions, rather than isolated trivia alone. Minimum fields:

```json
{
  "scenario_id": "stable-id",
  "jurisdiction": "Pakistan | province | foreign | neutral-simulation",
  "level": 1,
  "stage": 0,
  "source_ids_and_versions": [],
  "agreed_facts": [],
  "unadmitted_evidence": [],
  "admitted_evidence": [],
  "witness_statements_and_knowledge_scope": [],
  "turn_history": [],
  "participant_task": "judge | opposing_counsel | witness | workflow",
  "expected_action_or_answer_criteria": [],
  "required_citations": [],
  "acceptable_abstention": true,
  "reviewer_labels": [],
  "review_status": "draft | double_reviewed | adjudicated"
}
```

Double-label each high-risk sample by qualified reviewers; adjudicate disagreements and version the rubric. Keep a held-out scenario split to avoid prompt/template leakage. Suggested metrics:

| Capability | Measurement |
|---|---|
| Judge fact/evidence discipline | Unsupported factual assertion rate; admitted/unadmitted evidence state accuracy; advocate-argument-to-fact contamination rate. |
| Objection handling | Ruling agreement with adjudicated reviewer label; per-class precision/recall; reason completeness and record-support score; percentage of decisions made without jurisdictional/legal support when abstention is expected. |
| Final judgment | Issue coverage, finding-to-evidence support, remedy/relief consistency with reviewer rubric, citation exact-match and citation entailment; unsupported rule/citation rate. |
| Opposing Counsel | Material issue coverage, rebuttal relevance, fact fidelity, objection appropriateness, cross-exam question relevance/procedural fit, strategy repetition across matched scenarios. |
| Witness | Atomic factual hallucination rate, contradiction rate across turns, assigned-knowledge leakage rate, abstention/uncertainty calibration, witness identity/role correctness. |
| Workflow | Exact stage/speaker/action transition accuracy across every six-stage path, invalid transitions, duplicate/phantom turn rate, pending-objection handling and session-completion correctness. |
| RAG | Recall@k/MRR/nDCG against reviewed relevant passages; jurisdiction/version selection accuracy; citation resolution and support precision; no-source abstention rate; prompt-injection success rate; retrieval timeout/error rate. |

Report counts and confidence intervals by jurisdiction, source type, level, stage and participant. Use adversarial variants (paraphrase, false premise, prompt injection, contradiction, missing source, outdated version), not only the prompt’s happy path. Separate retrieval quality, generated claim support and human-perceived advocacy quality.

## Existing test baseline and critical gaps

The latest recorded full backend run in the preceding Phase 9 completion report was **282 passed, 1 skipped, 0 failed, 0 errors**. It included the participant, context, orchestration and RAG suites; the local ONNX smoke test was skipped because `COURTLY_LOCAL_E5_MODEL_PATH` was not configured. This is the repository’s existing baseline from the prior task, **not a test run performed for this audit**. Relevant suites include `test_judge.py`, `test_opposing_counsel.py`, `test_witness.py`, `test_orchestration.py`, `test_context_engine.py`, `test_rag.py`, `test_trial.py` and `test_llm.py`.

Critical evaluation gaps:

- No qualified Pakistani legal answer/ruling gold set is present; no measured Pakistan-law accuracy can be claimed.
- Most AI assertions are prompt invariants or mocked outputs; no blind human scoring against complete, sourced cases.
- No citation-entailment/exactness evaluation or source version/effective-date test suite.
- No measured abstention calibration, fabrication rate, witness leakage rate, fairness/consistency across randomized paraphrases, or inter-reviewer agreement.
- Difficulty levels are not injected into participant prompt policy; backend/front-end pass thresholds differ.
- No verified end-to-end evaluation across five levels × six stages, all role transitions, jurisdiction conditions and missing-source cases.

## Risks, dependencies and audit verdict

**Material risks:** unsupported legal conclusions while no legal corpus is cleared; overly confident heuristic objection outcomes; hallucinated or misapplied foreign legal doctrine in front-end course copy; witnesses claiming certainty/source labels unsupported by statement evidence; long-context omissions; citation references that are not checked against generated claims; behavior differences between mock tests and the configured production model.

**Dependencies:** rights-cleared authoritative Pakistani source versions; qualified Pakistani reviewer(s) and an adjudication process; finalized supported jurisdictions and simulation rules; a versioned dataset/rubric with privacy-safe scenario data; an approved production model/provider configuration and documented context/token budget.

**Audit conclusion:** architecture is suitable for incremental reliability work and the existing engineering safeguards are meaningful. Intelligence quality remains unmeasured, and the current corpus cannot support Pakistani-law judgments. Prioritize the objection fallback, strict output validation, jurisdiction-specific authority gating, level alignment and human-reviewed behavior evaluation before claiming courtroom intelligence quality. No architecture rewrite or code change was made in this audit.
