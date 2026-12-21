import uuid

from fastapi.testclient import TestClient

from app.core.client_consultation import (
    _claims_damage_timing_at_arrival,
    _claims_internal_context,
    _claims_unprovided_business_goal,
    _claims_unprovided_client_commitment,
    _claims_unprovided_future_delivery,
    _claims_unprovided_loss_causation,
    _claims_unprovided_settlement_authority,
    _claims_unprovided_specific_remedy,
    _is_off_topic_for_personal_assurance,
    _is_off_topic_for_settlement_authority,
    _trim_assurance_context,
    resolve_client_representative,
)
from app.core.llm.mock_client import MockLLMClient
from app.db import SessionLocal
from app.deps import get_llm_service
from app.main import app
from app.models import ClientConsultationExchange, Turn
from app.models import Session as SessionModel
from app.seed import seed

client = TestClient(app)


def _create_session(student_side="plaintiff_counsel"):
    seed()
    email = f"client-interview-{uuid.uuid4().hex[:12]}@courtly.dev"
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Client Interview"},
    )
    assert registration.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"case_slug": "contract_breach_demo", "student_side": student_side},
    )
    assert created.status_code == 201
    return created.json()["id"], headers


def test_selected_defendant_role_persists_and_assigns_the_correct_client():
    session_id, headers = _create_session("defendant_counsel")
    session_response = client.get(f"/api/v1/sessions/{session_id}", headers=headers)
    assert session_response.status_code == 200
    assert session_response.json()["student_side"] == "defendant_counsel"
    assert session_response.json()["student_role"] == "Defendant Counsel"

    consultation = client.get(
        f"/api/v1/sessions/{session_id}/client-consultation", headers=headers
    )
    assert consultation.status_code == 200
    assert consultation.json()["client_name"] == "Solis Logistics Corp"
    assert consultation.json()["client_representative"] is None
    assert consultation.json()["eligible_client_witness_name"] == "Marcus Vance"
    assert "Solis Logistics Corp" in consultation.json()["eligible_client_witness_role"]


def test_claimant_consultation_reports_its_own_client_identity():
    session_id, headers = _create_session("plaintiff_counsel")
    consultation = client.get(f"/api/v1/sessions/{session_id}/client-consultation", headers=headers)
    assert consultation.status_code == 200
    assert consultation.json()["client_name"] == "Nova Systems Ltd"
    assert consultation.json()["client_representative"] is None
    assert consultation.json()["eligible_client_witness_name"] == "Elena Rostova"
    assert "Nova Systems Ltd" in consultation.json()["eligible_client_witness_role"]


def test_client_consultation_persists_continuity_separately_and_is_idempotent():
    llm = MockLLMClient()
    llm.set_response(
        "The shipment arrived late. I cannot say when or why moisture got into the containers."
    )
    app.dependency_overrides[get_llm_service] = lambda: llm
    session_id, headers = _create_session()
    base = f"/api/v1/sessions/{session_id}/client-consultation"
    request_id = str(uuid.uuid4())
    try:
        empty = client.get(base, headers=headers)
        assert empty.status_code == 200
        assert empty.json()["exchanges"] == []

        first = client.post(
            base,
            headers=headers,
            json={"request_id": request_id, "question": "What facts about delivery do you know?"},
        )
        assert first.status_code == 201
        repeated = client.post(
            base,
            headers=headers,
            json={"request_id": request_id, "question": "What facts about delivery do you know?"},
        )
        assert repeated.status_code == 200
        assert repeated.json() == first.json()
        assert len(llm.call_history) == 1

        second = client.post(
            base,
            headers=headers,
            json={"request_id": str(uuid.uuid4()), "question": "Do you know what caused the ingress?"},
        )
        assert second.status_code == 201
        history = client.get(base, headers=headers)
        assert history.status_code == 200
        assert [item["exchange_no"] for item in history.json()["exchanges"]] == [1, 2]
        assert history.json()["exchanges"][0]["client_name"] == history.json()["exchanges"][1]["client_name"]

        prompt = llm.call_history[1]
        joined = "\n".join(message.content for message in prompt)
        assert "What facts about delivery do you know?" in joined
        assert "I cannot say when or why moisture got into the containers." in joined
        assert "Marcus Vance" not in joined
        assert "severe regional weather" not in joined.lower()

        with SessionLocal() as db:
            assert db.query(ClientConsultationExchange).filter_by(session_id=session_id).count() == 2
            assert db.query(Turn).filter_by(session_id=session_id).count() == 0

        # Consultation messages are not courtroom participation and cannot be scored.
        completion = client.post(f"/api/v1/sessions/{session_id}/complete", headers=headers)
        assert completion.status_code == 409
        assert len(llm.call_history) == 2
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


