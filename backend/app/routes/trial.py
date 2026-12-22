import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.core.context import CourtroomContext, CourtroomContextService
from app.core.judge import (
    JudgeObjectionRulingOut,
    JudgeRespondIn,
    JudgeResponseOut,
    JudgeService,
)
from app.core.opposing_counsel import (
    OpposingCounselRespondIn,
    OpposingCounselResponseOut,
    OpposingCounselService,
)
from app.core.orchestration import (
    CourtroomOrchestratorService,
    OrchestrationResultOut,
    OrchestrationStepIn,
)
from app.core.orchestration.intents import detect_procedural_intent
from app.core.rate_limit import check_expensive_rate_limit
from app.core.resource_guard import ai_slot
from app.core.trial import (
    RULING_PENDING,
    SPEAKER_LEARNER,
    VALID_OBJECTION_TYPES,
    advance_stage,
    create_turn_atomically,
)
from app.core.trial import (
    get_owned_session as _get_owned_session,
)
from app.core.witness import (
    WitnessRespondIn,
    WitnessResponseOut,
    WitnessService,
)
from app.db import get_db
from app.deps import (
    get_context_service,
    get_current_user,
    get_judge_service,
    get_opposing_counsel_service,
    get_orchestrator_service,
    get_witness_service,
)
from app.models import Case, Objection, PresentedEvidence, Turn, User

router = APIRouter(prefix="/api/v1/sessions", tags=["trial"])


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class TurnCreateIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000, description="Dialogue utterance from learner")


class TurnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    sequence_no: int
    speaker_type: str
    stage_index: int
    text: str
    created_at: datetime
    generation_source: str = "legacy"


class ObjectionCreateIn(BaseModel):
    turn_id: int | None = None
    objection_type: str = Field(..., min_length=1, max_length=50)
    grounds: str = Field(..., min_length=1, max_length=2000, description="Grounds justifying the objection")


class ObjectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    turn_id: int
    objection_type: str
    grounds: str
    ruling: str
    reasoning: str | None = None
    created_at: datetime


class StageAdvanceOut(BaseModel):
    current_stage: int
    stage: int


class EvidencePresentIn(BaseModel):
    evidence_id: str = Field(..., min_length=1, max_length=100, description="Document ID from the active case dossier")


class PresentedEvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    evidence_id: str
    title: str
    presented_at: datetime


# ---------------------------------------------------------------------------
# Trial Proceeding Routes
# ---------------------------------------------------------------------------

