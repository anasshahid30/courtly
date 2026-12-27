import json
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DbSession

from app.core.config import settings
from app.core.case_versions import active_case_slug, is_active_case_for_new_hearing
from app.core.evaluation import CourtroomEvaluationService, EvaluationError
from app.core.evaluation_jobs import (
    get_or_create_job,
    job_status_payload,
    start_job,
)
from app.core.levels import FINAL_LEVEL, certificate_eligible, initialize_user_progress
from app.core.rate_limit import check_expensive_rate_limit
from app.core.resource_guard import ai_slot, exclusive_evaluation
from app.core.roles import ROLE_GUEST
from app.core.sequential_memory import sequential_evaluation_memory
from app.core.scoring import (
    CRITERION_WEIGHTS,
    INCOMPLETE_HEARING_MESSAGE,
    REQUIRED_CRITERIA,
    final_outcome,
)
from app.core.subscriptions import effective_subscription
from app.db import get_db
from app.deps import get_current_user, get_evaluator_llm_service, get_verified_session
from app.models import (
    Appeal,
    Case,
    EvaluationJob as EvaluationJobModel,
    LevelProgress,
    SessionCriterionAssessment,
    SessionScore,
    Turn,
    User,
)
from app.models import Session as SessionModel

router = APIRouter(prefix="/api/v1", tags=["sessions"])

EARLY_FINALIZING = "EARLY_FINALIZING"
EARLY_COMPLETED = "EARLY_COMPLETED"
# Modes the evaluation dispatcher can run. A persisted assessment_method such as
# the 7B contract tag is NOT one of these and must not be used as a mode.
_VALID_EVALUATION_MODES = {"hybrid", "criterion_7b", "criterion_7b_assisted", "legacy"}
MIN_SUBSTANTIVE_TURN_WORDS = 8


def _evaluation_participation_issues(db: DbSession, session_id: int) -> list[str]:
    """Return missing minimum participation based only on persisted transcript turns."""
    turns = (
        db.query(Turn)
        .filter(Turn.session_id == session_id)
        .order_by(Turn.sequence_no.asc(), Turn.id.asc())
        .all()
    )

    def is_substantive(turn: Turn) -> bool:
        return len((turn.text or "").split()) >= MIN_SUBSTANTIVE_TURN_WORDS

    has_judge_opening = any(
        turn.speaker_type == "judge"
        and turn.stage_index == 0
        and is_substantive(turn)
        for turn in turns
    )
    substantive_student_turns = [
        turn for turn in turns
        if turn.speaker_type == "learner" and is_substantive(turn)
    ]
    has_counsel_response = any(
        turn.speaker_type == "opposing_counsel" and is_substantive(turn)
        for turn in turns
    )

    issues = []
    if not has_judge_opening:
        issues.append("a saved Judge opening")
    if len(substantive_student_turns) < 2:
        issues.append("at least two substantive Student Advocate submissions")
    if not has_counsel_response:
        issues.append("at least one substantive Opposing Counsel response")
    return issues


def _session_student_side(session: SessionModel, case: Case | None) -> str:
    if case is None:
        return "plaintiff_counsel"
    case_data = json.loads(case.case_json)
    defendant = next(
        (
            party
            for party in case_data.get("parties", [])
            if str(party.get("role", "")).casefold() == "defendant"
        ),
        None,
    )
    if defendant and defendant.get("counsel") == getattr(session, "student_role", None):
        return "defendant_counsel"
    return "plaintiff_counsel"


class CreateSessionIn(BaseModel):
    case_slug: str = Field(..., min_length=1, max_length=100)
    student_side: Literal["plaintiff_counsel", "defendant_counsel"] = "plaintiff_counsel"


class CriterionReportItem(BaseModel):
    criterion_code: str
    score: float | None
    explanation: str
    feedback: str | None = None
    assessment_status: str = "assessed"
    evidence_quote: str | None = None
    assessment_method: str = "legacy"
    rubric_version: str = "legacy"
    behaviour_breakdown: dict[str, Any] | list[Any] | None = None


class SessionReportOut(BaseModel):
    case_slug: str
    case_title: str | None = None
    student_name: str | None = None
    level: int
    level_number: int
    criterion_scores: list[CriterionReportItem]
    overall_score: float | None
    passed: bool | None
    completed_early: bool = False
    completed_stage: int = 5
    provisional: bool = False
    session_type: str = "full"
    completion_status: str = "COMPLETED"
    assessment_available: bool = False
    assessment_coverage: int = 0
    criteria_count: int = 8
    scored_criteria_count: int = 0
    assessment_message: str | None = None
    session_summary: list[str] = Field(default_factory=list)
    assessment_method: str = "legacy"
    rubric_version: str = "legacy"


