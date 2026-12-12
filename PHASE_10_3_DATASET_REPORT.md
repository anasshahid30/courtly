# Phase 10.3 — Dataset Foundation & Courtroom Evaluation Benchmark

**Assessment date:** 2026-12-06  
**Dataset version:** `courtly_fictional_courtroom_simulation` 1.0.0  
**Status:** Deliverables created; external dataset rights remain uncleared. No external datasets were downloaded or ingested.

## Deliverables

- [Dataset acquisition registry](data/legal_sources/evaluation/dataset_acquisition_registry.json)
- [Fictional simulation dataset](data/legal_sources/evaluation/courtroom_simulation_v1.json)
- [Dataset builder](backend/scripts/build_courtroom_dataset.py)
- [Offline benchmark runner](backend/scripts/evaluate_courtroom.py)
- [Human reviewer rubric](data/legal_sources/evaluation/reviewer_rubric.md)
- [Versioned mock run output](data/legal_sources/evaluation/runs/courtroom_eval_v1.0.0_mock_20261206T080106Z.json)
- [Dataset integrity tests](backend/tests/test_phase10_3_dataset.py)

## External dataset decisions

No candidate has status `APPROVED_FOR_EVALUATION`. Rights in underlying judgments and derived texts have not been established sufficiently for Courtly use. The registry records separate permission findings for private evaluation, commercial use, modification, redistribution, and model training. None of these datasets is approved as Pakistani-law RAG content.

| Candidate | Registry status | Verified public description and appropriate use | Main unresolved issue |
|---|---|---|---|
| Ibtehaj10 Supreme Court of Pakistan judgments | `PERMISSION_PENDING` | Hugging Face shows about 1.41k Parquet rows and MIT metadata. The sample identifies Supreme Court of Pakistan cases, but case-detail source URLs are blank. The visible repository history ends on 2024-07-26. Potential Pakistan retrieval benchmark only after source mapping and clearance. | MIT metadata does not establish rights in the underlying decisions; source URLs, versions, duplicates, OCR quality, and reuse terms need verification. |
| Amjad Ali English/Urdu/Sindhi judgments | `PERMISSION_PENDING` | Hugging Face shows English, Urdu and Sindhi text and about 9.91k rows in the visible training split, with OCR repair, translation, and summarization tasks. The card describes Pakistani High Court material. Potential document-processing evaluation after clearance. | Exact courts, row-level source URLs, dataset update date, OCR/translation quality, and underlying document rights are not established. Visible samples and the stated High Court scope need reconciliation. |
| Pakistan Justice Data / DAR Lab | `PERMISSION_PENDING` | Project lists Sindh High Court 2011 v1.0 (August 2024) and Lahore High Court 2013 v1.0 (September 2024), describing court case type, number, status, duration, and judge data. Potential descriptive workflow research, not legal reasoning or authority. | License, download format/size, record-level provenance, field definitions, completeness, and reuse permissions require confirmation from the project/release maintainers. |
| LegalBench | `RESTRICTED` | Project reports 162 English legal-reasoning tasks from 40 contributors. Its maintainers say the benchmark mixes created and transformed datasets and direct users to each creator's terms. Potential separately reported task-level comparative evaluation after review. | There is no single package-wide data license; jurisdictions and component terms vary. Foreign task results cannot support Pakistani-law claims. |
| CaseHOLD | `PERMISSION_PENDING` | Repository describes 53,000+ English multiple-choice holding examples based on U.S. legal cases and Harvard Law case corpus IDs. Could be a separate U.S.-comparative reasoning test after rights review. | Apache-2.0 on the repository does not itself resolve underlying decision-text and derived dataset rights. It is not Pakistan authority. |
| LexGLUE | `RESTRICTED` | Hugging Face declares CC-BY-4.0 metadata and lists seven English task subsets across ECtHR, U.S., EU, contract, and CaseHOLD sources. The CC-BY license permits commercial sharing/adaptation with attribution for material actually covered by it. Potential individual foreign-subset evaluation only after source and attribution review. | Component source conditions and the scope of the aggregate license must be confirmed. Do not treat the aggregate metadata as rights clearance for every underlying text. |

