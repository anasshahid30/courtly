from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PartyContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    role: str
    counsel: str
    description: str
    authorized_representative: str | None = None


class WitnessContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    role: str
    background: str
    statement_summary: str
    party: str | None = None
    personal_knowledge_boundaries: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    interest: str = ""


class EvidenceContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    date: str | None = None
    description: str
    content: str | None = None
    is_presented: bool = False
    presented_at: datetime | None = None


class CaseContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    case_version: str | None = None
    title: str
    jurisdiction: str
    domain_slug: str
    level_number: int
    summary: str = ""
    parties: list[PartyContext] = Field(default_factory=list)
    agreed_facts: list[str] = Field(default_factory=list)
    disputed_facts: list[str] = Field(default_factory=list)
    party_positions: list[str] = Field(default_factory=list)
    requested_remedies: list[str] = Field(default_factory=list)
    legal_issues: list[str] = Field(default_factory=list)
    witnesses: list[WitnessContext] = Field(default_factory=list)
    evidence_bundle: list[EvidenceContext] = Field(default_factory=list)


class TranscriptTurnContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sequence_no: int
    speaker_type: str  # learner, judge, opposing_counsel, witness
    stage_index: int
    stage_name: str
    text: str
    created_at: datetime


class ObjectionContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    turn_id: int
    objection_type: str
    grounds: str
    ruling: str  # pending, sustained, overruled
    reasoning: str | None = None
    created_at: datetime


class SessionContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: int
    user_id: int
    case_slug: str
    level_number: int
    status: str
    current_stage: int
    current_stage_name: str
    student_role: str
    student_name: str
    active_speaker: str | None = None
    created_at: datetime


class CourtroomContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    case: CaseContext
    session: SessionContext
    transcript: list[TranscriptTurnContext] = Field(default_factory=list)
    evidence: list[EvidenceContext] = Field(default_factory=list)
    objections: list[ObjectionContext] = Field(default_factory=list)
    total_turn_count: int = 0
    truncated_turn_count: int = 0
    is_transcript_truncated: bool = False

    @property
    def presented_evidence(self) -> list[EvidenceContext]:
        return [e for e in self.evidence if e.is_presented]

    @property
    def unpresented_evidence(self) -> list[EvidenceContext]:
        return [e for e in self.evidence if not e.is_presented]

    @property
    def pending_objections(self) -> list[ObjectionContext]:
        return [o for o in self.objections if o.ruling == "pending"]

    @property
    def sustained_objections(self) -> list[ObjectionContext]:
        return [o for o in self.objections if o.ruling == "sustained"]

    @property
    def overruled_objections(self) -> list[ObjectionContext]:
        return [o for o in self.objections if o.ruling == "overruled"]
