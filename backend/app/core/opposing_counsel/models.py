from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ObjectionType = Literal["hearsay", "leading", "relevance", "speculation", "lack_of_foundation", "argumentative", "other"]
Speaker = Literal["learner", "judge", "witness"]
Strategy = Literal[
    "challenge_claimant_submissions", "challenge_delayed_notice", "dispute_causation",
    "cross_examine_moisture_inspection", "highlight_notice_defect", "exclude_hearsay",
]


class OpposingCounselDecision(BaseModel):
    """
    Internal structured decision produced by the Opposing Counsel evaluation.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid", strict=True)

    spoken_text: str = Field(..., description="Spoken courtroom dialogue uttered by Opposing Counsel")
    stage_index: int = Field(default=0, description="Trial stage index")
    advocate_strategy: Strategy | None = Field(
        default=None,
        description="Strategic litigation purpose of this utterance (e.g. 'challenge_causation', 'highlight_notice_defect')",
    )
    objection_raised: ObjectionType | None = Field(
        default=None,
        description="Optional objection type if counsel is raising a procedural challenge",
    )
    next_recommended_speaker: Speaker | None = Field(
        default=None,
        description="Recommended next speaker (e.g. 'learner', 'judge', 'witness')",
    )


class OpposingCounselRespondIn(BaseModel):
    """Optional payload when prompting Opposing Counsel response."""

    user_prompt: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional student argument, submission, or question to which counsel responds",
    )


class OpposingCounselResponseOut(BaseModel):
    """Public response schema for an AI Opposing Counsel turn."""

    model_config = ConfigDict(from_attributes=True)

    turn_id: int
    session_id: int
    sequence_no: int
    speaker_type: str = "opposing_counsel"
    stage_index: int
    text: str
    advocate_strategy: str | None = None
    objection_raised: str | None = None
    next_recommended_speaker: str | None = None
    rag_sources: list[str] = Field(default_factory=list)
