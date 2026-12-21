import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.hybrid_evaluation import HybridBehaviourEvaluator, _parse_group, _response_schema
from app.core.hybrid_rubric import (
    ASSESSMENT_METHOD,
    BEHAVIOUR_RUBRIC,
    MIN_OBSERVABLE_BEHAVIOURS,
    RUBRIC_VERSION,
    RubricScoringError,
    build_opportunity_map,
    score_criterion_behaviours,
)
from app.core.llm.mock_client import MockLLMClient
from app.core.scoring import CRITERION_WEIGHTS


def _items(code: str, statuses: list[str]) -> list[dict[str, object]]:
    return [
        {"behaviour_id": spec.behaviour_id, "status": state, "evidence_ids": [], "evidence_quotes": [],
         "fact_ids": [], "reason": "fixture"}
        for spec, state in zip(BEHAVIOUR_RUBRIC[code], statuses, strict=True)
    ]


def test_versioned_rubric_preserves_official_criteria_and_component_allocations():
    assert ASSESSMENT_METHOD == "hybrid_behaviour_v1"
    assert RUBRIC_VERSION.startswith("8d-behaviour-")
    assert set(BEHAVIOUR_RUBRIC) == set(CRITERION_WEIGHTS)
    assert all(len(items) == 5 and sum(item.allocation for item in items) == 100
               for items in BEHAVIOUR_RUBRIC.values())


def test_model_schema_cannot_mark_python_confirmed_opportunities_unobservable():
    schema = _response_schema(
        ["radical_clarity"], ["T01-S01"], ["AF01"], {"radical_clarity": ["RCL01"]},
        require_feedback=True,
    )
    states = schema["properties"]["criteria"]["items"]["properties"]["behaviours"]["items"]["properties"]["status"]["enum"]
    assert "not_observable" not in states
    assert "not_demonstrated" in states


def test_python_owns_no_opportunity_status_without_model_calls():
    context = SimpleNamespace(
        case=SimpleNamespace(agreed_facts=[], disputed_facts=[], legal_issues=[], evidence_bundle=[], witnesses=[]),
        session=SimpleNamespace(student_role="Claimant Counsel", current_stage_name="Stage 1"),
        transcript=[], presented_evidence=[],
    )
    evaluator = HybridBehaviourEvaluator(MockLLMClient())
    results = asyncio.run(evaluator.evaluate(context, {}))
    assert evaluator.request_count == 0
    assert {item["assessment_status"] for item in results} == {"not_observed"}
    assert all(item["score"] is None for item in results)


def test_reported_hearing_has_saved_opportunities_for_counter_and_composure_behaviours():
    context = SimpleNamespace(
        case=SimpleNamespace(
            agreed_facts=["Delivery was late."], disputed_facts=["Cause remains disputed."],
            legal_issues=["Causation"], evidence_bundle=[], witnesses=[],
        ),
        transcript=[
            SimpleNamespace(speaker_type="learner", sequence_no=1, text="The first student submission states a supported position."),
            SimpleNamespace(speaker_type="opposing_counsel", sequence_no=2, text="Counsel raises a counterargument."),
            SimpleNamespace(speaker_type="learner", sequence_no=3, text="The second student submission answers that counterargument respectfully."),
        ],
    )
    opportunities = build_opportunity_map(context)
    assert opportunities["ACM01"] is True
    assert opportunities["ACM03"] is True
    assert opportunities["ESC04"] is True


def test_deterministic_score_uses_weighted_component_credit_and_minimum_evidence():
    code = "evidence_handling"
    opportunities = {item.behaviour_id: True for item in BEHAVIOUR_RUBRIC[code]}
    result = score_criterion_behaviours(
        code,
        _items(code, ["demonstrated", "demonstrated", "partially_demonstrated", "deficient", "not_demonstrated"]),
        opportunities,
    )
    assert result["assessment_status"] == "assessed"
    assert result["observable_behaviours"] == MIN_OBSERVABLE_BEHAVIOURS + 1
    assert result["observable_component_weight"] == 100
    assert result["score"] == 47.5


def test_one_observed_component_cannot_create_a_numeric_score():
    code = "radical_clarity"
    specs = BEHAVIOUR_RUBRIC[code]
    opportunity = {spec.behaviour_id: index == 0 for index, spec in enumerate(specs)}
    result = score_criterion_behaviours(
        code,
        _items(code, ["demonstrated", "not_observable", "not_observable", "not_observable", "not_observable"]),
        opportunity,
    )
    assert result["assessment_status"] == "insufficient_evidence"
    assert result["score"] is None


