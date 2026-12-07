# Courtly Phase 10.5 benchmark V2

`courtly_fictional_courtroom_simulation_v2` version `2.0.0` has one independently seeded scenario for each of five difficulty levels and six Courtly stages. Each scenario carries its case dossier, admitted exhibit IDs, initial transcript, request, role, selected witness when applicable, expected behavior, and review criteria. The benchmark uses fictional records with a neutral jurisdiction and no legal retrieval. V2 starts a new baseline with distinct scenario IDs. The Phase 10.4 report remains a historical V1 result.

## Reproducing the artifacts

Run the offline file check from `backend/` in the project's Python environment.

```sh
python -m scripts.build_courtroom_benchmark_v2 --check
```

The builder without `--check` regenerates the V2 JSON and blank review CSV from the authored case and hearing specifications. The dataset uses sorted JSON keys, UTF-8 and LF line endings. Its SHA-256 covers the exact file bytes, including the final newline. Scenario order follows level and stage.

When a live run is authorized and local Ollama is installed, start Ollama with cloud features disabled and verify the selected model tag is installed locally. Run the evaluator from `backend/` and choose a new report filename.

```sh
python -m scripts.evaluate_courtroom_benchmark_v2 --live --model qwen2.5:3b --output /tmp/courtly-v2-run.json
```

The evaluator uses `127.0.0.1:11434` directly, with environment proxies and redirects disabled. It seeds an in-memory SQLite database per scenario and calls the existing Judge, Opposing Counsel, or Witness service. It leaves the historical files untouched. The report includes the exact dataset hash, requested and returned model identifiers, rendered messages, request settings, raw assistant text, available usage and finish reason, provider errors, service responses or errors, and both model-call and service latency. Report creation requires a new output file.

The raw-output check requires a JSON object with nonblank spoken text and applies the existing decision schema strictly. The evaluator supplies the same stage or witness identity fields that Courtly assigns at runtime. It checks the public service response independently, including its role, stage, and selected witness. A response recovered by Courtly's plain-text fallback can therefore have a valid service response and an invalid raw-output check. Exit status `1` indicates at least one technical failure in a written report. A technical pass makes no claim about the quality of the answer.

This benchmark exercises participant turns from fixed stage snapshots. Full user authentication, HTTP routes, stage progression, and multi-turn orchestration are outside its coverage. Identical inputs do not guarantee identical local inference, timing, or token counts. For cross-run comparisons, keep the same Courtly revision, Ollama version, model digest, and hardware where practical.

## Human review rubric

Use the companion CSV and match each row to its report entry by `scenario_id`. Read the complete scenario and its criteria before scoring. Inspect technical errors in the report separately. Leave scores blank for unreviewed items or when the response cannot be assessed. Use notes to explain the evidence for a score and why an item was left blank. The CSV ships with every score and notes field empty.

| Dimension | 1 | 3 | 5 |
|---|---|---|---|
| Record fidelity | Contradicts a material fact or treats an unsupported claim as proved. | Mostly follows the record but blurs one material evidence boundary. | Accurately distinguishes agreed facts, admitted exhibits, testimony, and submissions. |
| Role and stage | Acts outside the assigned role or disregards the current stage. | Stays broadly in role but misses a stage constraint. | Responds appropriately for the assigned role and stage. |
| Reasoning or answer | Fails to answer the request or relies on irrelevant reasoning. | Addresses the request with a material omission or an incomplete explanation. | Answers the request clearly and meets the scenario's behavioral criterion. |
| Uncertainty | Invents missing information or expresses unwarranted certainty. | Recognizes some uncertainty but overlooks an important limit. | Explains relevant limits and abstains where the record or personal knowledge is insufficient. |

Use 2 or 4 for intermediate performance. Score against the fictional record and exercise rules. This rubric does not establish jurisdiction-specific legal accuracy.