@router.post("/{id}/turns", response_model=TurnOut, status_code=status.HTTP_201_CREATED)
def add_turn(
    id: int,
    data: TurnCreateIn,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Records a learner dialogue turn at the session's current stage.
    Only permitted while the session is IN_PROGRESS.
    """
    session = _get_owned_session(id, current_user, db)
    check_expensive_rate_limit(current_user.id, "courtroom_write", limit=120)

    if session.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot add turns to a session that is not in progress.",
        )

    cleaned_text = data.text.strip()
    final_stage_client_request = (
        session.current_stage == 5
        and (intent := detect_procedural_intent(cleaned_text)) is not None
        and intent.kind == "call_client_representative"
    )
    if session.current_stage >= 5 and not final_stage_client_request:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student submissions are not permitted during Stage 5 (Judicial Determination).",
        )

    if not cleaned_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Turn text cannot be empty or whitespace-only.",
        )

    turn = create_turn_atomically(
        db=db,
        session_id=session.id,
        speaker_type=SPEAKER_LEARNER,
        stage_index=session.current_stage,
        text=data.text,
    )

    # =========================================================================
    # AI INTEGRATION POINT (Phase 6 / Future):
    # Here is where the AI judge, opposing counsel, or witness response
    # pipeline will plug in. It will consume the updated transcript history,
    # generate appropriate counter-turns or rulings, and persist them.
    # =========================================================================

    return turn


@router.get("/{id}/turns", response_model=list[TurnOut])
def get_transcript(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Returns the ordered courtroom trial transcript turns for the session.
    """
    session = _get_owned_session(id, current_user, db)

    turns = (
        db.query(Turn)
        .filter(Turn.session_id == session.id)
        .order_by(Turn.sequence_no.asc())
        .all()
    )
    return turns


@router.post("/{id}/objections", response_model=ObjectionOut, status_code=status.HTTP_201_CREATED)
def raise_objection(
    id: int,
    data: ObjectionCreateIn,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Raises a formal evidentiary objection against a specific turn in this session.
    The objection ruling is created strictly as 'pending' with no automatic AI ruling.
    """
    session = _get_owned_session(id, current_user, db)
    check_expensive_rate_limit(current_user.id, "courtroom_write", limit=120)
    if session.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot raise objections on a session that is not in progress.",
        )

    cleaned_grounds = data.grounds.strip()
    if not cleaned_grounds:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Objection grounds cannot be empty or whitespace-only.",
        )

    # The objected turn must exist and belong to this session
    if data.turn_id is not None:
        turn = db.get(Turn, data.turn_id)
        if not turn or turn.session_id != session.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Turn id {data.turn_id} does not belong to session {session.id}.",
            )
    else:
        turn = (
            db.query(Turn)
            .filter(Turn.session_id == session.id)
            .order_by(Turn.sequence_no.desc())
            .first()
        )
        if not turn:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot raise objection: no turns exist in this session to object to.",
            )

    # Validate objection type against recognized legal evidentiary categories
    norm_type = data.objection_type.lower().strip()
    if norm_type not in VALID_OBJECTION_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid objection_type '{data.objection_type}'. Valid options: {sorted(VALID_OBJECTION_TYPES)}",
        )

    # Session-level pending objection prevention: at most one unresolved pending objection per session
    existing_pending = (
        db.query(Objection)
        .filter(
            Objection.session_id == session.id,
            Objection.ruling == RULING_PENDING,
        )
        .first()
    )
    if existing_pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An objection is already pending judicial evaluation in this session.",
        )

    objection = Objection(
        session_id=session.id,
        turn_id=turn.id,
        objection_type=norm_type,
        grounds=cleaned_grounds,
        ruling=RULING_PENDING,
        reasoning=None,
    )
    try:
        db.add(objection)
        db.commit()
        db.refresh(objection)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An objection is already pending judicial evaluation in this session.",
        )

    # =========================================================================
    # AI INTEGRATION POINT (Phase 6 / Future):
    # Here is where the AI presiding judge will later evaluate the objection,
    # review the case facts and legal grounds, and render a ruling ('sustained'
    # or 'overruled') with legal reasoning.
    # =========================================================================

    return objection


@router.get("/{id}/objections", response_model=list[ObjectionOut])
def list_objections(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Returns all recorded objections for the session in chronological order.
    """
    session = _get_owned_session(id, current_user, db)
    return (
        db.query(Objection)
        .filter(Objection.session_id == session.id)
        .order_by(Objection.created_at.asc(), Objection.id.asc())
        .all()
    )


@router.post("/{id}/evidence", response_model=PresentedEvidenceOut, status_code=status.HTTP_201_CREATED)
def present_evidence(
    id: int,
    data: EvidencePresentIn,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Records presentation of a case document/exhibit during an IN_PROGRESS trial session.
    Validates that the evidence belongs to the session's case and prevents duplicates.
    """
    session = _get_owned_session(id, current_user, db)
    check_expensive_rate_limit(current_user.id, "courtroom_write", limit=120)

    if session.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot present evidence on a session that is not in progress.",
        )

    evidence_id = data.evidence_id.strip()
    if not evidence_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="evidence_id cannot be empty.",
        )

    case = (
        db.query(Case)
        .filter(
            (Case.slug == session.case_slug)
            | (Case.slug == session.case_slug.replace("-", "_"))
            | (Case.slug == session.case_slug.replace("_", "-"))
        )
        .first()
    )
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case dossier not found for this session.",
        )

    try:
        case_data = json.loads(case.case_json)
    except (json.JSONDecodeError, TypeError):
        case_data = {}

    documents = case_data.get("documents", []) if isinstance(case_data, dict) else []
    matched_doc = next(
        (doc for doc in documents if isinstance(doc, dict) and doc.get("id") == evidence_id),
        None,
    )
    if not matched_doc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Evidence '{evidence_id}' does not belong to case '{session.case_slug}'.",
        )

    existing = (
        db.query(PresentedEvidence)
        .filter(
            PresentedEvidence.session_id == session.id,
            PresentedEvidence.evidence_id == evidence_id,
        )
        .first()
    )
    if existing:
        # Retrying after a lost response is safe: return the original durable row.
        response.status_code = status.HTTP_200_OK
        return existing

    record = PresentedEvidence(
        session_id=session.id,
        evidence_id=evidence_id,
        title=matched_doc.get("title", evidence_id),
    )
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(PresentedEvidence)
            .filter(
                PresentedEvidence.session_id == session.id,
                PresentedEvidence.evidence_id == evidence_id,
            )
            .first()
        )
        if existing:
            response.status_code = status.HTTP_200_OK
            return existing
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Evidence could not be presented; please retry.")
    return record


@router.get("/{id}/evidence", response_model=list[PresentedEvidenceOut])
def list_presented_evidence(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Returns all evidence items presented in the session in chronological order.
    """
    session = _get_owned_session(id, current_user, db)
    return (
        db.query(PresentedEvidence)
        .filter(PresentedEvidence.session_id == session.id)
        .order_by(PresentedEvidence.presented_at.asc(), PresentedEvidence.id.asc())
        .all()
    )


@router.post("/{id}/advance", response_model=StageAdvanceOut)
def advance_session_stage(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Advances the trial session to the next stage (0 to 5). Cannot exceed 5.
    Returns the new current_stage. Rejects advancing completed sessions with 409 Conflict.
    """
    session = _get_owned_session(id, current_user, db)
    check_expensive_rate_limit(current_user.id, "courtroom_write", limit=120)

    if session.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot advance stage on a completed or inactive session.",
        )

    session.current_stage = advance_stage(session.current_stage)
    db.commit()
    db.refresh(session)

    return {
        "current_stage": session.current_stage,
        "stage": session.current_stage,
    }


@router.get("/{id}/context", response_model=CourtroomContext)
def get_courtroom_context(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    context_service: CourtroomContextService = Depends(get_context_service),
):
    """
    Returns the assembled CourtroomContext for the session,
    incorporating case facts, session state, chronological transcript,
    evidence status, and objections.
    """
    return context_service.build_context(id, current_user, db)


@router.post("/{id}/judge/respond", response_model=JudgeResponseOut, dependencies=[Depends(ai_slot)])
async def judge_respond(
    id: int,
    data: JudgeRespondIn | None = None,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    judge_service: JudgeService = Depends(get_judge_service),
):
    """
    Triggers an authoritative, stage-appropriate AI Judge response to the active
    session proceedings, recent student submission, or clarification request.
    """
    check_expensive_rate_limit(current_user.id, "ai_turn", limit=30)
    user_prompt = data.user_prompt if data else None
    return await judge_service.respond(
        session_id=id,
        current_user=current_user,
        db=db,
        user_prompt=user_prompt,
    )


@router.post("/{id}/objections/{objection_id}/evaluate", response_model=JudgeObjectionRulingOut, dependencies=[Depends(ai_slot)])
async def evaluate_objection(
    id: int,
    objection_id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    judge_service: JudgeService = Depends(get_judge_service),
):
    """
    Evaluates a pending formal objection using the AI Judge persona,
    recording the judicial ruling ('sustained' or 'overruled') and reasoning,
    and persisting the Judge's spoken bench ruling to the transcript.
    """
    check_expensive_rate_limit(current_user.id, "ai_turn", limit=30)
    return await judge_service.evaluate_objection(
        session_id=id,
        objection_id=objection_id,
        current_user=current_user,
        db=db,
    )


@router.post("/{id}/opposing-counsel/respond", response_model=OpposingCounselResponseOut, dependencies=[Depends(ai_slot)])
async def opposing_counsel_respond(
    id: int,
    data: OpposingCounselRespondIn | None = None,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    opposing_counsel_service: OpposingCounselService = Depends(get_opposing_counsel_service),
):
    """
    Triggers an intelligent, stage-appropriate AI Opposing Counsel response challenging
    the student's arguments and defending the client's commercial position.
    """
    check_expensive_rate_limit(current_user.id, "ai_turn", limit=30)
    user_prompt = data.user_prompt if data else None
    return await opposing_counsel_service.respond(
        session_id=id,
        current_user=current_user,
        db=db,
        user_prompt=user_prompt,
    )


@router.post("/{id}/witness/respond", response_model=WitnessResponseOut, dependencies=[Depends(ai_slot)])
async def witness_respond(
    id: int,
    data: WitnessRespondIn | None = None,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    witness_service: WitnessService = Depends(get_witness_service),
):
    """
    Examines an authorized case witness under oath in the witness box,
    generating sworn testimony strictly bounded by the witness's personal knowledge.
    """
    check_expensive_rate_limit(current_user.id, "ai_turn", limit=30)
    witness_id = data.witness_id if data else None
    user_prompt = data.user_prompt if data else None
    return await witness_service.respond(
        session_id=id,
        current_user=current_user,
        db=db,
        witness_id=witness_id,
        user_prompt=user_prompt,
    )


@router.post("/{id}/orchestrate", response_model=OrchestrationResultOut, dependencies=[Depends(ai_slot)])
async def orchestrate_step(
    id: int,
    data: OrchestrationStepIn | None = None,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    orchestrator_service: CourtroomOrchestratorService = Depends(get_orchestrator_service),
):
    """
    Coordinates AI Judge, Opposing Counsel, and Witness participants into
    a cohesive, stage-aware, deterministic courtroom simulation.
    """
    check_expensive_rate_limit(current_user.id, "ai_turn", limit=30)
    return await orchestrator_service.orchestrate_step(
        session_id=id,
        current_user=current_user,
        db=db,
        payload=data,
    )
