import asyncio
import json
import uuid

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.context.models import WitnessContext
from app.core.llm import LLMResponse, MockLLMClient
from app.core.llm.exceptions import LLMAPIError, LLMTimeoutError
from app.core.rate_limit import clear_all_rate_limits
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.trial import (
    SPEAKER_WITNESS,
)
from app.core.witness import (
    WitnessService,
)
from app.core.witness.prompts import witness_response_violations
from app.db import SessionLocal
from app.main import app
from app.models import Session, Turn, User
from app.seed import seed

client = TestClient(app)


class SequenceLLMClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.call_history = []

    async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
        self.call_history.append(messages)
        return LLMResponse(text=self.responses.pop(0), model="sequence-test")


def test_witness_guard_flags_unsupported_records_and_prior_contradiction():
    witness = WitnessContext(
        id="wit-2",
        name="Marcus Vance",
        role="Head of Fleet Operations",
        background="Managed the transit schedule and carrier dispatch for shipment #SL-884.",
        statement_summary="Severe regional weather delayed transit; cargo was handed to warehouse staff.",
    )

    unsupported = witness_response_violations(
        "I reviewed the dispatch logs and weather reports.", witness
    )
    contradiction = witness_response_violations(
        "I did not inspect the container seals.",
        witness,
        ["I inspected the container seals."],
    )

    assert any("source absent" in issue for issue in unsupported)
    assert any("prior testimony" in issue for issue in contradiction)


def test_witness_guard_accepts_bounded_answer_without_record_claim():
    witness = WitnessContext(
        id="wit-2",
        name="Marcus Vance",
        role="Head of Fleet Operations",
        background="Managed carrier dispatch.",
        statement_summary="I do not recall exact dates.",
    )
    assert witness_response_violations("I do not recall the exact date.", witness) == []


def test_witness_guard_accepts_explicit_uncertainty_about_unsupported_personal_knowledge():
    witness = WitnessContext(
        id="wit-2",
        name="Marcus Vance",
        role="Head of Fleet Operations",
        background="Managed the transit schedule and carrier dispatch for shipment #SL-884.",
        statement_summary=(
            "Severe regional weather conditions caused transit delays. Cargo was handed over "
            "to warehouse staff without immediate objection."
        ),
    )
    bounded_answer = (
        "I do not know whether I was present at the handover or whether I inspected the seals "
        "or humidity conditions. Those details are not in my statement."
    )

    assert witness_response_violations(bounded_answer, witness) == []
    negative_inspection = witness_response_violations(
        "I did not inspect the seals or humidity conditions.", witness
    )
    assert any("personal inspection" in issue for issue in negative_inspection)
    actual_qwen_answer = witness_response_violations(
        "My personal statement does not say that I inspected the container seals or humidity "
        "conditions. To the best of my recollection, I was not present to observe those conditions.",
        witness,
    )
    assert any("personal presence" in issue for issue in actual_qwen_answer)
    latest_qwen_answer = witness_response_violations(
        "My personal statement does not say that I inspected the container seals or humidity "
        "conditions. To the best of my recollection, I did not personally observe or inspect "
        "those conditions.",
        witness,
    )
    assert any("personal inspection" in issue for issue in latest_qwen_answer)
    latest_qwen_answer_without_inspection_word = witness_response_violations(
        "My personal statement does not say that I inspected the container seals or humidity "
        "conditions. To the best of my recollection, I did not personally observe the seals or "
        "humidity conditions.",
        witness,
    )
    assert any("personal observation" in issue for issue in latest_qwen_answer_without_inspection_word)


