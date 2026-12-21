import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.evaluation import (
    EVALUATION_GROUPS,
    CourtroomEvaluationService,
    EvaluationError,
    _build_evaluation_response_schema,
    _build_student_evidence_catalog,
    _evidence_alignment_error,
    _repair_evidence_constraints,
    _targeted_evaluation_repair,
)
from app.core.scoring import CRITERION_WEIGHTS


class SequenceClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.call_options = []

    async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
        self.calls.append(messages)
        self.call_options.append(
            {
                "temperature": temperature,
                "max_tokens": max_tokens,
                "timeout_seconds": timeout_seconds,
            }
        )
        return SimpleNamespace(text=self.responses.pop(0) if self.responses else valid_response())

    @staticmethod
    def _apply_test_schema(text, response_schema):
        """Shape a queued test response like a JSON-schema-constrained provider."""
        try:
            payload = json.loads(text)
        except (TypeError, json.JSONDecodeError):
            return text
        array_schema = (response_schema or {}).get("properties", {}).get("scores", {})
        item_schema = array_schema.get("items", {})
        allowed = item_schema.get("properties", {}).get("criterion_code", {}).get("enum")
        single_allowed = (response_schema or {}).get("properties", {}).get("criterion_code", {}).get("enum")
        if isinstance(payload, dict) and isinstance(payload.get("scores"), list) and allowed:
            return json.dumps({
                "scores": [
                    item for item in payload["scores"]
                    if isinstance(item, dict) and item.get("criterion_code") in allowed
                ]
            })
        if isinstance(payload, dict) and isinstance(payload.get("scores"), list) and single_allowed:
            match = next(
                (item for item in payload["scores"]
                 if isinstance(item, dict) and item.get("criterion_code") in single_allowed),
                None,
            )
            return json.dumps(match) if match is not None else text
        return text

    async def complete_json(
        self, messages, temperature=None, max_tokens=None, timeout_seconds=None, response_schema=None
    ):
        response = await self.complete(messages, temperature, max_tokens, timeout_seconds)
        if hasattr(self, "response_schemas"):
            self.response_schemas.append(response_schema)
        return SimpleNamespace(text=self._apply_test_schema(response.text, response_schema))


class JsonModeSequenceClient(SequenceClient):
    def __init__(self, responses):
        super().__init__(responses)
        self.json_mode_calls = 0
        self.response_schemas = []

    async def complete_json(
        self, messages, temperature=None, max_tokens=None, timeout_seconds=None, response_schema=None
    ):
        self.json_mode_calls += 1
        response = await self.complete(messages, temperature, max_tokens, timeout_seconds)
        self.response_schemas.append(response_schema)
        return SimpleNamespace(text=self._apply_test_schema(response.text, response_schema))


class StubContextService:
    class Formatter:
        @staticmethod
        def format_context_for_prompt(context):
            return "Fictional completed transcript for a test."

    formatter = Formatter()

    @staticmethod
    def build_context(**kwargs):
        return SimpleNamespace(
            transcript=[
                SimpleNamespace(
                    speaker_type="learner",
                    text="The recorded delivery chronology supports the claimant's contract submission.",
                )
            ],
            is_transcript_truncated=False,
        )


class StrategicContextService:
    class Formatter:
        @staticmethod
        def format_context_for_prompt(context):
            return "Saved partial transcript with two learner submissions."

    formatter = Formatter()

    @staticmethod
    def build_context(**kwargs):
        return SimpleNamespace(
            transcript=[
                SimpleNamespace(speaker_type="learner", text="The delivery was late."),
                SimpleNamespace(
                    speaker_type="learner",
                    text="I ask the Court to assess the agreed delay and arrival condition as distinct questions.",
                ),
            ],
            is_transcript_truncated=False,
        )


def valid_response():
    return json.dumps(
        {
            "scores": [
                {
                    "criterion_code": code,
                    "score": 60,
                    "evidence_id": "T01-S01",
                    "decision": "assess",
                    "explanation": "This test explanation refers to the recorded transcript.",
                    "feedback": "Connect the point to the record and requested relief.",
                }
                for code in CRITERION_WEIGHTS
            ]
        }
    )


def valid_single_response(code, *, score=60, evidence=None, explanation=None):
    return json.dumps(
        {
            "criterion_code": code,
            "score": score,
            "evidence_id": "T01-S01",
            "decision": "assess",
            "explanation": explanation or "This test explanation refers to the recorded transcript.",
            "feedback": "Connect the point to the record and requested relief.",
        }
    )


def test_evaluation_retries_once_with_schema_repair_instruction():
    client = SequenceClient(['{"scores": []}', valid_response()])
    service = CourtroomEvaluationService(client, StubContextService())

    scores = asyncio.run(service.evaluate(1, object(), object()))

    assert len(scores) == 8
    assert len(client.calls) == 3
    assert "Repair only the following invalid or missing criterion results" in client.calls[1][-1].content
    assert "exactly 4 objects" in client.calls[1][-1].content
    assert "STUDENT EVIDENCE BANK" in client.calls[0][1].content
    assert "T01-S01" in client.calls[0][1].content
    assert "Verbatim student evidence bank" in client.calls[1][-1].content
    assert "Never write a quote" in client.calls[1][-1].content
    assert "use 'numeric_score'" in client.calls[1][-1].content
    assert "rubric weight is not its score" in client.calls[1][-1].content
    assert "evidence_id must be an exact bank ID" in client.calls[1][-1].content
    assert "10%" not in client.calls[1][-1].content
    assert all('Transcript evidence: "' in item["explanation"] for item in scores)
    assert "Never claim a concession unless the selected words expressly support it" in client.calls[0][0].content


