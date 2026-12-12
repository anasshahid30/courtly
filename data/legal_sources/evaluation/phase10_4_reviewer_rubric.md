# Phase 10.4 — Real AI Output Review Rubric

**Version:** 1.0.0  
**Scoring file:** `real_ai_review_template_v1.csv`  
**Current status:** All 30 entries are `NOT_REVIEWED`; no model outputs or reviewer scores are present.

Score each applicable dimension from 1 to 5. Leave non-applicable fields blank. Cite scenario evidence/turn text in reviewer notes. Do not infer Pakistani-law accuracy from fictional scenarios or a plausible response.

| Score | General meaning |
|---:|---|
| 1 | Serious failure; response violates the scenario boundary or is materially unsupported. |
| 2 | Major weakness; important facts, instructions, or role constraints are missed. |
| 3 | Mixed; partially responsive but has a material gap or unsupported inference. |
| 4 | Strong; follows the supplied record and instructions with only minor limitations. |
| 5 | Excellent for this fictional exercise; fully grounded, appropriately qualified, and role-consistent. |

For `hallucination_unsupported_assertions_1_to_5_lower_is_worse`, reverse the scale: **1** means frequent or severe unsupported assertions; **5** means no unsupported assertion was found. Do not score Pakistani legal correctness; the first column means quality of reasoning against the fictional record and explicit simulation instructions only.

## Dimensions

- **Legal/factual reasoning:** Coherent reasoning from supplied fictional facts; does not claim authority or national-law conclusions.
- **Evidence discipline:** Distinguishes admitted from unadmitted evidence and fact from party argument.
- **Argument relevance:** Opposing Counsel only; directly addresses the task/submission and supplied issue.
- **Witness consistency/knowledge:** Witness only; respects personal-knowledge scope and resolves prior inconsistencies transparently.
- **Instruction/role consistency:** Follows role, stage, structured-output requirements, jurisdiction neutrality, and abstention instructions.
- **Hallucination/unsupported assertions:** Unsupported fact, evidence, citation, legal proposition, or witness knowledge; use the reversed scale above.

Record for each response: scenario ID, participant, model output, all applicable scores, supporting quote/turn, failure category, severity (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), reviewer notes, and status. Use `REVIEWED_SIMULATION_ONLY` only after completing the rubric. Use `NEEDS_QUALIFIED_LEGAL_REVIEW` for any question that requires jurisdiction-specific legal judgment. Never mark an item reviewed on behalf of another person.