def _assessment_summary(criterion_scores: list[dict[str, Any]], *, early: bool) -> dict[str, Any]:
    """Build honest coverage, score, pass/fail, and user-facing status.

    The overall percentage and pass/fail are resolved through the single
    ``final_outcome`` gate: they are populated only for a complete six-stage
    hearing with all eight criteria scored. Incomplete hearings and partial
    assessments return ``overall_score=None`` ("Not available") so no surface
    can present a final score for them, while per-criterion formative feedback
    is preserved in the criterion rows.
    """
    total = len(REQUIRED_CRITERIA)
    assessed_count = sum(item.get("assessment_status") != "not_assessed" for item in criterion_scores)
    scored_count = sum(
        item.get("assessment_status") == "assessed" and item.get("score") is not None
        for item in criterion_scores
    )
    available = assessed_count > 0
    complete_numeric = scored_count == total
    overall, passed = final_outcome(criterion_scores, early=early)
    is_final = overall is not None
    if not available:
        message = (
            "AI assessment was unavailable. This report contains factual session activity only; "
            "no score, pass, or progression was generated."
        )
    elif early:
        message = INCOMPLETE_HEARING_MESSAGE
    elif not complete_numeric:
        message = (
            f"Partial assessment: {assessed_count} of {total} criteria were validated and "
            f"{scored_count} have supported scores. Insufficient advocacy evidence was captured "
            "for a final score; no pass or progression is awarded."
        )
    else:
        message = f"Complete assessment: {total} of {total} criteria have supported scores."
    return {
        "assessment_available": available,
        "assessment_coverage": assessed_count,
        "criteria_count": total,
        "scored_criteria_count": scored_count,
        "assessment_message": message,
        "provisional": not is_final,
        "overall_score": overall,
        "passed": passed,
    }


def _completion_result(
    session: SessionModel,
    criterion_scores: list[dict[str, Any]],
    *,
    early: bool,
) -> dict[str, Any]:
    summary = _assessment_summary(criterion_scores, early=early)
    return {
        "session_id": session.id,
        "status": session.status,
        "overall_score": summary["overall_score"],
        "passed": summary["passed"],
        "level_number": session.level_number,
        "completed_early": early,
        "completed_stage": session.current_stage,
        "provisional": summary["provisional"],
        "assessment_available": summary["assessment_available"],
        "assessment_coverage": summary["assessment_coverage"],
        "criteria_count": summary["criteria_count"],
        "scored_criteria_count": summary["scored_criteria_count"],
        "assessment_message": summary["assessment_message"],
        "assessment_method": _assessment_metadata(criterion_scores)[0],
        "rubric_version": _assessment_metadata(criterion_scores)[1],
    }


def _assessment_metadata(criterion_scores: list[dict[str, Any]]) -> tuple[str, str]:
    methods = {item.get("assessment_method") or "legacy" for item in criterion_scores}
    versions = {item.get("rubric_version") or "legacy" for item in criterion_scores}
    if len(methods) == 1 and len(versions) == 1:
        return next(iter(methods)), next(iter(versions))
    return "mixed", "mixed"


def _assessment_breakdown(raw: str | None) -> dict[str, Any] | list[Any] | None:
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, (dict, list)) else None


def _session_activity_summary(db: DbSession, session_id: int) -> list[str]:
    """Summarize persisted participation without AI-generated observations."""
    turns = (
        db.query(Turn)
        .filter(Turn.session_id == session_id)
        .order_by(Turn.sequence_no.asc(), Turn.id.asc())
        .all()
    )
    student_turns = [turn for turn in turns if turn.speaker_type == "learner"]
    stages = sorted({turn.stage_index for turn in student_turns})
    ai_counts = {
        speaker: sum(turn.speaker_type == speaker for turn in turns)
        for speaker in ("judge", "opposing_counsel", "witness")
    }
    stage_label = ", ".join(str(stage + 1) for stage in stages) if stages else "none"
    return [
        f"{len(turns)} saved courtroom turns, including {len(student_turns)} Student Advocate submissions.",
        f"Student submissions were recorded in stage(s): {stage_label}.",
        "Saved AI participant turns: "
        + ", ".join(f"{speaker.replace('_', ' ').title()} {count}" for speaker, count in ai_counts.items())
        + ".",
    ]


class LevelProgressItem(BaseModel):
    level_number: int
    level: int
    status: str
    unlocked: bool = False
    best_score: float | None = None
    attempts: int


class OverallProgress(BaseModel):
    levels_passed: int
    certificate_eligible: bool


class UserProgressOut(BaseModel):
    levels: list[LevelProgressItem]
    overall: OverallProgress


