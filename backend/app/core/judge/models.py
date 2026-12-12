from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProceduralAction = Literal[
    "direct_counsel_to_proceed", "admit_evidence", "rephrase_question",
    "sustain_objection", "overrule_objection", "deliver_final_judgment",
]
Ruling = Literal["sustained", "overruled"]
Speaker = Literal["learner", "opposing_counsel", "witness"]


class JudgeDecision(BaseModel):
    """
    Internal structured decision produced by the Judge evaluation.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid", strict=True)

    spoken_text: str = Field(..., description="Spoken courtroom dialogue uttered by the Judge")
    stage_index: int = Field(default=0, description="Trial stage index")
    procedural_action: ProceduralAction | None = Field(default=None, description="Optional procedural direction or order")
    ruling: Ruling | None = Field(
        default=None,
        description="Ruling on objection if evaluated: 'sustained' or 'overruled'",
    )
    reasoning: str | None = Field(
        default=None,
        description="Concise legal reasoning for objection ruling",
    )
    next_recommended_speaker: Speaker | None = Field(
        default=None,
        description="Recommended next speaker (e.g. 'learner', 'opposing_counsel', 'witness')",
    )

    @model_validator(mode="after")
    def validate_ruling_action_pair(self):
        expected = {"sustained": "sustain_objection", "overruled": "overrule_objection"}
        if self.ruling and self.procedural_action != expected[self.ruling]:
            raise ValueError("Ruling and procedural_action must agree")
        if self.procedural_action in ("sustain_objection", "overrule_objection") and not self.ruling:
            raise ValueError("Objection action requires a ruling")
        return self


class JudgeRespondIn(BaseModel):
    """Optional payload when requesting judicial intervention or clarification."""

    user_prompt: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional clarification question or procedural submission from counsel",
    )


class JudgeResponseOut(BaseModel):
    """Public response schema for an AI Judge turn."""

    model_config = ConfigDict(from_attributes=True)

    turn_id: int
    session_id: int
    sequence_no: int
    speaker_type: str = "judge"
    stage_index: int
    text: str
    procedural_action: str | None = None
    objection_ruling: str | None = None
    objection_reasoning: str | None = None
    next_recommended_speaker: str | None = None
    rag_sources: list[str] = Field(default_factory=list)


class JudgeObjectionRulingOut(BaseModel):
    """Public response schema for an objection evaluation."""

    model_config = ConfigDict(from_attributes=True)

    objection_id: int
    turn_id: int
    objection_type: str
    grounds: str
    ruling: str
    reasoning: str | None
    judge_turn_id: int
    judge_spoken_text: str
    procedural_action: str | None = None
    rag_sources: list[str] = Field(default_factory=list)
    facilitator_required: bool = False
