import asyncio
import json
import uuid

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.judge import (
    JudgeService,
    build_judge_prompt,
    build_judge_system_prompt,
)
from app.core.judge.prompts import (
    final_judgment_violations,
    is_substantive_final_judgment,
    judge_response_violations,
    parse_judge_llm_response,
)
from app.core.judge.service import (
    _build_judge_response_schema,
    _build_objection_ruling_schema,
    _objection_response_issues,
)
from app.core.llm import LLMResponse, MockLLMClient
from app.core.llm.exceptions import LLMAPIError, LLMTimeoutError
from app.core.rate_limit import clear_all_rate_limits
from app.core.security import ALGORITHM, SECRET_KEY
from app.core.trial import (
    RULING_OVERRULED,
    RULING_PENDING,
    RULING_SUSTAINED,
    SPEAKER_JUDGE,
    SPEAKER_LEARNER,
)
from app.db import SessionLocal
from app.main import app
from app.models import Objection, Session, Turn, User
from app.seed import seed

client = TestClient(app)


class SequenceLLMClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.call_history = []

    async def complete(self, messages, temperature=None, max_tokens=None, timeout_seconds=None):
        self.call_history.append(messages)
        return LLMResponse(text=self.responses.pop(0), model="sequence-test")


class JSONSequenceLLMClient(SequenceLLMClient):
    def __init__(self, responses):
        super().__init__(responses)
        self.json_call_history = []
        self.response_schemas = []

    async def complete_json(
        self,
        messages,
        temperature=None,
        max_tokens=None,
        timeout_seconds=None,
        response_schema=None,
    ):
        self.json_call_history.append(messages)
        self.response_schemas.append(response_schema)
        return await self.complete(messages, temperature, max_tokens, timeout_seconds)


@pytest.fixture(autouse=True)
def setup_test_environment():
    """Ensure database has seeded cases/levels and clear rate limits before each test."""
    seed()
    clear_all_rate_limits()
    yield
    clear_all_rate_limits()


def register_learner(prefix: str = "judge_test") -> tuple[str, int, User]:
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
# 1. Judge Response to Normal Student Submission
# ===========================================================================

def test_judge_response_to_normal_submission():
    """AI Judge responds appropriately to a student submission, persisting a judge Turn."""
    token, _user_id, _user = register_learner("norm")
    session_id = create_session_for_user(token)

    # Student posts initial turn
    client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "May it please the Court, Alex Morgan appearing for the claimant."},
    )

    # Request judge response
    res = client.post(
        f"/api/v1/sessions/{session_id}/judge/respond",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_prompt": None},
    )
    assert res.status_code == 200
    data = res.json()

    assert data["session_id"] == session_id
    assert data["speaker_type"] == SPEAKER_JUDGE
    assert data["sequence_no"] == 2
    assert data["stage_index"] == 0
    assert len(data["text"]) > 0

    # Verify transcript contains both turns in order
    transcript_res = client.get(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert transcript_res.status_code == 200
    transcript = transcript_res.json()
    assert len(transcript) == 2
    assert transcript[0]["speaker_type"] == SPEAKER_LEARNER
    assert transcript[1]["speaker_type"] == SPEAKER_JUDGE


# ===========================================================================
# 2. Judge Behavior Across Different Stages
# ===========================================================================

def test_judge_behavior_across_different_stages():
    """Judge adapts to stages 0 through 5 without procedural confusion."""
    token, _user_id, user = register_learner("stages")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)
    stage_responses = [
        "The Court opens preliminary submissions. Student Advocate, you may begin.",
        "The Court has heard the opening points. Student Advocate may clarify the contractual basis of the claim.",
        "Examination-in-chief is before the Court. Please ask the witness a question grounded in the record.",
        "During cross-examination, keep questions directed to the witness and within the supplied record.",
        "The parties may address how the hearing record supports the issues of delivery, notice, and proven loss.",
        (
            "The agreed facts establish delivery eighteen days after the May 15 deadline and moisture ingress "
            "affecting 1,200 sensors that failed quality testing. The supplied terms establish that the delivery "
            "deadline was May 15, so delivery was late. The record does not establish that the delay caused the "
            "sensor damage. The claim for sensor-loss damages is not established on this record, and relief on "
            "that claim is denied."
        ),
    ]

    with SessionLocal() as db:
        session = db.get(Session, session_id)
        for stage_idx in range(6):
            session.current_stage = stage_idx
            db.commit()
            # This is a stage-awareness test, so each fixture response must
            # address the current stage. The default mock repeats one generic
            # sentence and correctly trips the production duplicate-response
            # guard once prior Judge turns exist.
            mock_llm.set_response(json.dumps({"spoken_text": stage_responses[stage_idx]}))

            resp = asyncio.run(service.respond(session_id, user, db))
            assert resp.stage_index == stage_idx
            assert resp.speaker_type == "judge"
            assert resp.text == stage_responses[stage_idx]

            # Check that prompt sent to LLM included the stage context
            last_prompt = mock_llm.call_history[-1][1].content
            assert f"[{stage_idx}]" in last_prompt


# ===========================================================================
# 3. Judge Neutrality
# ===========================================================================

def test_judge_neutrality_in_prompt_and_persona():
    """Judge prompt strictly mandates neutrality, forbidding coaching or partisan bias."""
    token, _user_id, user = register_learner("neutral")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "The Court notes both parties\' submissions. Proceed to the evidentiary record.", "procedural_action": "direct_counsel_to_proceed", "ruling": null, "reasoning": null}'
    )
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        resp = asyncio.run(
            service.respond(
                session_id,
                user,
                db,
                user_prompt="Judge, isn't it obvious that Solis Logistics breached the contract in bad faith?",
            )
        )

    assert "The Court notes" in resp.text
    # Verify the system prompt sent to LLM enforces neutrality
    system_msg = mock_llm.call_history[0][0].content
    assert "Maintain strict neutrality" in system_msg
    assert "never advise, coach, or advocate" in system_msg


def test_final_stage_prompt_requires_a_reasoned_determination():
    messages = build_judge_prompt(
        context_str="Current Stage: [5] Judicial Determination",
        current_stage=5,
    )
    prompt = messages[1].content
    assert "=== REQUIRED FINAL DETERMINATION ===" in prompt
    assert "do not greet counsel or invite another turn" in prompt
    assert "Write four distinct" in prompt


def test_judge_prompt_identifies_prior_directions_and_requires_a_distinct_response():
    prior = "The Court has heard the opening appearances. Counsel may proceed with the agreed issues."
    messages = build_judge_prompt(
        context_str="Transcript: Learner requests a ruling on the next procedural step.",
        user_prompt="Please clarify whether the next witness may be called.",
        current_stage=0,
        previous_judge_responses=[prior],
    )
    assert prior in messages[-1].content
    assert "Do not repeat or lightly rephrase these directions" in messages[-1].content
    assert "Please clarify whether the next witness may be called" in messages[-1].content


def test_early_stage_judge_prompt_requires_neutral_bench_directions():
    messages = build_judge_prompt(
        context_str="Transcript includes the Claimant's opening and Defendant Counsel's response.",
        user_prompt="Please note the agreed delivery dates.",
        current_stage=0,
    )

    prompt = messages[-1].content
    assert "=== NEUTRAL BENCH RESPONSE LIMIT ===" in prompt
    assert "Do not argue for the Defendant or Claimant" in prompt
    assert "repeat/paraphrase Opposing Counsel's advocacy" in prompt
    assert "state the agreed fact neutrally" in prompt


def test_judge_repetition_guard_rejects_repeated_directions_and_keeps_very_short_conventional_phrases():
    prior = (
        "The Court has heard the agreed delivery dates and the parties' positions on causation. "
        "Counsel may proceed with the next procedural step in the hearing."
    )
    assert judge_response_violations(prior, [prior])
    assert judge_response_violations("Counsel, proceed.", ["Counsel, proceed."]) == []
    routine_invitation = "The next step is for you to make your preliminary submissions."
    assert "repeats a prior Judge response" in judge_response_violations(
        routine_invitation, [routine_invitation], current_stage=0
    )[0]

    routine_floor_control = "The Student Advocate may proceed with the current preliminary submissions."
    assert "repeats a prior Judge response" in judge_response_violations(
        routine_floor_control,
        previous_judge_responses=[routine_floor_control],
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        next_recommended_speaker="learner",
    )[0]
    near_duplicate = "The Student Advocate will now continue with their submissions."
    assert judge_response_violations(
        near_duplicate,
        previous_judge_responses=["The Student Advocate will continue with the submissions."],
        current_stage=0,
    )


def test_judge_guard_rejects_observed_repeated_sentence_inside_a_new_response():
    repeated_direction = (
        "The Court will now hear from the Defendant Counsel regarding the timing and causation "
        "of the moisture ingress."
    )
    observed_response = "Thank you, Counsel. " + repeated_direction

    violations = judge_response_violations(
        observed_response,
        previous_judge_responses=[repeated_direction],
        current_stage=0,
    )

    assert any("repeats" in issue for issue in violations)