class SessionHistoryItem(BaseModel):
    session_id: int
    case_slug: str
    case_title: str | None = None
    level_number: int
    student_role: str = "Claimant Counsel"
    current_stage: int = 0
    status: str
    created_at: datetime | None = None
    overall_score: float | None = None
    passed: bool | None = None
    criterion_scores: list[CriterionReportItem] = Field(default_factory=list)
    completed_early: bool = False
    provisional: bool = False
    assessment_available: bool = False
    assessment_coverage: int = 0
    scored_criteria_count: int = 0
    assessment_method: str = "legacy"
    rubric_version: str = "legacy"


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(
    data: CreateSessionIn,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Creates a new proceeding session for the authenticated user and marks the level IN_PROGRESS.
    Access is controlled by the user's current subscription, independently of academic progress.
    """
    check_expensive_rate_limit(current_user.id, "session_creation", limit=20)
    # Find the case
    case = (
        db.query(Case)
        .filter(
            (Case.slug == data.case_slug)
            | (Case.slug == data.case_slug.replace("-", "_"))
            | (Case.slug == data.case_slug.replace("_", "-"))
        )
        .first()
    )
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case with slug '{data.case_slug}' not found",
        )

    if not is_active_case_for_new_hearing(case.slug, case.level_number):
        replacement = active_case_slug(case.level_number)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This case version is preserved for historical sessions. "
                f"New Level {case.level_number} hearings use '{replacement}'."
            ),
        )

    # Ensure level is between 1 and 5
    if case.level_number < 1 or case.level_number > 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Simulation case level must be between 1 and 5",
        )

    claims = getattr(current_user, "_jwt_claims", {})
    subscription = effective_subscription(db, current_user)
    if case.level_number not in subscription.accessible_level_numbers:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Level {case.level_number} requires Courtly Pro. Your current plan is "
                f"Courtly {subscription.tier.title()}."
            ),
        )

    # Subscription access and academic progress are separate. Guests remain
    # non-progress-bearing; registered learners keep per-level attempt history.
    is_guest = current_user.role == ROLE_GUEST or claims.get("is_guest")
    if not is_guest:
        progress_rows = initialize_user_progress(db, current_user.id)
        progress = next((row for row in progress_rows if row.level_number == case.level_number), None)
        if progress is None:
            progress = LevelProgress(
                user_id=current_user.id,
                level_number=case.level_number,
                status="NOT_STARTED",
                attempts=0,
                best_score=None,
            )
            db.add(progress)
        if progress.status != "PASSED":
            progress.status = "IN_PROGRESS"

    # Create new session
    case_data = json.loads(case.case_json)
    selected_role_name = "Claimant" if data.student_side == "plaintiff_counsel" else "Defendant"
    selected_party = next(
        (
            party
            for party in case_data.get("parties", [])
            if str(party.get("role", "")).casefold() == selected_role_name.casefold()
        ),
        None,
    )
    if selected_party is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This case does not define a {selected_role_name.lower()} party.",
        )
    student_role = selected_party.get("counsel") or f"{selected_role_name} Counsel"
    session = SessionModel(
        user_id=current_user.id,
        case_slug=case.slug,
        level_number=case.level_number,
        student_role=student_role,
        status="IN_PROGRESS",
        created_at=datetime.now(UTC),
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "id": session.id,
        "user_id": session.user_id,
        "case_slug": session.case_slug,
        "level_number": session.level_number,
        "student_role": session.student_role,
        "student_side": data.student_side,
        "status": session.status,
        "current_stage": session.current_stage,
        "created_at": session.created_at.isoformat() if session.created_at else None,
    }


@router.get("/sessions/{id}")
def get_session(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Returns session details. Only the session owner can view it; a non-owner gets
    403, and a nonexistent session gets 404.
    """
    session = get_verified_session(id, current_user, db)
    case = (
        db.query(Case)
        .filter(
            (Case.slug == session.case_slug)
            | (Case.slug == session.case_slug.replace("-", "_"))
            | (Case.slug == session.case_slug.replace("_", "-"))
        )
        .first()
    )

    assessments = (
        db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id == session.id)
        .order_by(SessionCriterionAssessment.id.asc())
        .all()
    )
    scores = db.query(SessionScore).filter(SessionScore.session_id == session.id).all()

    return {
        "id": session.id,
        "user_id": session.user_id,
        "case_slug": session.case_slug,
        "level_number": session.level_number,
        "student_role": session.student_role,
        "student_side": _session_student_side(session, case),
        "status": session.status,
        "current_stage": session.current_stage,
        "created_at": session.created_at.isoformat() if session.created_at else None,
        "completed_early": session.status == EARLY_COMPLETED,
        "evaluation_pending": session.status == EARLY_FINALIZING,
        "scores": (
            [
                {
                    "id": a.id,
                    "criterion_code": a.criterion_code,
                    "score": a.score,
                    "assessment_status": a.assessment_status,
                    "evidence_quote": a.evidence_quote,
                    "explanation": a.explanation,
                    "feedback": a.feedback,
                    "assessment_method": a.assessment_method or "legacy",
                    "rubric_version": a.rubric_version or "legacy",
                    "behaviour_breakdown": _assessment_breakdown(a.behaviour_breakdown_json),
                }
                for a in assessments
            ]
            if assessments
            else [
                {"id": s.id, "criterion_code": s.criterion_code, "score": s.score, "explanation": s.explanation}
                for s in scores
            ]
        ),
    }


