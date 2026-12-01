"""
Courtroom Simulation Orchestrator - Deterministic Procedural Rules.

Defines stage-aware speaking policies, permitted speaker transitions,
witness eligibility, and objection categorization.
"""

from typing import Any

from app.core.trial import (
    OBJECTION_ARGUMENTATIVE,
    OBJECTION_HEARSAY,
    OBJECTION_LACK_OF_FOUNDATION,
    OBJECTION_LEADING,
    OBJECTION_OTHER,
    OBJECTION_RELEVANCE,
    OBJECTION_SPECULATION,
    SPEAKER_JUDGE,
    SPEAKER_LEARNER,
    SPEAKER_OPPOSING_COUNSEL,
    SPEAKER_WITNESS,
    VALID_OBJECTION_TYPES,
)

STAGE_NAMES: dict[int, str] = {
    0: "Preliminary Submissions",
    1: "Claimant Opening Submissions",
    2: "Examination-in-Chief",
    3: "Cross-Examination",
    4: "Closing Submissions",
    5: "Judicial Determination",
}

STAGE_DESCRIPTIONS: dict[int, str] = {
    0: "Preliminary housekeeping, appearances, and procedural clarifications.",
    1: "Claimant opening submissions followed by defendant's responsive overview.",
    2: "Direct examination of the claimant's factual witness.",
    3: "Cross-examination of defense witness under scrutiny.",
    4: "Final synthesised legal arguments and closing submissions.",
    5: "Oral judicial determination delivered by the presiding judge.",
}

# Permitted speakers strictly constrained per stage
PERMITTED_SPEAKERS: dict[int, set[str]] = {
    0: {SPEAKER_LEARNER, SPEAKER_OPPOSING_COUNSEL, SPEAKER_JUDGE},
    1: {SPEAKER_LEARNER, SPEAKER_OPPOSING_COUNSEL, SPEAKER_JUDGE},
    2: {SPEAKER_LEARNER, SPEAKER_WITNESS, SPEAKER_OPPOSING_COUNSEL, SPEAKER_JUDGE},
    3: {SPEAKER_LEARNER, SPEAKER_OPPOSING_COUNSEL, SPEAKER_WITNESS, SPEAKER_JUDGE},
    4: {SPEAKER_LEARNER, SPEAKER_OPPOSING_COUNSEL, SPEAKER_JUDGE},
    5: {SPEAKER_JUDGE},
}

WITNESS_ALLOWED_STAGES: set[int] = {2, 3}


def get_stage_name(stage: int) -> str:
    """Returns canonical courtroom stage name."""
    return STAGE_NAMES.get(stage, f"Stage {stage}")


def is_speaker_permitted(stage: int, speaker: str) -> bool:
    """Verifies whether a participant role is permitted to speak in the given stage."""
    permitted = PERMITTED_SPEAKERS.get(stage, set())
    return speaker in permitted


def is_witness_permitted(stage: int) -> bool:
    """Checks whether witness testimony is legally admissible at this stage."""
    return stage in WITNESS_ALLOWED_STAGES


def resolve_default_witness(stage: int, witnesses: list[Any]) -> str | None:
    """
    Selects the contextually appropriate witness from the case dossier based on
    the trial stage and witness role.
    Stage 2 (Direct): Claimant witness (e.g. wit-1 Elena Rostova)
    Stage 3 (Cross): Defendant witness (e.g. wit-2 Marcus Vance)
    """
    if not witnesses:
        return None

    if stage == 2:
        # Prefer Claimant witness or first witness
        claimant_wit = next(
            (w for w in witnesses if "claimant" in getattr(w, "role", "").lower()),
            witnesses[0],
        )
        return getattr(claimant_wit, "id", None) or claimant_wit.get("id")

    if stage == 3:
        # Prefer Defendant witness if available, else second or first witness
        defendant_wit = next(
            (w for w in witnesses if "defendant" in getattr(w, "role", "").lower()),
            witnesses[1] if len(witnesses) > 1 else witnesses[0],
        )
        return getattr(defendant_wit, "id", None) or defendant_wit.get("id")

    return None


def normalize_objection_type(raw_type: str | None) -> str:
    """
    Normalizes an objection label into one of the recognized statutory/evidentiary categories.
    """
    if not raw_type:
        return OBJECTION_OTHER

    cleaned = raw_type.lower().strip()
    if cleaned in VALID_OBJECTION_TYPES:
        return cleaned

    # Map colloquial descriptions
    if "lead" in cleaned:
        return OBJECTION_LEADING
    if "hear" in cleaned:
        return OBJECTION_HEARSAY
    if "relevan" in cleaned:
        return OBJECTION_RELEVANCE
    if "speculat" in cleaned or "opinion" in cleaned:
        return OBJECTION_SPECULATION
    if "argument" in cleaned or "badger" in cleaned:
        return OBJECTION_ARGUMENTATIVE
    if "foundation" in cleaned:
        return OBJECTION_LACK_OF_FOUNDATION

    return OBJECTION_OTHER


def determine_next_expected_speaker(
    stage: int,
    last_speaker: str | None,
    has_pending_objection: bool = False,
) -> str:
    """
    Determines the next expected courtroom participant given the active stage
    and preceding speaker sequence.
    """
    if has_pending_objection:
        return SPEAKER_JUDGE

    if stage == 5:
        return SPEAKER_JUDGE

    if stage == 0:
        # Preliminary: Learner -> Opposing Counsel -> Judge -> Learner
        if last_speaker == SPEAKER_LEARNER:
            return SPEAKER_OPPOSING_COUNSEL
        if last_speaker == SPEAKER_OPPOSING_COUNSEL:
            return SPEAKER_JUDGE
        return SPEAKER_LEARNER

    if stage == 1:
        # Claimant Opening: Learner -> Opposing Counsel -> Judge -> Learner
        if last_speaker == SPEAKER_LEARNER:
            return SPEAKER_OPPOSING_COUNSEL
        if last_speaker == SPEAKER_OPPOSING_COUNSEL:
            return SPEAKER_JUDGE
        return SPEAKER_LEARNER

    if stage == 2:
        # Examination-in-Chief: Learner -> Witness -> Learner
        if last_speaker == SPEAKER_LEARNER:
            return SPEAKER_WITNESS
        if last_speaker == SPEAKER_WITNESS:
            return SPEAKER_LEARNER
        if last_speaker == SPEAKER_OPPOSING_COUNSEL:
            return SPEAKER_JUDGE
        return SPEAKER_LEARNER

    if stage == 3:
        # Cross-Examination: Counsel (Learner or Opposing Counsel) -> Witness
        if last_speaker == SPEAKER_LEARNER:
            return SPEAKER_WITNESS
        if last_speaker == SPEAKER_OPPOSING_COUNSEL:
            return SPEAKER_WITNESS
        if last_speaker == SPEAKER_WITNESS:
            return SPEAKER_LEARNER
        if last_speaker == SPEAKER_JUDGE:
            return SPEAKER_LEARNER
        return SPEAKER_LEARNER

    if stage == 4:
        # Closing: Learner -> Opposing Counsel -> Judge -> Learner
        if last_speaker == SPEAKER_LEARNER:
            return SPEAKER_OPPOSING_COUNSEL
        if last_speaker == SPEAKER_OPPOSING_COUNSEL:
            return SPEAKER_JUDGE
        return SPEAKER_LEARNER

    return SPEAKER_LEARNER
