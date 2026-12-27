import inspect
import logging
import re

from fastapi import HTTPException, status
from sqlalchemy.orm import Session as DbSession

from app.core.context.service import CourtroomContextService
from app.core.judge.models import (
    JudgeDecision,
    JudgeObjectionRulingOut,
    JudgeResponseOut,
)
from app.core.judge.prompts import (
    build_judge_prompt,
    final_judgment_violations,
    judge_response_violations,
    parse_judge_llm_response,
)
from app.core.llm import get_llm_client
from app.core.llm.base import LLMClient, LLMMessage
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMTimeoutError,
)
from app.core.rag.config import rag_settings
from app.core.rag.context import retrieve_prompt_rag_context
from app.core.rag.retrieval import LegalRetrievalService, get_retrieval_service
from app.core.trial import (
    RULING_OVERRULED,
    RULING_PENDING,
    RULING_SUSTAINED,
    SPEAKER_JUDGE,
    SPEAKER_LEARNER,
    SPEAKER_OPPOSING_COUNSEL,
    create_turn_atomically,
    get_owned_session,
)
from app.models import Objection, Turn, User

logger = logging.getLogger(__name__)


def _objection_response_issues(
    response: dict,
    *,
    objection_type: str | None = None,
    referenced_turn_text: str | None = None,
) -> list[str]:
    """Validate ruling shape and prevent the Judge from inventing the witness's basis of knowledge."""
    issues: list[str] = []
    ruling_value = response.get("ruling")
    if ruling_value not in (RULING_SUSTAINED, RULING_OVERRULED):
        issues.append("ruling must be exactly 'sustained' or 'overruled'")
    if not isinstance(response.get("reasoning"), str) or not response["reasoning"].strip():
        issues.append("reasoning must explain the ruling")
    speech = response.get("spoken_text")
    if not isinstance(speech, str) or not speech.strip() or speech.strip().startswith("{"):
        issues.append("spoken_text must contain the Judge's spoken ruling")
    else:
        match = re.search(
            r"\b(?:objection\s+(sustained|overruled)|(?:i\s+)?(sustain|overrule)\s+(?:this|the)\s+objection)\b",
            speech,
            flags=re.IGNORECASE,
        )
        stated = None
        if match:
            stated = match.group(1) or {
                "sustain": RULING_SUSTAINED,
                "overrule": RULING_OVERRULED,
            }[match.group(2).lower()]
        if stated != ruling_value:
            issues.append("spoken_text must clearly state the same ruling as the ruling field")

    if objection_type == "hearsay" and referenced_turn_text:
        judge_text = " ".join(
            value for value in (str(response.get("reasoning") or ""), str(speech or "")) if value
        ).casefold()
        asserts_observation = bool(
            re.search(
                r"\b(?:personal account of observing|personal observations during|personally observed)\b"
                r"[^.!?]{0,100}\b(?:handover|handed over|warehouse|exchange)\b|"
                r"\b(?:based on|from)\s+(?:the witness's|his|her|their)\s+personal observations?\b"
                r"[^.!?]{0,100}\b(?:handover|handed over|warehouse|exchange)\b",
                judge_text,
            )
        )
        referenced_text_establishes_observation = bool(
            re.search(
                r"\b(?:i|he|she|the witness)\b[^.!?]{0,25}"
                r"\b(?:personally\s+)?(?:saw|observed|witnessed)\b[^.!?]{0,100}"
                r"\b(?:handover|handed over|warehouse staff|exchange)\b",
                referenced_turn_text,
                flags=re.IGNORECASE,
            )
        )
        if asserts_observation and not referenced_text_establishes_observation:
            issues.append("claims personal observation of the handover not established by the objected-to turn")
    return issues

_JUDGE_PROCEDURAL_ACTIONS = (
    "direct_counsel_to_proceed",
    "admit_evidence",
    "rephrase_question",
    "sustain_objection",
    "overrule_objection",
    "deliver_final_judgment",
)


