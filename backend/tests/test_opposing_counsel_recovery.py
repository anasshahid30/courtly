from sqlalchemy import create_engine, text

from app.core.opposing_counsel.prompts import opposing_counsel_response_violations
from app.core.opposing_counsel.recovery import build_deterministic_opposing_recovery
from app.db import ensure_turn_generation_source

FACTS = [
    "The contract required delivery of 5,000 optical sensors by May 15, 2025.",
    "Solis Logistics delivered the consignment on June 2, 2025, eighteen days past the agreed deadline.",
    "Upon arrival, 1,200 optical sensors had moisture ingress and failed quality assurance testing.",
]

DOCUMENTS = [
    {
        "id": "doc-1",
        "title": "Master Freight Agreement",
        "description": "The full contract text and any additional terms are not supplied.",
        "status": "UNPRESENTED",
    },
    {
        "id": "doc-2",
        "title": "Bill of Lading and Delivery Confirmation",
        "description": "Receiving report documenting moisture damage to outer cartons.",
        "status": "PRESENTED; ADMISSION NOT RECORDED",
    },
]


def _validated(text_value: str, submission: str, docs=DOCUMENTS) -> list[str]:
    return opposing_counsel_response_violations(
        text_value,
        submission,
        FACTS,
        previous_submissions=[submission],
        case_slug="contract_breach_demo",
        stage_index=0,
        unpresented_document_titles=[
            item["title"] for item in docs if item["status"] == "UNPRESENTED"
        ],
        case_document_titles=[item["title"] for item in docs],
        presented_document_records=docs,
    )


def test_counsel_witness_commitments_are_limited_to_opponent_party_dossier_witnesses():
    args = {
        "spoken_text": "I will call my expert to address the nature and cause of the logistical delays.",
        "user_prompt": "The delay caused our loss.",
        "established_facts": FACTS,
        "allowed_witness_names": ["Marcus Vance"],
        "allowed_expert_names": [],
        "dossier_witness_names": ["Elena Rostova", "Marcus Vance"],
    }
    unsupported_expert = opposing_counsel_response_violations(**args)
    assert any("expert who is not listed" in issue for issue in unsupported_expert)

    wrong_party = opposing_counsel_response_violations(
        "I will call Elena Rostova to testify about the shipment.",
        "The shipment arrived late.",
        FACTS,
        allowed_witness_names=["Marcus Vance"],
        dossier_witness_names=["Elena Rostova", "Marcus Vance"],
    )
    assert any("not authorized for the represented party" in issue for issue in wrong_party)

    supported_witness = opposing_counsel_response_violations(
        "I will call Marcus Vance to testify about his delivery role.",
        "The shipment arrived late.",
        FACTS,
        allowed_witness_names=["Marcus Vance"],
        dossier_witness_names=["Elena Rostova", "Marcus Vance"],
    )
    assert not any("witness" in issue or "expert" in issue for issue in supported_witness)


def test_recovery_for_saved_noisy_submission_is_grounded_and_validator_safe():
    submission = (
        "Thank you, your Honour. I would like to say that my defendant, Nova Systems, is the victim here, "
        "and as everybody knows here that the delivery was 18 days late, and 1200 sensors did not pass "
        "the quality testing and the damages. So I would like to ask for compensation."
    )
    result = build_deterministic_opposing_recovery(
        latest_submission=submission,
        stage_index=0,
        opposing_party="Solis Logistics Corp",
        agreed_facts=FACTS,
        document_records=DOCUMENTS,
    )

    assert result.generation_source == "deterministic_recovery"
    assert "identify the contractual obligation" in result.spoken_text
    assert "product condition" in result.spoken_text
    assert "support any claimed loss with evidence" in result.spoken_text
    assert "Solis Logistics Corp" in result.spoken_text
    assert _validated(result.spoken_text, submission) == []