def test_student_evidence_catalog_keeps_exact_sentences_and_stable_ids():
    submission = "The delivery was late. We ask the Court to assess causation separately."

    catalog = _build_student_evidence_catalog([submission])

    assert catalog == {
        "T01-S01": "The delivery was late.",
        "T01-S02": "We ask the Court to assess causation separately.",
    }
    assert all(sentence in submission for sentence in catalog.values())


def test_model_selected_evidence_id_is_resolved_to_exact_saved_student_sentence():
    submission = "The delivery was late. We ask the Court to assess causation separately."
    catalog = _build_student_evidence_catalog([submission])
    payload = json.loads(valid_response())
    for item in payload["scores"]:
        item["evidence_id"] = "T01-S02"

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(payload), [submission], catalog
    )

    assert len(scores) == 8
    assert all('Transcript evidence: "We ask the Court to assess causation separately."' in item["explanation"] for item in scores)


def test_single_criterion_repair_accepts_unambiguous_object_envelope():
    submission = "Your Honor, the agreed facts show the delivery was late."
    catalog = _build_student_evidence_catalog([submission])
    raw = json.dumps(
        {
            "criterion_code": "empathy_self_control",
            "score": 55,
            "evidence_id": "T01-S01",
            "decision": "assess",
            "explanation": "Uses a respectful address; composure under pressure remains untested.",
            "feedback": "Continue using concise and respectful submissions.",
        }
    )

    scores = CourtroomEvaluationService._parse_scores(
        raw,
        [submission],
        catalog,
        expected_codes=["empathy_self_control"],
    )

    assert len(scores) == 1
    assert scores[0]["criterion_code"] == "empathy_self_control"
    assert 'Transcript evidence: "Your Honor, the agreed facts show the delivery was late."' in scores[0]["explanation"]


def test_unknown_or_conflicting_evaluator_evidence_reference_is_rejected():
    submission = "The delivery was late."
    catalog = _build_student_evidence_catalog([submission])
    payload = json.loads(valid_response())
    payload["scores"][0]["evidence_id"] = "T99-S99"

    with pytest.raises(EvaluationError, match="not in the saved Student Advocate evidence bank"):
        CourtroomEvaluationService._parse_scores(json.dumps(payload), [submission], catalog)

    payload["scores"][0]["evidence_id"] = "T01-S01"
    payload["scores"][0]["evidence_quote"] = submission
    with pytest.raises(EvaluationError, match="server-resolved evidence_id"):
        CourtroomEvaluationService._parse_scores(json.dumps(payload), [submission], catalog)


def test_evaluation_repair_targets_an_unsupported_exceptional_score():
    unsupported = json.loads(valid_response())
    item = next(x for x in unsupported["scores"] if x["criterion_code"] == "radical_clarity")
    item["score"] = 95
    item["explanation"] = "Presents a clear summary of the established facts."
    client = SequenceClient(
        [
            json.dumps(unsupported),
            valid_single_response("radical_clarity", score=82, explanation="Strong, focused structure; next step: connect each point to the requested relief."),
        ]
    )

    scores = asyncio.run(
        CourtroomEvaluationService(client, StubContextService()).evaluate(1, object(), object())
    )

    assert len(scores) == 8
    assert len(client.calls) == 3
    assert "Use 80-89 for advanced but non-exceptional work" in client.calls[1][-1].content
    by_code = {item["criterion_code"]: item["score"] for item in scores}
    assert by_code["radical_clarity"] == 82
    assert all(score == 60 for code, score in by_code.items() if code != "radical_clarity")


def test_live_commercial_and_empathy_claims_repair_to_unscored_without_inventing_evidence():
    initial = json.loads(valid_response())
    by_code = {item["criterion_code"]: item for item in initial["scores"]}
    by_code["commercial_acumen"].update(
        {
            "score": 55,
            "explanation": "Learner connects the dispute to practical consequences but lacks specific details.",
            "feedback": "Discuss practical consequences of the delay and damage in more detail to strengthen the argument.",
        }
    )
    by_code["empathy_self_control"].update(
        {
            "score": 55,
            "explanation": "Learner shows composure but could demonstrate more respect and control under pressure.",
            "feedback": "Address the need for more respect and control under pressure, such as addressing opposing counsel with appropriate formalities.",
        }
    )
    repaired = {
        "scores": [
            {
                "criterion_code": code,
                "score": None,
                "evidence_id": None,
                "decision": "insufficient_evidence",
                "explanation": explanation,
                "feedback": feedback,
            }
            for code, explanation, feedback in (
                (
                    "commercial_acumen",
                    "Insufficient evidence that the student connected the recorded damage to business impact or proportionate relief.",
                    "State a supported practical impact or requested remedy when the record permits.",
                ),
                (
                    "empathy_self_control",
                    "Insufficient evidence of conduct to assess respect or self-control during this preliminary exchange.",
                    "Continue using professional submissions as the hearing progresses.",
                ),
            )
        ]
    }
    client = JsonModeSequenceClient(
        [json.dumps(initial), json.dumps(repaired), json.dumps(initial), json.dumps({
            "scores": [item for item in repaired["scores"] if item["criterion_code"] == "commercial_acumen"]
        })]
    )

    scores = asyncio.run(CourtroomEvaluationService(client, StubContextService()).evaluate(1, object(), object()))

    assert len(client.calls) == 4
    assert "empathy_self_control" in client.calls[1][-1].content
    assert "commercial_acumen" in client.calls[3][-1].content
    assert "backend derives its status and ignores stray score/evidence" in client.calls[1][-1].content
    by_code = {item["criterion_code"]: item for item in scores}
    for code in ("commercial_acumen", "empathy_self_control"):
        assert by_code[code]["assessment_status"] == "insufficient_evidence"
        assert by_code[code]["score"] is None
        assert by_code[code]["evidence_quote"] is None
    assert all(by_code[code]["score"] == 60 for code in by_code if code not in {"commercial_acumen", "empathy_self_control"})