def test_unavailable_model_and_unobserved_stage_remain_unscored():
    code = "anticipating_counter_moves"
    no_opportunity = {spec.behaviour_id: False for spec in BEHAVIOUR_RUBRIC[code]}
    unavailable = score_criterion_behaviours(code, [], no_opportunity)
    unobserved = score_criterion_behaviours(
        code,
        _items(code, ["not_observable"] * 5),
        no_opportunity,
    )
    assert (unavailable["assessment_status"], unavailable["score"]) == ("not_assessed", None)
    assert (unobserved["assessment_status"], unobserved["score"]) == ("not_observed", None)


def test_not_demonstrated_requires_a_real_saved_opportunity():
    code = "knowing_when_not_to_fight"
    specs = BEHAVIOUR_RUBRIC[code]
    opportunity = {spec.behaviour_id: False for spec in specs}
    with pytest.raises(RubricScoringError, match="no saved opportunity"):
        score_criterion_behaviours(code, _items(code, ["not_demonstrated"] * 5), opportunity)


def test_evidence_validator_rejects_positive_status_without_a_saved_sentence():
    code = "radical_clarity"
    behaviour_id = BEHAVIOUR_RUBRIC[code][0].behaviour_id
    raw = '{"criteria":[{"criterion_code":"radical_clarity","behaviours":[{"behaviour_id":"RCL01","status":"demonstrated","evidence_ids":[],"fact_ids":[],"reason":"The argument was clear."}],"coaching_feedback":"Cite the record."}]}'
    _valid, errors, _feedback = _parse_group(
        raw,
        [code],
        {code: [behaviour_id]},
        {"S001": "The record shows a delivery delay."},
        {},
        {behaviour_id: True},
        require_feedback=True,
    )
    assert "Positive or deficient behavior findings require exact student evidence IDs." in errors[behaviour_id]


def test_no_opportunity_rejects_any_scored_or_failed_behavior_state():
    code = "evidence_handling"
    behaviour_id = BEHAVIOUR_RUBRIC[code][0].behaviour_id
    raw = '{"criteria":[{"criterion_code":"evidence_handling","behaviours":[{"behaviour_id":"EVD01","status":"deficient","evidence_ids":["S001"],"fact_ids":[],"reason":"The exhibit is incorrectly identified."}],"coaching_feedback":"Check the document."}]}'
    _valid, errors, _feedback = _parse_group(
        raw,
        [code],
        {code: [behaviour_id]},
        {"S001": "I rely on Exhibit 2."},
        {},
        {behaviour_id: False},
        require_feedback=True,
    )
    assert "no meaningful opportunity" in errors[behaviour_id]


@pytest.mark.parametrize(
    ("criterion_code", "behaviour_id", "evidence_quote", "fact_catalog", "expected_error"),
    [
        (
            "unshakable_credibility", "CRE01", "The deadline was May 15.",
            {"AF01": {"status": "agreed", "text": "The deadline was May 15."}},
            "must cite canonical case fact IDs",
        ),
        (
            "empathy_self_control", "ESC01", "Thank you, Your Honour.", {},
            "short formal greeting alone",
        ),
    ],
)
def test_high_risk_positive_findings_need_specific_grounding(
    criterion_code, behaviour_id, evidence_quote, fact_catalog, expected_error
):
    raw = json.dumps({
        "criteria": [{
            "criterion_code": criterion_code,
            "behaviours": [{
                "behaviour_id": behaviour_id,
                "status": "demonstrated",
                "evidence_ids": ["S001"],
                "fact_ids": [],
                "reason": "The student demonstrated this behavior.",
            }],
            "coaching_feedback": "Use precise record-based submissions.",
        }],
    })
    _valid, errors, _feedback = _parse_group(
        raw,
        [criterion_code],
        {criterion_code: [behaviour_id]},
        {"S001": evidence_quote},
        fact_catalog,
        {behaviour_id: True},
        require_feedback=True,
    )
    assert expected_error in errors[behaviour_id]


def test_deficient_status_requires_a_demonstrable_error_not_missing_behaviour():
    behaviour_id = "RCL01"
    raw = json.dumps({
        "criteria": [{
            "criterion_code": "radical_clarity",
            "behaviours": [{
                "behaviour_id": behaviour_id,
                "status": "deficient",
                "evidence_ids": ["S001"],
                "fact_ids": [],
                "reason": "The sentence does not identify the central issue.",
            }],
            "coaching_feedback": "State the issue directly.",
        }],
    })
    _valid, errors, _feedback = _parse_group(
        raw,
        ["radical_clarity"],
        {"radical_clarity": [behaviour_id]},
        {"S001": "Thank you, Your Honour."},
        {},
        {behaviour_id: True},
        require_feedback=True,
    )
    assert "absence is not deficiency" in errors[behaviour_id]
