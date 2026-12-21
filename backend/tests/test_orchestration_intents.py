from app.core.orchestration.intents import (
    detect_procedural_intent,
    extract_requested_witness_name,
    is_direct_witness_question,
    resolve_witness_reference,
)

WITNESSES = [
    {"id": "wit-elena", "name": "Elena Rostova"},
    {"id": "wit-marcus", "name": "Marcus Bell"},
]


def test_explicit_witness_requests_are_recognized_without_misclassifying_argument():
    for request in (
        "I call Elena Rostova.",
        "I call Elana.",
        "I would like to invite Elena Rostova to testify.",
        "May I call my witness, Your Honour?",
        "I request permission to examine Elena Rostova.",
        "I would like Elena Rostova to testify.",
        "I invite my withness, Your Honour.",
    ):
        intent = detect_procedural_intent(request, [w["name"] for w in WITNESSES])
        assert intent is not None
        assert intent.kind == "call_witness"

    assert detect_procedural_intent("The delivery delay breached the contract.", [w["name"] for w in WITNESSES]) is None
    mixed = detect_procedural_intent(
        "The delivery delay breached the contract, and I would like Elena Rostova to testify.",
        [w["name"] for w in WITNESSES],
    )
    assert mixed is not None and mixed.has_substantive_argument


def test_client_representative_testimony_requests_are_distinct_from_client_consultation():
    for request in (
        "Your Honour, I would like to call my client.",
        "I request permission to examine my client.",
        "May I call the representative of Nova Systems?",
        "I would like my client to testify.",
    ):
        intent = detect_procedural_intent(request)
        assert intent is not None and intent.kind == "call_client_representative", request


def test_requested_witness_names_match_dossier_and_tolerate_clear_asr_variation():
    names = [w["name"] for w in WITNESSES]
    assert extract_requested_witness_name("I call Elena Rostova", names) == "Elena Rostova"
    assert resolve_witness_reference("Elana", WITNESSES)["id"] == "wit-elena"
    assert resolve_witness_reference("unknown expert", WITNESSES) is None
    assert detect_procedural_intent("I call Dr. Sayers.", names).kind == "call_witness"
    assert extract_requested_witness_name("I call Dr. Sayers.", names) == "Dr. Sayers"


def test_witness_questions_are_distinguished_from_non_questionary_stage_text():
    assert is_direct_witness_question("What did you observe on delivery day?")
    assert is_direct_witness_question("Please explain when the notice arrived.")
    assert not is_direct_witness_question("I would like to call Elena Rostova.")
    assert not is_direct_witness_question("The delivery was late.")


def test_remaining_explicit_procedural_requests_are_classified_and_arguments_are_not():
    cases = {
        "I request permission to cross-examine the opposing witness.": "cross_examination",
        "Please tender Exhibit 1.": "present_exhibit",
        "I object because the question is leading.": "objection",
        "Could the Court clarify the filing deadline?": "clarification",
        "May we proceed to the next stage?": "advance_proceedings",
        "I offer my closing submissions.": "closing_submissions",
        "I request judgment for the Claimant.": "request_judgment",
    }
    for utterance, expected in cases.items():
        intent = detect_procedural_intent(utterance, [w["name"] for w in WITNESSES])
        assert intent is not None and intent.kind == expected, utterance
    assert detect_procedural_intent("The shipment arrived 18 days late and breached the agreement.") is None