def test_recovery_corrects_inaccurate_duration_without_adding_an_excuse():
    submission = "The delivery was 80 days late and the Court should compensate Nova Systems."
    result = build_deterministic_opposing_recovery(
        latest_submission=submission,
        stage_index=1,
        opposing_party="Solis Logistics Corp",
        agreed_facts=FACTS,
        document_records=DOCUMENTS,
    )

    assert "18-day delivery delay" in result.spoken_text
    assert "not 80 days" in result.spoken_text
    assert "weather" not in result.spoken_text.casefold()
    assert _validated(result.spoken_text, submission) == []


def test_recovery_addresses_material_breach_point_without_inventing_contract_terms():
    submission = "Claimant asserts that the 18-day delay was an uncured material breach."
    result = build_deterministic_opposing_recovery(
        latest_submission=submission,
        stage_index=0,
        opposing_party="Solis Logistics Corp",
        agreed_facts=FACTS,
        document_records=DOCUMENTS,
    )

    assert "materiality" in result.spoken_text
    assert "legal effect remains for the Court" in result.spoken_text
    assert "grace period" not in result.spoken_text.casefold()
    assert _validated(result.spoken_text, submission) == []


def test_recovery_resolves_document_alias_but_does_not_invent_its_contents():
    submission = "Please consider Exhibit 1 and the Bill of Leading."
    result = build_deterministic_opposing_recovery(
        latest_submission=submission,
        stage_index=0,
        opposing_party="Solis Logistics Corp",
        agreed_facts=FACTS,
        document_records=DOCUMENTS,
    )

    assert "Master Freight Agreement" in result.spoken_text
    assert "not recorded as presented" in result.spoken_text
    assert "not admitted" not in result.spoken_text.casefold()
    assert "does not establish what the document says" not in result.spoken_text.casefold()
    assert _validated(result.spoken_text, submission) == []


def test_recovery_for_unknown_exhibit_asks_for_identification_and_is_stage_aware():
    submission = "I refer to Exhibit 99."
    result = build_deterministic_opposing_recovery(
        latest_submission=submission,
        stage_index=3,
        opposing_party="North Quay Port Consortium",
        agreed_facts=[],
        document_records=[],
    )

    assert "cross-examination" in result.spoken_text
    assert "North Quay Port Consortium" in result.spoken_text
    assert "identified and, if relied upon, properly tendered" in result.spoken_text
    assert "Nova Systems" not in result.spoken_text


def test_unlisted_quality_report_recovery_is_explicit_and_preserves_agreed_test_result():
    submission = "The quality inspection report proves the sensors were defective before shipment."
    result = build_deterministic_opposing_recovery(
        latest_submission=submission,
        stage_index=0,
        opposing_party="Solis Logistics Corp",
        agreed_facts=FACTS,
        document_records=DOCUMENTS,
    )

    assert result.recovery_reason == "quality_inspection_report_not_in_dossier"
    assert "not listed in the case dossier" in result.spoken_text
    assert "identified and tendered" in result.spoken_text
    assert "failed quality testing on arrival" in result.spoken_text
    assert _validated(result.spoken_text, submission) == []


def test_validator_rejects_wrong_late_duration_and_timely_delivery_rephrasing():
    facts = ["The shipment arrived on 8 March 2026, seven days after the stated deadline."]
    wrong_duration = opposing_counsel_response_violations(
        "The shipment arrived eighty days late, so the delay should be assessed.",
        None,
        facts,
        case_slug="level2_caldera_medical_supply",
        stage_index=0,
    )
    timely_rewording = opposing_counsel_response_violations(
        "The established case facts show that the delivery arrived within the stipulated timeframe.",
        None,
        facts,
        case_slug="level2_caldera_medical_supply",
        stage_index=0,
    )
    accurate_correction = opposing_counsel_response_violations(
        "The delay was not eighty days; the agreed record states seven days after the deadline.",
        None,
        facts,
        case_slug="level2_caldera_medical_supply",
        stage_index=0,
    )

    assert any("established 7-day delivery delay" in item for item in wrong_duration)
    assert any("established late-delivery fact" in item for item in timely_rewording)
    assert accurate_correction == []