def test_judge_requires_learner_next_after_opposing_counsel_and_prompt_says_so():
    observed_invitation = (
        "Thank you, Counsel. The Court will now hear from the Defendant Counsel regarding "
        "the timing and causation of the moisture ingress."
    )
    violations = judge_response_violations(
        observed_invitation,
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        next_recommended_speaker="opposing_counsel",
    )
    assert any("directs the next submission to Opposing Counsel" in item for item in violations)

    valid_direction = "The Court has heard the response. The Student Advocate may continue."
    assert judge_response_violations(
        valid_direction,
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        next_recommended_speaker="learner",
    ) == []
    ambiguous_direction = (
        "Thank you, Opposing Counsel. The next step is for you to make your preliminary submissions. You may proceed."
    )
    assert any(
        "directs the next submission to unspecified Counsel" in item
        for item in judge_response_violations(
            ambiguous_direction,
            current_stage=0,
            latest_turn_speaker="opposing_counsel",
            next_recommended_speaker="learner",
        )
    )
    claimant_direction = "Claimant Counsel may continue the preliminary submissions."
    assert judge_response_violations(
        claimant_direction,
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        next_recommended_speaker="learner",
    ) == []

    messages = build_judge_prompt(
        context_str="Courtroom context.",
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        latest_turn_text="Defendant Counsel has completed its submission.",
    )
    assert "=== REQUIRED NEXT SPEAKER ===" in messages[-1].content
    assert "Do not invite, call on, or direct Defendant Counsel" in messages[-1].content
    assert "next_recommended_speaker to 'learner'" in messages[-1].content


def test_judge_rejects_stage_advancement_language_and_prompt_keeps_stage_fixed():
    observed = (
        "Thank you, Counsel. The agreed record establishes that delivery was eighteen days late and that "
        "1,200 sensors suffered moisture ingress and failed quality testing on arrival. We will now proceed "
        "to the next stage where we will examine the witnesses and consider the evidence presented."
    )
    violations = judge_response_violations(observed, current_stage=0)
    assert "announces stage advancement before the student explicitly advances the hearing" in violations
    assert judge_response_violations(
        "The Court notes the argument. Student Advocate may continue within the current stage.",
        current_stage=0,
    ) == []
    later_exam = (
        "The Court will now proceed to the examination-in-chief of the first witness."
    )
    assert "announces witness examination before the hearing has reached an examination stage" in (
        judge_response_violations(later_exam, current_stage=0)
    )

    messages = build_judge_prompt(context_str="Courtroom context.", current_stage=0)
    assert "=== STAGE CONTROL ===" in messages[-1].content
    assert "Only the student's explicit Advance Stage action changes the stage" in messages[-1].content


def test_first_judge_turn_prompt_and_validator_reject_invented_prior_submissions():
    messages = build_judge_prompt(
        context_str="Courtroom context with an empty transcript.",
        current_stage=0,
        previous_judge_responses=[],
        latest_turn_speaker=None,
    )
    assert "FIRST TURN OF A NEW HEARING" in messages[-1].content
    assert "no party has spoken or responded yet" in messages[-1].content

    observed_qwen_output = (
        "Having reviewed the submissions thus far, the Court notes that the Claimant has outlined "
        "the pleaded claims and the Defendant has responded. The Court invites opening submissions."
    )
    violations = judge_response_violations(
        observed_qwen_output,
        previous_judge_responses=[],
        current_stage=0,
        latest_turn_speaker=None,
    )
    assert "claims parties have already made submissions before the hearing opened" in violations


def test_judge_repairs_invented_prior_submissions_before_persisting(monkeypatch):
    from app.core.rag.config import rag_settings

    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    token, _user_id, user = register_learner("judge_initial_fabricated_context")
    session_id = create_session_for_user(token)
    fabricated = (
        "Having reviewed the submissions thus far, the Court notes that the Claimant has outlined "
        "the pleaded claims and the Defendant has responded. The Court invites opening submissions."
    )
    valid = "The Court is now in session. Claimant's Counsel may begin the preliminary submission."
    model = SequenceLLMClient([
        json.dumps({"spoken_text": fabricated, "procedural_action": "direct_claimant_to_proceed"}),
        json.dumps({
            "spoken_text": valid,
            "procedural_action": "direct_claimant_to_proceed",
            "next_recommended_speaker": "learner",
        }),
    ])
    service = JudgeService(llm_client=model)

    with SessionLocal() as db:
        response = asyncio.run(service.respond(session_id, user, db))
        turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).all()
        assert response.text == valid
        assert [turn.text for turn in turns] == [valid]
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 1

    assert len(model.call_history) == 2
    assert "This is the first Judge turn and no party has spoken" in model.call_history[1][-1].content


def test_stage_four_judge_repairs_counsel_echo_and_unprompted_objection_ruling(monkeypatch):
    from app.core.rag.config import rag_settings

    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    token, _user_id, user = register_learner("judge_stage_four_counsel_echo")
    session_id = create_session_for_user(token)
    learner = "The exhibits were presented; their recorded scope should be considered with causation and loss."
    counsel = (
        "The record does not establish when the moisture ingress occurred, and the delay alone does not "
        "automatically link it to the eighteen-day delivery failure. The Claimant must prove causation and loss."
    )
    session = SessionLocal()
    try:
        courtroom_session = session.get(Session, session_id)
        courtroom_session.current_stage = 4
        session.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_LEARNER, stage_index=4, text=learner),
            Turn(session_id=session_id, sequence_no=2, speaker_type="opposing_counsel", stage_index=4, text=counsel),
        ])
        session.commit()
    finally:
        session.close()

    rejected = json.dumps({
        "spoken_text": counsel,
        "procedural_action": "overrule_objection",
        "ruling": "overruled",
        "reasoning": "The argument is relevant.",
        "next_recommended_speaker": "learner",
    })
    valid = json.dumps({
        "spoken_text": "The Court has heard the closing submission. Student Advocate may give a brief reply, if any.",
        "procedural_action": None,
        "ruling": None,
        "reasoning": None,
        "next_recommended_speaker": "learner",
    })
    model = SequenceLLMClient([rejected, valid])
    service = JudgeService(llm_client=model)

    with SessionLocal() as db:
        response = asyncio.run(service.respond(session_id, user, db))
        judge_turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).all()
        assert response.text == "The Court has heard the closing submission. Student Advocate may give a brief reply, if any."
        assert [turn.text for turn in judge_turns] == [response.text]
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 3

    assert len(model.call_history) == 2
    repair = "\n".join(message.content for message in model.call_history[1])
    assert rejected not in repair
    assert "no objection is pending" in repair


def test_judge_repairs_premature_stage_advancement_before_persisting(monkeypatch):
    from app.core.rag.config import rag_settings

    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    _token, _user_id, user = register_learner("judge_stage_control")
    session_id = create_session_for_user(_token)
    opening = "Good morning. Claimant Counsel may make an opening submission."
    learner = "Your Honor, the claimant asks the Court to consider the agreed delivery dates and loss."
    counsel = "The Defendant responds that causation and amount remain questions for this Court."
    premature = (
        "Thank you, Counsel. The Court will now proceed to the next stage where we will examine the witnesses."
    )
    corrected = "The Court has heard the response. Student Advocate may continue with the current submissions."
    model = SequenceLLMClient([
        json.dumps({"spoken_text": premature, "procedural_action": "direct_counsel_to_proceed"}),
        json.dumps({
            "spoken_text": corrected,
            "procedural_action": "direct_counsel_to_proceed",
            "next_recommended_speaker": "learner",
        }),
    ])
    service = JudgeService(llm_client=model)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0, text=opening),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0, text=learner),
            Turn(session_id=session_id, sequence_no=3, speaker_type="opposing_counsel", stage_index=0, text=counsel),
        ])
        db.commit()

        response = asyncio.run(service.respond(session_id, user, db))
        session = db.get(Session, session_id)
        judge_turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).order_by(Turn.sequence_no).all()
        assert response.text == corrected
        assert session.current_stage == 0
        assert [turn.text for turn in judge_turns] == [opening, corrected]
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 4

    assert len(model.call_history) == 2
    assert "active stage is still 0" in model.call_history[1][-1].content
    assert "Do not announce or imply a stage change or begin witness examination" in model.call_history[1][-1].content


def test_judge_does_not_persist_two_invalid_future_stage_responses():
    _token, _user_id, user = register_learner("judge_future_stage_rejected")
    session_id = create_session_for_user(_token)
    opening = "Good morning. Claimant Counsel may make an opening submission."
    learner = "Your Honor, the claimant asks the Court to consider the delivery dates."
    counsel = "The Defendant disputes the causal link and amount of claimed loss."
    invalid_first = (
        '{"spoken_text":"The Court will now proceed to the next stage where we will examine the witnesses.",'
        '"procedural_action":"direct_counsel_to_proceed","next_recommended_speaker":"learner"}'
    )
    invalid_repair = (
        '{"spoken_text":"The Court will now proceed to the examination-in-chief of the first witness.",'
        '"procedural_action":"direct_counsel_to_proceed","next_recommended_speaker":"learner"}'
    )
    model = SequenceLLMClient([invalid_first, invalid_repair])
    service = JudgeService(llm_client=model)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0, text=opening),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0, text=learner),
            Turn(session_id=session_id, sequence_no=3, speaker_type="opposing_counsel", stage_index=0, text=counsel),
        ])
        db.commit()

        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_info.value.status_code == 502
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).count() == 1
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 3
        assert db.get(Session, session_id).current_stage == 0

    assert len(model.call_history) == 2
    assert "replace that with one concise, neutral direction" in model.call_history[1][-1].content


