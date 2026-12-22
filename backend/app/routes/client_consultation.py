"""Optional, pretrial client interview routes (separate from courtroom turns)."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.core.client_consultation import (
    MAX_QUESTION_CHARS,
    assigned_client_context,
    generate_client_answer,
    resolve_client_representative,
)
from app.core.context.service import CourtroomContextService
from app.core.rate_limit import check_expensive_rate_limit
from app.core.resource_guard import ai_slot
from app.db import get_db
from app.deps import get_current_user, get_llm_service, get_verified_session
from app.models import ClientConsultationExchange, User

router = APIRouter(prefix="/api/v1/sessions", tags=["client-consultation"])


class ClientQuestionIn(BaseModel):
    request_id: UUID
    question: str = Field(..., min_length=1, max_length=MAX_QUESTION_CHARS)


class ClientExchangeOut(BaseModel):
    exchange_no: int
    request_id: str
    client_name: str
    question: str
    answer: str
    created_at: datetime


class ClientConsultationOut(BaseModel):
    session_id: int
    client_name: str
    client_representative: str | None = None
    client_representative_role: str | None = None
    eligible_client_witness_name: str | None = None
    eligible_client_witness_role: str | None = None
    exchanges: list[ClientExchangeOut]


def _serialize(row: ClientConsultationExchange) -> dict:
    return {
        "exchange_no": row.exchange_no,
        "request_id": row.request_id,
        "client_name": row.client_name,
        "question": row.question,
        "answer": row.answer,
        "created_at": row.created_at,
    }


@router.get("/{session_id}/client-consultation", response_model=ClientConsultationOut)
def get_client_consultation(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    session = get_verified_session(session_id, current_user, db)
    client_name, _, _, _, _ = assigned_client_context(session.id, current_user, db)
    context = CourtroomContextService().build_context(
        session_id=session.id, current_user=current_user, db=db, max_transcript_turns=0
    )
    assigned_party = next((party for party in context.case.parties if party.counsel == context.session.student_role), None)
    client_witness = resolve_client_representative(assigned_party, context.case.witnesses) if assigned_party else None
    representative = assigned_party.authorized_representative if assigned_party else None
    rows = (
        db.query(ClientConsultationExchange)
        .filter(ClientConsultationExchange.session_id == session.id)
        .order_by(ClientConsultationExchange.exchange_no.asc())
        .all()
    )
    return {
        "session_id": session.id,
        "client_name": client_name,
        "client_representative": representative,
        "client_representative_role": client_witness.role if representative and client_witness else None,
        "eligible_client_witness_name": client_witness.name if client_witness else None,
        "eligible_client_witness_role": client_witness.role if client_witness else None,
        "exchanges": [_serialize(row) for row in rows],
    }


@router.post(
    "/{session_id}/client-consultation",
    response_model=ClientExchangeOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(ai_slot)],
)
async def ask_client_question(
    session_id: int,
    data: ClientQuestionIn,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    llm_client=Depends(get_llm_service),
):
    session = get_verified_session(session_id, current_user, db)
    question = data.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question cannot be blank.")

    request_key = str(data.request_id)
    existing = (
        db.query(ClientConsultationExchange)
        .filter(
            ClientConsultationExchange.session_id == session.id,
            ClientConsultationExchange.request_id == request_key,
        )
        .first()
    )
    if existing:
        if existing.question != question:
            raise HTTPException(status_code=409, detail="This request id was already used for a different question.")
        response.status_code = status.HTTP_200_OK
        return _serialize(existing)

    check_expensive_rate_limit(current_user.id, "client_consultation", limit=20)

    # Session creation is entitlement-gated. An already active hearing retains
    # consultation access if its Pro plan expires mid-hearing.
    if session.status != "IN_PROGRESS" or session.current_stage >= 5:
        raise HTTPException(
            status_code=409,
            detail="Private client consultation is available while the hearing is active, through closing submissions.",
        )

    client_name, answer = await generate_client_answer(
        session_id=session.id,
        question=question,
        user=current_user,
        db=db,
        llm_client=llm_client,
    )
    next_no = (
        db.query(func.coalesce(func.max(ClientConsultationExchange.exchange_no), 0))
        .filter(ClientConsultationExchange.session_id == session.id)
        .scalar()
        + 1
    )
    row = ClientConsultationExchange(
        session_id=session.id,
        exchange_no=next_no,
        request_id=request_key,
        client_name=client_name,
        question=question,
        answer=answer,
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError:
        db.rollback()
        # Concurrent retry with the same idempotency key returns the winning row.
        existing = (
            db.query(ClientConsultationExchange)
            .filter(
                ClientConsultationExchange.session_id == session.id,
                ClientConsultationExchange.request_id == request_key,
            )
            .first()
        )
        if existing and existing.question == question:
            response.status_code = status.HTTP_200_OK
            return _serialize(existing)
        raise HTTPException(status_code=409, detail="Consultation exchange could not be saved; please retry.")
    return _serialize(row)