def test_client_consultation_rejects_reused_key_and_continues_privately_during_hearing():
    llm = MockLLMClient()
    llm.set_response("The supplied case materials do not say; I do not know.")
    app.dependency_overrides[get_llm_service] = lambda: llm
    session_id, headers = _create_session()
    base = f"/api/v1/sessions/{session_id}/client-consultation"
    request_id = str(uuid.uuid4())
    try:
        first = client.post(
            base,
            headers=headers,
            json={"request_id": request_id, "question": "What do the materials establish?"},
        )
        assert first.status_code == 201
        mismatch = client.post(
            base,
            headers=headers,
            json={"request_id": request_id, "question": "Tell me a secret."},
        )
        assert mismatch.status_code == 409

        saved = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers=headers,
            json={"text": "The agreed chronology establishes an eighteen-day delivery delay."},
        )
        assert saved.status_code == 201
        continued = client.post(
            base,
            headers=headers,
            json={"request_id": str(uuid.uuid4()), "question": "One more question."},
        )
        assert continued.status_code == 201
        assert continued.json()["client_name"] == "Nova Systems Ltd"
        assert len(llm.call_history) == 2
        with SessionLocal() as db:
            assert db.query(ClientConsultationExchange).filter_by(session_id=session_id).count() == 2
            assert db.query(Turn).filter_by(session_id=session_id).count() == 1

            active = db.get(SessionModel, session_id)
            active.current_stage = 3
            db.commit()
        refreshed = client.get(base, headers=headers)
        assert refreshed.status_code == 200
        assert len(refreshed.json()["exchanges"]) == 2

        with SessionLocal() as db:
            active = db.get(SessionModel, session_id)
            active.status = "COMPLETED"
            db.commit()
        closed = client.post(base, headers=headers, json={"request_id": str(uuid.uuid4()), "question": "Too late?"})
        assert closed.status_code == 409
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


def test_defendant_consultation_during_later_stage_keeps_exchange_out_of_public_turns():
    llm = MockLLMClient()
    llm.set_response("We delivered the consignment late; I cannot say when the moisture entered.")
    app.dependency_overrides[get_llm_service] = lambda: llm
    session_id, headers = _create_session("defendant_counsel")
    with SessionLocal() as db:
        active = db.get(SessionModel, session_id)
        active.current_stage = 4
        db.commit()
    base = f"/api/v1/sessions/{session_id}/client-consultation"
    try:
        response = client.post(
            base,
            headers=headers,
            json={"request_id": str(uuid.uuid4()), "question": "What do you know about the delivery delay?"},
        )
        assert response.status_code == 201
        assert response.json()["client_name"] == "Solis Logistics Corp"
        history = client.get(base, headers=headers)
        assert history.status_code == 200
        assert history.json()["client_name"] == "Solis Logistics Corp"
        assert len(history.json()["exchanges"]) == 1
        prompt_text = "\n".join(message.content for message in llm.call_history[0])
        assert "Elena Rostova" not in prompt_text
        with SessionLocal() as db:
            assert db.query(ClientConsultationExchange).filter_by(session_id=session_id).count() == 1
            assert db.query(Turn).filter_by(session_id=session_id).count() == 0
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


def test_client_representative_requires_dossier_identity_party_link_and_witness_knowledge():
    from types import SimpleNamespace

    party = SimpleNamespace(name="Nova Systems Ltd", authorized_representative=None)
    witness = SimpleNamespace(
        id="wit-1",
        name="Elena Rostova",
        role="Director of Procurement, Nova Systems Ltd",
        party=None,
        background="Supervised component intake.",
        statement_summary="Describes the intake and assessment.",
    )
    assert resolve_client_representative(party, [witness]) is witness

    representative = SimpleNamespace(
        id="wit-authorized",
        name="Amina Noor",
        role="Authorized representative, Nova Systems Ltd",
        party=None,
        background="Managed the affected component programme.",
        statement_summary="Can describe the programme and documented intake.",
    )
    assert resolve_client_representative(party, [representative]) is representative

    named_party = SimpleNamespace(name="Nova Systems Ltd", authorized_representative="Amina Noor")
    assert resolve_client_representative(named_party, [representative]) is representative
    assert resolve_client_representative(named_party, [witness]) is None
    organisation_witness = SimpleNamespace(
        id="party-as-witness",
        name="Nova Systems Ltd",
        role="Authorized representative of Nova Systems Ltd",
        party=None,
        background="The organization was involved.",
        statement_summary="The organization took part.",
    )
    assert resolve_client_representative(party, [organisation_witness]) is None