def test_captured_marcus_handover_answer_is_rejected_but_unknown_is_accepted():
    witness = WitnessContext(
        id="wit-2",
        name="Marcus Vance",
        role="Head of Fleet Operations, Solis Logistics Corp",
        background="Managed the transit schedule and carrier dispatch for shipment #SL-884.",
        statement_summary=(
            "Transit delays were caused by severe regional weather conditions. Cargo was handed over "
            "to warehouse staff without immediate objection."
        ),
    )
    # Captured from the real Qwen Stage 3 response. The witness had no recorded
    # personal observation of the seals or humidity conditions at handover.
    captured_qwen_response = (
        "I personally knew that the delay was caused by severe regional weather conditions beyond "
        "reasonable control. Upon observing the shipment at handover, I personally did not see moisture "
        "on the seals or any other humidity conditions. My statement does not say whether I was present "
        "or inspected those conditions. I do not know whether I observed them."
    )
    violations = witness_response_violations(captured_qwen_response, witness)
    assert any("personal observation" in issue for issue in violations)

    bounded_answer = (
        "My statement records handover without immediate objection. It does not state whether I inspected "
        "the seals or observed moisture or humidity conditions, so I cannot say."
    )
    assert witness_response_violations(bounded_answer, witness) == []


def test_witness_factual_repair_omits_rejected_handover_claim_and_persists_once():
    token, _user_id, user = register_learner("witness_handover_repair")
    session_id = create_session_for_user(token, stage=3)
    rejected = {
        "spoken_text": (
            "Upon observing the shipment at handover, I personally saw moisture on the seals of the "
            "outer cartons. Cargo was handed over without immediate objection."
        ),
        "certainty_level": "high",
        "knowledge_source": "personal_observation",
    }
    valid = {
        "spoken_text": (
            "My statement records handover without immediate objection. It does not state whether I "
            "inspected the seals or observed moisture or humidity conditions, so I cannot say."
        ),
        "certainty_level": "uncertain",
        "knowledge_source": "outside_knowledge",
    }
    model = SequenceLLMClient([
        json.dumps(rejected),
        json.dumps(valid),
    ])
    service = WitnessService(llm_client=model)

    with SessionLocal() as db:
        response = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                witness_id="wit-2",
                user_prompt="What did you observe about the seals or humidity conditions at handover?",
            )
        )
        turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_WITNESS,
        ).all()
        assert response.text == valid["spoken_text"]
        assert [turn.text for turn in turns] == [valid["spoken_text"]]
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 1

    assert len(model.call_history) == 2
    repair_prompt = "\n".join(message.content for message in model.call_history[1])
    assert rejected["spoken_text"] not in repair_prompt
    assert "MARCUS VANCE: HANDOVER OBSERVATION LIMIT" in repair_prompt


def test_witness_guard_accepts_supported_elena_observation_but_not_unsupported_inspection():
    elena = WitnessContext(
        id="wit-1",
        name="Elena Rostova",
        role="Director of Procurement, Nova Systems Ltd",
        background="Supervised component intake and conducted the post-delivery damage assessment.",
        statement_summary=(
            "Testifies that prompt arrival of intact optical sensors was vital to production, "
            "and that container seals showed visible moisture upon opening."
        ),
    )
    actual_qwen_response = (
        "I was responsible for receiving the shipment and conducting a post-delivery damage "
        "assessment. When the containers were opened, I observed that the optical sensors were "
        "intact, but the container seals showed visible moisture upon opening."
    )

    agreed_facts = [
        "Upon arrival, 1,200 optical sensors were found to have suffered moisture ingress and failed quality assurance testing."
    ]
    contradiction = witness_response_violations(
        actual_qwen_response, elena, established_facts=agreed_facts
    )
    assert any("agreed fact" in issue for issue in contradiction)
    assert any(
        "personal inspection" in issue
        for issue in witness_response_violations(
            "I personally inspected the seals and humidity conditions.", elena
        )
    )


