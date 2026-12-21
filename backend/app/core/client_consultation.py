"""Grounded pretrial client consultation, separate from the assessed transcript."""

import json
import logging
import re
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session as DbSession

from app.core.context.service import CourtroomContextService
from app.core.llm.base import LLMClient, LLMMessage
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMTimeoutError,
)
from app.models import ClientConsultationExchange, User

MAX_QUESTION_CHARS = 1200
MAX_ANSWER_CHARS = 2200
MAX_HISTORY_EXCHANGES = 8
logger = logging.getLogger(__name__)


def assigned_client_context(session_id: int, user: User, db: DbSession) -> tuple[str, str, list[str], list[str], list[str]]:
    """Return only the assigned client's party facts and public bundle descriptions."""
    context = CourtroomContextService().build_context(
        session_id=session_id,
        current_user=user,
        db=db,
        max_transcript_turns=0,
    )
    party = next(
        (item for item in context.case.parties if item.counsel == context.session.student_role),
        None,
    )
    if party is None:
        party = next((item for item in context.case.parties if item.role.lower() == "claimant"), None)
    if party is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No client is assigned to this student's party in the case dossier.",
        )

    # Remove advocacy and liability language from party descriptions. Those
    # legacy descriptions prompted clients to recite defence theories.
    neutral_description = re.split(
        r"\b(?:seeking|contesting|claiming|denying|arguing|asserting|alleging)\b",
        party.description or "business representative",
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0].strip(" ,.;") or "business representative"

    # Deliberately exclude opponent witness files, legal analysis, and RAG.
    known_facts = list(context.case.agreed_facts)
    bundle = [f"{item.id}: {item.title}" for item in context.case.evidence_bundle]
    role_name = party.role.casefold()
    goals = [
        item for item in (context.case.requested_remedies or [])
        if re.search(rf"\b{re.escape(role_name)}\b", item, re.IGNORECASE)
    ]
    return party.name, neutral_description, known_facts, bundle, goals


def resolve_client_representative(party: Any, witnesses: list[Any]) -> Any | None:
    """Return a dossier-listed human party witness with relevant knowledge."""
    representative_name = str(getattr(party, "authorized_representative", None) or "").strip()
    party_name = str(getattr(party, "name", "")).strip().casefold()
    candidates = []
    for witness in witnesses:
        role = str(getattr(witness, "role", ""))
        witness_name = str(getattr(witness, "name", "")).strip()
        linked_party = str(getattr(witness, "party", "") or "")
        has_knowledge = bool(
            str(getattr(witness, "background", "")).strip()
            and str(getattr(witness, "statement_summary", "")).strip()
        )
        is_party_witness = (
            party_name in role.casefold()
            or linked_party.casefold() == party_name
        )
        if (
            not has_knowledge
            or not is_party_witness
            or witness_name.casefold() == party_name
            or re.search(r"\b(?:ltd|limited|corp(?:oration)?|company|llc|plc|inc(?:orporated)?)\b", witness_name, re.IGNORECASE)
        ):
            continue
        if representative_name:
            if witness_name.casefold() == representative_name.casefold():
                candidates.append(witness)
        else:
            # A named party witness such as the company's procurement director
            # may give evidence about that party. This does not assert formal
            # authority to settle or make admissions for the organisation.
            candidates.append(witness)
    return candidates[0] if len(candidates) == 1 else None


def _message_history(rows: list[ClientConsultationExchange]) -> list[LLMMessage]:
    messages: list[LLMMessage] = []
    for row in rows:
        messages.append(LLMMessage(role="user", content=row.question))
        messages.append(LLMMessage(role="assistant", content=row.answer))
    return messages


