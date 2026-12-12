from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Certainty = Literal["high", "moderate", "uncertain", "does_not_recall"]
KnowledgeSource = Literal["personal_observation", "document_record", "recollection", "hearsay_received", "outside_knowledge"]


class WitnessDecision(BaseModel):
    """
    Internal structured decision produced by the Witness evaluation.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid", strict=True)

    spoken_text: str = Field(..., description="Spoken verbal answer given by the witness on the stand")
    witness_id: str = Field(..., description="Identifier of the testifying witness")
    witness_name: str = Field(..., description="Full name of the testifying witness")
    certainty_level: Certainty = Field(
        description="Level of certainty ('high', 'moderate', 'uncertain', 'does_not_recall')",
    )
    knowledge_source: KnowledgeSource = Field(
        description="Basis of knowledge ('personal_observation', 'document_record', 'recollection', 'hearsay_received', 'outside_knowledge')",
    )


class WitnessRespondIn(BaseModel):
    """Payload when examining a witness in the courtroom."""

    witness_id: str | None = Field(
        default=None,
        description="ID of the witness to examine (e.g. 'wit-1' or 'wit-2'). If omitted, defaults to stage-appropriate witness.",
    )
    user_prompt: str | None = Field(
        default=None,
        max_length=2000,
        description="Direct examination or cross-examination question asked to the witness",
    )


class WitnessResponseOut(BaseModel):
    """Public response schema for an AI Witness turn."""

    model_config = ConfigDict(from_attributes=True)

    turn_id: int
    session_id: int
    sequence_no: int
    speaker_type: str = "witness"
    stage_index: int
    witness_id: str
    witness_name: str
    text: str
    certainty_level: str | None = None
    knowledge_source: str | None = None