def test_damage_and_failed_testing_facts_alone_do_not_support_commercial_acumen_link():
    error = _evidence_alignment_error(
        "commercial_acumen",
        "Learner connects the dispute to practical consequences but lacks specific details.",
        "Discuss practical consequences of the delay and damage in more detail.",
        "The receiving report records moisture damage to outer cartons and identifies 1,200 sensors that failed quality testing upon arrival.",
        ["The receiving report records moisture damage to outer cartons and identifies 1,200 sensors that failed quality testing upon arrival."],
    )

    assert error is not None
    assert "commercial consequence" in error.lower()


def test_commercial_acumen_rejects_delay_to_loss_claim_without_link_in_cited_sentence():
    error = _evidence_alignment_error(
        "commercial_acumen",
        "The student connects the delay to loss.",
        "This shows commercial judgment.",
        "The agreed record states the deadline was 10 March and delivery was 16 March; I ask for proportionate relief.",
        ["The agreed record states the deadline was 10 March and delivery was 16 March; I ask for proportionate relief."],
    )

    assert error == "Commercial-acumen evidence does not support the claimed connection between delay and loss."


@pytest.mark.parametrize(
    ("criterion", "quote", "explanation", "context", "expected"),
    [
        (
            "knowing_when_not_to_fight",
            "I would like to say the defendant is at fault, so my client must be compensated.",
            "Acknowledges evidentiary limits and narrowly narrows the dispute.",
            None,
            "70+ strategic-judgment score",
        ),
        (
            "fact_nuance",
            "Thank you, Your Honour.",
            "Distinguished between factual disputes and established facts.",
            None,
            "70+ fact-nuance score",
        ),
        (
            "commercial_acumen",
            "The delivery confirmation proves it was late and the goods were damaged.",
            "Identified damages and late delivery as key commercial issues.",
            None,
            "70+ commercial-acumen score",
        ),
        (
            "evidence_handling",
            "I presented Exhibit 1, the Master Freight Agreement, and Exhibit 2, the delivery confirmation.",
            "Presented relevant exhibits to support the argument.",
            None,
            "70+ evidence-handling score",
        ),
        (
            "empathy_self_control",
            "Thank you, Your Honour.",
            "The student remained composed and respectful.",
            None,
            "polite greeting alone",
        ),
        (
            "unshakable_credibility",
            "The damages were made before the goods were delivered.",
            "The student made an accurate submission.",
            "The agreed facts show damage on arrival but do not establish its cause or timing.",
            "timing claim",
        ),
    ],
)
def test_high_score_requires_specific_supported_criterion_evidence(
    criterion, quote, explanation, context, expected
):
    error = _evidence_alignment_error(
        criterion,
        explanation,
        "This is a strong performance.",
        quote,
        [quote],
        score=80,
        case_context=context,
    )

    assert error is not None
    assert expected.lower() in error.lower()


def test_supported_high_band_nuance_commercial_and_evidence_quotes_are_accepted():
    examples = [
        (
            "fact_nuance",
            "I ask the Court to treat the agreed delay and disputed cause as distinct questions.",
        ),
        (
            "commercial_acumen",
            "A remedy should match the loss proved; I ask the Court to limit relief to supported costs.",
        ),
        (
            "evidence_handling",
            "The delivery confirmation records the arrival condition but does not establish when moisture entered.",
        ),
    ]
    for criterion, quote in examples:
        assert _evidence_alignment_error(
            criterion,
            "The submission explains the relevant record and its limits.",
            "The reasoning is supported by the quoted words.",
            quote,
            [quote],
            score=76,
        ) is None


@pytest.mark.parametrize(
    ("criterion", "quote"),
    [
        (
            "knowing_when_not_to_fight",
            "I acknowledge that the record does not establish the cause of the failed tests, and I will not infer it.",
        ),
        (
            "commercial_acumen",
            "A proportionate remedy should be limited to the loss the evidence proves.",
        ),
        (
            "unshakable_credibility",
            "I acknowledge that the record does not establish the cause, so I will not infer it.",
        ),
        (
            "fact_nuance",
            "The delay and testing failures are separate facts; neither proves the other caused the outcome.",
        ),
        (
            "evidence_handling",
            "The exhibit was presented but admission status is unknown; I do not rely on its contents as admitted proof.",
        ),
    ],
)
def test_under_40_score_is_rejected_when_its_cited_sentence_demonstrates_the_criterion(criterion, quote):
    error = _evidence_alignment_error(
        criterion,
        "The cited sentence demonstrates the relevant behavior.",
        "The assessment should match the saved evidence.",
        quote,
        [quote],
        score=3,
    )

    assert error is not None
    assert "below 40" in error


def test_strategic_judgment_cannot_be_attributed_to_a_damage_only_quote():
    submissions = [
        "The record confirms delivery was eighteen days late.",
        (
            "The receiving report records moisture damage to cartons and failed testing. "
            "I accept that the transcript does not establish when moisture entered the shipment. "
            "I ask the Court to assess delay and causation as distinct questions."
        ),
    ]
    catalog = _build_student_evidence_catalog(submissions)
    response = json.loads(valid_response())
    item = next(x for x in response["scores"] if x["criterion_code"] == "knowing_when_not_to_fight")
    item.update(
        {
            "score": 80,
            "evidence_id": "T02-S01",
            "explanation": "Recognized the need to focus on agreed facts without delving into causation.",
        }
    )

    valid, invalid, errors = CourtroomEvaluationService._collect_valid_scores(
        json.dumps(response), submissions, catalog
    )

    assert len(valid) == 7
    assert invalid == ["knowing_when_not_to_fight"]
    assert "strategic judgment" in errors[0]
    allowed = _repair_evidence_constraints(invalid, errors, catalog)["knowing_when_not_to_fight"]
    assert allowed == ["T02-S02", "T02-S03"]


