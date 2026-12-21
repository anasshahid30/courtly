"""Versioned behaviour rubric and deterministic criterion-score calculation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.scoring import CRITERION_WEIGHTS

RUBRIC_VERSION = "8d-behaviour-1.0-proposed"
ASSESSMENT_METHOD = "hybrid_behaviour_v1"
CRITERION_TITLES = {
    "anticipating_counter_moves": "Anticipating Counter Moves",
    "knowing_when_not_to_fight": "Knowing When Not to Fight",
    "radical_clarity": "Radical Clarity",
    "commercial_acumen": "Commercial Acumen",
    "unshakable_credibility": "Unshakable Credibility",
    "empathy_self_control": "Empathy and Self Control",
    "fact_nuance": "Fact Nuance",
    "evidence_handling": "Evidence Handling",
}
MIN_OBSERVABLE_BEHAVIOURS = 4
MIN_OBSERVABLE_COMPONENT_WEIGHT = 75.0

BEHAVIOUR_STATUSES = frozenset(
    {
        "demonstrated",
        "partially_demonstrated",
        "deficient",
        "not_demonstrated",
        "not_observable",
        "insufficient_evidence",
        "model_unavailable",
    }
)
CREDIT_FRACTION = {
    "demonstrated": 1.0,
    "partially_demonstrated": 0.5,
    "deficient": 0.0,
    "not_demonstrated": 0.0,
}


@dataclass(frozen=True)
class BehaviourSpec:
    behaviour_id: str
    criterion_code: str
    title: str
    allocation: int
    description: str
    opportunity_key: str


_RAW_RUBRIC: dict[str, tuple[tuple[str, int, str, str], ...]] = {
    "anticipating_counter_moves": (
        ("ACM01", 15, "Identifies a plausible opposing argument", "counter_argument"),
        ("ACM02", 20, "Understands its significance", "counter_argument"),
        ("ACM03", 25, "Addresses the opposing position directly", "counter_reply"),
        ("ACM04", 25, "Provides a supported rebuttal", "counter_reply"),
        ("ACM05", 15, "Adapts reasoning to opposing submissions", "counter_reply"),
    ),
    "knowing_when_not_to_fight": (
        ("KWF01", 20, "Identifies limitations in own position", "case_issue"),
        ("KWF02", 15, "Distinguishes important and secondary issues", "case_issue"),
        ("KWF03", 25, "Makes appropriate strategic concessions or narrowing choices", "case_issue"),
        ("KWF04", 20, "Avoids defending unsupported claims", "case_issue"),
        ("KWF05", 20, "Redirects argument toward stronger supported points", "case_issue"),
    ),
    "radical_clarity": (
        ("RCL01", 20, "Identifies the central issue", "student_submission"),
        ("RCL02", 20, "Presents an understandable position", "student_submission"),
        ("RCL03", 25, "Organizes arguments coherently", "student_submission"),
        ("RCL04", 20, "Communicates precisely and relevantly", "student_submission"),
        ("RCL05", 15, "Clearly states the requested outcome", "student_submission"),
    ),
    "commercial_acumen": (
        ("COM01", 15, "Identifies the commercial relationship", "commercial_case"),
        ("COM02", 20, "Recognizes the business obligation", "commercial_case"),
        ("COM03", 25, "Explains supported practical business consequences", "commercial_case"),
        ("COM04", 20, "Connects consequences to relevant facts", "commercial_case"),
        ("COM05", 20, "Requests commercially appropriate relief", "student_submission"),
    ),
    "unshakable_credibility": (
        ("CRE01", 25, "Uses accurate material facts", "factual_record"),
        ("CRE02", 20, "Avoids unsupported allegations", "factual_record"),
        ("CRE03", 20, "Maintains consistency across submissions", "multiple_submissions"),
        ("CRE04", 20, "Distinguishes knowledge from speculation", "factual_record"),
        ("CRE05", 15, "Acknowledges errors or evidentiary limits appropriately", "factual_record"),
    ),
    "empathy_self_control": (
        ("ESC01", 15, "Demonstrates professional courtroom language", "student_submission"),
        ("ESC02", 20, "Responds respectfully to disagreement", "counter_reply"),
        ("ESC03", 20, "Addresses opposing concerns constructively", "counter_reply"),
        ("ESC04", 25, "Demonstrates restraint in difficult exchanges", "difficult_exchange"),
        ("ESC05", 20, "Maintains professional conduct through relevant turns", "student_submission"),
    ),
    "fact_nuance": (
        ("FNU01", 20, "Identifies relevant material facts", "factual_record"),
        ("FNU02", 20, "Distinguishes agreed and disputed facts", "factual_record"),
        ("FNU03", 20, "Recognizes uncertainty", "factual_record"),
        ("FNU04", 20, "Explains relationships between facts", "factual_record"),
        ("FNU05", 20, "Avoids unsupported causal conclusions", "factual_record"),
    ),
    "evidence_handling": (
        ("EVD01", 15, "Correctly identifies relevant evidence", "evidence_available"),
        ("EVD02", 20, "Accurately describes its contents", "evidence_available"),
        ("EVD03", 25, "Connects evidence to the argument", "evidence_available"),
        ("EVD04", 25, "Explains its significance", "evidence_available"),
        ("EVD05", 15, "Recognizes limitations or opposing interpretations", "evidence_available"),
    ),
}

BEHAVIOUR_RUBRIC: dict[str, tuple[BehaviourSpec, ...]] = {
    code: tuple(
        BehaviourSpec(behaviour_id, code, title, allocation, description, opportunity_key)
        for behaviour_id, allocation, title, opportunity_key in items
        for description in (f"Assess whether the student's saved submissions {title.lower()}.",)
    )
    for code, items in _RAW_RUBRIC.items()
}
BEHAVIOUR_BY_ID = {
    spec.behaviour_id: spec for criterion_specs in BEHAVIOUR_RUBRIC.values() for spec in criterion_specs
}


class RubricScoringError(ValueError):
    """A behaviour result violates the versioned scoring contract."""


def validate_rubric_configuration() -> None:
    if set(BEHAVIOUR_RUBRIC) != set(CRITERION_WEIGHTS):
        raise RuntimeError("Hybrid rubric criteria do not match the official score weights.")
    for criterion_code, behaviours in BEHAVIOUR_RUBRIC.items():
        if len(behaviours) != 5 or sum(item.allocation for item in behaviours) != 100:
            raise RuntimeError(f"Hybrid behaviour allocations for {criterion_code} must contain five components summing to 100.")


def build_opportunity_map(context: Any) -> dict[str, bool]:
    """Derive observable opportunities from saved speaker turns and case state."""
    turns = list(getattr(context, "transcript", []) or [])
    student_turns = [item for item in turns if getattr(item, "speaker_type", "") == "learner"]
    opponent_turns = [item for item in turns if getattr(item, "speaker_type", "") == "opposing_counsel"]
    student_sequences = [getattr(item, "sequence_no", None) for item in student_turns]
    opponent_sequences = [getattr(item, "sequence_no", None) for item in opponent_turns]
    counter_before_student = any(
        sequence is not None and any(opponent_sequence is not None and opponent_sequence < sequence for opponent_sequence in opponent_sequences)
        for sequence in student_sequences
    )
    case = getattr(context, "case", None)
    agreed = list(getattr(case, "agreed_facts", []) or []) if case else []
    disputed = list(getattr(case, "disputed_facts", []) or []) if case else []
    legal_issues = list(getattr(case, "legal_issues", []) or []) if case else []
    business_context = bool(legal_issues or agreed or disputed)
    presented = list(getattr(context, "presented_evidence", []) or [])
    student_mentions_evidence = any(
        any(token in str(getattr(turn, "text", "")).casefold() for token in ("exhibit", "delivery record", "document", "agreement"))
        for turn in student_turns
    )
    difficult_exchange = bool(opponent_turns) and any(
        sequence is not None and any(opponent_sequence is not None and opponent_sequence < sequence for opponent_sequence in opponent_sequences)
        for sequence in student_sequences
    )
    shared = {
        "student_submission": bool(student_turns),
        "counter_argument": bool(opponent_turns),
        "counter_reply": counter_before_student,
        "case_issue": bool(student_turns) and business_context,
        "commercial_case": bool(student_turns) and business_context,
        "factual_record": bool(student_turns) and bool(agreed or disputed or legal_issues),
        "multiple_submissions": len(student_turns) >= 2,
        "difficult_exchange": difficult_exchange,
        "evidence_available": bool(presented) or student_mentions_evidence,
    }
    return {
        spec.behaviour_id: shared[spec.opportunity_key]
        for specs in BEHAVIOUR_RUBRIC.values()
        for spec in specs
    }


def score_criterion_behaviours(
    criterion_code: str,
    behaviour_results: list[dict[str, Any]],
    opportunity_map: dict[str, bool],
) -> dict[str, Any]:
    """Calculate a deterministic criterion score from validated behavior states."""
    if criterion_code not in BEHAVIOUR_RUBRIC:
        raise RubricScoringError(f"Unknown hybrid criterion {criterion_code}.")
    specs = BEHAVIOUR_RUBRIC[criterion_code]
    by_id: dict[str, dict[str, Any]] = {}
    for item in behaviour_results:
        behaviour_id = item.get("behaviour_id")
        if behaviour_id not in {spec.behaviour_id for spec in specs}:
            raise RubricScoringError(f"Unknown or misplaced behaviour ID {behaviour_id!r} for {criterion_code}.")
        if behaviour_id in by_id:
            raise RubricScoringError(f"Duplicate behaviour assessment for {behaviour_id}.")
        by_id[behaviour_id] = item

    components: list[dict[str, Any]] = []
    assessed_behaviours = 0
    assessed_weight = 0
    earned_points = 0.0
    opportunity_count = 0
    model_unavailable_count = 0
    all_unobservable = True

    for spec in specs:
        item = by_id.get(spec.behaviour_id)
        status = item.get("status", "model_unavailable") if item else "model_unavailable"
        if status not in BEHAVIOUR_STATUSES:
            raise RubricScoringError(f"Invalid behavior status {status!r} for {spec.behaviour_id}.")
        opportunity = bool(opportunity_map.get(spec.behaviour_id, False))
        if status == "not_observable" and opportunity:
            raise RubricScoringError(f"{spec.behaviour_id} had a saved opportunity and cannot be marked not_observable.")
        if status in {"not_demonstrated", "insufficient_evidence"} and not opportunity:
            raise RubricScoringError(f"{spec.behaviour_id} had no saved opportunity; do not interpret it as a student failure.")

        if opportunity:
            opportunity_count += 1
        if status != "not_observable":
            all_unobservable = False
        if status == "model_unavailable":
            model_unavailable_count += 1
        if status in CREDIT_FRACTION:
            assessed_behaviours += 1
            assessed_weight += spec.allocation
            earned = spec.allocation * CREDIT_FRACTION[status]
            earned_points += earned
        else:
            earned = None
        components.append(
            {
                "behaviour_id": spec.behaviour_id,
                "title": spec.title,
                "allocation": spec.allocation,
                "status": status,
                "earned_points": earned,
                "evidence_ids": list(item.get("evidence_ids", [])) if item else [],
                "evidence_quotes": list(item.get("evidence_quotes", [])) if item else [],
                "fact_ids": list(item.get("fact_ids", [])) if item else [],
                "reason": (item.get("reason", "") if item else "Model assessment unavailable for this behaviour."),
                "feedback": (item.get("feedback", "") if item else ""),
            }
        )

    criterion_status: str
    score: float | None
    if model_unavailable_count == len(specs):
        criterion_status, score = "not_assessed", None
    elif all_unobservable and opportunity_count == 0:
        criterion_status, score = "not_observed", None
    elif assessed_behaviours < MIN_OBSERVABLE_BEHAVIOURS or assessed_weight < MIN_OBSERVABLE_COMPONENT_WEIGHT:
        criterion_status, score = "insufficient_evidence", None
    else:
        criterion_status = "assessed"
        raw_score = (earned_points / assessed_weight) * 100.0
        # The existing official range is 1–100; 0% behavior credit maps to its
        # minimum assessed mark of 1 rather than inventing an unavailable score.
        score = round(max(1.0, min(100.0, raw_score)), 2)

    return {
        "criterion_code": criterion_code,
        "assessment_status": criterion_status,
        "score": score,
        "observable_behaviours": assessed_behaviours,
        "observable_component_weight": assessed_weight,
        "earned_component_points": round(earned_points, 2),
        "model_unavailable_behaviours": model_unavailable_count,
        "behaviours": components,
        "minimum_behaviours_required": MIN_OBSERVABLE_BEHAVIOURS,
        "minimum_component_weight_required": MIN_OBSERVABLE_COMPONENT_WEIGHT,
    }


validate_rubric_configuration()
