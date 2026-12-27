import asyncio
import json
import uuid

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.llm import LLMResponse, MockLLMClient
from app.core.llm.exceptions import LLMAPIError, LLMTimeoutError
from app.core.opposing_counsel import (
    OpposingCounselService,
    build_opposing_counsel_prompt,
    build_opposing_counsel_system_prompt,
)
from app.core.opposing_counsel.prompts import (
    build_document_grounding_contract,
    build_early_stage_opposing_counsel_prompt,
    opposing_counsel_response_violations,
    parse_opposing_counsel_llm_response,
    resolve_referenced_documents,
)
from app.core.rag.config import rag_settings
from app.core.rate_limit import clear_all_rate_limits
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.trial import (
    SPEAKER_LEARNER,
    SPEAKER_OPPOSING_COUNSEL,
)
from app.db import SessionLocal
from app.main import app
from app.models import PresentedEvidence, Session, Turn, User
from app.seed import seed

client = TestClient(app)


class SequenceLLMClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.call_count = 0
        self.call_history = []

    async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
        self.call_count += 1
        self.call_history.append(messages)
        return LLMResponse(text=self.responses.pop(0), model="sequence-test")


def test_opposing_counsel_guard_flags_submission_echo_and_late_notice_claim():
    student_submission = (
        "The agreement set delivery for May 15, 2025, and the claimant gave notice "
        "within forty-eight hours after the June 2 delivery."
    )
    facts = ["Nova Systems notified Solis Logistics within forty-eight hours of delivery."]

    echo = opposing_counsel_response_violations(
        f'{student_submission} The defense disputes causation.', student_submission, facts
    )
    contradiction = opposing_counsel_response_violations(
        "The claimant gave untimely notice more than a week after delivery.",
        None,
        facts,
    )

    assert any("repeats" in issue for issue in echo)
    assert any("forty-eight-hour" in issue for issue in contradiction)


def test_opposing_counsel_guard_allows_independent_argument_consistent_with_notice_fact():
    facts = ["Nova Systems notified Solis Logistics within forty-eight hours of delivery."]
    response = opposing_counsel_response_violations(
        "The notice was prompt. The defense disputes whether the record proves that moisture ingress occurred during transit.",
        "The claimant says the carrier caused the moisture damage.",
        facts,
    )
    assert response == []


def test_opposing_counsel_guard_rejects_echo_of_an_earlier_learner_submission():
    earlier_submission = (
        "Your Honor, the agreement required delivery by May 15, 2025, in humidity-sealed containers. "
        "The shipment arrived on June 2 with 1,200 sensors damaged, and the claimant gave notice within "
        "forty-eight hours. The Court should assess the contract and admitted delivery record."
    )
    current_submission = "The claimant asks the Court to assess proven loss without assuming other facts."
    response = opposing_counsel_response_violations(
        f"{earlier_submission} The defense disputes the legal consequence.",
        current_submission,
        ["The claimant notified the carrier within forty-eight hours of delivery."],
        previous_submissions=[earlier_submission],
    )
    assert any("repeats" in issue for issue in response)


def test_opposing_counsel_guard_rejects_near_verbatim_opening_with_party_name_changed():
    student_submission = (
        "Your Honour, I appear for Nova Systems. I ask the Court to consider the agreed delivery "
        "deadline and actual delivery date, while treating the cause of moisture damage and the amount "
        "of any consequential loss as disputed unless supported by the record."
    )
    echoed_opening = (
        "Your Honour, I appear for Solis Logistics Corp. I ask the Court to consider the agreed delivery "
        "deadline and actual delivery date, while treating the cause of moisture damage and the amount "
        "of any consequential loss as disputed unless supported by the record."
    )
    response = opposing_counsel_response_violations(
        echoed_opening + " The defense disputes the claimant's theory.",
        None,
        [],
        previous_submissions=[student_submission],
    )
    assert any("repeats" in issue for issue in response)


def test_opposing_counsel_guard_rejects_near_copy_of_medium_length_submission():
    student_submission = (
        "I will rely only on evidence admitted by the Court and address any objections as they arise."
    )
    response_text = (
        "The Defendant is ready to proceed. I will rely only on the evidence admitted by the Court "
        "and address any objections as they arise."
    )
    response = opposing_counsel_response_violations(
        response_text,
        None,
        [],
        previous_submissions=[student_submission],
    )
    assert any("repeats" in issue for issue in response)


def test_opposing_counsel_prompt_places_independent_advocacy_after_student_submission():
    messages = build_opposing_counsel_prompt(
        context_str="ESTABLISHED CASE FACTS: Delivery occurred on June 2.",
        user_prompt="The delivery was late and caused loss.",
        stage_index=0,
    )

    assert messages[-1].content.rfind("RESPONSE REQUIREMENT") > messages[-1].content.rfind(
        "The delivery was late and caused loss."
    )
    assert "without copying or closely paraphrasing" in messages[-1].content


def test_opposing_counsel_prompt_handles_incomplete_recognized_submission_without_guessing():
    incomplete_submission = "I will present my case here I am please just to say that the"
    messages = build_opposing_counsel_prompt(
        context_str="ESTABLISHED CASE FACTS: Delivery was eighteen days late.",
        user_prompt=incomplete_submission,
        stage_index=0,
        case_slug="contract_breach_demo",
    )

    assert incomplete_submission in messages[-1].content
    assert "If the latest recognized or typed utterance is cut off, garbled" in messages[-1].content
    assert "ask Claimant's Counsel to complete or clarify" in messages[-1].content
    assert "do not infer its missing words" in messages[-1].content


