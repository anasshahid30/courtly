import json
from pathlib import Path

import pytest

from app.core.judge.prompts import (
    OBJECTION_EVALUATION_GUIDANCE,
    build_judge_system_prompt,
    parse_judge_llm_response,
)
from app.core.levels import (
    CERTIFICATE_THRESHOLD,
    LEVEL_PASS_THRESHOLDS,
    level_guidance,
    level_passed,
)
from app.core.opposing_counsel.prompts import (
    build_opposing_counsel_system_prompt,
    parse_opposing_counsel_llm_response,
)
from app.core.rag.context import has_unresolved_source_references
from app.core.witness.prompts import parse_witness_llm_response


@pytest.mark.parametrize(
    "objection_type",
    ["hearsay", "leading", "relevance", "speculation", "lack_of_foundation", "argumentative", "other"],
)
def test_each_objection_has_explicit_simulation_rule_and_unknown_is_facilitated(objection_type):
    assert objection_type.replace("_", " ").casefold() in OBJECTION_EVALUATION_GUIDANCE.casefold()
    assert "NOT PAKISTANI LAW" in OBJECTION_EVALUATION_GUIDANCE
    unresolved = parse_judge_llm_response(
        json.dumps({"spoken_text": "Insufficient record; facilitator review required."}), 2
    )
    assert unresolved["ruling"] is None


def test_judge_rejects_malformed_invalid_and_inconsistent_output():
    with pytest.raises((ValueError, json.JSONDecodeError)):
        parse_judge_llm_response("not json", 0)
    with pytest.raises(ValueError):
        parse_judge_llm_response(json.dumps({"spoken_text": "x", "ruling": "maybe"}), 0)
    with pytest.raises(ValueError):
        parse_judge_llm_response(
            json.dumps({"spoken_text": "x", "ruling": "sustained", "procedural_action": "overrule_objection"}), 0
        )
    with pytest.raises(ValueError):
        parse_judge_llm_response(json.dumps({"spoken_text": "x", "unsupported": True}), 0)
    with pytest.raises(ValueError):
        parse_judge_llm_response(json.dumps({"spoken_text": "x", "stage_index": 5}), 0)


def test_opposing_counsel_and_witness_output_enums_are_strict():
    with pytest.raises(ValueError):
        parse_opposing_counsel_llm_response(
            json.dumps({"spoken_text": "x", "objection_raised": "improper", "advocate_strategy": None}), 0
        )
    with pytest.raises(ValueError):
        parse_opposing_counsel_llm_response(json.dumps({"spoken_text": "x", "unexpected": 1}), 0)
    with pytest.raises(ValueError):
        parse_witness_llm_response(
            json.dumps({"spoken_text": "I do not know.", "certainty_level": "certain", "knowledge_source": "personal_observation"}),
            "wit-1", "Witness",
        )
    with pytest.raises(ValueError):
        parse_witness_llm_response(
            json.dumps({"spoken_text": "I do not know.", "knowledge_source": "outside_knowledge"}),
            "wit-1", "Witness",
        )


def test_citation_resolution_and_no_source_abstention_contract():
    assert has_unresolved_source_references("See [Reference: fabricated].", [])
    assert has_unresolved_source_references("(See missing source)", ["actual source"])
    assert not has_unresolved_source_references("(See actual source)", ["actual source"])
    assert "AUTHORITY ABSTENTION" in build_judge_system_prompt()
    assert "SOURCE AUTHORITY" in build_opposing_counsel_system_prompt()


def test_level_thresholds_and_guidance_are_shared_for_all_five_levels():
    assert LEVEL_PASS_THRESHOLDS == {1: 65, 2: 70, 3: 75, 4: 80, 5: 85}
    assert CERTIFICATE_THRESHOLD == 90
    for level, threshold in LEVEL_PASS_THRESHOLDS.items():
        assert level_passed(threshold, level)
        assert not level_passed(threshold - 0.1, level)
        assert level_guidance(level)
    frontend_levels = (
        Path(__file__).resolve().parents[2] / "src" / "data" / "learning-levels.ts"
    ).read_text(encoding="utf-8")
    assert "../../shared/learning_levels.json" in frontend_levels
    assert "minPassingScore: passThresholds['1']" in frontend_levels
    assert "minPassingScore: passThresholds['5']" in frontend_levels


def test_ruling_reason_must_share_a_record_fact_not_only_objection_label():
    from app.core.judge.service import JudgeService

    assert not JudgeService._reason_is_record_specific(
        "Hearsay objection is sustained under evidence rules.", "Type: hearsay", []
    )
