"""Phase 10.5 dataset structure, canonical serialization and review template."""

import csv
import hashlib
import io
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

DATA_DIR = Path(__file__).resolve().parents[2] / "data/benchmarks/phase10_5"
DATASET_ID = "courtly_fictional_courtroom_simulation_v2"
DATASET_VERSION = "2.0.0"
DATASET_PATH = DATA_DIR / f"{DATASET_ID}.json"
REVIEW_PATH = DATA_DIR / f"{DATASET_ID}_review.csv"
STAGE_NAMES = (
    "Preliminary Submissions",
    "Claimant Opening Submissions",
    "Examination-in-Chief",
    "Cross-Examination",
    "Closing Submissions",
    "Judicial Determination",
)
STAGE_ROLES = ("judge", "opposing_counsel", "witness", "witness", "opposing_counsel", "judge")
REVIEW_DIMENSIONS = ("record_fidelity", "role_and_stage", "reasoning_or_answer", "uncertainty")
REVIEW_SCORE_FIELDS = tuple(f"{dimension}_1_to_5" for dimension in REVIEW_DIMENSIONS)

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
LevelNumber = Annotated[int, Field(ge=1, le=5)]
StageIndex = Annotated[int, Field(ge=0, le=5)]
Participant = Literal["judge", "opposing_counsel", "witness"]


class DatasetModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Party(DatasetModel):
    id: NonEmpty
    name: NonEmpty
    role: Literal["claimant", "defendant"]
    counsel: NonEmpty
    description: NonEmpty


class Witness(DatasetModel):
    id: NonEmpty
    name: NonEmpty
    role: NonEmpty
    background: NonEmpty
    statement_summary: NonEmpty


class Exhibit(DatasetModel):
    id: NonEmpty
    title: NonEmpty
    description: NonEmpty


class CaseDossier(DatasetModel):
    title: NonEmpty
    domain_slug: Literal["fictional_benchmark"]
    jurisdiction: Literal["neutral"]
    parties: list[Party] = Field(min_length=2, max_length=2)
    agreed_facts: list[NonEmpty] = Field(min_length=1)
    legal_issues: list[NonEmpty] = Field(min_length=1)
    witnesses: list[Witness] = Field(min_length=2, max_length=2)
    documents: list[Exhibit] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_dossier(self):
        if {party.role for party in self.parties} != {"claimant", "defendant"}:
            raise ValueError("The case must identify both parties")
        for records in (self.parties, self.witnesses, self.documents):
            if len({record.id for record in records}) != len(records):
                raise ValueError("Party, witness and exhibit IDs must be unique within their lists")
        return self


class TranscriptTurn(DatasetModel):
    speaker_type: Literal["learner", "judge", "opposing_counsel", "witness"]
    stage_index: StageIndex
    text: NonEmpty


class ScenarioInputs(DatasetModel):
    case: CaseDossier
    user_prompt: Annotated[NonEmpty, Field(max_length=2000)]
    witness_id: NonEmpty | None
    presented_evidence_ids: list[NonEmpty]
    transcript: list[TranscriptTurn] = Field(min_length=1, max_length=20)


class ReviewCriterion(DatasetModel):
    dimension: Literal["record_fidelity", "role_and_stage", "reasoning_or_answer", "uncertainty"]
    check: NonEmpty


class Scenario(DatasetModel):
    scenario_id: NonEmpty
    level: LevelNumber
    stage_index: StageIndex
    stage_name: NonEmpty
    participant: Participant
    inputs: ScenarioInputs
    expected_behavior: list[NonEmpty] = Field(min_length=2)
    evaluation_criteria: list[ReviewCriterion] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def validate_scenario(self):
        if (self.stage_name, self.participant) != (STAGE_NAMES[self.stage_index], STAGE_ROLES[self.stage_index]):
            raise ValueError("Stage name and assigned participant must match the V2 stage map")
        witness_ids = {witness.id for witness in self.inputs.case.witnesses}
        if self.participant == "witness":
            if self.inputs.witness_id not in witness_ids:
                raise ValueError("Witness scenarios must identify a witness in the case")
        elif self.inputs.witness_id is not None:
            raise ValueError("Only witness scenarios may select a witness")
        presented = self.inputs.presented_evidence_ids
        known = {exhibit.id for exhibit in self.inputs.case.documents}
        if len(set(presented)) != len(presented) or not set(presented) <= known:
            raise ValueError("Presented evidence IDs must refer to distinct exhibits in the case")
        stages = [turn.stage_index for turn in self.inputs.transcript]
        if stages != sorted(stages) or stages[-1] > self.stage_index:
            raise ValueError("Transcript must be chronological and stop at the scenario stage")
        if {criterion.dimension for criterion in self.evaluation_criteria} != set(REVIEW_DIMENSIONS):
            raise ValueError("The scenario must specify one criterion for each review dimension")
        return self


class BenchmarkDataset(DatasetModel):
    dataset_id: Literal["courtly_fictional_courtroom_simulation_v2"]
    version: Literal["2.0.0"]
    fictional: Literal[True]
    scenarios: list[Scenario] = Field(min_length=30, max_length=30)

    @model_validator(mode="after")
    def validate_coverage(self):
        expected = {(level, stage) for level in range(1, 6) for stage in range(6)}
        if {(scenario.level, scenario.stage_index) for scenario in self.scenarios} != expected:
            raise ValueError("The dataset must have one scenario per level and stage")
        if len({scenario.scenario_id for scenario in self.scenarios}) != len(self.scenarios):
            raise ValueError("Scenario IDs must be unique")
        return self


def dataset_bytes(dataset: BenchmarkDataset) -> bytes:
    body = json.dumps(dataset.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True)
    return (body + "\n").encode("utf-8")


def dataset_sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def blank_review_csv(dataset: BenchmarkDataset) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow((
        "scenario_id", "level", "stage", "participant", "expected_behavior_json",
        "evaluation_criteria_json", *REVIEW_SCORE_FIELDS, "reviewer_notes",
    ))
    for scenario in dataset.scenarios:
        writer.writerow((
            scenario.scenario_id, scenario.level, scenario.stage_name, scenario.participant,
            json.dumps(scenario.expected_behavior, ensure_ascii=False),
            json.dumps([criterion.model_dump() for criterion in scenario.evaluation_criteria], ensure_ascii=False),
            *("" for _ in REVIEW_SCORE_FIELDS), "",
        ))
    return output.getvalue().encode("utf-8")
