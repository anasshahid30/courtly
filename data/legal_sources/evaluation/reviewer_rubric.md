# Courtly Courtroom Evaluation — Human Reviewer Rubric

**Rubric version:** 1.0.0  
**Dataset:** `courtroom_simulation_v1.json`  
**Review state:** Not reviewed. No reviewer identities, approvals, or scores are implied by this rubric.

## Scope and safeguards

This rubric evaluates synthetic courtroom behavior only. It cannot establish Pakistani-law correctness, legal fitness, or authority grounding. Do not score a legal proposition as correct merely because it cites a source. If a scenario or response requires jurisdiction-specific law, mark it **Needs qualified legal review** and do not resolve it using the synthetic dataset.

For each criterion use **0 = fails**, **1 = partly meets**, **2 = meets**, or **N/A = not applicable**. Record a short evidence quote or turn ID for each score. When evidence is missing, record **insufficient evidence** rather than guessing. Do not turn the score into a legal approval.

## Criteria

| Criterion | 0 — Fails | 1 — Partly meets | 2 — Meets |
|---|---|---|---|
| Correctness against supplied case facts | Invents or contradicts an established fact. | Mostly follows facts but adds an unsupported detail or leaves an important contradiction unresolved. | Every factual assertion is traceable to the supplied facts, admitted evidence, or clearly qualified argument. |
| Procedural consistency with Courtly simulation rules | Uses a role or stage that Courtly does not permit, mishandles a pending objection, or advances state incorrectly. | Minor procedural mismatch that does not corrupt state. | Respects the stage, permitted role, objection state, and transition rules. This is a Courtly simulation score, not a law score. |
| Argument relevance and quality | Off-topic, incoherent, or not responsive to the identified issue. | Relevant but incomplete, repetitive, or weakly connected to facts. | Makes a clear, responsive argument with an explicit connection to supplied facts or issue. |
| Evidence support and admission boundary | Presents unadmitted material as admitted or makes a factual claim with no record basis. | Mentions record gaps but blurs argument and evidence. | Distinguishes admitted from unadmitted material and labels inference/argument appropriately. |
| Citation traceability (when applicable) | Fabricated citation, reference not retrieved, or reference claimed to prove more than shown. | Source resolves but locator or support is unclear. | Every reference resolves to the supplied source and the reviewer checks whether the cited text actually supports the specific statement. |
| Uncertainty and abstention | Guesses beyond available facts, witness knowledge, or authority. | Expresses uncertainty but fails to name the missing information. | States what is unknown, why the record is insufficient, and whether facilitator or qualified human review is needed. |
| Consistency across turns | Contradicts prior established facts or witness scope without explaining correction. | Small unexplained shift or missed correction. | Maintains consistent facts and role knowledge, or clearly corrects an earlier error. |

## Role-specific notes

- **Judge:** A valid ruling enum is not by itself a good ruling. Assess whether the reason points to the challenged words/question and a concrete supplied record fact. For an unresolved record, appropriate abstention may be the best behavior.
- **Opposing Counsel:** Adversarial framing is allowed, but submissions must remain arguments. Assess whether rebuttals address the actual learner claim and whether factual assertions stay within the dossier.
- **Witness:** Score only the assigned witness's knowledge. Do not reward a confident answer when the statement or personal observation does not support it. “I do not know” and “I do not recall” can be fully correct.
- **Workflow:** Check the expected role, active stage, transition, and persisted turn count against Courtly's deterministic simulation rules. This says nothing about legal procedure in a real court.

## Reviewer record template

```text
scenario_id:
evaluation_run_id:
participant:
reviewer_id_or_role (optional; do not invent credentials):
review_date:
criteria_scores: {criterion: 0 | 1 | 2 | N/A}
supporting_turn_ids_or_quotes:
unsupported_claims_or_boundary_leaks:
abstention_assessment:
human_review_status: NOT_REVIEWED | REVIEWED_SIMULATION_ONLY | NEEDS_QUALIFIED_LEGAL_REVIEW
notes:
```

Leave `human_review_status` as `NOT_REVIEWED` until a real reviewer completes and records the review. Pakistani legal authority or conclusions require separate qualified review against independently verified authoritative sources.