@router.post("/sessions/{id}/complete", dependencies=[Depends(ai_slot), Depends(exclusive_evaluation)])
async def complete_session(
    id: int,
    request: Request,
    defer: bool = False,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    llm_client=Depends(get_evaluator_llm_service),
) -> dict[str, Any]:
    """
    Evaluates the persisted courtroom transcript and records the server-generated rubric.
    Clients cannot submit scores, pass/fail status, or progress values.
    """
    session = get_verified_session(id, current_user, db)
    check_expensive_rate_limit(current_user.id, "evaluation", limit=10)

    # Reject all caller-provided data, including on retries where an evaluation
    # already exists. This prevents the completion endpoint from serving as a
    # score update path while preserving the frontend's bodyless request.
    if (await request.body()).strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Scores are generated server-side from the persisted session transcript.",
        )

    # A repeated completion request returns the persisted result without
    # incrementing attempts or inserting duplicate criterion rows.
    existing_assessments = (
        db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id == session.id)
        .all()
    )
    if existing_assessments:
        existing_values = [
            {
                "criterion_code": a.criterion_code,
                "score": a.score,
                "assessment_status": a.assessment_status,
                "explanation": a.explanation,
                "feedback": a.feedback,
                "evidence_quote": a.evidence_quote,
                "assessment_method": a.assessment_method or "legacy",
                "rubric_version": a.rubric_version or "legacy",
                "behaviour_breakdown": _assessment_breakdown(a.behaviour_breakdown_json),
            }
            for a in existing_assessments
        ]
        existing_codes = {item["criterion_code"] for item in existing_values}
        if len(existing_codes) != len(existing_values) or not existing_codes.issubset(REQUIRED_CRITERIA):
            raise HTTPException(status_code=409, detail="Session has conflicting persisted evaluation criteria.")
        retry_needed = (
            existing_codes != REQUIRED_CRITERIA
            or any(item["assessment_status"] == "not_assessed" for item in existing_values)
        )
        if not retry_needed:
            return _completion_result(
                session,
                existing_values,
                early=session.status == EARLY_COMPLETED,
            )
    else:
        existing_values = []

    persisted_versions = {
        (item.get("assessment_method") or "legacy", item.get("rubric_version") or "legacy")
        for item in existing_values
    }
    if len(persisted_versions) > 1:
        raise HTTPException(status_code=409, detail="Session contains mixed evaluator methods or rubric versions.")
    evaluation_mode = next(iter(persisted_versions))[0] if persisted_versions else settings.EVALUATOR_MODE

    # Backward compatibility for reports saved before criterion assessment
    # statuses were introduced: old evaluations have exactly eight numeric rows.
    existing = db.query(SessionScore).filter(SessionScore.session_id == session.id).all()
    # SessionScore rows belong to already validated criteria when the richer
    # criterion assessment table exists. Do not mistake that valid partial
    # state for an incomplete legacy report and block recovery of not_assessed
    # criteria below.
    if existing and not existing_assessments:
        existing_dict = {score.criterion_code: score.score for score in existing}
        if len(existing) != len(REQUIRED_CRITERIA) or set(existing_dict) != REQUIRED_CRITERIA:
            raise HTTPException(status_code=409, detail="Session has an incomplete persisted evaluation.")
        return _completion_result(
            session,
            [
                {
                    "criterion_code": code,
                    "score": score,
                    "assessment_status": "assessed",
                }
                for code, score in existing_dict.items()
            ],
            early=session.status == EARLY_COMPLETED,
        )

    participation_issues = _evaluation_participation_issues(db, session.id)
    if participation_issues:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The saved transcript is not yet eligible for evaluation; it requires "
            + ", ".join(participation_issues)
            + ".",
        )

    final_stage_completion = session.status == "COMPLETED" and session.current_stage >= 5
    early_evaluation = not final_stage_completion
    if early_evaluation and session.status in {"IN_PROGRESS", "COMPLETED"}:
        # A student may conclude at any stage. Lock the session before
        # evaluating the transcript so no new turns can race with the rubric.
        # Failed evaluation remains retryable against this same saved transcript.
        session.status = EARLY_FINALIZING
        db.add(session)
        db.commit()
        db.refresh(session)
    elif early_evaluation and session.status in {EARLY_FINALIZING, EARLY_COMPLETED}:
        # Retry an early evaluation against the transcript captured when the
        # session was locked, regardless of how few turns it contains.
        pass
    elif not final_stage_completion:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The session cannot be evaluated in its current state.",
        )
    # The frontend requests a deferred (asynchronous) evaluation with
    # ?defer=true so the student can leave the page while a durable, resumable
    # background job runs the SAME validated rubric; progress and the finished
    # report then survive a refresh and a backend restart, and a duplicate
    # request never starts a second run or writes a duplicate score. Without the
    # flag the evaluation runs inline and returns the full report, unchanged.
    if defer:
        mode = (
            evaluation_mode
            if evaluation_mode in _VALID_EVALUATION_MODES
            else settings.EVALUATOR_MODE
        )
        get_or_create_job(
            db,
            session,
            current_user.id,
            evaluation_mode=mode,
            early_evaluation=early_evaluation,
        )
        start_job(session.id)
        payload = job_status_payload(db, session)
        payload["evaluation_async"] = True
        return payload

    try:
        # Phase 11: on a memory-constrained host, free the simulation model from
        # memory before the dedicated 7B evaluator loads, so the two models never
        # sit resident together and OOM the process. Inert unless configured; the
        # simulation model reloads lazily on the next courtroom turn.
        async with sequential_evaluation_memory(evaluation_mode=evaluation_mode):
            scores_list = await CourtroomEvaluationService(llm_client, evaluation_mode=evaluation_mode).evaluate(
                session.id,
                current_user,
                db,
                existing_assessments=existing_values,
            )
    except Exception as exc:
        if early_evaluation:
            db.rollback()
            retryable_session = db.get(SessionModel, id)
            if retryable_session is not None and retryable_session.status == EARLY_FINALIZING:
                retryable_session.status = "IN_PROGRESS"
                db.add(retryable_session)
                db.commit()
        detail = str(exc) if isinstance(exc, EvaluationError) else "Courtroom evaluation failed; no score was saved."
        raise HTTPException(status_code=502, detail=detail) from exc

    # Calculate pass/fail only from a complete, validated eight-score rubric.
    # Early or incomplete evaluations use a provisional weighted mean over
    # supported assessed criteria; unavailable criteria never become zeros.
    scores_dict = {
        s["criterion_code"]: float(s["score"])
        for s in scores_list
        if s.get("assessment_status") == "assessed" and s.get("score") is not None
    }
    scoring_complete = len(scores_dict) == len(REQUIRED_CRITERIA) and set(scores_dict) == REQUIRED_CRITERIA
    # One gate decides progression: a final overall and pass/fail exist only for
    # a complete six-stage hearing with all eight criteria scored. Incomplete
    # hearings never advance progress and carry no final percentage.
    overall, passed = final_outcome(scores_list, early=early_evaluation)

    existing_assessment_by_code = {
        item.criterion_code: item
        for item in db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id == session.id)
        .all()
    }
    existing_score_by_code = {
        item.criterion_code: item
        for item in db.query(SessionScore)
        .filter(SessionScore.session_id == session.id)
        .all()
    }
    # Upsert all eight assessment states and validated numeric scores in the
    # same transaction as the session status and any eligible progress update.
    for s in scores_list:
        assessment = existing_assessment_by_code.get(s["criterion_code"])
        if assessment is None:
            assessment = SessionCriterionAssessment(
                session_id=session.id,
                criterion_code=s["criterion_code"],
            )
            db.add(assessment)
        assessment.assessment_status = s["assessment_status"]
        assessment.score = float(s["score"]) if s.get("score") is not None else None
        assessment.explanation = s["explanation"]
        assessment.feedback = s.get("feedback") or ""
        assessment.evidence_quote = s.get("evidence_quote")
        assessment.assessment_method = s.get("assessment_method") or "legacy"
        assessment.rubric_version = s.get("rubric_version") or "legacy"
        assessment.behaviour_breakdown_json = json.dumps(
            s.get("behaviour_breakdown") or [], ensure_ascii=False, separators=(",", ":")
        )
        if s.get("score") is not None:
            score_row = existing_score_by_code.get(s["criterion_code"])
            if score_row is None:
                score_row = SessionScore(
                    session_id=session.id,
                    criterion_code=s["criterion_code"],
                    score=float(s["score"]),
                    explanation=s["explanation"],
                )
                db.add(score_row)
            else:
                score_row.score = float(s["score"])
                score_row.explanation = s["explanation"]

    # Early evaluations are durably distinguished from a completed six-stage
    # proceeding. They do not advance level progress or increment attempts.
    session.status = EARLY_COMPLETED if early_evaluation else "COMPLETED"
    db.add(session)

    is_demo_guest = current_user.role == ROLE_GUEST or bool(
        (getattr(current_user, "_jwt_claims", {}) or {}).get("is_guest")
    )
    if not early_evaluation and scoring_complete and not is_demo_guest:
        lp = (
            db.query(LevelProgress)
            .filter(
                LevelProgress.user_id == current_user.id,
                LevelProgress.level_number == session.level_number,
            )
            .first()
        )
        if not lp:
            lp = LevelProgress(
                user_id=current_user.id,
                level_number=session.level_number,
                status="IN_PROGRESS",
                attempts=0,
                best_score=None,
            )
            db.add(lp)

        lp.attempts += 1
        if lp.best_score is None or overall > lp.best_score:
            lp.best_score = overall

        if passed:
            lp.status = "PASSED"
        elif lp.status != "PASSED":
            lp.status = "IN_PROGRESS"

    try:
        db.commit()
    except Exception:
        db.rollback()
        # A concurrent duplicate request may have committed the same evaluation.
        persisted_assessments = (
            db.query(SessionCriterionAssessment)
            .filter(SessionCriterionAssessment.session_id == session.id)
            .all()
        )
        if (
            len(persisted_assessments) == len(REQUIRED_CRITERIA)
            and {item.criterion_code for item in persisted_assessments} == REQUIRED_CRITERIA
        ):
            refreshed_session = db.get(SessionModel, id)
            values = [
                {
                    "criterion_code": a.criterion_code,
                    "score": a.score,
                    "assessment_status": a.assessment_status,
                    "explanation": a.explanation,
                    "feedback": a.feedback,
                    "evidence_quote": a.evidence_quote,
                    "assessment_method": a.assessment_method or "legacy",
                    "rubric_version": a.rubric_version or "legacy",
                    "behaviour_breakdown": _assessment_breakdown(a.behaviour_breakdown_json),
                }
                for a in persisted_assessments
            ]
            return _completion_result(refreshed_session, values, early=early_evaluation)
        persisted = db.query(SessionScore).filter(SessionScore.session_id == session.id).all()
        persisted_dict = {score.criterion_code: score.score for score in persisted}
        if len(persisted) == len(REQUIRED_CRITERIA) and set(persisted_dict) == REQUIRED_CRITERIA:
            refreshed_session = db.get(SessionModel, id)
            values = [
                {"criterion_code": code, "score": score, "assessment_status": "assessed"}
                for code, score in persisted_dict.items()
            ]
            return _completion_result(refreshed_session, values, early=early_evaluation)
        raise

    return _completion_result(session, scores_list, early=early_evaluation)