def _clean_answer(raw: str) -> str:
    answer = (raw or "").strip()
    fenced = re.fullmatch(r"```(?:text)?\s*(.*?)\s*```", answer, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        answer = fenced.group(1).strip()
    # Accept an OpenAI-compatible provider's occasional structured wrapper, but
    # never display JSON or use a scripted fallback as a client answer.
    try:
        payload: Any = json.loads(answer)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        candidate = payload.get("answer") or payload.get("response") or payload.get("spoken_text")
        answer = candidate.strip() if isinstance(candidate, str) else ""
    if not answer or len(answer) > MAX_ANSWER_CHARS:
        return ""
    if re.search(r"\b(as (?:the )?(?:judge|witness|evaluator|your lawyer|your attorney))\b", answer, re.IGNORECASE):
        return ""
    return answer


def _claims_unprovided_dossier_details(answer: str) -> bool:
    """Reject evidence-content and contract-clause claims absent from the dossier."""
    return bool(
        re.search(
            r"\b(?:documented|recorded|shown|stated|confirmed|established)\s+in\s+"
            r"(?:the\s+)?(?:bill\s+of\s+lading|delivery\s+confirmation|"
            r"quality\s+(?:assurance|inspection)\s+(?:report|record)|"
            r"inspection\s+report|case\s+file|bundle|records?)\b"
            r"|\b(?:bill\s+of\s+lading|delivery\s+confirmation|"
            r"quality\s+(?:assurance|inspection)\s+(?:report|record)|"
            r"inspection\s+report|case\s+file|bundle|records?)\s+"
            r"(?:shows?|states?|documents?|confirms?|establishes?|proves?)\b",
            answer,
            re.IGNORECASE,
        )
        or re.search(
            r"\b(?:force\s+majeure\s+clause|contract(?:ual)?\s+clause|"
            r"clause\s+\d+[\w.-]*|as\s+per\s+(?:the\s+)?contract\s+terms?|"
            r"under\s+(?:the\s+)?contract\s+terms?)\b",
            answer,
            re.IGNORECASE,
        )
    )


def _claims_internal_context(answer: str) -> bool:
    """Keep hidden prompt and case-file mechanics out of client dialogue."""
    return bool(
        re.search(
            r"\b(?:dossier|case\s+json|hidden\s+case|context\s+window|system\s+instructions?|"
            r"system\s+prompt|ai\s+prompt|training\s+data(?:set)?s?|retrieval\s+infrastructure|"
            r"language\s+model|\bllm\b|as\s+an\s+ai|the\s+information\s+(?:provided|supplied)\s+to\s+me|"
            r"provided\s+background|supplied\s+background|background\s+and\s+documents|"
            r"provided\s+documents|documents\s+provided|based\s+on\s+the\s+(?:provided\s+)?background|"
            r"case\s+(?:facts|record|established)|agreed\s+facts|(?:known\s+)?facts\s+and\s+records\s+(?:provided|supplied)|"
            r"(?:provided|supplied)\s+(?:facts|records|documents)|i\s+am\s+not\s+(?:a\s+)?legal\s+(?:advisor|adviser))\b",
            answer,
            re.IGNORECASE,
        )
        or re.search(
            r"\b(?:business\s+background|known\s+situation|document\s+titles?)\s+(?:provided|supplied)\b|"
            r"\bwithin\s+the\s+context\s+of\s+the\s+known\s+situation\b|"
            r"\bbased\s+on\s+the\s+known\s+situation\b|\bonly\s+the\s+titles\b",
            answer,
            re.IGNORECASE,
        )
    )


def _claims_damage_timing_at_arrival(answer: str) -> bool:
    """The record establishes discovery on arrival, not when damage occurred."""
    return bool(
        re.search(
            r"\b(?:damage|moisture\s+ingress|ingress|sensors?\s+(?:were\s+)?damaged)\b"
            r"[^.!?]{0,45}\b(?:occurred|happened|began|started|arose|took\s+place)\b"
              r"[^.!?]{0,30}\b(?:upon|on|at)\s+(?:(?:the|their|its)\s+)?(?:arrival|delivery|receipt)\b|"
              r"\b(?:upon|on|at)\s+(?:(?:the|their|its)\s+)?(?:arrival|delivery|receipt)\b[^.!?]{0,45}\b(?:damage|moisture\s+ingress|ingress)\b"
            r"[^.!?]{0,30}\b(?:occurred|happened|began|started|arose)\b",
            answer,
            re.IGNORECASE,
        )
    )


def _claims_unprovided_future_delivery(answer: str) -> bool:
    """Reject unsupported post-delivery inventory or future shipment claims in this case."""
    return bool(
        re.search(
            r"\b(?:remaining|replacement|additional)\s+(?:optical\s+)?sensors?\b|"
            r"\b(?:delivery|shipment|supply)\s+of\s+(?:the\s+)?remaining\b|"
            r"\bmove\s+forward\s+with\s+(?:the\s+)?delivery\b",
            answer,
            re.IGNORECASE,
        )
    )


def _claims_unprovided_loss_causation(answer: str) -> bool:
    """Keep client outcome statements within the dossier's proved delivery facts."""
    return bool(
        re.search(
            r"\b(?:damages?|loss(?:es)?)\b[^.!?]{0,55}\b(?:caused|resulting|arising)\s+by\b[^.!?]{0,45}\b(?:delay|late delivery|sensors?|moisture)\b|"
            r"\bfaulty\s+(?:optical\s+)?sensors?\b",
            answer,
            re.IGNORECASE,
        )
    )


def _claims_unprovided_specific_remedy(answer: str, goals: list[str]) -> bool:
    """Do not turn this dossier's general relief request into a specific remedy."""
    allowed = " ".join(goals).casefold()
    for stem, pattern in (
        ("compensat", r"\bcompensat(?:e|ed|ion|ing)\b"),
        ("replac", r"\breplac(?:e|ed|ement|ing)\b"),
        ("reimburs", r"\breimburs(?:e|ed|ement|ing)\b"),
        ("refund", r"\brefund(?:ed|ing)?\b"),
        ("repair", r"\brepair(?:ed|ing)?\b"),
        ("credit", r"\bcredit(?:ed|ing)?\b"),
    ):
        if re.search(pattern, answer, re.IGNORECASE) and stem not in allowed:
            return True
    return False


def _claims_unprovided_business_goal(answer: str, goals: list[str]) -> bool:
    allowed = " ".join(goals).casefold()
    return bool(
        re.search(r"\b(?:amicabl(?:e|y)|avoid (?:any )?further (?:delay|dispute)s?|continue our relationship|future deliveries)\b", answer, re.IGNORECASE)
        and not re.search(r"\b(?:amicabl(?:e|y)|avoid (?:any )?further (?:delay|dispute)s?|continue our relationship|future deliveries)\b", allowed)
    )


def _claims_unprovided_client_commitment(answer: str) -> bool:
    return bool(
        re.search(
            r"\b(?:we|i)\s+(?:will|shall|intend to|plan to|promise to|undertake to)\s+"
            r"(?:provide|deliver|replace|refund|reimburse|compensate|repair|settle|approve|ensure)\b",
            answer,
            re.IGNORECASE,
        )
    )


def _is_off_topic_for_settlement_authority(question: str, answer: str) -> bool:
    asks_authority = bool(
        re.search(r"\b(?:settlement|authority|approved amount|accept an? offer)\b", question, re.IGNORECASE)
    )
    return asks_authority and bool(
        re.search(r"\b(?:contract terms?|terms and conditions|delivery|sensors?|legal claim)\b", answer, re.IGNORECASE)
    )


def _claims_unprovided_settlement_authority(question: str, answer: str) -> bool:
    """Do not let the model invent internal authority, approvals, or management process."""
    if not re.search(r"\b(?:settlement|authority|approval|approved amount|offer)\b", question, re.IGNORECASE):
        return False
    return bool(
        re.search(
            r"\b(?:i|we|the company)\s+(?:do not|don't|does not|doesn't|lack|lacks)\s+have\s+(?:the\s+)?(?:settlement\s+)?authority\s+to\s+(?:accept|approve|authorize|authorise|make|offer|agree|settle)\b|"
            r"\b(?:not authorized|not authorised)\s+to\s+(?:accept|approve|make|offer|agree|settle)\b|"
            r"\b(?:legal team|management|board)\b|"
            r"\b(?:our|the company's)\s+settlement\s+(?:approval|authority|limit)\b",
            answer,
            re.IGNORECASE,
        )
        or re.search(
            r"\b(?:cannot|can't|(?:do not|don't)\s+have\s+authority\s+to)\s+confirm\b[^.!?]{0,90}\b(?:i\s+)?can(?:\s+only)?\s+confirm\b",
            answer,
            re.IGNORECASE,
        )
        or any(
            re.search(
                r"\b(?:i|we)\s+(?:can\s+(?:only\s+)?confirm|confirm|have|hold|possess)\b[^.!?]{0,80}\b(?:authority|approval|approved|amount)\b|"
                r"\b(?:authority|approval)\b[^.!?]{0,60}\b(?:has been approved|is approved|we have)\b",
                sentence,
                re.IGNORECASE,
            )
            for sentence in re.split(r"(?<=[.!?])\s+", answer)
            if not re.search(r"\b(?:cannot|can't|do not|don't|not sure|unable to)\b", sentence, re.IGNORECASE)
        )
    )


def _is_off_topic_for_personal_assurance(question: str, answer: str) -> bool:
    """Keep truthfulness/assurance replies direct instead of turning them into case summaries."""
    asks_assurance = bool(
        re.search(r"\b(?:truthful|honest|hiding anything|lying|can i trust you)\b", question, re.IGNORECASE)
    )
    if not asks_assurance:
        return False
    return bool(
        re.search(
            r"\b(?:context|conversation|case|details|facts|documents?|contract|agreement|shipment|delivery|"
            r"damage|claim|loss|business|provided|supplied|background)\b",
            answer,
            re.IGNORECASE,
        )
    )


def _trim_assurance_context(question: str, answer: str) -> str:
    """Remove model-added case context from a direct personal assurance answer."""
    if not re.search(
        r"\b(?:truthful|honest|hiding anything|lying|can i trust you)\b", question, re.IGNORECASE
    ):
        return answer
    trimmed = re.split(
        r"\b(?:within the context(?: of)?|in the context(?: of)?|based on|given the context(?: of)?|"
        r"in light of|considering the (?:facts|circumstances))\b",
        answer,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return trimmed.rstrip(" ,;:-") if trimmed.strip() else answer


async def generate_client_answer(
    *,
    session_id: int,
    question: str,
    user: User,
    db: DbSession,
    llm_client: LLMClient,
) -> tuple[str, str]:
    client_name, party_description, known_facts, _bundle, goals = assigned_client_context(session_id, user, db)
    recent = (
        db.query(ClientConsultationExchange)
        .filter(ClientConsultationExchange.session_id == session_id)
        .order_by(ClientConsultationExchange.exchange_no.desc())
        .limit(MAX_HISTORY_EXCHANGES)
        .all()
    )
    recent.reverse()
    system = (
        f"You work for {client_name} and are speaking privately with the student's lawyer. "
        f"Your commercial role is: {party_description}. Speak naturally in the first person as the client's "
        "representative: use 'I' for your own knowledge and 'we' for the company's position. Do not invent your "
        "name, job title, personal observations, or involvement. Answer the "
        "student's question directly. Do not give legal analysis or tell the student what law applies. Discuss your "
        "business circumstances, concerns, and desired outcome only when relevant and supported by what you know. "
        "Use the following business facts to stay consistent, and bring them up only when relevant. Do not invent "
        "personal observations, conversations, "
        "dates, amounts, motives, contract clauses, document contents, or opposing-party private information. Never "
        "mention prompts, models, hidden case files, or how these details were supplied. If you do not know an answer, "
        "say so naturally; distinguish what you personally observed from what colleagues or documents told you. For a "
        "simple personal assurance question, answer that question only in one short sentence. Do not add legal "
        "disclaimers or discuss case facts, documents, contracts, or details the student did not ask about. "
        "For other simple personal questions, answer in at most two short sentences. Do not discuss "
        "contract terms, claims, or legal outcomes unless the student asks. Do not infer causation or loss. "
        "Do not invent a future shipment, remaining stock, settlement authority, approval, or internal legal/management process. "
        "If asked about an unprovided settlement amount or authority, say naturally that you cannot confirm whether any authority or amount has been approved; do not claim that you can or cannot accept an offer or invent who must approve it. "
        "For this case, discuss the delayed delivery and affected sensors only; do not claim that other sensors remain to be delivered, call sensors faulty, or say a loss was caused by delay or sensors. The claimant's stated outcome is only appropriate contractual relief for the delay and affected sensors; no amount, loss causation, or supporting proof is supplied. "
        "Do not invent a specific replacement, refund, reimbursement, repair, credit, or compensation remedy unless that exact remedy is stated for this client. When asked about settlement authority, answer only whether you can confirm an approved authority or amount; do not shift to contract or delivery topics. "
        "When asked for the claimant's desired outcome, state only the supported request for appropriate contractual relief for the delay and affected sensors. Do not add an amicable settlement, avoiding future delays, future delivery, or relationship goal unless stated. For settlement authority, give one short, non-contradictory sentence about what you can confirm. "
        "Keep the same identity and facts throughout the consultation. Reply in plain text without JSON or role labels.\n\n"
        f"CLIENT: {client_name}\nCOMMERCIAL ROLE: {party_description}\n"
        "DETAILS YOU KNOW:\n- "
        + "\n- ".join(known_facts) +
        "\nPOSSIBLE BUSINESS OUTCOME FOR THIS PARTY:\n- " + ("\n- ".join(goals) if goals else "No specific outcome is stated.")
    )
    messages = [LLMMessage(role="system", content=system), *_message_history(recent), LLMMessage(role="user", content=question)]
    try:
        response = await llm_client.complete(messages, temperature=0.2, max_tokens=240, timeout_seconds=45)
        answer = _trim_assurance_context(question, _clean_answer(response.text))
        rejection_reasons = []
        if not answer:
            rejection_reasons.append("empty_or_wrong_role")
        if answer and _claims_unprovided_dossier_details(answer):
            rejection_reasons.append("unsupported_document_or_contract_claim")
        if answer and _claims_internal_context(answer):
            rejection_reasons.append("internal_context_leak")
        if answer and _claims_damage_timing_at_arrival(answer):
            rejection_reasons.append("unsupported_damage_timing")
        if answer and _claims_unprovided_future_delivery(answer):
            rejection_reasons.append("unsupported_future_delivery")
        if answer and _claims_unprovided_loss_causation(answer):
            rejection_reasons.append("unsupported_loss_causation")
        if answer and _claims_unprovided_specific_remedy(answer, goals):
            rejection_reasons.append("unsupported_specific_remedy")
        if answer and _claims_unprovided_business_goal(answer, goals):
            rejection_reasons.append("unsupported_business_goal")
        if answer and _claims_unprovided_client_commitment(answer):
            rejection_reasons.append("unsupported_client_commitment")
        if answer and _is_off_topic_for_settlement_authority(question, answer):
            rejection_reasons.append("off_topic_settlement_authority")
        if answer and _claims_unprovided_settlement_authority(question, answer):
            rejection_reasons.append("unsupported_settlement_authority")
        if answer and _is_off_topic_for_personal_assurance(question, answer):
            rejection_reasons.append("off_topic_personal_assurance")
        if rejection_reasons:
            logger.warning("Client response rejected before persistence (reasons=%s)", rejection_reasons)
            answer = ""
        if not answer:
            repair_messages = [
                *messages,
                LLMMessage(
                    role="user",
                    content=(
                        "Your last answer was empty or used the wrong role. Answer the student's original question "
                        "as the same client representative in concise plain text. Speak directly to the student's question. "
                        "Do not invent or describe any document contents. "
                        "Never mention a dossier, case file, prompt, model, or internal information source. "
                        "If the question is about honesty or trust, answer that personal question only in one short sentence; "
                        "do not mention case facts, documents, or contract details. "
                        "Do not say damage occurred when it was discovered. The known timing is that it was found "
                        "when the shipment arrived; if asked when it happened, say naturally that you do not know. "
                        "Do not invent or infer contract clauses or legal terms not in the known situation. "
                        "Do not invent remaining sensors, future deliveries, settlement authority, an approval process, or a legal team/management chain. If settlement authority is not known, say naturally: 'I cannot confirm whether any authority or amount has been approved.' Do not say you have or lack power to accept a settlement. "
                        "Do not call sensors faulty or claim a loss was caused by the delay or sensors. The known remedy is only appropriate contractual relief for the delay and affected sensors; no amount or supporting loss proof is supplied. "
                        "Do not propose a replacement, refund, reimbursement, repair, credit, or compensation remedy unless it is stated for this client. For settlement authority, answer only whether you can confirm an approved authority or amount. "
                        "Do not add an unstated amicable settlement, future delivery, or avoidance-of-delay goal; say only the supported contractual-relief request. Give one short, non-contradictory sentence for settlement authority. "
                        "Say naturally when you do not know. Do not invent facts or give legal advice."
                    ),
                ),
            ]
            repaired = await llm_client.complete(
                repair_messages, temperature=0.0, max_tokens=240, timeout_seconds=45
            )
            answer = _trim_assurance_context(question, _clean_answer(repaired.text))
            repair_reasons = []
            if not answer:
                repair_reasons.append("empty_or_wrong_role")
            if answer and _claims_unprovided_dossier_details(answer):
                repair_reasons.append("unsupported_document_or_contract_claim")
            if answer and _claims_internal_context(answer):
                repair_reasons.append("internal_context_leak")
            if answer and _claims_damage_timing_at_arrival(answer):
                repair_reasons.append("unsupported_damage_timing")
            if answer and _claims_unprovided_future_delivery(answer):
                repair_reasons.append("unsupported_future_delivery")
            if answer and _claims_unprovided_loss_causation(answer):
                repair_reasons.append("unsupported_loss_causation")
            if answer and _claims_unprovided_specific_remedy(answer, goals):
                repair_reasons.append("unsupported_specific_remedy")
            if answer and _claims_unprovided_business_goal(answer, goals):
                repair_reasons.append("unsupported_business_goal")
            if answer and _claims_unprovided_client_commitment(answer):
                repair_reasons.append("unsupported_client_commitment")
            if answer and _is_off_topic_for_settlement_authority(question, answer):
                repair_reasons.append("off_topic_settlement_authority")
            if answer and _claims_unprovided_settlement_authority(question, answer):
                repair_reasons.append("unsupported_settlement_authority")
            if answer and _is_off_topic_for_personal_assurance(question, answer):
                repair_reasons.append("off_topic_personal_assurance")
            if repair_reasons:
                logger.warning("Client repair rejected before persistence (reasons=%s)", repair_reasons)
                answer = ""
        if not answer:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The client could not produce a grounded response; no consultation exchange was saved.",
            )
        return client_name, answer
    except LLMTimeoutError as exc:
        raise HTTPException(status_code=504, detail="Client consultation timed out; please retry.") from exc
    except (LLMAuthenticationError, LLMConfigurationError) as exc:
        raise HTTPException(status_code=503, detail="Client consultation AI is not configured.") from exc
    except LLMAPIError as exc:
        raise HTTPException(status_code=503, detail="Client consultation AI is temporarily unavailable.") from exc
