import json
from datetime import UTC, datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from app.core.audit import audit_event
from app.core.config import get_settings
from app.core.levels import FINAL_LEVEL
from app.core.roles import ROLE_ADMIN, ROLE_EDUCATOR, ROLE_GUEST, ROLE_LEARNER
from app.core.scoring import REQUIRED_CRITERIA, final_outcome
from app.core.subscriptions import effective_subscription, serialize_subscription
from app.db import get_db
from app.deps import require_role
from app.models import (
    Appeal,
    Case,
    Certificate,
    LevelProgress,
    SessionCriterionAssessment,
    SessionScore,
    User,
)
from app.models import (
    Session as SessionModel,
)

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class AppealAdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    user_id: int
    reason: str
    status: str
    resolution_note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class ResolveAppealIn(BaseModel):
    decision: str = Field(..., description="Decision: 'upheld' or 'rejected'")
    resolution_note: str | None = Field(None, max_length=4000, description="Explanation for the resolution")


def _assessment_summaries(db: Session, session_ids: list[int]) -> dict[int, dict]:
    grouped: dict[int, list[SessionCriterionAssessment]] = {session_id: [] for session_id in session_ids}
    if not session_ids:
        return grouped
    for row in (
        db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id.in_(session_ids))
        .order_by(SessionCriterionAssessment.id.asc())
        .all()
    ):
        grouped.setdefault(row.session_id, []).append(row)
    result: dict[int, dict] = {}
    for session_id, rows in grouped.items():
        scores = [
            {
                "criterion_code": row.criterion_code,
                "score": row.score,
                "assessment_status": row.assessment_status,
            }
            for row in rows
        ]
        coverage = sum(row.assessment_status != "not_assessed" for row in rows)
        scored = sum(row.assessment_status == "assessed" and row.score is not None for row in rows)
        complete_criteria = (
            len(rows) == len(REQUIRED_CRITERIA)
            and {row.criterion_code for row in rows} == REQUIRED_CRITERIA
        )
        result[session_id] = {
            "assessment_coverage": coverage,
            "scored_criteria_count": scored,
            # A final overall is resolved per-session at the call site through
            # the shared gate, which also accounts for early completion. No
            # provisional percentage is surfaced for incomplete hearings here.
            "complete_criteria": complete_criteria,
        }
    return result


def _evaluation_status(session: SessionModel, summary: dict) -> str:
    if not summary or summary["assessment_coverage"] == 0:
        return "not_started" if session.status == "IN_PROGRESS" else "unavailable"
    if summary["scored_criteria_count"] < len(REQUIRED_CRITERIA) or not summary["complete_criteria"]:
        return "partial"
    if session.status == "EARLY_COMPLETED":
        return "provisional"
    return "complete"


