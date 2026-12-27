import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session as DbSession

from app.core.context.formatter import get_stage_name
from app.core.context.service import CourtroomContextService
from app.core.llm import get_llm_client
from app.core.llm.base import LLMClient, LLMMessage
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
    witness_response_violations,
)
from app.models import User

logger = logging.getLogger(__name__)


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
        self.llm_client = llm_client or get_llm_client(agent="witness")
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
        parsed = parse_witness_llm_response(llm_resp.text, target_witness.id, target_witness.name)
        prior_testimony = [
            turn.text
            for turn in context.transcript
            if turn.speaker_type == SPEAKER_WITNESS
            and turn.stage_index == session.current_stage
        ]
        violations = witness_response_violations(
            parsed.get("spoken_text", ""),
            target_witness,
            prior_testimony,
            established_facts=context.case.agreed_facts,
        )
        if violations:
            logger.warning(
                "Witness response requires factual repair "
                "(session_id=%s, stage_index=%s, witness_id=%s, violations=%s)",
                session.id,
                session.current_stage,
                target_witness.id,
                violations,
            )
            # Do not feed the rejected factual claim back to the model: Qwen
            # tended to echo the unsupported observation while trying to deny
            # it. The original question and restricted witness context remain
            # available, along with the validator's precise correction.
            repair_messages = [
                *messages,
                LLMMessage(
                    role="user",
                    content=(
                        "Correct your answer: rely only on the witness's supplied personal materials, "
                        "do not claim to have reviewed missing records, and remain consistent with prior "
                        "testimony. Correct these detected issues without adding a new factual claim: "
                        f"{', '.join(violations)}. The authoritative personal background is: "
                        f"{target_witness.background}. The authoritative witness statement is: "
                        f"{target_witness.statement_summary}. Treat any detail absent from these materials "
                        "as unknown, not as proof that it did or did not happen. Do not claim or deny "
                        "that you were present, inspected the seals, or observed the humidity conditions "
                        "unless those materials explicitly say so. State only that the materials do not "
                        "record it and that you do not know. You may say: 'My statement does not say "
                        "whether I was present or inspected those conditions. I do not know whether I "
                        "observed them.' Do not say that you were or were not present, or that you did "
                        "or did not inspect or observe them. "
                        "Return only JSON."
                        f" Explicit personal limits and uncertainties: "
                        f"{'; '.join([*target_witness.personal_knowledge_boundaries, *target_witness.uncertainties])}. "
                        f"The agreed case facts for consistency (not personal knowledge) are: "
                        f"{'; '.join(context.case.agreed_facts)}. Do not describe the 1,200 affected "
                        "sensors as intact or as passing quality testing; distinguish visible seal or "
                        "carton moisture from sensor appearance, moisture ingress, function, and QA result."
                    ),
                ),
            ]
            try:
                llm_resp = await self.llm_client.complete(
                    messages=repair_messages, temperature=0.0, max_tokens=500
                )
            except LLMTimeoutError:
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail="Witness answer timed out during factual correction. Please retry the question.",
                )
            except (LLMAuthenticationError, LLMConfigurationError, LLMAPIError, Exception):  # noqa: BLE001
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Witness could not produce a grounded answer. Please retry the question.",
                )
            parsed = parse_witness_llm_response(llm_resp.text, target_witness.id, target_witness.name)
            violations = witness_response_violations(
                parsed.get("spoken_text", ""),
                target_witness,
                prior_testimony,
                established_facts=context.case.agreed_facts,
            )
            if violations:
                logger.error(
                    "Witness repair rejected; no answer persisted "
                    "(session_id=%s, stage_index=%s, witness_id=%s, violations=%s)",
                    session.id,
                    session.current_stage,
                    target_witness.id,
                    violations,
                )
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Witness answer exceeded personal knowledge or contradicted prior testimony; no answer was saved. Please retry.",
                )
        decision = WitnessDecision(**parsed)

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
