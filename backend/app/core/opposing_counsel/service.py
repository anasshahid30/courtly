from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session as DbSession

from app.core.context.service import CourtroomContextService
from app.core.llm import get_llm_client
from app.core.llm.base import LLMClient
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
    build_opposing_counsel_prompt,
    parse_opposing_counsel_llm_response,
)
from app.core.rag.config import rag_settings
from app.core.rag.context import has_unresolved_source_references, retrieve_prompt_rag_context
from app.core.rag.retrieval import LegalRetrievalService, get_retrieval_service
from app.core.trial import (
    SPEAKER_OPPOSING_COUNSEL,
    create_turn_atomically,
    get_owned_session,
)
from app.models import User


class OpposingCounselService:
    """
    Dedicated AI Opposing Counsel Service representing the adverse party in Courtly courtroom proceedings.

    Responsibilities:
    - Formidable, intelligent, and strategically challenging advocacy for the Defendant.
    - Context-driven responses grounded in established case facts, challenging student assertions.
    - Strict adherence to admitted evidence without fabricating unpresented documents or legal citations.
    - Safe, atomic turn persistence under speaker_type='opposing_counsel'.
    - Resilient error handling without phantom turns or state corruption on provider failures.
    """

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        context_service: CourtroomContextService | None = None,
        retrieval_service: LegalRetrievalService | None = None,
    ) -> None:
        self.llm_client = llm_client or get_llm_client()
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

        # 2. Extract Defendant party & counsel metadata
        def_party = next(
            (p for p in context.case.parties if p.role.lower() == "defendant"),
            None,
        )
        def_name = def_party.name if def_party else "Defendant Solis Logistics Corp"
        def_counsel = def_party.counsel if def_party else "Eleanor Davies KC"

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
            timeout_seconds=rag_settings.RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )

        # 4. Build prompt messages
        messages = build_opposing_counsel_prompt(
            context_str=context_str,
            user_prompt=user_prompt,
            stage_index=session.current_stage,
            jurisdiction=context.case.jurisdiction,
            defendant_party=def_name,
            defendant_counsel=def_counsel,
            rag_context_str=rag_context_str or None,
            level_number=session.level_number,
        )

        # 4. Invoke LLM client with strict error boundary
        try:
            llm_resp = await self.llm_client.complete(
                messages=messages,
                temperature=0.3,
                max_tokens=600,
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
        try:
            parsed = parse_opposing_counsel_llm_response(llm_resp.text, session.current_stage)
            decision = OpposingCounselDecision(**parsed)
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=502, detail="Opposing Counsel AI returned an invalid structured decision; no turn was recorded.") from exc
        if has_unresolved_source_references(decision.spoken_text, rag_sources):
            raise HTTPException(status_code=502, detail="Opposing Counsel AI cited a source that was not retrieved; no turn was recorded.")

        # 6. Atomic Persistence using existing Turn model
        turn = create_turn_atomically(
            db=db,
            session_id=session.id,
            speaker_type=SPEAKER_OPPOSING_COUNSEL,
            stage_index=session.current_stage,
            text=decision.spoken_text,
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
            rag_sources=rag_sources,
        )