@router.get("/dashboard")
def admin_dashboard(
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Return real platform counts and privacy-limited recent activity."""
    registered_users = db.query(User).filter(User.role != ROLE_GUEST).all()
    active_users = [
        user for user in registered_users
        if effective_subscription(db, user).tier == "pro"
    ]
    all_sessions = db.query(SessionModel).all()
    assessment_summaries = _assessment_summaries(db, [session.id for session in all_sessions])
    cases = {case.slug: case.title for case in db.query(Case).all()}
    user_names = {user.id: user.full_name for user in registered_users}

    completed = sum(session.status == "COMPLETED" for session in all_sessions)
    early_ended = sum(session.status == "EARLY_COMPLETED" for session in all_sessions)
    in_progress = sum(session.status == "IN_PROGRESS" for session in all_sessions)
    eval_counts = {key: 0 for key in ("not_started", "unavailable", "partial", "provisional", "complete")}
    for session in all_sessions:
        eval_counts[_evaluation_status(session, assessment_summaries.get(session.id, {}))] += 1

    recent_activity = []
    for session in sorted(all_sessions, key=lambda item: (item.created_at, item.id), reverse=True)[:10]:
        recent_activity.append({
            "kind": "hearing",
            "session_id": session.id,
            "student_name": user_names.get(session.user_id, "Account unavailable"),
            "case_title": cases.get(session.case_slug, session.case_slug),
            "level_number": session.level_number,
            "status": session.status,
            "created_at": session.created_at,
        })

    active_pro = len(active_users)
    total_students = sum(user.role == ROLE_LEARNER for user in registered_users)
    total_certificates = db.query(Certificate).count()
    return {
        "status": "ok",
        "admin_email": current_admin.email,
        "role": current_admin.role,
        "overview": {
            "total_registered_users": len(registered_users),
            "student_accounts": total_students,
            "active_subscriptions": active_pro,
            "free_accounts": len(registered_users) - active_pro,
            "pro_accounts": active_pro,
            "total_hearings": len(all_sessions),
            "completed_hearings": completed,
            "early_ended_hearings": early_ended,
            "in_progress_hearings": in_progress,
            "certificates_issued": total_certificates,
            "evaluation_status_counts": eval_counts,
            "evaluation_failures_persisted": False,
        },
        "recent_activity": recent_activity,
    }


@router.get("/users")
def list_users(
    q: str = Query(default="", max_length=120),
    role: str | None = Query(default=None, pattern="^(learner|educator|admin)$"),
    subscription_tier: str | None = Query(default=None, pattern="^(free|pro)$"),
    subscription_status: str | None = Query(default=None, pattern="^(active|expired|scheduled)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    query = db.query(User).filter(User.role != ROLE_GUEST)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(User.full_name.ilike(term), User.email.ilike(term)))
    if role:
        query = query.filter(User.role == role)
    candidates = query.order_by(User.id.desc()).all()
    items = []
    for user in candidates:
        subscription = effective_subscription(db, user)
        if subscription_tier and subscription.tier != subscription_tier:
            continue
        if subscription_status and subscription.status != subscription_status:
            continue
        sessions = (
            db.query(SessionModel)
            .filter(SessionModel.user_id == user.id)
            .order_by(SessionModel.created_at.desc(), SessionModel.id.desc())
            .limit(5)
            .all()
        )
        passed_levels = db.query(LevelProgress).filter(
            LevelProgress.user_id == user.id, LevelProgress.status == "PASSED"
        ).count()
        items.append({
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "subscription": serialize_subscription(subscription),
            "practice_activity": {
                "hearing_count": db.query(SessionModel.id).filter(SessionModel.user_id == user.id).count(),
                "recent_hearings": [
                    {
                        "session_id": session.id,
                        "case_slug": session.case_slug,
                        "level_number": session.level_number,
                        "status": session.status,
                        "created_at": session.created_at,
                    }
                    for session in sessions
                ],
            },
            "academic_progress": {
                "levels_passed": passed_levels,
                "levels_total": FINAL_LEVEL,
                "certificates_issued": db.query(Certificate.id).filter(Certificate.user_id == user.id).count(),
            },
            "account_status_management": "not_supported_by_current_schema",
        })
    total = len(items)
    return {"items": items[offset:offset + limit], "total": total, "limit": limit, "offset": offset}


@router.get("/cases")
def list_cases(
    _admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    results = []
    for case in db.query(Case).order_by(Case.level_number.asc(), Case.slug.asc()).all():
        try:
            metadata = json.loads(case.case_json) if isinstance(case.case_json, str) else case.case_json
        except (TypeError, json.JSONDecodeError):
            metadata = {}
        if not isinstance(metadata, dict):
            metadata = {}
        results.append({
            "slug": case.slug,
            "title": case.title,
            "level_number": case.level_number,
            "difficulty": metadata.get("difficulty") or f"Level {case.level_number}",
            "access_tier": "free" if case.level_number in (1, 2) else "pro",
            "jurisdiction": case.jurisdiction,
            "domain": case.domain_slug,
            "available": 1 <= case.level_number <= FINAL_LEVEL,
            "fictional": metadata.get("fictional", True),
            "summary": metadata.get("summary"),
            "learning_objectives": metadata.get("learning_objectives", []),
            "assignments": db.query(SessionModel.id).filter(SessionModel.case_slug == case.slug).count(),
        })
    return results


@router.get("/sessions")
def list_sessions(
    q: str = Query(default="", max_length=120),
    hearing_status: str | None = Query(default=None, alias="status", max_length=40),
    evaluation_status: str | None = Query(default=None, pattern="^(not_started|unavailable|partial|provisional|complete)$"),
    level_number: int | None = Query(default=None, ge=1, le=FINAL_LEVEL),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    query = (
        db.query(SessionModel, User, Case.title)
        .join(User, User.id == SessionModel.user_id)
        .outerjoin(Case, Case.slug == SessionModel.case_slug)
    )
    if hearing_status:
        query = query.filter(SessionModel.status == hearing_status)
    if level_number:
        query = query.filter(SessionModel.level_number == level_number)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(User.full_name.ilike(term), User.email.ilike(term), Case.title.ilike(term), SessionModel.case_slug.ilike(term)))
    rows = query.order_by(SessionModel.created_at.desc(), SessionModel.id.desc()).all()
    summaries = _assessment_summaries(db, [session.id for session, _, _ in rows])
    items = []
    for session, user, case_title in rows:
        summary = summaries.get(session.id, {})
        status_value = _evaluation_status(session, summary)
        if evaluation_status and status_value != evaluation_status:
            continue
        score_rows = [
            {"criterion_code": row.criterion_code, "score": row.score, "assessment_status": "assessed"}
            for row in db.query(SessionScore).filter(SessionScore.session_id == session.id).all()
        ]
        overall, passed = final_outcome(score_rows, early=session.status == "EARLY_COMPLETED")
        items.append({
            "session_id": session.id,
            "student_id": user.id,
            "student_name": user.full_name,
            "student_email": user.email,
            "case_slug": session.case_slug,
            "case_title": case_title,
            "level_number": session.level_number,
            "student_role": session.student_role,
            "status": session.status,
            "current_stage": session.current_stage,
            "created_at": session.created_at,
            "completed_early": session.status == "EARLY_COMPLETED",
            "evaluation_status": status_value,
            "assessment_coverage": summary.get("assessment_coverage", 0),
            "scored_criteria_count": summary.get("scored_criteria_count", 0),
            "overall_score": overall,
            "passed": passed,
            "transcript_included": False,
            "private_client_consultation_included": False,
        })
    total = len(items)
    return {"items": items[offset:offset + limit], "total": total, "limit": limit, "offset": offset}


@router.get("/certificates")
def list_certificates(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    query = db.query(Certificate, User).join(User, User.id == Certificate.user_id)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(User.full_name.ilike(term), User.email.ilike(term), Certificate.verification_code.ilike(term)))
    rows = query.order_by(Certificate.issued_at.desc(), Certificate.id.desc()).all()
    items = [
        {
            "id": certificate.id,
            "student_id": user.id,
            "student_name": user.full_name,
            "student_email": user.email,
            "score": certificate.score,
            "verification_code": certificate.verification_code,
            "issued_at": certificate.issued_at,
            "verification_status": "issued",
        }
        for certificate, user in rows
    ]
    return {"items": items[offset:offset + limit], "total": len(items), "limit": limit, "offset": offset}


@router.get("/appeals", response_model=list[AppealAdminOut])
def list_appeals(
    appeal_status: str = Query(default="open", alias="status", pattern="^(open|upheld|rejected|all)$"),
    limit: int = Query(default=100, ge=1, le=500),
    _current_user: User = Depends(require_role(ROLE_EDUCATOR, ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Return appeal records with decisions intact; educators retain read access."""
    query = db.query(Appeal)
    if appeal_status != "all":
        query = query.filter(Appeal.status == appeal_status)
    return query.order_by(Appeal.created_at.asc(), Appeal.id.asc()).limit(limit).all()


@router.post("/appeals/{id}/resolve", response_model=AppealAdminOut)
def resolve_appeal(
    id: int,
    data: ResolveAppealIn,
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Resolve an open appeal once; keep the original resolution as immutable history."""
    decision = data.decision.lower().strip()
    if decision not in ("upheld", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Decision must be either 'upheld' or 'rejected'.",
        )

    appeal = db.get(Appeal, id)
    if not appeal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appeal not found")
    if appeal.status != "open":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This appeal already has a recorded decision.")

    appeal.status = decision
    appeal.resolution_note = data.resolution_note.strip() if data.resolution_note else None
    appeal.resolved_at = datetime.now(UTC)
    db.commit()
    db.refresh(appeal)
    audit_event("admin_appeal_resolution", "success", resource_id=appeal.id, decision=decision)
    return appeal


def _strip_v1(base_url: str) -> str:
    """Return the service origin for health probes (drop a trailing OpenAI-style /v1)."""
    cleaned = (base_url or "").rstrip("/")
    if cleaned.endswith("/v1"):
        cleaned = cleaned[: -len("/v1")]
    return cleaned


def _probe(method: str, url: str, timeout: float = 1.5):
    """Lightweight, non-blocking health probe. Never raises; never loads a model."""
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.request(method, url)
        if response.status_code == 200:
            try:
                return True, response.json()
            except ValueError:
                return True, None
        return False, {"http_status": response.status_code}
    except Exception:
        return False, None


@router.get("/system-health")
def admin_system_health(
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """
    Admin-only operational health of the local Courtly stack and the two
    fine-tuned models. Live operational state is reported separately from
    historical benchmark metrics. Uses lightweight probes only — it never loads
    a model to answer, so a healthy lazy-loaded evaluator with model_loaded=False
    is reported as Ready / Idle, not Failed. No secrets, keys or filesystem
    paths are exposed.
    """
    settings = get_settings()

    # --- Backend + database -------------------------------------------------
    try:
        db.execute(text("SELECT 1"))
        database_ok = True
    except Exception:
        database_ok = False

    # --- Simulation model (3B via Ollama) -----------------------------------
    ollama_origin = _strip_v1(settings.LLM_BASE_URL)
    ollama_ok, tags = _probe("GET", f"{ollama_origin}/api/tags")
    simulation_model = settings.LLM_MODEL
    simulation_present = False
    if ollama_ok and isinstance(tags, dict):
        names = [m.get("name", "") for m in tags.get("models", []) if isinstance(m, dict)]
        simulation_present = any(
            name == simulation_model or name.startswith(simulation_model.split(":")[0])
            for name in names
        )

    # --- Evaluation model (local 7B) ----------------------------------------
    evaluator_base = settings.LLM_EVALUATOR_BASE_URL or settings.LLM_BASE_URL
    evaluator_origin = _strip_v1(evaluator_base)
    evaluator_ok, ev_health = _probe("GET", f"{evaluator_origin}/health")
    model_loaded = bool(ev_health.get("model_loaded")) if isinstance(ev_health, dict) else False
    model_loading = bool(ev_health.get("loading")) if isinstance(ev_health, dict) else False
    if not evaluator_ok:
        evaluator_residency = "unreachable"
    elif model_loading:
        evaluator_residency = "loading"
    elif model_loaded:
        evaluator_residency = "loaded"
    else:
        # Healthy but lazy-unloaded — this is the normal idle state, NOT a failure.
        evaluator_residency = "ready_idle"

    return {
        "status": "ok",
        "generated_at": datetime.now(UTC).isoformat(),
        "services": {
            "backend": {"state": "up"},
            "database": {"state": "up" if database_ok else "down"},
            "ollama": {"state": "up" if ollama_ok else "down", "endpoint": ollama_origin},
            "evaluator": {"state": "up" if evaluator_ok else "down", "endpoint": evaluator_origin},
        },
        "simulation_model": {
            "name": "Fine-tuned Qwen2.5-3B",
            "model_id": simulation_model,
            "runtime": "Ollama (local)",
            "quantization": "GGUF Q4_K_M",
            "context_window": 16384,
            "available": ollama_ok,
            "model_present": simulation_present,
            "serves": ["Judge", "Opposing Counsel", "Witness", "AI Client"],
        },
        "evaluation_model": {
            "name": "Fine-tuned Qwen2.5-7B-Instruct",
            "model_id": settings.LLM_EVALUATOR_MODEL or "courtly-evaluator-7b",
            "base": "NF4-quantized base + FP16 LoRA adapter (local CUDA)",
            "endpoint_reachable": evaluator_ok,
            "residency": evaluator_residency,  # ready_idle | loading | loaded | unreachable
            "residency_label": {
                "ready_idle": "Ready / Idle (lazy-loads on first evaluation)",
                "loading": "Loading…",
                "loaded": "Loaded",
                "unreachable": "Unreachable",
            }[evaluator_residency],
            "configured_evaluator_mode": settings.EVALUATOR_MODE,
            "serves": ["Evaluator only (eight advocacy criteria)"],
            "note": "Model residency is distinct from service health; idle is expected between evaluations.",
        },
        "historical_benchmarks": {
            "label": "Historical results from prior project reports — NOT live operational metrics.",
            "evaluator_7b": {
                "classification_accuracy": "93.75%",
                "macro_f1_approx": 0.9374,
                "schema_compliance": "100%",
                "held_out_records": 32,
                "caveat": "Benchmark classification accuracy is not a measure of legal accuracy.",
            },
            "simulation_3b_rehearsal": {
                "roles_exercised": 4,
                "six_stage_hearing": True,
                "successful_ai_calls": 17,
                "avg_warm_response_latency_s_approx": 4.6,
                "caveat": "Request success rate is not a measure of legal accuracy.",
            },
        },
    }