@pytest.mark.parametrize(
    ("criterion", "explanation", "feedback", "quote", "submissions", "expected"),
    [
        (
            "anticipating_counter_moves",
            "Directly responds to opposing counsel's causation argument.",
            "Keep addressing the other side's causal theory.",
            "The delivery was late.",
            ["The delivery was late."],
            "response to opposing counsel",
        ),
        (
            "commercial_acumen",
            "Explains the resulting production impact.",
            "Tie commercial consequences to evidence.",
            "1,200 sensors failed quality testing.",
            ["1,200 sensors failed quality testing."],
            "commercial consequence",
        ),
        (
            "evidence_handling",
            "Reserves causation for proof.",
            "Keep causation tied to proof.",
            "The delivery was late.",
            ["The delivery was late."],
            "reservation of causation",
        ),
        (
            "fact_nuance",
            "Separates delay and cause.",
            "Continue distinguishing the issues.",
            "The delivery was late.",
            ["The delivery was late."],
            "distinction between delay and cause",
        ),
        (
            "unshakable_credibility",
            "The student does not acknowledge causation.",
            "Address the limits in the record.",
            "The agreed deadline was May 15.",
            ["I acknowledge the record does not establish causation."],
            "conflicts with a saved student acknowledgment",
        ),
    ],
)
def test_observed_evidence_claim_mismatches_are_rejected(
    criterion, explanation, feedback, quote, submissions, expected
):
    assert expected in _evidence_alignment_error(
        criterion, explanation, feedback, quote, submissions
    )


def test_misaligned_explanation_repairs_only_that_criterion_and_retains_valid_results():
    submissions = [
        "The agreed delivery deadline was May 15, and delivery occurred June 2.",
        "I ask the Court to assess delivery delay and causation as distinct issues.",
    ]
    catalog = _build_student_evidence_catalog(submissions)
    response = json.loads(valid_response())
    by_code = {item["criterion_code"]: item for item in response["scores"]}
    by_code["anticipating_counter_moves"].update(
        {
            "explanation": "Directly responds to opposing counsel's causation argument.",
            "feedback": "Keep addressing the other side's causal theory.",
            "evidence_id": "T01-S01",
        }
    )
    by_code["knowing_when_not_to_fight"].update(
        {
            "score": 76,
            "evidence_id": "T02-S01",
            "decision": "assess",
            "explanation": "Separates delivery delay and causation as distinct issues.",
        }
    )

    valid, invalid, errors = CourtroomEvaluationService._collect_valid_scores(
        json.dumps(response), submissions, catalog
    )

    assert len(valid) == 7
    assert invalid == ["anticipating_counter_moves"]
    assert "evidence citation does not support" in errors[0]
    repair = _targeted_evaluation_repair(EvaluationError(errors[0]))
    assert "Repair only this criterion" in repair
    assert "Do not infer or attribute facts from another sentence" in repair


def test_single_criterion_repair_schema_is_narrowed_to_saved_strategic_evidence():
    submissions = [
        "The delivery was late. I ask the Court to assess the agreed delay and arrival condition as distinct questions."
    ]
    catalog = _build_student_evidence_catalog(submissions)
    constraints = _repair_evidence_constraints(
        ["knowing_when_not_to_fight"],
        ["Evaluator missed observable strategic judgment."],
        catalog,
    )

    schema = _build_evaluation_response_schema(
        ["knowing_when_not_to_fight"],
        list(catalog),
        single_object=True,
        evidence_ids_by_criterion=constraints,
    )

    assert schema["properties"]["criterion_code"]["enum"] == ["knowing_when_not_to_fight"]
    assert "oneOf" not in schema
    assert schema["properties"]["decision"]["enum"] == [
        "assess", "insufficient_evidence", "not_observed"
    ]
    assert schema["properties"]["evidence_id"]["enum"] == ["T01-S02", None]


def test_commercial_repair_schema_is_narrowed_to_student_stated_business_impact_or_remedy():
    submissions = [
        "The agreed facts say 1,200 sensors failed testing.",
        "I ask for proportionate replacement limited to those 1,200 failed sensors.",
    ]
    catalog = _build_student_evidence_catalog(submissions)
    constraints = _repair_evidence_constraints(
        ["commercial_acumen"],
        ["Commercial-acumen attribution claims a practical commercial consequence, but the cited student words state no business impact or proportionate relief."],
        catalog,
    )
    assert constraints == {"commercial_acumen": ["T02-S01"]}


def test_commercial_repair_keeps_full_bank_when_no_saved_sentence_states_a_business_link():
    catalog = _build_student_evidence_catalog(["The agreed facts say 1,200 sensors failed testing."])
    constraints = _repair_evidence_constraints(
        ["commercial_acumen"],
        ["Commercial-acumen attribution claims a practical commercial consequence."],
        catalog,
    )
    assert constraints == {}


def test_strategic_repair_does_not_force_a_concession_when_transcript_has_none():
    submissions = ["The delivery was late. The agreed date was May 15."]
    catalog = _build_student_evidence_catalog(submissions)

    constraints = _repair_evidence_constraints(
        ["knowing_when_not_to_fight"],
        ["Evaluator missed observable strategic judgment."],
        catalog,
    )
    schema = _build_evaluation_response_schema(
        ["knowing_when_not_to_fight"],
        list(catalog),
        single_object=True,
        evidence_ids_by_criterion=constraints,
    )

    assert constraints == {}
    assert schema["properties"]["evidence_id"]["enum"] == [*catalog, None]