def test_witness_service_persists_grounded_repair_once_and_includes_validation_context():
    token, _user_id, user = register_learner("witness_repair")
    session_id = create_session_for_user(token, stage=3)
    unsupported = (
        '{"spoken_text":"I was personally present at the handover and did inspect the seals and '
        'humidity conditions. The seals showed visible moisture upon opening.",'
        '"certainty_level":"high","knowledge_source":"personal_observation"}'
    )
    repaired = (
        '{"spoken_text":"I do not know whether I was present at the handover or whether I '
        'inspected the seals or humidity conditions. My statement records that cargo was handed '
        'to warehouse staff without immediate objection.",'
        '"certainty_level":"does_not_recall","knowledge_source":"outside_knowledge"}'
    )
    llm = SequenceLLMClient([unsupported, repaired])
    service = WitnessService(llm_client=llm)

    with SessionLocal() as db:
        turns_before = db.query(Turn).filter(Turn.session_id == session_id).count()
        result = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                witness_id="wit-2",
                user_prompt="Were you personally present at the handover, and did you inspect the seals?",
            )
        )
        witness_turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_WITNESS,
        ).all()

        assert result.text == "I do not know whether I was present at the handover or whether I inspected the seals or humidity conditions. My statement records that cargo was handed to warehouse staff without immediate objection."
        assert len(witness_turns) == 1
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == turns_before + 1

    assert len(llm.call_history) == 2
    repair_instruction = llm.call_history[1][-1].content
    assert "claims personal presence" in repair_instruction
    assert "claims a personal inspection" in repair_instruction
    assert "unknown, not as proof that it did or did not happen" in repair_instruction
    assert "Do not claim or deny" in repair_instruction
    assert "My statement does not say whether I was present or inspected those conditions" in repair_instruction
    assert "cargo was handed over to warehouse staff without immediate objection" in repair_instruction


def test_witness_service_repairs_observed_sensor_condition_contradiction_once():
    token, _user_id, user = register_learner("witness_supported_observation")
    session_id = create_session_for_user(token, stage=2)
    actual_qwen_response = (
        '{"spoken_text":"I was responsible for receiving the shipment and conducting a '
        'post-delivery damage assessment. When the containers were opened, I observed that the '
        'optical sensors were intact, but the container seals showed visible moisture upon opening.",'
        '"certainty_level":"high","knowledge_source":"personal_observation"}'
    )
    repaired_response = (
        '{"spoken_text":"I observed visible moisture on the container seals when they were opened. '
        'My statement does not describe the sensors’ exact appearance, so I cannot say more about that '
        'from my recollection.","certainty_level":"moderate",'
        '"knowledge_source":"personal_observation"}'
    )
    llm = SequenceLLMClient([actual_qwen_response, repaired_response])
    service = WitnessService(llm_client=llm)

    with SessionLocal() as db:
        result = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                witness_id="wit-1",
                user_prompt=(
                    "Please describe your role in receiving the shipment and what you personally "
                    "observed when the containers were opened."
                ),
            )
        )
        witness_turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_WITNESS,
        ).all()

    assert "visible moisture on the container seals" in result.text
    assert "exact appearance" in result.text
    assert len(llm.call_history) == 2
    assert len(witness_turns) == 1
    assert "consistency only, not your personal knowledge" in llm.call_history[0][1].content.lower()
    assert "do not describe the 1,200 affected sensors as intact" in llm.call_history[1][-1].content.lower()


def test_witness_condition_guard_preserves_seal_observation_without_inventing_sensor_appearance():
    elena = WitnessContext(
        id="wit-1",
        name="Elena Rostova",
        role="Director of Procurement",
        background="Supervised component intake and conducted the post-delivery damage assessment.",
        statement_summary="Container seals showed visible moisture upon opening.",
    )
    facts = [
        "Upon arrival, 1,200 optical sensors were found to have suffered moisture ingress and failed quality assurance testing."
    ]
    direct_answer = (
        "I observed visible moisture on the container seals when opened. My statement does not "
        "describe the sensors' exact appearance, and I do not know when the moisture entered."
    )
    cross_answer = (
        "I cannot say what each sensor looked like, or when or how the moisture entered. My statement "
        "only records visible moisture on the seals."
    )

    assert witness_response_violations(direct_answer, elena, established_facts=facts) == []
    assert witness_response_violations(cross_answer, elena, established_facts=facts) == []