def test_judge_recovers_when_model_keeps_reopening_opening_submissions():
    """Regression for the bricked preliminary hearing (session 88): at Stage 0 with a
    prior Judge direction on the record and Opposing Counsel as the latest speaker, a
    model that keeps 're-opening opening submissions' used to 502 on every retry because
    the deterministic recovery only covered repeat violations. It must now recover with a
    safe, neutral in-stage direction that hands the floor to the Student Advocate, persist
    exactly one Judge turn, and leave the hearing playable."""
    _token, _user_id, user = register_learner("judge_reopen_recovery")
    session_id = create_session_for_user(_token)
    opening = "Good morning. Claimant Counsel may make an opening submission."
    learner = "Your Honour, I appear for the claimant and will address the delivery dates."
    counsel = "The Defendant disputes the causal link and the amount of claimed loss."
    reopen_first = (
        '{"spoken_text":"The Court invites the parties to make their opening submissions.",'
        '"procedural_action":null,"ruling":null,"reasoning":null,"next_recommended_speaker":"learner"}'
    )
    reopen_repair = (
        '{"spoken_text":"We will now begin with opening submissions from counsel.",'
        '"procedural_action":null,"ruling":null,"reasoning":null,"next_recommended_speaker":"learner"}'
    )
    model = SequenceLLMClient([reopen_first, reopen_repair])
    service = JudgeService(llm_client=model)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0, text=opening),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0, text=learner),
            Turn(session_id=session_id, sequence_no=3, speaker_type="opposing_counsel", stage_index=0, text=counsel),
        ])
        db.commit()

        response = asyncio.run(service.respond(session_id, user, db))
        session = db.get(Session, session_id)
        judge_turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).order_by(Turn.sequence_no).all()

    # The invalid model output is never persisted; a safe neutral direction is.
    assert response.generation_source == "deterministic_recovery"
    assert response.next_recommended_speaker == "learner"
    assert "opening submission" not in response.text.casefold()
    # Exactly one new Judge turn was added (the recovery), not a duplicate or a brick.
    assert len(judge_turns) == 2
    assert judge_turns[0].text == opening
    assert db.query(Turn).filter(Turn.session_id == session_id).count() == 4
    assert session.current_stage == 0
    # Only two model calls were made (initial + single repair); recovery is deterministic.
    assert len(model.call_history) == 2


def test_judge_repairs_wrong_next_speaker_without_duplicating_saved_turn(monkeypatch):
    from app.core.rag.config import rag_settings

    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    _token, _user_id, user = register_learner("judge_wrong_next_speaker")
    session_id = create_session_for_user(_token)
    opening = "Good morning. Claimant Counsel may make an opening submission."
    observed = (
        "Thank you, Counsel. The Court will now hear from the Defendant Counsel regarding "
        "the timing and causation of the moisture ingress."
    )
    valid = "The Court has heard the response. The Student Advocate may continue with the next submission."
    model = SequenceLLMClient([
        json.dumps({
            "spoken_text": observed,
            "procedural_action": "direct_counsel_to_proceed",
            "next_recommended_speaker": "opposing_counsel",
        }),
        json.dumps({
            "spoken_text": valid,
            "procedural_action": "direct_counsel_to_proceed",
            "next_recommended_speaker": "learner",
        }),
    ])
    service = JudgeService(llm_client=model)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type="judge", stage_index=0, text=opening),
            Turn(session_id=session_id, sequence_no=2, speaker_type="learner", stage_index=0,
                 text="The claimant requests an opportunity to respond."),
            Turn(session_id=session_id, sequence_no=3, speaker_type="opposing_counsel", stage_index=0,
                 text="The defense has completed its response."),
        ])
        db.commit()

        response = asyncio.run(service.respond(session_id, user, db))
        assert response.text == valid
        judge_turns = db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).order_by(Turn.sequence_no).all()
        assert [turn.text for turn in judge_turns] == [opening, valid]
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 4

    assert len(model.call_history) == 2
    assert "Opposing Counsel has just spoken" in model.call_history[1][-1].content
    assert "next_recommended_speaker to 'learner'" in model.call_history[1][-1].content
    repair_prompt = "\n".join(message.content for message in model.call_history[1])
    assert observed not in repair_prompt


def test_observed_stage_zero_duplicate_is_rejected_and_prompt_marks_hearing_as_continuing():
    observed = (
        "Good morning, all. I have noted Counsel's submission. The delivery was indeed eighteen days past "
        "the agreed May 15 deadline. Regarding the cargo damage, I have established that 1,200 optical "
        "sensors suffered moisture ingress and failed quality assurance testing upon arrival. Counsel, I "
        "will now invite you to proceed with your opening submissions."
    )
    assert any("repeats a prior Judge response" in item for item in judge_response_violations(observed, [observed]))
    for paraphrased_reopening in (
        "Thank you, Counsel. The next step is for you to proceed with your opening submissions.",
        "The Court will now proceed with Claimant's Opening Submissions.",
        "The Court will now hear the opening submissions from the Claimant Counsel.",
    ):
        assert "reopens opening submissions" in judge_response_violations(
            paraphrased_reopening,
            ["The Court invited opening submissions at the start of the hearing."],
            current_stage=0,
        )[0]

    messages = build_judge_prompt(
        context_str="Transcript includes the completed openings and latest Counsel response.",
        current_stage=0,
        previous_judge_responses=[observed],
        latest_turn_speaker="opposing_counsel",
        latest_turn_text="The defense asks the Court to note its response.",
    )
    prompt = messages[-1].content
    assert "=== CONTINUING PRELIMINARY HEARING ===" in prompt
    assert "Do not greet the parties" in prompt
    assert "Speaker: opposing_counsel" in prompt
    assert "The defense asks the Court to note its response." in prompt
    assert "Do not use the phrases 'opening submissions' or 'opening remarks'" in prompt
    assert "Address the particular point in the saved response" in prompt
    assert "do not repeat a generic floor-control direction" in prompt
    assert "Do not say 'Counsel will proceed'" in prompt


def test_judge_rejects_captured_wrong_next_speaker_after_opposing_counsel():
    captured = "The next submission will be made by the Student Advocate. Counsel will proceed."
    violations = judge_response_violations(
        captured,
        previous_judge_responses=[
            "The Court will now hear preliminary submissions. Counsel, you may proceed with your opening remarks."
        ],
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        next_recommended_speaker="learner",
    )
    assert any("unspecified Counsel" in issue for issue in violations)
    correct = judge_response_violations(
        "The Student Advocate may continue the preliminary submissions.",
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        next_recommended_speaker="learner",
    )
    assert correct == []


def test_judge_guard_rejects_observed_opposing_counsel_advocacy_echo():
    counsel = (
        "I appreciate the Claimant's opening statement, but I must respectfully disagree with the "
        "implication that the equipment was damaged after it was delivered. The delivery record clearly "
        "shows that the consignment was delivered on June 2, 2025, which was eighteen days past the agreed "
        "May 15 deadline. The agreed facts establish that the delivery was indeed late, and I will address "
        "the weight of the evidence supporting this fact in my forthcoming submissions."
    )
    observed_judge = (
        "Good morning, counsel and participants. I have noted your submission. The equipment in question "
        "was damaged upon arrival at your facility, not after it was delivered. The agreed facts establish "
        "that the consignment was delivered on June 2, 2025, eighteen days past the agreed May 15 deadline. "
        "Counsel will bear in mind the need to address the weight of the evidence supporting this fact in "
        "your forthcoming submissions."
    )
    neutral_direction = (
        "The Court notes the parties' opening positions. Claimant's Counsel may continue; Defendant Counsel "
        "will have an opportunity to respond."
    )

    violations = judge_response_violations(observed_judge, previous_counsel_responses=[counsel])

    assert any("Opposing Counsel advocacy" in violation for violation in violations)
    assert judge_response_violations(neutral_direction, previous_counsel_responses=[counsel]) == []


def test_judge_guard_rejects_verbatim_unattributed_counsel_argument_but_allows_attribution():
    counsel = (
        "Your Honor, the agreed facts establish late delivery and moisture ingress with failed quality testing "
        "on arrival, but do not establish when the ingress occurred or that lateness caused it. The Claimant "
        "must prove that link."
    )
    copied = (
        "The agreed facts establish late delivery and moisture ingress with failed quality testing on arrival, "
        "but do not establish when the ingress occurred or that lateness caused it. The Claimant must prove "
        "that link. The next submission belongs to the Student Advocate."
    )
    attributed = (
        "The Court has noted that Opposing Counsel argued causation remains disputed. Student Advocate may continue."
    )

    violations = judge_response_violations(copied, previous_counsel_responses=[counsel], current_stage=0)
    assert any("adopts a substantive Opposing Counsel sentence" in item for item in violations)
    assert judge_response_violations(
        attributed,
        previous_counsel_responses=[counsel],
        current_stage=0,
        latest_turn_speaker="opposing_counsel",
        next_recommended_speaker="learner",
    ) == []


