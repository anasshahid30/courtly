"""Deterministic, record-grounded continuation after Counsel output is rejected."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.opposing_counsel.prompts import (
    resolve_referenced_documents,
    stated_duration,
    verified_delivery_duration,
)

_STAGE_NAMES = {
    0: "preliminary submissions",
    1: "opening submissions",
    2: "examination-in-chief",
    3: "cross-examination",
    4: "closing submissions",
    5: "judicial determination",
}

@dataclass(frozen=True)
class DeterministicCounselRecovery:
    spoken_text: str
    advocate_strategy: str
    recovery_reason: str
    generation_source: str = "deterministic_recovery"


def _document_recovery(
    latest_submission: str,
    documents: list[dict[str, str]],
    stage_prefix: str,
    counsel_party: str,
) -> DeterministicCounselRecovery:
    lowered = latest_submission.casefold()
    report_reference = "quality inspection report" in lowered
    listed_report = any(
        "quality inspection report" in item.get("title", "").casefold()
        for item in documents
    )
    if report_reference and not listed_report:
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} notes that the Quality Inspection Report "
            "is not listed in the case dossier and is not recorded as tendered. Any such report should be identified "
            "and tendered before its contents are relied upon. The agreed facts separately establish failed quality testing on arrival."
        )
        return DeterministicCounselRecovery(
            text,
            "identify_unlisted_report_without_disputing_agreed_test_result",
            "quality_inspection_report_not_in_dossier",
        )

    resolved = resolve_referenced_documents(latest_submission, documents)
    if not resolved:
        available_scope = _described_document_scope(documents)
        scope_note = (
            f" The dossier descriptions cover {available_scope}, but this submission does not identify a matching item."
            if available_scope
            else " The dossier does not identify a matching item from the information provided."
        )
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} asks that the referenced document be identified "
            "and, if relied upon, properly tendered before its contents are considered."
            + scope_note
        )
        return DeterministicCounselRecovery(text, "request_document_identification", "document_reference_unresolved")

    unpresented = [item for item in resolved if "UNPRESENTED" in item.get("status", "").upper()]
    if unpresented:
        names = ", ".join(item.get("title", "identified dossier item") for item in unpresented)
        scope = _described_document_scope(unpresented)
        scope_text = f" The recorded description concerns {scope}." if scope else ""
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} notes that {names} "
            "is not recorded as presented in this hearing."
            + scope_text
            + " The item should be tendered before its contents are relied upon."
        )
        return DeterministicCounselRecovery(text, "preserve_document_tender_requirement", "referenced_document_unpresented")

    names = ", ".join(item.get("title", "identified dossier item") for item in resolved)
    scope = _described_document_scope(resolved)
    scope_text = f" Its recorded description concerns {scope}." if scope else " Its recorded description defines the available scope."
    text = (
        f"Your Honour, {stage_prefix} counsel for {counsel_party} notes that {names} is recorded as presented."
        + scope_text
        + " "
        "presentation alone does not establish admission or the truth of its contents, so its recorded scope remains for the Court."
    )
    return DeterministicCounselRecovery(text, "limit_document_scope", "document_scope_requires_court_assessment")


def _described_document_scope(documents: list[dict[str, str]]) -> str:
    """Summarize only categories explicitly present in the stored dossier entries."""
    combined = " ".join(
        f"{item.get('title', '')} {item.get('description', '')}" for item in documents
    ).casefold()
    scope_terms = (
        ("delivery timing", ("delivery", "deadline", "date", "arrival", "shipment")),
        ("arrival condition", ("damage", "moisture", "condition", "ingress", "quality")),
        ("affected unit identifiers", ("serial", "affected", "sensor", "unit")),
        ("monitoring information", ("temperature", "humidity", "monitoring")),
        ("claim notice", ("notice", "claim")),
        ("contract terms", ("agreement", "contract", "clause", "provision")),
    )
    matches = [label for label, markers in scope_terms if any(marker in combined for marker in markers)]
    return ", ".join(matches)


def build_deterministic_opposing_recovery(
    *,
    latest_submission: str,
    stage_index: int,
    opposing_party: str,
    agreed_facts: list[str],
    document_records: list[dict[str, str]],
) -> DeterministicCounselRecovery:
    """Create a concise procedural response without adding unverified facts or findings."""
    submission = (latest_submission or "").strip()
    lowered = submission.casefold()
    stage_name = _STAGE_NAMES.get(stage_index, "current hearing")
    stage_prefix = f"at the {stage_name} stage,"
    counsel_party = (opposing_party or "the opposing party").strip()

    document_markers = (
        "exhibit", "bill of lading", "bill of leading", "freight agreement",
        "master of trade", "delivery confirmation", "quality inspection report", "document",
    )
    if any(marker in lowered for marker in document_markers):
        return _document_recovery(submission, document_records, stage_prefix, counsel_party)

    stated_duration_value = stated_duration(submission)
    verified_duration = verified_delivery_duration(agreed_facts)
    mentions_delivery = any(marker in lowered for marker in ("deliver", "delivery", "late", "delay", "days"))
    if mentions_delivery and stated_duration_value is not None and verified_duration is not None and stated_duration_value != verified_duration:
        text = (
            f"Your Honour, {stage_prefix} the agreed case facts record a {verified_duration}-day delivery delay, "
            f"not {stated_duration_value} days; counsel for {counsel_party} asks that submissions follow the established chronology."
        )
        return DeterministicCounselRecovery(text, "correct_to_agreed_chronology", "student_duration_conflicts_with_agreed_fact")

    mentions_delivery = mentions_delivery or any(marker in lowered for marker in ("deadline", "shipment", "freight"))
    mentions_condition = any(marker in lowered for marker in ("quality", "defect", "failed test", "sensor", "damage", "moisture"))
    mentions_causation = any(marker in lowered for marker in ("causation", "caused", "cause", "because of", "resulted from"))
    mentions_remedy = any(marker in lowered for marker in ("compensation", "damages", "loss", "remedy", "payment", "refund"))
    mentions_materiality = any(marker in lowered for marker in ("materiality", "material breach", "uncured breach", "legal effect"))
    mentions_contract = any(marker in lowered for marker in ("contract", "clause", "term", "materiality", "material breach", "obligation"))

    if mentions_delivery and mentions_condition:
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} asks the party advancing the claim to identify "
            "the contractual obligation relied upon, connect the alleged delivery issue to the asserted product condition, "
            "and support any claimed loss with evidence."
        )
        return DeterministicCounselRecovery(text, "challenge_contract_causation_and_loss", "grounded_issue_coverage")

    if mentions_materiality:
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} acknowledges the recorded delivery delay but disputes "
            "that lateness alone resolves materiality; the legal effect remains for the Court to determine on the supplied record."
        )
        return DeterministicCounselRecovery(text, "dispute_materiality_without_altering_chronology", "materiality_requires_court_assessment")

    if mentions_contract:
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} asks the party relying on a contractual obligation "
            "to identify the provision and explain its application to the facts established in this hearing; the legal effect remains for the Court."
        )
        return DeterministicCounselRecovery(text, "request_contractual_basis", "contractual_basis_requires_identification")

    if mentions_remedy:
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} asks that any loss supporting the requested remedy "
            "be itemized, connected to the alleged breach, and substantiated by evidence."
        )
        return DeterministicCounselRecovery(text, "challenge_causation_and_quantum", "remedy_requires_supported_loss")

    if mentions_condition or mentions_causation:
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} asks that the source and scope of the asserted "
            "product condition be established and that any causal link to the alleged breach be supported by the record."
        )
        return DeterministicCounselRecovery(text, "challenge_factual_causation", "causation_requires_record_support")

    if mentions_delivery:
        text = (
            f"Your Honour, {stage_prefix} counsel for {counsel_party} asks the party advancing the claim to identify "
            "the delivery obligation relied upon and establish how the alleged delay supports the relief sought."
        )
        return DeterministicCounselRecovery(text, "challenge_delivery_basis", "delivery_claim_requires_contract_and_proof")

    text = (
        f"Your Honour, {stage_prefix} counsel for {counsel_party} asks that the factual or legal basis of the latest "
        "submission be identified and supported by the hearing record, leaving disputed findings to the Court."
    )
    return DeterministicCounselRecovery(text, "request_record_grounding", "submission_requires_record_support")
