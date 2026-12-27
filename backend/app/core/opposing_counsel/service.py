import logging
import re

from fastapi import HTTPException, status
from sqlalchemy.orm import Session as DbSession

from app.core.context.service import CourtroomContextService
from app.core.llm import get_llm_client
from app.core.llm.base import LLMClient, LLMMessage
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMTimeoutError,
)
from app.core.opposing_counsel.models import (
    OpposingCounselDecision,
    OpposingCounselResponseOut,
)
from app.core.opposing_counsel.prompts import (
    build_document_grounding_contract,
    build_early_stage_opposing_counsel_prompt,
    build_opposing_counsel_prompt,
    build_opposing_counsel_system_prompt,
    build_party_specific_opposing_prompt,
    opposing_counsel_response_violations,
    parse_opposing_counsel_llm_response,
    student_relies_on_unlisted_quality_report,
    summarize_early_stage_submission_for_repair,
    unprovided_contract_term_violations,
)
from app.core.opposing_counsel.recovery import (
    DeterministicCounselRecovery,
    build_deterministic_opposing_recovery,
)
from app.core.prompt_safety import neutralise_untrusted
from app.core.rag.config import rag_settings
from app.core.rag.context import retrieve_prompt_rag_context
from app.core.rag.retrieval import LegalRetrievalService, get_retrieval_service
from app.core.trial import (
    SPEAKER_OPPOSING_COUNSEL,
    create_turn_atomically,
    get_owned_session,
)
from app.models import Turn, User

logger = logging.getLogger(__name__)


def _summarize_prior_counsel_topics(responses: list[str]) -> str:
    """Describe issues already argued without placing reusable sentences in the prompt."""
    combined = " ".join(responses).casefold()
    topics = []
    if "materiality" in combined or "material breach" in combined:
        topics.append("the legal materiality of the delivery delay")
    if "quantity delivered" in combined or "delivered quantity" in combined:
        topics.append("the unspecified total quantity delivered")
    if "causation" in combined or "caused" in combined or "causal link" in combined:
        topics.append("whether the delay caused the moisture damage")
    if "notice" in combined and ("hours" in combined or "timely" in combined):
        topics.append("the timing of claim notice")
    if "humidity-sealed" in combined or "container requirement" in combined:
        topics.append("the container requirement and its unresolved compliance")
    if "weather" in combined:
        topics.append("the limits of the weather testimony")
    if not topics:
        topics.append("the earlier defense issue")
    return "; ".join(topics)


