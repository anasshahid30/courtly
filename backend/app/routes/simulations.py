import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.levels import initialize_user_progress
from app.core.subscriptions import effective_subscription
from app.db import get_db
from app.deps import get_current_user, get_verified_session
from app.models import Case, Level, User

router = APIRouter(prefix="/api/v1", tags=["simulations"])

_LEVEL_DIFFICULTIES = {
    1: "beginner",
    2: "intermediate",
    3: "advanced",
    4: "expert",
    5: "expert_plus",
}

_NOVA_LEARNING_OBJECTIVES = [
    "Separate agreed facts from disputed causation, materiality, and loss.",
    "Use the delivery and notice summaries without overstating what the underlying documents prove.",
    "Address contract performance and proportionate remedies from both party positions.",
]


def _case_dossier(case: Case) -> dict[str, Any]:
    try:
        payload = json.loads(case.case_json) if isinstance(case.case_json, str) else case.case_json
    except (json.JSONDecodeError, TypeError):
        payload = {}
    dossier = payload if isinstance(payload, dict) else {}
    source_file = Path(__file__).resolve().parents[1] / "data" / "cases" / f"{case.slug}.json"
    if source_file.is_file():
        try:
            with source_file.open("r", encoding="utf-8") as source_handle:
                source_dossier = json.load(source_handle)
            if isinstance(source_dossier, dict):
                for key, value in source_dossier.items():
                    if key not in dossier:
                        dossier[key] = value
        except (OSError, json.JSONDecodeError):
            pass
    return dossier


def _public_case_metadata(case: Case, dossier: dict[str, Any]) -> dict[str, Any]:
    guide = dossier.get("student_preparation_guide") or {}
    summary = dossier.get("summary") or guide.get("overview") or "Fictional courtroom learning exercise."
    objectives = dossier.get("learning_objectives")
    if not isinstance(objectives, list) or not objectives:
        objectives = _NOVA_LEARNING_OBJECTIVES if case.slug == "contract_breach_demo" else []
    return {
        "summary": summary,
        "difficulty": _LEVEL_DIFFICULTIES.get(
            case.level_number, dossier.get("difficulty") or "intermediate"
        ),
        "learning_objectives": [str(item) for item in objectives if isinstance(item, str)],
        "fictional": bool(dossier.get("fictional", case.slug == "contract_breach_demo")),
    }


def _find_case_by_slug(db: Session, slug: str) -> Case:
    case = (
        db.query(Case)
        .filter(
            (Case.slug == slug)
            | (Case.slug == slug.replace("-", "_"))
            | (Case.slug == slug.replace("_", "-"))
        )
        .first()
    )
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case with slug '{slug}' not found",
        )
    return case


@router.get("/simulations")
def list_simulations(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """
    Public endpoint: List all available case simulations.
    Returns id, slug, title, domain_slug, and level_number for each case.
    """
    cases = db.query(Case).order_by(Case.level_number.asc(), Case.id.asc()).all()
    results = []
    for c in cases:
        dossier = _case_dossier(c)
        results.append({
            "id": c.id,
            "slug": c.slug,
            "title": c.title,
            "domain_slug": c.domain_slug,
            "level_number": c.level_number,
            **_public_case_metadata(c, dossier),
        })
    return results


@router.get("/simulations/{slug}")
def get_simulation_summary(slug: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """
    Public endpoint: Returns summary information for a single simulation case.
    """
    case = _find_case_by_slug(db, slug)

    summary_data: dict[str, Any] = {
        "id": case.id,
        "slug": case.slug,
        "title": case.title,
        "jurisdiction": case.jurisdiction,
        "domain_slug": case.domain_slug,
        "level_number": case.level_number,
    }

    raw_json = _case_dossier(case)
    summary_data.update(_public_case_metadata(case, raw_json))
    return summary_data


@router.get("/simulations/{slug}/case-file")
def get_simulation_case_file(
    slug: str,
    session_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Full case materials require a current entitlement. An owner may continue to
    access the dossier for an already active hearing after subscription expiry.
    """
    case = _find_case_by_slug(db, slug)
    entitled_levels = effective_subscription(db, current_user).accessible_level_numbers
    if case.level_number not in entitled_levels:
        if session_id is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This case requires Courtly Pro.")
        active_session = get_verified_session(session_id, current_user, db)
        if active_session.status != "IN_PROGRESS" or active_session.case_slug != case.slug:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This case is not part of an active hearing.")
    dossier = _case_dossier(case)
    if not dossier:
        return {"raw_content": case.case_json}
    for key, value in _public_case_metadata(case, dossier).items():
        dossier[key] = value
    return dossier


@router.get("/levels")
def get_levels(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """
    Protected endpoint: Returns the five advocacy levels with the current user's
    status (NOT_STARTED, IN_PROGRESS, or PASSED), best_score, and attempts.
    Requires a valid bearer token.
    For existing users who have missing rows, creates them on the first call.
    """

    guest_practice = current_user.role == "guest"
    progress_rows = [] if guest_practice else initialize_user_progress(db, current_user.id)
    progress_by_level = {row.level_number: row for row in progress_rows}
    accessible_levels = effective_subscription(db, current_user).accessible_level_numbers

    levels = db.query(Level).filter(Level.number <= 5).order_by(Level.number.asc()).all()

    results = []
    for lvl in levels:
        lp = progress_by_level.get(lvl.number)
        status_val = lp.status if lp else "NOT_STARTED"
        best_score = lp.best_score if lp else None
        attempts = lp.attempts if lp else 0

        results.append(
            {
                "id": lvl.id,
                "number": lvl.number,
                "title": lvl.title,
                "pass_threshold": lvl.pass_threshold,
                "certificate_threshold": lvl.certificate_threshold,
                "status": status_val,
                "unlocked": lvl.number in accessible_levels,
                "best_score": best_score,
                "attempts": attempts,
            }
        )

    return results
