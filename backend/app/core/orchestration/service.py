import logging
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session as DbSession

from app.core.context.service import CourtroomContextService
from app.core.judge.service import JudgeService
from app.core.opposing_counsel.service import OpposingCounselService
from app.core.orchestration.models import (
    OrchestrationObjectionOut,
    OrchestrationResultOut,
    OrchestrationStepIn,
    OrchestrationTurnOut,
)
from app.core.orchestration.rules import (
    determine_next_expected_speaker,
    get_stage_name,
    is_witness_permitted,
    normalize_objection_type,
    resolve_default_witness,
)
from app.core.trial import (
    RULING_PENDING,
    SPEAKER_JUDGE,
    SPEAKER_LEARNER,
    SPEAKER_OPPOSING_COUNSEL,
    advance_stage,
    get_owned_session,
)
from app.core.witness.service import WitnessService
from app.models import Objection, Turn, User
from app.models import Session as SessionModel

logger = logging.getLogger(__name__)


class CourtroomOrchestratorService:
    """
    Coordinates AI Judge, Opposing Counsel, and Witness participants into
    a cohesive, stage-aware, deterministic courtroom simulation.
    """

    def __init__(
        self,
        judge_service: JudgeService | None = None,
        opposing_counsel_service: OpposingCounselService | None = None,
        witness_service: WitnessService | None = None,
        context_service: CourtroomContextService | None = None,
    ) -> None:
        self.judge_service = judge_service or JudgeService()
        self.opposing_counsel_service = opposing_counsel_service or OpposingCounselService()
        self.witness_service = witness_service or WitnessService()
        self.context_service = context_service or CourtroomContextService()

    async def orchestrate_step(
        self,
        session_id: int,
        current_user: User | int,
        db: DbSession,
        payload: OrchestrationStepIn | None = None,
    ) -> OrchestrationResultOut:
        """
        Executes a bounded orchestration step:
        1. Validates ownership, session state, and JWT bindings.
        2. Evaluates any pending objections (by Presiding Judge).
        3. Identifies the permitted speaking sequence based on active courtroom stage.
        4. Invokes the appropriate participant service(s) deterministically.
        5. Handles Opposing Counsel objections with Judge rulings.
        6. Updates session state and returns newly generated turns.
        """
        user_prompt = payload.user_prompt if payload else None
        requested_action = payload.requested_action if payload else None
        requested_witness_id = payload.witness_id if payload else None

        # 1. Authoritative session validation
        session = get_owned_session(session_id, current_user, db)

        if session.status != "IN_PROGRESS":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot orchestrate courtroom proceedings for session with status '{session.status}'.",
            )

        # 2. Handle optional stage advance directive
        if requested_action == "advance":
            session.current_stage = advance_stage(session.current_stage)
            db.commit()
            db.refresh(session)

        current_stage = session.current_stage
        stage_name = get_stage_name(current_stage)

        if requested_witness_id and not is_witness_permitted(current_stage):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Witness examination is not permitted during Stage {current_stage} ({stage_name}).",
            )

        # 3. Retrieve transcript context and pending objections
        latest_turn_before_ruling = (
            db.query(Turn)
            .filter(Turn.session_id == session.id)
            .order_by(Turn.sequence_no.desc())
            .first()
        )

        pending_obj = (
            db.query(Objection)
            .filter(Objection.session_id == session.id, Objection.ruling == RULING_PENDING)
            .order_by(Objection.created_at.asc())
            .first()
        )

        turns_generated: list[OrchestrationTurnOut] = []
        handled_objection: OrchestrationObjectionOut | None = None

        # =========================================================================
        # CASE A: Pending objection requires judicial ruling first
        # =========================================================================
        has_unanswered_student_turn = False
        if pending_obj:
            ruling_out = await self.judge_service.evaluate_objection(
                session_id=session.id,
                objection_id=pending_obj.id,
                current_user=current_user,
                db=db,
            )
            db.refresh(pending_obj)

            # Retrieve the created judge turn
            judge_turn = db.get(Turn, ruling_out.judge_turn_id)
            if judge_turn:
                turns_generated.append(
                    OrchestrationTurnOut(
                        id=judge_turn.id,
                        sequence_no=judge_turn.sequence_no,
                        speaker_type=judge_turn.speaker_type,
                        stage_index=judge_turn.stage_index,
                        text=judge_turn.text,
                        created_at=judge_turn.created_at,
                        metadata={
                            "objection_id": pending_obj.id,
                            "ruling": ruling_out.ruling,
                            "reasoning": ruling_out.reasoning,
                            "procedural_action": ruling_out.procedural_action,
                        },
                    )
                )

            handled_objection = OrchestrationObjectionOut(
                id=pending_obj.id,
                turn_id=pending_obj.turn_id,
                objection_type=pending_obj.objection_type,
                grounds=pending_obj.grounds,
                ruling=pending_obj.ruling,
                reasoning=pending_obj.reasoning,
                created_at=pending_obj.created_at,
                facilitator_required=ruling_out.facilitator_required,
            )

            # If the student submitted a new turn AFTER the objected turn, continue to Case B
            # so the student's new submission is not dropped!
            has_unanswered_student_turn = (
                latest_turn_before_ruling is not None
                and latest_turn_before_ruling.speaker_type == SPEAKER_LEARNER
                and pending_obj.turn_id != latest_turn_before_ruling.id
            )

            if not has_unanswered_student_turn:
                next_speaker = determine_next_expected_speaker(
                    stage=current_stage,
                    last_speaker=SPEAKER_JUDGE,
                    has_pending_objection=False,
                )

                return OrchestrationResultOut(
                    session_id=session.id,
                    current_stage=current_stage,
                    current_stage_name=stage_name,
                    active_speaker=SPEAKER_JUDGE,
                    next_expected_speaker=next_speaker,
                    turns_generated=turns_generated,
                    objection=handled_objection,
                    is_stage_complete=False,
                    session_completed=False,
                )

        # =========================================================================
        # CASE B: Standard Stage-Aware Orchestration
        # =========================================================================
        if has_unanswered_student_turn and latest_turn_before_ruling is not None:
            last_turn = latest_turn_before_ruling
        else:
            last_turn = (
                db.query(Turn)
                .filter(Turn.session_id == session.id)
                .order_by(Turn.sequence_no.desc())
                .first()
            )
        last_speaker = last_turn.speaker_type if last_turn else None

        # Safe backend fallback: use the latest learner turn's text if user_prompt was omitted
        if user_prompt is None and last_turn is not None and last_turn.speaker_type == SPEAKER_LEARNER:
            user_prompt = last_turn.text

        # Stage 5: Judicial Determination (Sole speaker is Judge)
        if current_stage == 5:
            judge_resp = await self.judge_service.respond(
                session_id=session.id,
                current_user=current_user,
                db=db,
                user_prompt=user_prompt,
            )
            judge_turn = db.get(Turn, judge_resp.turn_id)
            if judge_turn:
                turns_generated.append(
                    OrchestrationTurnOut(
                        id=judge_turn.id,
                        sequence_no=judge_turn.sequence_no,
                        speaker_type=judge_turn.speaker_type,
                        stage_index=judge_turn.stage_index,
                        text=judge_turn.text,
                        created_at=judge_turn.created_at,
                        metadata={
                            "procedural_action": judge_resp.procedural_action,
                            "final_determination": True,
                            **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                        },
                    )
                )

            # Close and mark session completed
            session.status = "COMPLETED"
            db.commit()
            db.refresh(session)

            return OrchestrationResultOut(
                session_id=session.id,
                current_stage=5,
                current_stage_name=stage_name,
                active_speaker=SPEAKER_JUDGE,
                next_expected_speaker="none",
                turns_generated=turns_generated,
                objection=None,
                is_stage_complete=True,
                session_completed=True,
            )

        # Stage 0: Preliminary Submissions
        if current_stage == 0:
            if last_speaker == SPEAKER_LEARNER:
                # 1. Opposing Counsel responds
                opp_resp = await self.opposing_counsel_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    user_prompt=user_prompt,
                )
                opp_turn = db.get(Turn, opp_resp.turn_id)
                if opp_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=opp_turn.id,
                            sequence_no=opp_turn.sequence_no,
                            speaker_type=opp_turn.speaker_type,
                            stage_index=opp_turn.stage_index,
                            text=opp_turn.text,
                            created_at=opp_turn.created_at,
                            metadata={
                                "advocate_strategy": opp_resp.advocate_strategy,
                                **({"rag_sources": opp_resp.rag_sources} if opp_resp.rag_sources else {}),
                            },
                        )
                    )

                # Check for formal objection raised by Opposing Counsel
                if getattr(opp_resp, "objection_raised", None):
                    handled_objection = await self._handle_counsel_objection(
                        session=session,
                        objected_turn=last_turn,
                        raw_objection_type=opp_resp.objection_raised,
                        grounds="Evidentiary objection raised during preliminary submissions.",
                        current_user=current_user,
                        db=db,
                        turns_generated=turns_generated,
                    )
                else:
                    # 2. Judge gives bench directions
                    judge_resp = await self.judge_service.respond(
                        session_id=session.id,
                        current_user=current_user,
                        db=db,
                    )
                    judge_turn = db.get(Turn, judge_resp.turn_id)
                    if judge_turn:
                        turns_generated.append(
                            OrchestrationTurnOut(
                                id=judge_turn.id,
                                sequence_no=judge_turn.sequence_no,
                                speaker_type=judge_turn.speaker_type,
                                stage_index=judge_turn.stage_index,
                                text=judge_turn.text,
                                created_at=judge_turn.created_at,
                                metadata={
                                    "procedural_action": judge_resp.procedural_action,
                                    **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                                },
                            )
                        )
            elif last_speaker == SPEAKER_OPPOSING_COUNSEL:
                # Judge responds
                judge_resp = await self.judge_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    user_prompt=user_prompt,
                )
                judge_turn = db.get(Turn, judge_resp.turn_id)
                if judge_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=judge_turn.id,
                            sequence_no=judge_turn.sequence_no,
                            speaker_type=judge_turn.speaker_type,
                            stage_index=judge_turn.stage_index,
                            text=judge_turn.text,
                            created_at=judge_turn.created_at,
                            metadata={
                                "procedural_action": judge_resp.procedural_action,
                                **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                            },
                        )
                    )

        # Stage 1: Claimant Opening Submissions
        elif current_stage == 1:
            if last_speaker == SPEAKER_LEARNER:
                # 1. Opposing Counsel responds to opening
                opp_resp = await self.opposing_counsel_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    user_prompt=user_prompt,
                )
                opp_turn = db.get(Turn, opp_resp.turn_id)
                if opp_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=opp_turn.id,
                            sequence_no=opp_turn.sequence_no,
                            speaker_type=opp_turn.speaker_type,
                            stage_index=opp_turn.stage_index,
                            text=opp_turn.text,
                            created_at=opp_turn.created_at,
                            metadata={
                                "advocate_strategy": opp_resp.advocate_strategy,
                                **({"rag_sources": opp_resp.rag_sources} if opp_resp.rag_sources else {}),
                            },
                        )
                    )

                if getattr(opp_resp, "objection_raised", None):
                    handled_objection = await self._handle_counsel_objection(
                        session=session,
                        objected_turn=last_turn,
                        raw_objection_type=opp_resp.objection_raised,
                        grounds="Evidentiary objection raised during opening submissions.",
                        current_user=current_user,
                        db=db,
                        turns_generated=turns_generated,
                    )
                else:
                    # 2. Judge directions
                    judge_resp = await self.judge_service.respond(
                        session_id=session.id,
                        current_user=current_user,
                        db=db,
                    )
                    judge_turn = db.get(Turn, judge_resp.turn_id)
                    if judge_turn:
                        turns_generated.append(
                            OrchestrationTurnOut(
                                id=judge_turn.id,
                                sequence_no=judge_turn.sequence_no,
                                speaker_type=judge_turn.speaker_type,
                                stage_index=judge_turn.stage_index,
                                text=judge_turn.text,
                                created_at=judge_turn.created_at,
                                metadata={
                                    "procedural_action": judge_resp.procedural_action,
                                    **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                                },
                            )
                        )
            elif last_speaker == SPEAKER_OPPOSING_COUNSEL:
                judge_resp = await self.judge_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    user_prompt=user_prompt,
                )
                judge_turn = db.get(Turn, judge_resp.turn_id)
                if judge_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=judge_turn.id,
                            sequence_no=judge_turn.sequence_no,
                            speaker_type=judge_turn.speaker_type,
                            stage_index=judge_turn.stage_index,
                            text=judge_turn.text,
                            created_at=judge_turn.created_at,
                            metadata={
                                "procedural_action": judge_resp.procedural_action,
                                **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                            },
                        )
                    )

        # Stage 2: Examination-in-Chief (Direct Examination of Claimant Witness)
        elif current_stage == 2:
            if not is_witness_permitted(current_stage):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Witness testimony is not permitted in this stage.",
                )

            if last_speaker == SPEAKER_LEARNER or (last_speaker is None and bool(user_prompt and user_prompt.strip())):
                # Resolve target witness
                context = self.context_service.build_context(session.id, current_user, db)
                target_wit_id = self._resolve_witness_for_stage(
                    stage=2,
                    requested_id=requested_witness_id,
                    available_witnesses=context.case.witnesses,
                )

                # 1. Witness testifies from the stand
                wit_resp = await self.witness_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    witness_id=target_wit_id,
                    user_prompt=user_prompt,
                )
                wit_turn = db.get(Turn, wit_resp.turn_id)
                if wit_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=wit_turn.id,
                            sequence_no=wit_turn.sequence_no,
                            speaker_type=wit_turn.speaker_type,
                            stage_index=wit_turn.stage_index,
                            text=wit_turn.text,
                            created_at=wit_turn.created_at,
                            metadata={
                                "witness_id": wit_resp.witness_id,
                                "witness_name": wit_resp.witness_name,
                                "certainty_level": wit_resp.certainty_level,
                                "knowledge_source": wit_resp.knowledge_source,
                            },
                        )
                    )

        # Stage 3: Cross-Examination (Cross of Defense Witness)
        elif current_stage == 3:
            if not is_witness_permitted(current_stage):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Witness testimony is not permitted in this stage.",
                )

            if last_speaker in (SPEAKER_LEARNER, SPEAKER_OPPOSING_COUNSEL) or (
                last_speaker is None and bool(user_prompt and user_prompt.strip())
            ):
                context = self.context_service.build_context(session.id, current_user, db)
                target_wit_id = self._resolve_witness_for_stage(
                    stage=3,
                    requested_id=requested_witness_id,
                    available_witnesses=context.case.witnesses,
                )

                wit_resp = await self.witness_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    witness_id=target_wit_id,
                    user_prompt=user_prompt,
                )
                wit_turn = db.get(Turn, wit_resp.turn_id)
                if wit_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=wit_turn.id,
                            sequence_no=wit_turn.sequence_no,
                            speaker_type=wit_turn.speaker_type,
                            stage_index=wit_turn.stage_index,
                            text=wit_turn.text,
                            created_at=wit_turn.created_at,
                            metadata={
                                "witness_id": wit_resp.witness_id,
                                "witness_name": wit_resp.witness_name,
                                "certainty_level": wit_resp.certainty_level,
                                "knowledge_source": wit_resp.knowledge_source,
                            },
                        )
                    )

        # Stage 4: Closing Submissions
        elif current_stage == 4:
            if last_speaker == SPEAKER_LEARNER:
                # 1. Opposing Counsel delivers defense closing
                opp_resp = await self.opposing_counsel_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    user_prompt=user_prompt,
                )
                opp_turn = db.get(Turn, opp_resp.turn_id)
                if opp_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=opp_turn.id,
                            sequence_no=opp_turn.sequence_no,
                            speaker_type=opp_turn.speaker_type,
                            stage_index=opp_turn.stage_index,
                            text=opp_turn.text,
                            created_at=opp_turn.created_at,
                            metadata={
                                "advocate_strategy": opp_resp.advocate_strategy,
                                **({"rag_sources": opp_resp.rag_sources} if opp_resp.rag_sources else {}),
                            },
                        )
                    )

                if getattr(opp_resp, "objection_raised", None):
                    handled_objection = await self._handle_counsel_objection(
                        session=session,
                        objected_turn=last_turn,
                        raw_objection_type=opp_resp.objection_raised,
                        grounds="Evidentiary objection raised during closing submissions.",
                        current_user=current_user,
                        db=db,
                        turns_generated=turns_generated,
                    )
                else:
                    # 2. Judge orders conclusion of submissions
                    judge_resp = await self.judge_service.respond(
                        session_id=session.id,
                        current_user=current_user,
                        db=db,
                    )
                    judge_turn = db.get(Turn, judge_resp.turn_id)
                    if judge_turn:
                        turns_generated.append(
                            OrchestrationTurnOut(
                                id=judge_turn.id,
                                sequence_no=judge_turn.sequence_no,
                                speaker_type=judge_turn.speaker_type,
                                stage_index=judge_turn.stage_index,
                                text=judge_turn.text,
                                created_at=judge_turn.created_at,
                                metadata={
                                    "procedural_action": judge_resp.procedural_action,
                                    **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                                },
                            )
                        )
            elif last_speaker == SPEAKER_OPPOSING_COUNSEL:
                judge_resp = await self.judge_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    user_prompt=user_prompt,
                )
                judge_turn = db.get(Turn, judge_resp.turn_id)
                if judge_turn:
                    turns_generated.append(
                        OrchestrationTurnOut(
                            id=judge_turn.id,
                            sequence_no=judge_turn.sequence_no,
                            speaker_type=judge_turn.speaker_type,
                            stage_index=judge_turn.stage_index,
                            text=judge_turn.text,
                            created_at=judge_turn.created_at,
                            metadata={
                                "procedural_action": judge_resp.procedural_action,
                                **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                            },
                        )
                    )

        # 4. Final speaker resolution
        active_speaker = (
            turns_generated[-1].speaker_type if turns_generated else (last_speaker or SPEAKER_LEARNER)
        )
        next_speaker = determine_next_expected_speaker(
            stage=current_stage,
            last_speaker=active_speaker,
            has_pending_objection=False,
        )

        return OrchestrationResultOut(
            session_id=session.id,
            current_stage=current_stage,
            current_stage_name=stage_name,
            active_speaker=active_speaker,
            next_expected_speaker=next_speaker,
            turns_generated=turns_generated,
            objection=handled_objection,
            is_stage_complete=False,
            session_completed=(session.status == "COMPLETED"),
        )

    def _resolve_witness_for_stage(
        self,
        stage: int,
        requested_id: str | None,
        available_witnesses: list[Any],
    ) -> str:
        """
        Validates and resolves the appropriate witness ID from the active case dossier.
        """
        if not available_witnesses:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No witnesses defined in the case dossier for this session.",
            )

        if requested_id:
            # Validate that requested_id belongs to this case
            matched = next(
                (w for w in available_witnesses if getattr(w, "id", None) == requested_id or getattr(w, "name", "").lower() == requested_id.lower()),
                None,
            )
            if not matched:
                valid_ids = [getattr(w, "id", None) for w in available_witnesses]
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Witness '{requested_id}' is not a recognized witness in this case. Available: {valid_ids}",
                )
            return getattr(matched, "id", requested_id)

        # Default resolution by stage
        default_id = resolve_default_witness(stage, available_witnesses)
        if not default_id:
            first_w = available_witnesses[0]
            default_id = getattr(first_w, "id", "wit-1")

        return default_id

    async def _handle_counsel_objection(
        self,
        session: SessionModel,
        objected_turn: Turn | None,
        raw_objection_type: str,
        grounds: str,
        current_user: User | int,
        db: DbSession,
        turns_generated: list[OrchestrationTurnOut],
    ) -> OrchestrationObjectionOut:
        """
        Creates a formal Objection record from Opposing Counsel's objection,
        invokes the Presiding Judge to evaluate it, and appends the Judge's ruling turn.
        """
        norm_type = normalize_objection_type(raw_objection_type)
        target_turn_id = objected_turn.id if objected_turn else (
            db.query(Turn)
            .filter(Turn.session_id == session.id)
            .order_by(Turn.sequence_no.desc())
            .first()
        ).id

        # 1. Create formal Objection record with ruling=pending
        objection = Objection(
            session_id=session.id,
            turn_id=target_turn_id,
            objection_type=norm_type,
            grounds=f"{grounds} (Type: {norm_type})",
            ruling=RULING_PENDING,
            reasoning=None,
        )
        db.add(objection)
        db.commit()
        db.refresh(objection)

        # 2. Judge immediately evaluates the objection
        ruling_out = await self.judge_service.evaluate_objection(
            session_id=session.id,
            objection_id=objection.id,
            current_user=current_user,
            db=db,
        )
        db.refresh(objection)

        # 3. Append the judge's ruling turn
        judge_turn = db.get(Turn, ruling_out.judge_turn_id)
        if judge_turn:
            turns_generated.append(
                OrchestrationTurnOut(
                    id=judge_turn.id,
                    sequence_no=judge_turn.sequence_no,
                    speaker_type=judge_turn.speaker_type,
                    stage_index=judge_turn.stage_index,
                    text=judge_turn.text,
                    created_at=judge_turn.created_at,
                    metadata={
                        "objection_id": objection.id,
                        "ruling": objection.ruling,
                        "reasoning": objection.reasoning,
                        "procedural_action": ruling_out.procedural_action,
                    },
                )
            )

        return OrchestrationObjectionOut(
            id=objection.id,
            turn_id=objection.turn_id,
            objection_type=objection.objection_type,
            grounds=objection.grounds,
            ruling=objection.ruling,
            reasoning=objection.reasoning,
            created_at=objection.created_at,
            facilitator_required=ruling_out.facilitator_required,
        )