def test_witness_guard_rejects_unsupported_handover_inspection_and_other_witness_observation():
    witness = WitnessContext(
        id="wit-2",
        name="Marcus Vance",
        role="Head of Fleet Operations",
        background="Managed the transit schedule and carrier dispatch for shipment #SL-884.",
        statement_summary=(
            "Severe regional weather conditions caused transit delays. I assert that cargo was "
            "handed over to warehouse staff without immediate objection."
        ),
    )
    browser_response = (
        "I was personally present at the handover and did inspect the seals and humidity conditions. "
        "The seals showed visible moisture upon opening, which was a concern."
    )

    violations = witness_response_violations(browser_response, witness)

    assert any("personal presence" in issue for issue in violations)
    assert any("personal inspection" in issue for issue in violations)
    assert any("seal or moisture observation" in issue for issue in violations)

    supported_elena = WitnessContext(
        id="wit-1",
        name="Elena Rostova",
        role="Director of Procurement",
        background="Supervised component intake and conducted the post-delivery damage assessment.",
        statement_summary=(
            "When the containers were opened, I observed that the container seals showed visible "
            "moisture upon opening."
        ),
    )
    assert witness_response_violations(
        "The container seals showed visible moisture upon opening.", supported_elena
    ) == []


def test_actual_browser_witness_overreach_is_rejected_without_persisting_a_turn():
    token, _user_id, user = register_learner("witness_overreach")
    session_id = create_session_for_user(token, stage=3)
    browser_response = (
        '{"spoken_text":"I was personally present at the handover and did inspect the seals and humidity '
        'conditions. The seals showed visible moisture upon opening, which was a concern.",'
        '"certainty_level":"high","knowledge_source":"personal_observation"}'
    )
    mock_llm = MockLLMClient()
    mock_llm.set_response(browser_response)
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        turns_before = db.query(Turn).filter(Turn.session_id == session_id).count()
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(service.respond(
                session_id,
                user,
                db,
                witness_id="wit-2",
                user_prompt="Were you present at handover, and did you inspect the seals?",
            ))
        assert exc_info.value.status_code == 502
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == turns_before
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_WITNESS,
        ).count() == 0

    assert len(mock_llm.call_history) == 2


@pytest.fixture(autouse=True)
def setup_test_environment():
    """Ensure database has seeded cases/levels and clear rate limits before each test."""
    seed()
    clear_all_rate_limits()
    yield
    clear_all_rate_limits()


def register_learner(prefix: str = "witness_test") -> tuple[str, int, User]:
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


def create_session_for_user(token: str, stage: int = 2) -> int:
    """Helper to create a session set to an examination-appropriate stage (default: Stage 2)."""
    res = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_slug": "contract-breach-demo"},
    )
    assert res.status_code == 201
    session_id = res.json()["id"]

    if stage != 0:
        with SessionLocal() as db:
            session = db.get(Session, session_id)
            session.current_stage = stage
            db.commit()

    return session_id


def create_guest(case_slug: str = "contract_breach_demo") -> dict:
    """Helper to create a guest session."""
    res = client.post("/api/v1/auth/guest", json={"case_slug": case_slug})
    assert res.status_code == 201
    return res.json()


# ===========================================================================
# 1. Normal Witness Response
# ===========================================================================

def test_normal_witness_response():
    """Sworn witness responds to examination question during Stage 2."""
    token, _user_id, _user = register_learner("norm")
    session_id = create_session_for_user(token, stage=2)

    res = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "witness_id": "wit-1",
            "user_prompt": "Ms. Rostova, did you personally inspect the container seals upon arrival?",
        },
    )
    assert res.status_code == 200
    data = res.json()

    assert data["session_id"] == session_id
    assert data["speaker_type"] == SPEAKER_WITNESS
    assert data["witness_id"] == "wit-1"
    assert data["witness_name"] == "Elena Rostova"
    assert len(data["text"]) > 0

    # Verify transcript contains the witness turn
    tr_res = client.get(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"})
    transcript = tr_res.json()
    assert len(transcript) == 1
    assert transcript[0]["speaker_type"] == SPEAKER_WITNESS


# ===========================================================================
# 2. Correct Witness Identity
# ===========================================================================

def test_correct_witness_identity():
    """Different witnesses in the case dossier retain their distinct identities."""
    token, _user_id, _user = register_learner("identity")
    session_id = create_session_for_user(token, stage=2)

    # Examine witness 1 (Elena Rostova)
    r1 = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1"},
    )
    assert r1.status_code == 200
    assert r1.json()["witness_id"] == "wit-1"
    assert r1.json()["witness_name"] == "Elena Rostova"

    # Examine witness 2 (Marcus Vance)
    r2 = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-2"},
    )
    assert r2.status_code == 200
    assert r2.json()["witness_id"] == "wit-2"
    assert r2.json()["witness_name"] == "Marcus Vance"


