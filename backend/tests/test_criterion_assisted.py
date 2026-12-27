"""Tests for the combined criterion_7b_assisted evaluator.

The assisted variant preserves the genuine 7B *classification* but (a) does not
abstain merely because the model selected no student evidence, instead
rule-selecting a real student turn and recording provenance; (b) replaces the
model's repetitive/boilerplate rationale with a rule-generated, evidence-grounded
explanation; and (c) records per-field provenance. It never fabricates evidence,
classifications or scores.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

from app.core.criterion_evaluation import (
    ASSESSMENT_METHOD,
    CLASSIFICATION_SCORE,
    CriterionClassificationEvaluator,
    _is_boilerplate_rationale,
    build_reference_catalog,
    rule_select_student_evidence,
)
from app.core.llm.base import LLMResponse
from app.core.scoring import CRITERION_WEIGHTS


def _context():
    transcript = [
        SimpleNamespace(speaker_type="opposing_counsel", text="The delivery was late.", sequence_no=1),
        SimpleNamespace(speaker_type="learner", text="The contract required delivery by 1 May, and exhibit A, the dated invoice, confirms it arrived on 3 May.", sequence_no=2),
        SimpleNamespace(speaker_type="learner", text="I respectfully acknowledge the weather delay is disputed and do not press that point before the court.", sequence_no=3),
    ]
    case = SimpleNamespace(
        title="Acme v. Bolt",
        evidence_bundle=[SimpleNamespace(id="DOC1", title="Supply Agreement", description="Clause 4 sets the 1 May deadline.", date="2024-01-01", is_presented=True)],
        agreed_facts=["Delivery occurred on 3 May."],
        disputed_facts=["The cause of the delay."],
    )
    return SimpleNamespace(transcript=transcript, case=case, session=SimpleNamespace())


class _ScriptClient:
    def __init__(self, script):
        self._script = list(script)
        self.calls = 0

    async def complete_json(self, messages, **kwargs):
        self.calls += 1
        item = self._script.pop(0) if self._script else self._default()
        return LLMResponse(text=item, model="qwen2.5-7b-test")

    @staticmethod
    def _default():
        return json.dumps({"classification": "demonstrated_correctly", "student_turn_refs": [], "document_refs": [], "case_fact_refs": [], "rationale": "The student demonstrates the target behavior in context."})


def _payload(classification, student_refs, rationale="The student demonstrates the target behavior in context."):
    return json.dumps({
        "classification": classification,
        "student_turn_refs": student_refs,
        "document_refs": [],
        "case_fact_refs": [],
        "rationale": rationale,
    })


# --- helpers ---------------------------------------------------------------

def test_boilerplate_detection():
    assert _is_boilerplate_rationale("The student demonstrates the target behavior in context.")
    assert _is_boilerplate_rationale("the student addresses the behavior incompletely")
    assert not _is_boilerplate_rationale("The advocate tied the 1 May deadline to exhibit A and conceded the disputed weather point.")


def test_rule_select_returns_a_real_turn_when_model_picks_none():
    catalog = build_reference_catalog(_context())
    picked = rule_select_student_evidence("evidence_handling", catalog)
    assert picked and picked[0] in catalog["student_turn_refs"]
    # evidence_handling cues (invoice/exhibit/dated) favour S1.
    assert picked == ["S1"]


def test_rule_select_empty_when_no_student_turns():
    assert rule_select_student_evidence("radical_clarity", {"student_turn_refs": {}, "document_refs": {}, "case_fact_refs": {}}) == []


# --- assisted row behaviour -------------------------------------------------

def _run_assisted(script):
    ev = CriterionClassificationEvaluator(_ScriptClient(script), assisted=True)
    return asyncio.run(ev.evaluate(_context()))


def test_empty_model_evidence_is_scored_not_abstained():
    # Model classifies but selects NO student evidence (the live failure mode).
    rows = _run_assisted([_payload("demonstrated_correctly", [])] * len(CRITERION_WEIGHTS))
    assert len(rows) == len(CRITERION_WEIGHTS)
    for row in rows:
        assert row["assessment_status"] == "assessed"
        assert row["score"] == CLASSIFICATION_SCORE["demonstrated_correctly"]
        bd = row["behaviour_breakdown"]
        assert bd["evidence_provenance"] == "rule_selected"
        assert bd["classification_provenance"] == "fine_tuned_7b"
        assert bd["explanation_provenance"] == "rule_generated"
        assert bd["model_rationale_is_boilerplate"] is True
        # The rule-generated explanation must NOT be the model's boilerplate.
        assert "target behavior in context" not in row["explanation"].lower()
        assert row["evidence_quote"]  # a real student turn was attached


def test_model_selected_evidence_is_preserved():
    rows = _run_assisted([_payload("partially_demonstrated", ["S1"])] * len(CRITERION_WEIGHTS))
    for row in rows:
        assert row["assessment_status"] == "assessed"
        bd = row["behaviour_breakdown"]
        assert bd["evidence_provenance"] == "model_selected"
        assert bd["student_turn_refs"] == ["S1"]


def test_not_observed_still_abstains_without_score():
    rows = _run_assisted([_payload("not_observed", [])] * len(CRITERION_WEIGHTS))
    for row in rows:
        assert row["assessment_status"] == "not_observed"
        assert row["score"] is None
        assert row["evidence_quote"] is None
        assert row["behaviour_breakdown"]["explanation_provenance"] == "rule_generated"


def test_scores_are_deterministic_from_classification():
    rows = _run_assisted([_payload("demonstrated_incorrectly", [])] * len(CRITERION_WEIGHTS))
    for row in rows:
        assert row["score"] == CLASSIFICATION_SCORE["demonstrated_incorrectly"]
        assert row["assessment_method"] == ASSESSMENT_METHOD


def test_retry_preserves_assessed_rows_and_breakdown_without_model_calls():
    # Recovery path (item 11): re-running evaluate with existing_assessments must
    # reuse already-assessed criteria WITHOUT any new 7B call, and must keep their
    # provenance breakdown (item 13). The caller passes the parsed dict under
    # "behaviour_breakdown"; a raw DB row would carry "behaviour_breakdown_json".
    from app.core.criterion_evaluation import ASSESSMENT_METHOD, CONTRACT_VERSION

    existing = [
        {
            "criterion_code": code,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": CONTRACT_VERSION,
            "assessment_status": "assessed",
            "score": 90.0,
            "explanation": "prior explanation",
            "feedback": "prior feedback",
            "evidence_quote": "prior quote",
            "behaviour_breakdown": {
                "classification_provenance": "fine_tuned_7b",
                "evaluation_variant": "criterion_7b_assisted",
                "evidence_provenance": "rule_selected",
            },
        }
        for code in CRITERION_WEIGHTS
    ]
    client = _ScriptClient([])  # empty: any model call would blow up the default path
    ev = CriterionClassificationEvaluator(client, assisted=True)
    rows = asyncio.run(ev.evaluate(_context(), existing_assessments=existing))
    assert client.calls == 0  # no criterion was re-evaluated
    assert len(rows) == len(CRITERION_WEIGHTS)
    for row in rows:
        assert row["assessment_status"] == "assessed"
        assert row["score"] == 90.0
        bd = row["behaviour_breakdown"]
        assert bd.get("classification_provenance") == "fine_tuned_7b"
        assert bd.get("evaluation_variant") == "criterion_7b_assisted"


def test_retry_reevaluates_only_not_assessed_criteria():
    # A mix of one preserved-assessed criterion and the rest not_assessed: only
    # the not_assessed ones trigger a model call.
    from app.core.criterion_evaluation import ASSESSMENT_METHOD, CONTRACT_VERSION

    codes = list(CRITERION_WEIGHTS)
    preserved_code = codes[0]
    existing = [
        {
            "criterion_code": preserved_code,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": CONTRACT_VERSION,
            "assessment_status": "assessed",
            "score": 75.0,
            "explanation": "prior",
            "feedback": "prior",
            "evidence_quote": "prior",
            "behaviour_breakdown": {"evaluation_variant": "criterion_7b_assisted"},
        }
    ]
    # Script enough payloads for the remaining 7 criteria.
    client = _ScriptClient([_payload("demonstrated_correctly", [])] * (len(codes) - 1))
    ev = CriterionClassificationEvaluator(client, assisted=True)
    rows = asyncio.run(ev.evaluate(_context(), existing_assessments=existing))
    assert client.calls == len(codes) - 1  # preserved criterion was not re-run
    by = {r["criterion_code"]: r for r in rows}
    assert by[preserved_code]["score"] == 75.0  # untouched


def test_assisted_does_not_fabricate_when_no_student_turns():
    # No learner turns at all -> evaluate() can still be called with a doc-only context.
    ctx = _context()
    ctx.transcript = [SimpleNamespace(speaker_type="opposing_counsel", text="x", sequence_no=1)]
    ev = CriterionClassificationEvaluator(_ScriptClient([_payload("demonstrated_correctly", [])] * len(CRITERION_WEIGHTS)), assisted=True)
    rows = asyncio.run(ev.evaluate(ctx))
    # With no student turns, nothing can be grounded -> academic insufficient
    # evidence, not an evaluator failure or a fabricated score.
    for row in rows:
        assert row["assessment_status"] == "insufficient_evidence"
        assert row["score"] is None
        assert (row["behaviour_breakdown"] or {}).get("failure_category") == "insufficient_student_evidence"
