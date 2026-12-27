
CRITERION_WEIGHTS: dict[str, int] = {
    "anticipating_counter_moves": 12,
    "knowing_when_not_to_fight": 10,
    "radical_clarity": 15,
    "commercial_acumen": 12,
    "unshakable_credibility": 13,
    "empathy_self_control": 8,
    "fact_nuance": 15,
    "evidence_handling": 15,
}

REQUIRED_CRITERIA = set(CRITERION_WEIGHTS.keys())
PASS_OVERALL_THRESHOLD = 85.0
MIN_CRITERION_SCORE = 40.0

# Shown verbatim when a hearing did not complete the required stages. A single
# source of truth so every surface (completion, report, history) emits the same
# user-facing wording for an incomplete hearing.
INCOMPLETE_HEARING_MESSAGE = (
    "Assessment incomplete. Complete the required hearing stages and provide "
    "sufficient advocacy evidence to receive a final score."
)


def calculate_overall_score(criterion_scores: dict[str, float]) -> float:
    """
    Calculates overall score: sum(weight * score) / 100
    """
    total = sum(CRITERION_WEIGHTS[code] * criterion_scores[code] for code in CRITERION_WEIGHTS)
    return round(total / 100.0, 4)


def is_session_passed(criterion_scores: dict[str, float]) -> tuple[bool, float]:
    """
    A session passes only if overall >= 85 AND no criterion is below 40.
    Returns (passed, overall_score).
    """
    overall = calculate_overall_score(criterion_scores)
    no_criterion_below_min = all(score >= MIN_CRITERION_SCORE for score in criterion_scores.values())
    passed = (overall >= PASS_OVERALL_THRESHOLD) and no_criterion_below_min
    return passed, overall


def final_outcome(
    criterion_assessments: list[dict], *, early: bool
) -> tuple[float | None, bool | None]:
    """Single gate that decides whether a session earns a final result.

    A final overall percentage and pass/fail are awarded ONLY for a complete
    six-stage hearing (``early`` is False) in which all eight criteria carry a
    supported numeric score. Every incomplete hearing or partially assessed
    transcript returns ``(None, None)`` so no surface can display a final
    percentage ("Not available") or a pass/fail for it. Per-criterion formative
    feedback is unaffected and is carried separately in the criterion rows.
    """
    scored = {
        item["criterion_code"]: float(item["score"])
        for item in criterion_assessments
        if item.get("assessment_status") == "assessed" and item.get("score") is not None
    }
    if early or set(scored) != REQUIRED_CRITERIA:
        return None, None
    passed, overall = is_session_passed(scored)
    return overall, passed


def calculate_provisional_score(criterion_assessments: list[dict]) -> float | None:
    """Weight only actually assessed criteria; omit unobserved criteria entirely."""
    assessed = {
        item["criterion_code"]: float(item["score"])
        for item in criterion_assessments
        if item.get("assessment_status") == "assessed" and item.get("score") is not None
    }
    if not assessed:
        return None
    weight_total = sum(CRITERION_WEIGHTS[code] for code in assessed if code in CRITERION_WEIGHTS)
    if not weight_total:
        return None
    weighted_sum = sum(CRITERION_WEIGHTS[code] * score for code, score in assessed.items())
    return round(weighted_sum / weight_total, 4)