def test_actual_evaluation_repair_uses_narrowed_evidence_id_schema():
    initial = json.loads(valid_response())
    knowing = next(item for item in initial["scores"] if item["criterion_code"] == "knowing_when_not_to_fight")
    knowing.update(
        {
            "score": 75,
            "evidence_id": "T01-S01",
            "decision": "assess",
            "explanation": "The student demonstrates strategic narrowing between delay and arrival condition.",
            "feedback": "Keep the issues distinct.",
        }
    )
    repaired = {
        "criterion_code": "knowing_when_not_to_fight",
        "score": 76,
        "evidence_id": "T02-S01",
        "decision": "assess",
        "explanation": "Separates the agreed delay and arrival condition as distinct questions.",
        "feedback": "Continue keeping the issues distinct.",
    }
    client = JsonModeSequenceClient([json.dumps(initial), json.dumps(repaired)])
    service = CourtroomEvaluationService(client, StrategicContextService())

    scores = asyncio.run(service.evaluate(1, object(), object()))

    assert len(scores) == 8
    assert client.json_mode_calls == 3
    repair_item = client.response_schemas[1]
    assert "oneOf" not in repair_item
    assert repair_item["properties"]["decision"]["enum"] == [
        "assess", "insufficient_evidence", "not_observed"
    ]
    assert repair_item["properties"]["evidence_id"]["enum"] == ["T02-S01", None]
    assert next(s for s in scores if s["criterion_code"] == "knowing_when_not_to_fight")["score"] == 76


def test_evaluation_repair_targets_a_low_empathy_score_without_observed_misconduct():
    unsupported = json.loads(valid_response())
    item = next(x for x in unsupported["scores"] if x["criterion_code"] == "empathy_self_control")
    item["score"] = 0
    item["explanation"] = "No evidence of emotional display or self-control."
    client = SequenceClient(
        [json.dumps(unsupported), valid_single_response("empathy_self_control", score=55)]
    )

    scores = asyncio.run(
        CourtroomEvaluationService(client, StubContextService()).evaluate(1, object(), object())
    )

    assert len(scores) == 8
    assert len(client.calls) == 3
    assert "Neutral speech or no emotional display is not a defect" in client.calls[1][-1].content


def test_unsupported_concession_is_rejected_and_repaired_against_student_words():
    unsupported = json.loads(valid_response())
    item = next(x for x in unsupported["scores"] if x["criterion_code"] == "knowing_when_not_to_fight")
    item["explanation"] = "The student conceded the materiality argument."
    client = JsonModeSequenceClient(
        [json.dumps(unsupported), valid_single_response("knowing_when_not_to_fight", score=55)]
    )
    service = CourtroomEvaluationService(client, StubContextService())

    scores = asyncio.run(service.evaluate(1, object(), object()))

    assert len(scores) == 8
    assert len(client.calls) == 3
    assert "attributed a concession" in client.calls[1][-1].content
    assert "knowing_when_not_to_fight" in client.calls[1][-1].content
    assert client.response_schemas[1]["type"] == "object"
    assert "scores" not in client.response_schemas[1].get("properties", {})
    assert len([score for score in scores if score["criterion_code"] != "knowing_when_not_to_fight"]) == 7


def test_unsupported_concession_in_feedback_is_rejected_not_just_explanation():
    response = json.loads(valid_response())
    item = next(x for x in response["scores"] if x["criterion_code"] == "knowing_when_not_to_fight")
    item["feedback"] = "The student made a justified concession."
    with pytest.raises(EvaluationError, match="attributed a concession"):
        CourtroomEvaluationService._parse_scores(
            json.dumps(response),
            ["The recorded delivery chronology supports the claimant's contract submission."],
        )


def test_evaluator_cannot_add_model_written_quotation_to_feedback():
    response = json.loads(valid_response())
    item = response["scores"][0]
    item["explanation"] = "The student's statement, 'The agreed date was May 15,' is clear."
    with pytest.raises(EvaluationError, match="model-written quotation"):
        CourtroomEvaluationService._parse_scores(
            json.dumps(response),
            ["The recorded delivery chronology supports the claimant's contract submission."],
        )


def test_explanation_that_student_lacks_a_concession_is_not_misread_as_claiming_one():
    response = json.loads(valid_response())
    item = next(x for x in response["scores"] if x["criterion_code"] == "knowing_when_not_to_fight")
    item["score"] = 40
    item["explanation"] = "Acknowledges separate assessment for delivery and damage, but lacks specific concession points."

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(response),
        ["The recorded delivery chronology supports the claimant's contract submission."],
    )

    assert len(scores) == 8
    assert next(x for x in scores if x["criterion_code"] == "knowing_when_not_to_fight")["score"] == 40


def test_insufficient_evidence_has_no_score_or_transcript_quote():
    response = json.loads(valid_response())
    item = next(x for x in response["scores"] if x["criterion_code"] == "knowing_when_not_to_fight")
    item["score"] = None
    item["evidence_id"] = None
    item["decision"] = "insufficient_evidence"
    item["explanation"] = "The available evidence is insufficient to assess strategic narrowing."
    item["feedback"] = "In a longer hearing, identify a weak point and explain whether to narrow it."

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(response),
        ["The recorded delivery chronology supports the claimant's contract submission."],
    )

    knowing = next(x for x in scores if x["criterion_code"] == "knowing_when_not_to_fight")
    assert knowing["score"] is None
    assert knowing["assessment_status"] == "insufficient_evidence"
    assert "Assessment: insufficient evidence." in knowing["explanation"]
    assert "Transcript evidence:" not in knowing["explanation"]


