import re

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session as DbSession

from app.core.context.service import CourtroomContextService
from app.core.judge.models import (
    JudgeDecision,
    JudgeObjectionRulingOut,
    JudgeResponseOut,
)
from app.core.judge.prompts import (
    build_judge_prompt,
    parse_judge_llm_response,
)
from app.core.llm import get_llm_client
from app.core.llm.base import LLMClient
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMTimeoutError,
)
from app.core.rag.config import rag_settings
from app.core.rag.context import has_unresolved_source_references, retrieve_prompt_rag_context
from app.core.rag.retrieval import LegalRetrievalService, get_retrieval_service
from app.core.trial import (
    RULING_OVERRULED,
    RULING_PENDING,
    RULING_SUSTAINED,
    SPEAKER_JUDGE,
    create_turn_atomically,
    get_owned_session,
)
from app.models import Objection, User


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
        self.llm_client = llm_client or get_llm_client()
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

        # 2. Check for pending objections requiring bench resolution
        pending_obj = context.pending_objections[0] if context.pending_objections else None

        # 3. Retrieve bounded educational legal context (fail-open)
        rag_query = self._build_rag_query(context, user_prompt, pending_obj)
        rag_context_str, rag_sources = await retrieve_prompt_rag_context(
            self.retrieval_service,
            rag_query,
            stage=session.current_stage,
            jurisdiction=context.case.jurisdiction,
            timeout_seconds=rag_settings.RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )

        # 4. Build prompt messages with case jurisdiction awareness
        messages = build_judge_prompt(
            context_str=context_str,
            user_prompt=user_prompt,
            pending_objection=pending_obj,
            jurisdiction=context.case.jurisdiction,
            rag_context_str=rag_context_str or None,
            level_number=session.level_number,
        )

        # 4. Invoke LLM client with strict error boundary
        try:
            llm_resp = await self.llm_client.complete(
                messages=messages,
                temperature=0.2,
                max_tokens=600,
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

        # 5. Parse and normalize decision
        try:
            parsed = parse_judge_llm_response(llm_resp.text, session.current_stage)
            decision = JudgeDecision(**parsed)
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=502, detail="Judicial AI returned an invalid structured decision; no turn was recorded.") from exc
        if has_unresolved_source_references(decision.spoken_text, rag_sources):
            raise HTTPException(status_code=502, detail="Judicial AI cited a source that was not retrieved; no turn was recorded.")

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
        if db_obj.ruling != RULING_PENDING or (db_obj.reasoning or "").startswith("FACILITATOR_REQUIRED:"):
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
            timeout_seconds=rag_settings.RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )

        messages = build_judge_prompt(
            context_str=context_str,
            user_prompt=None,
            pending_objection=obj_ctx,
            jurisdiction=context.case.jurisdiction,
            rag_context_str=rag_context_str or None,
            level_number=session.level_number,
        )

        # 3. Call LLM with error handling (no persistence before success)
        try:
            llm_resp = await self.llm_client.complete(
                messages=messages,
                temperature=0.1,
                max_tokens=500,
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

        try:
            parsed = parse_judge_llm_response(llm_resp.text, session.current_stage)
            decision = JudgeDecision(**parsed)
        except (ValueError, ValidationError):
            decision = None

        ruling = decision.ruling if decision else None
        reasoning = decision.reasoning if decision else None
        spoken_text = decision.spoken_text if decision else "The available record is insufficient to rule under the stated simulation rules. Facilitator review is required."
        if ruling and not self._reason_is_record_specific(reasoning, db_obj.grounds, context.transcript):
            ruling = None
            reasoning = None
            spoken_text = "The proposed ruling is not sufficiently tied to the available record. The objection remains unresolved; facilitator review is required."
        elif ruling is None:
            spoken_text = "The available record is insufficient to determine this objection under the stated simulation rules. The objection remains unresolved; facilitator review is required."
            reasoning = "FACILITATOR_REQUIRED: available record does not establish enough facts for a simulation-rule determination."
        if decision and has_unresolved_source_references(decision.spoken_text, rag_sources):
            ruling = None
            reasoning = "FACILITATOR_REQUIRED: proposed source reference could not be resolved to retrieved material."
            spoken_text = "The proposed source reference could not be resolved. The objection remains unresolved; facilitator review is required."

        # 4. Atomic Database Update
        def _apply_objection_ruling(tx_db: DbSession) -> None:
            target_obj = tx_db.get(Objection, objection_id)
            if target_obj and ruling in (RULING_SUSTAINED, RULING_OVERRULED):
                target_obj.ruling = ruling
                target_obj.reasoning = reasoning
            elif target_obj:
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
            procedural_action=(decision.procedural_action if decision else None) or (f"{ruling}_objection" if ruling else "facilitator_review_required"),
            rag_sources=rag_sources,
            facilitator_required=ruling is None,
        )

    @staticmethod
    def _reason_is_record_specific(reasoning: str | None, grounds: str, transcript) -> bool:
        """Require a ruling rationale to share a concrete term with the stated record."""
        if not reasoning or len(reasoning.strip()) < 20:
            return False
        record = " ".join([grounds, *(turn.text for turn in transcript)])
        excluded = {"objection", "hearsay", "leading", "relevance", "speculation", "foundation", "argumentative", "other", "type"}
        words = {w.casefold() for w in re.findall(r"[a-zA-Z]{4,}", record)} - excluded
        reason_words = {w.casefold() for w in re.findall(r"[a-zA-Z]{4,}", reasoning)} - excluded
        return bool(words.intersection(reason_words))
