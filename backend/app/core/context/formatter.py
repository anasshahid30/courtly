from app.core.context.models import CourtroomContext

STAGE_NAMES: dict[int, str] = {
    0: "Preliminary Submissions",
    1: "Claimant Opening Submissions",
    2: "Examination-in-Chief",
    3: "Cross-Examination",
    4: "Closing Submissions",
    5: "Judicial Determination",
}

SPEAKER_LABELS: dict[str, str] = {
    "learner": "CLAIMANT ADVOCATE (Student)",
    "judge": "PRESIDING JUDGE",
    "opposing_counsel": "DEFENDANT COUNSEL (Opposing Counsel)",
    "witness": "WITNESS",
}


def get_stage_name(stage_index: int) -> str:
    """Returns the descriptive name for a trial stage index (0 to 5)."""
    return STAGE_NAMES.get(stage_index, f"Stage {stage_index}")


def get_speaker_label(speaker_type: str) -> str:
    """Returns a standardized display label for a courtroom participant."""
    return SPEAKER_LABELS.get(speaker_type.lower().strip(), speaker_type.upper())


class CourtroomContextFormatter:
    """
    Serializes a structured CourtroomContext into clean, deterministic textual prompt context
    for AI courtroom participants (Judge, Opposing Counsel, Witness).

    Enforces critical legal integrity boundaries:
    1. Established case facts are strictly demarcated as uncontested objective truth.
    2. Student and opposing counsel dialogue turns are strictly demarcated as advocate arguments,
       NOT established facts.
    3. Documentary evidence is strictly bifurcated into 'Presented on Record' vs 'Unpresented'.
    """

    def format_context_for_prompt(
        self,
        context: CourtroomContext,
        target_role: str | None = None,
    ) -> str:
        sections: list[str] = []

        # -------------------------------------------------------------------
        # 1. Header & Case Dossier Metadata
        # -------------------------------------------------------------------
        sections.append(
            f"=== CASE DOSSIER: {context.case.title} (Slug: {context.case.slug}) ===\n"
            f"Jurisdiction: {context.case.jurisdiction}\n"
            f"Legal Domain: {context.case.domain_slug}\n"
            f"Level: {context.case.level_number}"
        )

        # -------------------------------------------------------------------
        # 2. Parties & Legal Representation
        # -------------------------------------------------------------------
        parties_text = []
        for p in context.case.parties:
            parties_text.append(
                f"- {p.name} ({p.role})\n"
                f"  Counsel: {p.counsel}\n"
                f"  Background: {p.description}"
            )
        if parties_text:
            sections.append("=== PARTIES & LEGAL COUNSEL ===\n" + "\n".join(parties_text))

        # -------------------------------------------------------------------
        # 3. Established Case Facts (Uncontested Truth)
        # -------------------------------------------------------------------
        facts_text = []
        for i, fact in enumerate(context.case.agreed_facts, start=1):
            facts_text.append(f"[{i}] {fact}")

        notice = (
            "IMPORTANT LEGAL INSTRUCTION: The facts listed above are ESTABLISHED AND UNCONTESTED.\n"
            "They constitute the binding factual foundation of this trial simulation.\n"
            "All participants must adhere to these facts and MUST NOT fabricate contradictory or unproven factual assertions."
        )
        sections.append(
            "=== ESTABLISHED CASE FACTS (UNCONTESTED - BINDING ON ALL PARTICIPANTS) ===\n"
            + ("\n".join(facts_text) if facts_text else "(No agreed facts recorded in dossier.)")
            + "\n\n"
            + notice
        )

        # -------------------------------------------------------------------
        # 4. Legal Issues in Dispute
        # -------------------------------------------------------------------
        issues_text = [
            f"[{i}] {issue}" for i, issue in enumerate(context.case.legal_issues, start=1)
        ]
        sections.append(
            "=== LEGAL ISSUES IN DISPUTE ===\n"
            + ("\n".join(issues_text) if issues_text else "(None specified.)")
        )

        # -------------------------------------------------------------------
        # 5. Witnesses & Statements
        # -------------------------------------------------------------------
        witnesses_text = []
        for w in context.case.witnesses:
            witnesses_text.append(
                f"- {w.name} (Role: {w.role})\n"
                f"  Background: {w.background}\n"
                f"  Statement Summary: {w.statement_summary}"
            )
        if witnesses_text:
            sections.append("=== WITNESS ROLES & TESTIMONY SCOPE ===\n" + "\n".join(witnesses_text))

        # -------------------------------------------------------------------
        # 6. Documentary Evidence (Presented vs Unpresented)
        # -------------------------------------------------------------------
        presented = context.presented_evidence
        unpresented = context.unpresented_evidence

        evidence_sections = ["=== EVIDENCE & DOCUMENTARY EXHIBITS ==="]
        if presented:
            presented_lines = ["-- ADMITTED ON RECORD (FORMALLY PRESENTED) --"]
            for doc in presented:
                ts = (
                    doc.presented_at.strftime("%Y-%m-%d %H:%M:%S UTC")
                    if doc.presented_at
                    else "Admitted"
                )
                presented_lines.append(
                    f"• [ADMITTED] ID: {doc.id} | Title: \"{doc.title}\"\n"
                    f"  Presented At: {ts}\n"
                    f"  Description: {doc.description}"
                )
            evidence_sections.append("\n".join(presented_lines))
        else:
            evidence_sections.append(
                "-- ADMITTED ON RECORD (FORMALLY PRESENTED) --\n"
                "(None. No documentary exhibits have been formally presented yet.)"
            )

        if unpresented:
            unpresented_lines = [
                "-- AVAILABLE IN DOCUMENT BUNDLE (NOT YET PRESENTED / NOT ADMITTED) --"
            ]
            for doc in unpresented:
                date_str = f"Date: {doc.date} | " if doc.date else ""
                unpresented_lines.append(
                    f"• [UNPRESENTED] ID: {doc.id} | Title: \"{doc.title}\"\n"
                    f"  {date_str}Description: {doc.description}"
                )
            unpresented_lines.append(
                "CRITICAL EVIDENCE RULE: Documents listed above as [UNPRESENTED] have NOT been "
                "formally tendered or admitted into the record. AI participants must treat them as unadmitted."
            )
            evidence_sections.append("\n".join(unpresented_lines))

        sections.append("\n\n".join(evidence_sections))

        # -------------------------------------------------------------------
        # 7. Active Session State
        # -------------------------------------------------------------------
        sections.append(
            f"=== CURRENT COURTROOM PROCEEDING ===\n"
            f"Session ID: {context.session.session_id}\n"
            f"Proceeding Status: {context.session.status}\n"
            f"Current Stage: [{context.session.current_stage}] {context.session.current_stage_name}\n"
            f"Student Role: {context.session.student_role} ({context.session.student_name})"
            + (
                f"\nActive Speaker: {context.session.active_speaker}"
                if context.session.active_speaker
                else ""
            )
        )

        # -------------------------------------------------------------------
        # 8. Formal Objections on Record
        # -------------------------------------------------------------------
        if context.objections:
            objections_lines = ["=== FORMAL OBJECTIONS ON RECORD ==="]
            for o in context.objections:
                ruling_info = f"Ruling: {o.ruling.upper()}"
                if o.reasoning:
                    ruling_info += f" (Reasoning: {o.reasoning})"
                objections_lines.append(
                    f"- Objection #{o.id} on Turn #{o.turn_id}\n"
                    f"  Type: {o.objection_type} | Grounds: \"{o.grounds}\"\n"
                    f"  {ruling_info}"
                )
            sections.append("\n".join(objections_lines))
        else:
            sections.append("=== FORMAL OBJECTIONS ON RECORD ===\n(No objections recorded.)")

        # -------------------------------------------------------------------
        # 9. Transcript History (Chronological)
        # -------------------------------------------------------------------
        transcript_lines = ["=== COURTROOM TRANSCRIPT (CHRONOLOGICAL) ==="]
        if context.is_transcript_truncated:
            transcript_lines.append(
                f"[Note: Truncation applied. Showing the most recent {len(context.transcript)} "
                f"of {context.total_turn_count} total turns. {context.truncated_turn_count} earlier turns omitted.]"
            )

        if not context.transcript:
            transcript_lines.append("(No courtroom dialogue recorded yet.)")
        else:
            for t in context.transcript:
                speaker_tag = get_speaker_label(t.speaker_type)
                transcript_lines.append(
                    f"[Turn {t.sequence_no} | Stage {t.stage_index}: {t.stage_name}] {speaker_tag}:\n"
                    f"\"{t.text}\""
                )

        transcript_lines.append(
            "\nADVOCACY BOUNDARY NOTICE: Submissions by the Student Advocate or Opposing Counsel "
            "are oral arguments and advocacy positions, NOT established facts. Only agreed case facts and "
            "admitted evidence constitute established truth."
        )
        sections.append("\n\n".join(transcript_lines))

        # -------------------------------------------------------------------
        # 10. Role-Specific Directives (if requested)
        # -------------------------------------------------------------------
        if target_role:
            target_role_clean = target_role.lower().strip()
            if target_role_clean == "judge":
                sections.append(
                    "=== ROLE DIRECTIVE: PRESIDING JUDGE ===\n"
                    f"You are the Presiding Judge presiding over Stage [{context.session.current_stage}] "
                    f"({context.session.current_stage_name}).\n"
                    "Maintain judicial impartiality, enforce formal courtroom decorum, and rule on objections "
                    "or submissions strictly according to established case facts and relevant evidence."
                )
            elif target_role_clean in ("opposing_counsel", "counsel"):
                def_party = next((p for p in context.case.parties if p.role.lower() == "defendant"), None)
                opp_counsel = def_party.counsel if def_party else "Eleanor Davies KC"
                opp_client = def_party.name if def_party else "Defendant Solis Logistics Corp"
                sections.append(
                    "=== ROLE DIRECTIVE: OPPOSING COUNSEL ===\n"
                    f"You are Opposing Counsel ({opp_counsel} representing {opp_client}).\n"
                    "Zealously advocate for your client, test Claimant assertions, and raise appropriate evidentiary "
                    "challenges when rules of procedure are breached, staying strictly within established case facts."
                )
            elif target_role_clean == "witness":
                sections.append(
                    "=== ROLE DIRECTIVE: WITNESS ===\n"
                    "You are a sworn courtroom witness. Testify truthfully based solely on your witness statement "
                    "and personal knowledge. Do not speculate or volunteer facts beyond your sworn role."
                )

        return "\n\n".join(sections)