def test_opposing_counsel_can_request_clarification_without_triggering_fact_guards():
    incomplete_submission = "I will present my case here I am please just to say that the"
    clarification = (
        "Your Honour, the latest submission appears incomplete. May Claimant's Counsel please "
        "complete or clarify the point so the Defendant can respond?"
    )
    violations = opposing_counsel_response_violations(
        clarification,
        incomplete_submission,
        ["Delivery occurred eighteen days after the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert violations == []


def test_opposing_counsel_prompt_does_not_duplicate_submission_already_in_transcript():
    submission = "The claimant asks the Court to consider the agreed delivery dates and the witness evidence."
    messages = build_opposing_counsel_prompt(
        context_str=f"RECENT TRANSCRIPT: Learner: {submission}",
        user_prompt=submission,
        stage_index=1,
        user_prompt_in_context=True,
    )
    assert messages[-1].content.count(submission) == 2
    assert "It also appears in the transcript above" in messages[-1].content
    assert "LATEST CLAIMANT COUNSEL UTTERANCE TO ADDRESS" in messages[-1].content


def test_stage_one_case_prompt_limits_counsel_to_supported_causation_argument():
    messages = build_opposing_counsel_prompt(
        context_str="ESTABLISHED CASE FACTS: The carrier delivered eighteen days late.",
        user_prompt="The dates are agreed; the Court should assess causation.",
        stage_index=1,
        case_slug="contract_breach_demo",
    )

    assert "LATEST CLAIMANT COUNSEL UTTERANCE TO ADDRESS" in messages[-1].content
    assert "late delivery amounted to a material breach" not in messages[-1].content
    assert "does not dispute that delivery was eighteen days late" not in messages[-1].content
    assert "No witness has testified at this point" in messages[-1].content
    assert "Formulate a fresh response" in messages[-1].content
    assert "Never say or imply delivery was on time" in messages[0].content


def test_preliminary_case_prompt_limits_counsel_to_supported_record_positions():
    messages = build_opposing_counsel_prompt(
        context_str="ESTABLISHED CASE FACTS: Delivery was eighteen days late.",
        user_prompt="The Claimant asks the Court to assess the agreed dates and record.",
        stage_index=0,
        case_slug="contract_breach_demo",
    )

    assert "PRELIMINARY STAGE FACT-SAFE RESPONSE LIMIT" not in messages[-1].content
    assert "LATEST CLAIMANT COUNSEL UTTERANCE TO ADDRESS" in messages[-1].content
    assert "No force-majeure clause text is provided" in messages[0].content
    assert "Do not assert that the Claimant failed to inspect or mitigate" in messages[-1].content


def test_stage_zero_prompt_handles_the_saved_noisy_speech_without_guessing_or_inventing_timing():
    submission = (
        "thank you your owner I would like to ask her the group that the dependent Council has that prove that "
        "that delivery was late and the damages were done before that delivery and not after that would prove "
        "that our party is at what is at fault we are"
    )
    messages = build_opposing_counsel_prompt(
        context_str=(
            "ESTABLISHED CASE FACTS: delivery was eighteen days late; 1,200 sensors had moisture ingress "
            "and failed quality testing on arrival."
        ),
        user_prompt=submission,
        stage_index=0,
        case_slug="contract_breach_demo",
    )

    assert submission in messages[-1].content
    assert "Address only a point that is clearly discernible" in messages[-1].content
    assert "ask the student to clarify" in messages[-1].content
    assert "Do not claim the damage happened before or after delivery" in messages[-1].content

    grounded_response = (
        "The agreed facts establish late delivery and moisture ingress with failed testing on arrival, but do not "
        "establish when the ingress occurred or that lateness caused it. The Claimant must prove that link."
    )
    assert opposing_counsel_response_violations(
        grounded_response,
        submission,
        [
            "Delivery occurred eighteen days after the agreed deadline.",
            "Moisture ingress affected 1,200 sensors, which failed quality testing on arrival.",
        ],
        previous_submissions=[submission],
        case_slug="contract_breach_demo",
        stage_index=0,
        unpresented_document_titles=[
            "Master Freight Agreement",
            "Bill of Lading and Delivery Confirmation",
            "Notice of Formal Claim",
        ],
    ) == []


def test_stage_zero_prompt_limits_reuse_of_earlier_counsel_argument():
    prior = (
        "The agreed facts establish late delivery and moisture ingress with failed quality testing on arrival, "
        "but do not establish causation. The burden remains on Claimant to prove that the lateness caused the ingress and damage."
    )
    messages = build_opposing_counsel_prompt(
        context_str="The case record is available.",
        user_prompt="The claimant asks the Court to address the requested relief.",
        stage_index=0,
        case_slug="contract_breach_demo",
        previous_counsel_responses=[prior],
    )
    assert "=== EARLIER DEFENSE ARGUMENTS ALREADY ON THE RECORD ===" in messages[-1].content
    assert prior in messages[-1].content
    assert "choose a different supported issue" in messages[-1].content
    assert "Use a different supported issue if Counsel has already made the same point" in messages[-1].content
    assert "permissible narrow position is that the agreed facts establish" not in messages[-1].content


def test_captured_real_stage_zero_counsel_repetition_is_rejected():
    # Captured from the isolated real-Ollama API run: both generations recycle
    # the same causation argument instead of answering the new materiality point.
    previous = (
        "Your Honour, the agreed facts establish late delivery and moisture ingress with failed quality testing "
        "upon arrival, but do not establish when the ingress occurred or that lateness caused it. The Claimant "
        "must prove that link."
    )
    current = (
        "The agreed facts establish late delivery and moisture ingress with failed quality testing upon arrival, "
        "but do not establish when the ingress occurred or that lateness caused it. The Claimant must prove both "
        "elements of their case."
    )
    violations = opposing_counsel_response_violations(
        current,
        user_prompt=(
            "The humidity-sealed packaging term was part of the agreement. The failed quality tests confirm the "
            "sensors were not usable on arrival, but the delivery record alone does not explain when moisture "
            "entered the shipment. The Court should assess breach and causation from those separate facts."
        ),
        established_facts=[
            "Delivery occurred eighteen days after the agreed deadline.",
            "1,200 sensors suffered moisture ingress and failed quality testing on arrival.",
        ],
        previous_submissions=[
            (
                "The humidity-sealed packaging term was part of the agreement. The failed quality tests confirm the "
                "sensors were not usable on arrival, but the delivery record alone does not explain when moisture "
                "entered the shipment. The Court should assess breach and causation from those separate facts."
            )
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
        previous_counsel_responses=[previous],
    )
    assert "repeats a prior Opposing Counsel response instead of advancing the stage argument" in violations


def test_stage_zero_prompt_selects_a_new_supported_issue_after_counsel_already_argued_causation():
    prior = (
        "The agreed facts establish late delivery and moisture ingress, but do not establish whether lateness "
        "caused the damage. The Claimant must prove that causal link."
    )
    messages = build_opposing_counsel_prompt(
        context_str="The case record is available.",
        user_prompt="The agreed deadline and humidity-sealed requirement should be considered.",
        stage_index=0,
        case_slug="contract_breach_demo",
        previous_counsel_responses=[prior],
    )
    assert "EARLIER DEFENSE ARGUMENTS ALREADY ON THE RECORD" in messages[-1].content
    assert "If the learner repeats a point already answered, choose a different supported issue" in messages[-1].content
    assert "any missing contract term at this stage" in messages[-1].content.casefold()


def test_stage_zero_prompt_preserves_total_quantity_and_avoids_fact_recital():
    messages = build_opposing_counsel_prompt(
        context_str="The agreement concerns 5,000 sensors. 1,200 were affected.",
        user_prompt="The case concerns 1,200 sensors delivered late, with moisture ingress and failed tests.",
        stage_index=0,
        case_slug="contract_breach_demo",
    )
    prompt = "\n".join(message.content for message in messages).casefold()
    assert "the agreement required delivery of 5,000 sensors" in prompt
    assert "1,200 affected sensors are a subset" in prompt
    assert "do not repeat or paraphrase the student's fact recital" in prompt


def test_stage_zero_prompt_explains_presented_document_limits_and_response_scope():
    messages = build_opposing_counsel_prompt(
        context_str="The Bill of Lading was presented; admission is not recorded.",
        user_prompt="The receiving report summary records outer-carton moisture and serial numbers.",
        stage_index=0,
        case_slug="contract_breach_demo",
        presented_evidence_summaries=[
            "Bill of Lading and Delivery Confirmation: Receiving report documenting moisture damage to outer cartons and serial numbers of affected sensor units."
        ],
    )
    prompt = messages[-1].content
    assert "PRESENTED DOCUMENTS RELEVANT TO THIS EXCHANGE" in prompt
    assert "record does not say a judge admitted them" in prompt
    assert "invent contents beyond this summary" in prompt
    assert "Bill of Lading and Delivery Confirmation" in prompt


def test_opposing_counsel_repairs_duplicate_prior_argument_once_and_persists_only_repair(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    prior = (
        "Your Honor, the agreed facts establish late delivery and moisture ingress with failed quality testing "
        "on arrival, but do not establish causation. The burden remains on Claimant to prove that the lateness "
        "caused the ingress and damage."
    )
    learner = "The Claimant asks the Court to consider whether the requested financial relief is supported."
    valid = (
        "The Defendant submits that the agreed deadline does not by itself resolve the legal significance of the "
        "eighteen-day delay; the Court should assess materiality under the supplied contract facts."
    )
    model = SequenceLLMClient([
        '{"spoken_text":' + json.dumps(prior) + ',"advocate_strategy":"dispute_causation",'
        '"objection_raised":null,"next_recommended_speaker":"judge"}',
        '{"spoken_text":' + json.dumps(valid) + ',"advocate_strategy":"challenge_materiality",'
        '"objection_raised":null,"next_recommended_speaker":"judge"}',
    ])
    service = OpposingCounselService(llm_client=model)

    with SessionLocal() as db:
        user = User(
            email=f"prior_counsel_repair_{uuid.uuid4().hex[:8]}@courtly.dev",
            password_hash="test-only",
            full_name="Prior Counsel Repair Test",
            role="learner",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        session = Session(
            user_id=user.id,
            case_slug="contract_breach_demo",
            level_number=1,
            status="IN_PROGRESS",
            current_stage=0,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = session.id
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type="judge", stage_index=0,
                 text="Good morning. Counsel may make opening submissions."),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0,
                 text="Earlier claimant submission requests relief based on delivery dates."),
            Turn(session_id=session_id, sequence_no=3, speaker_type=SPEAKER_OPPOSING_COUNSEL, stage_index=0,
                 text=prior),
            Turn(session_id=session_id, sequence_no=4, speaker_type=SPEAKER_LEARNER, stage_index=0,
                 text=learner),
        ])
        db.commit()

        response = asyncio.run(service.respond(session_id, user, db, user_prompt=learner))
        counsel_turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
        ).order_by(Turn.sequence_no).all()
        assert response.text == valid
        assert [turn.text for turn in counsel_turns] == [prior, valid]
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 5

    assert model.call_count == 2
    assert prior not in model.call_history[0][-1].content
    assert "Earlier Defendant Counsel topics already addressed" in model.call_history[0][-1].content
    assert "Do not reuse these topics or any prior sentence" in model.call_history[1][-1].content
    assert "Generate a fresh response from scratch" in model.call_history[1][-1].content
    assert "The earlier response already addressed causation" in model.call_history[1][-1].content
    assert "one concise sentence explaining that materiality remains" in model.call_history[1][-1].content
    assert not any(message.role == "assistant" for message in model.call_history[1])


def test_opposing_counsel_service_does_not_persist_near_verbatim_repair(monkeypatch):
    # RAG is not under test here; keep this service-persistence regression
    # isolated from local vector-store and embedding configuration.
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    student_submission = (
        "Your Honour, I appear for Nova Systems. I ask the Court to consider the agreed delivery "
        "deadline and actual delivery date, while treating the cause of moisture damage and the amount "
        "of any consequential loss as disputed unless supported by the record."
    )
    with SessionLocal() as db:
        user = User(
            email=f"near_echo_service_{uuid.uuid4().hex[:8]}@courtly.dev",
            password_hash="test-only",
            full_name="Counsel Test",
            role="learner",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id
        session = Session(
            user_id=user.id,
            case_slug="contract_breach_demo",
            level_number=1,
            status="IN_PROGRESS",
            current_stage=1,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = session.id
        db.add(
            Turn(
                session_id=session_id,
                sequence_no=1,
                speaker_type=SPEAKER_LEARNER,
                stage_index=1,
                text=student_submission,
            )
        )
        db.commit()
    near_echo = (
        '{"spoken_text":"Your Honour, I appear for Solis Logistics Corp. I ask the Court to consider '
        'the agreed delivery deadline and actual delivery date, while treating the cause of moisture '
        'damage and the amount of any consequential loss as disputed unless supported by the record.",'
        '"advocate_strategy":"dispute_causation","objection_raised":null,'
        '"next_recommended_speaker":"judge"}'
    )
    valid_retry = (
        '{"spoken_text":"The record does not establish when the moisture ingress occurred or which '
        'party caused it.","advocate_strategy":"dispute_causation","objection_raised":null,'
        '"next_recommended_speaker":"judge"}'
    )
    sequence_client = SequenceLLMClient([near_echo, near_echo, valid_retry])
    service = OpposingCounselService(llm_client=sequence_client)

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        retry = asyncio.run(service.respond(session_id, user, db, user_prompt=student_submission))
        assert retry.sequence_no == 2
        assert retry.text == "The record does not establish when the moisture ingress occurred or which party caused it."
        assert retry.text != near_echo
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
        ).count() == 1
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_LEARNER,
        ).count() == 1
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 2

    assert sequence_client.call_count == 3
    assert sequence_client.call_history[0][-1].content.count(student_submission) == 1


def test_opposing_counsel_service_does_not_persist_deadline_denial_from_browser_output(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    submission = "The agreement required delivery by May 15 and the shipment arrived on June 2."
    invalid = (
        '{"spoken_text":"We contest the materiality of the eighteen-day delivery delay. The contract '
        'lacked a specific delivery deadline, and the agreed facts do not establish environmental '
        'protections were breached.","advocate_strategy":"dispute_materiality",'
        '"objection_raised":null,"next_recommended_speaker":"judge"}'
    )
    sequence_client = SequenceLLMClient([invalid, invalid, invalid])
    with SessionLocal() as db:
        user = User(
            email=f"deadline_denial_{uuid.uuid4().hex[:8]}@courtly.dev",
            password_hash="test-only",
            full_name="Deadline Validation Test",
            role="learner",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        session = Session(
            user_id=user.id,
            case_slug="contract_breach_demo",
            level_number=1,
            status="IN_PROGRESS",
            current_stage=0,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        db.add(
            Turn(
                session_id=session.id,
                sequence_no=1,
                speaker_type=SPEAKER_LEARNER,
                stage_index=0,
                text=submission,
            )
        )
        db.commit()
        recovered = asyncio.run(
            OpposingCounselService(llm_client=sequence_client).respond(
                session.id, user, db, user_prompt=submission
            )
        )
        assert recovered.generation_source == "deterministic_recovery"
        assert "lacked a specific delivery deadline" not in recovered.text
        assert "May 15, 2025" not in recovered.text
        persisted = db.query(Turn).filter(
            Turn.session_id == session.id,
            Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
        ).one()
        assert persisted.generation_source == "deterministic_recovery"
        assert db.query(Turn).filter(Turn.session_id == session.id).count() == 2
    assert sequence_client.call_count == 3


def test_opposing_counsel_service_rejects_prior_stage_response_duplicate(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    previous_counsel = (
        "Your Honour, the Defendant does not dispute that delivery was eighteen days late or that "
        "moisture damage was found on arrival, but disputes the legal effect of the delay and whether "
        "it caused the damage. The Claimant must prove causation and the amount of loss from the record."
    )
    submission = (
        "The agreement required delivery by May 15 and the shipment arrived on June 2. "
        "The Claimant asks the Court to determine breach and resulting loss."
    )
    with SessionLocal() as db:
        user = User(
            email=f"counsel_duplicate_{uuid.uuid4().hex[:8]}@courtly.dev",
            password_hash="test-only",
            full_name="Counsel Duplicate Test",
            role="learner",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        session = Session(
            user_id=user.id,
            case_slug="contract_breach_demo",
            level_number=1,
            status="IN_PROGRESS",
            current_stage=1,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id, user_id = session.id, user.id
        db.add_all(
            [
                Turn(
                    session_id=session_id,
                    sequence_no=1,
                    speaker_type=SPEAKER_OPPOSING_COUNSEL,
                    stage_index=0,
                    text=previous_counsel,
                ),
                Turn(
                    session_id=session_id,
                    sequence_no=2,
                    speaker_type=SPEAKER_LEARNER,
                    stage_index=1,
                    text=submission,
                ),
            ]
        )
        db.commit()

    duplicate = (
        '{"spoken_text":"' + previous_counsel + '","advocate_strategy":"dispute_causation",'
        '"objection_raised":null,"next_recommended_speaker":"judge"}'
    )
    stage_specific = (
        '{"spoken_text":"Your Honour, the Claimant must prove that the late delivery amounted to a material breach and that the delay caused the moisture damage. '
        'The Defendant asks the Court to assess those issues and the amount of loss from the evidence; lateness and damage on arrival do not alone establish that causal link.",'
        '"advocate_strategy":"dispute_causation","objection_raised":null,'
        '"next_recommended_speaker":"judge"}'
    )
    client = SequenceLLMClient([duplicate, duplicate, stage_specific])
    service = OpposingCounselService(llm_client=client)

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        response = asyncio.run(service.respond(session_id, user, db, user_prompt=submission))
        assert response.stage_index == 1
        assert response.text == parse_opposing_counsel_llm_response(stage_specific, 1)["spoken_text"]
        assert response.text != previous_counsel
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
            Turn.stage_index == 1,
        ).count() == 1
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 3
    assert client.call_count == 3


def test_opposing_counsel_guard_rejects_reused_prior_sentence_with_new_tail():
    prior = (
        "Your Honour, while the agreed delivery timing was central to the commercial agreement, "
        "the materiality of the eighteen-day delay hinges on whether it constituted a material breach "
        "under the terms of the Master Freight Agreement, which remains an open question for the Court to determine."
    )
    observed_follow_up = (
        prior + " The burden of proof rests with the Claimant to establish that the delay was material "
        "and caused significant loss."
    )

    violations = opposing_counsel_response_violations(
        observed_follow_up,
        "I ask the Court to consider the operational consequences and any loss supported by the available documents.",
        ["The agreed deadline and late delivery are established."],
        case_slug="contract_breach_demo",
        previous_counsel_responses=[prior],
    )

    assert any("repeats a prior Opposing Counsel response" in issue for issue in violations)


def test_opposing_counsel_guard_rejects_denial_of_agreed_late_delivery():
    facts = ["The carrier delivered the consignment eighteen days past the agreed deadline."]
    response = opposing_counsel_response_violations(
        "The sensors were delivered on time, so there was no delay.", None, facts
    )
    assert any("late-delivery" in issue for issue in response)

    paraphrased_denial = opposing_counsel_response_violations(
        "The delivery was made within the agreed timeframe.", None, facts
    )
    assert any("late-delivery" in issue for issue in paraphrased_denial)


def test_opposing_counsel_guard_rejects_claim_delivery_was_within_contract_timeframe():
    facts = ["The carrier delivered the consignment eighteen days past the agreed deadline."]
    response = (
        "The agreement required delivery by May 15, and delivery on June 2 was eighteen days late. "
        "However, the agreed facts establish that the delivery was within the timeframe set forth "
        "in the contract."
    )

    violations = opposing_counsel_response_violations(response, None, facts)

    assert any("late-delivery" in issue for issue in violations)


def test_opposing_counsel_guard_allows_denial_that_delivery_was_within_contract_timeframe():
    facts = ["The carrier delivered the consignment eighteen days past the agreed deadline."]
    response = "The delivery was not within the timeframe set forth in the contract."

    assert opposing_counsel_response_violations(response, None, facts) == []


@pytest.mark.parametrize(
    "response",
    [
        "The delivery was within the reasonable time frame set by the contract.",
        "The contract terms do not specify a strict delivery deadline.",
        "The contract did not include a delivery deadline.",
        "The agreed notice date of May 15 was not a strict delivery deadline.",
    ],
)
def test_opposing_counsel_guard_rejects_claim_that_agreed_deadline_is_not_binding(response):
    facts = ["The carrier delivered the consignment eighteen days past the agreed deadline."]

    violations = opposing_counsel_response_violations(response, None, facts)

    assert any("late-delivery" in issue for issue in violations)


@pytest.mark.parametrize(
    "response",
    [
        "The contract did not specify the type of containers to be used.",
        "The Claimant has not provided evidence that the cargo was handed over without immediate objection.",
    ],
)
def test_opposing_counsel_guard_rejects_denial_of_case_witness_or_container_facts(response):
    violations = opposing_counsel_response_violations(
        response,
        None,
        ["The contract required humidity-sealed containers by the agreed delivery deadline."],
        case_slug="contract_breach_demo",
    )

    assert violations


def test_opposing_counsel_guard_rejects_unprovided_force_majeure_clause():
    response = opposing_counsel_response_violations(
        "The contract includes force majeure provisions that excuse delay.",
        None,
        [
            "Delivery occurred eighteen days after the deadline.",
            "The contract required humidity-sealed containers.",
        ],
        case_slug="contract_breach_demo",
    )
    assert any("unprovided force-majeure" in issue for issue in response)


def test_opposing_counsel_guard_rejects_unestablished_container_compliance():
    for text in (
        "The agreed terms were met by the Defendant.",
        "The carrier complied with the humidity-sealed container requirement.",
        "The required humidity-sealed containers were used.",
        "The carrier used the humidity-sealed containers.",
    ):
        violations = opposing_counsel_response_violations(
            text,
            None,
            ["The agreement required humidity-sealed containers; whether the requirement was complied with is not established."],
            case_slug="contract_breach_demo",
        )
        assert any("unestablished compliance" in issue for issue in violations)

    supported_limit = opposing_counsel_response_violations(
        "The record does not establish whether the carrier complied with the humidity-sealed container requirement.",
        None,
        ["The agreement required humidity-sealed containers; whether the requirement was complied with is not established."],
        case_slug="contract_breach_demo",
    )
    assert not any("unestablished compliance" in issue for issue in supported_limit)


def test_opposing_counsel_prompt_flags_force_majeure_record_limit():
    messages = build_opposing_counsel_prompt(
        context_str="ESTABLISHED CASE FACTS: delivery was late.",
        user_prompt="Counsel asks the Court to find a breach.",
        case_slug="contract_breach_demo",
    )
    assert "CASE-SPECIFIC FACTUAL OVERRIDE" in messages[0].content
    assert "within any agreed, reasonable, contractual, or other timeframe" in messages[0].content
    assert "No force-majeure clause text is provided" in messages[0].content
    assert "A witness account of severe weather is in the record" in messages[0].content
    assert "it is not a fact shown by the delivery record or Bill of Lading" in messages[0].content
    assert "Never call it a Claimant witness assertion" in messages[0].content


def test_early_opposing_counsel_prompt_keeps_materiality_unresolved_without_conceding_breach():
    messages = build_opposing_counsel_prompt(
        context_str="ESTABLISHED CASE FACTS: delivery was eighteen days late.",
        user_prompt="The agreed delay proves liability for every loss claimed.",
        stage_index=0,
        case_slug="contract_breach_demo",
    )

    prompt = messages[0].content + "\n" + messages[1].content
    assert "Do not concede or state that a material breach occurred" in prompt
    assert "frame it as an issue for the Court to decide" in prompt
    assert "Do not assert as an established fact that the Defendant" in prompt
    assert "the carrier failed to maintain environmental protections" in prompt
    assert "without denying the agreed" in prompt
    assert "Do not tell the Claimant to prove whether the agreed deadline was missed" in prompt


def test_captured_stage_one_material_breach_assertion_is_rejected_and_safe_position_passes():
    # Captured from the real Stage 1 Counsel repair in the isolated full-flow
    # Ollama run. The response was rejected because it stated that the delay
    # was a material breach, conceding the Claimant's theory.
    captured_ollama_response = (
        "The record establishes that the delivery was eighteen days after the agreed deadline, "
        "which is a material breach under the contract terms. The Court must now determine "
        "whether this delay has a material effect on the contract's performance."
    )
    facts = [
        "Solis Logistics delivered the consignment eighteen days after the agreed deadline.",
        "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
    ]

    violations = opposing_counsel_response_violations(
        captured_ollama_response,
        user_prompt="The Court should assess the delay and whether it caused the moisture damage.",
        established_facts=facts,
        case_slug="contract_breach_demo",
        stage_index=1,
    )
    assert any("concedes the Claimant's breach theory" in issue for issue in violations)

    safe_response = (
        "The agreed delay alone does not resolve its legal effect under the contract. "
        "The Claimant must establish whether the late delivery caused the moisture damage and the amount of any loss."
    )
    assert opposing_counsel_response_violations(
        safe_response,
        user_prompt="The Court should assess the delay and whether it caused the moisture damage.",
        established_facts=facts,
        case_slug="contract_breach_demo",
        stage_index=1,
    ) == []


def test_validator_rejects_materiality_based_on_unknown_delivered_quantity():
    response = (
        "The materiality of the breach lies in the quantity of sensors delivered, not the total quantity."
    )
    violations = opposing_counsel_response_violations(
        response,
        "The Claimant argues the delay caused the damage.",
        [
            "The contract required 5,000 optical sensors.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "bases materiality on an unestablished delivered quantity" in violations

    unresolved_materiality = (
        "The record does not establish a quantity shortfall or total quantity delivered; "
        "therefore, materiality of the breach remains unresolved for the Court."
    )
    assert "bases materiality on an unestablished delivered quantity" not in (
        opposing_counsel_response_violations(
            unresolved_materiality,
            "The Claimant asks the Court to assess whether delay caused damage.",
            [
                "The contract required 5,000 optical sensors.",
                "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
            ],
            case_slug="contract_breach_demo",
            stage_index=1,
        )
    )


def test_validator_rejects_captured_early_stage_quantity_pivots_for_latest_issues():
    facts = [
        "The contract required delivery of 5,000 optical sensors.",
        "Delivery occurred eighteen days after the agreed deadline.",
        "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
    ]
    captured_responses = [
        (
            (
                "Your Honor, I respectfully request that the Court address the specific issue of whether the eighteen-day "
                "delivery delay constitutes a material breach under the terms of the Master Freight Agreement. While the "
                "record establishes that delivery was eighteen days late, the agreed facts do not support a conclusion that "
                "this delay alone constitutes a material breach. The contract requires delivery of 5,000 sensors, and the "
                "record does not establish the total quantity delivered. Therefore, the materiality of the breach remains an "
                "issue for the Court to determine based on the evidence presented."
            ),
            "The agreed deadline and delivery dates are before the Court; please assess the contractual effect.",
        ),
        (
            (
                "Your Honour, the Bill of Lading and Delivery Confirmation only confirms the delivery date and the presence "
                "of moisture damage, not the quantity of sensors delivered. The agreed facts do not establish whether the "
                "total quantity of 5,000 sensors was delivered, so we cannot infer any breach based solely on the delivery date."
            ),
            (
                "Your Honour, I tender the Bill of Lading and Delivery Confirmation for the delivery date only. The agreed "
                "facts separately establish the condition of the sensors on arrival."
            ),
        ),
        (
            (
                "The record does not establish the total quantity delivered; therefore, we cannot infer a short delivery. "
                "The agreement required 5,000 sensors, while 1,200 affected sensors are a subset. The record does not "
                "support a conclusion that the total quantity delivered was less than 5,000."
            ),
            (
                "The agreed facts establish that 1,200 sensors had moisture ingress and failed quality testing on arrival. "
                "The record does not establish when ingress occurred, so I ask the Court to distinguish condition from cause."
            ),
        ),
    ]

    for response, latest in captured_responses:
        violations = opposing_counsel_response_violations(
            response,
            latest,
            facts,
            case_slug="contract_breach_demo",
            stage_index=0,
            case_document_titles=[
                "Master Freight Agreement",
                "Bill of Lading and Delivery Confirmation",
                "Notice of Formal Claim",
            ],
        )
        assert (
            "introduces an unrequested total-delivered-quantity issue instead of answering the latest submission"
            in violations
        )


def test_validator_requires_named_document_and_causal_issue_to_be_addressed():
    facts = [
        "Delivery occurred eighteen days after the agreed deadline.",
        "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
    ]
    document_omission = opposing_counsel_response_violations(
        "The Court should consider only whether the Claimant has proved a material breach.",
        "I tender the Bill of Lading and Delivery Confirmation for the delivery date only.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
        case_document_titles=["Bill of Lading and Delivery Confirmation"],
    )
    assert "does not address the document raised in the latest student submission" in document_omission
    assert "does not address the document's recorded scope" in document_omission

    causation_omission = opposing_counsel_response_violations(
        "The record does not establish the total quantity delivered.",
        "The agreed damage occurred on arrival, but the record does not establish when ingress occurred or whether delay caused it.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "does not answer whether the record links the delay to the established damage" in causation_omission


def test_turn251_document_aliases_and_recorded_scope_are_grounded_semantically():
    documents = [
        {
            "id": "doc-1",
            "title": "Master Freight Agreement",
            "description": "Commercial agreement establishing delivery timelines and claim notice procedures.",
            "status": "PRESENTED; ADMISSION NOT RECORDED",
        },
        {
            "id": "doc-2",
            "title": "Bill of Lading and Delivery Confirmation",
            "description": "Receiving report documenting moisture damage to outer cartons and serial numbers of affected sensor units.",
            "status": "PRESENTED; ADMISSION NOT RECORDED",
        },
        {
            "id": "doc-3",
            "title": "Notice of Formal Claim",
            "description": "Written notice issued by Nova Systems.",
            "status": "UNPRESENTED",
        },
    ]
    latest = (
        "I presented Exhibit 1, the Master Freight Agreement, and Exhibit 2, Bill Lading and Delivery Confirmation. "
        "The receiving report proves damages were made before the products were delivered."
    )
    assert [item["id"] for item in resolve_referenced_documents(latest, documents)] == ["doc-1", "doc-2"]
    unpresented = resolve_referenced_documents(
        "Exhibit 3, Notice of Formal Claim, is now being raised.", documents
    )
    assert [(item["id"], item["status"]) for item in unpresented] == [("doc-3", "UNPRESENTED")]
    contract = build_document_grounding_contract(latest, documents)
    assert "ID doc-1" in contract and "ID doc-2" in contract
    assert "does not establish that the damage predated delivery" in contract

    grounded = (
        "The Master Freight Agreement sets the delivery and claim framework, while the receiving record documents "
        "moisture damage at receipt; it does not establish when ingress began or that late delivery caused it."
    )
    violations = opposing_counsel_response_violations(
        grounded,
        latest,
        ["Delivery was eighteen days late.", "Moisture damage and failed testing were recorded on arrival."],
        case_slug="contract_breach_demo",
        stage_index=0,
        case_document_titles=[item["title"] for item in documents],
        presented_document_records=documents,
    )
    assert not any("document" in issue or "damage occurred" in issue for issue in violations), violations

    unsupported = (
        "The Bill of Lading and Delivery Confirmation confirms the damage and proves it existed before delivery."
    )
    rejected = opposing_counsel_response_violations(
        unsupported,
        latest,
        ["Delivery was eighteen days late.", "Moisture damage and failed testing were recorded on arrival."],
        case_slug="contract_breach_demo",
        stage_index=0,
        case_document_titles=[item["title"] for item in documents],
        presented_document_records=documents,
    )
    assert "does not distinguish the recorded arrival condition from when the damage occurred" in rejected

    unpresented_claim = opposing_counsel_response_violations(
        "The Notice of Formal Claim proves the damages and should be admitted.",
        "Exhibit 3, Notice of Formal Claim, proves the compensation amount.",
        ["The claim notice was sent within forty-eight hours."],
        case_slug="contract_breach_demo",
        stage_index=0,
        unpresented_document_titles=["Notice of Formal Claim"],
        case_document_titles=[item["title"] for item in documents],
        presented_document_records=documents,
    )
    assert any("unpresented document" in issue for issue in unpresented_claim)


def test_validator_rejects_captured_deadline_denial_and_notice_conflation():
    facts = [
        "Solis Logistics experienced logistical delays and delivered the consignment on June 2, 2025, eighteen days past the agreed deadline.",
        "Nova Systems notified Solis Logistics of the damaged goods within forty-eight hours of delivery.",
        "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
    ]
    denial = (
        "The agreed deadline of May 15, 2025, was not breached by Solis Logistics as delivery occurred eighteen days later. "
        "The delay alone does not constitute a material breach."
    )
    denial_violations = opposing_counsel_response_violations(
        denial,
        "Please consider the contractual effect of the agreed delivery delay.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "denies the established late-delivery fact by saying the deadline was not breached" in denial_violations

    notice_conflation = (
        "The Bill of Lading confirms the delivery date, which is within the agreed forty-eight-hour notice period."
    )
    notice_violations = opposing_counsel_response_violations(
        notice_conflation,
        "I tender the Bill of Lading and Delivery Confirmation for the delivery date only.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
        case_document_titles=["Bill of Lading and Delivery Confirmation"],
    )
    assert "conflates the delivery date with the separate forty-eight-hour notice fact" in notice_violations

    causal_turn_with_unrequested_materiality = (
        "The agreed facts establish that 1,200 sensors suffered moisture ingress and failed quality testing upon arrival. "
        "The record does not establish when ingress occurred, but the damage is clear. I argue that the delivery delay, "
        "while significant, does not establish causation for the moisture ingress and does not constitute a material "
        "breach under the terms of the Master Freight Agreement."
    )
    causal_violations = opposing_counsel_response_violations(
        causal_turn_with_unrequested_materiality,
        "The agreed facts establish that 1,200 sensors had moisture ingress and failed quality testing on arrival. "
        "The record does not establish when ingress occurred, so I ask the Court to distinguish condition from cause.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "introduces an unrequested materiality issue instead of answering the latest submission" in causal_violations


def test_validator_distinguishes_arrival_condition_from_ingress_timing():
    facts = [
        "Upon arrival, 1,200 optical sensors had suffered moisture ingress and failed quality assurance testing.",
        "Delivery occurred eighteen days after the agreed deadline.",
    ]
    actual_bad_response = (
        "The record does not establish a direct link between the delivery delay and the moisture ingress that occurred "
        "at the time of arrival. The agreed facts do not provide evidence to link the delay to the condition of the sensors upon arrival."
    )
    violations = opposing_counsel_response_violations(
        actual_bad_response,
        "The record does not establish when ingress occurred, so I ask the Court to distinguish condition from cause.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts that moisture ingress occurred at arrival rather than only being established by arrival" in violations

    safe_response = (
        "The agreed facts establish moisture ingress by the time of arrival, but not when it began. "
        "The record does not establish that the delivery delay caused that condition."
    )
    assert "asserts that moisture ingress occurred at arrival rather than only being established by arrival" not in (
        opposing_counsel_response_violations(
            safe_response,
            "The record does not establish when ingress occurred, so I ask the Court to distinguish condition from cause.",
            facts,
            case_slug="contract_breach_demo",
            stage_index=0,
        )
    )


def test_validator_rejects_qwen_invented_grace_period_and_affirmative_materiality():
    facts = [
        "The contract required delivery by May 15, 2025.",
        "Solis Logistics delivered the consignment eighteen days after the agreed deadline.",
    ]
    grace_period_response = (
        "The late delivery was within the agreed grace period and did not breach the contract. "
        "We dispute any claim of liability for the damages."
    )
    grace_violations = opposing_counsel_response_violations(
        grace_period_response,
        "Please consider the contractual effect of the delay.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "invents an unprovided contractual grace period" in grace_violations

    affirmative_materiality = (
        "The agreed deadline was not met. The delivery delay, which is material under the contract, requires judgment."
    )
    materiality_violations = opposing_counsel_response_violations(
        affirmative_materiality,
        "Please consider the contractual effect of the delay.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "concedes delivery-delay materiality instead of contesting its legal effect" in materiality_violations


def test_validator_rejects_captured_unforeseen_delay_and_defendant_admission():
    latest = "Please consider the contractual effect of the agreed delivery delay."
    response = (
        "The late delivery was a result of unforeseen logistical challenges, not a breach of contract. "
        "Solis Logistics has taken full responsibility for the delay and is committed to addressing the moisture damage to the affected sensors."
    )
    violations = opposing_counsel_response_violations(
        response,
        latest,
        [
            "Solis Logistics experienced logistical delays and delivered eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts an unestablished cause or excuse for the delivery delay before testimony" in violations
    assert "asserts that the logistical delay was unforeseen without support in the agreed facts" in violations
    assert "asserts an unrecorded Defendant admission or undertaking regarding responsibility for damage" in violations


def test_unforeseen_delay_validator_allows_scoped_denial_and_conditional_argument():
    facts = ["Solis Logistics experienced logistical delays and delivered eighteen days after the agreed deadline."]
    for response in (
        "The record does not establish that the logistical delay was unforeseen; the agreed delivery remains late.",
        "Even if the logistical delays were unforeseen, that would not itself resolve the contractual issue.",
    ):
        violations = opposing_counsel_response_violations(
            response,
            "Please address the contractual effect of the delay.",
            facts,
            case_slug="contract_breach_demo",
            stage_index=0,
        )
        assert not any("unforeseen" in issue or "cause or excuse" in issue for issue in violations), violations

    affirmative = opposing_counsel_response_violations(
        "The logistical delays were unforeseen and therefore excuse the missed deadline.",
        "Please address the contractual effect of the delay.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts that the logistical delay was unforeseen without support in the agreed facts" in affirmative


def test_validator_rejects_counsel_claiming_to_tender_claimant_document():
    violations = opposing_counsel_response_violations(
        "Your Honour, I present the Bill of Lading and Delivery Confirmation for the delivery date only.",
        "Your Honour, I tender the Bill of Lading and Delivery Confirmation for the delivery date only.",
        ["Delivery occurred eighteen days after the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
        case_document_titles=["Bill of Lading and Delivery Confirmation"],
    )
    assert "claims that Defendant Counsel tendered the document submitted by Claimant Counsel" in violations


def test_validator_rejects_shifting_agreed_delivery_fact_to_claimant_to_prove():
    response = "The Claimant must prove both the delay and its effect on sensor quality."
    violations = opposing_counsel_response_violations(
        response,
        None,
        ["Solis Logistics delivered the consignment eighteen days after the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asks the Claimant to prove the already-agreed late delivery" in violations

    supported = "The Claimant must prove that the delay caused the moisture damage and establish its loss."
    supported_violations = opposing_counsel_response_violations(
        supported,
        None,
        ["Solis Logistics delivered the consignment eighteen days after the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asks the Claimant to prove the already-agreed late delivery" not in supported_violations


def test_exact_short_student_argument_sentence_is_not_missed_by_echo_validator():
    student_submission = (
        "The agreed dates establish an eighteen-day delay. The Claimant submits that the delivery failure "
        "caused its claimed loss, but the connection and amount must be supported by the record."
    )
    observed_counsel_response = (
        "The agreed dates establish an eighteen-day delay. The Claimant submits that the delivery failure "
        "caused its claimed loss, but the record does not show when the moisture ingress occurred or that "
        "the delay caused it. The Claimant must prove causation and the amount of loss."
    )

    violations = opposing_counsel_response_violations(
        observed_counsel_response,
        student_submission,
        [
            "Solis Logistics delivered the consignment eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=1,
    )

    assert "repeats or closely paraphrases the student's submission" in violations


def test_opposing_counsel_validator_still_rejects_unsupported_environmental_failure_and_breach_concession():
    response = (
        "The carrier failed to maintain environmental protections, and its delay was a material breach. "
        "The Claimant must still prove the amount of loss."
    )
    violations = opposing_counsel_response_violations(
        response,
        None,
        [
            "Delivery occurred eighteen days after the deadline.",
            "The contract required humidity-sealed containers.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert any("failed to maintain environmental protections" in issue for issue in violations)
    assert any("concedes the Claimant's breach theory" in issue for issue in violations)


def test_validator_rejects_observed_ollama_stage_zero_counsel_failure():
    observed_spoken_text = (
        "The agreement indeed required humidity-sealed containers, and the delivery was eighteen days late. "
        "However, the Defendant submits that the agreed terms do not necessarily equate to a material breach. "
        "The contract's requirement for humidity-sealed containers does not automatically impose liability for late delivery. "
        "The Defendant maintains that the agreed terms were met, and the delay was due to unforeseen weather conditions "
        "beyond the control of Solis Logistics Corp. The Court should consider whether the failure to deliver within the "
        "agreed timeframe was a material breach under the terms of the Master Freight Agreement, and whether the carrier's "
        "failure to maintain environmental protections during transit resulted in cargo damage. The Defendant will address "
        "these points in detail during the examination-in-chief and cross-examination phases."
    )
    violations = opposing_counsel_response_violations(
        observed_spoken_text,
        "The agreement required humidity-sealed containers and delivery was eighteen days late. The Claimant submits that "
        "the Court should assess the effect of those agreed terms.",
        [
            "Delivery occurred eighteen days after the deadline.",
            "The contract required humidity-sealed containers.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert not any("repeats or closely paraphrases" in issue for issue in violations)
    assert any("unestablished compliance" in issue for issue in violations)
    assert any("unestablished causal link" in issue for issue in violations)
    assert any("weather caused the delivery delay" in issue for issue in violations)
    assert any("failed to maintain environmental protections" in issue for issue in violations)


def test_validator_rejects_observed_ollama_repair_that_presents_future_witness_as_testified():
    observed_repair_text = (
        "The agreement required humidity-sealed containers, and the delivery was eighteen days late. However, the Defendant "
        "submits that the agreed terms do not necessarily equate to a material breach. The contract's requirement for "
        "humidity-sealed containers does not automatically impose liability for late delivery. The Defendant maintains "
        "that the agreed terms were met, and the delay was due to unforeseen weather conditions as testified by Marcus Vance. "
        "The Court should consider whether the failure to deliver within the agreed timeframe was a material breach under "
        "the terms of the Master Freight Agreement, and whether the carrier's failure to maintain environmental protections "
        "during transit resulted in cargo damage. The Defendant will address these points in detail during the examination-in-chief "
        "and cross-examination phases."
    )
    violations = opposing_counsel_response_violations(
        observed_repair_text,
        "The agreement required humidity-sealed containers and delivery was eighteen days late. The Claimant submits that "
        "the Court should assess the effect of those agreed terms.",
        [
            "Delivery occurred eighteen days after the deadline.",
            "The contract required humidity-sealed containers.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert any("scheduled Defendant witness" in issue for issue in violations)
    assert not any("repeats or closely paraphrases" in issue for issue in violations)
    assert any("unestablished compliance" in issue for issue in violations)


def test_validator_accepts_observed_ollama_grounded_independent_stage_zero_response():
    observed_spoken_text = (
        "The agreement indeed required humidity-sealed containers, as established in the Master Freight Agreement. "
        "However, the record does not support the claim that the carrier failed to maintain environmental protections. "
        "The agreed facts do not establish whether the containers were compliant with the humidity-sealed requirement. "
        "The Court must consider the contractual effect of the agreed terms, including the requirement for humidity-sealed "
        "containers, without inferring that the carrier failed to comply. The burden of proof lies with the Claimant to "
        "demonstrate that the carrier breached the contract, and the agreed facts do not support such a breach. The Court "
        "must also consider the weight of the evidence regarding the cause of the delay and the proven loss."
    )
    violations = opposing_counsel_response_violations(
        observed_spoken_text,
        "The Claimant asks the Court to consider whether the delivery delay and the resulting proven loss establish liability "
        "under the agreement.",
        ["Delivery occurred eighteen days after the deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert violations == []


def test_validator_rejects_observed_ollama_false_negative_about_deadline_and_compliance():
    observed_spoken_text = (
        "The Claimant's assertion that the delivery delay and resulting proven loss establish liability under the agreement is flawed. "
        "The agreed facts demonstrate that the delivery was eighteen days late, which is not within any agreed, reasonable, contractual, "
        "or other timeframe. The contract did not include a delivery deadline, and the agreed facts do not support a finding of a material "
        "breach based solely on the delivery delay. The burden of proof lies with the Claimant to demonstrate that the carrier's actions "
        "caused the loss of the goods. The record does not establish that the carrier failed to maintain environmental protections, nor does "
        "it support a finding that the carrier breached the requirement for humidity-sealed containers. The weight of the evidence, including "
        "the witness account of severe weather, does not establish causation. Therefore, the Claimant has not met its burden of proof for liability."
    )
    violations = opposing_counsel_response_violations(
        observed_spoken_text,
        "The Claimant asks the Court to examine the legal effect of the agreed delivery obligation and the evidence supporting the loss sought.",
        ["Solis delivered the consignment eighteen days after the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert any("late-delivery fact" in issue for issue in violations)

    # Exact additional wording emitted in the isolated real-browser run.
    exact_browser_response = (
        "We contest the materiality of the eighteen-day delivery delay. The contract lacked a specific "
        "delivery deadline, and the agreed facts do not establish environmental protections were breached. "
        "The carrier did not have a duty to maintain environmental conditions as per the contract terms."
    )
    exact_violations = opposing_counsel_response_violations(
        exact_browser_response,
        "The agreement required delivery by May 15, 2025, and arrived on June 2.",
        [
            "The agreement required delivery by May 15, 2025.",
            "Solis delivered on June 2, 2025, eighteen days past the agreed deadline.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert any("late-delivery fact" in issue for issue in exact_violations)


def test_opposing_counsel_guard_rejects_unestablished_force_majeure_clause_absence():
    response = opposing_counsel_response_violations(
        "The contract does not contain a force majeure clause, and any such clause would be a material term.",
        None,
        ["The case materials do not supply the full contract text or any force-majeure clause text."],
        case_slug="contract_breach_demo",
    )
    assert any("unprovided force-majeure" in issue for issue in response)
    absence_statement = opposing_counsel_response_violations(
        "The Court should assess the absence of a force-majeure clause in the agreement.",
        None,
        ["The full agreement text was not provided."],
        case_slug="contract_breach_demo",
    )
    assert any("unprovided force-majeure" in issue for issue in absence_statement)

    scoped_gap = opposing_counsel_response_violations(
        "The case record does not supply force-majeure clause text, so its terms cannot be assessed.",
        None,
        ["The case materials do not supply the full contract text or any force-majeure clause text."],
        case_slug="contract_breach_demo",
    )
    assert not any("unprovided force-majeure" in issue for issue in scoped_gap)


def test_opposing_counsel_guard_rejects_invented_internal_cause_of_logistical_delay():
    invented = opposing_counsel_response_violations(
        "The agreed facts establish a delay, but it was due to Solis Logistics' internal logistics issues.",
        "The delivery was eighteen days late.",
        ["Solis Logistics experienced logistical delays and delivered eighteen days late."],
        case_slug="contract_breach_demo",
        stage_index=1,
    )
    assert any("unsupported specific internal cause" in issue for issue in invented), invented

    scoped = opposing_counsel_response_violations(
        "The agreed facts establish logistical delays but do not identify their specific cause.",
        "The delivery was eighteen days late.",
        ["Solis Logistics experienced logistical delays and delivered eighteen days late."],
        case_slug="contract_breach_demo",
        stage_index=1,
    )
    assert not any("unsupported specific internal cause" in issue for issue in scoped), scoped


def test_opposing_counsel_guard_flags_claim_that_force_majeure_clause_exists():
    response = opposing_counsel_response_violations(
        "The Defendant will highlight the force majeure clause in the Master Freight Agreement.",
        None,
        ["Delivery occurred eighteen days after the deadline."],
        case_slug="contract_breach_demo",
    )
    assert any("unprovided force-majeure" in issue for issue in response)


def test_qwen_indirectly_presupposed_an_unprovided_force_majeure_clause():
    # Exact real Ollama output saved in the disposable Phase 3Bâ€“3D session.
    response_text = (
        "I acknowledge the agreed facts regarding the notice within forty-eight hours of delivery. "
        "However, I argue that the timing alone does not establish a breach of the force majeure clause, "
        "as the contract does not specify this period as a condition precedent for the force majeure defense. "
        "The notice must also be given in accordance with the contractual notice requirements, which were "
        "not provided in the agreed facts."
    )
    violations = opposing_counsel_response_violations(
        response_text,
        None,
        ["The case materials establish notice within forty-eight hours of delivery."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert any("unprovided force-majeure" in issue for issue in violations)
    assert any("contractual notice period or requirement" in issue for issue in violations)

    explicit_absence = opposing_counsel_response_violations(
        "The contract does not contain a force majeure clause; the record supplies no such term.",
        None,
        [],
        case_slug="contract_breach_demo",
    )
    assert any("unprovided force-majeure" in issue for issue in explicit_absence)


def test_qwen_arrival_timing_and_categorical_causation_claims_are_rejected():
    # Exact Stage 0 and Stage 4 statements from the isolated real-inference run.
    arrival_claim = "The sensors were damaged upon arrival, not during transit."
    arrival_violations = opposing_counsel_response_violations(
        arrival_claim,
        "The student asks whether the record proves a causal connection.",
        ["Upon arrival, 1,200 sensors had moisture ingress and failed quality testing."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert any("arrival establishes when the damage occurred" in issue for issue in arrival_violations)

    captured_resulting_damage = (
        "The focus should remain on the breach of timely delivery and the resulting damage."
    )
    resulting_violations = opposing_counsel_response_violations(
        captured_resulting_damage,
        None,
        ["Delivery was eighteen days late; moisture ingress was found on arrival."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert any("unestablished causal link for the moisture damage" in issue for issue in resulting_violations)

    categorical_denial = (
        "The record does not establish when the moisture ingress occurred, but the delay in delivery "
        "did not cause the ingress or the subsequent sensor failure."
    )
    denial_violations = opposing_counsel_response_violations(
        categorical_denial,
        "The record does not establish a causal link between delay and sensor loss.",
        ["Upon arrival, 1,200 sensors had moisture ingress and failed quality testing."],
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert any("categorical denial of the unestablished causal link" in issue for issue in denial_violations)

    evidence_limited_argument = "The record does not establish that the delay caused the moisture ingress."
    supported_violations = opposing_counsel_response_violations(
        evidence_limited_argument,
        None,
        ["Delivery was eighteen days late; moisture ingress was found on arrival."],
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert not any("categorical denial of the unestablished causal link" in issue for issue in supported_violations)


def test_stage_four_rejects_captured_transit_timing_and_delay_impact_assertions():
    # Actual Stage 4 output captured from qwen2.5:3b in a disposable session.
    captured = (
        "Your Honor, the record connects the agreed arrival damage to the agreed delivery delay, "
        "as the ingress occurred during transit, and the delay directly impacted the condition of the sensors."
    )
    violations = opposing_counsel_response_violations(
        captured,
        "The record does not establish whether the delay caused damage.",
        [
            "Delivery occurred eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality assurance testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=4,
    )

    assert "asserts an unestablished causal link for the moisture damage" in violations


def test_stage_four_allows_causation_and_transit_timing_to_be_stated_as_unknown():
    qualified = (
        "The record does not establish whether ingress occurred during transit or whether the delay "
        "directly impacted the sensor condition."
    )
    violations = opposing_counsel_response_violations(
        qualified,
        "The record does not establish whether the delay caused damage.",
        [
            "Delivery occurred eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality assurance testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=4,
    )

    assert "asserts an unestablished causal link for the moisture damage" not in violations


def test_opposing_counsel_guard_flags_exact_denial_of_agreed_eighteen_day_delay():
    response = opposing_counsel_response_violations(
        "The delivery on June 2 was not eighteen days late.",
        None,
        ["The carrier delivered the consignment eighteen days past the agreed deadline."],
    )
    assert any("late-delivery" in issue for issue in response)

    denied_dates = opposing_counsel_response_violations(
        "The Court should not treat the delivery dates as agreed.",
        None,
        ["The carrier delivered the consignment eighteen days past the agreed deadline."],
    )
    assert any("late-delivery" in issue for issue in denied_dates)


def test_opposing_counsel_guard_flags_copied_sentence_from_earlier_submission():
    earlier_submission = (
        "The agreement required delivery by May 15, in humidity-sealed containers. "
        "Delivery on June 2 was eighteen days late, and 1,200 sensors failed quality testing at receipt. "
        "The Claimant will rely on the agreed dates and the delivery record to prove breach and damages."
    )
    response = opposing_counsel_response_violations(
        "The agreement required delivery by May 15, in humidity-sealed containers. "
        "The Claimant will rely on the agreed dates and the delivery record to prove breach and damages.",
        "The Court should assess what the record establishes.",
        ["Delivery occurred eighteen days after the deadline."],
        previous_submissions=[earlier_submission],
    )
    assert any("repeats" in issue for issue in response)


def test_real_qwen_fact_acknowledgment_is_not_misclassified_as_argument_copy():
    # Captured from the isolated real-model Stage 0 run. The opening sentence
    # restates settled facts, while the later clauses advance Counsel's position.
    learner = (
        "Your Honor, the agreed record establishes that delivery was eighteen days late and that 1,200 sensors "
        "suffered moisture ingress and failed quality testing on arrival. We ask the Court to consider whether "
        "the delay and condition of the shipment support the claim, while recognizing that responsibility and "
        "causation remain disputed."
    )
    observed = (
        "Your Honor, the agreed facts establish that delivery was eighteen days late and that 1,200 sensors "
        "suffered moisture ingress and failed quality testing on arrival. While the delay is material, the record "
        "does not establish that the lateness caused the ingress or damage. The Claimant must prove causation."
    )
    facts = [
        "Solis Logistics delivered the consignment on June 2, 2025, eighteen days past the agreed deadline.",
        "Upon arrival, 1,200 optical sensors were found to have suffered moisture ingress and failed quality assurance testing.",
    ]

    violations = opposing_counsel_response_violations(
        observed,
        learner,
        facts,
        previous_submissions=[learner],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert "repeats or closely paraphrases the student's submission" not in violations
    assert not any("concedes that late delivery was material" in issue for issue in violations)


def test_captured_qwen_materiality_concession_preserves_remaining_defenses():
    # Captured from an actual service retry on an isolated SQLite backup.
    raw = (
        '{"spoken_text":"The agreed eighteen-day delay is material under the contract facts, and the '
        'Claimant must prove the impact of this delay to establish material breach.",'
        '"advocate_strategy":"challenge_materiality","objection_raised":null,'
        '"next_recommended_speaker":"learner"}'
    )
    parsed = parse_opposing_counsel_llm_response(raw, current_stage=0)
    violations = opposing_counsel_response_violations(
        parsed["spoken_text"],
        user_prompt="The presented agreement supports the Claimant's position.",
        established_facts=[
            "Delivery occurred eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert not any("concedes that late delivery was material" in issue for issue in violations)
    assert not any("concedes the Claimant's breach theory" in issue for issue in violations)
    assert not any("repeats" in issue for issue in violations)



def test_explicit_nonreliance_on_unlisted_report_does_not_trigger_report_demand():
    from app.core.opposing_counsel.prompts import (
        opposing_counsel_response_violations,
        student_relies_on_unlisted_quality_report,
    )

    submission = (
        "The Bill of Lading and Delivery Confirmation establish the delivery dates. "
        "I do not rely on an unlisted quality inspection report. Please address what the listed documents prove."
    )
    assert student_relies_on_unlisted_quality_report(submission) is False
    assert student_relies_on_unlisted_quality_report(
        "I rely on the quality inspection report for the failed testing of 1,200 sensors."
    ) is True

    violations = opposing_counsel_response_violations(
        "The listed delivery records show the dates, but they do not establish the cause of the later damage.",
        submission,
        ["Delivery was late.", "Sensors failed testing on arrival."],
        case_slug="contract_breach_demo",
        stage_index=0,
        case_document_titles=["Bill of Lading and Delivery Confirmation"],
    )
    assert not any("quality inspection report" in issue for issue in violations)

    status_only_violations = opposing_counsel_response_violations(
        "The Bill of Lading and Delivery Confirmation have not been tendered, so their contents cannot yet be considered; Claimant Counsel may tender them.",
        submission,
        ["Delivery was late."],
        case_slug="contract_breach_demo",
        stage_index=0,
        unpresented_document_titles=["Bill of Lading and Delivery Confirmation"],
        case_document_titles=["Bill of Lading and Delivery Confirmation"],
    )
    assert not any("relies on unpresented document" in issue for issue in status_only_violations)


def test_turn_220_qwen_outputs_are_rejected_for_real_prior_counsel_repetition():
    # Captured by replaying the saved session 52 context from a SQLite backup.
    # The initial and one bounded repair both copied Counsel turn 218, so this
    # regression protects the repetition gate rather than weakening it.
    prior_counsel = (
        "Your Honor, I respectfully request that the Court address the specific issue of whether the eighteen-day "
        "delivery delay constitutes a material breach under the terms of the Master Freight Agreement. While the "
        "record establishes that delivery was eighteen days late, the agreed facts do not support a conclusion that "
        "this delay alone constitutes a material breach. The contract requires delivery of 5,000 sensors, and the "
        "record does not establish the total quantity delivered. Therefore, the materiality of the breach remains an "
        "issue for the Court to determine based on the evidence presented."
    )
    actual_initial = (
        "Your Honor, I respectfully request that the Court address the specific issue of whether the eighteen-day "
        "delivery delay constitutes a material breach under the terms of the Master Freight Agreement. While the "
        "record establishes that delivery was eighteen days late, the agreed facts do not support a conclusion that "
        "this delay alone constitutes a material breach. The contract requires delivery of 5,000 sensors, and the "
        "record does not establish the total quantity delivered. Additionally, the quality inspection report does "
        "not specify the date of the quality testing or whether the damage occurred before or after the delivery. "
        "Therefore, the materiality of the breach remains an issue for the Court to determine based on the evidence presented."
    )
    actual_repair = (
        '{"spoken_text":"Your Honor, I respectfully request that the Court address the specific issue of whether '
        'the eighteen-day delivery delay constitutes a material breach under the terms of the Master Freight Agreement. '
        'While the record establishes that delivery was eighteen days late, the agreed facts do not support a conclusion '
        'that this delay alone constitutes a material breach. The contract requires delivery of 5,000 sensors, and the '
        'record does not establish the total quantity delivered. Therefore, the materiality of the breach remains an '
        'issue for the Court to determine based on the evidence presented. Additionally, the record does not establish '
        'when moisture ingress occurred or that delay caused it, which further undermines the claim of causation.",'
        '"advocate_strategy":"challenge_causation","objection_raised":null,'
        '"next_recommended_speaker":"judge"}'
    )
    learner = (
        "your owner I would like to draw the quotes attention to the quality Inspection Report this document records "
        "the condition of the equipment and the failure of approximately 1200 Celsius during the quality testing "
        "other the defendant may dispute responsibility for the damage I submit that the delivery delay and the "
        "documented condition of the equipment warrant for the examination I respectfully request the code to "
        "consider the evidence when determine whether the defendants its contraction obligations"
    )
    facts = [
        "Delivery occurred on June 2, eighteen days after the agreed May 15 deadline.",
        "Upon arrival, 1,200 sensors had moisture ingress and failed quality assurance testing.",
    ]

    for raw in (actual_initial, actual_repair):
        parsed = parse_opposing_counsel_llm_response(raw, current_stage=0)
        violations = opposing_counsel_response_violations(
            parsed["spoken_text"],
            learner,
            facts,
            previous_submissions=[learner],
            case_slug="contract_breach_demo",
            stage_index=0,
            previous_counsel_responses=[prior_counsel],
            case_document_titles=[
                "Master Freight Agreement",
                "Bill of Lading and Delivery Confirmation",
                "Notice of Formal Claim",
            ],
        )
        assert "repeats a prior Opposing Counsel response instead of advancing the stage argument" in violations
        assert "concedes the Claimant's breach theory instead of advancing the Defendant's position" not in violations
    first_violations = opposing_counsel_response_violations(
        actual_initial,
        learner,
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
        previous_counsel_responses=[prior_counsel],
        case_document_titles=[
            "Master Freight Agreement",
            "Bill of Lading and Delivery Confirmation",
            "Notice of Formal Claim",
        ],
    )
    assert "attributes contents to a quality inspection report that is absent from the case dossier" in first_violations


def test_actual_qwen_output_cannot_invent_report_or_dispute_established_test_failure():
    # Captured from the first live Qwen replay after adding document-index prompt guidance.
    # It ignored that guidance, cited a nonexistent report, and recast the agreed test failure as disputed.
    actual_output = (
        "Your Honor, I respectfully request that the Court address the specific issue of whether the documented "
        "failure of approximately 1200 sensors during quality testing, as recorded in the Quality Inspection Report, "
        "warrants a determination of the defendant's breach of contract. While the record establishes the delivery "
        "delay, the failure of the sensors and its causation remain disputed. The Quality Inspection Report does not "
        "establish when the moisture ingress occurred or link it to the delay, thus the evidence does not support a "
        "conclusion that the delivery delay alone caused the damage."
    )
    violations = opposing_counsel_response_violations(
        actual_output,
        "I rely on the quality inspection report for the failed testing of 1,200 sensors.",
        [
            "Delivery occurred eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality assurance testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
        case_document_titles=[
            "Master Freight Agreement",
            "Bill of Lading and Delivery Confirmation",
            "Notice of Formal Claim",
        ],
    )
    assert "attributes contents to a quality inspection report that is absent from the case dossier" in violations
    assert "denies the established failed-quality-testing fact" in violations


def test_saved_turn_220_actual_ollama_replay_retries_without_duplicate_student_turn(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    prior_counsel = (
        "Your Honor, I respectfully request that the Court address the specific issue of whether the eighteen-day "
        "delivery delay constitutes a material breach under the terms of the Master Freight Agreement. While the "
        "record establishes that delivery was eighteen days late, the agreed facts do not support a conclusion that "
        "this delay alone constitutes a material breach. The contract requires delivery of 5,000 sensors, and the "
        "record does not establish the total quantity delivered. Therefore, the materiality of the breach remains an "
        "issue for the Court to determine based on the evidence presented."
    )
    learner = (
        "your owner I would like to draw the quotes attention to the quality Inspection Report this document records "
        "the condition of the equipment and the failure of approximately 1200 Celsius during the quality testing "
        "other the defendant may dispute responsibility for the damage I submit that the delivery delay and the "
        "documented condition of the equipment warrant for the examination I respectfully request the code to "
        "consider the evidence when determine whether the defendants its contraction obligations"
    )
    actual_first_attempt = (
        "The student's submission highlights the quality inspection report, but the agreed facts establish moisture "
        "ingress and failed testing upon arrival. I respectfully request that the court consider the agreed facts "
        "regarding the condition of the equipment and the documented condition of the equipment, which warrant "
        "examination to determine whether the defendants' contractual obligations were met."
    )
    actual_repair = (
        '{"spoken_text":"The agreed facts establish failed quality testing upon arrival, but the quality inspection '
        'report is not presented in the dossier. I request that the court identify and consider that document before '
        'addressing its contents.","objection_raised":null,"next_recommended_speaker":"judge"}'
    )
    model = SequenceLLMClient([actual_first_attempt, actual_repair])
    service = OpposingCounselService(llm_client=model)

    with SessionLocal() as db:
        user = User(
            email=f"turn220_retry_{uuid.uuid4().hex[:8]}@courtly.dev",
            password_hash="test-only",
            full_name="Turn 220 Retry Test",
            role="learner",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        session = Session(
            user_id=user.id,
            case_slug="contract_breach_demo",
            level_number=1,
            status="IN_PROGRESS",
            current_stage=0,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = session.id
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type="judge", stage_index=0,
                 text="Good morning. Counsel may make opening submissions."),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0,
                 text="Earlier learner opening about the agreed contractual delivery obligation."),
            Turn(session_id=session_id, sequence_no=3, speaker_type=SPEAKER_OPPOSING_COUNSEL, stage_index=0,
                 text=prior_counsel),
            Turn(session_id=session_id, sequence_no=4, speaker_type="judge", stage_index=0,
                 text="The next submission belongs to the Student Advocate."),
            Turn(session_id=session_id, sequence_no=5, speaker_type=SPEAKER_LEARNER, stage_index=0,
                 text=learner),
            PresentedEvidence(session_id=session_id, evidence_id="doc-1", title="Master Freight Agreement"),
            PresentedEvidence(session_id=session_id, evidence_id="doc-2", title="Bill of Lading and Delivery Confirmation"),
        ])
        db.commit()

        result = asyncio.run(service.respond(session_id, user, db, user_prompt=learner))
        turns = db.query(Turn).filter(Turn.session_id == session_id).order_by(Turn.sequence_no).all()
        assert result.text == (
            "The agreed facts establish failed quality testing upon arrival, but the quality inspection report is not "
            "presented in the dossier. I request that the court identify and consider that document before addressing its contents."
        )
        assert [turn.speaker_type for turn in turns].count(SPEAKER_LEARNER) == 2
        assert [turn.text for turn in turns if turn.speaker_type == SPEAKER_LEARNER][-1] == learner
        assert [turn.text for turn in turns if turn.speaker_type == SPEAKER_OPPOSING_COUNSEL] == [prior_counsel, result.text]
        assert turns[-1].sequence_no == 6
        retried = asyncio.run(service.respond(session_id, user, db, user_prompt=learner))
        assert retried.turn_id == result.turn_id
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
            Turn.sequence_no > 5,
        ).count() == 1

    assert model.call_count == 2
    assert "quality inspection report" in model.call_history[0][-1].content.casefold()
    assert any("identified and tendered" in message.content.casefold() for message in model.call_history[1])
    assert prior_counsel not in model.call_history[1][-1].content
    assert all(learner not in message.content for message in model.call_history[1])


def test_captured_qwen_concession_is_not_role_failure_but_quantity_pivot_is_rejected():
    # This response was persisted as turn 218. Its limited concession is valid
    # advocacy, but the unrelated quantity pivot is not responsive to the learner.
    actual_successful = (
        "Your Honor, I respectfully request that the Court address the specific issue of whether the eighteen-day "
        "delivery delay constitutes a material breach under the terms of the Master Freight Agreement. While the "
        "record establishes that delivery was eighteen days late, the agreed facts do not support a conclusion that "
        "this delay alone constitutes a material breach. The contract requires delivery of 5,000 sensors, and the "
        "record does not establish the total quantity delivered. Therefore, the materiality of the breach remains an "
        "issue for the Court to determine based on the evidence presented."
    )
    violations = opposing_counsel_response_violations(
        actual_successful,
        "The agreed deadline and delivery dates are before the Court; please assess the contractual effect.",
        [
            "Delivery occurred eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "concedes the Claimant's breach theory instead of advancing the Defendant's position" not in violations
    assert (
        "introduces an unrequested total-delivered-quantity issue instead of answering the latest submission"
        in violations
    )


def test_prompt_identifies_unlisted_quality_report_and_requires_fresh_response():
    latest = "I rely on the quality inspection report for the failed testing of 1,200 sensors."
    messages = build_opposing_counsel_prompt(
        context_str="The agreed facts record failed quality testing on arrival.",
        user_prompt=latest,
        stage_index=0,
        case_slug="contract_breach_demo",
        previous_counsel_responses=["Counsel already addressed materiality and total delivered quantity."],
        presented_evidence_summaries=["Bill of Lading and Delivery Confirmation: receiving report summary."],
        case_document_titles=[
            "Master Freight Agreement",
            "Bill of Lading and Delivery Confirmation",
            "Notice of Formal Claim",
        ],
    )
    prompt = messages[-1].content
    assert "CASE DOCUMENT INDEX" in prompt
    assert "no such report" in prompt
    assert "preserving those agreed facts" in prompt
    assert "do not repeat or lightly rephrase their sentences" in prompt
    assert "choose a different supported point" in prompt


def test_compact_early_stage_prompt_keeps_case_record_and_latest_issue_together():
    latest = "I tender the Bill of Lading and Delivery Confirmation for the delivery date only."
    messages = build_early_stage_opposing_counsel_prompt(
        case_title="Nova Systems v. Solis Logistics",
        stage_index=0,
        jurisdiction="Jurisdiction neutral",
        defendant_party="Solis Logistics Corp",
        defendant_counsel="Eleanor Davies KC",
        agreed_facts=[
            "Delivery occurred eighteen days after the agreed deadline.",
            "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
        ],
        legal_issues=["Whether the delay caused the damage."],
        document_entries=[
            "Bill of Lading and Delivery Confirmation [PRESENTED; ADMISSION NOT RECORDED]: Receiving report summary."
        ],
        prior_counsel_topics="the legal materiality of the delivery delay",
        latest_submission=latest,
    )
    assert len(messages) == 2
    assert "representing Solis Logistics Corp" in messages[0].content
    assert "AUTHORITATIVE AGREED FACTS" in messages[1].content
    assert "PRESENTED; ADMISSION NOT RECORDED" in messages[1].content
    assert "LATEST SAVED STUDENT SUBMISSION" in messages[1].content
    assert latest in messages[1].content
    assert "Answer the latest argument about the resolved document" in messages[0].content
    assert "SHARED DOCUMENT-GROUNDING CONTRACT" in messages[1].content
    assert "UNPRESENTED means the item has not been tendered" in messages[0].content
    assert "PRESENTED means presentation only and does not establish admission" in messages[0].content
    assert "do not pivot to quantity, materiality, or unrelated contract terms" in messages[0].content.casefold()


def test_compact_early_prompt_corrects_the_observed_eighty_day_claim_without_inventing_a_cause():
    messages = build_early_stage_opposing_counsel_prompt(
        case_title="Nova Systems v. Solis Logistics",
        stage_index=0,
        jurisdiction="Jurisdiction neutral",
        defendant_party="Solis Logistics Corp",
        defendant_counsel="Eleanor Davies KC",
        agreed_facts=[
            "Solis Logistics experienced logistical delays and delivered on June 2, eighteen days after the May 15 deadline."
        ],
        legal_issues=["Whether the eighteen-day delay is material."],
        document_entries=[],
        prior_counsel_topics="None.",
        latest_submission="The delivery was 80 days late and therefore a breach.",
    )
    combined = "\n".join(message.content for message in messages)
    assert "gently correct that discrepancy to the agreed eighteen-day delay" in combined
    assert "it does not say why they occurred or that they were unforeseen" in combined
    assert "do not imply that a specific remedy or penalty clause exists" in combined.casefold()
    assert "address the contractual significance of the agreed delay" in combined.casefold()


def test_materiality_validator_rejects_assertions_about_unsupplied_contract_text():
    facts = [
        "The contract required delivery by May 15, and delivery occurred on June 2, eighteen days late."
    ]
    unsupported = opposing_counsel_response_violations(
        "The contract does not specify that this delay would be a material breach or excuse performance.",
        "The delivery was 80 days late and proves a material breach.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts an unsupported absence of contractual materiality terms" in unsupported

    record_scoped = opposing_counsel_response_violations(
        "The case file does not provide the full contract text. Lateness alone does not resolve materiality.",
        "The delivery was 80 days late and proves a material breach.",
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts an unsupported absence of contractual materiality terms" not in record_scoped


def test_materiality_validator_separates_contractual_effect_from_causation():
    observed = (
        "The eighteen-day delivery delay alone does not constitute a material breach under the terms of the "
        "Master Freight Agreement. The materiality of the breach hinges on whether the delay caused the sensor damage."
    )
    violations = opposing_counsel_response_violations(
        observed,
        "The delivery was 80 days late and therefore a breach.",
        ["Delivery occurred on June 2, eighteen days after the May 15 deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts a specific contractual materiality standard not supplied in the case record" in violations
    assert "conflates contractual materiality with causation of damages" in violations

    grounded = opposing_counsel_response_violations(
        "The agreed delay is eighteen days. Its contractual significance remains for the Court; causation of damage is a separate issue.",
        "The delivery was 80 days late and therefore a breach.",
        ["Delivery occurred on June 2, eighteen days after the May 15 deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts a specific contractual materiality standard not supplied in the case record" not in grounded
    assert "conflates contractual materiality with causation of damages" not in grounded


def test_early_materiality_repair_includes_case_specific_validator_guidance(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    submission = "The delivery was 80 days late and therefore a breach."
    invalid = (
        '{"spoken_text":"The eighteen-day delivery delay is not a material breach under the terms of the '
        'Master Freight Agreement. Materiality hinges on whether the delay caused sensor damage, and the '
        'record does not state the total quantity delivered.","advocate_strategy":"dispute_materiality",'
        '"objection_raised":null,"next_recommended_speaker":"judge"}'
    )
    valid = (
        '{"spoken_text":"The agreed eighteen-day delay is established; its materiality remains for the Court, and '
        'causation and loss are separate matters for the Claimant to prove.",'
        '"advocate_strategy":"dispute_materiality","objection_raised":null,"next_recommended_speaker":"judge"}'
    )
    token, user_id, _user = register_learner("materiality_repair")
    session_id = create_session_for_user(token)
    student = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": submission},
    )
    assert student.status_code == 201
    model = SequenceLLMClient([invalid, valid])
    service = OpposingCounselService(llm_client=model)

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        response = asyncio.run(service.respond(session_id, user, db, user_prompt=submission))
        assert response.speaker_type == SPEAKER_OPPOSING_COUNSEL
        assert db.query(Turn).filter(Turn.session_id == session_id, Turn.speaker_type == SPEAKER_LEARNER).count() == 1
        assert db.query(Turn).filter(Turn.session_id == session_id, Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL).count() == 1

    repair = model.call_history[1][-1].content.casefold()
    assert "specific contractual materiality standard" in repair
    assert "correct that discrepancy" in repair
    assert model.call_count == 2


def test_opposing_counsel_guard_classifies_stage_two_reproduction_violations():
    prior_opening = (
        "The agreement required delivery by May 15, in humidity-sealed containers. "
        "Delivery on June 2 was eighteen days late, and 1,200 sensors failed quality testing at receipt. "
        "The Claimant will rely on the agreed dates and the delivery record to prove breach and damages."
    )
    first_reproduction = opposing_counsel_response_violations(
        "The Court should not treat the delivery dates as agreed. The contract does not contain a "
        "force majeure clause, and any such clause would be a material term.",
        None,
        ["The carrier delivered the consignment eighteen days past the agreed deadline."],
        case_slug="contract_breach_demo",
    )
    second_reproduction = opposing_counsel_response_violations(
        "The agreement required delivery by May 15, in humidity-sealed containers. "
        "The Defendant will highlight the force majeure clause in the Master Freight Agreement. "
        "The Claimant will rely on the agreed dates and the delivery record to prove breach and damages.",
        None,
        ["The carrier delivered the consignment eighteen days past the agreed deadline."],
        previous_submissions=[prior_opening],
        case_slug="contract_breach_demo",
    )
    assert any("late-delivery" in issue for issue in first_reproduction)
    assert any("unprovided force-majeure" in issue for issue in first_reproduction)
    assert any("unprovided force-majeure" in issue for issue in second_reproduction)
    assert any("repeats" in issue for issue in second_reproduction)


def test_opposing_counsel_guard_rejects_stage_two_unproved_causation():
    response = opposing_counsel_response_violations(
        "The failure of the sensors is attributed to moisture ingress, which occurred during transit.",
        None,
        ["Upon arrival, sensors had moisture ingress and failed testing."],
        case_slug="contract_breach_demo",
    )
    assert any("causal link" in issue for issue in response)


def test_opposing_counsel_guard_allows_explicit_denial_of_unproved_causation():
    response = (
        "The record does not establish that the severe weather caused moisture ingress or damage to the sensors. "
        "The Court should assess whether the evidence links the damage to the delivery delay."
    )

    assert opposing_counsel_response_violations(
        response,
        None,
        ["The carrier delivered the consignment eighteen days past the agreed deadline."],
        case_slug="contract_breach_demo",
    ) == []

    denied_weather_testimony = opposing_counsel_response_violations(
        "The claimant has not presented any evidence of a force-majeure event.",
        None,
        [],
        case_slug="contract_breach_demo",
    )
    assert any("weather testimony" in issue for issue in denied_weather_testimony)

    document_misattribution = opposing_counsel_response_violations(
        "The delivery record and Bill of Lading show the cargo was handed over without immediate objection.",
        None,
        [],
        case_slug="contract_breach_demo",
    )
    assert any("misattributes" in issue for issue in document_misattribution)

    party_misattribution = opposing_counsel_response_violations(
        "The claimant has not provided evidence that the cargo was handed over without immediate objection; this is a claimant witness assertion.",
        None,
        [],
        case_slug="contract_breach_demo",
    )
    assert any("rather than Defendant witness" in issue for issue in party_misattribution)


def test_qwen_stage_two_negated_witness_causation_is_not_a_false_positive():
    # Captured verbatim from the real qwen2.5:3b service response. The witness
    # attributes the delay to weather, but Counsel explicitly says that this
    # testimony does not establish what caused the moisture ingress.
    raw = (
        '{"spoken_text":"The agreed delivery date of May 15 was not met, and the '
        'eighteen-day delay is a material breach. However, Marcus Vance\'s testimony '
        'that the transit delays were caused by severe regional weather conditions '
        'does not establish what caused the moisture ingress. The Court must assess '
        'whether the record links the damage to the delay or to other factors.",'
        '"advocate_strategy":"challenge_causation","objection_raised":null,'
        '"next_recommended_speaker":"judge"}'
    )
    parsed = parse_opposing_counsel_llm_response(raw, current_stage=1)

    violations = opposing_counsel_response_violations(
        parsed["spoken_text"],
        user_prompt="The Claimant asks the Court to assess causation from the record.",
        established_facts=[
            "The carrier delivered the consignment eighteen days past the agreed deadline.",
            "The Claimant gave notice within forty-eight hours of delivery.",
        ],
        case_slug="contract_breach_demo",
        stage_index=1,
    )

    assert "asserts an unestablished causal link for the moisture damage" not in violations
    assert any("concedes the Claimant's breach theory" in issue for issue in violations)


def test_qwen_negated_causation_guard_still_rejects_separate_affirmative_cause():
    response = (
        "The testimony does not establish what caused the moisture ingress. "
        "Weather caused the moisture ingress."
    )

    violations = opposing_counsel_response_violations(
        response,
        None,
        ["Delivery occurred eighteen days after the deadline."],
        case_slug="contract_breach_demo",
        stage_index=2,
    )

    assert any("unestablished causal link" in issue for issue in violations)


def test_qwen_preliminary_hallucinated_terms_and_alternative_cause_are_rejected():
    # Captured verbatim from real qwen2.5:3b preliminary-stage inference.
    response = (
        "The contract required Solis Logistics to deliver the consignment within a "
        "reasonable timeframe, and the eighteen-day delay falls outside any reasonable "
        "expectation. However, the Defendant maintains that the carrier acted in good "
        "faith, adhering to the force majeure clause due to severe regional weather "
        "conditions. The record does not support a finding of causation between the "
        "delay and the moisture ingress. The Defendant also disputes the extent of loss, "
        "arguing that the damage was not solely caused by the delay but also by the "
        "inherent risk of cargo damage during transit."
    )

    violations = opposing_counsel_response_violations(
        response,
        None,
        ["The carrier delivered the consignment eighteen days past the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=0,
    )

    assert any("unprovided force-majeure" in issue for issue in violations)
    assert any("reasonable-time delivery term" in issue for issue in violations)
    assert any("unsupported alternative cause" in issue for issue in violations)


def test_previously_persisted_stage_two_counsel_output_is_not_mistaken_for_valid_success():
    # This was stored by the earlier live runtime as a successful Stage 2
    # response. Under the current case record it contradicts the fixed dates
    # and invents two contract terms, so it must remain rejectable.
    response = (
        "The written agreement indeed set May 15 for delivery in humidity-sealed containers, "
        "but the delivery occurred on June 2, 2025. However, the contract also stipulates "
        "that Solis Logistics Corp is required to maintain the cargo in an agreed environmental "
        "condition during transit. The delivery was made within the agreed timeframe, and the "
        "cargo was handed over to the warehouse staff without immediate objection. The moisture "
        "damage was only discovered upon arrival and inspection, which occurred within the "
        "forty-eight-hour notice period provided in the contract. Therefore, the breach of "
        "contract lies in the failure to mitigate the damage upon receipt, not the delay itself."
    )

    violations = opposing_counsel_response_violations(
        response,
        None,
        ["The carrier delivered the consignment eighteen days past the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=1,
    )

    assert any("late-delivery" in issue for issue in violations)
    assert any("cargo-maintenance contract term" in issue for issue in violations)
    assert any("contractual notice period" in issue for issue in violations)


def test_qwen_preliminary_response_cannot_deny_damage_or_rely_on_unpresented_records():
    # Captured from real qwen2.5:3b service inference after the first prompt
    # tightening. It treated arrival damage as disputed and relied on a bundle
    # document before the session had presented it.
    response = (
        "The Defendant also disputes the Claimant's claim that the cargo suffered moisture ingress "
        "and damage during transit. The Defendant's case is based on the evidence of the Bill of "
        "Lading and the moisture damage report, which do not support the Claimant's allegations of "
        "moisture ingress or damage."
    )

    violations = opposing_counsel_response_violations(
        response,
        None,
        [
            "Upon arrival, 1,200 optical sensors were found to have suffered moisture ingress and failed quality assurance testing."
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
        unpresented_document_titles=["Bill of Lading and Delivery Confirmation"],
    )

    assert any("established moisture-ingress" in issue for issue in violations)
    assert any("report absent" in issue for issue in violations)
    assert any("unpresented document" in issue for issue in violations)


def test_qwen_handover_inference_is_flagged_but_witness_attribution_is_allowed():
    unsupported_inference = (
        "The Defendant maintains that the cargo was handed over to the warehouse staff without "
        "immediate objection, indicating that the carrier did not have reason to suspect damage "
        "at the time of delivery."
    )
    violations = opposing_counsel_response_violations(
        unsupported_inference,
        None,
        ["Delivery occurred eighteen days after the deadline."],
        case_slug="contract_breach_demo",
        stage_index=1,
    )
    assert any("handover assertion" in issue for issue in violations)

    inference_after_handover = (
        "The cargo was handed over without immediate objection, so the carrier had no knowledge of ingress."
    )
    assert any(
        "handover assertion" in issue
        for issue in opposing_counsel_response_violations(
            inference_after_handover,
            None,
            [],
            case_slug="contract_breach_demo",
            stage_index=4,
        )
    )

    explicit_rejection = (
        "The Court should not infer from the asserted handover that the carrier knew nothing of damage "
        "or that container conditions were compliant."
    )
    assert not any(
        "handover assertion" in issue
        for issue in opposing_counsel_response_violations(
            explicit_rejection,
            None,
            [],
            case_slug="contract_breach_demo",
            stage_index=4,
        )
    )

    attributed_testimony = (
        "Marcus Vance testified that the transit delay was due to severe regional weather. "
        "The weight of that testimony may support the Defendant's explanation for delay. "
        "His account does not establish what caused the moisture ingress."
    )
    assert opposing_counsel_response_violations(
        attributed_testimony,
        None,
        ["Delivery occurred eighteen days after the deadline."],
        case_slug="contract_breach_demo",
        stage_index=2,
    ) == []

    unattributed_weather_claim = (
        "The delay was caused by severe regional weather beyond the carrier's control."
    )
    assert any(
        "without attributing" in issue
        for issue in opposing_counsel_response_violations(
            unattributed_weather_claim,
            None,
            ["Delivery occurred eighteen days after the deadline."],
            case_slug="contract_breach_demo",
            stage_index=0,
        )
    )


def test_actual_browser_closing_response_rejects_weather_as_automatic_excuse():
    # Captured from the completed live browser transcript. The response
    # converts the witness's weather account into a conclusion that no breach
    # occurred, although the case supplies no contractual excuse term.
    actual_browser_response = (
        "Your Honour, the agreed delivery deadline was May 15, yet the shipment arrived on June 2, "
        "eighteen days late. However, the Claimant must prove causation and the amount of loss from "
        "the record. The Defendant disputes the legal effect of the delay and whether it caused the "
        "damage. The witness account of Mr. Vance indicates that the transit delays were caused by "
        "severe regional weather conditions beyond reasonable control. This testimony suggests that "
        "the carrier did not have control over the weather and thus did not breach the contract due "
        "to the delay. The Claimant must also demonstrate that the moisture ingress and damage "
        "occurred as a direct result of the delay, which the record does not support."
    )
    violations = opposing_counsel_response_violations(
        actual_browser_response,
        None,
        [
            "Solis Logistics delivered on June 2, 2025, eighteen days past the agreed deadline.",
            "Upon arrival, 1,200 optical sensors were found to have suffered moisture ingress and failed quality assurance testing.",
        ],
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert any("automatically excusing late delivery" in issue for issue in violations)

    grounded_argument = (
        "Mr. Vance attributes the delay to severe weather. That is a witness account, and without a "
        "supplied contract term it does not itself establish an excuse or resolve the legal effect of "
        "late delivery. The Court should assess its weight and the evidence of causation and loss."
    )
    assert opposing_counsel_response_violations(
        grounded_argument,
        None,
        ["Solis Logistics delivered eighteen days past the agreed deadline."],
        case_slug="contract_breach_demo",
        stage_index=4,
    ) == []


def test_live_closing_response_does_not_turn_weather_or_missing_records_into_facts():
    # Captured from the fresh real-browser Level 1 run. The witness statement
    # supports weather as Marcus's explanation for the transit delay, but not
    # weather as the cause of moisture damage or a post-delivery weather event.
    actual_response = (
        "Your Honour, the record establishes that the delivery was eighteen days late, but the "
        "Claimant must also prove that this delay caused the moisture damage found on arrival. "
        "The Defendant disputes the causal link. The witness testimony indicates visible moisture "
        "on the container seals, but it does not establish that the moisture ingress occurred during "
        "transit. The Defendant submits that the weight of the evidence, including the absence of "
        "contemporaneous records of humidity conditions, supports the conclusion that the moisture "
        "damage was likely caused by the severe regional weather conditions that occurred after the "
        "delivery date. The Defendant also challenges the Claimant's assertion of causation, arguing "
        "that the agreed facts do not support a finding that the carrier breached the contract terms "
        "by failing to maintain agreed environmental protections during transit."
    )
    facts = [
        "Solis Logistics delivered on June 2, 2025, eighteen days past the agreed deadline.",
        "Upon arrival, 1,200 optical sensors suffered moisture ingress and failed quality assurance testing.",
        "Marcus Vance's witness statement attributes transit delays to severe regional weather conditions.",
    ]

    violations = opposing_counsel_response_violations(
        actual_response,
        None,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    )

    assert any("weather testimony as establishing a cause" in issue for issue in violations)
    assert any("absence of contemporaneous environmental records" in issue for issue in violations)

    bounded_argument = (
        "Marcus Vance attributes the transit delay to severe regional weather. That account does not "
        "establish what caused the moisture damage, and the Court should assess its weight alongside "
        "the agreed facts and the evidence of causation and loss."
    )
    assert opposing_counsel_response_violations(
        bounded_argument,
        None,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    ) == []


def test_live_closing_response_and_invalid_repair_are_not_persisted(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    raw_response = (
        '{"spoken_text":"The Defendant submits that the weight of the evidence, including the '
        'absence of contemporaneous records of humidity conditions, supports the conclusion that '
        'the moisture damage was likely caused by severe regional weather conditions that occurred '
        'after the delivery date.","advocate_strategy":"challenge_causation",'
        '"objection_raised":null,"next_recommended_speaker":"learner"}'
    )
    sequence_client = SequenceLLMClient([raw_response, raw_response, raw_response])
    with SessionLocal() as db:
        user = User(
            email=f"weather_guard_{uuid.uuid4().hex[:8]}@courtly.dev",
            password_hash="test-only",
            full_name="Counsel Guard Test",
            role="learner",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        session = Session(
            user_id=user.id,
            case_slug="contract_breach_demo",
            level_number=1,
            status="IN_PROGRESS",
            current_stage=4,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = session.id

        recovered = asyncio.run(
            OpposingCounselService(llm_client=sequence_client).respond(
                session_id,
                user,
                db,
                user_prompt="Please address causation and loss.",
            )
        )
        assert recovered.generation_source == "deterministic_recovery"
        assert "severe regional weather" not in recovered.text.casefold()
        assert "contemporaneous records" not in recovered.text.casefold()
        assert sequence_client.call_count == 3
        repair_instruction = sequence_client.call_history[-1][-1].content
        assert "weather testimony as establishing a cause" in repair_instruction
        assert "absence of contemporaneous environmental records" in repair_instruction
        recovered_turn = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
        ).one()
        assert recovered_turn.generation_source == "deterministic_recovery"
        assert recovered_turn.text == recovered.text


def test_actual_browser_stage_zero_qwen_response_is_rejected_for_factual_violations():
    # Captured verbatim from the real browser response. It was incorrectly
    # persisted despite conceding breach, inventing a clause and cause, and
    # treating a scheduled witness as already examined.
    response = (
        "May it please the Court. The agreed facts establish that the consignment was delivered "
        "eighteen days after the stipulated delivery date, which constitutes a material breach "
        "under the terms of the Master Freight Agreement. However, the Defendant contests that "
        "this delay was due to circumstances beyond Solis Logistics Corp's control, specifically "
        "severe regional weather conditions as testified by Marcus Vance. The Defendant maintains "
        "that these conditions were unforeseeable and beyond the reasonable control of Solis "
        "Logistics Corp, thereby invoking the force majeure clause. The Defendant also disputes "
        "the causation of the moisture ingress and damage to the cargo, asserting that the failure "
        "of the humidity-sealed containers was the primary cause. Furthermore, the Defendant argues "
        "that the Claimant did not fulfill its duty to promptly inspect and mitigate the damage "
        "upon receipt of the non-conforming goods. The agreed facts do not support a finding of "
        "material breach, as the delay was due to force majeure and not due to any fault of Solis Logistics Corp."
    )

    violations = opposing_counsel_response_violations(
        response,
        "May it please the Court. I appear for the Claimant, Nova Systems Ltd. The agreed issues concern the eighteen-day delay, the moisture damage found on arrival, and the resulting loss.",
        [
            "The contract required delivery by May 15, 2025, in humidity-sealed containers.",
            "Solis Logistics delivered on June 2, 2025, eighteen days past the agreed deadline.",
            "Upon arrival, sensors had moisture ingress and failed quality assurance testing.",
            "The case dossier includes Marcus Vance's anticipated witness statement, not testimony already given.",
        ],
        case_slug="contract_breach_demo",
        stage_index=0,
        unpresented_document_titles=["Master Freight Agreement", "Bill of Lading and Delivery Confirmation"],
    )

    assert any("concedes" in issue for issue in violations)
    assert any("contradicts itself" in issue for issue in violations)
    assert any("force-majeure contract term" in issue for issue in violations)
    assert any("alternative cause" in issue for issue in violations)
    assert any("inspect or mitigate" in issue for issue in violations)
    assert any("before examination" in issue for issue in violations)


def test_actual_qwen_service_outputs_are_gated_by_procedural_stage():
    # Captured local Ollama outputs: the preliminary response is accepted, but
    # the opening response incorrectly describes the scheduled witness as
    # already examined, so it must not pass until the direct-examination stage.
    captured_outputs = [
        (
            0,
            (
                "Your Honour, the Claimant is ready to proceed. The agreed delivery dates are settled; "
                "causation and the extent of loss remain for the Court to assess from the record."
            ),
            '{"spoken_text":"Your Honour, the agreed delivery deadline and the eighteen-day lateness are settled facts. However, the weight of the evidence supports a finding that the delay was caused by severe regional weather conditions beyond Solis Logistics Corp\'s control. The weather explanation provided by Marcus Vance is a witness assertion and does not establish causation. The agreed facts do not support an inference that Solis Logistics Corp was aware of or failed to maintain the agreed environmental protections during transit. The failure to meet the humidity-sealed container requirement is not established by the record. Therefore, the eighteen-day delay does not constitute a material breach under the terms of the Master Freight Agreement. The extent of loss must be assessed based on the evidence presented, and I will challenge any assertions of causation and proven loss without conceding material breach.","advocate_strategy":"challenge_delayed_notice","objection_raised":null,"next_recommended_speaker":"judge"}',
        ),
        (
            1,
            (
                "The agreement required delivery by May 15, and delivery occurred June 2, eighteen days later. "
                "The Claimant asks the Court to consider what the record establishes about causation and proven loss."
            ),
            '{"spoken_text":"Your Honour, the agreed eighteen-day late delivery does not establish a material breach. The causation of moisture ingress remains unproven. Marcus Vance testimony about severe weather does not establish what caused the moisture ingress. Therefore, the Court must assess whether the record links the damage to the delay.","advocate_strategy":"challenge_causation","objection_raised":null,"next_recommended_speaker":"learner"}',
        ),
    ]
    facts = [
        "On March 1, 2025, Nova Systems and Solis Logistics executed a Master Freight Agreement for commercial component deliveries.",
        "The contract required Solis Logistics to deliver 5,000 optical sensors to Nova Systems' assembly facility in humidity-sealed containers by May 15, 2025.",
        "Solis Logistics experienced logistical delays and delivered the consignment on June 2, 2025, eighteen days past the agreed deadline.",
        "Upon arrival, 1,200 optical sensors were found to have suffered moisture ingress and failed quality assurance testing.",
        "Nova Systems notified Solis Logistics of the damaged goods within forty-eight hours of delivery.",
    ]
    earlier_submission = captured_outputs[0][1]

    for stage, submission, raw in captured_outputs:
        parsed = parse_opposing_counsel_llm_response(raw, current_stage=stage)
        violations = opposing_counsel_response_violations(
            parsed["spoken_text"],
            submission,
            facts,
            previous_submissions=([earlier_submission, submission] if stage else [submission]),
            case_slug="contract_breach_demo",
            stage_index=stage,
            unpresented_document_titles=[
                "Master Freight Agreement",
                "Bill of Lading and Delivery Confirmation",
                "Notice of Formal Claim",
            ],
        )
        if stage == 0:
            assert (
                "introduces an unrequested materiality issue instead of answering the latest submission"
                in violations
            )
        else:
            assert any("before examination" in issue for issue in violations)


def test_stage_four_ollama_reproductions_keep_real_factual_violation_and_avoid_negation_false_positive():
    # Captured from the actual Stage 4 OpposingCounselService -> Ollama
    # reproduction using session 6's learner submission and isolated DB clone.
    learner_submission = (
        "The agreed facts establish delivery eighteen days after the contractual deadline and "
        "moisture damage on arrival, with notice within forty-eight hours. The delay is established; "
        "its materiality and the claimed loss should be assessed on the evidence. The record does not "
        "establish the shipment's humidity conditions in transit or that weather caused the moisture damage. "
        "The Court should distinguish the testimony about delay from proof of cargo causation and limit "
        "any award to loss supported by evidence."
    )
    actual_initial = (
        "Your Honour, the agreed facts establish that the shipment arrived eighteen days late, and "
        "1,200 sensors had moisture ingress and failed quality testing. However, the record does not "
        "support a conclusion that the delay caused the moisture damage. The Defendant disputes the "
        "Claimant's assertion that the delay alone constitutes a material breach. The contract did not "
        "specify humidity-sealed containers, and the record does not establish whether this requirement "
        "was met or breached. The Defendant also contests the Claimant's claim that the carrier failed "
        "to maintain agreed environmental protections during transit. The Court should distinguish the "
        "agreed facts from the need to establish causation and the specific terms of the contract. The "
        "agreed facts do not support a finding that the cargo conditions were compliant or that the "
        "carrier knew nothing of the damage upon delivery."
    )
    actual_repair = (
        "Your Honour, the agreed facts establish that the shipment arrived eighteen days late and that "
        "1,200 sensors had moisture ingress and failed quality testing. However, the record does not "
        "support a conclusion that the delay alone constitutes a material breach. The contract did not "
        "specify humidity-sealed containers, and the record does not establish whether this requirement "
        "was met or breached. The Defendant contests the Claimant's claim that the carrier failed to "
        "maintain agreed environmental protections during transit. The Court should distinguish the "
        "agreed facts from the need to establish causation and the specific terms of the contract. The "
        "agreed facts do not support a finding that the cargo conditions were compliant or that the "
        "carrier knew nothing of the damage upon delivery."
    )
    actual_initial_from_full_service = (
        "Your Honour, the agreed facts establish that the shipment arrived eighteen days late, but the "
        "materiality of the delay hinges on whether it was a material breach under the contract. The "
        "record does not support a conclusion that the late delivery was a material breach. The Defendant "
        "disputes the Claimant's assertion that the delay caused the moisture damage. The agreed facts show "
        "that the sensors arrived with visible moisture damage, but the record does not establish that the "
        "delay caused the ingress of moisture. The Defendant will argue that the delay was due to severe "
        "regional weather conditions, which were beyond the control of Solis Logistics. The Court should "
        "distinguish the testimony about delay from proof of cargo causation and limit any award to loss "
        "supported by evidence."
    )
    facts = [
        "The contract required delivery in humidity-sealed containers by May 15, 2025.",
        "Delivery occurred June 2, 2025, eighteen days late.",
        "Upon arrival, 1,200 sensors had moisture ingress and failed quality assurance testing.",
        "Notice followed within forty-eight hours.",
    ]

    for output in (actual_initial, actual_repair):
        violations = opposing_counsel_response_violations(
            output,
            learner_submission,
            facts,
            case_slug="contract_breach_demo",
            stage_index=4,
        )
        assert "denies the agreed humidity-sealed container requirement" in violations
        assert "concedes the Claimant's breach theory instead of advancing the Defendant's position" not in violations
        assert "contradicts itself about whether a material breach is established" not in violations
        assert "repeats or closely paraphrases the student's submission" not in violations

    service_output_violations = opposing_counsel_response_violations(
        actual_initial_from_full_service,
        learner_submission,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert "denies the established moisture-ingress and damage facts" not in service_output_violations
    assert "asserts an unestablished causal link for the moisture damage" not in service_output_violations
    assert "states weather caused the delivery delay without attributing it to the Defendant witness" in service_output_violations
    assert "repeats or closely paraphrases the student's submission" in service_output_violations
    assert "infers carrier knowledge or compliant cargo conditions from the witness's handover assertion" not in service_output_violations

    captured_service_response = (
        "Your Honour, the delivery of the consignment was eighteen days late, and the moisture ingress "
        "and failed quality assurance testing upon arrival are established facts. However, the record does "
        "not establish when the moisture ingress occurred, nor does it prove that the delay caused the "
        "damage. The weight of the evidence suggests that the carrier failed to maintain agreed "
        "environmental protections during transit, resulting in cargo damage. The amount of loss must be "
        "assessed based on the proven facts."
    )
    captured_violations = opposing_counsel_response_violations(
        captured_service_response,
        learner_submission,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert any("failed to maintain environmental protections" in issue for issue in captured_violations)

    accepted_live_service_response = (
        "Your Honour, the delivery was eighteen days late, and the sensors arrived with visible moisture "
        "damage. However, the record does not establish when the ingress occurred, nor does it prove that "
        "the delay caused the damage. The contract required humidity-sealed containers, but the record "
        "does not confirm compliance. The weight of the evidence does not support a finding that the "
        "carrier failed to maintain agreed environmental protections. Therefore, the late delivery alone "
        "does not establish a material breach or causation of the damage."
    )
    assert opposing_counsel_response_violations(
        accepted_live_service_response,
        learner_submission,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    ) == []

    valid_distinct_response = (
        "Your Honour, the agreed humidity-sealed container requirement is not disputed. The record "
        "confirms late arrival and moisture ingress on arrival, but does not establish when that ingress "
        "occurred or connect it to the delay. The Defendant asks the Court to limit any award to loss "
        "proved by the evidence."
    )
    valid_violations = opposing_counsel_response_violations(
        valid_distinct_response,
        learner_submission,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert "denies the agreed humidity-sealed container requirement" not in valid_violations
    assert "repeats or closely paraphrases the student's submission" not in valid_violations


def test_counsel_repetition_guard_still_rejects_substantive_learner_copy():
    learner = (
        "Your Honour, the agreement required delivery of 5,000 sensors by May 15 in humidity-sealed "
        "containers. Solis delivered on June 2, eighteen days late, and 1,200 sensors had moisture "
        "ingress and failed quality testing. We ask the Court to find the delay caused all claimed losses."
    )
    copied = (
        "Your Honour, the agreement required delivery of 5,000 sensors by May 15 in humidity-sealed "
        "containers. Solis delivered on June 2, eighteen days late, and 1,200 sensors had moisture "
        "ingress and failed quality testing. The Defendant disputes the remaining claim."
    )
    violations = opposing_counsel_response_violations(
        copied,
        learner,
        [],
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert "repeats or closely paraphrases the student's submission" in violations


def test_counsel_allows_captured_qwen_fact_recap_with_distinct_causation_argument():
    """Captured Stage 0 Qwen outputs repeat a fact-only sentence, then add a distinct defense point."""
    learner = (
        "Your Honour, the agreed facts establish that delivery occurred on June 2, eighteen days after the "
        "May 15 deadline, and that 1,200 sensors had moisture ingress and failed quality testing on arrival. "
        "Nova contends these matters breached the agreement, while causation and loss remain for proof."
    )
    facts = [
        "The contract required delivery of 5,000 optical sensors by May 15, 2025.",
        "Solis Logistics delivered the consignment on June 2, 2025, eighteen days past the agreed deadline.",
        "Upon arrival, 1,200 optical sensors suffered moisture ingress and failed quality assurance testing.",
    ]
    captured_qwen_spoken_texts = [
        (
            "Your Honour, the agreed facts establish that delivery occurred on June 2, eighteen days after the "
            "May 15 deadline, and that 1,200 sensors had moisture ingress and failed quality testing on arrival. "
            "However, the agreed facts do not establish when the moisture ingress occurred or that lateness "
            "caused it; the Claimant must prove causation."
        ),
        (
            "Your Honour, the agreed facts establish that delivery occurred on June 2, eighteen days after the "
            "May 15 deadline, and that 1,200 sensors had moisture ingress and failed quality testing on arrival. "
            "However, the agreed facts do not establish causation; the Claimant must prove that the late delivery "
            "caused the moisture ingress and subsequent damage."
        ),
    ]

    for spoken_text in captured_qwen_spoken_texts:
        parsed = parse_opposing_counsel_llm_response(
            json.dumps(
                {
                    "spoken_text": spoken_text,
                    "advocate_strategy": "challenge_lateness_causation",
                    "objection_raised": None,
                    "next_recommended_speaker": "judge",
                }
            ),
            0,
        )
        violations = opposing_counsel_response_violations(
            parsed["spoken_text"],
            learner,
            facts,
            previous_submissions=[learner],
            case_slug="contract_breach_demo",
            stage_index=0,
        )
        assert violations == []

    # The adjusted fact-only comparison must continue to catch a copied legal
    # position, even when accurate case facts are also repeated.
    copied_argument = (
        captured_qwen_spoken_texts[0]
        + " Nova contends these matters breached the agreement, while causation and loss remain for proof."
    )
    copied_violations = opposing_counsel_response_violations(
        copied_argument,
        learner,
        facts,
        previous_submissions=[learner],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "repeats or closely paraphrases the student's submission" in copied_violations
    assert "asserts an unestablished causal link for the moisture damage" not in copied_violations


def test_counsel_rejects_captured_qwen_recap_that_conflates_affected_and_delivered_quantity():
    # Captured from an actual Qwen service attempt. The case says 5,000 sensors
    # were to be delivered and 1,200 were affected. Echoing the learner's
    # compressed wording repeats the submission and can imply only 1,200 were delivered.
    learner = (
        "Your Honour, this matter concerns 1,200 sensors delivered on June 2, eighteen days after the May 15 date. "
        "The receiving process recorded moisture ingress and the units failed quality testing. We ask the Court to "
        "consider the delivery record and arrival condition while leaving causation and loss for proof."
    )
    captured_qwen_output = (
        "Your Honour, this matter concerns 1,200 sensors delivered on June 2, eighteen days after the May 15 date. "
        "The receiving process recorded moisture ingress and the units failed quality testing. While we acknowledge "
        "the late delivery, we contest the materiality of this breach. The record does not establish causation between "
        "the delay and the ingress, nor does it prove the loss with certainty."
    )
    facts = [
        "The contract required Solis Logistics to deliver 5,000 optical sensors by May 15, 2025.",
        "Solis Logistics delivered the consignment on June 2, 2025, eighteen days past the agreed deadline.",
        "Upon arrival, 1,200 optical sensors suffered moisture ingress and failed quality assurance testing.",
    ]
    violations = opposing_counsel_response_violations(
        captured_qwen_output,
        learner,
        facts,
        previous_submissions=[learner],
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "repeats or closely paraphrases the student's submission" in violations


def test_counsel_rejects_unestablished_short_delivery_and_allows_uncertainty():
    facts = [
        "The contract required Solis Logistics to deliver 5,000 optical sensors by May 15, 2025.",
        "Solis Logistics delivered the consignment on June 2, 2025, eighteen days past the agreed deadline.",
        "Upon arrival, 1,200 optical sensors suffered moisture ingress and failed quality assurance testing.",
    ]
    short_delivery = opposing_counsel_response_violations(
        "The breach lies in the failure to deliver the full quantity of sensors.",
        None,
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    uncertain_quantity = opposing_counsel_response_violations(
        "The record does not establish a short delivery or how many units were delivered.",
        None,
        facts,
        case_slug="contract_breach_demo",
        stage_index=0,
    )
    assert "asserts an unestablished short delivery or quantity shortfall" in short_delivery
    assert "asserts an unestablished short delivery or quantity shortfall" not in uncertain_quantity


def test_stage_four_counsel_prompt_includes_exact_learner_wording_for_relevant_response():
    learner_closing = (
        "The Court should distinguish the testimony about delay from proof of cargo causation and limit "
        "any award to loss supported by evidence."
    )
    messages = build_opposing_counsel_prompt(
        context_str=f"STAGE 4 LEARNER: {learner_closing}\nESTABLISHED CASE FACTS: delivery late; sensors damaged.",
        user_prompt=learner_closing,
        stage_index=4,
        case_slug="contract_breach_demo",
        user_prompt_in_context=True,
        learner_submissions_to_redact=[learner_closing],
    )
    prompt_text = "\n".join(message.content for message in messages)

    assert prompt_text.count(learner_closing) == 2
    assert "exact wording omitted" not in prompt_text
    assert "without copying or closely paraphrasing" in prompt_text
    assert "1,200 sensors had moisture ingress" in prompt_text
    assert "Do not state that ingress occurred during transit" in prompt_text
    assert "the delay impacted or changed the sensor condition" in prompt_text


def test_stage_four_guard_rejects_unsupported_environmental_failure_but_allows_a_negated_inference():
    facts = [
        "The contract required humidity-sealed containers.",
        "Upon arrival, 1,200 sensors had moisture ingress and failed quality testing.",
    ]
    unsupported = (
        "The weight of the evidence suggests the carrier failed to maintain agreed environmental "
        "protections during transit, resulting in cargo damage."
    )
    unsupported_issues = opposing_counsel_response_violations(
        unsupported,
        None,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert any("failed to maintain environmental protections" in issue for issue in unsupported_issues)

    negated = (
        "The agreed facts do not support an inference that the carrier failed to maintain the agreed "
        "environmental protections during transit."
    )
    negated_issues = opposing_counsel_response_violations(
        negated,
        None,
        facts,
        case_slug="contract_breach_demo",
        stage_index=4,
    )
    assert not any("failed to maintain environmental protections" in issue for issue in negated_issues)


def test_stage_four_captured_unsupported_inference_is_rejected_without_persistence():
    token, _user_id, user = register_learner("stage4_environmental_reject")
    session_id = create_session_for_user(token)
    with SessionLocal() as setup_db:
        session = setup_db.get(Session, session_id)
        session.current_stage = 4
        setup_db.commit()
    captured = (
        '{"spoken_text":"Your Honour, the delivery of the consignment was eighteen days late, and the '
        'moisture ingress and failed quality assurance testing upon arrival are established facts. However, '
        'the record does not establish when the moisture ingress occurred, nor does it prove that the delay '
        'caused the damage. The weight of the evidence suggests that the carrier failed to maintain agreed '
        'environmental protections during transit, resulting in cargo damage. The amount of loss must be '
        'assessed based on the proven facts.","advocate_strategy":"challenge_causation",'
        '"objection_raised":null,"next_recommended_speaker":"judge"}'
    )
    client_sequence = SequenceLLMClient([captured, captured, captured])
    service = OpposingCounselService(llm_client=client_sequence)

    with SessionLocal() as db:
        recovered = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                user_prompt="Address causation and prove the loss.",
            )
        )
        assert recovered.generation_source == "deterministic_recovery"
        assert "failed to maintain agreed environmental protections" not in recovered.text.casefold()
        recovered_turn = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
            Turn.stage_index == 4,
        ).one()
        assert recovered_turn.text == recovered.text
        assert client_sequence.call_count == 3


@pytest.fixture(autouse=True)
def setup_test_environment():
    """Ensure database has seeded cases/levels and clear rate limits before each test."""
    seed()
    clear_all_rate_limits()
    yield
    clear_all_rate_limits()


def register_learner(prefix: str = "opp_counsel_test") -> tuple[str, int, User]:
    """Helper to register and login a learner, returning (token, user_id, user_instance)."""
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.dev"
    password = "StrongPassword123!"
    full_name = f"Counsel {prefix.capitalize()}"
    reg_res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert reg_res.status_code == 201
    user_id = reg_res.json()["id"]

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user._jwt_claims = payload
        user.token_payload = payload
        return token, user_id, user


def create_session_for_user(token: str, case_slug: str = "contract-breach-demo") -> int:
    """Helper to create a session."""
    res = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_slug": case_slug},
    )
    assert res.status_code == 201
    return res.json()["id"]


def create_guest(case_slug: str = "contract_breach_demo") -> dict:
    """Helper to create a guest session."""
    res = client.post("/api/v1/auth/guest", json={"case_slug": case_slug})
    assert res.status_code == 201
    return res.json()


# ===========================================================================
# 1. Normal Opposing Counsel Response
# ===========================================================================

def test_normal_opposing_counsel_response():
    """Opposing Counsel responds to student submission via API endpoint."""
    token, _user_id, _user = register_learner("norm")
    session_id = create_session_for_user(token)

    # Student posts initial turn
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Claimant asserts that the 18-day delay was an uncured material breach."},
    )

    # Opposing counsel responds
    res = client.post(
        f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": None},
    )
    assert res.status_code == 200
    data = res.json()

    assert data["session_id"] == session_id
    assert data["speaker_type"] == SPEAKER_OPPOSING_COUNSEL
    assert data["sequence_no"] == 2
    assert data["stage_index"] == 0
    assert len(data["text"]) > 0

    # Verify transcript contains both turns
    transcript_res = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert transcript_res.status_code == 200
    transcript = transcript_res.json()
    assert len(transcript) == 2
    assert transcript[0]["speaker_type"] == SPEAKER_LEARNER
    assert transcript[1]["speaker_type"] == SPEAKER_OPPOSING_COUNSEL


# ===========================================================================
# 2. Stage-Aware Responses Across All Six Stages
# ===========================================================================

def test_stage_aware_responses_across_all_stages():
    """Opposing counsel responds in context for stages 0 through 5."""
    token, _user_id, user = register_learner("stages")
    session_id = create_session_for_user(token)

    stage_responses = [
        '{"spoken_text":"Your Honour, the Defendant disputes that lateness alone resolves material breach. The Claimant must prove causation and the amount of loss.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
        '{"spoken_text":"Your Honour, the Claimant must prove that the late delivery amounted to a material breach and that the delay caused the moisture damage. The Defendant asks the Court to assess those issues and the amount of loss from the evidence; lateness and damage on arrival do not alone establish that causal link.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
        '{"spoken_text":"The Defendant asks the Court to require proof connecting the delay with the claimed moisture damage. The record should also establish the amount of loss.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
        '{"spoken_text":"The Defendant submits that witness answers should be assessed according to what each witness personally observed. The Claimant must still establish the causal link to the claimed loss.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
        '{"spoken_text":"Your Honour, late delivery does not by itself establish the legal effect of the agreement. The Claimant must prove causation and the amount of loss from the record.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
        '{"spoken_text":"The Defendant respectfully submits that breach and causation must be decided from the evidence. Any award should be limited to loss the Claimant proves.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
    ]
    mock_llm = SequenceLLMClient(stage_responses)
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        session = db.get(Session, session_id)
        for stage_idx in range(6):
            session.current_stage = stage_idx
            db.commit()

            resp = asyncio.run(service.respond(session_id, user, db))
            assert resp.stage_index == stage_idx
            assert resp.speaker_type == SPEAKER_OPPOSING_COUNSEL

            last_prompt = mock_llm.call_history[-1][1].content
            assert f"[{stage_idx}]" in last_prompt or f"STAGE {stage_idx}" in last_prompt


# ===========================================================================
# 3. Challenging Unsupported Student Arguments
# ===========================================================================

def test_challenging_unsupported_student_arguments():
    """Opposing counsel prompt instructs advocate to challenge student assertions."""
    token, _user_id, user = register_learner("challenge")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "The Claimant has failed to establish that the delay caused the moisture damage.", "advocate_strategy": "dispute_causation", "objection_raised": null, "next_recommended_speaker": "learner"}'
    )
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        resp = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                user_prompt="Solis is entirely liable for all damaged sensors and business disruption.",
            )
        )

    assert "Claimant has failed to establish" in resp.text
    system_prompt = mock_llm.call_history[0][0].content
    assert "Challenge unsupported arguments firmly" in system_prompt


# ===========================================================================
# 4. Correct Use of Admitted Evidence
# ===========================================================================

def test_correct_use_of_admitted_evidence():
    """Presented evidence is not mislabeled as judicially admitted."""
    token, _user_id, user = register_learner("admitted_ev")
    session_id = create_session_for_user(token)

    # Present doc-1
    client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    user_prompt = mock_llm.call_history[-1][1].content
    assert "-- PRESENTED IN COURTROOM (JUDICIAL ADMISSION STATUS NOT RECORDED) --" in user_prompt
    assert "[PRESENTED; ADMISSION NOT RECORDED] ID: doc-1" in user_prompt


# ===========================================================================
# 5. Handling of Unpresented Evidence
# ===========================================================================

def test_handling_of_unpresented_evidence():
    """Prompt strictly prohibits Opposing Counsel from treating unpresented exhibits as admitted."""
    token, _user_id, user = register_learner("unpres_ev")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "Documents marked [PRESENTED; ADMISSION NOT RECORDED] were presented" in system_prompt
    assert "Documents marked [UNPRESENTED] were not presented" in system_prompt


# ===========================================================================
# 6. No Invented Facts
# ===========================================================================

def test_no_invented_facts():
    """Prompt strictly enforces that established case facts are binding and no facts are invented."""
    token, _user_id, user = register_learner("no_invent")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "NEVER invent or assume case facts, witnesses, or evidence not in the case dossier." in system_prompt
    assert "Case facts under \"ESTABLISHED CASE FACTS\" are settled, uncontested truth." in system_prompt
    assert "NON-NEGOTIABLE FACTUAL DISCIPLINE" in system_prompt
    assert "you must never deny or alter it" in system_prompt


# ===========================================================================
# 7. No Fabricated Statutes or Case Citations
# ===========================================================================

def test_no_fabricated_statutes_or_citations():
    """Prompt strictly forbids fabricating citations, fictional statutory sections, or fake case law."""
    token, _user_id, user = register_learner("no_citations")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "NEVER fabricate citations, fictional statutory sections, or fake case authorities." in system_prompt


# ===========================================================================
# 8. Jurisdiction-Neutral Behavior by Default
# ===========================================================================

def test_jurisdiction_neutral_behavior_by_default():
    """Opposing counsel operates in a jurisdiction-neutral framework by default."""
    token, _user_id, user = register_learner("jur_neutral")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "Pakistan-focused Business and Commercial Law learning product" in system_prompt
    assert "this fictional case does not assign national law" in system_prompt
    assert "Do NOT claim a national statute or case precedent" in system_prompt

    # Test dynamic configuration when jurisdiction is provided
    custom_prompt = build_opposing_counsel_system_prompt(
        jurisdiction="State of New York",
        defendant_party="Solis Logistics",
        defendant_counsel="Eleanor Davies",
    )
    assert "State of New York" in custom_prompt
    assert "Apply legal principles recognized in State of New York" in custom_prompt
    assert "fictional case does not assign national law" in build_opposing_counsel_system_prompt("Fictional educational jurisdiction")


# ===========================================================================
# 9. Session Ownership Isolation
# ===========================================================================

def test_session_ownership_isolation():
    """User B cannot trigger Opposing Counsel on User A's session."""
    token_a, _user_id_a, _user_a = register_learner("user_a")
    session_a = create_session_for_user(token_a)

    token_b, _user_id_b, _user_b = register_learner("user_b")

    res = client.post(
        f"/api/v1/sessions/{session_a}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {token_b}"},
        json={},
    )
    assert res.status_code == 403


# ===========================================================================
# 10. Guest JWT Session Binding
# ===========================================================================

def test_guest_jwt_session_binding():
    """Guest token bound to session 1 cannot trigger Opposing Counsel on session 2."""
    guest1 = create_guest("contract_breach_demo")
    guest2 = create_guest("contract_breach_demo")

    guest1_token = guest1["access_token"]
    guest1_session_id = guest1["session_id"]
    guest2_session_id = guest2["session_id"]

    # Own session -> 200
    res_own = client.post(
        f"/api/v1/sessions/{guest1_session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_own.status_code == 200

    # Other session -> 403 or 404
    res_other = client.post(
        f"/api/v1/sessions/{guest2_session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_other.status_code in (403, 404)


# ===========================================================================
# 11. Successful Turn Persistence
# ===========================================================================

def test_successful_turn_persistence():
    """Generated turn is committed to database and queryable."""
    token, _user_id, _user = register_learner("persist_success")
    session_id = create_session_for_user(token)

    res = client.post(
        f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": "We submit that Solis is liable."},
    )
    assert res.status_code == 200
    turn_id = res.json()["turn_id"]

    with SessionLocal() as db:
        turn = db.get(Turn, turn_id)
        assert turn is not None
        assert turn.session_id == session_id
        assert turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
        assert len(turn.text) > 0


# ===========================================================================
# 12. Correct Opposing Counsel Speaker Type
# ===========================================================================

def test_correct_speaker_type():
    """Turn model accurately stores speaker_type as 'opposing_counsel'."""
    token, _user_id, user = register_learner("speaker_type")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    with SessionLocal() as db:
        resp = asyncio.run(service.respond(session_id, user, db))

    assert resp.speaker_type == "opposing_counsel"
    with SessionLocal() as db:
        turn = db.get(Turn, resp.turn_id)
        assert turn.speaker_type == SPEAKER_OPPOSING_COUNSEL


# ===========================================================================
# 13. Monotonic Turn Sequence Numbers
# ===========================================================================

def test_monotonic_turn_sequence_numbers():
    """Turns alternate between student and opposing counsel with monotonic sequence numbers."""
    token, _user_id, _user = register_learner("monotonic")
    session_id = create_session_for_user(token)

    service = OpposingCounselService(llm_client=SequenceLLMClient([
        '{"spoken_text":"Your Honour, the Defendant disputes that lateness alone resolves material breach. The Claimant must prove causation and the amount of loss.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
        '{"spoken_text":"The Defendant asks the Court to assess the second submission in light of the record. The Claimant must still prove its causal theory and claimed loss.","advocate_strategy":"dispute_causation","objection_raised":null,"next_recommended_speaker":"judge"}',
    ]))
    from app.routes.trial import get_opposing_counsel_service

    app.dependency_overrides[get_opposing_counsel_service] = lambda: service

    # 1. Turn 1: student
    r1 = client.post(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"}, json={"text": "First claimant argument"})
    assert r1.json()["sequence_no"] == 1

    # 2. Turn 2: opposing counsel
    r2 = client.post(f"/api/v1/sessions/{session_id}/opposing-counsel/respond", headers={"Authorization": f"Bearer {token}"}, json={})
    assert r2.json()["sequence_no"] == 2

    # 3. Turn 3: student
    r3 = client.post(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"}, json={"text": "Second claimant argument"})
    assert r3.json()["sequence_no"] == 3

    # 4. Turn 4: opposing counsel
    try:
        r4 = client.post(f"/api/v1/sessions/{session_id}/opposing-counsel/respond", headers={"Authorization": f"Bearer {token}"}, json={})
        assert r4.status_code == 200
        assert r4.json()["sequence_no"] == 4
    finally:
        app.dependency_overrides.pop(get_opposing_counsel_service, None)


# ===========================================================================
# 14. LLM Provider Timeout and Failure Handling
# ===========================================================================

def test_provider_timeout_and_failure_handling():
    """Timeout returns 504 and API failure returns 503."""
    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    token, _user_id, user = register_learner("provider_err")
    session_id = create_session_for_user(token)

    # Timeout
    mock_llm.set_error(LLMTimeoutError("LLM response timed out"))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_to:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_to.value.status_code == 504

    # API error
    mock_llm.set_error(LLMAPIError("LLM service unavailable"))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_api:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_api.value.status_code == 503


# ===========================================================================
# 15. No Accidental Persistence When Generation Fails
# ===========================================================================

def test_no_accidental_persistence_when_generation_fails():
    """If LLM generation fails, no Turn is persisted in the database."""
    mock_llm = MockLLMClient()
    mock_llm.set_error(LLMTimeoutError("Failed generation"))
    service = OpposingCounselService(llm_client=mock_llm)

    token, _user_id, user = register_learner("no_accidental")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        turns_before = db.query(Turn).filter(Turn.session_id == session_id).count()

        with pytest.raises(HTTPException):
            asyncio.run(service.respond(session_id, user, db))

        turns_after = db.query(Turn).filter(Turn.session_id == session_id).count()
        assert turns_after == turns_before


# ===========================================================================
# 16. Role-Specific Information Boundaries
# ===========================================================================

def test_role_specific_information_boundaries():
    """Opposing counsel prompt receives role-appropriate framing representing Defendant."""
    mock_llm = MockLLMClient()
    service = OpposingCounselService(llm_client=mock_llm)

    token, _user_id, user = register_learner("role_bounds")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    user_prompt = mock_llm.call_history[-1][1].content
    # Role directive must clearly identify client as Defendant
    assert "=== ROLE DIRECTIVE: OPPOSING COUNSEL ===" in user_prompt
    assert "representing Solis Logistics Corp" in user_prompt
    # Must instruct that student submissions are arguments, not facts
    assert "ADVOCACY BOUNDARY NOTICE: Submissions by the Student Advocate or Opposing Counsel are oral arguments" in user_prompt


def test_rejected_model_turn_uses_grounded_recovery_and_retry_is_idempotent():
    from app.routes.trial import get_opposing_counsel_service

    token, _user_id, _user = register_learner("grounded_recovery")
    session_id = create_session_for_user(token)
    headers = {"Authorization": f"Bearer {token}"}
    student_text = (
        "Thank you, your Honour. I would like to say that my defendant, Nova Systems, is the victim here, "
        "and as everybody knows here that the delivery was 18 days late, and 1200 sensors did not pass "
        "the quality testing and the damages. So I would like to ask for compensation."
    )
    turn_response = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers=headers,
        json={"text": student_text},
    )
    assert turn_response.status_code == 201
    saved_student_turn_id = turn_response.json()["id"]

    rejected_json = json.dumps(
        {
            "spoken_text": student_text,
            "advocate_strategy": "respond_to_submission",
            "objection_raised": None,
            "next_recommended_speaker": "judge",
        }
    )
    llm = SequenceLLMClient([rejected_json, rejected_json, rejected_json])
    service = OpposingCounselService(llm_client=llm)
    app.dependency_overrides[get_opposing_counsel_service] = lambda: service
    try:
        response = client.post(
            f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
            headers=headers,
            json={},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["generation_source"] == "deterministic_recovery"
        assert body["recovery_reason"] == "grounded_issue_coverage"
        assert "identify the contractual obligation" in body["text"]

        with SessionLocal() as db:
            counsel_turn = db.get(Turn, body["turn_id"])
            assert counsel_turn is not None
            assert counsel_turn.generation_source == "deterministic_recovery"
            assert db.get(Turn, saved_student_turn_id).text == student_text
            turn_count_before_retry = db.query(Turn).filter(Turn.session_id == session_id).count()

        retry = client.post(
            f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
            headers=headers,
            json={},
        )
        assert retry.status_code == 200
        assert retry.json()["turn_id"] == body["turn_id"]
        assert retry.json()["generation_source"] == "deterministic_recovery"
        assert llm.call_count == 3

        transcript = client.get(f"/api/v1/sessions/{session_id}/turns", headers=headers)
        assert transcript.status_code == 200
        assert next(item for item in transcript.json() if item["id"] == body["turn_id"])[
            "generation_source"
        ] == "deterministic_recovery"
        with SessionLocal() as db:
            assert db.query(Turn).filter(Turn.session_id == session_id).count() == turn_count_before_retry
    finally:
        app.dependency_overrides.pop(get_opposing_counsel_service, None)


def test_saved_quality_report_reference_is_validated_and_recovered(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    from app.routes.trial import get_opposing_counsel_service

    token, _user_id, _user = register_learner("saved_quality_report")
    session_id = create_session_for_user(token)
    headers = {"Authorization": f"Bearer {token}"}
    submission = "The quality inspection report proves the sensors were defective before shipment."
    saved = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers=headers,
        json={"text": submission},
    )
    assert saved.status_code == 201
    repeated_unrelated = json.dumps(
        {
            "spoken_text": "The Defendant asks the Court to assess the agreed delivery chronology and the proof of loss.",
            "advocate_strategy": "challenge_proof",
            "objection_raised": None,
            "next_recommended_speaker": "judge",
        }
    )
    sequence = SequenceLLMClient([repeated_unrelated] * 3)
    service = OpposingCounselService(llm_client=sequence)
    app.dependency_overrides[get_opposing_counsel_service] = lambda: service
    try:
        response = client.post(
            f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
            headers=headers,
            json={},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["generation_source"] == "deterministic_recovery"
        assert body["recovery_reason"] == "quality_inspection_report_not_in_dossier"
        assert "not listed in the case dossier" in body["text"]
        assert "identified and tendered" in body["text"]
        assert "failed quality testing on arrival" in body["text"]
        assert sequence.call_count == 3
    finally:
        app.dependency_overrides.pop(get_opposing_counsel_service, None)


def test_non_foundation_unpresented_document_violation_does_not_crash_repair(monkeypatch):
    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    from app.routes.trial import get_opposing_counsel_service

    token, _user_id, _user = register_learner("level2_unpresented_repair")
    session_id = create_session_for_user(token, case_slug="level2_shifa_v_mehran_pk_v2")
    headers = {"Authorization": f"Bearer {token}"}
    submission = "Please address the agreed twelve-day delivery delay and the Independent Calibration Review — Dr Sana Malik."
    saved = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers=headers,
        json={"text": submission},
    )
    assert saved.status_code == 201
    invalid = json.dumps(
        {
            "spoken_text": "The Independent Calibration Review — Dr Sana Malik proves that Mehran accepted responsibility for all losses.",
            "advocate_strategy": "rely_on_offer",
            "objection_raised": None,
            "next_recommended_speaker": "judge",
        }
    )
    sequence = SequenceLLMClient([invalid] * 3)
    service = OpposingCounselService(llm_client=sequence)
    app.dependency_overrides[get_opposing_counsel_service] = lambda: service
    try:
        response = client.post(
            f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
            headers=headers,
            json={},
        )
        assert response.status_code == 200, response.text
        assert response.json()["generation_source"] == "deterministic_recovery"
        assert "proves that Mehran accepted responsibility" not in response.json()["text"]
        assert sequence.call_count == 3
    finally:
        app.dependency_overrides.pop(get_opposing_counsel_service, None)
