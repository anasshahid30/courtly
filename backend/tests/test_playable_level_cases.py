import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.client_consultation import assigned_client_context
from app.core.config import settings
from app.core.context.service import CourtroomContextService
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.witness.prompts import build_witness_prompt
from app.db import SessionLocal
from app.main import app
from app.models import User
from app.seed import seed

client = TestClient(app)

CASES = [
    ("contract_breach_demo", 1),
    ("level2_shifa_v_mehran_pk_v2", 2),
    ("level3_elmwood_partnership_pk_v1", 3),
    ("level4_indus_v_pakgrid_pk_v1", 4),
    ("level5_karachi_gateway_v_crescent_pk_v1", 5),
]


@pytest.fixture(autouse=True)
def ensure_cases_seeded():
    seed()


@pytest.mark.parametrize(("slug", "level"), CASES)
def test_case_dossier_is_complete_and_loads_for_its_level(slug, level, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_GUEST_ALL_LEVELS", True)
    monkeypatch.setattr(settings, "COURTLY_ENV", "development")
    listed = client.get("/api/v1/simulations").json()
    case_summary = next(item for item in listed if item["slug"] == slug)
    assert case_summary["level_number"] == level
    assert case_summary["summary"]
    assert case_summary["difficulty"] == {1: "beginner", 2: "intermediate", 3: "advanced", 4: "expert", 5: "expert_plus"}[level]
    assert case_summary["learning_objectives"]

    guest = client.post("/api/v1/auth/guest", json={"case_slug": slug}).json()
    response = client.get(
        f"/api/v1/simulations/{slug}/case-file?session_id={guest['session_id']}",
        headers={"Authorization": f"Bearer {guest['access_token']}"},
    )
    assert response.status_code == 200
    dossier = response.json()
    for key in (
        "slug", "title", "summary", "parties", "agreed_facts", "disputed_facts",
        "chronology", "legal_issues", "party_positions", "requested_remedies",
        "learning_objectives", "documents", "witnesses", "student_case_materials",
        "student_preparation_guide", "fictional",
    ):
        assert dossier.get(key), f"{slug} is missing {key}"
    assert dossier["fictional"] is True
    assert {party["role"] for party in dossier["parties"]} >= {"Claimant", "Defendant"}
    assert len({item["id"] for item in dossier["documents"]}) == len(dossier["documents"])
    assert len({item["id"] for item in dossier["witnesses"]}) == len(dossier["witnesses"])
    assert all(item.get("description") for item in dossier["documents"])
    assert all(item.get("background") and item.get("statement_summary") for item in dossier["witnesses"])


def test_level_five_agreed_facts_use_the_named_claimant(monkeypatch):
    monkeypatch.setattr(settings, "DEMO_GUEST_ALL_LEVELS", True)
    monkeypatch.setattr(settings, "COURTLY_ENV", "development")
    slug = "level5_karachi_gateway_v_crescent_pk_v1"
    guest = client.post("/api/v1/auth/guest", json={"case_slug": slug}).json()
    response = client.get(
        f"/api/v1/simulations/{slug}/case-file?session_id={guest['session_id']}",
        headers={"Authorization": f"Bearer {guest['access_token']}"},
    )
    assert response.status_code == 200
    dossier = response.json()
    claimant = next(party for party in dossier["parties"] if party["role"] == "Claimant")

    assert claimant["name"] == "Karachi Gateway Logistics Consortium (Pvt.) Ltd"
    assert claimant["name"] in " ".join(dossier["agreed_facts"])
    assert "North Quay Port Consortium" not in " ".join(dossier["agreed_facts"])


@pytest.mark.parametrize(("slug", "level"), CASES)
def test_guest_session_binds_to_selected_case_and_all_ai_context_is_case_isolated(slug, level, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_GUEST_ALL_LEVELS", True)
    monkeypatch.setattr(settings, "COURTLY_ENV", "development")
    guest_response = client.post("/api/v1/auth/guest", json={"case_slug": slug})
    assert guest_response.status_code == 201
    guest = guest_response.json()
    headers = {"Authorization": f"Bearer {guest['access_token']}"}
    session = client.get(f"/api/v1/sessions/{guest['session_id']}", headers=headers).json()
    assert session["case_slug"] == slug
    assert session["level_number"] == level

    db = SessionLocal()
    try:
        user = db.get(User, guest["guest_id"])
        assert user is not None
        user._jwt_claims = jwt.decode(guest["access_token"], SECRET_KEY, algorithms=[ALGORITHM])
        context_service = CourtroomContextService()
        context = context_service.build_context(guest["session_id"], user, db, max_transcript_turns=0)
        assert context.case.slug == slug
        assert context.case.level_number == level
        judge_context = context_service.formatter.format_context_for_prompt(context, "judge")
        counsel_context = context_service.formatter.format_context_for_prompt(context, "opposing_counsel")
        expected_difficulty = {1: "Beginner:", 2: "Intermediate:", 3: "Advanced:", 4: "Expert:", 5: "Expert+:"}[level]
        assert expected_difficulty in judge_context
        assert expected_difficulty in counsel_context
        assert "DIFFICULTY EXPECTATIONS" not in context_service.formatter.format_context_for_prompt(context, "witness")
        assert context.case.parties[0].name in judge_context
        evaluator_context = context_service.formatter.format_context_for_prompt(context, "evaluator")
        assert context.case.title in evaluator_context
        assert context.case.parties[0].name in evaluator_context
        assert all(item.id for item in context.case.evidence_bundle)
        assert all(item.id for item in context.case.witnesses)

        if level > 1:
            formatted = context_service.formatter.format_context_for_prompt(context, "opposing_counsel")
            assert "Nova Systems" not in formatted
            assert "Solis Logistics" not in formatted
            assert "Nova Systems" not in evaluator_context
            assert "Solis Logistics" not in evaluator_context
        witness = build_witness_prompt(context, context.case.witnesses[0], stage_index=2)
        witness_prompt = "\n".join(message.content for message in witness)
        assert context.case.witnesses[0].name in witness_prompt
        assert context.case.title in witness_prompt

        client_name, party_description, facts, bundle, goals = assigned_client_context(guest["session_id"], user, db)
        assert client_name == context.case.parties[0].name
        assert party_description
        assert facts and bundle
        assert isinstance(goals, list)
        if level > 1:
            assert "Nova Systems" not in " ".join([client_name, party_description, *facts, *bundle, *goals])
    finally:
        db.close()
