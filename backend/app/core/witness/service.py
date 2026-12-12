from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session as DbSession

from app.core.context.formatter import get_stage_name
from app.core.context.service import CourtroomContextService
from app.core.llm import get_llm_client
from app.core.llm.base import LLMClient
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMTimeoutError,
)
from app.core.trial import (
    SPEAKER_WITNESS,
    create_turn_atomically,
    get_owned_session,
)
from app.core.witness.models import (
    WitnessDecision,
    WitnessResponseOut,
)
from app.core.witness.prompts import (
    build_witness_prompt,
    parse_witness_llm_response,
)
from app.models import User


class WitnessService:
    """
    Dedicated AI Witness Service delivering realistic, bounded courtroom testimony.

    Responsibilities:
    - Answers questions strictly within the assigned witness's personal knowledge and statement.
    - Enforces context isolation: excludes other witnesses' private statements and legal analysis.
    - Stage awareness: permits testimony only during Examination-in-Chief (2) and Cross-Examination (3).
    - Admits uncertainty ("I do not know" / "I do not recall") when questions exceed personal observation.
    - Transactional persistence under speaker_type='witness' without phantom turns on failure.
    """

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        context_service: CourtroomContextService | None = None,
    ) -> None:
        self.llm_client = llm_client or get_llm_client()
        self.context_service = context_service or CourtroomContextService()

    async def respond(
        self,
        session_id: int,
        current_user: User | int,
        db: DbSession,
        witness_id: str | None = None,
        user_prompt: str | None = None,
    ) -> WitnessResponseOut:
        """
        Generates a sworn, factual witness answer from the witness box under strict
        knowledge-boundary isolation.
        """
        session = get_owned_session(session_id, current_user, db)

        if session.status != "IN_PROGRESS":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot examine witnesses in a session that is not in progress.",
            )

        # 1. Enforce stage restrictions: witnesses testify only in stages 2 and 3
        if session.current_stage not in (2, 3):
            stage_name = get_stage_name(session.current_stage)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Witness testimony is not permitted during stage {session.current_stage} "
                    f"({stage_name}). Witnesses may only testify during Examination-in-Chief "
                    f"(Stage 2) or Cross-Examination (Stage 3)."
                ),
            )

        # 2. Build verified courtroom context
        context = self.context_service.build_context(
            session_id=session.id,
            current_user=current_user,
            db=db,
            max_transcript_turns=20,
        )

        # 3. Identify and resolve target witness from case dossier
        if witness_id:
            target_witness = next(
                (w for w in context.case.witnesses if w.id == witness_id or w.name.lower() == witness_id.lower()),
                None,
            )
            if not target_witness:
                available = [w.id for w in context.case.witnesses]
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Witness '{witness_id}' not found in case '{session.case_slug}'. Available witnesses: {available}",
                )
        else:
            if not context.case.witnesses:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No witnesses defined in case dossier for '{session.case_slug}'.",
                )
            target_witness = context.case.witnesses[0]

        # 4. Build restricted prompt messages (excludes other witnesses and legal analysis)
        messages = build_witness_prompt(
            context=context,
            target_witness=target_witness,
            user_prompt=user_prompt,
            stage_index=session.current_stage,
            level_number=session.level_number,
        )

        # 5. Invoke LLM client with error boundary
        try:
            llm_resp = await self.llm_client.complete(
                messages=messages,
                temperature=0.2,
                max_tokens=500,
            )
        except LLMTimeoutError:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Witness testimony timed out. Please repeat your question.",
            )
        except (LLMAuthenticationError, LLMConfigurationError):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Witness AI service configuration error.",
            )
        except (LLMAPIError, Exception):  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Witness AI service is temporarily unavailable.",
            )

        # 6. Parse and normalize response
        try:
            parsed = parse_witness_llm_response(llm_resp.text, target_witness.id, target_witness.name)
            decision = WitnessDecision(**parsed)
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=502, detail="Witness AI returned an invalid structured decision; no turn was recorded.") from exc

        # 7. Atomic Persistence using existing Turn model
        turn = create_turn_atomically(
            db=db,
            session_id=session.id,
            speaker_type=SPEAKER_WITNESS,
            stage_index=session.current_stage,
            text=decision.spoken_text,
        )

        return WitnessResponseOut(
            turn_id=turn.id,
            session_id=session.id,
            sequence_no=turn.sequence_no,
            speaker_type=turn.speaker_type,
            stage_index=turn.stage_index,
            witness_id=decision.witness_id,
            witness_name=decision.witness_name,
            text=turn.text,
            certainty_level=decision.certainty_level,
            knowledge_source=decision.knowledge_source,
        )
