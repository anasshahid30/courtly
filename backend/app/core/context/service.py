import json
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.orm import Session as DbSession

from app.core.context.formatter import CourtroomContextFormatter, get_stage_name
from app.core.context.models import (
    CaseContext,
    CourtroomContext,
    EvidenceContext,
    ObjectionContext,
    PartyContext,
    SessionContext,
    TranscriptTurnContext,
    WitnessContext,
)
from app.models import Case, Objection, PresentedEvidence, Turn, User
from app.models import Session as SessionModel

ACTIVE_SPEAKERS_BY_STAGE: dict[int, str] = {
    0: "Presiding Judge & Counsel (Appearances)",
    1: "Student Advocate (Opening Submissions)",
    2: "Student Advocate examining assigned Witness",
    3: "Counsel cross-examining opposing Witness",
    4: "Counsel Closing Submissions",
    5: "Presiding Judge (Determination)",
}


class CourtroomContextService:
    """
    Central service responsible for assembling complete, structured, and verified
    courtroom context for AI courtroom participants (Judge, Opposing Counsel, Witness).

    Guarantees:
    - Strict session ownership validation and guest JWT session-binding enforcement.
    - Deterministic, chronological ordering of turns and evidentiary exhibits.
    - Absolute bifurcation between established case facts and advocate arguments.
    - Clear distinction between presented exhibits (admission status is not stored) and unpresented bundle documents.
    - Configurable transcript sliding window with truncation state indicators.
    """

    def __init__(self, formatter: CourtroomContextFormatter | None = None) -> None:
        self.formatter = formatter or CourtroomContextFormatter()

    def build_context(
        self,
        session_id: int,
        current_user: User | int,
        db: DbSession,
        max_transcript_turns: int = 20,
    ) -> CourtroomContext:
        """
        Assembles verified CourtroomContext for a specific courtroom session.

        Raises:
            HTTPException 404: If user, session, or case dossier does not exist.
            HTTPException 403: If the session exists but belongs to another user,
                              or a guest token is not authorized for it.
        """
        # 1. Resolve and authenticate user
        if isinstance(current_user, int):
            user = db.get(User, current_user)
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Session not found",
                )
        else:
            user = current_user

        # 2. Verify session existence (404) and ownership (403).
        session = db.get(SessionModel, session_id)
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found",
            )
        if session.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )

        # 3. Enforce guest JWT session-binding isolation
        claims = getattr(user, "_jwt_claims", None) or getattr(user, "token_payload", None) or {}
        if user.role == "guest" or claims.get("is_guest"):
            bound_session_id = claims.get("session_id")
            if bound_session_id is None or isinstance(bound_session_id, bool):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Guest token is not authorized for this session.",
                )
            try:
                parsed_id = int(bound_session_id)
            except (ValueError, TypeError):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Guest token is not authorized for this session.",
                )
            if parsed_id != session.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Guest token is not authorized for this session.",
                )

        # 4. Retrieve Case Dossier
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
                detail=f"Case dossier not found for session {session_id}.",
            )

        try:
            case_data = json.loads(case.case_json) if isinstance(case.case_json, str) else (case.case_json or {})
        except (json.JSONDecodeError, TypeError):
            case_data = {}
        for private_key in ("instructor_only", "instructor_reference", "evaluation_key", "private_materials"):
            case_data.pop(private_key, None)
        # Existing databases intentionally keep their original case rows. Fill
        # only absent dossier fields from the matching source file in memory;
        # never overwrite stored case facts or write this enrichment to SQLite.
        source_file = Path(__file__).resolve().parents[2] / "data" / "cases" / f"{case.slug}.json"
        source_data = {}
        if source_file.is_file():
            try:
                with source_file.open("r", encoding="utf-8") as source_handle:
                    source_data = json.load(source_handle)
                if isinstance(source_data, dict):
                    for key, value in source_data.items():
                        if key not in case_data:
                            case_data[key] = value
            except (OSError, json.JSONDecodeError):
                pass
        source_parties = source_data.get("parties", []) if isinstance(source_data, dict) else []
        if isinstance(case_data.get("parties"), list) and isinstance(source_parties, list):
            for stored_party in case_data["parties"]:
                if not isinstance(stored_party, dict):
                    continue
                source_party = next(
                    (
                        item for item in source_parties
                        if isinstance(item, dict)
                        and ((stored_party.get("id") and item.get("id") == stored_party.get("id"))
                             or (stored_party.get("name") and item.get("name") == stored_party.get("name")))
                    ),
                    None,
                )
                if source_party:
                    for key in ("authorized_representative", "authorized_representative_name", "client_representative"):
                        if key not in stored_party and key in source_party:
                            stored_party[key] = source_party[key]

        # 5. Build Case Context
        parties = [
            PartyContext(
                id=p.get("id", ""),
                name=p.get("name", ""),
                role=p.get("role", ""),
                counsel=p.get("counsel", ""),
                description=p.get("description", ""),
                authorized_representative=(
                    p.get("authorized_representative", {}).get("name")
                    if isinstance(p.get("authorized_representative"), dict)
                    else p.get("authorized_representative")
                    or p.get("authorized_representative_name")
                    or (
                        p.get("client_representative", {}).get("name")
                        if isinstance(p.get("client_representative"), dict)
                        else p.get("client_representative")
                    )
                ),
            )
            for p in case_data.get("parties", [])
            if isinstance(p, dict)
        ]
        agreed_facts = [str(f) for f in case_data.get("agreed_facts", [])]
        legal_issues = [str(i) for i in case_data.get("legal_issues", [])]
        def witness_notes(value: object) -> list[str]:
            if isinstance(value, str):
                return [value.strip()] if value.strip() else []
            if isinstance(value, list):
                return [str(item).strip() for item in value if str(item).strip()]
            return []

        witnesses = [
            WitnessContext(
                id=w.get("id", ""),
                name=w.get("name", ""),
                role=w.get("role", ""),
                background=w.get("background", ""),
                statement_summary=w.get("statement_summary", ""),
                party=w.get("party") or w.get("party_name"),
                personal_knowledge_boundaries=witness_notes(w.get("personal_knowledge_boundaries")),
                uncertainties=witness_notes(w.get("uncertainties")),
                interest=str(w.get("interest") or ""),
            )
            for w in case_data.get("witnesses", [])
            if isinstance(w, dict)
        ]

        # 6. Retrieve Presented Evidence and map Evidence Bundle
        presented_records = (
            db.query(PresentedEvidence)
            .filter(PresentedEvidence.session_id == session.id)
            .order_by(PresentedEvidence.presented_at.asc(), PresentedEvidence.id.asc())
            .all()
        )
        presented_map = {p.evidence_id: p for p in presented_records}

        evidence_bundle: list[EvidenceContext] = []
        raw_documents = case_data.get("documents", [])
        if isinstance(raw_documents, list):
            for doc in raw_documents:
                if isinstance(doc, dict) and doc.get("visibility", "student") in {"student", "public"}:
                    doc_id = doc.get("id", "")
                    pres = presented_map.get(doc_id)
                    evidence_bundle.append(
                        EvidenceContext(
                            id=doc_id,
                            title=doc.get("title", ""),
                            date=doc.get("date"),
                            description=doc.get("description", ""),
                            content=doc.get("content") if isinstance(doc.get("content"), str) else None,
                            is_presented=pres is not None,
                            presented_at=pres.presented_at if pres else None,
                        )
                    )

        # 7. Retrieve Objections
        objection_records = (
            db.query(Objection)
            .filter(Objection.session_id == session.id)
            .order_by(Objection.created_at.asc(), Objection.id.asc())
            .all()
        )
        objections = [
            ObjectionContext(
                id=o.id,
                turn_id=o.turn_id,
                objection_type=o.objection_type,
                grounds=o.grounds,
                ruling=o.ruling,
                reasoning=o.reasoning,
                created_at=o.created_at,
            )
            for o in objection_records
        ]

        # 8. Retrieve Transcript Turns (Chronological) & Apply Sliding Window
        all_turns = (
            db.query(Turn)
            .filter(Turn.session_id == session.id)
            .order_by(Turn.sequence_no.asc(), Turn.id.asc())
            .all()
        )
        total_turns = len(all_turns)

        if max_transcript_turns > 0 and total_turns > max_transcript_turns:
            selected_turns = all_turns[-max_transcript_turns:]
            truncated_count = total_turns - len(selected_turns)
            is_truncated = True
        else:
            selected_turns = all_turns
            truncated_count = 0
            is_truncated = False

        transcript = [
            TranscriptTurnContext(
                id=t.id,
                sequence_no=t.sequence_no,
                speaker_type=t.speaker_type,
                stage_index=t.stage_index,
                stage_name=get_stage_name(t.stage_index),
                text=t.text,
                created_at=t.created_at,
            )
            for t in selected_turns
        ]

        # 9. Session Context & Advocate Roles
        claimant_party = next((p for p in parties if p.role.lower() == "claimant"), None)
        student_role = getattr(session, "student_role", None) or (
            claimant_party.counsel if claimant_party else "Claimant Counsel"
        )
        student_name = user.full_name or "Advocate"
        stage_name = get_stage_name(session.current_stage)
        active_speaker = ACTIVE_SPEAKERS_BY_STAGE.get(
            session.current_stage,
            f"Active for Stage {session.current_stage}",
        )

        session_ctx = SessionContext(
            session_id=session.id,
            user_id=user.id,
            case_slug=session.case_slug,
            level_number=session.level_number,
            status=session.status,
            current_stage=session.current_stage,
            current_stage_name=stage_name,
            student_role=student_role,
            student_name=student_name,
            active_speaker=active_speaker,
            created_at=session.created_at,
        )

        case_ctx = CaseContext(
            slug=case.slug,
            case_version=case_data.get("case_version"),
            title=case.title,
            jurisdiction=case.jurisdiction,
            domain_slug=case.domain_slug,
            level_number=case.level_number,
            summary=str(case_data.get("summary", "")),
            parties=parties,
            agreed_facts=agreed_facts,
            disputed_facts=[str(item) for item in case_data.get("disputed_facts", [])],
            party_positions=[str(item) for item in case_data.get("party_positions", [])],
            requested_remedies=[str(item) for item in case_data.get("requested_remedies", [])],
            legal_issues=legal_issues,
            witnesses=witnesses,
            evidence_bundle=evidence_bundle,
        )

        return CourtroomContext(
            case=case_ctx,
            session=session_ctx,
            transcript=transcript,
            evidence=evidence_bundle,
            objections=objections,
            total_turn_count=total_turns,
            truncated_turn_count=truncated_count,
            is_transcript_truncated=is_truncated,
        )

    def format_prompt_context(
        self,
        session_id: int,
        current_user: User | int,
        db: DbSession,
        max_transcript_turns: int = 20,
        target_role: str | None = None,
    ) -> str:
        """
        Builds the CourtroomContext and returns a formatted prompt string
        ready for LLM ingestion.
        """
        ctx = self.build_context(
            session_id=session_id,
            current_user=current_user,
            db=db,
            max_transcript_turns=max_transcript_turns,
        )
        return self.formatter.format_context_for_prompt(ctx, target_role=target_role)
