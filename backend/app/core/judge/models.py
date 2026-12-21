from pydantic import BaseModel, ConfigDict, Field


class JudgeDecision(BaseModel):
    """
    Internal structured decision produced by the Judge evaluation.
    """

    model_config = ConfigDict(from_attributes=True)

    spoken_text: str = Field(..., description="Spoken courtroom dialogue uttered by the Judge")
    stage_index: int = Field(default=0, description="Trial stage index")
    procedural_action: str | None = Field(default=None, description="Optional procedural direction or order")
    ruling: str | None = Field(
        default=None,
        description="Ruling on objection if evaluated: 'sustained' or 'overruled'",
    )
    reasoning: str | None = Field(
        default=None,
        description="Concise legal reasoning for objection ruling",
    )
    next_recommended_speaker: str | None = Field(
        default=None,
        description="Recommended next speaker (e.g. 'learner', 'opposing_counsel', 'witness')",
    )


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
    generation_source: str = "llm"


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