# ===========================================================================
# 3. Witness-Specific Knowledge Boundaries
# ===========================================================================

def test_witness_specific_knowledge_boundaries():
    """Witness prompt contains the target witness's role, background, and statement summary."""
    token, _user_id, user = register_learner("bounds")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

    user_prompt = mock_llm.call_history[-1][1].content
    assert "Elena Rostova" in user_prompt
    assert "Director of Procurement" in user_prompt
    assert "container seals showed visible moisture" in user_prompt


# ===========================================================================
# 4. No Access to Another Witness's Private Knowledge (Context Isolation)
# ===========================================================================

def test_no_access_to_other_witness_private_knowledge():
    """CRITICAL TEST: Elena Rostova's prompt must NOT contain Marcus Vance's statement or background, and vice versa."""
    token, _user_id, user = register_learner("isolation")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    # 1. Examine Elena Rostova (wit-1)
    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

    wit1_prompt = mock_llm.call_history[-1][1].content
    assert "Elena Rostova" in wit1_prompt
    # Marcus Vance's private details MUST BE ABSENT
    assert "Marcus Vance" not in wit1_prompt
    assert "Head of Fleet Operations" not in wit1_prompt
    assert "severe regional weather conditions" not in wit1_prompt
    assert "shipment #SL-884" not in wit1_prompt

    # Cross-examination is the stage assigned to Marcus. His prompt must not
    # include Elena's direct testimony from the earlier stage.
    with SessionLocal() as db:
        session = db.get(Session, session_id)
        session.current_stage = 3
        db.commit()

    # 2. Examine Marcus Vance (wit-2)
    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-2"))

    wit2_prompt = mock_llm.call_history[-1][1].content
    assert "Marcus Vance" in wit2_prompt
    # Elena Rostova's private details MUST BE ABSENT
    assert "Elena Rostova" not in wit2_prompt
    assert "Director of Procurement" not in wit2_prompt
    assert "Supervised component intake" not in wit2_prompt


def test_cross_exam_prompt_excludes_prior_direct_witness_testimony():
    token, _user_id, user = register_learner("cross_witness_isolation")
    session_id = create_session_for_user(token, stage=3)
    private_direct_testimony = "PRIVATE_DIRECT_TESTIMONY_MOISTURE_SEAL_DETAIL"
    with SessionLocal() as db:
        db.add(Turn(
            session_id=session_id,
            sequence_no=1,
            speaker_type=SPEAKER_WITNESS,
            stage_index=2,
            text=private_direct_testimony,
        ))
        db.commit()

        mock_llm = MockLLMClient()
        service = WitnessService(llm_client=mock_llm)
        asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                witness_id="wit-2",
                user_prompt="What did you personally know about dispatch?",
            )
        )

    prompt = "\n".join(message.content for message in mock_llm.call_history[-1])
    assert private_direct_testimony not in prompt
    assert "RECENT COURTROOM DIALOGUE" not in prompt


# ===========================================================================
# 5. No Access to Unrestricted Hidden Case Facts (Legal Issues Excluded)
# ===========================================================================

def test_no_access_to_unrestricted_legal_issues():
    """Witness prompt excludes confidential legal issues and judicial directives."""
    token, _user_id, user = register_learner("no_legal_issues")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

    user_prompt = mock_llm.call_history[-1][1].content
    assert "=== LEGAL ISSUES IN DISPUTE ===" not in user_prompt
    assert "Whether the eighteen-day delivery delay constituted a material breach" not in user_prompt