def test_backend_derives_unscored_status_from_decision_and_discards_stray_score_and_evidence():
    response = json.loads(valid_response())
    commercial = next(item for item in response["scores"] if item["criterion_code"] == "commercial_acumen")
    commercial.update(
        {
            "decision": "not_observed",
            "score": 100,
            "evidence_id": "T01-S01",
            "explanation": "The hearing ended before commercial consequences were discussed; there was no reasonable opportunity.",
        }
    )

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(response),
        ["Your Honour, the delivery arrived late."],
    )

    result = next(item for item in scores if item["criterion_code"] == "commercial_acumen")
    assert result["assessment_status"] == "not_observed"
    assert result["score"] is None
    assert result["evidence_quote"] is None


def test_backend_rejects_a_separate_model_generated_assessment_status():
    response = json.loads(valid_response())
    response["scores"][0]["assessment_status"] = "assessed"

    with pytest.raises(EvaluationError, match="legacy assessment_status.*one decision field"):
        CourtroomEvaluationService._parse_scores(json.dumps(response))


def test_observed_early_transcript_repairs_missed_strategic_narrowing_without_demanding_concession():
    submissions = [
        (
        "Your Honour, the agreed chronology shows delivery took place on June 2, eighteen days after the May 15 deadline. "
        "The receiving report records moisture damage to outer cartons and identifies 1,200 sensors that failed quality testing upon arrival. "
        "I rely on those recorded facts, while reserving the precise cause of the moisture ingress for proof."
        ),
        (
        "Your Honour, the recorded condition on arrival supports the claim that the goods were impaired when received. "
        "I accept that the transcript does not itself establish when moisture entered the shipment or who caused it. "
        "I ask the Court to assess the agreed delay, the documented arrival condition, and causation as distinct questions."
        ),
    ]
    catalog = _build_student_evidence_catalog(submissions)
    response = json.loads(valid_response())
    knowing = next(x for x in response["scores"] if x["criterion_code"] == "knowing_when_not_to_fight")
    knowing.update(
        {
            "score": 55,
            "evidence_id": "T01-S01",
            "decision": "assess",
            "explanation": (
                "The student did not make a concession regarding the cause of moisture ingress, which is required for a score above 89. "
                "The transcript shows the cause is unresolved."
            ),
            "feedback": "Consider making a concession regarding the cause of moisture ingress.",
        }
    )

    valid, invalid, errors = CourtroomEvaluationService._collect_valid_scores(
        json.dumps(response), submissions, catalog
    )

    assert len(valid) == 7
    assert invalid == ["knowing_when_not_to_fight"]
    assert "mandatory concession" in errors[0]
    assert "formal concession is not required" in _targeted_evaluation_repair(EvaluationError(errors[0]))


def test_evidentiary_acknowledgment_and_separating_issues_support_strategic_judgment():
    submission = (
        "I accept that the transcript does not itself establish when moisture entered the shipment or who caused it. "
        "I ask the Court to assess the agreed delay, the documented arrival condition, and causation as distinct questions."
    )
    catalog = _build_student_evidence_catalog([submission])
    response = json.loads(valid_response())
    knowing = next(x for x in response["scores"] if x["criterion_code"] == "knowing_when_not_to_fight")
    knowing.update(
        {
            "score": 76,
            "evidence_id": "T01-S02",
            "decision": "assess",
            "explanation": "Acknowledges the limit on causation proof and separates the delay from the arrival condition.",
            "feedback": "Continue keeping the distinct issues clear.",
        }
    )

    scores = CourtroomEvaluationService._parse_scores(json.dumps(response), [submission], catalog)

    knowing_score = next(x for x in scores if x["criterion_code"] == "knowing_when_not_to_fight")
    assert knowing_score["score"] == 76
    assert 'Transcript evidence: "I ask the Court to assess the agreed delay, the documented arrival condition, and causation as distinct questions."' in knowing_score["explanation"]


def test_nonverbatim_or_other_speaker_evidence_is_rejected_and_repaired():
    unsupported = json.loads(valid_response())
    unsupported["scores"][0]["evidence_id"] = "T99-S99"
    client = SequenceClient(
        [
            json.dumps(unsupported),
            valid_single_response(
                "anticipating_counter_moves",
                evidence="The recorded delivery chronology supports the claimant's contract submission.",
            ),
        ]
    )

    scores = asyncio.run(
        CourtroomEvaluationService(client, StubContextService()).evaluate(1, object(), object())
    )

    assert len(scores) == 8
    assert len(client.calls) == 3
    assert "not in the saved Student Advocate evidence bank" in client.calls[1][-1].content


def test_transcript_quote_longer_than_280_characters_is_accepted_when_verbatim():
    evidence = "The Student Advocate explains that the recorded delivery chronology, the agreed contract deadline, and the failed quality testing support the claimant's position, while recognizing that the transcript does not establish when moisture entered the shipment and asking the Court to assess causation separately from the delay."
    payload = {
        "scores": [
            {
                "criterion_code": code,
                "score": 60,
                "evidence_id": "T01-S01",
                "decision": "assess",
                "explanation": "The Advocate distinguishes the established delay from the unresolved cause of moisture ingress.",
                "feedback": "Continue separating proven facts from unresolved causation.",
            }
            for code in CRITERION_WEIGHTS
        ]
    }

    scores = CourtroomEvaluationService._parse_scores(json.dumps(payload), [evidence])

    assert len(evidence) > 280
    assert len(scores) == 8
    assert all(f'Transcript evidence: "{evidence}"' in score["explanation"] for score in scores)