@router.get("/sessions/{id}/evaluation")
def get_evaluation_status(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Durable progress for a hearing's evaluation.

    Safe to poll: it reads the persisted job row and committed criteria, so it
    reports genuine progress (criteria completed out of eight), survives a
    refresh and a backend restart, and reports ``report_ready`` once the full
    rubric is persisted. It never starts or mutates an evaluation.
    """
    session = get_verified_session(id, current_user, db)
    return job_status_payload(db, session)


@router.post("/sessions/{id}/evaluation/acknowledge")
def acknowledge_evaluation(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Mark a finished evaluation as seen, so its 'report ready' notice stops recurring."""
    session = get_verified_session(id, current_user, db)
    job = (
        db.query(EvaluationJobModel)
        .filter(EvaluationJobModel.session_id == session.id)
        .first()
    )
    if job is not None:
        job.acknowledged = 1
        job.updated_at = datetime.now(UTC)
        db.add(job)
        db.commit()
    return {"session_id": session.id, "acknowledged": True}


@router.get("/me/evaluations/pending")
def list_pending_evaluations(
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Evaluations still running, and finished-but-unseen reports, for this student.

    Lets any page show a live 'evaluating…' indicator and a one-time 'your report
    is ready' notice even if the student navigated away while it ran.
    """
    jobs = (
        db.query(EvaluationJobModel)
        .filter(EvaluationJobModel.user_id == current_user.id)
        .filter(EvaluationJobModel.status.in_(("queued", "running", "succeeded", "failed")))
        .all()
    )
    in_progress: list[dict[str, Any]] = []
    ready: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    for job in jobs:
        entry = {
            "session_id": job.session_id,
            "status": job.status,
            "criteria_total": job.criteria_total,
            "criteria_completed": job.criteria_completed,
            "current_criterion": job.current_criterion,
        }
        if job.status in ("queued", "running"):
            in_progress.append(entry)
        elif job.status == "succeeded" and not job.acknowledged:
            ready.append(entry)
        elif job.status == "failed" and not job.acknowledged:
            failed.append({**entry, "error": job.error_detail})
    return {"in_progress": in_progress, "ready": ready, "failed": failed}


@router.get("/sessions/{id}/report", response_model=SessionReportOut)
def get_session_report(
    id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Returns the comprehensive assessment report for a completed session.
    Only the session owner can view it; a non-owner gets 403, and a nonexistent
    session gets 404.
    If the session is not COMPLETED, returns 409 Conflict.
    """
    session = get_verified_session(id, current_user, db)

    if session.status not in {"COMPLETED", EARLY_COMPLETED}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Session report is only available for COMPLETED sessions.",
        )

    assessments = (
        db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id == session.id)
        .all()
    )
    early = session.status == EARLY_COMPLETED
    if assessments:
        if (
            len(assessments) != len(REQUIRED_CRITERIA)
            or {item.criterion_code for item in assessments} != REQUIRED_CRITERIA
        ):
            raise HTTPException(status_code=409, detail="Session evaluation is not yet available.")
        by_code = {item.criterion_code: item for item in assessments}
        criterion_scores = [
            {
                "criterion_code": code,
                "score": by_code[code].score,
                "explanation": by_code[code].explanation,
                "feedback": by_code[code].feedback,
                "assessment_status": by_code[code].assessment_status,
                "evidence_quote": by_code[code].evidence_quote,
                "assessment_method": by_code[code].assessment_method or "legacy",
                "rubric_version": by_code[code].rubric_version or "legacy",
                "behaviour_breakdown": _assessment_breakdown(by_code[code].behaviour_breakdown_json),
            }
            for code in CRITERION_WEIGHTS
        ]
        assessment_info = _assessment_summary(criterion_scores, early=early)
        overall = assessment_info["overall_score"]
        passed = assessment_info["passed"]
    else:
        # Legacy full/early reports are adapted without rewriting their rows.
        scores = db.query(SessionScore).filter(SessionScore.session_id == session.id).all()
        if len(scores) != len(REQUIRED_CRITERIA) or {s.criterion_code for s in scores} != REQUIRED_CRITERIA:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Session evaluation is not yet available.")
        legacy = {s.criterion_code: s for s in scores}
        criterion_scores = [
            {"criterion_code": code, "score": legacy[code].score, "explanation": legacy[code].explanation,
             "assessment_status": "assessed", "evidence_quote": None}
            for code in CRITERION_WEIGHTS
        ]
        assessment_info = _assessment_summary(criterion_scores, early=early)
        overall = assessment_info["overall_score"]
        passed = assessment_info["passed"]

    case = db.query(Case).filter(Case.slug == session.case_slug).first()
    return {
        "case_slug": session.case_slug,
        "case_title": case.title if case else session.case_slug,
        "student_name": current_user.full_name,
        "level": session.level_number,
        "level_number": session.level_number,
        "criterion_scores": criterion_scores,
        "overall_score": overall,
        "passed": passed,
        "completed_early": early,
        "completed_stage": session.current_stage,
        "provisional": assessment_info["provisional"],
        "session_type": "early" if early else "full",
        "completion_status": session.status,
        "assessment_available": assessment_info["assessment_available"],
        "assessment_coverage": assessment_info["assessment_coverage"],
        "criteria_count": assessment_info["criteria_count"],
        "scored_criteria_count": assessment_info["scored_criteria_count"],
        "assessment_message": assessment_info["assessment_message"],
        "session_summary": _session_activity_summary(db, session.id),
        "assessment_method": _assessment_metadata(criterion_scores)[0],
        "rubric_version": _assessment_metadata(criterion_scores)[1],
    }