def _build_judge_response_schema(*, objection_pending: bool) -> dict:
    """Constrain the Judge JSON to the current procedural state."""
    actions = list(_JUDGE_PROCEDURAL_ACTIONS)
    ruling_values = ["sustained", "overruled", None] if objection_pending else [None]
    if not objection_pending:
        actions = [action for action in actions if action not in {"sustain_objection", "overrule_objection"}]

    nullable_string = {"type": ["string", "null"]}
    return {
        "type": "object",
        "properties": {
            "spoken_text": {"type": "string", "minLength": 1},
            "procedural_action": {
                "type": ["string", "null"],
                "enum": [*actions, None],
            },
            "ruling": {
                "type": ["string", "null"],
                "enum": ruling_values,
            },
            "reasoning": nullable_string,
            "next_recommended_speaker": {
                "type": ["string", "null"],
                "enum": ["learner", "opposing_counsel", "witness", None],
            },
        },
        "required": [
            "spoken_text",
            "procedural_action",
            "ruling",
            "reasoning",
            "next_recommended_speaker",
        ],
        "additionalProperties": False,
    }


def _build_objection_ruling_schema() -> dict:
    """Require a complete, structured ruling for the dedicated objection endpoint."""
    return {
        "type": "object",
        "properties": {
            "spoken_text": {"type": "string", "minLength": 1},
            "procedural_action": {
                "type": "string",
                "enum": ["sustain_objection", "overrule_objection"],
            },
            "ruling": {"type": "string", "enum": ["sustained", "overruled"]},
            "reasoning": {"type": "string", "minLength": 1},
            "next_recommended_speaker": {
                "type": ["string", "null"],
                "enum": ["learner", "opposing_counsel", "witness", None],
            },
        },
        "required": [
            "spoken_text",
            "procedural_action",
            "ruling",
            "reasoning",
            "next_recommended_speaker",
        ],
        "additionalProperties": False,
    }