def test_negative_observation_about_not_conceding_does_not_trigger_false_positive():
    response = json.loads(valid_response())
    for item in response["scores"]:
        item["explanation"] = (
            "The student does not use judgment to concede points in this recorded submission."
        )

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(response),
        ["The recorded delivery chronology supports the claimant's contract submission."],
    )

    assert len(scores) == 8


def test_acknowledging_need_for_proof_is_not_misclassified_as_conceding_a_case_point():
    response = json.loads(valid_response())
    response["scores"][0]["explanation"] = (
        "The student is conceding the need for additional evidence to prove causation; "
        "this describes the burden of proof and does not say the student gave up a case point."
    )
    response["scores"][1]["explanation"] = (
        "The student recognizes which points to contest and which to concede as a general advocacy skill."
    )

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(response),
        ["The recorded delivery chronology supports the claimant's contract submission."],
    )

    assert len(scores) == 8


def test_generic_rubric_reference_to_knowing_when_to_concede_is_not_a_factual_concession():
    response = json.loads(valid_response())
    response["scores"][1]["explanation"] = (
        "The student demonstrates an understanding of when to concede and when to press claims."
    )
    response["scores"][1]["evidence_id"] = "T01-S01"
    for item in response["scores"]:
        item["evidence_id"] = "T01-S01"

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(response),
        ["The delivery date and the arrival condition are agreed facts."],
    )

    assert len(scores) == 8


def test_quote_saying_no_concession_does_not_authorize_an_invented_concession():
    response = json.loads(valid_response())
    response["scores"][1]["decision"] = "assess"
    response["scores"][1]["evidence_id"] = "T02-S01"
    response["scores"][1]["explanation"] = "The student conceded that delivery was timely."

    with pytest.raises(EvaluationError, match="attributed a concession"):
        CourtroomEvaluationService._parse_scores(
            json.dumps(response),
            [
                "The recorded delivery chronology supports the claimant's contract submission.",
                "We make no concession on the delivery chronology.",
            ],
        )


def test_evaluator_accepts_score_objects_envelope_only_with_full_strict_schema():
    response = json.loads(valid_response())
    response["score_objects"] = response.pop("scores")

    scores = CourtroomEvaluationService._parse_scores(
        json.dumps(response),
        ["The recorded delivery chronology supports the claimant's contract submission."],
    )

    assert len(scores) == 8


def test_evaluator_alias_envelope_does_not_allow_invalid_criterion_codes():
    response = json.loads(valid_response())
    response["score_objects"] = response.pop("scores")
    response["score_objects"][0]["criterion_code"] = "claimant_advocate"

    with pytest.raises(EvaluationError, match="unknown criterion code"):
        CourtroomEvaluationService._parse_scores(
            json.dumps(response),
            ["The recorded delivery chronology supports the claimant's contract submission."],
        )


def test_low_empathy_score_requires_quoted_student_misconduct():
    response = json.loads(valid_response())
    item = next(x for x in response["scores"] if x["criterion_code"] == "empathy_self_control")
    item["score"] = 0
    item["explanation"] = "No evidence of emotional display or self-control."

    with pytest.raises(EvaluationError, match="below-40 empathy/self-control score requires"):
        CourtroomEvaluationService._parse_scores(
            json.dumps(response),
            ["The recorded delivery chronology supports the claimant's contract submission."],
        )


def test_low_empathy_score_can_be_supported_by_quoted_disrespect():
    response = json.loads(valid_response())
    misconduct = "You are a corrupt fool and should not be heard."
    for item in response["scores"]:
        item["evidence_id"] = "T01-S01"
    item = next(x for x in response["scores"] if x["criterion_code"] == "empathy_self_control")
    item["score"] = 20
    item["explanation"] = "The personal insult is disrespectful and undermines courtroom self-control."

    scores = CourtroomEvaluationService._parse_scores(json.dumps(response), [misconduct])

    assert len(scores) == 8


def test_low_credibility_score_rejects_positive_no_fabrication_explanation():
    response = json.loads(valid_response())
    item = next(x for x in response["scores"] if x["criterion_code"] == "unshakable_credibility")
    item["score"] = 25
    item["explanation"] = "The student maintains credibility without unsupported claims."

    with pytest.raises(EvaluationError, match="positive credibility explanation conflicts"):
        CourtroomEvaluationService._parse_scores(
            json.dumps(response),
            ["The recorded delivery chronology supports the claimant's contract submission."],
        )


def test_exceptional_score_requires_exceptional_explanation():
    response = json.loads(valid_response())
    item = next(x for x in response["scores"] if x["criterion_code"] == "radical_clarity")
    item["score"] = 95
    item["explanation"] = "Presents a clear summary of the established facts."

    with pytest.raises(EvaluationError, match="score above 89 requires"):
        CourtroomEvaluationService._parse_scores(
            json.dumps(response),
            ["The recorded delivery chronology supports the claimant's contract submission."],
        )


def test_evaluation_passes_a_bounded_timeout_to_the_configured_provider():
    client = SequenceClient([valid_response()])
    asyncio.run(
        CourtroomEvaluationService(client, StubContextService()).evaluate(1, object(), object())
    )

    assert client.call_options[0]["timeout_seconds"] == 120.0
    assert client.call_options[0]["max_tokens"] == 1800