def test_client_answer_rejects_unsupported_future_delivery_and_settlement_authority():
    assert _claims_unprovided_future_delivery("We can move forward with delivery of the remaining sensors.")
    assert not _claims_unprovided_future_delivery("The affected sensors failed testing on arrival.")
    assert _claims_unprovided_loss_causation("We want to be compensated for damages caused by the late delivery.")
    assert _claims_unprovided_loss_causation("The faulty sensors caused further business losses.")
    assert not _claims_unprovided_loss_causation("The affected sensors failed quality assurance after arrival.")
    assert _claims_unprovided_settlement_authority(
        "Do you have authority to accept a settlement amount?",
        "I do not have authority to accept a settlement; I would need to ask management.",
    )
    assert not _claims_unprovided_settlement_authority(
        "Do you have authority to accept a settlement amount?",
        "I cannot confirm whether any authority or amount has been approved.",
    )
    assert _claims_unprovided_settlement_authority(
        "Do you have authority to accept a settlement amount?",
        "I do not have authority to confirm whether an amount is approved. I can only confirm if an amount is approved.",
    )
    assert _claims_unprovided_specific_remedy(
        "We want the affected sensors replaced or compensated for.",
        ["appropriate contractual relief for delayed delivery and affected sensors"],
    )
    assert not _claims_unprovided_specific_remedy(
        "We seek appropriate contractual relief for the delayed delivery.",
        ["appropriate contractual relief for delayed delivery and affected sensors"],
    )
    assert _claims_unprovided_business_goal(
        "We want to resolve this amicably and avoid further delays.",
        ["appropriate contractual relief for delayed delivery and affected sensors"],
    )
    assert _claims_unprovided_client_commitment("We will provide the details of the damage as requested.")
    assert not _claims_unprovided_client_commitment("We want appropriate contractual relief.")
    assert _claims_unprovided_settlement_authority(
        "Do you have authority to accept a settlement amount?",
        "I can confirm that the authority to approve a settlement amount has been approved.",
    )
    assert _is_off_topic_for_settlement_authority(
        "Do you have authority to accept a settlement amount?",
        "I cannot confirm the amount. I can only discuss the contract terms.",
    )


def test_client_consultation_never_saves_an_empty_model_answer():
    class EmptyThenEmpty(MockLLMClient):
        def __init__(self):
            super().__init__()
            self.responses = ["", ""]

        async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
            self.call_history.append(list(messages))
            from app.core.llm.base import LLMResponse

            return LLMResponse(text=self.responses.pop(0), model="test-client")

    llm = EmptyThenEmpty()
    app.dependency_overrides[get_llm_service] = lambda: llm
    session_id, headers = _create_session()
    base = f"/api/v1/sessions/{session_id}/client-consultation"
    try:
        failed = client.post(
            base,
            headers=headers,
            json={"request_id": str(uuid.uuid4()), "question": "What happened to the shipment?"},
        )
        assert failed.status_code == 502
        assert len(llm.call_history) == 2
        with SessionLocal() as db:
            assert db.query(ClientConsultationExchange).filter_by(session_id=session_id).count() == 0
            assert db.query(Turn).filter_by(session_id=session_id).count() == 0
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


def test_client_consultation_repairs_claims_about_unprovided_document_contents():
    class SequenceClient(MockLLMClient):
        def __init__(self):
            super().__init__()
            self.responses = [
                (
                    "The delivery was late. The Bill of Lading documents the moisture damage details. "
                    "The force majeure clause excuses the delay under the contract terms."
                ),
                (
                    "The shipment arrived eighteen days late, and we found moisture damage to 1,200 sensors. "
                    "I do not know when or how the moisture entered the containers."
                ),
            ]

        async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
            self.call_history.append(list(messages))
            from app.core.llm.base import LLMResponse

            return LLMResponse(text=self.responses.pop(0), model="test-client")

    llm = SequenceClient()
    app.dependency_overrides[get_llm_service] = lambda: llm
    session_id, headers = _create_session()
    base = f"/api/v1/sessions/{session_id}/client-consultation"
    try:
        response = client.post(
            base,
            headers=headers,
            json={"request_id": str(uuid.uuid4()), "question": "What do you know about the delay and damage?"},
        )
        assert response.status_code == 201
        assert "Bill of Lading" not in response.json()["answer"]
        assert "force majeure clause" not in response.json()["answer"].lower()
        assert "1,200 sensors" in response.json()["answer"]
        assert len(llm.call_history) == 2
        assert "Do not invent or describe any document contents." in llm.call_history[1][-1].content
        assert "Do not invent or infer contract clauses" in llm.call_history[1][-1].content
        with SessionLocal() as db:
            saved = db.query(ClientConsultationExchange).filter_by(session_id=session_id).one()
            assert "Bill of Lading" not in saved.answer
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