class OpposingCounselService:
    """
    Dedicated AI Opposing Counsel Service representing the adverse party in Courtly courtroom proceedings.

    Responsibilities:
    - Formidable, intelligent, and strategically challenging advocacy for the Defendant.
    - Context-driven responses grounded in established case facts, challenging student assertions.
    - Respect for the stored presented/unpresented distinction without treating presentation as judicial admission.
    - Safe, atomic turn persistence under speaker_type='opposing_counsel'.
    - Resilient error handling without phantom turns or state corruption on provider failures.
    """

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        context_service: CourtroomContextService | None = None,
        retrieval_service: LegalRetrievalService | None = None,
    ) -> None:
        self.llm_client = llm_client or get_llm_client(agent="opposing_counsel")
        self.context_service = context_service or CourtroomContextService()
        self.retrieval_service = (
            retrieval_service
            if retrieval_service is not None
            else (get_retrieval_service() if rag_settings.RAG_ENABLED else None)
        )

    async def respond(
        self,
        session_id: int,
        current_user: User | int,
        db: DbSession,
        user_prompt: str | None = None,
    ) -> OpposingCounselResponseOut:
        """
        Generates an authoritative, stage-appropriate AI Opposing Counsel response challenging
        the student's arguments and defending the client's position.
        """
        session = get_owned_session(session_id, current_user, db)

        if session.status != "IN_PROGRESS":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot generate opposing counsel responses for a session that is not in progress.",
            )

        latest_learner_turn = (
            db.query(Turn)
            .filter(Turn.session_id == session.id, Turn.speaker_type == "learner")
            .order_by(Turn.sequence_no.desc(), Turn.id.desc())
            .first()
        )
        saved_student_submission = (
            user_prompt
            if user_prompt and user_prompt.strip()
            else (
                latest_learner_turn.text
                if latest_learner_turn is not None
                else (user_prompt or "")
            )
        )
        if latest_learner_turn is not None and (
            user_prompt is None or user_prompt.strip() == latest_learner_turn.text.strip()
        ):
            existing_response = (
                db.query(Turn)
                .filter(
                    Turn.session_id == session.id,
                    Turn.speaker_type == SPEAKER_OPPOSING_COUNSEL,
                    Turn.sequence_no > latest_learner_turn.sequence_no,
                )

                .order_by(Turn.sequence_no.asc(), Turn.id.asc())
                .first()
            )
            if existing_response is not None:
                return OpposingCounselResponseOut(
                    turn_id=existing_response.id,
                    session_id=existing_response.session_id,
                    sequence_no=existing_response.sequence_no,
                    stage_index=existing_response.stage_index,
                    text=existing_response.text,
                    generation_source=existing_response.generation_source,
                )

        # Counsel addresses the persisted learner turn when the UI sends an
        # empty retry payload after saving the student submission.
        user_prompt = neutralise_untrusted(saved_student_submission)

        response_source = "llm"
        recovery_reason: str | None = None

        # 1. Assemble verified courtroom context
        context = self.context_service.build_context(
            session_id=session.id,
            current_user=current_user,
            db=db,
            max_transcript_turns=20,
        )
        context_str = self.context_service.formatter.format_context_for_prompt(
            context,
            target_role="opposing_counsel",
        )
        learner_submissions = [
            neutralise_untrusted(turn.text) for turn in context.transcript if turn.speaker_type == "learner"
        ]
        previous_counsel_responses = [
            turn.text
            for turn in context.transcript
            if turn.speaker_type == SPEAKER_OPPOSING_COUNSEL
        ]
        prompt_previous_counsel_responses = previous_counsel_responses
        if previous_counsel_responses and session.current_stage in (0, 1):
            # Repeating the full Counsel dialogue in both formatted transcript and
            # a separate prompt section encourages small models to copy it. Keep
            # all original turns for persistence and validation, but give the model
            # a non-verbatim topic summary and the latest exact student submission.
            for response in previous_counsel_responses:
                context_str = context_str.replace(
                    neutralise_untrusted(response),
                    "[Earlier Defendant Counsel wording omitted; see the topic summary below.]",
                )
            prompt_previous_counsel_responses = [
                "Topics already addressed: "
                + _summarize_prior_counsel_topics(previous_counsel_responses)
                + ". Do not repeat these points unless new evidence requires a specific response."
            ]
        presented_evidence_summaries = [
            f"{evidence.title}: {evidence.description}"
            for evidence in context.presented_evidence
        ]
        case_document_titles = [evidence.title for evidence in context.case.evidence_bundle]
        presented_ids = {evidence.id for evidence in context.presented_evidence}
        presented_document_records = [
            {
                "id": evidence.id,
                "title": evidence.title,
                "date": evidence.date or "",
                "description": evidence.description,
                "status": (
                    "PRESENTED; ADMISSION NOT RECORDED"
                    if evidence.id in presented_ids
                    else "UNPRESENTED"
                ),
            }
            for evidence in context.case.evidence_bundle
        ]
        document_grounding_contract = build_document_grounding_contract(
            user_prompt or "", presented_document_records
        )
        user_prompt_in_context = bool(
            user_prompt
            and any(
                submission.strip() == user_prompt.strip()
                for submission in learner_submissions
            )
        )

        # Resolve both parties from the saved student side. The old integration
        # always assigned Defendant Counsel, even when the student represented
        # the Defendant.
        student_party = next(
            (p for p in context.case.parties if p.counsel == session.student_role),
            None,
        )
        opposing_party = next(
            (p for p in context.case.parties if student_party and p.id != student_party.id),
            next((p for p in context.case.parties if p.role.lower() == "defendant"), None),
        )
        # Existing specialized prompts and factual validators are written for a
        # Claimant student. Defendant-side sessions use an explicit side-aware
        # prompt and the role-neutral response checks below.
        student_is_defendant = bool(student_party and student_party.role.lower() == "defendant")
        def_party = next(
            (p for p in context.case.parties if p.role.lower() == "defendant"),
            None,
        )
        active_opponent = opposing_party or def_party
        def_name = active_opponent.name if active_opponent else "the opposing party"
        def_counsel = active_opponent.counsel if active_opponent else "Opposing Counsel"
        opponent_role = active_opponent.role if active_opponent else "opposing"
        opposing_side_key = "claimant" if student_is_defendant else "defendant"
        opposing_party_name = (active_opponent.name if active_opponent else "").casefold()
        opposing_witnesses = [
            witness for witness in context.case.witnesses
            if opposing_side_key in (witness.role or "").casefold()
            or (opposing_party_name and opposing_party_name in (witness.role or "").casefold())
        ]
        allowed_witness_names = [witness.name for witness in opposing_witnesses]
        allowed_expert_names = [
            witness.name for witness in opposing_witnesses
            if re.search(r"\bexpert\b", witness.role or "", re.IGNORECASE)
        ]
        context_str += (
            "\n\n=== OPPOSING COUNSEL WITNESS AUTHORITY ===\n"
            f"The only witnesses this advocate may commit to calling are: "
            f"{', '.join(allowed_witness_names) if allowed_witness_names else 'none listed for this party'}. "
            f"An expert may be promised only when explicitly listed with an expert role: "
            f"{', '.join(allowed_expert_names) if allowed_expert_names else 'none'}. "
            "Never promise an unlisted witness, expert, document, or evidentiary event."
        )

        # 3. Retrieve bounded educational legal context (fail-open)
        rag_query = (user_prompt or "").strip()
        if not rag_query and context.transcript:
            rag_query = context.transcript[-1].text
        if not rag_query and context.case.legal_issues:
            rag_query = context.case.legal_issues[0]

        rag_context_str, rag_sources = await retrieve_prompt_rag_context(
            self.retrieval_service,
            rag_query,
            stage=session.current_stage,
            jurisdiction=context.case.jurisdiction,
            case_id=context.case.slug,
            case_version=context.case.case_version,
            timeout_seconds=rag_settings.RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )

        # 4. Build prompt messages
        if student_is_defendant:
            messages = build_party_specific_opposing_prompt(
                context_str=context_str,
                latest_submission=user_prompt or (context.transcript[-1].text if context.transcript else ""),
                opposing_party=def_name,
                opposing_counsel=def_counsel,
                opposing_role=opponent_role,
                student_role=student_party.role,
                stage_index=session.current_stage,
                rag_context_str=rag_context_str or None,
            )
        elif context.case.slug == "contract_breach_demo" and session.current_stage in (0, 1) and user_prompt:
            presented_ids = {evidence.id for evidence in context.presented_evidence}
            document_entries = [
                f"ID {evidence.id}; {evidence.title}; date {evidence.date or 'not recorded'} "
                f"[{presented_status}]: {evidence.description}"
                for evidence in context.case.evidence_bundle
                for presented_status in [
                    "PRESENTED; ADMISSION NOT RECORDED"
                    if evidence.id in presented_ids
                    else "UNPRESENTED"
                ]
            ]
            messages = build_early_stage_opposing_counsel_prompt(
                case_title=context.case.title,
                stage_index=session.current_stage,
                jurisdiction=context.case.jurisdiction,
                defendant_party=def_name,
                defendant_counsel=def_counsel,
                agreed_facts=context.case.agreed_facts,
                legal_issues=context.case.legal_issues,
                document_entries=document_entries,
                prior_counsel_topics=(
                    _summarize_prior_counsel_topics(previous_counsel_responses)
                    if previous_counsel_responses
                    else "None."
                ),
                latest_submission=user_prompt,
                rag_context_str=rag_context_str or None,
                document_grounding_contract=document_grounding_contract,
            )
        else:
            messages = build_opposing_counsel_prompt(
                context_str=context_str,
                user_prompt=user_prompt,
                stage_index=session.current_stage,
                jurisdiction=context.case.jurisdiction,
                defendant_party=def_name,
                defendant_counsel=def_counsel,
                rag_context_str=rag_context_str or None,
                case_slug=context.case.slug,
                user_prompt_in_context=user_prompt_in_context,
                previous_counsel_responses=prompt_previous_counsel_responses,
                presented_evidence_summaries=presented_evidence_summaries,
                case_document_titles=case_document_titles,
                learner_submissions_to_redact=(
                    learner_submissions if session.current_stage == 4 else None
                ),
            )

        logger.info(
            "Courtroom RAG prompt role=opposing_counsel stage=%s "
            "context_injected=%s source_count=%s",
            session.current_stage,
            str(bool(rag_context_str)).lower(),
            len(rag_sources),
        )

        # 4. Invoke LLM client with strict error boundary
        try:
            llm_resp = await self.llm_client.complete(
                messages=messages,
                temperature=0.3,
                max_tokens=320 if session.current_stage in (0, 1) else 600,
            )
        except LLMTimeoutError:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Opposing counsel response timed out. Please try your submission again.",
            )
        except (LLMAuthenticationError, LLMConfigurationError):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Opposing counsel AI service configuration error.",
            )
        except (LLMAPIError, Exception):  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Opposing counsel AI service is temporarily unavailable.",
            )

        # 5. Parse and normalize decision
        parsed = parse_opposing_counsel_llm_response(llm_resp.text, session.current_stage)
        violations = opposing_counsel_response_violations(
            parsed.get("spoken_text", ""),
            user_prompt,
            context.case.agreed_facts,
            previous_submissions=learner_submissions,
            case_slug=None if student_is_defendant else context.case.slug,
            stage_index=session.current_stage,
            unpresented_document_titles=[
                evidence.title for evidence in context.unpresented_evidence
            ],
            previous_counsel_responses=previous_counsel_responses,
            case_document_titles=case_document_titles,
            presented_document_records=presented_document_records,
            allowed_witness_names=allowed_witness_names,
            allowed_expert_names=allowed_expert_names,
            dossier_witness_names=[witness.name for witness in context.case.witnesses],
        )
        case_record_texts = [
            *context.case.agreed_facts,
            *(evidence.description for evidence in context.case.evidence_bundle),
        ]

        def validate_candidate(spoken_text: str) -> list[str]:
            candidate_violations = opposing_counsel_response_violations(
                spoken_text,
                saved_student_submission,
                context.case.agreed_facts,
                previous_submissions=learner_submissions,
                case_slug=None if student_is_defendant else context.case.slug,
                stage_index=session.current_stage,
                unpresented_document_titles=[
                    evidence.title for evidence in context.unpresented_evidence
                ],
                previous_counsel_responses=previous_counsel_responses,
                case_document_titles=case_document_titles,
                presented_document_records=presented_document_records,
                allowed_witness_names=allowed_witness_names,
                allowed_expert_names=allowed_expert_names,
                dossier_witness_names=[witness.name for witness in context.case.witnesses],
            )
            if student_is_defendant:
                candidate_violations.extend(
                    unprovided_contract_term_violations(spoken_text, case_record_texts)
                )
            return candidate_violations

        def deterministic_recovery(
            rejected_violations: list[str],
        ) -> tuple[dict[str, object], DeterministicCounselRecovery]:
            recovery = build_deterministic_opposing_recovery(
                latest_submission=saved_student_submission,
                stage_index=session.current_stage,
                opposing_party=def_name,
                agreed_facts=context.case.agreed_facts,
                document_records=presented_document_records,
            )
            recovery_violations = validate_candidate(recovery.spoken_text)
            if recovery_violations:
                logger.error(
                    "Opposing Counsel deterministic recovery rejected; no response persisted "
                    "(session_id=%s, stage_index=%s, prior_violations=%s, recovery_violations=%s)",
                    session.id,
                    session.current_stage,
                    rejected_violations,
                    recovery_violations,
                )
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=(
                        "Opposing counsel generation and grounded recovery both failed validation; "
                        "no response was saved. Your student submission remains saved and can be retried."
                    ),
                )
            logger.warning(
                "Opposing Counsel used deterministic grounded recovery "
                "(session_id=%s, stage_index=%s, reason=%s, prior_violations=%s)",
                session.id,
                session.current_stage,
                recovery.recovery_reason,
                rejected_violations,
            )
            return (
                {
                    "spoken_text": recovery.spoken_text,
                    "stage_index": session.current_stage,
                    "advocate_strategy": recovery.advocate_strategy,
                    "objection_raised": None,
                    "next_recommended_speaker": "judge",
                },
                recovery,
            )

        if student_is_defendant:
            violations.extend(
                unprovided_contract_term_violations(
                    parsed.get("spoken_text", ""), case_record_texts
                )
            )
        if violations and student_is_defendant:
            # Defendant-side learners need the same party assignment and
            # role-neutral validator during the single bounded repair. The
            # Nova-specific repair path below was authored for Claimant students.
            repair_messages = [
                *messages,
                LLMMessage(
                    role="user",
                    content=(
                        "ONE BOUNDED REPAIR. The previous draft failed these checks: "
                        + "; ".join(violations)
                        + ". Rewrite it from scratch for the opposing party named in the system message. "
                        "Address only the student's latest issue in one or two concise sentences. Do not copy, "
                        "quote, or closely paraphrase the student; do not introduce a document, quantity, contract "
                        "term, factual point, or legal issue the student did not raise. Do not decide the case or "
                        "speak as the Defendant when your represented party is the Claimant. Return the required JSON."
                    ),
                ),
            ]
            try:
                repair_response = await self.llm_client.complete(
                    messages=repair_messages, temperature=0.1, max_tokens=220
                )
            except LLMTimeoutError as exc:
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail="Opposing counsel response timed out during factual correction. Please retry.",
                ) from exc
            except (LLMAuthenticationError, LLMConfigurationError, LLMAPIError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Opposing counsel could not produce a grounded response. Please retry.",
                ) from exc
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Opposing counsel could not produce a response during factual correction. Please retry.",
                ) from exc
            parsed = parse_opposing_counsel_llm_response(repair_response.text, session.current_stage)
            violations = opposing_counsel_response_violations(
                parsed.get("spoken_text", ""),
                user_prompt,
                context.case.agreed_facts,
                previous_submissions=learner_submissions,
                case_slug=None,
                stage_index=session.current_stage,
                unpresented_document_titles=[evidence.title for evidence in context.unpresented_evidence],
                previous_counsel_responses=previous_counsel_responses,
                case_document_titles=case_document_titles,
                presented_document_records=presented_document_records,
                allowed_witness_names=allowed_witness_names,
                allowed_expert_names=allowed_expert_names,
                dossier_witness_names=[witness.name for witness in context.case.witnesses],
            )
            violations.extend(
                unprovided_contract_term_violations(
                    parsed.get("spoken_text", ""), case_record_texts
                )
            )
            if violations:
                parsed, recovery = deterministic_recovery(violations)
                response_source = recovery.generation_source
                recovery_reason = recovery.recovery_reason
                violations = []
            else:
                response_source = "llm_repair"
        initial_response_rejected = bool(violations)
        unpresented_document_issues: list[str] = []
        if violations:
            case_repair_guidance = ""
            if context.case.slug == "contract_breach_demo":
                unpresented_document_issues = [
                    issue for issue in violations if issue.startswith("relies on unpresented document ")
                ]
                if unpresented_document_issues:
                    unpresented_names = ", ".join(issue.split("'", 2)[1] for issue in unpresented_document_issues)
                    case_repair_guidance += (
                        f" The authoritative session state marks {unpresented_names} as UNPRESENTED. It is listed in the dossier "
                        "but has not been tendered in this hearing. Do not cite or describe its contents as evidence. "
                        "State that its contents cannot yet be relied on and invite Claimant Counsel to tender it. "
                        "Do not say it is admitted or that Defendant Counsel tendered it."
                    )
                if any("late-delivery fact" in issue for issue in violations):
                    case_repair_guidance += (
                        " The May 15 deadline and June 2 delivery eighteen days later are agreed facts; do not deny "
                        "the deadline or say delivery complied with it. You may argue legal materiality without altering dates."
                    )
                if any("already-agreed late delivery" in issue for issue in violations):
                    case_repair_guidance += (
                        " The late delivery is already agreed and must not be assigned to the Claimant to prove. "
                        "Address only a genuinely disputed issue such as whether the delay caused the damage or the "
                        "amount of proven loss. Do not deny or repeat the agreed delivery chronology."
                    )
                if any("denies the established moisture-ingress" in issue for issue in violations):
                    case_repair_guidance += (
                        " The agreed moisture-ingress and failed-quality-test facts on arrival must be "
                        "acknowledged; challenge only causation or proven loss."
                    )
                if any("asserts that moisture ingress occurred at arrival" in issue for issue in violations):
                    case_repair_guidance += (
                        " The facts establish that the moisture condition was present by arrival; they do not establish "
                        "when the ingress occurred. Do not state that it occurred at arrival. Distinguish the established "
                        "arrival condition from the unresolved timing and cause."
                    )
                if any("asserts that arrival establishes when the damage occurred" in issue for issue in violations):
                    case_repair_guidance += (
                        " Arrival establishes when the condition was found, not when damage occurred. Do not assert that "
                        "the sensors were damaged at arrival or at another specific time. State only that the record does "
                        "not establish when the ingress or damage occurred."
                    )
                if any("unestablished causal link for the moisture damage" in issue for issue in violations):
                    case_repair_guidance += (
                        " The record establishes the arrival condition but does not establish that the late delivery caused it. "
                        "Do not call the damage resulting from the delay or breach; describe the causal connection as unproved."
                    )
                if any("categorical denial of the unestablished causal link" in issue for issue in violations):
                    case_repair_guidance += (
                        " The record does not establish either that the delay caused the damage or that it did not. "
                        "Do not state a definite causal or non-causal conclusion; argue only that the causal link is not "
                        "established on this record."
                    )
                if any("contractual notice period or requirement" in issue for issue in violations):
                    case_repair_guidance += (
                        " The case materials establish notice within forty-eight hours but supply no additional "
                        "contractual notice requirement or underlying correspondence. Do not invent a notice term; "
                        "address only the established timing and its disputed legal effect."
                    )
                if any("weather caused the delivery delay" in issue for issue in violations):
                    case_repair_guidance += (
                        " If discussing weather, attribute it specifically to Marcus Vance's testimony; "
                        "do not assert it as established fact or automatic excuse."
                    )
                if any("humidity-sealed container requirement" in issue for issue in violations):
                    case_repair_guidance += (
                        " The humidity-sealed-container requirement is agreed; do not deny its existence."
                    )
                if any("concedes the Claimant's breach theory" in issue for issue in violations):
                    case_repair_guidance += (
                        " Do not state that the delay was, constitutes, or amounts to a material breach, and do not "
                        "describe breach as established. Materiality and breach remain disputed legal issues for the "
                        "Court under the supplied contract facts. For this early stage, state that lateness alone does "
                        "not resolve the contractual issue, then preserve one supported defense on causation or proven "
                        "loss. Do not invent a contract term or deny the agreed delay."
                    )
                if any("concedes delivery-delay materiality" in issue for issue in violations):
                    case_repair_guidance += (
                        " Acknowledge that delivery was late, but do not state that the delay was material or that "
                        "materiality is established. The legal effect remains for the Court to assess from the agreed "
                        "contract requirements; do not cite the unpresented agreement as evidence."
                    )
                if any("unprovided contractual grace period" in issue for issue in violations):
                    case_repair_guidance += (
                        " The case file supplies no grace period or grace-period clause. Remove that assertion; do not invent any contract term. "
                        "The agreed late delivery remains established, while its legal effect remains disputed."
                    )
                if any("unestablished cause or excuse" in issue or "logistical delay was unforeseen" in issue for issue in violations):
                    case_repair_guidance += (
                        " The agreed facts establish logistical delay but do not establish its cause or that it was unforeseen. "
                        "Do not assert weather, force majeure, an unexpected event, or any excuse before supporting testimony."
                    )
                if any("unsupported specific internal cause" in issue for issue in violations):
                    case_repair_guidance += (
                        " The agreed facts establish that logistical delays occurred but do not identify a specific internal, "
                        "operational, dispatch, routing, or staffing cause. Do not infer one; state only that the delay's cause "
                        "is not established in the agreed facts."
                    )
                if any("unrecorded Defendant admission" in issue for issue in violations):
                    case_repair_guidance += (
                        " The record contains no Defendant admission or undertaking to accept liability, pay, repair, or compensate. "
                        "Do not attribute one to the client; argue only the supported defense position."
                    )
                if any("unsupported absence of contractual terms" in issue for issue in violations):
                    case_repair_guidance += (
                        " The full agreement text is not supplied. State only that the case file does not provide the additional term; "
                        "do not claim the contract itself lacks a penalty, remedy, or grace clause."
                    )
                if any("unsupported absence of contractual materiality terms" in issue for issue in violations):
                    case_repair_guidance += (
                        " The full agreement text is not supplied. Do not claim what the contract does or does not say about materiality. "
                        "Argue only that lateness alone does not resolve the legal issue under the facts provided, and leave the legal effect for the Court."
                    )
                if any("conflates contractual materiality with causation" in issue for issue in violations):
                    case_repair_guidance += (
                        " Keep contractual significance of delay separate from whether delay caused the claimed damage. "
                        "Do not say materiality hinges on causation; state that the Court must assess the legal effect of the agreed delay, "
                        "and address causation only as a separate issue if needed."
                    )
                if any("specific contractual materiality standard" in issue for issue in violations):
                    case_repair_guidance += (
                        " The supplied case record does not include the full agreement or a specific materiality standard. "
                        "Do not say this is or is not a material breach under an unsupplied contract term. Acknowledge the agreed eighteen-day lateness "
                        "and say its contractual significance remains for the Court; do not add another defense issue."
                    )
                if any("introduces an unrequested total-delivered-quantity issue" in issue for issue in violations):
                    case_repair_guidance += (
                        " The latest submission alleges breach based on an asserted eighty-day delay, but the agreed delay is eighteen days. "
                        "Correct that discrepancy, acknowledge the agreed lateness, and address only whether lateness alone resolves its legal effect. "
                        "Do not mention sensor counts, total quantity, causation, or another defense issue; do not invent contract terms."
                    )
                if any("claims that Defendant Counsel tendered" in issue for issue in violations):
                    case_repair_guidance += (
                        " Claimant Counsel made this tender. Refer to it as the Claimant's presented document and do not say Defendant Counsel tendered it."
                    )
                if any("quality inspection report that is absent" in issue for issue in violations):
                    case_repair_guidance += (
                        " The latest learner reference to a quality inspection report is not supported by the document "
                        "index; the dossier lists no such report. Do not attribute facts to that report or say it was "
                        "presented. The agreed facts independently establish failed quality testing on arrival and must "
                        "not be described as disputed. Address the request for that document by asking that it be "
                        "identified and tendered before its contents are considered."
                    )
                if any("denies the established failed-quality-testing fact" in issue for issue in violations):
                    case_repair_guidance += (
                        " The failed quality-testing result on arrival is an agreed fact. Do not call the failure or "
                        "testing result disputed; distinguish the established result from the unresolved cause of the "
                        "moisture ingress."
                    )
                if any("quantity shortfall" in issue for issue in violations):
                    case_repair_guidance += (
                        " The record does not establish whether fewer than 5,000 sensors were delivered. "
                        "The 1,200 figure identifies affected sensors, not the total delivered. Do not assert "
                        "a shortage or say that only 1,200 sensors were delivered. Choose a supported point "
                        "about materiality, causation, or proven loss instead."
                    )
                    latest_submission = (user_prompt or "").casefold()
                    if any(marker in latest_submission for marker in ("causation", "caused", "cause", "loss")):
                        case_repair_guidance += (
                            " The student's point concerns causation and loss. For this repair, omit all numbers, "
                            "delivery-volume claims, and materiality based on quantity. Address only that the record "
                            "does not establish a causal link between the agreed delay and the moisture damage, and "
                            "that the Claimant must prove the link. Do not assert that the delay caused the damage. "
                            "Use one concise sentence in fresh words."
                        )
                if any("repeats or closely paraphrases" in issue for issue in violations):
                    case_repair_guidance += (
                        " Remove any copied learner sentence or legal argument and make the Defendant's "
                        "point in independently chosen wording. For this repair, do not recap dates, quantities, "
                        "delivery chronology, or arrival-condition facts. Address one legal issue directly without "
                        "a factual opening. The agreement required delivery of 5,000 sensors, while 1,200 affected "
                        "sensors are a subset. The record does not establish a quantity shortfall or total quantity "
                        "delivered; do not assert either."
                    )
                    latest_submission = (user_prompt or "").casefold()
                    if any(marker in latest_submission for marker in ("causation", "caused", "cause", "loss", "damage")):
                        prior_counsel_text = " ".join(previous_counsel_responses).casefold()
                        if any(marker in prior_counsel_text for marker in ("causation", "caused", "causal link")):
                            case_repair_guidance += (
                                " The learner raised causation or loss, but Counsel already addressed that issue. "
                                "Reply in exactly one concise sentence framing materiality as unresolved for the Court; "
                                "do not say a breach occurred or was material. Do not mention quantity, sensor counts, "
                                "dates, moisture, damage, causation, or loss in this repair."
                            )
                        else:
                            case_repair_guidance += (
                                " The learner's discernible point concerns causation or loss. Reply in exactly one "
                                "concise sentence limited to the record not establishing that delay caused the moisture "
                                "damage and the Claimant's need to prove the link. Do not discuss materiality, breach, "
                                "quantity, sensor counts, delivery dates, or any other defense issue in this repair."
                            )
                if any("bases materiality on an unestablished delivered quantity" in issue for issue in violations):
                    case_repair_guidance += (
                        " Do not argue from delivered quantity: the record does not establish the total quantity "
                        "delivered. Remove all quantity, sensor-count, and materiality language. Address only the "
                        "student's supported point about causation or proven loss in one concise sentence."
                    )
                if any("repeats a prior Opposing Counsel response" in issue for issue in violations):
                    earlier_arguments = _summarize_prior_counsel_topics(
                        previous_counsel_responses
                    )
                    case_repair_guidance += (
                        " Earlier Defendant arguments already covered are these topics:\n"
                        f"{earlier_arguments}\n"
                        "Do not reuse these topics or any prior sentence. Generate a fresh response from scratch rather than "
                        "editing the rejected draft. If the latest submission adds a presented document, address "
                        "that document's recorded scope and evidentiary limit in fresh words. Do not treat it as "
                        "admitted or add details beyond its description. Avoid adding a generic sentence that "
                        "merely repeats a defense point already on the record."
                    )
                    latest_submission = (user_prompt or "").casefold()
                    known_documents = [
                        title.casefold() for title in (case_document_titles or [])
                    ]
                    if (
                        context.case.slug == "contract_breach_demo"
                        and student_relies_on_unlisted_quality_report(latest_submission)
                        and not any("quality inspection report" in title for title in known_documents)
                    ):
                        case_repair_guidance += (
                            " The latest student submission names a quality inspection report, but no such report is "
                            "listed in the case document index. Address that new point directly: do not claim the report "
                            "was filed, presented, or admitted, and do not describe contents from it. Preserve the separate "
                            "agreed fact that 1,200 sensors had moisture ingress and failed testing on arrival. Ask that "
                            "any separate report be identified and tendered before relying on its contents. Do not repeat "
                            "Counsel's earlier materiality or delivered-quantity argument."
                        )
                    if presented_evidence_summaries:
                        evidence_summaries = "\n".join(
                            f"- {summary}" for summary in presented_evidence_summaries
                        )
                        case_repair_guidance += (
                            " The following items were presented, with admission status unrecorded:\n"
                            f"{evidence_summaries}\n"
                            "If the student's latest statement concerns one of these items, answer its stated scope "
                            "rather than repeating the earlier causation or burden-of-proof wording."
                        )
                    if session.current_stage in (0, 1):
                        earlier_text = " ".join(previous_counsel_responses).casefold()
                        if any(
                            marker in earlier_text
                            for marker in (
                                "causation",
                                "caused",
                                "causal link",
                                "when the ingress",
                                "prove that link",
                            )
                        ):
                            if presented_evidence_summaries:
                                case_repair_guidance += (
                                    " The earlier response already addressed causation. Use one concise sentence "
                                    "about the presented document's limited scope; do not state that it proves when "
                                    "ingress occurred or proves a causal link. Do not add a second generic causation "
                                    "or burden-of-proof sentence."
                                )
                            else:
                                case_repair_guidance += (
                                    " The earlier response already addressed causation. For this repair, address only "
                                    "whether the agreed eighteen-day delay is material under the supplied contract facts. "
                                    "Do not mention moisture, ingress, damage, or whether delay caused anything. The "
                                    "deadline and late delivery are agreed; do not deny them. Do not invent another "
                                    "contract term. Use one concise sentence explaining that materiality remains for "
                                    "the Court to assess from the record, with no additional causal or burden-of-proof sentence."
                                )
                        elif any(
                            marker in earlier_text
                            for marker in ("materiality", "material breach")
                        ):
                            case_repair_guidance += (
                                " The earlier response already addressed materiality. For this repair, address only "
                                "causation: the record does not establish when moisture ingress occurred or that "
                                "delay caused it. Do not repeat the materiality point or state when damage occurred. "
                                "Keep the agreed arrival condition intact and use one concise sentence."
                            )
                if any("absence of contemporaneous environmental records" in issue for issue in violations):
                    case_repair_guidance += (
                        " The dossier does not say whether environmental records exist; do not claim they "
                        "are absent."
                    )
                if any("handover assertion" in issue for issue in violations):
                    case_repair_guidance += (
                        " Do not infer carrier knowledge or compliant cargo conditions from the handover "
                        "account; omit that inference."
                    )
                if any("failed to maintain environmental protections" in issue for issue in violations):
                    case_repair_guidance += (
                        " Do not assert that the carrier failed to maintain environmental protections; "
                        "the case record does not establish that."
                    )
                if any("unestablished compliance" in issue for issue in violations):
                    case_repair_guidance += (
                        " The record does not establish that the carrier complied with the humidity-sealed container "
                        "requirement. Do not claim compliance; argue only what the existing record supports."
                    )
                if any("scheduled Defendant witness" in issue for issue in violations):
                    case_repair_guidance += (
                        " No witness has testified at this stage. Do not present Marcus Vance's account as testimony; "
                        "do not mention weather in this preliminary response."
                    )
                if session.current_stage in (0, 1):
                    latest = (user_prompt or "").casefold()
                    if "quality inspection report" not in latest:
                        if "bill of lading" in latest or "delivery confirmation" in latest:
                            case_repair_guidance += (
                                " The latest submission specifically concerns the Bill of Lading and Delivery Confirmation. "
                                "Answer that document's recorded scope (delivery date and, where relevant, the described arrival condition); "
                                "do not pivot to total quantity, materiality, or an unrelated defense issue. If admission is not recorded, "
                                "do not call it admitted. Use one or two concise sentences."
                            )
                        elif any(marker in latest for marker in ("causation", "caused", "cause", "causal link")):
                            case_repair_guidance += (
                                " The latest submission asks about causation. Preserve the agreed arrival damage and failed-testing facts, "
                                "and address only whether the record links that condition to the late delivery. Do not claim when ingress occurred; "
                                "do not pivot to quantity or materiality. Use one or two concise sentences."
                            )
                        elif any(marker in latest for marker in ("contractual effect", "materiality", "material breach")):
                            case_repair_guidance += (
                                " The latest submission asks about the contractual significance of the agreed late delivery. Acknowledge the delay, "
                                "then address whether it alone resolves materiality under the supplied record. Do not introduce sensor counts, "
                                "total delivered quantity, causation, or a different defense issue. Do not declare liability resolved. "
                                "Use one or two concise sentences."
                            )
                if session.current_stage in (0, 1):
                    case_repair_guidance += (
                        " For this early stage, use one or two concise sentences and follow the specific issue and "
                        "restrictions above. Do not add a second defense theory or factual recap. Do not discuss weather, "
                        "container compliance, environmental protections, mitigation, or missing contract terms. "
                        "Do not copy a learner sentence or legal point."
                    )
            logger.warning(
                "Opposing Counsel response requires factual/role repair "
                "(session_id=%s, stage_index=%s, violations=%s)",
                session.id,
                session.current_stage,
                violations,
            )
            is_repetition_repair = any(
                "repeats or closely paraphrases" in issue
                or "repeats a prior Opposing Counsel response" in issue
                for issue in violations
            )
            repair_task = (
                "Generate a fresh response from scratch. Do not copy any complete sentence from the learner or prior Counsel. "
                "Address the latest submission directly and correct every listed violation. "
                if is_repetition_repair
                else "Revise your response to provide an independent defense argument and correct every listed violation. "
            )
            repair_messages = [
                *messages,
                *(
                    []
                    if is_repetition_repair
                    else [LLMMessage(role="assistant", content=llm_resp.text)]
                ),
                LLMMessage(
                    role="user",
                    content=(
                        repair_task
                        + "The response must remain in the Defendant's advocate role and must not repeat a prior Opposing Counsel response. "
                        + f"Issues to correct: {', '.join(violations)}. Do not deny or alter any agreed case fact, "
                        "and do not introduce a new factual assertion while revising. During a repetition repair, "
                        "do not restate dates, quantities, delivery chronology, or arrival-condition facts. State "
                        "one legal point in fresh wording. The record does not establish a short delivery or the "
                        "total quantity delivered; do not claim a shortfall or that only 1,200 sensors were delivered."
                        f"{case_repair_guidance} Return only the required JSON."
                    ),
                ),
            ]
            if unpresented_document_issues and session.current_stage in (0, 1):
                unpresented_names = ", ".join(issue.split("'", 2)[1] for issue in unpresented_document_issues)
                listed_documents = "\n".join(f"- {title}" for title in case_document_titles) or "- None"
                repair_messages = [
                    LLMMessage(
                        role="system",
                        content=build_opposing_counsel_system_prompt(
                            jurisdiction=context.case.jurisdiction,
                            defendant_party=def_name,
                            defendant_counsel=def_counsel,
                        ) + (
                            "\n\nUse the application-supplied hearing state as authoritative. A document marked UNPRESENTED "
                            "has not been tendered and its contents are not evidence. Do not claim or infer its contents."
                        ),
                    ),
                    LLMMessage(
                        role="user",
                        content=(
                            f"Current preliminary hearing stage: {session.current_stage}.\n"
                            f"Authoritative dossier document index (titles only):\n{listed_documents}\n"
                            f"The response failed because it relied on this UNPRESENTED item: {unpresented_names}.\n"
                            "Respond in one concise Defendant Counsel sentence to the latest submission. State that the named item "
                            "has not been tendered, so its contents cannot yet be considered, and invite Claimant Counsel to tender it. "
                            "Do not describe its contents, state that it was presented or admitted, introduce another legal issue, or repeat prior Counsel wording. "
                            "Return only the required JSON object."
                        ),
                    ),
                ]
            elif (
                is_repetition_repair
                and context.case.slug == "contract_breach_demo"
                and student_relies_on_unlisted_quality_report(user_prompt or "")
                and not any(
                    "quality inspection report" in title.casefold()
                    for title in case_document_titles
                )
            ):
                agreed_facts = "\n".join(f"- {fact}" for fact in context.case.agreed_facts)
                document_index = "\n".join(f"- {title}" for title in case_document_titles)
                earlier_counsel = "\n".join(
                    f"- {response}" for response in prompt_previous_counsel_responses
                ) or "- None"
                presented_items = "\n".join(
                    f"- {item}" for item in presented_evidence_summaries
                ) or "- None recorded"
                focused_system = build_opposing_counsel_system_prompt(
                    jurisdiction=context.case.jurisdiction,
                    defendant_party=def_name,
                    defendant_counsel=def_counsel,
                ) + (
                    "\n\nFor this response, comply with the case facts and document index in the user message. "
                    "Never state that an unlisted document exists or describe its contents. Never dispute an agreed fact."
                )
                repair_messages = [
                    LLMMessage(role="system", content=focused_system),
                    LLMMessage(
                        role="user",
                        content=(
                            f"Current stage: {session.current_stage} (Preliminary Submissions).\n"
                            f"Latest saved student submission to answer, exactly as recorded:\n{user_prompt}\n\n"
                            f"Agreed case facts:\n{agreed_facts}\n\n"
                            f"Only documents listed in the dossier:\n{document_index}\n\n"
                            f"Documents recorded as presented (admission status is not recorded):\n{presented_items}\n\n"
                            f"Prior Defendant Counsel responses; do not repeat or paraphrase their points:\n{earlier_counsel}\n\n"
                            "The student mentions a quality inspection report. No title in the dossier index names such a report. "
                            "Do not say it exists, was presented, or proves anything. Preserve the agreed fact that 1,200 "
                            "sensors had moisture ingress and failed quality testing on arrival. Give exactly one concise "
                            "Defendant Counsel sentence, no more than 32 words. It must explicitly say the quality inspection "
                            "report is not listed in the dossier or recorded as presented and request that it be identified "
                            "and tendered before its contents are considered. Do not copy or paraphrase the student's words. "
                            "Do not mention delivery delay, materiality, delivered quantity, or causation. Return only the required JSON."
                        ),
                    ),
                ]
            elif (
                context.case.slug == "contract_breach_demo"
                and session.current_stage in (0, 1)
                and (retry_summary := summarize_early_stage_submission_for_repair(user_prompt or ""))
            ):
                retry_submission = retry_summary
                presented_ids = {evidence.id for evidence in context.presented_evidence}
                document_entries = [
                    f"ID {evidence.id}; {evidence.title} [{presented_status}]: {evidence.description}"
                    for evidence in context.case.evidence_bundle
                    for presented_status in [
                        "PRESENTED; ADMISSION NOT RECORDED"
                        if evidence.id in presented_ids
                        else "UNPRESENTED"
                    ]
                ]
                repair_messages = build_early_stage_opposing_counsel_prompt(
                    case_title=context.case.title,
                    stage_index=session.current_stage,
                    jurisdiction=context.case.jurisdiction,
                    defendant_party=def_name,
                    defendant_counsel=def_counsel,
                    agreed_facts=context.case.agreed_facts,
                    legal_issues=context.case.legal_issues,
                    document_entries=document_entries,
                    prior_counsel_topics=(
                        _summarize_prior_counsel_topics(previous_counsel_responses)
                        if previous_counsel_responses
                        else "None."
                    ),
                    latest_submission=(
                        retry_submission
                        if student_relies_on_unlisted_quality_report(user_prompt or "")
                        else user_prompt or retry_submission
                    ),
                    rag_context_str=rag_context_str or None,
                    document_grounding_contract=document_grounding_contract,
                )
                repair_messages.append(
                    LLMMessage(
                        role="user",
                        content=(
                            "ONE BOUNDED REPAIR: the previous draft was rejected by these checks: "
                            f"{', '.join(violations)}."
                            " Saved issue context (with exhibit IDs resolved above): "
                            + (
                                retry_submission
                                if student_relies_on_unlisted_quality_report(user_prompt or "")
                                else user_prompt or retry_submission
                            )
                            + "\n"
                            f"Shared document contract: {document_grounding_contract}\n"
                            "Correct each listed issue in fresh wording. Answer the document's recorded scope and its limit; "
                            "do not add another legal theory."
                            + (
                                f" Case-specific repair instructions: {case_repair_guidance}"
                                if case_repair_guidance
                                else ""
                            )
                            + " Return one or two fresh Defendant Counsel sentences in the required JSON."
                        ),
                    )
                )
            try:
                llm_resp = await self.llm_client.complete(
                    messages=repair_messages,
                    temperature=0.2,
                    max_tokens=320 if session.current_stage in (0, 1) else 600,
                )
            except LLMTimeoutError:
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail="Opposing counsel response timed out during factual correction. Please retry.",
                )
            except (LLMAuthenticationError, LLMConfigurationError, LLMAPIError, Exception):  # noqa: BLE001
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Opposing counsel could not produce a grounded response. Please retry.",
                )
            parsed = parse_opposing_counsel_llm_response(llm_resp.text, session.current_stage)
            violations = opposing_counsel_response_violations(
                parsed.get("spoken_text", ""),
                user_prompt,
                context.case.agreed_facts,
                previous_submissions=learner_submissions,
                case_slug=context.case.slug,
                stage_index=session.current_stage,
                unpresented_document_titles=[
                    evidence.title for evidence in context.unpresented_evidence
                ],
                previous_counsel_responses=previous_counsel_responses,
                case_document_titles=case_document_titles,
                presented_document_records=presented_document_records,
                allowed_witness_names=allowed_witness_names,
                allowed_expert_names=allowed_expert_names,
                dossier_witness_names=[witness.name for witness in context.case.witnesses],
            )
            if violations:
                final_repair_guidance = (
                    "Return one concise, fresh Defendant Counsel response to the exact latest submission. "
                    "Use only the agreed facts and authoritative hearing state. Do not copy the prior draft, invent evidence, "
                    "deny agreed facts, or state a disputed legal conclusion as established. "
                    f"Correct each validation issue: {', '.join(violations)}."
                )
                if any("materiality" in issue or "breach theory" in issue for issue in violations):
                    final_repair_guidance += (
                        " The record establishes the late delivery, but does not resolve whether it is a contractual breach or material. "
                        "Do not call the delay a breach or material breach; do not claim that the full contract contains or lacks a materiality term. "
                        "Acknowledge the delay and state that its legal effect remains for the Court."
                    )
                if any("causation" in issue or "causal link" in issue for issue in violations):
                    final_repair_guidance += (
                        " The agreed damage and failed testing were present by arrival. The record does not establish when ingress occurred "
                        "or whether the delay caused it. State only that the causal link is not established; do not assert either causation or its opposite."
                    )
                if any("unpresented document" in issue for issue in violations):
                    final_repair_guidance += (
                        " The named document is marked UNPRESENTED. Say it has not been tendered and its contents cannot yet be considered; "
                        "invite Claimant Counsel to tender it. Do not describe its contents or call it admitted."
                    )
                if any("quality inspection report" in issue for issue in violations):
                    final_repair_guidance += (
                        " The student expressly disclaimed reliance on the unlisted Quality Inspection Report. Do not demand or discuss that report; "
                        "answer the listed Bill of Lading and Delivery Confirmation scope instead."
                    )
                if any("document" in issue for issue in violations):
                    final_repair_guidance += (
                        " The latest point concerns the resolved document entries below. Name a recognized title or alias, "
                        "address the recorded description, and directly state its evidentiary limit. Do not switch to "
                        "materiality, quantity, or another issue."
                    )
                final_repair_messages = [
                    LLMMessage(
                        role="system",
                        content=build_opposing_counsel_system_prompt(
                            jurisdiction=context.case.jurisdiction,
                            defendant_party=def_name,
                            defendant_counsel=def_counsel,
                        ) + "\n\nThis is the final bounded factual repair. Follow the supplied hearing state exactly.",
                    ),
                    LLMMessage(
                        role="user",
                        content=(
                            f"Case: {context.case.title}. Current stage: {session.current_stage}.\n"
                            "Latest saved Student Advocate submission or preserved issue summary:\n"
                            + (
                                summarize_early_stage_submission_for_repair(user_prompt or "")
                                if student_relies_on_unlisted_quality_report(user_prompt or "")
                                else user_prompt or "(no separate latest utterance)"
                            )
                            + "\n\n"
                            "Authoritative agreed facts:\n"
                            + "\n".join(f"- {fact}" for fact in context.case.agreed_facts)
                            + "\n\nAuthoritative document statuses:\n"
                            + "\n".join(
                                f"- ID {evidence.id}; {evidence.title}; date {evidence.date or 'not recorded'}: "
                                f"{'PRESENTED; admission not recorded' if evidence.is_presented else 'UNPRESENTED'}; {evidence.description}"
                                for evidence in context.case.evidence_bundle
                            )
                            + "\n\nEarlier Counsel topics:\n"
                            + (_summarize_prior_counsel_topics(previous_counsel_responses) if previous_counsel_responses else "None.")
                            + "\n\nShared document-grounding contract:\n"
                            + document_grounding_contract
                            + "\n\n"
                            + final_repair_guidance
                            + " Return only the required JSON object."
                        ),
                    ),
                ]
                try:
                    final_llm_resp = await self.llm_client.complete(
                        messages=final_repair_messages,
                        temperature=0.1,
                        max_tokens=220 if session.current_stage in (0, 1) else 450,
                    )
                    final_parsed = parse_opposing_counsel_llm_response(
                        final_llm_resp.text, session.current_stage
                    )
                    final_violations = opposing_counsel_response_violations(
                        final_parsed.get("spoken_text", ""),
                        user_prompt,
                        context.case.agreed_facts,
                        previous_submissions=learner_submissions,
                        case_slug=context.case.slug,
                        stage_index=session.current_stage,
                        unpresented_document_titles=[evidence.title for evidence in context.unpresented_evidence],
                        previous_counsel_responses=previous_counsel_responses,
                        case_document_titles=case_document_titles,
                        presented_document_records=presented_document_records,
                        allowed_witness_names=allowed_witness_names,
                        allowed_expert_names=allowed_expert_names,
                        dossier_witness_names=[witness.name for witness in context.case.witnesses],
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Opposing Counsel final bounded repair failed (session_id=%s, stage_index=%s, error=%s)",
                        session.id,
                        session.current_stage,
                        type(exc).__name__,
                    )
                    final_violations = violations
                if not final_violations:
                    parsed = final_parsed
                    violations = []
                else:
                    logger.warning(
                        "Opposing Counsel final repair remains invalid (session_id=%s, stage_index=%s, violations=%s)",
                        session.id,
                        session.current_stage,
                        final_violations,
                    )
                    violations = final_violations

            if violations:
                parsed, recovery = deterministic_recovery(violations)
                response_source = recovery.generation_source
                recovery_reason = recovery.recovery_reason
                violations = []
            elif initial_response_rejected:
                response_source = "llm_repair"
        decision = OpposingCounselDecision(**parsed)

        # 6. Atomic Persistence using existing Turn model
        turn = create_turn_atomically(
            db=db,
            session_id=session.id,
            speaker_type=SPEAKER_OPPOSING_COUNSEL,
            stage_index=session.current_stage,
            text=decision.spoken_text,
            generation_source=response_source,
        )

        return OpposingCounselResponseOut(
            turn_id=turn.id,
            session_id=session.id,
            sequence_no=turn.sequence_no,
            speaker_type=turn.speaker_type,
            stage_index=turn.stage_index,
            text=turn.text,
            advocate_strategy=decision.advocate_strategy,
            objection_raised=decision.objection_raised,
            next_recommended_speaker=decision.next_recommended_speaker,
            generation_source=turn.generation_source,
            recovery_reason=recovery_reason,
            rag_sources=rag_sources,
        )