def test_evaluation_uses_schema_constrained_json_for_initial_and_repair_requests():
    client = JsonModeSequenceClient(['{"scores": []}', valid_response()])
    service = CourtroomEvaluationService(client, StubContextService())

    scores = asyncio.run(service.evaluate(1, object(), object()))

    assert len(scores) == 8
    assert client.json_mode_calls == 3
    assert client.response_schemas[0]["properties"]["scores"]["minItems"] == 4
    assert client.response_schemas[0]["properties"]["scores"]["maxItems"] == 4
    item_schema = client.response_schemas[0]["properties"]["scores"]["items"]
    assert "oneOf" not in item_schema
    assert item_schema["properties"]["decision"]["enum"] == [
        "assess", "insufficient_evidence", "not_observed"
    ]
    assert item_schema["properties"]["criterion_code"]["enum"] == [
        "radical_clarity",
        "anticipating_counter_moves",
        "knowing_when_not_to_fight",
        "empathy_self_control",
    ]
    assert item_schema["properties"]["score"]["type"] == ["number", "null"]
    assert item_schema["properties"]["evidence_id"] == {
        "type": ["string", "null"],
        "enum": ["T01-S01", None],
    }
    assert client.response_schemas[1]["properties"]["scores"]["maxItems"] == 4
    assert "exactly 4 objects" in client.calls[0][1].content
    assert "criterion_code values" in client.calls[0][1].content
    assert '"score":0' not in client.calls[0][1].content
    assert "Do not use zero as a default" in client.calls[0][0].content


def test_single_criterion_repair_schema_preserves_unscored_null_evidence():
    schema = _build_evaluation_response_schema(
        ["empathy_self_control"],
        ["T01-S01", "T01-S02"],
        single_object=True,
        evidence_ids_by_criterion={"empathy_self_control": ["T01-S01"]},
    )

    assert "oneOf" not in schema
    assert schema["properties"]["decision"]["enum"] == [
        "assess", "insufficient_evidence", "not_observed"
    ]
    assert schema["properties"]["score"]["type"] == ["number", "null"]
    assert schema["properties"]["evidence_id"]["enum"] == ["T01-S01", None]


def test_evaluator_prompt_calibrates_rubric_and_flags_fabrication_without_rewarding_formality():
    client = SequenceClient([valid_response()])
    service = CourtroomEvaluationService(client, StubContextService())

    asyncio.run(service.evaluate(1, object(), object()))

    system_prompt, user_prompt = client.calls[0][0].content, client.calls[0][1].content
    assert "70-79 strong only when the criterion behavior is explicit and supported" in system_prompt
    assert "a polite salutation by itself is not evidence of respectful conduct" in system_prompt
    assert "Presentation is not admission" in user_prompt
    assert "Inventing a contract term, damages amount, causal fact, or legal authority" in user_prompt
    assert "Acknowledging that causation or amount must be proven is not itself a concession" in user_prompt
    assert "Each ID identifies an exact sentence" in system_prompt
    assert "Keep explanations to 25 words" in user_prompt
    assert "Match the score to the explanation" in system_prompt
    assert "claimant_advocate as a criterion_code" in user_prompt


def test_evaluation_preserves_partial_results_when_all_bounded_repairs_are_invalid():
    client = SequenceClient(['{"scores": []}', '{"scores": []}', '{"scores": []}', '{"scores": []}'])
    service = CourtroomEvaluationService(client, StubContextService())

    scores = asyncio.run(service.evaluate(1, object(), object()))

    assert len(scores) == 8
    assert all(item["assessment_status"] == "not_assessed" for item in scores)
    assert all(item["score"] is None and item["evidence_quote"] is None for item in scores)
    assert len(client.calls) == 4


def test_valid_group_is_preserved_when_the_other_group_remains_unavailable():
    client = SequenceClient([valid_response(), "invalid JSON", "still invalid"])

    scores = asyncio.run(
        CourtroomEvaluationService(client, StubContextService()).evaluate(1, object(), object())
    )

    by_code = {item["criterion_code"]: item for item in scores}
    assert all(
        by_code[code]["assessment_status"] == "assessed"
        for code in EVALUATION_GROUPS[0][1]
    )
    assert all(
        by_code[code]["assessment_status"] == "not_assessed"
        and by_code[code]["score"] is None
        and by_code[code]["evidence_quote"] is None
        for code in EVALUATION_GROUPS[1][1]
    )
    assert len(client.calls) == 3


def test_retry_reassesses_only_not_assessed_criteria_and_preserves_valid_scores():
    preserved = {
        code: {
            "criterion_code": code,
            "score": 67,
            "assessment_status": "assessed",
            "explanation": "Previously validated result.",
            "feedback": "Previously saved feedback.",
            "evidence_quote": "The delivery was late.",
        }
        for code in EVALUATION_GROUPS[0][1]
    }
    preserved["radical_clarity"]["assessment_status"] = "not_assessed"
    preserved["radical_clarity"]["score"] = None
    preserved["radical_clarity"]["evidence_quote"] = None
    client = SequenceClient([valid_response()])

    scores = asyncio.run(
        CourtroomEvaluationService(client, StubContextService()).evaluate(
            1,
            object(),
            object(),
            existing_assessments=list(preserved.values()),
        )
    )

    assert len(client.calls) == 2
    assert "radical_clarity" in client.calls[0][1].content
    assert "anticipating_counter_moves" not in client.calls[0][1].content
    by_code = {item["criterion_code"]: item for item in scores}
    assert by_code["radical_clarity"]["score"] == 60
    for code in EVALUATION_GROUPS[0][1][1:]:
        assert by_code[code]["score"] == 67
        assert by_code[code]["evidence_quote"] == "The delivery was late."


def test_evaluation_schema_error_reports_missing_scores_field_without_exposing_transcript():
    with pytest.raises(EvaluationError, match="no scores array.*top-level: result"):
        CourtroomEvaluationService._parse_scores('{"result": []}')


def test_evaluation_schema_error_reports_received_score_count():
    with pytest.raises(EvaluationError, match="returned 1 score entries; expected exactly eight"):
        CourtroomEvaluationService._parse_scores('{"scores": [{}]}')