# ===========================================================================
# 6. No Invented Personal Observations
# ===========================================================================

def test_no_invented_personal_observations_rule():
    """Prompt strictly mandates that witness cannot invent observations outside assigned knowledge."""
    token, _user_id, user = register_learner("no_invent_obs")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "Never invent facts, conversations, dates, delivery serial numbers, or inspection metrics." in system_prompt


# ===========================================================================
# 7. No Invented Evidence or Testimony
# ===========================================================================

def test_no_invented_evidence_or_testimony():
    """Prompt forbids the witness from testifying to unpresented or unadmitted exhibits."""
    token, _user_id, user = register_learner("no_invent_ev")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "does not record judicial admission" in system_prompt
    assert "presenting a document does not create personal knowledge" in system_prompt
    assert "documents you personally authored, received, or inspected" in system_prompt


def test_presented_exhibit_is_not_mislabeled_as_admitted_for_witness():
    token, _user_id, user = register_learner("witness_presented_not_admitted")
    session_id = create_session_for_user(token, stage=2)
    response = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        headers={"Authorization": f"Bearer {token}"},
        json={"evidence_id": "doc-1"},
    )
    assert response.status_code == 201

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)
    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

    context_prompt = mock_llm.call_history[-1][1].content
    assert "EXHIBITS PRESENTED (JUDICIAL ADMISSION STATUS NOT RECORDED)" in context_prompt
    assert "PRESENTED; ADMISSION NOT RECORDED" in context_prompt
    assert "EXHIBITS ADMITTED ON RECORD" not in context_prompt


# ===========================================================================
# 8. Distinction Between Personal Knowledge and Assumptions
# ===========================================================================

def test_distinction_personal_knowledge_and_assumptions():
    """Prompt explicitly requires distinguishing personal observation from information received."""
    token, _user_id, user = register_learner("distinguish")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "Clearly distinguish between what you personally observed" in system_prompt
    assert "and what someone else told you." in system_prompt


# ===========================================================================
# 9. Appropriate Uncertainty and Memory Limitations
# ===========================================================================

def test_appropriate_uncertainty_and_memory_limitations():
    """Witness says 'I do not recall' or 'I do not know' when facts exceed memory or knowledge."""
    token, _user_id, user = register_learner("uncertainty")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "I do not recall the exact temperature reading on that afternoon.", "certainty_level": "does_not_recall", "knowledge_source": "outside_knowledge"}'
    )
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        resp = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                witness_id="wit-1",
                user_prompt="What was the exact temperature in celsius at 2:15 PM on June 2?",
            )
        )

    assert "I do not recall" in resp.text
    assert resp.certainty_level == "does_not_recall"


# ===========================================================================
# 10. Examination-in-Chief Behavior (Stage 2)
# ===========================================================================

def test_examination_in_chief_stage2():
    """Witness testifies successfully during Examination-in-Chief."""
    token, _user_id, _user = register_learner("stage2")
    session_id = create_session_for_user(token, stage=2)

    res = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1", "user_prompt": "What happened on June 2?"},
    )
    assert res.status_code == 200
    assert res.json()["stage_index"] == 2


# ===========================================================================
# 11. Cross-Examination Behavior (Stage 3)
# ===========================================================================

def test_cross_examination_stage3():
    """Witness testifies successfully during Cross-Examination."""
    token, _user_id, _user = register_learner("stage3")
    session_id = create_session_for_user(token, stage=3)

    res = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1", "user_prompt": "Isn't it true you did not report damage immediately?"},
    )
    assert res.status_code == 200
    assert res.json()["stage_index"] == 3


# ===========================================================================
# 12. Consistency with Previous Testimony
# ===========================================================================