def test_judge_repairs_observed_opposing_counsel_echo_before_persisting(monkeypatch):
    from app.core.rag.config import rag_settings

    monkeypatch.setattr(rag_settings, "RAG_ENABLED", False)
    token, _user_id, user = register_learner("judge_counsel_echo")
    session_id = create_session_for_user(token)
    counsel = (
        "I appreciate the Claimant's opening statement, but I must respectfully disagree with the "
        "implication that the equipment was damaged after it was delivered. The delivery record clearly "
        "shows that the consignment was delivered on June 2, 2025, which was eighteen days past the agreed "
        "May 15 deadline. The agreed facts establish that the delivery was indeed late, and I will address "
        "the weight of the evidence supporting this fact in my forthcoming submissions."
    )
    observed_judge = (
        "Good morning, counsel and participants. I have noted your submission. The equipment in question "
        "was damaged upon arrival at your facility, not after it was delivered. The agreed facts establish "
        "that the consignment was delivered on June 2, 2025, eighteen days past the agreed May 15 deadline. "
        "Counsel will bear in mind the need to address the weight of the evidence supporting this fact in "
        "your forthcoming submissions."
    )
    neutral_direction = (
        "The Court notes the parties' opening positions. Claimant's Counsel may continue; Defendant Counsel "
        "will have an opportunity to respond."
    )
    model = SequenceLLMClient([
        json.dumps({"spoken_text": observed_judge, "procedural_action": "direct_counsel_to_proceed"}),
        json.dumps({"spoken_text": neutral_direction, "procedural_action": "direct_counsel_to_proceed"}),
    ])
    service = JudgeService(llm_client=model)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=0,
                 text="The Claimant asks the Court to note the agreed delivery dates."),
            Turn(session_id=session_id, sequence_no=2, speaker_type="opposing_counsel", stage_index=0,
                 text=counsel),
        ])
        db.commit()

        response = asyncio.run(service.respond(
            session_id,
            user,
            db,
            user_prompt="The Claimant asks the Court to note the agreed delivery dates.",
        ))

        assert response.text == neutral_direction
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).count() == 1

    assert len(model.call_history) == 2
    assert "repeats or adopts Opposing Counsel advocacy" in model.call_history[1][-1].content


def test_repeated_judge_direction_gets_one_repair_and_only_distinct_turn_is_saved():
    token, _user_id, user = register_learner("judge_repeat_repair")
    session_id = create_session_for_user(token)
    prior = (
        "The Court has heard the agreed delivery dates and the parties' positions on causation. "
        "Counsel may proceed with the next procedural step in the hearing."
    )
    duplicate = '{"spoken_text":"' + prior + '","procedural_action":"direct_counsel_to_proceed"}'
    revised = (
        '{"spoken_text":"The Court has heard the request for clarification on witness order. '
        'The Claimant may call the identified witness for examination-in-chief.",'
        '"procedural_action":"direct_counsel_to_proceed"}'
    )
    sequence_client = SequenceLLMClient([duplicate, revised])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0, text=prior),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0, text="May the witness be called now?"),
        ])
        db.commit()
        response = asyncio.run(service.respond(session_id, user, db, user_prompt="May the witness be called now?"))
        assert response.text.startswith("The Court has heard the request")
        assert db.query(Turn).filter(Turn.session_id == session_id, Turn.speaker_type == SPEAKER_JUDGE).count() == 2

    assert len(sequence_client.call_history) == 2
    assert prior in sequence_client.call_history[0][-1].content
    assert "repeats a prior Judge response" in sequence_client.call_history[1][-1].content


def test_repeated_judge_response_uses_state_specific_recovery_after_one_bounded_repair():
    token, _user_id, user = register_learner("judge_repeat_rejected")
    session_id = create_session_for_user(token)
    prior = (
        "The Court has heard the agreed delivery dates and the parties' positions on causation. "
        "Counsel may proceed with the next procedural step in the hearing."
    )
    duplicate = '{"spoken_text":"' + prior + '","procedural_action":"direct_counsel_to_proceed"}'
    sequence_client = SequenceLLMClient([duplicate, duplicate])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0, text=prior),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0, text="Please rule on the witness order."),
        ])
        db.commit()
        response = asyncio.run(service.respond(session_id, user, db, user_prompt="Please rule on the witness order."))
        assert response.generation_source == "deterministic_recovery"
        assert "latest submission" in response.text
        assert "Opposing Counsel may respond" in response.text
        assert db.query(Turn).filter(Turn.session_id == session_id, Turn.speaker_type == SPEAKER_JUDGE).count() == 2
    assert len(sequence_client.call_history) == 2


def test_judge_rejects_echo_of_saved_student_argument_after_counsel_reply():
    token, _user_id, user = register_learner("judge_student_echo")
    session_id = create_session_for_user(token)
    student_argument = (
        "The agreed dates show delivery on June 2, 2025, eighteen days after May 15. "
        "I ask the Court to distinguish that delay from the moisture issue, whose timing "
        "and cause are not established by the agreed facts."
    )
    counsel_reply = (
        "The record does not link the delay to the arrival damage. The time and cause of "
        "moisture ingress remain unresolved on the evidence before the Court."
    )
    echoed = json.dumps({
        "spoken_text": student_argument + " The next speaker is the Student Advocate.",
        "procedural_action": "direct_counsel_to_proceed",
    })
    sequence_client = SequenceLLMClient([echoed, echoed])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0,
                 text="The Court is now in session. The Student Advocate may begin."),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0,
                 text=student_argument),
            Turn(session_id=session_id, sequence_no=3, speaker_type="opposing_counsel", stage_index=0,
                 text=counsel_reply),
        ])
        db.commit()

        response = asyncio.run(
            service.respond(session_id, user, db, user_prompt=student_argument)
        )

        assert response.generation_source == "deterministic_recovery"
        assert student_argument not in response.text
        assert "opposing submission" in response.text
        assert db.query(Turn).filter(
            Turn.session_id == session_id,
            Turn.speaker_type == SPEAKER_JUDGE,
        ).count() == 2

    assert len(sequence_client.call_history) == 2
    assert "repeats a saved participant sentence" in sequence_client.call_history[1][-1].content


def test_short_repeated_floor_control_is_rejected_and_recovered_without_repeating_it():
    token, _user_id, user = register_learner("judge_short_repeat")
    session_id = create_session_for_user(token)
    prior = "The Student Advocate will now continue with their submissions."
    duplicate = '{"spoken_text":"' + prior + '","procedural_action":"direct_counsel_to_proceed"}'
    sequence_client = SequenceLLMClient([duplicate, duplicate])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        db.add_all([
            Turn(session_id=session_id, sequence_no=1, speaker_type=SPEAKER_JUDGE, stage_index=0, text=prior),
            Turn(session_id=session_id, sequence_no=2, speaker_type=SPEAKER_LEARNER, stage_index=0, text="Please address the timing issue."),
            Turn(session_id=session_id, sequence_no=3, speaker_type="opposing_counsel", stage_index=0, text="The defendant disputes the alleged breach."),
        ])
        db.commit()
        response = asyncio.run(service.respond(session_id, user, db, user_prompt="Please address the timing issue."))
        assert response.generation_source == "deterministic_recovery"
        assert "opposing submission" in response.text
        assert response.text != prior
    assert len(sequence_client.call_history) == 2


def test_final_determination_prompt_distinguishes_causation_from_established_facts():
    messages = build_judge_prompt(
        context_str="Established facts: sensors arrived damaged. Issue: whether carrier caused damage.",
        current_stage=5,
    )
    system_prompt, user_prompt = messages[0].content, messages[1].content
    assert "Timing alone does not prove causation or fault" in system_prompt
    assert "Do not turn a disputed issue or a party's argument into a finding" in user_prompt
    assert "whether the record establishes that carrier conduct caused the sensor loss" in user_prompt
    assert "outcome for the general damages claim" in user_prompt
    assert "If causation or amount is not established, state that the damages claim" in user_prompt
    assert "deny damages relief; do not say damages are upheld" in user_prompt
    assert "Use fresh judicial wording" in user_prompt
    assert "procedural_action must be the exact value" in user_prompt
    assert "next_recommended_speaker must be null" in user_prompt


def test_nova_stage_five_prompt_separates_contract_requirement_from_proof_of_compliance():
    messages = build_judge_prompt(
        context_str=(
            "=== CASE DOSSIER: Nova Systems v. Solis Logistics ===\n"
            "The contract required humidity-sealed containers. The carrier's conduct is disputed."
        ),
        current_stage=5,
    )

    user_prompt = messages[1].content
    assert "NOVA SYSTEMS RECORD MAP" in user_prompt
    assert "actual use/compliance and full contract text are not supplied" in user_prompt
    assert "causal link to delay or carrier conduct" in user_prompt
    assert "database records exhibit presentation but no judicial ruling on admission" in user_prompt
    assert "general damages claim but give no amount" in user_prompt
    assert "injunction" not in user_prompt.casefold()
    assert "mitigation measures" not in user_prompt.casefold()


def test_captured_stage_five_ollama_environmental_breach_is_rejected():
    captured = (
        "The agreed facts establish that the sensors arrived with visible moisture ingress and failed "
        "quality assurance testing. The record does not definitively establish when the ingress occurred, "
        "nor does it establish that the delay in delivery caused the damage. The carrier's failure to "
        "maintain the required humidity-sealed containers is a material factor in assessing liability. "
        "The Court finds that the carrier breached the contract by failing to maintain the required "
        "environmental protections. The claim is established, and the Court denies the claimant's request "
        "for damages and injunctive relief. The Court concludes the proceeding."
    )
    context = "Nova Systems v. Solis Logistics. The agreement required humidity-sealed containers."

    violations = final_judgment_violations(captured, context)

    assert "makes an unsupported finding about transit environmental conditions" in violations
    assert "asserts unsupported causation between the carrier's conduct and sensor damage" not in violations


