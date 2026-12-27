"""Public contact-form submission and administrator review.

A lightweight, security-hardened endpoint added for the redesigned public
Contact section. Submissions are validated server-side, rate limited per client
network, and persisted. Only administrators can read or triage them.
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.core.audit import account_reference, audit_event
from app.core.client_ip import client_ip
from app.core.config import settings
from app.core.rate_limit import check_contact_rate_limit
from app.core.roles import ROLE_ADMIN
from app.db import get_db
from app.deps import require_role
from app.models import ContactMessage, User

router = APIRouter(prefix="/api/v1", tags=["contact"])

# Fixed, server-owned subject vocabulary. The frontend offers these as a dropdown;
# any other value is rejected rather than stored, so the column stays predictable.
ContactSubject = Literal[
    "general_enquiry",
    "technical_support",
    "subscription_enquiry",
    "academic_institutional",
    "feedback",
    "other",
]


def _require_trusted_origin(request: Request) -> None:
    """Reject cross-site form posts; a browser omits Origin only for same-site GETs."""
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins_list:
        audit_event("contact_submit", "blocked")
        raise HTTPException(status_code=403, detail="Untrusted request origin")


class ContactIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    subject: ContactSubject = "general_enquiry"
    message: str = Field(..., min_length=10, max_length=4000)

    @field_validator("name", "message")
    @classmethod
    def _strip_and_require(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field must not be empty")
        return cleaned


class ContactMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    subject: str
    message: str
    status: str
    created_at: datetime


@router.post("/contact", status_code=201)
def submit_contact_message(
    data: ContactIn, request: Request, db: Session = Depends(get_db)
):
    """Persist a public contact-form submission after server-side validation."""
    _require_trusted_origin(request)
    check_contact_rate_limit(client_ip(request))

    record = ContactMessage(
        name=data.name,
        email=str(data.email).lower().strip(),
        subject=data.subject,
        message=data.message,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    audit_event(
        "contact_submit",
        "success",
        account_ref=account_reference(record.email),
        subject=record.subject,
    )
    # Deliberately minimal: never echo stored content back to an anonymous caller.
    return {"status": "received", "id": record.id}


@router.get("/admin/contact-messages", response_model=list[ContactMessageOut])
def list_contact_messages(
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Administrator-only inbox of contact submissions, newest first."""
    return (
        db.query(ContactMessage)
        .order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc())
        .limit(500)
        .all()
    )


class MarkHandledIn(BaseModel):
    status: Literal["new", "handled"]


@router.post("/admin/contact-messages/{message_id}/status", response_model=ContactMessageOut)
def set_contact_message_status(
    message_id: int,
    data: MarkHandledIn,
    current_admin: User = Depends(require_role(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Let an administrator triage a submission (new ↔ handled)."""
    record = db.get(ContactMessage, message_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Contact message not found")
    record.status = data.status
    db.commit()
    db.refresh(record)
    audit_event("contact_triage", "success", actor_id=current_admin.id, message_id=message_id)
    return record