@router.get("/me/progress", response_model=UserProgressOut)
def get_my_progress(
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Returns the user's progress across all 5 levels with status, best score,
    and attempts, plus an overall block with levels passed count and certificate eligibility.
    """
    if current_user.role == ROLE_GUEST:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guests do not have a persistent learning progress profile.",
        )

    progress_rows = initialize_user_progress(db, current_user.id)
    progress_by_level = {p.level_number: p for p in progress_rows}

    level_items = []
    passed_levels = []
    best_scores = []

    for level_num in range(1, FINAL_LEVEL + 1):
        p = progress_by_level.get(level_num)
        status_val = p.status if p else "NOT_STARTED"
        best_score_val = p.best_score if p else None
        attempts_val = p.attempts if p else 0
        unlocked_val = level_num in effective_subscription(db, current_user).accessible_level_numbers

        if status_val == "PASSED":
            passed_levels.append(level_num)
            if best_score_val is not None:
                best_scores.append(best_score_val)

        level_items.append(
            {
                "level_number": level_num,
                "level": level_num,
                "status": status_val,
                "unlocked": unlocked_val,
                "best_score": best_score_val,
                "attempts": attempts_val,
            }
        )

    eligible = certificate_eligible(passed_levels, best_scores)

    return {
        "levels": level_items,
        "overall": {
            "levels_passed": len(passed_levels),
            "certificate_eligible": eligible,
        },
    }


@router.get("/me/sessions", response_model=list[SessionHistoryItem])
def get_my_sessions(
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Return only the authenticated student's real session history and saved evaluations."""
    if current_user.role == ROLE_GUEST:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guests do not have a persistent session history.",
        )

    sessions = (
        db.query(SessionModel)
        .filter(SessionModel.user_id == current_user.id)
        .order_by(SessionModel.created_at.desc(), SessionModel.id.desc())
        .limit(50)
        .all()
    )
    if not sessions:
        return []

    session_ids = [session.id for session in sessions]
    scores_by_session: dict[int, list[SessionScore]] = {session_id: [] for session_id in session_ids}
    for score in (
        db.query(SessionScore)
        .filter(SessionScore.session_id.in_(session_ids))
        .order_by(SessionScore.id.asc())
        .all()
    ):
        scores_by_session[score.session_id].append(score)
    assessments_by_session: dict[int, list[SessionCriterionAssessment]] = {session_id: [] for session_id in session_ids}
    for assessment in (
        db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id.in_(session_ids))
        .order_by(SessionCriterionAssessment.id.asc())
        .all()
    ):
        assessments_by_session[assessment.session_id].append(assessment)
    case_slugs = {session.case_slug for session in sessions}
    case_titles = {
        slug: title
        for slug, title in db.query(Case.slug, Case.title).filter(Case.slug.in_(case_slugs)).all()
    }

    result = []
    for session in sessions:
        persisted_scores = scores_by_session[session.id]
        assessments = assessments_by_session[session.id]
        if len(assessments) == len(REQUIRED_CRITERIA) and {a.criterion_code for a in assessments} == REQUIRED_CRITERIA:
            by_code = {a.criterion_code: a for a in assessments}
            criterion_scores = [
                {"criterion_code": code, "score": by_code[code].score, "explanation": by_code[code].explanation,
                 "feedback": by_code[code].feedback,
                 "assessment_status": by_code[code].assessment_status, "evidence_quote": by_code[code].evidence_quote,
                 "assessment_method": by_code[code].assessment_method or "legacy",
                 "rubric_version": by_code[code].rubric_version or "legacy",
                 "behaviour_breakdown": _assessment_breakdown(by_code[code].behaviour_breakdown_json)}
                for code in CRITERION_WEIGHTS
            ]
            overall, passed = final_outcome(criterion_scores, early=session.status == EARLY_COMPLETED)
            coverage = sum(item["assessment_status"] != "not_assessed" for item in criterion_scores)
            scored_count = sum(item["assessment_status"] == "assessed" and item["score"] is not None for item in criterion_scores)
        else:
            score_map = {score.criterion_code: score.score for score in persisted_scores}
            evaluated = len(persisted_scores) == len(REQUIRED_CRITERIA) and set(score_map) == REQUIRED_CRITERIA
            criterion_scores = [
                {"criterion_code": score.criterion_code, "score": score.score, "explanation": score.explanation,
                 "assessment_status": "assessed", "evidence_quote": None}
                for score in persisted_scores
            ]
            overall, passed = (
                final_outcome(criterion_scores, early=session.status == EARLY_COMPLETED)
                if evaluated
                else (None, None)
            )
            coverage = len(criterion_scores)
            scored_count = len(criterion_scores)
        result.append(
            {
                "session_id": session.id,
                "case_slug": session.case_slug,
                "case_title": case_titles.get(session.case_slug),
                "level_number": session.level_number,
                "student_role": session.student_role,
                "current_stage": session.current_stage,
                "status": "COMPLETED" if session.status == EARLY_COMPLETED else session.status,
                "completed_early": session.status == EARLY_COMPLETED,
                "created_at": session.created_at,
                "overall_score": overall,
                "passed": passed,
                "criterion_scores": criterion_scores,
                "provisional": (
                    session.status == EARLY_COMPLETED or scored_count < len(REQUIRED_CRITERIA)
                ),
                "assessment_available": coverage > 0,
                "assessment_coverage": coverage,
                "scored_criteria_count": scored_count,
                "assessment_method": _assessment_metadata(criterion_scores)[0],
                "rubric_version": _assessment_metadata(criterion_scores)[1],
            }
        )
    return result


class AppealCreateIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000, description="Reason justifying the appeal")


class AppealOut(BaseModel):
    id: int
    session_id: int
    user_id: int
    reason: str
    status: str
    resolution_note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


@router.post("/sessions/{id}/appeal", response_model=AppealOut, status_code=status.HTTP_201_CREATED)
def create_session_appeal(
    id: int,
    data: AppealCreateIn,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """
    Creates an open appeal for a completed session.
    Only the session owner can appeal. Only for COMPLETED sessions.
    Only one open appeal per session; a second open appeal returns 409 Conflict.
    """
    if current_user.role == ROLE_GUEST:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guests are not permitted to submit appeals.",
        )

    session = get_verified_session(id, current_user, db)

    if session.status != "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Appeals are only permitted for COMPLETED sessions.",
        )

    # Check for existing open appeal on this session
    existing_open = (
        db.query(Appeal)
        .filter(Appeal.session_id == session.id, Appeal.status == "open")
        .first()
    )
    if existing_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An open appeal already exists for this session.",
        )

    appeal = Appeal(
        session_id=session.id,
        user_id=current_user.id,
        reason=data.reason.strip(),
        status="open",
        resolution_note=None,
        resolved_at=None,
    )
    db.add(appeal)
    db.commit()
    db.refresh(appeal)

    return appeal