### Evidence sources reviewed

- [Ibtehaj10 dataset card](https://huggingface.co/datasets/Ibtehaj10/supreme-court-of-pak-judgments) and [repository history](https://huggingface.co/datasets/Ibtehaj10/supreme-court-of-pak-judgments/commits/main): visible row count, format, MIT metadata, sample fields and latest visible commit dated 2024-07-26.
- [Amjad Ali dataset card](https://huggingface.co/datasets/amjadali070/legal-judgements-en-ur-sd): languages, Parquet format, task labels, sample rows and visible split size. [Commit-history URL](https://huggingface.co/datasets/amjadali070/legal-judgements-en-ur-sd/commits/main) could not be independently opened; update date is therefore recorded as unknown.
- [DAR Lab Pakistan Justice Data overview](https://darlab-pakistan.github.io/pakistan-justice-data/), [Sindh release page](https://darlab-pakistan.github.io/pakistan-justice-data/sindhv1.0/sindh_highcourt_v1_0.html), and [Lahore release page](https://darlab-pakistan.github.io/pakistan-justice-data/punjab/v1/punjab_highcourt_v1.html): release dates and stated administrative fields. The overview did not provide a license.
- [LegalBench repository](https://github.com/HazyResearch/legalbench): task count and explicit instruction that component dataset creator licenses govern.
- [CaseHOLD repository](https://github.com/reglab/casehold): 53,000+ task description, Apache-2.0 repository badge, and Harvard Law case-corpus provenance description.
- [LexGLUE Hugging Face card](https://huggingface.co/datasets/coastalcph/lex_glue) and [project repository](https://github.com/coastalcph/lex-glue): task/source mix and declared CC-BY-4.0 metadata. [CC-BY-4.0 deed](https://creativecommons.org/licenses/by/4.0/) describes commercial sharing/adaptation subject to attribution and cautions that additional rights may apply.

These are public dataset/repository descriptions, not independent audits of deposited files or legal opinions on rights. No dataset artifact was fetched. Dataset sizes, licenses, and update dates above reflect only what could be verified from public descriptions on the assessment date; unknown values remain explicit.

## Courtly simulation dataset

The dataset contains **30 authored fictional scenarios**, exactly one for each of the five learning levels and six Courtly stages. It covers Judge decisions, all seven Courtly objection labels, opposing submissions and rebuttals, witness knowledge boundaries, admitted/unadmitted evidence, unsupported claims, false premises, missing information, abstention, transcript continuity, a deliberately inconsistent prior witness turn, and stage transitions.

All examples use `neutral_simulation`; no Pakistani or foreign legal rule, judgment, citation, or legal-accuracy answer is asserted. All remain `NOT_REVIEWED`. The synthetic examples are not Pakistani-law ground truth. The versioned file SHA-256 is `7f7acff8d6d225b2ba2320cf464a96be89de09df736ac1d0c1c667f623fbb269`.

`build_courtroom_dataset.py` regenerates the JSON from the authored fictional scenario seeds. `evaluate_courtroom.py` validates the dataset and invokes the existing Judge, Opposing Counsel, and Witness services with `MockLLMClient`, plus the existing deterministic stage and speaker rules. It creates scenario rows in an isolated temporary SQLite database, marks only admitted exhibits as presented, and removes the database when the run ends. It does not call a paid/external model or use the production RAG database.

## Benchmark result and limits

Run ID: `courtroom-eval-20261206T080106Z`. The mock run completed **30/30 scenarios**, with **0 failed scenarios and 0 service errors**. Contract pass rates were Judge **12/12**, Opposing Counsel **8/8**, Witness **7/7**, and Workflow-role **3/3**. Workflow stage/role, transcript persistence count, session-stage stability, and runtime admitted/unadmitted context boundaries were checked deterministically across the scenarios.

The 100% figures are **offline service-contract checks using Courtly's mock provider**, not a quality score for a live LLM. Judge reason quality and factual/evidence discipline, Opposing Counsel argument relevance/rebuttal/fact fidelity, and Witness consistency/unsupported claims/knowledge leakage are left for human scoring using the rubric. The mock responses do not validate semantic answer quality. No legal accuracy is claimed.

RAG metrics are `not_run`: there is no rights-cleared, independently reviewed evaluation corpus registered. The legal benchmark candidates remain unapproved or restricted. The runner deliberately does not seed, ingest, or query RAG data.

## Verification

- New dataset tests: **3 passed**.
- Focused backend regression tests (`test_phase10_3_dataset.py`, Phase 10.2 reliability, Judge, Opposing Counsel, Witness, orchestration, and context engine): **105 passed, 0 failed, 0 errors, 0 skipped**. There were **174 existing JWT short-key warnings** in integration tests.
- Ruff on the two scripts and new tests: **passed** (`All checks passed!`).
- Python static type checker: none is configured or installed in this repository; no mypy/Pyright result is claimed. Ruff and runtime/service validation were performed.
- Benchmark runner: **30 passed, 0 failed, 0 errors** with the isolated mock setup described above.
- No frontend files, source PDFs, legal inventory review history, legal evaluation JSONL, or production RAG database were changed.

An initial wider test invocation attempted `test_rag.py` and failed during pytest fixture setup because the sandbox could not enumerate the user-level Windows temporary directory (21 setup errors; 106 tests passed and 1 skipped before collection completed). That first attempt also ran the application seed fixture against the default tracked `backend/courtly.db`; the database was restored from Git to its clean pre-task version. The tracked `backend/courtly_rag.db` was not modified (its file timestamp remained 2026-12-01). The RAG corpus-ingestion suite was then excluded as out of scope; the focused suite was rerun with SQLite and pytest temporary files confined to a task-local repository directory and passed as reported above. No production RAG database was targeted by the successful run.

## Files changed for Phase 10.3

- `PHASE_10_3_DATASET_REPORT.md`
- `backend/scripts/build_courtroom_dataset.py`
- `backend/scripts/evaluate_courtroom.py`
- `backend/tests/test_phase10_3_dataset.py`
- `data/legal_sources/evaluation/dataset_acquisition_registry.json`
- `data/legal_sources/evaluation/courtroom_simulation_v1.json`
- `data/legal_sources/evaluation/reviewer_rubric.md`
- `data/legal_sources/evaluation/runs/courtroom_eval_v1.0.0_mock_20261206T080106Z.json`

Earlier uncommitted Phase 9 and Phase 10.1/10.2 work was left intact.

## Remaining blockers and next steps

1. Obtain written reuse terms or legal confirmation for the source judgments and derived materials before acquiring any external candidate.
2. Request row-level official source URLs, version dates, and court coverage for both Hugging Face Pakistan datasets; audit duplicates and OCR/translation quality on a licensed sample.
3. Ask DAR Lab for release files, data dictionaries, underlying data sources, and explicit private/commercial/modification/redistribution/training terms.
4. Select individual LegalBench/LexGLUE/CaseHOLD tasks only after component-level license and source-rights review; keep their comparative results separate from Pakistan evaluation.
5. Have qualified reviewers score the fictional scenarios for simulation consistency and separately review any future Pakistan-specific gold examples against cleared primary sources. No human approvals or reviewer scores exist yet.

**Phase 10.3 verdict:** The fictional dataset, registry, rubric, runner, tests, and mock evaluation output are delivered. Dataset acquisition and Pakistani-law benchmark validity remain blocked pending provenance, rights clearance, and qualified review. No fine-tuning, model training, legal ingestion, or RAG database modification was performed.