def test_validator_rejects_unpresented_alias_and_false_presentation_claim():
    records = [
        {
            "id": "doc-1",
            "title": "Purchase Order and Product Specification",
            "description": "Signed order summary states the delivery deadline.",
            "status": "UNPRESENTED",
        },
        {
            "id": "doc-2",
            "title": "Post-Recalibration Retest Summary",
            "description": "Summary of retesting after recalibration.",
            "status": "UNPRESENTED",
        },
    ]
    fabricated_document_reliance = opposing_counsel_response_violations(
        "The signed order summary clearly states the deadline, and these are the only documents presented.",
        None,
        ["The shipment arrived seven days after the deadline."],
        unpresented_document_titles=[item["title"] for item in records],
        case_document_titles=[item["title"] for item in records],
        presented_document_records=records,
    )
    accurate_status = opposing_counsel_response_violations(
        "The order summary is not presented, and no case document has been tendered in this hearing.",
        None,
        ["The shipment arrived seven days after the deadline."],
        unpresented_document_titles=[item["title"] for item in records],
        case_document_titles=[item["title"] for item in records],
        presented_document_records=records,
    )

    assert any("relies on unpresented document" in item for item in fabricated_document_reliance)
    assert any("no session presentation is recorded" in item for item in fabricated_document_reliance)
    assert accurate_status == []


def test_validator_catches_later_retest_alias_when_counsel_relies_on_its_contents():
    records = [
        {
            "id": "doc-4",
            "title": "Post-Recalibration Retest Summary",
            "description": "A later summary reports units within tolerance after adjustment.",
            "status": "UNPRESENTED",
        }
    ]
    response = (
        "The intake result remains disputed. The later retest, which showed the units within tolerance after adjustment, "
        "supports a proportionate response."
    )
    issues = opposing_counsel_response_violations(
        response,
        "The intake calibration result remains disputed.",
        ["The shipment arrived seven days after the stated deadline."],
        unpresented_document_titles=[records[0]["title"]],
        case_document_titles=[records[0]["title"]],
        presented_document_records=records,
    )

    assert any("Post-Recalibration Retest Summary" in issue for issue in issues)


def test_validator_rejects_false_attribution_of_dossier_items_to_student():
    records = [
        {
            "id": "doc-2",
            "title": "Receiving and Calibration Log",
            "description": "An intake log recorded eighteen units outside tolerance.",
            "status": "UNPRESENTED",
        },
        {
            "id": "doc-4",
            "title": "Post-Recalibration Retest Summary",
            "description": "A later summary reports units within tolerance after adjustment.",
            "status": "UNPRESENTED",
        },
    ]
    student_text = "The shipment arrived seven days after the deadline and the intake calibration result remains disputed."
    response = (
        "The latest submission by the student advocate repeats the recorded descriptions of the Receiving and Calibration Log "
        "and Post-Recalibration Retest Summary, which are unpresented and cannot yet be considered as evidence."
    )
    issues = opposing_counsel_response_violations(
        response,
        student_text,
        ["The shipment arrived seven days after the stated deadline."],
        unpresented_document_titles=[item["title"] for item in records],
        case_document_titles=[item["title"] for item in records],
        presented_document_records=records,
    )

    assert any("misattributes a reference to unpresented document" in issue for issue in issues)


def test_turn_source_migration_is_additive_and_idempotent():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE turns (id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, "
                "sequence_no INTEGER NOT NULL, speaker_type VARCHAR(50) NOT NULL, "
                "stage_index INTEGER NOT NULL, text TEXT NOT NULL)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO turns (id, session_id, sequence_no, speaker_type, stage_index, text) "
                "VALUES (260, 66, 1, 'learner', 0, 'original saved submission')"
            )
        )

    ensure_turn_generation_source(engine)
    ensure_turn_generation_source(engine)

    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT id, text, generation_source FROM turns WHERE id = 260")
        ).one()
    assert row == (260, "original saved submission", "legacy")
    engine.dispose()