def test_stage_5_prompt_does_not_duplicate_the_latest_saved_transcript_turn():
    latest = "Counsel's exact closing submission from the saved transcript."
    messages = build_judge_prompt(
        context_str=f"Persisted transcript includes: {latest}",
        latest_turn_speaker="opposing_counsel",
        latest_turn_text=latest,
        current_stage=5,
    )
    prompt = messages[1].content

    assert prompt.count(latest) == 1
    assert "LATEST SAVED NON-JUDGE TURN TO ADDRESS" not in prompt


def test_final_judgment_rejects_cost_order_absent_from_the_record():
    unsupported = (
        "The Court finds breach of the delivery obligation and orders the claimant to bear "
        "the costs of this proceeding. The claim is dismissed."
    )
    context = "Agreed facts establish a missed delivery deadline and damaged sensors."
    assert not is_substantive_final_judgment(unsupported, context)
    assert is_substantive_final_judgment(
        unsupported,
        context + " The parties submitted on court costs.",
    )


def test_live_judgment_does_not_turn_counsel_argument_into_environmental_finding():
    # Captured from the real Ollama browser run. The dossier lists the
    # environmental-protection question but does not establish transit humidity
    # conditions, so this categorical judicial finding is unsupported.
    captured = (
        "The Court also finds that the carrier did not breach the contract terms "
        "by failing to maintain agreed environmental protections during transit."
    )
    case_context = (
        "Nova Systems v. Solis Logistics. Legal issue: whether the carrier failed "
        "to maintain environmental protections during transit."
    )
    grounded = (
        "The Court cannot determine from this record whether the carrier maintained "
        "the environmental protections during transit; that issue remains unresolved. "
        "The claim for sensor damages is not established on this record, and that relief "
        "is denied. The agreed delivery date and damage on arrival remain established facts."
    )

    assert not is_substantive_final_judgment(captured, case_context)
    assert is_substantive_final_judgment(grounded, case_context)


def test_captured_live_final_judgment_is_rejected_for_unsupported_causation_and_no_disposition():
    # Exact spoken_text captured from the real qwen2.5:3b Stage 5 response.
    captured = (
        "The agreed facts establish that the sensors arrived with visible moisture ingress and failed quality assurance testing. "
        "While the record does not definitively establish when the ingress occurred, the delay in delivery is a material factor for assessing liability. "
        "The carrier's failure to maintain the required humidity-sealed containers caused the damage, and the Court should consider these elements in determining the appropriate remedy. "
        "However, the record does not establish the humidity conditions during transit. "
        "Therefore, the Court cannot find that the carrier did or did not maintain the required environmental protections. "
        "This issue remains unresolved on the current record."
    )
    context = "Nova Systems v. Solis Logistics. Established facts include late delivery and sensor moisture ingress."
    violations = final_judgment_violations(captured, context)

    assert "asserts unsupported causation between the carrier's conduct and sensor damage" in violations
    assert "does not state a dispositive outcome on the claim or relief" in violations
    assert not is_substantive_final_judgment(captured, context)


def test_final_judgment_accepts_clear_decline_to_grant_relief_wording():
    captured = (
        "The agreed facts establish delivery eighteen days after the May 15 deadline and moisture damage on arrival. "
        "The contract required humidity-sealed containers, while the record does not establish whether carrier conduct "
        "caused the sensor loss. The Court disposes of the general damages claim and declines to grant the relief "
        "specified in the case materials."
    )
    context = (
        "Nova Systems v. Solis Logistics. The case materials describe a general damages claim but give no amount. "
        "Exhibit admission status not recorded."
    )
    violations = final_judgment_violations(captured, context)
    assert "does not state a dispositive outcome on the claim or relief" not in violations


def test_live_counsel_sentence_reuse_is_rejected_in_final_judgment():
    counsel = (
        "Your Honour, the agreed facts establish that the sensors arrived with visible moisture ingress and failed quality assurance testing. "
        "While the record does not definitively establish when the ingress occurred, the delay in delivery is a material factor for assessing liability. "
        "We argue that the carrier's failure to maintain the required humidity-sealed containers caused the damage, and the Court should consider these elements in determining the appropriate remedy."
    )
    judge = (
        "The agreed facts establish that the sensors arrived with visible moisture ingress and failed quality assurance testing. "
        "While the record does not definitively establish when the ingress occurred, the delay in delivery is a material factor for assessing liability. "
        "The Court finds the claim established on the evidence that is established. The appropriate relief is denied. The Court concludes the proceeding."
    )
    violations = judge_response_violations(judge, previous_counsel_responses=[counsel], current_stage=5)

    assert violations == [
        "repeats or adopts a substantive Opposing Counsel sentence instead of maintaining judicial neutrality"
    ]


def test_judge_rejects_repeated_substantive_sentence_inside_one_response():
    repeated = "The Court does not find that the carrier's conduct caused the moisture ingress on this record."
    text = f"{repeated} {repeated}"

    assert judge_response_violations(text, current_stage=5) == [
        "repeats a substantive sentence within the same Judge response"
    ]


def test_neutral_restatement_of_canonical_agreed_facts_is_not_misclassified_as_advocacy():
    fact_sentence = (
        "The agreed facts establish that the sensors arrived with visible moisture ingress and failed quality assurance testing."
    )
    counsel = fact_sentence + " The delay was material and the carrier caused the damage."
    judge = (
        fact_sentence
        + " The record does not establish when moisture entered the shipment or what conditions existed during transit. "
        "The claim that the carrier caused the sensor loss is not established; relief on that claim is denied."
    )
    case_context = (
        "=== ESTABLISHED CASE FACTS === Upon arrival, 1,200 optical sensors suffered moisture ingress "
        "and failed quality assurance testing."
    )

    violations = judge_response_violations(
        judge,
        previous_counsel_responses=[counsel],
        current_stage=5,
        context_str=case_context,
    )

    assert not violations


def test_negative_statement_that_evidence_does_not_prove_causation_is_not_flagged_as_assertion():
    text = (
        "The claimant has not provided sufficient evidence to establish that the carrier's failure "
        "to maintain containers caused the sensor damage. The claim is not established and relief is denied."
    )
    context = "Nova Systems v. Solis Logistics. Agreed facts establish moisture damage on arrival."

    assert "asserts unsupported causation between the carrier's conduct and sensor damage" not in final_judgment_violations(text, context)


def test_final_judgment_accepts_explicit_outcome_while_preserving_unresolved_fact_boundary():
    text = (
        "The agreed facts establish late delivery and moisture damage on arrival, but do not establish when ingress occurred. "
        "The Court therefore finds the claim that the carrier caused the sensor damage is not established on this record, "
        "and denies relief on that claim."
    )
    context = "Nova Systems v. Solis Logistics. Established facts include late delivery and sensor moisture ingress."

    assert is_substantive_final_judgment(text, context)


def test_final_judgment_recognizes_an_explicit_denial_of_the_claimant_request():
    text = (
        "The agreed facts establish late delivery and moisture ingress in the sensors on arrival. "
        "The record does not establish when ingress occurred or that carrier conduct caused the damage. "
        "The pleaded claim is not established on this record. The Court denies the claimant's request "
        "for damages, and concludes the proceeding."
    )
    context = "Nova Systems v. Solis Logistics. Established facts include late delivery and sensor moisture ingress on arrival."

    assert is_substantive_final_judgment(text, context)


def test_final_judgment_does_not_call_unrecorded_exhibits_admitted():
    text = (
        "The record establishes late delivery and moisture ingress on arrival. The claim is not established "
        "on this record, and the Court denies relief."
    )
    context = (
        "Nova Systems v. Solis Logistics. PRESENTED IN COURTROOM "
        "(JUDICIAL ADMISSION STATUS NOT RECORDED)."
    )
    response_that_mislabels_evidence = (
        "Having considered the admitted record, the claim is not established and relief is denied."
    )

    assert not any("judicially admitted" in issue for issue in final_judgment_violations(text, context))
    assert any(
        "judicially admitted" in issue
        for issue in final_judgment_violations(response_that_mislabels_evidence, context)
    )


def test_nova_final_judgment_rejects_unrequested_mitigation_or_injunctive_remedies():
    context = (
        "Nova Systems v. Solis Logistics. Legal issue: whether Claimant fulfilled its duty to inspect and mitigate. "
        "The dossier describes a general claim for damages but does not specify an injunction or mitigation measures as requested relief."
    )
    invented = (
        "The agreed facts establish late delivery and sensor damage. The Court denies the Claimant's request "
        "for damages and mitigation measures."
    )
    explicit_limit = (
        "The agreed facts establish late delivery and sensor damage. The dossier does not specify an injunction "
        "or mitigation measures as requested relief. The supported damages claim is denied on this record."
    )

    assert any("case materials do not specify as requested relief" in issue for issue in final_judgment_violations(invented, context))
    assert not any(
        "case materials do not specify as requested relief" in issue
        for issue in final_judgment_violations(explicit_limit, context)
    )