def test_consistency_with_previous_testimony():
    """Examination context includes recent dialogue turns to preserve consistency."""
    token, _user_id, user = register_learner("consistency")
    session_id = create_session_for_user(token, stage=2)

    # Add previous turn where witness testified
    with SessionLocal() as db:
        db.add(Turn(session_id=session_id, sequence_no=1, speaker_type="witness", stage_index=2, text="The seals had condensation visible on arrival."))
        db.commit()

        mock_llm = MockLLMClient()
        service = WitnessService(llm_client=mock_llm)
        asyncio.run(service.respond(session_id, user, db, witness_id="wit-1", user_prompt="Are you certain of that?"))

    user_prompt = mock_llm.call_history[-1][1].content
    assert "=== RECENT COURTROOM DIALOGUE ===" in user_prompt
    assert "condensation visible on arrival" in user_prompt


# ===========================================================================
# 13. Handling of Questions Outside Assigned Knowledge
# ===========================================================================

def test_handling_questions_outside_assigned_knowledge():
    """System prompt instructs witness to state lack of knowledge when asked about unassigned matters."""
    token, _user_id, user = register_learner("outside_know")
    session_id = create_session_for_user(token, stage=2)

    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                witness_id="wit-1",
                user_prompt="Who dispatched carrier truck #SL-884 from the regional depot?",
            )
        )

    system_prompt = mock_llm.call_history[-1][0].content
    assert "If asked about something outside your personal knowledge, say clearly: \"I do not know\"" in system_prompt
    assert "SOURCE CHECK BEFORE ANSWERING" in system_prompt
    assert "Do not claim to have reviewed a weather report" in system_prompt


# ===========================================================================
# 14. Session Ownership Isolation
# ===========================================================================

def test_session_ownership_isolation():
    """User B cannot examine a witness on User A's session."""
    token_a, _user_id_a, _user_a = register_learner("user_a")
    session_a = create_session_for_user(token_a, stage=2)

    token_b, _user_id_b, _user_b = register_learner("user_b")

    res = client.post(
        f"/api/v1/sessions/{session_a}/witness/respond",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"witness_id": "wit-1"},
    )
    assert res.status_code == 404


# ===========================================================================
# 15. Guest JWT Session Binding
# ===========================================================================

def test_guest_jwt_session_binding():
    """Guest token bound to session 1 cannot examine witnesses on session 2."""
    guest1 = create_guest("contract_breach_demo")
    guest2 = create_guest("contract_breach_demo")

    guest1_token = guest1["access_token"]
    guest1_session_id = guest1["session_id"]
    guest2_session_id = guest2["session_id"]

    # Set guest 1 session stage to 2
    with SessionLocal() as db:
        s1 = db.get(Session, guest1_session_id)
        s1.current_stage = 2
        s2 = db.get(Session, guest2_session_id)
        s2.current_stage = 2
        db.commit()

    # Own session -> 200
    res_own = client.post(
        f"/api/v1/sessions/{guest1_session_id}/witness/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={"witness_id": "wit-1"},
    )
    assert res_own.status_code == 200

    # Other session -> 403 or 404
    res_other = client.post(
        f"/api/v1/sessions/{guest2_session_id}/witness/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={"witness_id": "wit-1"},
    )
    assert res_other.status_code in (403, 404)


# ===========================================================================
# 16. Correct Witness Speaker Type
# ===========================================================================

def test_correct_witness_speaker_type():
    """Persisted turn verifies speaker_type == 'witness'."""
    token, _user_id, _user = register_learner("spk_type")
    session_id = create_session_for_user(token, stage=2)

    res = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1"},
    )
    assert res.status_code == 200
    turn_id = res.json()["turn_id"]

    with SessionLocal() as db:
        turn = db.get(Turn, turn_id)
        assert turn.speaker_type == SPEAKER_WITNESS


# ===========================================================================
# 17. Turn Sequence Integrity
# ===========================================================================

