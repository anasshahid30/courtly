"""
Courtroom Simulation Orchestrator Module.

Coordinates the Student Advocate, AI Judge, AI Opposing Counsel,
and AI Witness through stage-aware, deterministic trial workflows.
"""

from app.core.orchestration.models import (
    OrchestrationObjectionOut,
    OrchestrationResultOut,
    OrchestrationStepIn,
    OrchestrationTurnOut,
)
from app.core.orchestration.rules import (
    STAGE_NAMES,
    determine_next_expected_speaker,
    get_stage_name,
    is_speaker_permitted,
    is_witness_permitted,
    normalize_objection_type,
    resolve_default_witness,
)
from app.core.orchestration.service import CourtroomOrchestratorService

__all__ = [
    "STAGE_NAMES",
    "CourtroomOrchestratorService",
    "OrchestrationObjectionOut",
    "OrchestrationResultOut",
    "OrchestrationStepIn",
    "OrchestrationTurnOut",
    "determine_next_expected_speaker",
    "get_stage_name",
    "is_speaker_permitted",
    "is_witness_permitted",
    "normalize_objection_type",
    "resolve_default_witness",
]