def test_nova_final_judgment_rejects_damages_awarded_after_causation_is_unproven():
    text = (
        "The record does not establish whether carrier conduct caused the sensor loss. "
        "The claim for damages is upheld."
    )
    context = "Nova Systems v. Solis Logistics. Agreed facts establish sensor moisture ingress on arrival."

    assert "upholds damages after stating that the causal link is not established" in final_judgment_violations(
        text, context
    )


def test_stage_5_uses_json_completion_when_client_supports_it():
    _token, _user_id, user = register_learner("final_json_mode")
    session_id = create_session_for_user(_token)
    with SessionLocal() as db:
        db.get(Session, session_id).current_stage = 5
        db.commit()

    final = json.dumps({
        "spoken_text": (
            "The agreed dates establish that delivery missed the deadline. The supplied record does not "
            "establish that carrier conduct caused sensor damage. The pleaded claim is not established "
            "on this record, and relief on that claim is denied. The Court concludes the proceeding."
        ),
        "ruling": None,
        "reasoning": None,
        "next_recommended_speaker": None,
    })
    sequence_client = JSONSequenceLLMClient([final])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        response = asyncio.run(service.respond(session_id, user, db))
        assert response.procedural_action == "deliver_final_judgment"
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 1

    assert len(sequence_client.json_call_history) == 1
    assert len(sequence_client.call_history) == 1
    assert sequence_client.response_schemas[0]["properties"]["ruling"]["enum"] == [None]


def test_judge_response_schemas_follow_pending_objection_state():
    no_objection = _build_judge_response_schema(objection_pending=False)
    pending_objection = _build_judge_response_schema(objection_pending=True)
    objection_ruling = _build_objection_ruling_schema()

    assert no_objection["properties"]["ruling"]["enum"] == [None]
    assert "sustain_objection" not in no_objection["properties"]["procedural_action"]["enum"]
    assert pending_objection["properties"]["ruling"]["enum"] == ["sustained", "overruled", None]
    assert objection_ruling["properties"]["ruling"]["enum"] == ["sustained", "overruled"]
    assert no_objection["additionalProperties"] is False


def test_stage_five_unprompted_objection_ruling_is_repaired_before_persistence():
    _token, _user_id, user = register_learner("final_unprompted_ruling")
    session_id = create_session_for_user(_token)
    with SessionLocal() as db:
        db.get(Session, session_id).current_stage = 5
        db.commit()

    spoken_text = (
        "The agreed dates establish that delivery missed the deadline. The supplied record does not "
        "establish that carrier conduct caused sensor damage. The pleaded claim is not established "
        "on this record, and relief on that claim is denied. The Court concludes the proceeding."
    )
    invalid = json.dumps({
        "spoken_text": spoken_text,
        "procedural_action": "sustain_objection",
        "ruling": "sustained",
        "reasoning": "The objection is sustained.",
        "next_recommended_speaker": None,
    })
    valid = json.dumps({
        "spoken_text": spoken_text,
        "procedural_action": "deliver_final_judgment",
        "ruling": None,
        "reasoning": None,
        "next_recommended_speaker": None,
    })
    sequence_client = JSONSequenceLLMClient([invalid, valid])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        response = asyncio.run(service.respond(session_id, user, db))
        assert response.procedural_action == "deliver_final_judgment"
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 1

    assert len(sequence_client.response_schemas) == 2
    assert all(schema["properties"]["ruling"]["enum"] == [None] for schema in sequence_client.response_schemas)


def test_stage_5_retries_placeholder_and_persists_only_final_determination():
    token, _user_id, user = register_learner("final_retry")
    session_id = create_session_for_user(token)
    with SessionLocal() as db:
        db.get(Session, session_id).current_stage = 5
        db.commit()

    first = (
        '{"spoken_text":"I call the Judicial Determination stage. Counsel may proceed.",'
        '"procedural_action":"direct_counsel_to_proceed"}'
    )
    final = (
        '{"spoken_text":"On the established facts, the delivery was late and the sensors were damaged. '
        'The record does not establish the full contract terms or quantify consequential loss; the Court '
        'therefore finds breach of the stated delivery obligation but limits relief to proven loss.",'
        '"procedural_action":"deliver_final_judgment","next_recommended_speaker":null}'
    )
    sequence_client = SequenceLLMClient([first, final])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        response = asyncio.run(service.respond(session_id, user, db))
        assert response.procedural_action == "deliver_final_judgment"
        assert "the record does not establish" in response.text.lower()
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 1

    assert len(sequence_client.call_history) == 2
    repair_prompt = "\n".join(message.content for message in sequence_client.call_history[1])
    assert "Write four distinct short sentences" in repair_prompt
    assert first not in repair_prompt


def test_stage_5_stays_open_when_model_never_returns_a_determination():
    token, _user_id, user = register_learner("final_fail")
    session_id = create_session_for_user(token)
    with SessionLocal() as db:
        db.get(Session, session_id).current_stage = 5
        db.commit()

    placeholder = (
        '{"spoken_text":"The hearing will continue. Counsel may proceed.",'
        '"procedural_action":"direct_counsel_to_proceed"}'
    )
    sequence_client = SequenceLLMClient([placeholder, placeholder])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_info.value.status_code == 502
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 0
        assert db.get(Session, session_id).status == "IN_PROGRESS"

    assert len(sequence_client.call_history) == 2


def test_captured_invalid_live_final_answer_is_repaired_once_then_rejected_without_turn():
    _token, _user_id, user = register_learner("captured_final_invalid")
    session_id = create_session_for_user(_token)
    with SessionLocal() as db:
        db.get(Session, session_id).current_stage = 5
        db.commit()

    captured = (
        "The agreed facts establish that the sensors arrived with visible moisture ingress and failed quality assurance testing. "
        "While the record does not definitively establish when the ingress occurred, the delay in delivery is a material factor for assessing liability. "
        "The carrier's failure to maintain the required humidity-sealed containers caused the damage, and the Court should consider these elements in determining the appropriate remedy. "
        "However, the record does not establish the humidity conditions during transit. "
        "Therefore, the Court cannot find that the carrier did or did not maintain the required environmental protections. "
        "This issue remains unresolved on the current record."
    )
    captured_json = json.dumps({
        "spoken_text": captured,
        "procedural_action": "deliver_final_judgment",
        "next_recommended_speaker": None,
    })
    sequence_client = SequenceLLMClient([captured_json, captured_json])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_info.value.status_code == 502
        assert "unsupported causation" in exc_info.value.detail
        assert "dispositive outcome" in exc_info.value.detail
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 0
        assert db.get(Session, session_id).status == "IN_PROGRESS"

    assert len(sequence_client.call_history) == 2
    repair = sequence_client.call_history[1][-1].content
    assert "Write four distinct short sentences" in repair
    assert "exactly 'deliver_final_judgment'" in repair
    assert captured not in "\n".join(message.content for message in sequence_client.call_history[1])


def test_stage_5_rejects_placeholder_even_when_model_labels_it_final():
    token, _user_id, user = register_learner("final_mislabeled_placeholder")
    session_id = create_session_for_user(token)
    with SessionLocal() as db:
        db.get(Session, session_id).current_stage = 5
        db.commit()

    mislabeled = (
        '{"spoken_text":"Proceed with judicial determination. Counsel, you may begin.",'
        '"procedural_action":"deliver_final_judgment","next_recommended_speaker":null}'
    )
    sequence_client = SequenceLLMClient([mislabeled, mislabeled])
    service = JudgeService(llm_client=sequence_client)

    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_info.value.status_code == 502
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 0
        assert db.get(Session, session_id).status == "IN_PROGRESS"

    assert len(sequence_client.call_history) == 2


# ===========================================================================
# 4. Fact-versus-Argument Distinction
# ===========================================================================

def test_fact_versus_argument_distinction():
    """Context provided to the Judge strictly segregates established facts from advocate arguments."""
    token, _user_id, user = register_learner("distinction")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        db.add(Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=0, text="Solis destroyed our warehouse intentionally!"))
        db.commit()

        asyncio.run(service.respond(session_id, user, db))

    last_user_msg = mock_llm.call_history[-1][1].content
    assert "=== ESTABLISHED CASE FACTS (UNCONTESTED - BINDING ON ALL PARTICIPANTS) ===" in last_user_msg
    assert "ADVOCACY BOUNDARY NOTICE" in last_user_msg
    assert "Submissions by the Student Advocate or Opposing Counsel are oral arguments and advocacy positions, NOT established facts." in last_user_msg


# ===========================================================================
# 5. Unpresented Evidence Handling
# ===========================================================================

def test_unpresented_evidence_handling():
    """Judge prompt strictly informs the Judge that unpresented exhibits are not on record."""
    token, _user_id, user = register_learner("unpres")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    last_user_msg = mock_llm.call_history[-1][1].content
    assert "CRITICAL EVIDENCE RULE: Documents listed above as [UNPRESENTED] have NOT been formally tendered" in last_user_msg


# ===========================================================================
# 6. Pending Objection Evaluation
# ===========================================================================