def test_turn_sequence_integrity():
    """Sequence number increments monotonically when witness speaks."""
    token, _user_id, _user = register_learner("seq_integrity")
    session_id = create_session_for_user(token, stage=2)

    r1 = client.post(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"}, json={"text": "Question 1"})
    assert r1.json()["sequence_no"] == 1

    r2 = client.post(f"/api/v1/sessions/{session_id}/witness/respond", headers={"Authorization": f"Bearer {token}"}, json={"witness_id": "wit-1"})
    assert r2.json()["sequence_no"] == 2

    r3 = client.post(f"/api/v1/sessions/{session_id}/turns", headers={"Authorization": f"Bearer {token}"}, json={"text": "Question 2"})
    assert r3.json()["sequence_no"] == 3

    r4 = client.post(f"/api/v1/sessions/{session_id}/witness/respond", headers={"Authorization": f"Bearer {token}"}, json={"witness_id": "wit-1"})
    assert r4.json()["sequence_no"] == 4


# ===========================================================================
# 18. Invalid or Unauthorized Witness Selection
# ===========================================================================

def test_invalid_witness_selection():
    """Requesting a non-existent witness ID returns HTTP 404 with error details."""
    token, _user_id, _user = register_learner("invalid_wit")
    session_id = create_session_for_user(token, stage=2)

    res = client.post(
        f"/api/v1/sessions/{session_id}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-999_fake_witness"},
    )
    assert res.status_code == 404
    assert "not found in case" in res.json()["detail"]


# ===========================================================================
# 19. Provider Timeout and Failure Handling
# ===========================================================================

def test_provider_timeout_and_failure():
    """Timeout returns HTTP 504 and API error returns HTTP 503."""
    mock_llm = MockLLMClient()
    service = WitnessService(llm_client=mock_llm)

    token, _user_id, user = register_learner("provider_fail")
    session_id = create_session_for_user(token, stage=2)

    # Timeout
    mock_llm.set_error(LLMTimeoutError("Witness timed out"))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_to:
            asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))
        assert exc_to.value.status_code == 504

    # API error
    mock_llm.set_error(LLMAPIError("Witness LLM provider error"))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_api:
            asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))
        assert exc_api.value.status_code == 503


# ===========================================================================
# 20. No Accidental Persistence When Generation Fails
# ===========================================================================

def test_no_accidental_persistence_when_generation_fails():
    """Failed LLM generation commits zero turns to the database."""
    mock_llm = MockLLMClient()
    mock_llm.set_error(LLMTimeoutError("Generation failure"))
    service = WitnessService(llm_client=mock_llm)

    token, _user_id, user = register_learner("no_accidental")
    session_id = create_session_for_user(token, stage=2)

    with SessionLocal() as db:
        turns_before = db.query(Turn).filter(Turn.session_id == session_id).count()

        with pytest.raises(HTTPException):
            asyncio.run(service.respond(session_id, user, db, witness_id="wit-1"))

        turns_after = db.query(Turn).filter(Turn.session_id == session_id).count()
        assert turns_after == turns_before


# ===========================================================================
# 21. Stage Restrictions (Witness Only in Stages 2 & 3)
# ===========================================================================

def test_stage_restrictions():
    """Witness testimony is rejected with HTTP 400 in stages 0, 1, 4, and 5."""
    token, _user_id, _user = register_learner("stage_restr")

    # In Stage 0 (Preliminary Submissions)
    session_id_0 = create_session_for_user(token, stage=0)
    res_0 = client.post(
        f"/api/v1/sessions/{session_id_0}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1"},
    )
    assert res_0.status_code == 400
    assert "not permitted during stage 0" in res_0.json()["detail"]

    # In Stage 1 (Opening Submissions)
    session_id_1 = create_session_for_user(token, stage=1)
    res_1 = client.post(
        f"/api/v1/sessions/{session_id_1}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1"},
    )
    assert res_1.status_code == 400
    assert "not permitted during stage 1" in res_1.json()["detail"]

    # In Stage 4 (Closing Submissions)
    session_id_4 = create_session_for_user(token, stage=4)
    res_4 = client.post(
        f"/api/v1/sessions/{session_id_4}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1"},
    )
    assert res_4.status_code == 400
    assert "not permitted during stage 4" in res_4.json()["detail"]

    # In Stage 5 (Judicial Determination)
    session_id_5 = create_session_for_user(token, stage=5)
    res_5 = client.post(
        f"/api/v1/sessions/{session_id_5}/witness/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"witness_id": "wit-1"},
    )
    assert res_5.status_code == 400
    assert "not permitted during stage 5" in res_5.json()["detail"]
