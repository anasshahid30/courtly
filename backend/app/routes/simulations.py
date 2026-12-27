import json
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.case_pdf import render_case_pdf
from app.core.case_versions import is_active_case_for_new_hearing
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
    # Case bundles can store a long-form dossier as ordered sections. Flatten
    # those sections at the API boundary so the study view and PDF renderer
    # consume one consistent, student-visible narrative field.
    if not isinstance(dossier.get("main_narrative"), str):
        section_sources = (
            (dossier.get("case_dossier") or {}).get("narrative", [])
            if isinstance(dossier.get("case_dossier"), dict)
            else []
        )
        if not section_sources and isinstance(dossier.get("main_dossier"), dict):
            section_sources = dossier["main_dossier"].get("sections", [])
        if isinstance(section_sources, list):
            narrative_parts: list[str] = []
            for section in section_sources:
                if isinstance(section, str):
                    text = section.strip()
                elif isinstance(section, dict):
                    heading = str(section.get("heading") or section.get("title") or "").strip()
                    body = str(
                        section.get("body")
                        or section.get("content")
                        or section.get("text")
                        or ""
                    ).strip()
                    text = "\n".join(part for part in (heading, body) if part)
                else:
                    text = ""
                if text:
                    narrative_parts.append(text)
            if narrative_parts:
                dossier["main_narrative"] = "\n\n".join(narrative_parts)
    return dossier


def _student_case_dossier(dossier: dict[str, Any]) -> dict[str, Any]:
    """Return only student-visible case content, even if a bundle gains private keys later."""
    private_keys = {"instructor_only", "instructor_reference", "evaluation_key", "private_materials"}
    public = {key: deepcopy(value) for key, value in dossier.items() if key not in private_keys}
    for list_key in ("documents", "student_case_materials"):
        items = public.get(list_key)
        if isinstance(items, list):
            public[list_key] = [
                item for item in items
                if not isinstance(item, dict) or item.get("visibility", "student") in {"student", "public"}
            ]
    return public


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
        if not is_active_case_for_new_hearing(c.slug, c.level_number):
            continue
        dossier = _case_dossier(c)
        results.append({
            "id": c.id,
            "slug": c.slug,
            "title": c.title,
            "domain_slug": c.domain_slug,
            "level_number": c.level_number,
            "case_version": dossier.get("case_version"),
            "active_for_new_hearings": True,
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
    dossier = _student_case_dossier(_case_dossier(case))
    if not dossier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case study materials are unavailable.")
    for key, value in _public_case_metadata(case, dossier).items():
        dossier[key] = value
    return dossier


def _get_accessible_case_dossier(
    case: Case,
    *,
    current_user: User,
    db: Session,
    session_id: int | None = None,
) -> dict[str, Any]:
    entitled_levels = effective_subscription(db, current_user).accessible_level_numbers
    if case.level_number not in entitled_levels:
        if session_id is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This case requires Courtly Pro.")
        active_session = get_verified_session(session_id, current_user, db)
        if active_session.status != "IN_PROGRESS" or active_session.case_slug != case.slug:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This case is not part of an active hearing.")
    return _student_case_dossier(_case_dossier(case))


def _case_pdf_response(case: Case, case_data: dict[str, Any], document_id: str | None = None) -> StreamingResponse:
    try:
        payload = render_case_pdf(case_data, document_id=document_id)
    except KeyError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found in this case file.")
    slug = case.slug.replace("_", "-")
    suffix = f"-{document_id}" if document_id else "-case-bundle"
    return StreamingResponse(
        BytesIO(payload),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="courtly-{slug}{suffix}.pdf"'},
    )


@router.get("/simulations/{slug}/documents/{document_id}/pdf")
def download_case_document_pdf(
    slug: str,
    document_id: str,
    session_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Render one canonical case document as a branded PDF download."""
    case = _find_case_by_slug(db, slug)
    dossier = _get_accessible_case_dossier(case, current_user=current_user, db=db, session_id=session_id)
    return _case_pdf_response(case, dossier, document_id)


@router.get("/simulations/{slug}/bundle.pdf")
def download_case_bundle_pdf(
    slug: str,
    session_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Render a complete case bundle from the same JSON served to students."""
    case = _find_case_by_slug(db, slug)
    dossier = _get_accessible_case_dossier(case, current_user=current_user, db=db, session_id=session_id)
    return _case_pdf_response(case, dossier)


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
