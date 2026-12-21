import json
import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.llm import LLMResponse
from app.core.opposing_counsel.prompts import (
    build_party_specific_opposing_prompt,
    parse_opposing_counsel_llm_response,
    unprovided_contract_term_violations,
)
from app.core.opposing_counsel.service import OpposingCounselService
from app.core.orchestration.rules import resolve_default_witness
from app.db import SessionLocal
from app.deps import get_opposing_counsel_service
from app.main import app
from app.models import Turn


class SequenceLLMClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.call_history = []

    async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
        self.call_history.append(messages)
        return LLMResponse(text=self.responses.pop(0), model="phase8b2-test")


def test_witness_selection_follows_student_party_for_both_exam_stages():
    witnesses = [
        SimpleNamespace(id="claimant-witness", role="Procurement Director, Claimant"),
        SimpleNamespace(id="defendant-witness", role="Fleet Operations, Defendant"),
    ]

    assert resolve_default_witness(2, witnesses, "claimant") == "claimant-witness"
    assert resolve_default_witness(3, witnesses, "claimant") == "defendant-witness"
    assert resolve_default_witness(2, witnesses, "defendant") == "defendant-witness"
    assert resolve_default_witness(3, witnesses, "defendant") == "claimant-witness"


def test_defendant_student_gets_opposing_claimant_role_in_counsel_prompt():
    messages = build_party_specific_opposing_prompt(
        context_str="STUDENT ROLE: Defendant Counsel\nPresentation: doc-1 [PRESENTED; ADMISSION NOT RECORDED]",
        latest_submission="The claimant has not proven its requested damages.",
        opposing_party="Nova Systems Ltd",
        opposing_counsel="Claimant Counsel",
        opposing_role="Claimant",
        student_role="Defendant",
        stage_index=1,
    )

    system = messages[0].content
    assert "advocate for Nova Systems Ltd (Claimant)" in system
    assert "student represents the Defendant" in system
    assert "Never switch these roles" in system
    assert "not necessarily admitted" in system
    assert "student's latest saved submission" in system


def test_defendant_side_counsel_repair_keeps_party_assignment_and_uses_one_bounded_retry():
    submission = (
        "The agreement required delivery by May 15. The shipment arrived June 2, eighteen days later. "
        "I rely on the Master Freight Agreement to confirm the deadline."
    )
    repeated = {
        "spoken_text": submission,
        "advocate_strategy": None,
        "objection_raised": None,
        "next_recommended_speaker": "judge",
    }
    repaired = {
        "spoken_text": "The agreed date is clear, but the claimant still must support the loss and causal link it asserts.",
        "advocate_strategy": "challenge_causation",
        "objection_raised": None,
        "next_recommended_speaker": "judge",
    }
    llm = SequenceLLMClient([json.dumps(repeated), json.dumps(repaired)])
    app.dependency_overrides[get_opposing_counsel_service] = lambda: OpposingCounselService(llm_client=llm)
    try:
        with TestClient(app) as client:
            email = f"phase8b2-role-{uuid.uuid4().hex[:10]}@courtly.dev"
            registration = client.post(
                "/api/v1/auth/register",
                json={"email": email, "password": "StrongPassword123!", "full_name": "Synthetic QA Advocate"},
            )
            token = client.post(
                "/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"}
            ).json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            created = client.post(
                "/api/v1/sessions",
                headers=headers,
                json={"case_slug": "contract_breach_demo", "student_side": "defendant_counsel"},
            )
            session_id = created.json()["id"]
            saved = client.post(
                f"/api/v1/sessions/{session_id}/turns", headers=headers, json={"text": submission}
            )
            assert saved.status_code in (200, 201)
            response = client.post(
                f"/api/v1/sessions/{session_id}/opposing-counsel/respond",
                headers=headers,
                json={"user_prompt": submission},
            )

        assert registration.status_code == 201
        assert response.status_code == 200
        assert response.json()["text"] == repaired["spoken_text"]
        assert len(llm.call_history) == 2
        prompt_text = "\n".join(message.content for message in llm.call_history[1])
        assert "advocate for Nova Systems Ltd (Claimant)" in prompt_text
        assert "student represents the Defendant" in prompt_text
        with SessionLocal() as db:
            assert db.query(Turn).filter_by(session_id=session_id, speaker_type="opposing_counsel").count() == 1
    finally:
        app.dependency_overrides.pop(get_opposing_counsel_service, None)


def test_counsel_parser_removes_serialized_metadata_from_spoken_dialogue():
    parsed = parse_opposing_counsel_llm_response(
        "**Spoken Text**: The record leaves the causal link unresolved.\n"
        "**Advocate Strategy**: challenge_causation\n"
        "**Next Recommended Speaker**: judge",
        0,
    )
    assert parsed["spoken_text"] == "The record leaves the causal link unresolved."

    empty = parse_opposing_counsel_llm_response(
        '{"advocate_strategy": "challenge_causation"}', 0
    )
    assert empty["spoken_text"] == ""
    markdown = parse_opposing_counsel_llm_response("**A concise courtroom response.**", 0)
    assert markdown["spoken_text"] == "A concise courtroom response."


def test_counsel_validator_rejects_unprovided_contract_notice_terms_but_allows_agreed_deadline():
    records = [
        "The contract required delivery by May 15, 2025.",
        "The full contract text and additional terms are not supplied.",
    ]
    unsupported = unprovided_contract_term_violations(
        "The agreement does not specify a particular notice procedure. Timely notice is a condition precedent to liability.",
        records,
    )
    supported = unprovided_contract_term_violations(
        "The written agreement required delivery by May 15, and the record establishes that delivery was late.",
        records,
    )
    assert unsupported == ["asserts a contract term or absence that the supplied case records do not establish"]
    assert supported == []

    deadline_denial = unprovided_contract_term_violations(
        "The Master Freight Agreement does not specify an exact delivery date or time.", records
    )
    assert deadline_denial == ["denies the established delivery deadline"]
    unsupported_scope = unprovided_contract_term_violations(
        "The Master Freight Agreement only sets the agreed deadline.", records
    )
    assert unsupported_scope == ["asserts a contract term or absence that the supplied case records do not establish"]


def test_disposable_test_database_integrity_is_ok():
    with SessionLocal() as db:
        assert db.execute(text("PRAGMA integrity_check")).scalar() == "ok"