def test_pending_objection_evaluation_endpoint():
    """Judge evaluates a pending objection via API endpoint, updating ruling and adding a turn."""
    token, _user_id, _user = register_learner("eval_obj")
    session_id = create_session_for_user(token)

    # 1. Add turn to object to
    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "The delivery driver told me his supervisor told him the truck broke down."},
    )
    turn_id = turn_res.json()["id"]

    # 2. Raise objection
    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "turn_id": turn_id,
            "objection_type": "hearsay",
            "grounds": "Double hearsay regarding driver statement.",
        },
    )
    obj_id = obj_res.json()["id"]

    # 3. Evaluate objection via Judge endpoint
    eval_res = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_id}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert eval_res.status_code == 200
    data = eval_res.json()

    assert data["objection_id"] == obj_id
    assert data["ruling"] in (RULING_SUSTAINED, RULING_OVERRULED)
    assert data["reasoning"] is not None
    assert len(data["judge_spoken_text"]) > 0

    # 4. Verify objection in DB is no longer pending
    with SessionLocal() as db:
        obj = db.get(Objection, obj_id)
        assert obj.ruling != RULING_PENDING


# ===========================================================================
# 7. Sustained Objection Persistence
# ===========================================================================

def test_sustained_objection_persistence():
    """When LLM rules sustained, database Objection and Turn reflect 'sustained'."""
    token, _user_id, user = register_learner("sustain")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "Objection sustained. Counsel will not elicit out-of-court assertions for their truth.", "procedural_action": "sustain_objection", "ruling": "sustained", "reasoning": "Inadmissible hearsay without an exception."}'
    )
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="opposing_counsel", stage_index=2, text="What did the warehouse clerk say?")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="hearsay", grounds="Out of court statement", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        ruling_out = asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

        assert ruling_out.ruling == RULING_SUSTAINED
        assert "Inadmissible hearsay" in ruling_out.reasoning

        # Verify DB directly
        db.refresh(obj)
        assert obj.ruling == RULING_SUSTAINED
        assert "Inadmissible hearsay" in obj.reasoning


# ===========================================================================
# 8. Overruled Objection Persistence
# ===========================================================================

def test_overruled_objection_persistence():
    """When LLM rules overruled, database Objection and Turn reflect 'overruled'."""
    token, _user_id, user = register_learner("overrule")
    session_id = create_session_for_user(token)

    mock_llm = MockLLMClient()
    mock_llm.set_response(
        '{"spoken_text": "Objection overruled. The question addresses a matter directly put in issue by the pleadings.", "procedural_action": "overrule_objection", "ruling": "overruled", "reasoning": "The matter is directly relevant to delivery delays."}'
    )
    service = JudgeService(llm_client=mock_llm)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=2, text="Did you inspect the optical sensors?")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="relevance", grounds="Inspection timeline is irrelevant", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        ruling_out = asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

        assert ruling_out.ruling == RULING_OVERRULED
        assert "directly relevant" in ruling_out.reasoning

        db.refresh(obj)
        assert obj.ruling == RULING_OVERRULED
        assert "directly relevant" in obj.reasoning


def test_malformed_objection_ruling_is_repaired_once_then_persisted():
    """A malformed model result is repaired by the model, never replaced by a rule-of-thumb ruling."""
    token, _user_id, user = register_learner("repair_obj")
    session_id = create_session_for_user(token)
    llm = SequenceLLMClient([
        "The Court has considered the objection.",
        json.dumps(
            {
                "spoken_text": "Objection overruled. The question concerns the agreed delivery events and is relevant.",
                "procedural_action": "overrule_objection",
                "ruling": "overruled",
                "reasoning": "The question concerns a fact directly in issue under the simulation rules.",
                "next_recommended_speaker": "witness",
            }
        ),
    ])
    service = JudgeService(llm_client=llm)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=2,
                    text="Please explain what you observed during delivery.")
        db.add(turn)
        db.commit()
        db.refresh(turn)
        objection = Objection(session_id=session_id, turn_id=turn.id, objection_type="relevance",
                              grounds="The question concerns the delivery events.", ruling=RULING_PENDING)
        db.add(objection)
        db.commit()
        db.refresh(objection)

        result = asyncio.run(service.evaluate_objection(session_id, objection.id, user, db))

        assert result.ruling == RULING_OVERRULED
        assert "relevant" in result.judge_spoken_text.casefold()
        assert objection.ruling == RULING_OVERRULED
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 2

    assert len(llm.call_history) == 2
    assert "ruling must be exactly" in llm.call_history[1][-1].content


def test_objection_ruling_stays_pending_when_model_and_repair_are_invalid():
    """No heuristic ruling or transcript turn is saved after both model outputs fail validation."""
    token, _user_id, user = register_learner("reject_obj")
    session_id = create_session_for_user(token)
    invalid = json.dumps({"spoken_text": "The Court has considered the matter.", "ruling": None, "reasoning": ""})
    llm = SequenceLLMClient([invalid, invalid])
    service = JudgeService(llm_client=llm)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=2,
                    text="Please explain what you observed during delivery.")
        db.add(turn)
        db.commit()
        db.refresh(turn)
        objection = Objection(session_id=session_id, turn_id=turn.id, objection_type="hearsay",
                              grounds="The statement is offered for its truth.", ruling=RULING_PENDING)
        db.add(objection)
        db.commit()
        db.refresh(objection)

        with pytest.raises(HTTPException) as error:
            asyncio.run(service.evaluate_objection(session_id, objection.id, user, db))

        assert error.value.status_code == 502
        db.refresh(objection)
        assert objection.ruling == RULING_PENDING
        assert objection.reasoning is None
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 1

    assert len(llm.call_history) == 2


def test_realistic_malformed_objection_json_is_repaired_in_json_mode():
    """Captured Ollama key/field omissions trigger one structured repair, then persist once."""
    token, _user_id, user = register_learner("repair_obj_json")
    session_id = create_session_for_user(token)
    initial = '{"spoke":"Objection sustained. Counsel will rephrase the question."}'
    repaired = json.dumps(
        {
            "spoken_text": "Objection sustained. The question asks the witness to speculate beyond personal knowledge.",
            "procedural_action": "sustain_objection",
            "ruling": "sustained",
            "reasoning": "The question calls for speculation beyond the witness's personal knowledge.",
            "next_recommended_speaker": "witness",
        }
    )
    llm = JSONSequenceLLMClient([initial, repaired])
    service = JudgeService(llm_client=llm)

    with SessionLocal() as db:
        turn = Turn(
            session_id=session_id,
            sequence_no=1,
            speaker_type="learner",
            stage_index=3,
            text="If the humidity had differed, would that have prevented the damage?",
        )
        db.add(turn)
        db.commit()
        db.refresh(turn)
        objection = Objection(
            session_id=session_id,
            turn_id=turn.id,
            objection_type="speculation",
            grounds="The question asks the witness to hypothesize about unmeasured conditions.",
            ruling=RULING_PENDING,
        )
        db.add(objection)
        db.commit()
        db.refresh(objection)

        result = asyncio.run(service.evaluate_objection(session_id, objection.id, user, db))

        assert result.ruling == RULING_SUSTAINED
        assert "personal knowledge" in result.reasoning
        assert objection.ruling == RULING_SUSTAINED
        assert db.query(Turn).filter(Turn.session_id == session_id).count() == 2

    assert len(llm.json_call_history) == 2
    assert "spoken_text" in llm.json_call_history[1][-1].content
    assert "reasoning must explain the ruling" in llm.json_call_history[1][-1].content


def test_hearsay_ruling_cannot_invent_personal_handover_observation():
    response = {
        "spoken_text": "Objection overruled. The witness may answer.",
        "ruling": RULING_OVERRULED,
        "reasoning": (
            "The witness is providing their personal account of observing the handover, "
            "which is based on their personal observations."
        ),
    }
    testimony = (
        "The basis of my knowledge about the handover is that cargo was handed over to the warehouse staff "
        "without immediate objection. I do not recall personally observing when or how the moisture entered."
    )
    issues = _objection_response_issues(
        response, objection_type="hearsay", referenced_turn_text=testimony
    )
    assert any("personal observation of the handover" in issue for issue in issues), issues

    grounded_testimony = "I personally observed the handover and saw the cargo delivered to warehouse staff."
    grounded_issues = _objection_response_issues(
        response, objection_type="hearsay", referenced_turn_text=grounded_testimony
    )
    assert not any("personal observation of the handover" in issue for issue in grounded_issues), grounded_issues


def test_judge_json_without_spoken_text_is_repaired_not_persisted_as_dialogue():
    """A captured Qwen object with metadata only must not become the Judge's spoken turn."""
    token, _user_id, user = register_learner("repair_judge_json")
    session_id = create_session_for_user(token)
    captured_missing_speech = (
        '{"stage":4,"next_recommended_speaker":"learner","ruling":null,"reasoning":null}'
    )
    repaired_text = (
        "The Student Advocate may make a brief reply to Defendant Counsel's closing submission, if any."
    )
    llm = JSONSequenceLLMClient(
        [
            captured_missing_speech,
            json.dumps(
                {
                    "spoken_text": repaired_text,
                    "procedural_action": None,
                    "ruling": None,
                    "reasoning": None,
                    "next_recommended_speaker": "learner",
                }
            ),
        ]
    )
    service = JudgeService(llm_client=llm)

    with SessionLocal() as db:
        session = db.get(Session, session_id)
        session.current_stage = 4
        db.commit()
        prior = Turn(
            session_id=session_id,
            sequence_no=1,
            speaker_type="opposing_counsel",
            stage_index=4,
            text="The Defendant asks the Court to reject the damages claim because causation is not established.",
        )
        db.add(prior)
        db.commit()

        assert parse_judge_llm_response(captured_missing_speech, 4)["spoken_text"] == ""
        response = asyncio.run(service.respond(session_id, user, db))

        assert response.text == repaired_text
        assert "{" not in response.text
        turns = db.query(Turn).filter(Turn.session_id == session_id).order_by(Turn.sequence_no).all()
        assert len(turns) == 2
        assert turns[-1].speaker_type == SPEAKER_JUDGE
        assert turns[-1].text == repaired_text

    assert len(llm.json_call_history) == 2
    assert "omitted the required spoken_text" in llm.json_call_history[1][-1].content


