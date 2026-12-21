import logging
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session as DbSession

from app.core.client_consultation import resolve_client_representative
from app.core.context.service import CourtroomContextService
from app.core.judge.service import JudgeService
from app.core.opposing_counsel.service import OpposingCounselService
from app.core.orchestration.intents import (
    detect_procedural_intent,
    extract_requested_witness_name,
    is_direct_witness_question,
    resolve_witness_reference,
)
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
    create_turn_atomically,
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
        advanced_to_stage: int | None = None
        if requested_action == "advance":
            session.current_stage = advance_stage(session.current_stage)
            advanced_to_stage = session.current_stage
            db.commit()
            db.refresh(session)

        current_stage = session.current_stage
        stage_name = get_stage_name(current_stage)

        if advanced_to_stage in (2, 3):
            witness_context = self.context_service.build_context(session.id, current_user, db)
            student_side = next(
                (party.role.lower() for party in witness_context.case.parties if party.counsel == session.student_role),
                "claimant",
            )
            student_party_name = next(
                (party.name for party in witness_context.case.parties if party.role.casefold() == student_side.casefold()),
                None,
            )
            opposing_party_name = next(
                (party.name for party in witness_context.case.parties if party.role.casefold() != student_side.casefold()),
                None,
            )
            active_witness_id = self._resolve_witness_for_stage(
                advanced_to_stage,
                None,
                witness_context.case.witnesses,
                student_side,
                student_party_name,
                opposing_party_name,
            )
            active_witness = next(w for w in witness_context.case.witnesses if w.id == active_witness_id)
            judge_turn = self._save_judge_turn(
                session,
                db,
                self._witness_invitation_text(advanced_to_stage, active_witness.name),
                "witness_invited",
                {"witness_stage": advanced_to_stage, "witness_id": active_witness.id, "witness_name": active_witness.name},
            )
            return OrchestrationResultOut(
                session_id=session.id,
                current_stage=current_stage,
                current_stage_name=stage_name,
                active_speaker=SPEAKER_JUDGE,
                next_expected_speaker=SPEAKER_LEARNER,
                turns_generated=[judge_turn],
                objection=None,
                is_stage_complete=False,
                session_completed=False,
            )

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

        # Beginning a fresh hearing is an explicit, idempotent orchestration
        # action. The Judge's instruction is generated by the configured model
        # and persisted like every other courtroom turn. A repeated request
        # never replays the model call or creates a duplicate transcript turn.
        if requested_action == "begin":
            if current_stage != 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A courtroom hearing can only be begun at the preliminary-submissions stage.",
                )

            turns_generated: list[OrchestrationTurnOut] = []
            if latest_turn_before_ruling is None:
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
                            metadata={"procedural_action": judge_resp.procedural_action, "generation_source": judge_resp.generation_source},
                        )
                    )

            last_speaker = (
                turns_generated[-1].speaker_type
                if turns_generated
                else (latest_turn_before_ruling.speaker_type if latest_turn_before_ruling else SPEAKER_LEARNER)
            )
            next_speaker = determine_next_expected_speaker(
                stage=current_stage,
                last_speaker=last_speaker,
                has_pending_objection=False,
            )
            return OrchestrationResultOut(
                session_id=session.id,
                current_stage=current_stage,
                current_stage_name=stage_name,
                active_speaker=last_speaker if turns_generated else next_speaker,
                next_expected_speaker=next_speaker,
                turns_generated=turns_generated,
                objection=None,
                is_stage_complete=False,
                session_completed=False,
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
            late_intent = detect_procedural_intent(user_prompt)
            if last_speaker == SPEAKER_LEARNER and late_intent and late_intent.kind == "call_client_representative":
                context = self.context_service.build_context(session.id, current_user, db)
                client_party = next(
                    (party for party in context.case.parties if party.counsel == session.student_role),
                    None,
                )
                client_witness = resolve_client_representative(client_party, context.case.witnesses) if client_party else None
                if client_witness is None:
                    available = "; ".join(f"{w.name} ({w.role})" for w in context.case.witnesses) or "no witnesses are listed"
                    client_label = client_party.name if client_party else "the assigned client"
                    message = (
                        f"The Court notes the request to call a client representative for {client_label}. "
                        "The dossier does not identify an authorized human representative with relevant witness knowledge, "
                        f"and testimony has concluded. Listed witnesses are: {available}."
                    )
                    action = "client_representative_not_eligible_after_testimony"
                else:
                    message = (
                        f"The Court notes the request to call {client_witness.name}. Witness testimony has concluded "
                        "and the matter is at judicial determination. The evidence cannot be reopened through this request. "
                        "Use the recorded testimony and address its weight in any permitted submission."
                    )
                    action = "client_witness_request_too_late"
                return self._save_procedural_result(session, db, stage_name, message, action)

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
                            "generation_source": judge_resp.generation_source,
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

        procedural_intent = None
        requested_witness_name = None
        mixed_early_witness_request = False
        if last_speaker == SPEAKER_LEARNER and user_prompt:
            intent_context = self.context_service.build_context(session.id, current_user, db)
            dossier_witness_names = [w.name for w in intent_context.case.witnesses]
            procedural_intent = detect_procedural_intent(user_prompt, dossier_witness_names)
            requested_witness_name = extract_requested_witness_name(user_prompt, dossier_witness_names)
            if procedural_intent is None and current_stage in (2, 3) and is_direct_witness_question(user_prompt):
                mentioned_witness = next(
                    (witness for witness in intent_context.case.witnesses if witness.name.casefold() in user_prompt.casefold()),
                    None,
                )
                if mentioned_witness:
                    requested_witness_id = mentioned_witness.id
                    requested_witness_name = mentioned_witness.name

            if procedural_intent and procedural_intent.kind == "objection":
                return await self._process_student_objection(
                    session=session,
                    current_user=current_user,
                    db=db,
                    student_turn=last_turn,
                    user_prompt=user_prompt,
                    current_stage_name=stage_name,
                )

            if procedural_intent and procedural_intent.kind == "clarification" and not procedural_intent.has_substantive_argument:
                judge_resp = await self.judge_service.respond(
                    session_id=session.id,
                    current_user=current_user,
                    db=db,
                    user_prompt=user_prompt,
                )
                judge_turn = db.get(Turn, judge_resp.turn_id)
                return self._single_turn_result(
                    session,
                    stage_name,
                    judge_turn,
                    {"procedural_action": judge_resp.procedural_action, "generation_source": "llm"},
                )

            if procedural_intent and procedural_intent.kind == "call_client_representative":
                client_party = next(
                    (party for party in intent_context.case.parties if party.counsel == session.student_role),
                    None,
                )
                client_witness = resolve_client_representative(
                    client_party,
                    intent_context.case.witnesses,
                ) if client_party else None
                if client_witness is None:
                    available = "; ".join(
                        f"{witness.name} ({witness.role})" for witness in intent_context.case.witnesses
                    ) or "no witnesses are listed"
                    client_label = client_party.name if client_party else "the assigned client"
                    return self._save_procedural_result(
                        session,
                        db,
                        stage_name,
                        f"The Court notes the request to call a client representative for {client_label}. The dossier does not identify an authorized human representative with relevant witness knowledge, so the company itself cannot be called as a witness. Listed witnesses are: {available}. Please select an eligible listed witness.",
                        "client_representative_not_eligible",
                    )
                requested_witness_id = client_witness.id
                requested_witness_name = client_witness.name

            if procedural_intent and procedural_intent.kind in {"call_witness", "call_client_representative"}:
                matched_witness = resolve_witness_reference(requested_witness_name, intent_context.case.witnesses)
                if requested_witness_name and matched_witness is None:
                    return self._save_procedural_result(
                        session,
                        db,
                        stage_name,
                        f"The Court notes the request to call {requested_witness_name}. That person is not identified as a witness in the case dossier. Please select a listed witness or clarify the name; the Court will not call an unlisted person.",
                        "unlisted_witness_request",
                    )
                if matched_witness is not None:
                    requested_witness_id = matched_witness.id
                    requested_witness_name = matched_witness.name

                if current_stage in (0, 1):
                    if procedural_intent.has_substantive_argument:
                        mixed_early_witness_request = True
                    else:
                        next_action = (
                            "Use Advance stage to complete the opening submissions and reach Examination-in-Chief."
                            if current_stage == 0
                            else "Use Advance stage to enter Examination-in-Chief and call the listed witness."
                        )
                        witness_label = requested_witness_name or "your listed witness"
                        return self._save_procedural_result(
                            session,
                            db,
                            stage_name,
                            f"The Court notes the request to call {witness_label}. Witness examination is not permitted during {stage_name}; it begins at Examination-in-Chief after the opening submissions. {next_action}",
                            "witness_request_deferred",
                            {"witness_name": requested_witness_name, "recommended_stage": 2},
                        )
                elif current_stage in (2, 3):
                    student_party_name = next((party.name for party in intent_context.case.parties if party.counsel == session.student_role), None)
                    opposing_party_name = next((party.name for party in intent_context.case.parties if party.counsel != session.student_role), None)
                    expected_party_name = student_party_name if current_stage == 2 else opposing_party_name
                    if matched_witness and expected_party_name and expected_party_name.casefold() not in matched_witness.role.casefold():
                        required_party_label = "your party's" if current_stage == 2 else "the opposing party's"
                        return self._save_procedural_result(
                            session,
                            db,
                            stage_name,
                            f"The Court notes the request to call {matched_witness.name}. This stage permits questioning of {required_party_label} witness only. The requested witness is not eligible at this stage.",
                            "witness_request_wrong_party",
                            {"witness_name": matched_witness.name},
                        )
                    if not is_direct_witness_question(user_prompt):
                        witness_id = self._resolve_witness_for_stage(
                            current_stage,
                            requested_witness_id,
                            intent_context.case.witnesses,
                            next((party.role.lower() for party in intent_context.case.parties if party.counsel == session.student_role), "claimant"),
                            student_party_name,
                            opposing_party_name,
                        )
                        selected_witness = next(w for w in intent_context.case.witnesses if w.id == witness_id)
                        return self._save_procedural_result(
                            session,
                            db,
                            stage_name,
                            self._witness_invitation_text(current_stage, selected_witness.name),
                            "witness_invited",
                            {"witness_id": selected_witness.id, "witness_name": selected_witness.name},
                        )
                elif current_stage >= 4:
                    return self._save_procedural_result(
                        session,
                        db,
                        stage_name,
                        "The Court notes the witness request. Examination has concluded; the parties should address the evidence already on the record in closing submissions.",
                        "witness_request_too_late",
                    )

            if procedural_intent and procedural_intent.kind == "cross_examination" and current_stage != 3:
                return self._save_procedural_result(
                    session,
                    db,
                    stage_name,
                    "The Court notes the request to cross-examine. Cross-examination is available after direct examination; use Advance stage to proceed in order.",
                    "cross_examination_request_deferred",
                    {"recommended_stage": 3},
                )
            if procedural_intent and procedural_intent.kind == "present_exhibit" and not procedural_intent.has_substantive_argument:
                return self._save_procedural_result(
                    session,
                    db,
                    stage_name,
                    "To present an exhibit, select a document from the case bundle and use Tender exhibit. Presentation records the item; it does not by itself establish judicial admission.",
                    "direct_to_exhibit_control",
                )
            if procedural_intent and procedural_intent.kind == "advance_proceedings" and not procedural_intent.has_substantive_argument:
                return self._save_procedural_result(
                    session,
                    db,
                    stage_name,
                    "The Court notes the request. Use the Advance stage control to move one stage forward; the hearing will not skip a procedural stage.",
                    "advance_stage_requested",
                )
            if procedural_intent and procedural_intent.kind == "closing_submissions" and current_stage != 4:
                return self._save_procedural_result(
                    session,
                    db,
                    stage_name,
                    "Closing submissions are reserved for the closing stage. Please complete the current stage and use Advance stage to proceed in order.",
                    "closing_submissions_deferred",
                    {"recommended_stage": 4},
                )
            if procedural_intent and procedural_intent.kind == "request_judgment" and current_stage < 5:
                return self._save_procedural_result(
                    session,
                    db,
                    stage_name,
                    "The Court notes the request for judgment. A final determination follows the parties' closing submissions; continue through the remaining stages first.",
                    "judgment_request_deferred",
                    {"recommended_stage": 5},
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
                                "generation_source": opp_resp.generation_source,
                                **({"recovery_reason": opp_resp.recovery_reason} if opp_resp.recovery_reason else {}),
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
                    if mixed_early_witness_request:
                        turns_generated.append(self._save_judge_turn(
                            session,
                            db,
                            self._deferred_witness_request_text(current_stage, requested_witness_name),
                            "witness_request_deferred",
                            {"witness_name": requested_witness_name, "recommended_stage": 2},
                        ))
                    else:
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
                                        "generation_source": judge_resp.generation_source,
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
                                "generation_source": judge_resp.generation_source,
                                **({"rag_sources": judge_resp.rag_sources} if judge_resp.rag_sources else {}),
                            },
                        )
                    )

        # Stage 1: Opening Submissions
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
                                "generation_source": opp_resp.generation_source,
                                **({"recovery_reason": opp_resp.recovery_reason} if opp_resp.recovery_reason else {}),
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
                    if mixed_early_witness_request:
                        turns_generated.append(self._save_judge_turn(
                            session,
                            db,
                            self._deferred_witness_request_text(current_stage, requested_witness_name),
                            "witness_request_deferred",
                            {"witness_name": requested_witness_name, "recommended_stage": 2},
                        ))
                    else:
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
                                        "generation_source": judge_resp.generation_source,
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
                                "generation_source": judge_resp.generation_source,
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
                if requested_witness_id is None:
                    previous_judge_turn = (
                        db.query(Turn)
                        .filter(
                            Turn.session_id == session.id,
                            Turn.sequence_no < last_turn.sequence_no,
                            Turn.speaker_type == SPEAKER_JUDGE,
                        )
                        .order_by(Turn.sequence_no.desc())
                        .first()
                    )
                    if previous_judge_turn and any(
                        action in previous_judge_turn.text.casefold()
                        for action in ("invite", "call", "examine", "question")
                    ):
                        invited = next(
                            (w for w in context.case.witnesses if w.name.casefold() in previous_judge_turn.text.casefold()),
                            None,
                        )
                        if invited:
                            requested_witness_id = invited.id
                            requested_witness_name = invited.name
                named_witness = next(
                    (w for w in context.case.witnesses if requested_witness_id and w.id == requested_witness_id),
                    None,
                )
                expected_party_name = next((party.name for party in context.case.parties if party.counsel == session.student_role), None)
                if named_witness and requested_witness_name and expected_party_name and expected_party_name.casefold() not in named_witness.role.casefold():
                    return self._save_procedural_result(
                        session,
                        db,
                        stage_name,
                        f"The Court notes the request to call {named_witness.name}. Examination-in-Chief is limited to your party's listed witness; this witness is not eligible for direct examination.",
                        "witness_request_wrong_party",
                        {"witness_name": named_witness.name},
                    )
                target_wit_id = self._resolve_witness_for_stage(
                    stage=2,
                    requested_id=requested_witness_id,
                    available_witnesses=context.case.witnesses,
                    student_side=next(
                        (party.role.lower() for party in context.case.parties if party.counsel == session.student_role),
                        "claimant",
                    ),
                    student_party_name=next((party.name for party in context.case.parties if party.counsel == session.student_role), None),
                    opposing_party_name=next((party.name for party in context.case.parties if party.counsel != session.student_role), None),
                )

                if not is_direct_witness_question(user_prompt):
                    selected_witness = next((w for w in context.case.witnesses if w.id == target_wit_id), None)
                    turn = self._save_judge_turn(
                        session,
                        db,
                        self._witness_invitation_text(2, selected_witness.name if selected_witness else None),
                        "witness_invited",
                        {"witness_id": target_wit_id, **({"witness_name": selected_witness.name} if selected_witness else {})},
                    )
                    turns_generated.append(turn)

                if is_direct_witness_question(user_prompt):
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
                                    "generation_source": "llm",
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
                if requested_witness_id is None:
                    previous_judge_turn = (
                        db.query(Turn)
                        .filter(
                            Turn.session_id == session.id,
                            Turn.sequence_no < last_turn.sequence_no,
                            Turn.speaker_type == SPEAKER_JUDGE,
                        )
                        .order_by(Turn.sequence_no.desc())
                        .first()
                    )
                    if previous_judge_turn and any(
                        action in previous_judge_turn.text.casefold()
                        for action in ("invite", "call", "examine", "question")
                    ):
                        invited = next(
                            (w for w in context.case.witnesses if w.name.casefold() in previous_judge_turn.text.casefold()),
                            None,
                        )
                        if invited:
                            requested_witness_id = invited.id
                            requested_witness_name = invited.name
                named_witness = next(
                    (w for w in context.case.witnesses if requested_witness_id and w.id == requested_witness_id),
                    None,
                )
                opposing_party_name = next((party.name for party in context.case.parties if party.counsel != session.student_role), None)
                if named_witness and requested_witness_name and opposing_party_name and opposing_party_name.casefold() not in named_witness.role.casefold():
                    return self._save_procedural_result(
                        session,
                        db,
                        stage_name,
                        f"The Court notes the request to call {named_witness.name}. Cross-Examination is limited to a listed witness for the opposing party; this witness is not eligible for cross-examination.",
                        "witness_request_wrong_party",
                        {"witness_name": named_witness.name},
                    )
                target_wit_id = self._resolve_witness_for_stage(
                    stage=3,
                    requested_id=requested_witness_id,
                    available_witnesses=context.case.witnesses,
                    student_side=next(
                        (party.role.lower() for party in context.case.parties if party.counsel == session.student_role),
                        "claimant",
                    ),
                    student_party_name=next((party.name for party in context.case.parties if party.counsel == session.student_role), None),
                    opposing_party_name=next((party.name for party in context.case.parties if party.counsel != session.student_role), None),
                )

                if last_speaker == SPEAKER_LEARNER and not is_direct_witness_question(user_prompt):
                    selected_witness = next((w for w in context.case.witnesses if w.id == target_wit_id), None)
                    turn = self._save_judge_turn(
                        session,
                        db,
                        self._witness_invitation_text(3, selected_witness.name if selected_witness else None),
                        "witness_invited",
                        {"witness_id": target_wit_id, **({"witness_name": selected_witness.name} if selected_witness else {})},
                    )
                    turns_generated.append(turn)

                if is_direct_witness_question(user_prompt):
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
                                    "generation_source": "llm",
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
                                "generation_source": opp_resp.generation_source,
                                **({"recovery_reason": opp_resp.recovery_reason} if opp_resp.recovery_reason else {}),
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
                                    "generation_source": judge_resp.generation_source,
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
                                "generation_source": judge_resp.generation_source,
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

    @staticmethod
    def _witness_invitation_text(stage: int, witness_name: str | None) -> str:
        name = witness_name or "the witness listed for this stage"
        stage_name = "Examination-in-Chief" if stage == 2 else "Cross-Examination"
        next_instruction = "Student Advocate may begin a focused factual question." if stage == 2 else "Student Advocate may put a focused question to the opposing witness."
        return f"The Court calls {name} to the witness stand for {stage_name}. The witness is available for questioning. {next_instruction}"

    @staticmethod
    def _deferred_witness_request_text(stage: int, witness_name: str | None) -> str:
        name = witness_name or "the listed witness"
        if stage == 0:
            next_action = "Use Advance stage to complete the opening submissions and reach Examination-in-Chief."
        else:
            next_action = "Use Advance stage to enter Examination-in-Chief and call the listed witness."
        return (
            f"The Court notes the request to call {name}. Witness examination is not permitted during "
            f"{get_stage_name(stage)}; it begins at Examination-in-Chief after the opening submissions. {next_action}"
        )

    def _save_judge_turn(
        self,
        session: SessionModel,
        db: DbSession,
        text: str,
        procedural_action: str,
        metadata: dict[str, Any] | None = None,
    ) -> OrchestrationTurnOut:
        turn = create_turn_atomically(
            db=db,
            session_id=session.id,
            speaker_type=SPEAKER_JUDGE,
            stage_index=session.current_stage,
            text=text,
            generation_source="deterministic_recovery",
        )
        return OrchestrationTurnOut(
            id=turn.id,
            sequence_no=turn.sequence_no,
            speaker_type=turn.speaker_type,
            stage_index=turn.stage_index,
            text=turn.text,
            created_at=turn.created_at,
            metadata={
                "procedural_action": procedural_action,
                "generation_source": "deterministic_recovery",
                **(metadata or {}),
            },
        )

    def _single_turn_result(
        self,
        session: SessionModel,
        stage_name: str,
        turn: Turn | None,
        metadata: dict[str, Any] | None = None,
    ) -> OrchestrationResultOut:
        turns = []
        if turn is not None:
            turns.append(
                OrchestrationTurnOut(
                    id=turn.id,
                    sequence_no=turn.sequence_no,
                    speaker_type=turn.speaker_type,
                    stage_index=turn.stage_index,
                    text=turn.text,
                    created_at=turn.created_at,
                    metadata=metadata,
                )
            )
        active = turn.speaker_type if turn else SPEAKER_LEARNER
        return OrchestrationResultOut(
            session_id=session.id,
            current_stage=session.current_stage,
            current_stage_name=stage_name,
            active_speaker=active,
            next_expected_speaker=determine_next_expected_speaker(session.current_stage, active, False),
            turns_generated=turns,
            objection=None,
            is_stage_complete=False,
            session_completed=False,
        )

    def _save_procedural_result(
        self,
        session: SessionModel,
        db: DbSession,
        stage_name: str,
        text: str,
        procedural_action: str,
        metadata: dict[str, Any] | None = None,
    ) -> OrchestrationResultOut:
        turn = self._save_judge_turn(session, db, text, procedural_action, metadata)
        # The Judge speaks, then the student may use the existing stage control
        # or continue with the requested action when the stage permits it.
        next_speaker = SPEAKER_LEARNER if session.current_stage in (2, 3) else determine_next_expected_speaker(
            session.current_stage, SPEAKER_JUDGE, False
        )
        return OrchestrationResultOut(
            session_id=session.id,
            current_stage=session.current_stage,
            current_stage_name=stage_name,
            active_speaker=SPEAKER_JUDGE,
            next_expected_speaker=next_speaker,
            turns_generated=[turn],
            objection=None,
            is_stage_complete=False,
            session_completed=False,
        )

    async def _process_student_objection(
        self,
        session: SessionModel,
        current_user: User | int,
        db: DbSession,
        student_turn: Turn | None,
        user_prompt: str,
        current_stage_name: str,
    ) -> OrchestrationResultOut:
        if student_turn is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The objection has no saved student turn.")
        objected_turn = (
            db.query(Turn)
            .filter(
                Turn.session_id == session.id,
                Turn.sequence_no < student_turn.sequence_no,
                Turn.speaker_type.in_((SPEAKER_OPPOSING_COUNSEL, "witness")),
            )
            .order_by(Turn.sequence_no.desc())
            .first()
        )
        if objected_turn is None:
            return self._save_procedural_result(
                session,
                db,
                current_stage_name,
                "The Court notes the objection, but no earlier Counsel or witness statement is available to identify as its target. Please identify the statement and raise the objection again.",
                "objection_target_clarification",
            )
        turns: list[OrchestrationTurnOut] = []
        objection = await self._handle_counsel_objection(
            session=session,
            objected_turn=objected_turn,
            raw_objection_type=normalize_objection_type(user_prompt),
            grounds=user_prompt.strip(),
            current_user=current_user,
            db=db,
            turns_generated=turns,
        )
        return OrchestrationResultOut(
            session_id=session.id,
            current_stage=session.current_stage,
            current_stage_name=current_stage_name,
            active_speaker=SPEAKER_JUDGE,
            next_expected_speaker=determine_next_expected_speaker(session.current_stage, SPEAKER_JUDGE, False),
            turns_generated=turns,
            objection=objection,
            is_stage_complete=False,
            session_completed=False,
        )

    def _resolve_witness_for_stage(
        self,
        stage: int,
        requested_id: str | None,
        available_witnesses: list[Any],
        student_side: str = "claimant",
        student_party_name: str | None = None,
        opposing_party_name: str | None = None,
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
            if matched is None:
                matched = resolve_witness_reference(requested_id, available_witnesses)
            if not matched:
                valid_ids = [getattr(w, "id", None) for w in available_witnesses]
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Witness '{requested_id}' is not a recognized witness in this case. Available: {valid_ids}",
                )
            role = str(getattr(matched, "role", "")).casefold()
            if stage in (2, 3):
                student_side = student_side.lower().strip()
                required_side = student_side if stage == 2 else ("defendant" if student_side == "claimant" else "claimant")
                expected_party_name = student_party_name if stage == 2 else opposing_party_name
                wrong_side = (
                    ("claimant" in role or "defendant" in role) and required_side not in role
                ) or bool(expected_party_name and expected_party_name.casefold() not in role)
                if wrong_side:
                    expected_work = "your party's witness" if stage == 2 else "a witness for the opposing party"
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Witness '{getattr(matched, 'name', requested_id)}' is not {expected_work} for this stage.",
                    )
            return getattr(matched, "id", requested_id)

        # Default resolution by stage
        default_id = resolve_default_witness(stage, available_witnesses, student_side)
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
        )
