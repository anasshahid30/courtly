from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class OrchestrationStepIn(BaseModel):
    """
    Input schema when requesting courtroom orchestration.
    """

    user_prompt: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional advocate submission, question, or procedural remark to process.",
    )
    requested_action: str | None = Field(
        default=None,
        max_length=100,
        description="Optional orchestration directive (e.g. 'step', 'evaluate_objection', 'conclude').",
    )
    witness_id: str | None = Field(
        default=None,
        max_length=100,
        description="Specific witness ID to examine when in Examination or Cross-Examination stage.",
    )


class OrchestrationTurnOut(BaseModel):
    """
    Representation of a generated courtroom turn returned to the caller.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    sequence_no: int
    speaker_type: str
    stage_index: int
    text: str
    created_at: datetime
    metadata: dict[str, Any] | None = None


class OrchestrationObjectionOut(BaseModel):
    """
    Structured objection representation if an objection was raised or ruled upon.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    turn_id: int
    objection_type: str
    grounds: str
    ruling: str
    reasoning: str | None = None
    created_at: datetime


class OrchestrationResultOut(BaseModel):
    """
    Comprehensive orchestration response returning newly generated turns,
    updated session stage, active speaker, and next expected speaker.
    """

    model_config = ConfigDict(from_attributes=True)

    session_id: int
    current_stage: int
    current_stage_name: str
    active_speaker: str
    next_expected_speaker: str
    turns_generated: list[OrchestrationTurnOut]
    objection: OrchestrationObjectionOut | None = None
    is_stage_complete: bool = False
    session_completed: bool = False