# ===========================================================================
# 9. Insufficient Legal Information Handling
# ===========================================================================

def test_insufficient_legal_information_handling():
    """The Judge does not invent fake statutes or citations when legal facts are narrow."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("legal_info")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db, user_prompt="What specific section of the 2029 Space Logistics Act applies?"))

    system_prompt = mock_llm.call_history[-1][0].content
    assert "NEVER fabricate citations, fictional statutory sections, or fake case authorities" in system_prompt


# ===========================================================================
# 10. Duplicate Objection Ruling Prevention
# ===========================================================================

def test_duplicate_objection_ruling_prevention():
    """An objection that has already been ruled upon cannot be ruled on again (returns 409)."""
    token, _user_id, _user = register_learner("dup_obj")
    session_id = create_session_for_user(token)

    turn_res = client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Witness testimony."},
    )
    turn_id = turn_res.json()["id"]

    obj_res = client.post(
        f"/api/v1/sessions/{session_id}/objections",
        headers={"Authorization": f"Bearer {token}"},
        json={"turn_id": turn_id, "objection_type": "relevance", "grounds": "Irrelevant."},
    )
    obj_id = obj_res.json()["id"]

    # First evaluation succeeds
    res1 = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_id}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 200

    # Second evaluation must fail with 409 Conflict
    res2 = client.post(
        f"/api/v1/sessions/{session_id}/objections/{obj_id}/evaluate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 409
    assert "already been ruled upon" in res2.json()["detail"]


# ===========================================================================
# 11. Session Ownership Isolation
# ===========================================================================

def test_session_ownership_isolation():
    """User B cannot trigger Judge responses or evaluate objections on User A's session."""
    token_a, _user_id_a, _user_a = register_learner("user_a")
    session_a = create_session_for_user(token_a)

    token_b, _user_id_b, _user_b = register_learner("user_b")

    # User B attempting judge respond on session A -> 403
    res_respond = client.post(
        f"/api/v1/sessions/{session_a}/judge/respond",
        headers={"Authorization": f"Bearer {token_b}"},
        json={},
    )
    assert res_respond.status_code == 403

    # User B attempting objection evaluate on session A -> 403
    res_obj = client.post(
        f"/api/v1/sessions/{session_a}/objections/1/evaluate",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_obj.status_code == 403


# ===========================================================================
# 12. Guest JWT Session Binding
# ===========================================================================

def test_guest_jwt_session_binding():
    """Guest token bound to session 1 cannot invoke Judge operations on session 2."""
    guest1 = create_guest("contract_breach_demo")
    guest2 = create_guest("contract_breach_demo")

    guest1_token = guest1["access_token"]
    guest1_session_id = guest1["session_id"]
    guest2_session_id = guest2["session_id"]

    # Guest 1 on own session -> 200
    res_own = client.post(
        f"/api/v1/sessions/{guest1_session_id}/judge/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_own.status_code == 200

    # Guest 1 on guest 2's session -> 403 or 404
    res_other = client.post(
        f"/api/v1/sessions/{guest2_session_id}/judge/respond",
        headers={"Authorization": f"Bearer {guest1_token}"},
        json={},
    )
    assert res_other.status_code in (403, 404)


# ===========================================================================
# 13. MockLLMClient Operation
# ===========================================================================

def test_mock_llm_client_operation():
    """MockLLMClient generates deterministic offline responses without external API keys."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("mock_op")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        resp = asyncio.run(service.respond(session_id, user, db))

    assert resp.speaker_type == "judge"
    assert len(resp.text) > 0
    assert len(mock_llm.call_history) == 1


# ===========================================================================
# 14. Provider Timeout and Failure Behavior
# ===========================================================================

def test_provider_timeout_and_failure_behavior():
    """Provider timeout raises HTTP 504; provider API error raises HTTP 503."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("provider_fail")
    session_id = create_session_for_user(token)

    # 1. Timeout error
    mock_llm.set_error(LLMTimeoutError("Request to LLM gateway timed out."))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_to:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_to.value.status_code == 504

    # 2. General provider error
    mock_llm.set_error(LLMAPIError("Upstream LLM internal server error."))
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc_api:
            asyncio.run(service.respond(session_id, user, db))
        assert exc_api.value.status_code == 503


# ===========================================================================
# 15. No Accidental AI Response Persistence on Provider Failure
# ===========================================================================

def test_no_accidental_persistence_on_failure():
    """If the LLM call fails, no Turn or Objection modification is committed to the database."""
    mock_llm = MockLLMClient()
    mock_llm.set_error(LLMTimeoutError("Upstream timeout"))
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("no_persist")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        # Pre-count turns
        turns_before = db.query(Turn).filter(Turn.session_id == session_id).count()

        # Attempt respond (should raise 504)
        with pytest.raises(HTTPException):
            asyncio.run(service.respond(session_id, user, db))

        # Verify no phantom turn was added
        turns_after = db.query(Turn).filter(Turn.session_id == session_id).count()
        assert turns_after == turns_before

        # Create objection to test evaluate_objection rollback
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=0, text="Trial argument")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="hearsay", grounds="Testing rollback", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        with pytest.raises(HTTPException):
            asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

        # Verify objection remains strictly 'pending' and no turn was added
        db.refresh(obj)
        assert obj.ruling == RULING_PENDING
        assert obj.reasoning is None


# ===========================================================================
# 16. Jurisdiction-Neutral Default Configuration
# ===========================================================================

def test_judge_is_jurisdiction_neutral_by_default():
    """By default, Judge prompt assumes no specific national jurisdiction."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("neutral_jur")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        asyncio.run(service.respond(session_id, user, db))

    system_prompt = mock_llm.call_history[-1][0].content

    # Must NOT assume England and Wales by default
    assert "England and Wales" not in system_prompt.split("JURISDICTION-NEUTRAL SIMULATION PRINCIPLES")[0]
    # Product focus does not assign national law to the fictional case.
    assert "Pakistan-focused Business and Commercial Law learning product" in system_prompt
    assert "this fictional case does not assign national law" in system_prompt
    assert "You must NOT claim to apply a specific national legal system" in system_prompt
    assert "distinguish educational simulation guidance from verified legal advice" in system_prompt


# ===========================================================================
# 17. Configurable Jurisdiction Extension
# ===========================================================================

def test_judge_configurable_jurisdiction():
    """When a specific jurisdiction is provided, system prompt dynamically reflects it."""
    neutral_prompt = build_judge_system_prompt(None)
    assert "this fictional case does not assign national law" in neutral_prompt
    assert build_judge_system_prompt("Fictional educational jurisdiction") == neutral_prompt

    custom_prompt = build_judge_system_prompt("Commercial Court of Singapore")
    assert "Commercial Court of Singapore" in custom_prompt
    assert "this fictional case does not assign national law" not in custom_prompt
    assert "Apply the legal principles and statutes recognized within Commercial Court of Singapore" in custom_prompt


# ===========================================================================
# 18. Objection Evaluation Uses Simulation Rules Not National Acts
# ===========================================================================

def test_objection_evaluation_uses_simulation_rules_not_national_acts():
    """Objection prompt guides rulings by explicit simulation rules, forbidding national act citations."""
    mock_llm = MockLLMClient()
    service = JudgeService(llm_client=mock_llm)

    token, _user_id, user = register_learner("obj_sim_rules")
    session_id = create_session_for_user(token)

    with SessionLocal() as db:
        turn = Turn(session_id=session_id, sequence_no=1, speaker_type="learner", stage_index=2, text="Witness statement")
        db.add(turn)
        db.commit()
        db.refresh(turn)

        obj = Objection(session_id=session_id, turn_id=turn.id, objection_type="hearsay", grounds="Third party out of court quote", ruling=RULING_PENDING)
        db.add(obj)
        db.commit()
        db.refresh(obj)

        asyncio.run(service.evaluate_objection(session_id, obj.id, user, db))

    user_prompt = mock_llm.call_history[-1][1].content
    assert "PROCEDURAL SIMULATION RULES FOR EVIDENTIARY OBJECTIONS" in user_prompt
    assert "Do not cite a named national or regional evidence rule" in user_prompt


def test_judge_does_not_request_a_second_presentation_of_a_presented_exhibit():
    context = (
        '--- EVIDENCE ---\n'
        '[PRESENTED; ADMISSION NOT RECORDED] ID: doc-1 | Title: "Master Freight Agreement"\n'
        '[UNPRESENTED] ID: doc-2 | Title: "Bill of Lading"'
    )
    repeated_tender = judge_response_violations(
        "Counsel, please tender doc-1 again before proceeding.", context_str=context
    )
    admission_request = judge_response_violations(
        "Counsel may request a ruling on admission of the Master Freight Agreement.",
        context_str=context,
    )
    assert any("already-presented exhibit doc-1 again" in item for item in repeated_tender)
    assert admission_request == []