def test_client_consultation_repairs_internal_dossier_language_to_natural_first_person():
    class SequenceClient(MockLLMClient):
        def __init__(self):
            super().__init__()
            self.responses = [
                "Yes, I am truthful within the context of our conversation and the information I have.",
            ]

        async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
            self.call_history.append(list(messages))
            from app.core.llm.base import LLMResponse

            return LLMResponse(text=self.responses.pop(0), model="test-client")

    llm = SequenceClient()
    app.dependency_overrides[get_llm_service] = lambda: llm
    session_id, headers = _create_session()
    try:
        response = client.post(
            f"/api/v1/sessions/{session_id}/client-consultation",
            headers=headers,
            json={"request_id": str(uuid.uuid4()), "question": "Are you truthful?"},
        )
        assert response.status_code == 201
        assert response.json()["answer"] == "Yes, I am truthful"
        assert len(llm.call_history) == 1
        with SessionLocal() as db:
            saved = db.query(ClientConsultationExchange).filter_by(session_id=session_id).one()
            assert "dossier" not in saved.answer.lower()
            assert db.query(Turn).filter_by(session_id=session_id).count() == 0
    finally:
        app.dependency_overrides.pop(get_llm_service, None)


def test_client_consultation_repairs_unknown_damage_timing_instead_of_equating_discovery_with_occurrence():
    class SequenceClient(MockLLMClient):
        def __init__(self):
            super().__init__()
            self.responses = [
                "The damage occurred upon arrival on June 2, 2025.",
                "We discovered the damage when the shipment arrived, but I do not know when it happened.",
            ]

        async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
            self.call_history.append(list(messages))
            from app.core.llm.base import LLMResponse

            return LLMResponse(text=self.responses.pop(0), model="test-client")

    assert _claims_damage_timing_at_arrival("The damage occurred upon arrival.")
    assert _claims_damage_timing_at_arrival(
        "The moisture damage occurred upon delivery of the consignment on June 2, 2025."
    )
    assert _claims_damage_timing_at_arrival(
        "The moisture damage to the optical sensors occurred upon their arrival at our facility on June 2, 2025."
    )
    assert _claims_damage_timing_at_arrival(
        "The moisture damage occurred upon the delivery of the consignment on June 2, 2025."
    )
    assert not _claims_damage_timing_at_arrival(
        "We found the damage on delivery, but I do not know when it occurred."
    )
    assert not _claims_damage_timing_at_arrival("We found the damage upon arrival, but do not know when it occurred.")
    assert _claims_internal_context("I am answering based on the provided background and documents.")
    assert _claims_internal_context("Yes, within the context of the known situation and business background provided.")
    assert _claims_internal_context("I do not have the document contents to discuss, only the titles.")
    assert _is_off_topic_for_personal_assurance(
        "Are you truthful?", "Yes, I am truthful within the context of our conversation."
    )
    assert _trim_assurance_context(
        "Are you truthful?", "Yes, I am truthful within the context of our conversation and information I have."
    ) == "Yes, I am truthful"
    assert _trim_assurance_context(
        "When was the shipment delivered?", "Based on the record, it arrived on June 2."
    ) == "Based on the record, it arrived on June 2."
    assert not _is_off_topic_for_personal_assurance(
        "When was the shipment delivered?", "I do not know the exact time."
    )
    assert _claims_internal_context("The case established that damage was found upon arrival.")
    assert _claims_internal_context("I am not a legal advisor.")

    llm = SequenceClient()
    app.dependency_overrides[get_llm_service] = lambda: llm
    session_id, headers = _create_session()
    try:
        response = client.post(
            f"/api/v1/sessions/{session_id}/client-consultation",
            headers=headers,
            json={"request_id": str(uuid.uuid4()), "question": "When exactly did the damage occur?"},
        )
        assert response.status_code == 201
        answer = response.json()["answer"]
        assert "discovered" in answer.lower()
        assert "do not know when it happened" in answer.lower()
        assert len(llm.call_history) == 2
    finally:
        app.dependency_overrides.pop(get_llm_service, None)