class JudgeService:
    """
    Dedicated AI Judge Service presiding over Courtly courtroom proceedings.

    Responsibilities:
    - Impartial, professional bench interventions in a formal, jurisdiction-neutral judicial register.
    - Context-driven dialogue generation adhering to established case facts and simulation rules.
    - Evaluation of formal evidentiary objections with reasoned rulings.
    - Decoupled, transactional persistence using existing Turn and Objection schemas.
    - Resilient error handling without phantom turns or state corruption on provider failures.
    """

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        context_service: CourtroomContextService | None = None,
        retrieval_service: LegalRetrievalService | None = None,
    ) -> None:
        self.llm_client = llm_client or get_llm_client(agent="judge")
        self.context_service = context_service or CourtroomContextService()
        self.retrieval_service = (
            retrieval_service
            if retrieval_service is not None
            else (get_retrieval_service() if rag_settings.RAG_ENABLED else None)
        )

    def _build_rag_query(self, context, user_prompt: str | None, pending_obj) -> str:
        """Builds a focused retrieval query from current submission, objection, or legal issues."""
        parts: list[str] = []
        if pending_obj:
            parts.append(f"{pending_obj.objection_type} {pending_obj.grounds}")
        if user_prompt and user_prompt.strip():
            parts.append(user_prompt.strip())
        elif context.transcript:
            parts.append(context.transcript[-1].text)
        if context.case.legal_issues and (
            not parts or context.session.current_stage in (1, 4, 5)
        ):
            parts.append(context.case.legal_issues[0])
        return " ".join(parts).strip()

    async def _complete_json(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float,
        max_tokens: int,
        response_schema: dict | None = None,
    ):
        """Prefer provider JSON mode while retaining compatibility with older test/client adapters."""
        complete_json = getattr(self.llm_client, "complete_json", None)
        if callable(complete_json):
            kwargs = {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
            if response_schema is not None:
                try:
                    parameters = inspect.signature(complete_json).parameters.values()
                    supports_schema = any(
                        parameter.name == "response_schema"
                        or parameter.kind is inspect.Parameter.VAR_KEYWORD
                        for parameter in parameters
                    )
                except (TypeError, ValueError):
                    supports_schema = True
                if supports_schema:
                    kwargs["response_schema"] = response_schema
            return await complete_json(**kwargs)
        return await self.llm_client.complete(messages=messages, temperature=temperature, max_tokens=max_tokens)

    async def respond(
        self,
        session_id: int,
        current_user: User | int,
        db: DbSession,
        user_prompt: str | None = None,
    ) -> JudgeResponseOut:
        """
        Generates an authoritative, stage-appropriate AI Judge response to the active
        session state or counsel submission.
        """
        session = get_owned_session(session_id, current_user, db)

        if session.status != "IN_PROGRESS":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot generate judicial responses for a session that is not in progress.",
            )

        # 1. Assemble verified courtroom context
        context = self.context_service.build_context(
            session_id=session.id,
            current_user=current_user,
            db=db,
            max_transcript_turns=20,
        )
        context_str = self.context_service.formatter.format_context_for_prompt(
            context,
            target_role="judge",
        )
        previous_judge_responses = [
            turn.text for turn in context.transcript if turn.speaker_type == SPEAKER_JUDGE
        ]
        previous_counsel_responses = [
            turn.text for turn in context.transcript
            if turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
        ]
        recent_participant_turns = [
            turn.text for turn in context.transcript
            if turn.speaker_type != SPEAKER_JUDGE
        ]
        latest_non_judge_turn = next(
            (turn for turn in reversed(context.transcript) if turn.speaker_type != SPEAKER_JUDGE),
            None,
        )

        # 2. Check for pending objections requiring bench resolution
        pending_obj = context.pending_objections[0] if context.pending_objections else None

        def append_unprompted_ruling_violation(parsed_response, issues):
            if pending_obj is None and (
                parsed_response.get("ruling") is not None
                or parsed_response.get("procedural_action") in {"sustain_objection", "overrule_objection"}
            ) and "issues an objection ruling when no objection is pending" not in issues:
                issues.append("issues an objection ruling when no objection is pending")

        # 3. Retrieve bounded educational legal context (fail-open)
        rag_query = self._build_rag_query(context, user_prompt, pending_obj)
        rag_context_str, rag_sources = await retrieve_prompt_rag_context(
            self.retrieval_service,
            rag_query,
            stage=session.current_stage,
            jurisdiction=context.case.jurisdiction,
            case_id=context.case.slug,
            case_version=context.case.case_version,
            timeout_seconds=rag_settings.RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )

        # 4. Build prompt messages with case jurisdiction awareness
        messages = build_judge_prompt(
            context_str=context_str,
            user_prompt=user_prompt,
            pending_objection=pending_obj,
            jurisdiction=context.case.jurisdiction,
            rag_context_str=rag_context_str or None,
            current_stage=session.current_stage,
            previous_judge_responses=previous_judge_responses,
            latest_turn_speaker=(latest_non_judge_turn.speaker_type if latest_non_judge_turn else None),
            latest_turn_text=(latest_non_judge_turn.text if latest_non_judge_turn else None),
        )
        logger.info(
            "Courtroom RAG prompt role=judge stage=%s context_injected=%s source_count=%s",
            session.current_stage,
            str(bool(rag_context_str)).lower(),
            len(rag_sources),
        )

        # 4. Invoke LLM client with strict error boundary. A Stage 5 answer must
        # actually decide the matter; a procedural placeholder cannot complete a hearing.
        response_schema = _build_judge_response_schema(objection_pending=pending_obj is not None)

        async def request_judicial_response(prompt_messages):
            try:
                return await self._complete_json(
                    messages=prompt_messages,
                    temperature=0.2,
                    max_tokens=450 if session.current_stage == 5 else 600,
                    response_schema=response_schema,
                )
            except LLMTimeoutError:
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail="Judicial response timed out. Please try your submission again.",
                )
            except (LLMAuthenticationError, LLMConfigurationError):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Judicial AI service configuration error.",
                )
            except (LLMAPIError, Exception):  # noqa: BLE001
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Judicial AI service is temporarily unavailable.",
                )

        llm_resp = await request_judicial_response(messages)
        response_source = "llm"
        parsed = parse_judge_llm_response(llm_resp.text, session.current_stage)
        if session.current_stage == 5 and parsed.get("procedural_action") is None:
            # Stage 5 is already an explicit final-judgment operation. This
            # server-owned action label is safe to derive from the route stage;
            # the generated judgment text still has to pass all factual and
            # disposition validators before it can be persisted.
            parsed["procedural_action"] = "deliver_final_judgment"
        response_violations = judge_response_violations(
            parsed.get("spoken_text", ""),
            previous_judge_responses,
            previous_counsel_responses,
            current_stage=session.current_stage,
            latest_turn_speaker=(latest_non_judge_turn.speaker_type if latest_non_judge_turn else None),
            next_recommended_speaker=parsed.get("next_recommended_speaker"),
            context_str=context_str,
            recent_participant_turns=recent_participant_turns,
        )
        append_unprompted_ruling_violation(parsed, response_violations)
        final_violations = (
            final_judgment_violations(parsed.get("spoken_text", ""), context_str)
            if session.current_stage == 5
            else []
        )
        if session.current_stage == 5 and parsed.get("procedural_action") != "deliver_final_judgment":
            final_violations.insert(0, "procedural_action is not deliver_final_judgment")
        invalid_final_judgment = bool(final_violations)
        if response_violations or invalid_final_judgment:
            if session.current_stage == 5:
                validation_issues = [*response_violations, *final_violations]
                repair_reason = (
                    "Replace the rejected draft with a new final judgment. Validation issues: "
                    + "; ".join(validation_issues)
                    + ". Write four distinct short sentences in this order: established facts; the "
                    "contractual delivery/materiality finding supported by the supplied terms; whether "
                    "the record establishes a causal link to sensor loss; and an explicit outcome for the "
                    "general damages claim and damages relief. When causation or amount is not established, "
                    "state that the damages claim is not established on this record and damages are denied. "
                    "Do not repeat a sentence or copy wording from the rejected draft. Use the case record map "
                    "already in the prompt. Return all required JSON keys, with procedural_action exactly "
                    "'deliver_final_judgment' and the other three optional fields set to null."
                )
            elif response_violations:
                if "does not contain a spoken judicial response" in response_violations:
                    repair_reason = (
                        "The prior JSON omitted the required spoken_text. Return a complete JSON object with a "
                        "concise, neutral spoken response appropriate to the current stage and latest saved turn. "
                        "Do not put JSON text inside spoken_text. Include all required JSON keys."
                    )
                    if (
                        session.current_stage == 4
                        and latest_non_judge_turn is not None
                        and latest_non_judge_turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
                    ):
                        repair_reason += (
                            " Defendant Counsel has just completed closing submissions. Give one neutral sentence "
                            "allowing the Student Advocate a brief reply, if any. Do not repeat counsel's argument, "
                            "make a finding, or deliver judgment. Set next_recommended_speaker to 'learner'."
                        )
                elif "claims parties have already made submissions before the hearing opened" in response_violations:
                    repair_reason = (
                        "This is the first Judge turn and no party has spoken. Correct the rejected claim that "
                        "submissions or a Defendant response already occurred. Give a brief, neutral courtroom "
                        "opening and invite the Student Advocate to begin. Do not invent prior events."
                    )
                elif (
                    session.current_stage == 4
                    and latest_non_judge_turn is not None
                    and latest_non_judge_turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
                    and any(
                        "Opposing Counsel sentence" in issue
                        or "objection ruling when no objection is pending" in issue
                        for issue in response_violations
                    )
                ):
                    repair_reason = (
                        "The Defendant's closing submission has ended, but no objection is pending. Correct these "
                        "issues: " + "; ".join(response_violations) + ". Give only one neutral procedural sentence "
                        "allowing Student Advocate a brief reply, if any. Do not repeat, summarize, adopt, or quote "
                        "any Counsel argument. Do not rule on an objection or deliver a final judgment. Set ruling, "
                        "reasoning, and procedural_action to null, and next_recommended_speaker to 'learner'."
                    )
                else:
                    repair_reason = (
                        "Revise the prior answer. It repeated an earlier Judge response or has these "
                        "validation violations: "
                        + "; ".join(response_violations)
                        + ". The initial opening invitation has already happened. Do not greet, restate the "
                        "case, or invite opening submissions again. Give one concise, neutral procedural "
                        "direction responding to the latest saved non-Judge turn included in the prompt. Do not "
                        "adopt, repeat, or paraphrase counsel advocacy."
                    )
                if any("saved participant sentence" in issue for issue in response_violations):
                    repair_reason += (
                        " The rejected answer copied a saved participant sentence. Do not repeat or lightly rephrase "
                        "the learner, Counsel, or witness. Give a distinct neutral direction that serves the current "
                        "procedural need."
                    )
            else:
                repair_reason = (
                    "Your previous Stage 5 answer failed final-decision validation: "
                    + "; ".join(final_violations)
                    + ". You have not decided the case; your prior answer did not decide the case. "
                    "Deliver a reasoned disposition now. State whether the claim is established "
                    "or not established on the supplied record and whether supported relief is granted, "
                    "denied, or limited. An unresolved evidentiary issue does not leave the proceeding "
                    "undecided. For Nova Systems v. Solis Logistics, do not assert that the carrier's "
                    "conduct or delivery delay caused sensor damage; the supplied record does not prove "
                    "that link, and it does not establish transit humidity conditions. Do not find either "
                    "that environmental protections were or were not maintained. Do not invent evidence, "
                    "contract terms, jurisdiction-specific law, or remedies. Keep the answer concise and "
                    "consistent with established facts. Return JSON with procedural_action exactly "
                    "'deliver_final_judgment' and next_recommended_speaker null."
                )
            if session.current_stage != 5 and response_violations and final_violations:
                repair_reason += (
                    " The answer must also satisfy final-decision checks: "
                    + "; ".join(final_violations)
                    + ". Deliver an explicit claim and relief disposition from the record; do not leave the proceeding undecided."
                )
            if session.current_stage == 5:
                if any("judicially admitted" in issue for issue in final_violations):
                    repair_reason += (
                        " The context says exhibit admission status is not recorded. Do not call exhibits admitted."
                    )
                if any("requested relief" in issue for issue in final_violations):
                    repair_reason += (
                        " The case materials identify only a general damages claim and do not specify another remedy. "
                        "Remove any specific relief not present in the materials."
                    )
                if any("upholds damages" in issue for issue in final_violations):
                    repair_reason += (
                        " The response says causation is not established but also upholds damages. Keep those conclusions "
                        "consistent, and distinguish a finding on late delivery from proof of sensor loss."
                    )
                if any("judicially admitted" in issue for issue in final_violations):
                    repair_reason += (
                        " The context says exhibit admission status is not recorded. Do not call the exhibits "
                        "or the record 'admitted'; refer to the supplied record and distinguish presented items "
                        "from evidence with a recorded judicial admission."
                    )
                if any("requested relief" in issue for issue in final_violations):
                    repair_reason += (
                        " The Nova Systems materials describe a general damages claim but do not specify an "
                        "injunction or mitigation measures as requested relief. Mitigation is listed as an issue, "
                        "not a remedy. Remove those unsupported remedy requests and decide only supported relief."
                    )
            if (
                session.current_stage in (0, 1)
                and latest_non_judge_turn
                and latest_non_judge_turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
            ):
                repair_reason += (
                    " Opposing Counsel has just spoken, so the Student Advocate speaks next. Do not invite Defendant "
                    "Counsel or Opposing Counsel again. Address the latest saved response or identify the specific "
                    "procedural issue that remains. Avoid a generic instruction to continue submissions. Set "
                    "next_recommended_speaker to 'learner'."
                )
            if any(
                "stage advancement" in issue or "witness examination" in issue
                for issue in response_violations
            ):
                repair_reason += (
                    f" The previous answer announced future proceedings. The active stage is still {session.current_stage}; "
                    "replace that with one concise, neutral direction selected from the latest saved submission, "
                    "the current stage, and any pending request. Do not reuse a generic floor-control sentence or "
                    "a prior Judge direction. "
                    "Do not announce or imply a stage "
                    "change or begin witness examination. Only the student's explicit Advance Stage action "
                    "changes stages; witnesses cannot be examined before the examination stage."
                )
            repair_messages = [*messages]
            is_early_speaker_direction_repair = (
                session.current_stage in (0, 1)
                and latest_non_judge_turn is not None
                and latest_non_judge_turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
            )
            is_stage_four_counsel_echo_repair = (
                session.current_stage == 4
                and latest_non_judge_turn is not None
                and latest_non_judge_turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
                and any(
                    "Opposing Counsel sentence" in issue
                    or "objection ruling when no objection is pending" in issue
                    for issue in response_violations
                )
            )
            if (
                session.current_stage != 5
                and not is_early_speaker_direction_repair
                and not is_stage_four_counsel_echo_repair
            ):
                repair_messages.append(LLMMessage(role="assistant", content=llm_resp.text))
            repair_messages.append(LLMMessage(role="user", content=repair_reason))
            llm_resp = await request_judicial_response(repair_messages)
            response_source = "llm_repair"
            parsed = parse_judge_llm_response(llm_resp.text, session.current_stage)
            if session.current_stage == 5 and parsed.get("procedural_action") is None:
                parsed["procedural_action"] = "deliver_final_judgment"
            response_violations = judge_response_violations(
                parsed.get("spoken_text", ""),
                previous_judge_responses,
                previous_counsel_responses,
                current_stage=session.current_stage,
                latest_turn_speaker=(latest_non_judge_turn.speaker_type if latest_non_judge_turn else None),
                next_recommended_speaker=parsed.get("next_recommended_speaker"),
                context_str=context_str,
                recent_participant_turns=recent_participant_turns,
            )
            append_unprompted_ruling_violation(parsed, response_violations)
            final_violations = (
                final_judgment_violations(parsed.get("spoken_text", ""), context_str)
                if session.current_stage == 5
                else []
            )
            if session.current_stage == 5 and parsed.get("procedural_action") != "deliver_final_judgment":
                final_violations.insert(0, "procedural_action is not deliver_final_judgment")
            invalid_final_judgment = bool(final_violations)
            if response_violations or invalid_final_judgment:
                repeated_response = any(
                    "repeats a prior Judge response" in issue
                    or "repeats a substantive sentence" in issue
                    or "repeats a saved participant sentence" in issue
                    for issue in response_violations
                )
                # A safe, server-authored neutral floor-control direction can
                # recover not only exact/near repeats but also the stage-0/1
                # floor-control lapses that a retry failed to correct: the Judge
                # re-inviting opening submissions after the hearing has begun, or
                # directing the next submission to the wrong party after an
                # exchange has occurred. For these the deterministic recovery
                # branches below produce a correct, speaker-appropriate in-stage
                # direction, so recovering keeps the hearing playable instead of
                # bricking it with a 502 on every retry.
                #
                # Deliberately NOT recovered here (they keep their strict
                # 502/retry contract so the validators are never masked):
                # future-stage narration, witness-examination announcements, and
                # the first-turn "parties already submitted" hallucination.
                # Recovery is also only safe when no objection is pending (an
                # objection needs a real ruling, not a floor-control direction)
                # and never for the Stage 5 final judgment.
                stage_awareness_violation = any(
                    "reopens opening submissions" in issue
                    or "directs the next submission" in issue
                    or "recommends Opposing Counsel instead of the learner" in issue
                    for issue in response_violations
                )
                if (
                    session.current_stage != 5
                    and pending_obj is None
                    and not invalid_final_judgment
                    and (repeated_response or stage_awareness_violation)
                ):
                    if session.current_stage in (0, 1) and latest_non_judge_turn and latest_non_judge_turn.speaker_type == SPEAKER_OPPOSING_COUNSEL:
                        recovery_text = (
                            "The Court has heard the opposing submission. Student Advocate may address that response "
                            "or identify a specific issue that remains unresolved."
                        )
                        recovery_next_speaker = "learner"
                    elif session.current_stage in (0, 1) and latest_non_judge_turn and latest_non_judge_turn.speaker_type == SPEAKER_LEARNER:
                        recovery_text = (
                            "The Court has noted the Student Advocate's latest submission. Opposing Counsel may respond "
                            "to the issue presented."
                        )
                        recovery_next_speaker = "opposing_counsel"
                    elif session.current_stage in (2, 3) and latest_non_judge_turn and latest_non_judge_turn.speaker_type == "witness":
                        recovery_text = (
                            "The Court has heard the witness's answer. Student Advocate may ask a focused follow-up "
                            "within the witness's personal knowledge or indicate that there are no further questions."
                        )
                        recovery_next_speaker = "learner"
                    elif session.current_stage == 4 and latest_non_judge_turn and latest_non_judge_turn.speaker_type == SPEAKER_OPPOSING_COUNSEL:
                        recovery_text = (
                            "The Court has heard the closing submission. Student Advocate may make a brief reply, "
                            "if any, before the record closes."
                        )
                        recovery_next_speaker = "learner"
                    else:
                        recovery_text = (
                            "The Court has noted the latest saved turn. Please identify the specific unresolved issue "
                            "or procedural direction that requires the Court's attention."
                        )
                        recovery_next_speaker = None
                    recovery_violations = judge_response_violations(
                        recovery_text,
                        previous_judge_responses,
                        previous_counsel_responses,
                        current_stage=session.current_stage,
                        latest_turn_speaker=(latest_non_judge_turn.speaker_type if latest_non_judge_turn else None),
                        next_recommended_speaker=recovery_next_speaker,
                        context_str=context_str,
                        recent_participant_turns=recent_participant_turns,
                    )
                    if not recovery_violations:
                        parsed = {
                            "spoken_text": recovery_text,
                            "procedural_action": "contextual_procedural_direction",
                            "ruling": None,
                            "reasoning": None,
                            "next_recommended_speaker": recovery_next_speaker,
                        }
                        response_violations = []
                        invalid_final_judgment = False
                        response_source = "deterministic_recovery"
                if response_violations or invalid_final_judgment:
                    failures = [*response_violations, *final_violations]
                    failure_detail = "; ".join(failures) or "response validation failed"
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=(
                            f"The Judge response did not pass validation ({failure_detail}). "
                            "No turn was saved; retry the courtroom action."
                        ),
                    )

        # 5. Parse and normalize decision
        decision = JudgeDecision(**parsed)

        # 6. Atomic Persistence using existing models
        applied_ruling = None
        applied_reasoning = None

        def _apply_pending_ruling(tx_db: DbSession) -> None:
            nonlocal applied_ruling, applied_reasoning
            if pending_obj and decision.ruling in (RULING_SUSTAINED, RULING_OVERRULED):
                db_obj = tx_db.get(Objection, pending_obj.id)
                if db_obj and db_obj.ruling == RULING_PENDING:
                    db_obj.ruling = decision.ruling
                    db_obj.reasoning = decision.reasoning or "Ruled upon by Presiding Judge during trial proceeding."
                    applied_ruling = db_obj.ruling
                    applied_reasoning = db_obj.reasoning

        turn = create_turn_atomically(
            db=db,
            session_id=session.id,
            speaker_type=SPEAKER_JUDGE,
            stage_index=session.current_stage,
            text=decision.spoken_text,
            on_before_commit=_apply_pending_ruling,
            generation_source=response_source,
        )

        return JudgeResponseOut(
            turn_id=turn.id,
            session_id=session.id,
            sequence_no=turn.sequence_no,
            speaker_type=turn.speaker_type,
            stage_index=turn.stage_index,
            text=turn.text,
            procedural_action=decision.procedural_action,
            objection_ruling=applied_ruling,
            objection_reasoning=applied_reasoning,
            next_recommended_speaker=decision.next_recommended_speaker,
            rag_sources=rag_sources,
            generation_source=response_source,
        )

    async def evaluate_objection(
        self,
        session_id: int,
        objection_id: int,
        current_user: User | int,
        db: DbSession,
    ) -> JudgeObjectionRulingOut:
        """
        Evaluates a specific formal evidentiary objection, records the judicial ruling
        ('sustained' or 'overruled') with legal reasoning, and records the Judge's spoken
        ruling turn in the transcript.
        """
        session = get_owned_session(session_id, current_user, db)

        if session.status != "IN_PROGRESS":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot rule on objections for a session that is not in progress.",
            )

        db_obj = db.get(Objection, objection_id)
        if not db_obj or db_obj.session_id != session.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Objection #{objection_id} not found for this session.",
            )

        # Duplicate ruling prevention
        if db_obj.ruling != RULING_PENDING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Objection #{db_obj.id} has already been ruled upon with ruling '{db_obj.ruling}'.",
            )

        # 1. Assemble verified courtroom context
        context = self.context_service.build_context(
            session_id=session.id,
            current_user=current_user,
            db=db,
            max_transcript_turns=20,
        )
        context_str = self.context_service.formatter.format_context_for_prompt(
            context,
            target_role="judge",
        )

        obj_ctx = next((o for o in context.objections if o.id == db_obj.id), None)
        if not obj_ctx:
            obj_ctx = Objection.model_validate(db_obj) if hasattr(Objection, "model_validate") else None

        # 2. Retrieve bounded educational context for the objection & build prompt
        rag_query = self._build_rag_query(context, None, obj_ctx)
        rag_context_str, rag_sources = await retrieve_prompt_rag_context(
            self.retrieval_service,
            rag_query,
            stage=session.current_stage,
            jurisdiction=context.case.jurisdiction,
            case_id=context.case.slug,
            case_version=context.case.case_version,
            timeout_seconds=rag_settings.RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )

        messages = build_judge_prompt(
            context_str=context_str,
            user_prompt=None,
            pending_objection=obj_ctx,
            jurisdiction=context.case.jurisdiction,
            rag_context_str=rag_context_str or None,
        )
        logger.info(
            "Courtroom RAG prompt role=judge stage=%s context_injected=%s source_count=%s",
            session.current_stage,
            str(bool(rag_context_str)).lower(),
            len(rag_sources),
        )

        # 3. Call LLM with error handling (no persistence before success)
        try:
            llm_resp = await self._complete_json(
                messages=messages,
                temperature=0.1,
                max_tokens=500,
                response_schema=_build_objection_ruling_schema(),
            )
        except LLMTimeoutError:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Judicial response timed out. Please try ruling again.",
            )
        except (LLMAuthenticationError, LLMConfigurationError):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Judicial AI service configuration error.",
            )
        except (LLMAPIError, Exception):  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Judicial AI service is temporarily unavailable.",
            )

        parsed = parse_judge_llm_response(llm_resp.text, session.current_stage)
        objected_turn = db.get(Turn, db_obj.turn_id)
        objected_turn_text = objected_turn.text if objected_turn is not None else None
        response_issues = _objection_response_issues(
            parsed,
            objection_type=db_obj.objection_type,
            referenced_turn_text=objected_turn_text,
        )
        if response_issues:
            factual_repair_guidance = ""
            if any("personal observation of the handover" in issue for issue in response_issues):
                factual_repair_guidance = (
                    " The objected-to testimony does not state that the witness personally observed the handover. "
                    "Do not add that fact. Base the ruling on the actual words, or state that the current record does not establish the foundation."
                )
            repair_messages = [
                *messages,
                LLMMessage(role="assistant", content=llm_resp.text),
                LLMMessage(
                    role="user",
                    content=(
                        "Your objection response did not meet the required structured ruling schema. "
                        "Apply only the objection type, grounds, record, and simulation rules already supplied; "
                        "do not infer a ruling from the objection label alone and do not invent a national statute. "
                        "Return one JSON object with spoken_text, procedural_action, ruling, reasoning, and "
                        "next_recommended_speaker. Use the exact key spoken_text, not 'spoke'. Include every key. "
                        "The ruling must be exactly 'sustained' or 'overruled'; the spoken text must state "
                        "that same ruling and reasoning must be a concise, non-empty string, never null. "
                        + factual_repair_guidance
                        + " Correct these issues: " + "; ".join(response_issues)
                    ),
                ),
            ]
            try:
                llm_resp = await self._complete_json(
                    messages=repair_messages,
                    temperature=0.0,
                    max_tokens=350,
                    response_schema=_build_objection_ruling_schema(),
                )
            except LLMTimeoutError:
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail="Judicial response timed out while correcting the objection ruling. Please retry.",
                )
            except (LLMAuthenticationError, LLMConfigurationError):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Judicial AI service configuration error.",
                )
            except (LLMAPIError, Exception):  # noqa: BLE001
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Judicial AI service is temporarily unavailable.",
                )
            parsed = parse_judge_llm_response(llm_resp.text, session.current_stage)
            response_issues = _objection_response_issues(
                parsed,
                objection_type=db_obj.objection_type,
                referenced_turn_text=objected_turn_text,
            )
            if response_issues:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=(
                        "The Judge could not produce a valid objection ruling; no ruling or turn was saved. "
                        + "; ".join(response_issues)
                    ),
                )

        ruling = parsed["ruling"]
        reasoning = parsed["reasoning"].strip()
        spoken_text = parsed["spoken_text"].strip()

        # 4. Atomic Database Update
        def _apply_objection_ruling(tx_db: DbSession) -> None:
            target_obj = tx_db.get(Objection, objection_id)
            if target_obj:
                target_obj.ruling = ruling
                target_obj.reasoning = reasoning

        judge_turn = create_turn_atomically(
            db=db,
            session_id=session.id,
            speaker_type=SPEAKER_JUDGE,
            stage_index=session.current_stage,
            text=spoken_text,
            on_before_commit=_apply_objection_ruling,
        )
        db.refresh(db_obj)

        return JudgeObjectionRulingOut(
            objection_id=db_obj.id,
            turn_id=db_obj.turn_id,
            objection_type=db_obj.objection_type,
            grounds=db_obj.grounds,
            ruling=db_obj.ruling,
            reasoning=db_obj.reasoning,
            judge_turn_id=judge_turn.id,
            judge_spoken_text=judge_turn.text,
            procedural_action=parsed.get("procedural_action") or f"{ruling}_objection",
            rag_sources=rag_sources,
        )
