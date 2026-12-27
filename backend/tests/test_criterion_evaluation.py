"""Tests for the dedicated 7B criterion-classification evaluator integration layer.

These exercise the adapter in full offline: contract validation, the deterministic
server-owned classification->score mapping, criterion-code translation, the bounded
retry/abstention path, and a REPLAY of the real recovered 7B pilot outputs
(``adapter_nf4_raw.jsonl``) to prove the live model's contract is accepted verbatim.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.criterion_evaluation import (
    ASSESSMENT_METHOD,
    CLASSIFICATION_LABELS,
    CLASSIFICATION_SCORE,
    CLASSIFICATION_STATUS,
    CONTRACT_VERSION,
    MAX_EVIDENCE_CONTEXT_CHARS,
    CriterionClassificationEvaluator,
    CriterionContractError,
    build_reference_catalog,
    validate_classification,
)
from app.core.llm.base import LLMResponse
from app.core.llm.exceptions import LLMAPIError, LLMError, LLMTimeoutError
from app.core.scoring import CRITERION_WEIGHTS


# --------------------------------------------------------------------------- #
# Fixtures: a minimal frozen-context stub and a scriptable LLM client.
# --------------------------------------------------------------------------- #
def _context():
    transcript = [
        SimpleNamespace(speaker_type="opposing_counsel", text="The delivery was late.", sequence_no=1),
        SimpleNamespace(speaker_type="learner", text="The contract required delivery by 1 May, and exhibit A confirms it arrived on 3 May.", sequence_no=2),
        SimpleNamespace(speaker_type="learner", text="I acknowledge the weather delay is disputed and do not press that point.", sequence_no=3),
    ]
    case = SimpleNamespace(
        title="Acme v. Bolt",
        evidence_bundle=[
            SimpleNamespace(id="DOC1", title="Supply Agreement", description="Clause 4 sets the 1 May deadline.", date="2024-01-01", is_presented=True),
        ],
        agreed_facts=["Delivery occurred on 3 May."],
        disputed_facts=["The cause of the delay."],
    )
    return SimpleNamespace(transcript=transcript, case=case, session=SimpleNamespace())


class _ScriptClient:
    """Returns queued payloads (str) or raises queued exceptions, in order."""

    def __init__(self, script):
        self._script = list(script)
        self.calls = 0

    async def complete_json(self, messages, **kwargs):
        self.calls += 1
        item = self._script.pop(0) if self._script else self._script_default()
        if isinstance(item, Exception):
            raise item
        return LLMResponse(text=item, model="qwen2.5-7b-test")

    @staticmethod
    def _script_default():
        return json.dumps(
            {
                "classification": "not_observed",
                "student_turn_refs": [],
                "document_refs": [],
                "case_fact_refs": [],
                "rationale": "No opportunity in the saved record.",
            }
        )


def _valid_payload(classification="demonstrated_correctly"):
    refs = {"student_turn_refs": ["S1"], "document_refs": [], "case_fact_refs": []}
    if classification == "not_observed":
        refs = {"student_turn_refs": [], "document_refs": [], "case_fact_refs": []}
    return json.dumps({"classification": classification, "rationale": "Clear and supported.", **refs})


# --------------------------------------------------------------------------- #
# build_reference_catalog
# --------------------------------------------------------------------------- #
def test_reference_catalog_enumerates_student_documents_and_facts():
    catalog = build_reference_catalog(_context())
    assert list(catalog["student_turn_refs"]) == ["S1", "S2"]
    assert list(catalog["document_refs"]) == ["D1"]
    assert list(catalog["case_fact_refs"]) == ["F1", "F2"]
    assert catalog["case_fact_refs"]["F1"].startswith("[agreed]")
    assert catalog["case_fact_refs"]["F2"].startswith("[disputed]")


# --------------------------------------------------------------------------- #
# validate_classification
# --------------------------------------------------------------------------- #
def _catalog():
    return {
        "student_turn_refs": {"S1": "sentence one", "S2": "sentence two"},
        "document_refs": {"D1": "doc one"},
        "case_fact_refs": {"F1": "fact one"},
    }


def test_valid_classification_accepted():
    out = validate_classification(_valid_payload(), _catalog())
    assert out["classification"] == "demonstrated_correctly"
    assert out["student_turn_refs"] == ["S1"]


@pytest.mark.parametrize("label", CLASSIFICATION_LABELS)
def test_all_trained_labels_validate(label):
    out = validate_classification(_valid_payload(label), _catalog())
    assert out["classification"] == label


def test_rejects_non_json():
    with pytest.raises(CriterionContractError):
        validate_classification("not json", _catalog())


def test_rejects_extra_or_missing_keys():
    bad = json.dumps({"classification": "not_observed", "student_turn_refs": []})
    with pytest.raises(CriterionContractError):
        validate_classification(bad, _catalog())


def test_rejects_unknown_label():
    bad = json.dumps(
        {"classification": "excellent", "student_turn_refs": ["S1"], "document_refs": [], "case_fact_refs": [], "rationale": "x"}
    )
    with pytest.raises(CriterionContractError):
        validate_classification(bad, _catalog())


def test_rejects_unavailable_reference_identifier():
    bad = json.dumps(
        {"classification": "demonstrated_correctly", "student_turn_refs": ["S9"], "document_refs": [], "case_fact_refs": [], "rationale": "x"}
    )
    with pytest.raises(CriterionContractError):
        validate_classification(bad, _catalog())


def test_rejects_duplicate_reference():
    bad = json.dumps(
        {"classification": "demonstrated_correctly", "student_turn_refs": ["S1", "S1"], "document_refs": [], "case_fact_refs": [], "rationale": "x"}
    )
    with pytest.raises(CriterionContractError):
        validate_classification(bad, _catalog())


def test_not_observed_must_cite_nothing():
    bad = json.dumps(
        {"classification": "not_observed", "student_turn_refs": ["S1"], "document_refs": [], "case_fact_refs": [], "rationale": "x"}
    )
    with pytest.raises(CriterionContractError):
        validate_classification(bad, _catalog())


def test_positive_judgement_requires_student_reference():
    bad = json.dumps(
        {"classification": "partially_demonstrated", "student_turn_refs": [], "document_refs": ["D1"], "case_fact_refs": [], "rationale": "x"}
    )
    with pytest.raises(CriterionContractError):
        validate_classification(bad, _catalog())


def test_blank_rationale_rejected():
    bad = json.dumps(
        {"classification": "not_observed", "student_turn_refs": [], "document_refs": [], "case_fact_refs": [], "rationale": "   "}
    )
    with pytest.raises(CriterionContractError):
        validate_classification(bad, _catalog())


# --------------------------------------------------------------------------- #
# Deterministic server-owned mapping
# --------------------------------------------------------------------------- #
def test_mapping_is_deterministic_and_abstains_cleanly():
    assert CLASSIFICATION_SCORE["demonstrated_correctly"] == 90.0
    assert CLASSIFICATION_SCORE["partially_demonstrated"] == 55.0
    assert CLASSIFICATION_SCORE["demonstrated_incorrectly"] == 15.0
    assert CLASSIFICATION_SCORE["not_observed"] is None
    assert CLASSIFICATION_STATUS["not_observed"] == "not_observed"
    # Every assessed anchor stays inside the official 1-100 range.
    for label in ("demonstrated_correctly", "partially_demonstrated", "demonstrated_incorrectly"):
        assert 1.0 <= CLASSIFICATION_SCORE[label] <= 100.0
        assert CLASSIFICATION_STATUS[label] == "assessed"


# --------------------------------------------------------------------------- #
# Full evaluate() over eight criteria
# --------------------------------------------------------------------------- #
def test_evaluate_produces_eight_rows_in_pipeline_shape():
    client = _ScriptClient([_valid_payload("demonstrated_correctly")] * len(CRITERION_WEIGHTS))
    rows = asyncio.run(CriterionClassificationEvaluator(client).evaluate(_context()))
    assert [r["criterion_code"] for r in rows] == list(CRITERION_WEIGHTS)
    for row in rows:
        assert row["assessment_status"] == "assessed"
        assert row["score"] == 90.0
        assert row["assessment_method"] == ASSESSMENT_METHOD
        assert row["rubric_version"] == CONTRACT_VERSION
        assert row["evidence_quote"]  # resolved from S1
        # The weight table is untouched and the criterion is a real official one.
        assert row["criterion_code"] in CRITERION_WEIGHTS
        assert set(row) >= {"explanation", "feedback", "behaviour_breakdown"}
    assert client.calls == len(CRITERION_WEIGHTS)


def test_empathy_criterion_code_is_canonical_in_output():
    client = _ScriptClient([_valid_payload("demonstrated_correctly")] * len(CRITERION_WEIGHTS))
    rows = asyncio.run(CriterionClassificationEvaluator(client).evaluate(_context()))
    codes = {r["criterion_code"] for r in rows}
    assert "empathy_self_control" in codes  # canonical system code
    assert "empathy_and_self_control" not in codes  # trained alias not leaked


def test_invalid_then_valid_retry_succeeds():
    # First criterion: one bad payload then a good one (bounded retry recovers).
    script = ["{bad json"] + [_valid_payload("partially_demonstrated")] * len(CRITERION_WEIGHTS)
    rows = asyncio.run(CriterionClassificationEvaluator(_ScriptClient(script)).evaluate(_context()))
    assert rows[0]["assessment_status"] == "assessed"
    assert rows[0]["score"] == 55.0


def test_two_invalid_attempts_yield_not_assessed_without_zero():
    # First criterion fails twice -> not_assessed with no score; never a zero.
    script = ["{bad", "{bad"] + [_valid_payload("not_observed")] * len(CRITERION_WEIGHTS)
    rows = asyncio.run(CriterionClassificationEvaluator(_ScriptClient(script)).evaluate(_context()))
    assert rows[0]["assessment_status"] == "not_assessed"
    assert rows[0]["score"] is None
    assert rows[0]["behaviour_breakdown"]["failure_category"] == "invalid_model_output"


def test_llm_error_is_handled_as_unavailable():
    client = _ScriptClient([LLMError("endpoint down")] + [_valid_payload()] * len(CRITERION_WEIGHTS))
    rows = asyncio.run(CriterionClassificationEvaluator(client).evaluate(_context()))
    assert rows[0]["assessment_status"] == "not_assessed"
    assert rows[0]["score"] is None


@pytest.mark.parametrize(
    ("error", "failure_category"),
    [
        (LLMTimeoutError("inference timed out"), "timeout"),
        (LLMAPIError("LLM provider network connection failed."), "evaluator_unavailable"),
        (LLMAPIError("evaluator GPU out of memory after retry", status_code=503), "cuda_memory_failure"),
        (LLMAPIError("model generation failed", status_code=500), "model_inference_failure"),
    ],
)
def test_technical_failures_keep_distinct_report_categories(error, failure_category):
    rows = asyncio.run(CriterionClassificationEvaluator(_ScriptClient([error])).evaluate(_context()))
    assert rows[0]["assessment_status"] == "not_assessed"
    assert rows[0]["score"] is None
    assert rows[0]["behaviour_breakdown"]["failure_category"] == failure_category


def test_missing_student_submission_is_academic_insufficient_evidence_not_technical_failure():
    context = _context()
    context.transcript = [turn for turn in context.transcript if turn.speaker_type != "learner"]
    payload = json.dumps(
        {
            "classification": "demonstrated_correctly",
            "student_turn_refs": [],
            "document_refs": [],
            "case_fact_refs": [],
            "rationale": "The case contains no student advocacy response.",
        }
    )
    rows = asyncio.run(
        CriterionClassificationEvaluator(_ScriptClient([payload]), assisted=True).evaluate(context)
    )
    assert rows[0]["assessment_status"] == "insufficient_evidence"
    assert rows[0]["score"] is None
    assert rows[0]["behaviour_breakdown"]["failure_category"] == "insufficient_student_evidence"


def test_existing_assessment_is_preserved_without_recall():
    existing = [
        {
            "criterion_code": "radical_clarity",
            "assessment_status": "assessed",
            "score": 88.0,
            "explanation": "kept",
            "feedback": "kept",
            "evidence_quote": "S1 text",
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": CONTRACT_VERSION,
            "behaviour_breakdown_json": json.dumps({"classification": "demonstrated_correctly"}),
        }
    ]
    client = _ScriptClient([_valid_payload("not_observed")] * len(CRITERION_WEIGHTS))
    rows = asyncio.run(CriterionClassificationEvaluator(client).evaluate(_context(), existing_assessments=existing))
    kept = next(r for r in rows if r["criterion_code"] == "radical_clarity")
    assert kept["score"] == 88.0
    # One fewer model call than criteria, because the preserved one was not recalled.
    assert client.calls == len(CRITERION_WEIGHTS) - 1


@pytest.mark.parametrize("hallucinated", ["S3", "D2", "F5", "S99"])
def test_reference_validated_against_this_inputs_catalog_not_the_answer(hallucinated):
    # The catalog is built from THIS input's context (2 student turns, 1 doc, 2 facts);
    # a ref the input never offered is rejected even though it is a plausible identifier.
    catalog = build_reference_catalog(_context())
    key = {"S": "student_turn_refs", "D": "document_refs", "F": "case_fact_refs"}[hallucinated[0]]
    payload = {
        "classification": "demonstrated_correctly",
        "student_turn_refs": ["S1"],
        "document_refs": [],
        "case_fact_refs": [],
        "rationale": "cited an identifier not in this input",
    }
    payload[key] = payload[key] + [hallucinated] if key != "student_turn_refs" else ["S1", hallucinated]
    with pytest.raises(CriterionContractError):
        validate_classification(json.dumps(payload), catalog)


def test_single_oversized_submission_fails_closed_without_silent_truncation():
    # The degenerate case only: ONE submission larger than the whole budget cannot be
    # bounded without truncating its own text, so it fails closed (not_assessed).
    big_turn = SimpleNamespace(speaker_type="learner", text="x " * (MAX_EVIDENCE_CONTEXT_CHARS // 2 + 500), sequence_no=2)
    ctx = SimpleNamespace(
        transcript=[big_turn],
        case=SimpleNamespace(evidence_bundle=[], agreed_facts=[], disputed_facts=[]),
        session=SimpleNamespace(),
    )

    class _Boom:
        async def complete_json(self, *a, **k):
            raise AssertionError("model must not be called for a single oversized submission")

    rows = asyncio.run(CriterionClassificationEvaluator(_Boom()).evaluate(ctx))
    assert len(rows) == len(CRITERION_WEIGHTS)
    assert all(r["assessment_status"] == "not_assessed" and r["score"] is None for r in rows)
    assert all((r["behaviour_breakdown"] or {}).get("error") == "context_too_large" for r in rows)


def test_many_turns_over_budget_are_bounded_and_flagged_not_refused():
    # A long hearing of many normal-sized turns exceeding the budget must NOT be
    # refused: evidence is bounded deterministically, lower-priority turns are set
    # aside EXPLICITLY (evidence_bounded + omitted_refs), and scoring proceeds.
    turns = [
        SimpleNamespace(speaker_type="learner", text="This is student submission number " + str(i) + " " + ("detail " * 60), sequence_no=i)
        for i in range(60)
    ]
    ctx = SimpleNamespace(
        transcript=turns,
        case=SimpleNamespace(evidence_bundle=[], agreed_facts=[], disputed_facts=[]),
        session=SimpleNamespace(),
    )
    client = _ScriptClient([_valid_payload("demonstrated_correctly")] * len(CRITERION_WEIGHTS))
    rows = asyncio.run(CriterionClassificationEvaluator(client).evaluate(ctx))
    assert len(rows) == len(CRITERION_WEIGHTS)
    # Not refused: the model was called and criteria were assessed.
    assert client.calls == len(CRITERION_WEIGHTS)
    assert all(r["assessment_status"] == "assessed" for r in rows)
    # Omission is explicit, never silent.
    assert all((r["behaviour_breakdown"] or {}).get("evidence_bounded") is True for r in rows)
    assert all((r["behaviour_breakdown"] or {}).get("omitted_refs", {}).get("student_turn_refs") for r in rows)
    assert all("set aside to fit the evaluator's context budget" in r["explanation"] for r in rows)


def test_normal_hearing_is_not_bounded():
    # A normal-length hearing has no omissions and no bounded flag.
    client = _ScriptClient([_valid_payload("demonstrated_correctly")] * len(CRITERION_WEIGHTS))
    rows = asyncio.run(CriterionClassificationEvaluator(client).evaluate(_context()))
    assert all((r["behaviour_breakdown"] or {}).get("evidence_bounded") is False for r in rows)
    assert all(not (r["behaviour_breakdown"] or {}).get("omitted_refs") for r in rows)


# --------------------------------------------------------------------------- #
# REPLAY: real recovered 7B pilot outputs must validate under this contract.
# --------------------------------------------------------------------------- #
_RAW = (
    Path(__file__).resolve().parents[2]
    / "data" / "training" / "courtly_7b_verified" / "extracted" / "adapter_nf4_raw.jsonl"
)


@pytest.mark.skipif(not _RAW.exists(), reason="recovered 7B raw outputs not present in this checkout")
def test_real_7b_pilot_outputs_satisfy_the_contract():
    records = [json.loads(line) for line in _RAW.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert records, "expected recovered pilot records"
    # Build a permissive catalog covering every identifier the pilot gold used,
    # so validation measures contract conformance, not our synthetic context.
    offered_s, offered_d, offered_f = set(), set(), set()
    for rec in records:
        raw = json.loads(rec["raw"])
        offered_s.update(raw.get("student_turn_refs") or [])
        offered_d.update(raw.get("document_refs") or [])
        offered_f.update(raw.get("case_fact_refs") or [])
    catalog = {
        "student_turn_refs": {ref: "pilot sentence" for ref in offered_s},
        "document_refs": {ref: "pilot document" for ref in offered_d},
        "case_fact_refs": {ref: "pilot fact" for ref in offered_f},
    }
    accepted = 0
    for rec in records:
        validated = validate_classification(rec["raw"], catalog)
        assert validated["classification"] in CLASSIFICATION_LABELS
        accepted += 1
    # Every recovered pilot generation conforms to the integration contract.
    assert accepted == len(records)
