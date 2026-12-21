"""Semantic behavior extraction with deterministic Courtly rubric scoring."""

from __future__ import annotations

import json
import logging
import re
import time
from collections import defaultdict
from typing import Any

from app.core.hybrid_rubric import (
    ASSESSMENT_METHOD,
    BEHAVIOUR_RUBRIC,
    BEHAVIOUR_STATUSES,
    CRITERION_TITLES,
    MIN_OBSERVABLE_BEHAVIOURS,
    MIN_OBSERVABLE_COMPONENT_WEIGHT,
    RUBRIC_VERSION,
    RubricScoringError,
    build_opportunity_map,
    score_criterion_behaviours,
)
from app.core.llm.base import LLMClient, LLMMessage
from app.core.llm.exceptions import LLMError
from app.core.scoring import CRITERION_WEIGHTS

logger = logging.getLogger(__name__)

_POSITIVE_STATES = {"demonstrated", "partially_demonstrated", "deficient"}
_NO_CITATION_STATES = {"not_demonstrated", "not_observable", "insufficient_evidence"}
_BEHAVIOUR_EVIDENCE_GATES = {
    "ACM03": re.compile(r"\b(?:oppos\w*|counsel|counterargument|other side)\b", re.IGNORECASE),
    "ACM04": re.compile(r"\b(?:because|therefore|however|evidence|agreed|supports?|shows?|establishes?)\b", re.IGNORECASE),
    "KWF03": re.compile(r"\b(?:acknowledg\w*|accept\w*|limit\w*|narrow\w*|separat\w*|withdraw\w*)\b", re.IGNORECASE),
    "KWF04": re.compile(r"\b(?:unsupported|will not defend|do not defend|cannot defend|won't defend)\b", re.IGNORECASE),
    "COM03": re.compile(
        r"\b(?:production|revenue|replacement cost|lost orders?|customers?|inventory|business disruption|"
        r"operational impact|supply chain)\b",
        re.IGNORECASE,
    ),
    "COM05": re.compile(r"\b(?:remedy|relief|compensat\w*|damages|award|recovery)\b", re.IGNORECASE),
    "CRE02": re.compile(r"\b(?:unsupported|unproved|will not allege|do not allege|cannot claim|will not claim|do not claim)\b", re.IGNORECASE),
    "ESC01": re.compile(r"\b(?:respectfully|your honour|the court)\b", re.IGNORECASE),
    "ESC02": re.compile(r"\b(?:respectfully|opposing counsel|counsel's point|answer counsel|respond to counsel)\b", re.IGNORECASE),
    "ESC03": re.compile(r"\b(?:concern|point|argument|position|explanation|weather|handover|causation)\b", re.IGNORECASE),
    "ESC04": re.compile(r"\b(?:i acknowledge|i accept|i will not|i do not|requires proof|not established)\b", re.IGNORECASE),
    "FNU02": re.compile(r"\b(?:agreed|disputed|alleged|unresolved|uncertain|separate|distinct)\b", re.IGNORECASE),
    "FNU05": re.compile(r"\b(?:caus\w*|because|result(?:ed)? from|does not establish|cannot prove|not infer)\b", re.IGNORECASE),
    "EVD01": re.compile(r"\b(?:exhibit|document|agreement|record|witness|report|invoice|confirmation)\b", re.IGNORECASE),
    "EVD03": re.compile(r"\b(?:supports?|proves?|establishes?|corroborates?|shows?)\b", re.IGNORECASE),
    "EVD04": re.compile(r"\b(?:significan\w*|matters because|supports?|proves?|establishes?|corroborates?|shows?)\b", re.IGNORECASE),
    "EVD05": re.compile(r"\b(?:limit\w*|not admitted|admission|does not establish|cannot establish|uncertain|disputed)\b", re.IGNORECASE),
}
_FACT_SENSITIVE_BEHAVIOURS = {"CRE01", "CRE02", "FNU02", "FNU05", "EVD02"}
_FACT_REQUIRED_FOR_POSITIVE = {"CRE01", "COM03", "COM04", "FNU01", "FNU02", "FNU03", "FNU04", "FNU05"}
_DEFICIENCY_REASON_MARKERS = re.compile(
    r"\b(?:contradict\w*|incorrect\w*|unsupported\w*|fabricat\w*|inconsistent\w*|false|misstat\w*|overstat\w*|contrary)\b",
    re.IGNORECASE,
)


def _fact_catalog(context: Any) -> dict[str, dict[str, str]]:
    case = getattr(context, "case", None)
    catalog: dict[str, dict[str, str]] = {}
    for field, prefix, label in (
        ("agreed_facts", "AF", "agreed"),
        ("disputed_facts", "DF", "disputed"),
    ):
        values = list(getattr(case, field, []) or []) if case else []
        for index, value in enumerate(values, start=1):
            fact_id = f"{prefix}{index:02d}"
            catalog[fact_id] = {"status": label, "text": str(value)}
    return catalog


def _response_schema(
    criterion_codes: list[str],
    evidence_ids: list[str],
    fact_ids: list[str],
    behaviours_by_criterion: dict[str, list[str]],
    *,
    require_feedback: bool,
) -> dict[str, Any]:
    behaviour_item = {
        "type": "object",
        "additionalProperties": False,
        "required": ["behaviour_id", "status", "evidence_ids", "fact_ids", "reason"],
        "properties": {
            "behaviour_id": {"type": "string", "enum": sorted({item for values in behaviours_by_criterion.values() for item in values})},
            "status": {"type": "string", "enum": sorted(BEHAVIOUR_STATUSES - {"model_unavailable", "not_observable"})},
            "evidence_ids": {
                "type": "array",
                "maxItems": 2,
                "items": {"type": "string", "enum": evidence_ids},
            },
            "fact_ids": {
                "type": "array",
                "maxItems": 4,
                "items": {"type": "string", "enum": fact_ids} if fact_ids else {"type": "string", "maxLength": 0},
            },
            "reason": {"type": "string", "minLength": 1, "maxLength": 260},
        },
    }
    criterion_properties: dict[str, Any] = {
        "criterion_code": {"type": "string", "enum": criterion_codes},
        "behaviours": {
            "type": "array",
            "minItems": 1,
            "maxItems": max(len(values) for values in behaviours_by_criterion.values()),
            "items": behaviour_item,
        },
    }
    criterion_required = ["criterion_code", "behaviours"]
    if require_feedback:
        criterion_properties["coaching_feedback"] = {"type": "string", "minLength": 1, "maxLength": 300}
        criterion_required.append("coaching_feedback")
    criterion_item = {
        "type": "object",
        "additionalProperties": False,
        "required": criterion_required,
        "properties": criterion_properties,
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["criteria"],
        "properties": {
            "criteria": {
                "type": "array",
                "minItems": len(criterion_codes),
                "maxItems": len(criterion_codes),
                "items": criterion_item,
            }
        },
    }


def _compact_context(context: Any, evidence_catalog: dict[str, str], facts: dict[str, dict[str, str]]) -> str:
    case = getattr(context, "case", None)
    session = getattr(context, "session", None)
    fact_lines = [f"{fact_id} [{fact['status']}]: {fact['text']}" for fact_id, fact in facts.items()]
    if not fact_lines:
        fact_lines = ["No structured agreed/disputed fact list was available."]
    turn_lines: list[str] = []
    for turn in list(getattr(context, "transcript", []) or []):
        speaker = str(getattr(turn, "speaker_type", "unknown")).upper().replace("_", " ")
        stage = getattr(turn, "stage_index", None)
        turn_lines.append(f"Stage {stage}: {speaker}: {str(getattr(turn, 'text', '')).strip()}")
    evidence_lines = [f"{evidence_id}: {sentence}" for evidence_id, sentence in evidence_catalog.items()]
    evidence_bundle = list(getattr(case, "evidence_bundle", []) or []) if case else []
    document_lines = [
        f"{item.id} | {item.title} | {item.date or 'date not supplied'} | "
        f"{'presented' if item.is_presented else 'not presented'} | {str(item.description)[:220]}"
        for item in evidence_bundle[:8]
    ] or ["No case-document summaries were available."]
    witness_lines = [
        f"{item.id} | {item.name} ({item.role}) | {str(item.statement_summary)[:180]}"
        for item in list(getattr(case, "witnesses", []) or [])[:4]
    ]
    positions = [str(item)[:180] for item in list(getattr(case, "party_positions", []) or [])[:3]]
    remedies = [str(item)[:180] for item in list(getattr(case, "requested_remedies", []) or [])[:3]]
    legal_issues = "; ".join(str(item) for item in (getattr(case, "legal_issues", []) or []))
    return "\n".join(
        [
            f"Case: {getattr(case, 'title', 'Unknown case')}",
            f"Student role: {getattr(session, 'student_role', 'unknown')}; current stage: {getattr(session, 'current_stage_name', 'unknown')}.",
            f"Legal issues: {legal_issues or 'not supplied'}",
            "CASE FACTS (reference IDs are factual context, never student evidence):",
            *fact_lines,
            "CASE DOCUMENT SUMMARIES (presentation is not admission):",
            *document_lines,
            "WITNESS SUMMARIES (not student evidence):",
            *(witness_lines or ["No witness summaries were available."]),
            "PARTY POSITIONS AND REMEDIES (positions, not established facts):",
            *(positions or ["No party positions supplied."]),
            *(remedies or ["No requested remedies supplied."]),
            "COURTROOM TRANSCRIPT (only STUDENT sentences may support behaviour findings):",
            *turn_lines,
            "STUDENT EVIDENCE BANK (the only allowed evidence IDs):",
            *evidence_lines,
        ]
    )


def _parse_group(
    raw: str,
    criterion_codes: list[str],
    requested_behaviours: dict[str, list[str]],
    evidence_catalog: dict[str, str],
    fact_catalog: dict[str, dict[str, str]],
    opportunity_map: dict[str, bool],
    *,
    require_feedback: bool,
) -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, str], dict[str, str]]:
    """Keep valid model findings and return only invalid behavior/feedback entries."""
    try:
        payload = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        return {}, {behaviour_id: f"Invalid JSON: {exc}" for ids in requested_behaviours.values() for behaviour_id in ids}, {}
    if not isinstance(payload, dict) or set(payload) != {"criteria"} or not isinstance(payload["criteria"], list):
        return {}, {behaviour_id: "Response must contain only the criteria array." for ids in requested_behaviours.values() for behaviour_id in ids}, {}

    errors: dict[str, str] = {}
    valid: dict[str, dict[str, dict[str, Any]]] = {code: {} for code in criterion_codes}
    feedback: dict[str, str] = {}
    entries_by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in payload["criteria"]:
        if not isinstance(entry, dict) or entry.get("criterion_code") not in criterion_codes:
            for ids in requested_behaviours.values():
                for behaviour_id in ids:
                    errors.setdefault(behaviour_id, "Unknown or malformed criterion entry.")
            continue
        entries_by_code[entry["criterion_code"]].append(entry)

    for code in criterion_codes:
        entries = entries_by_code.get(code, [])
        if len(entries) != 1:
            returned_codes = [
                entry.get("criterion_code") if isinstance(entry, dict) else None
                for entry in payload["criteria"]
            ]
            for behaviour_id in requested_behaviours[code]:
                errors[behaviour_id] = f"Missing or duplicate criterion extraction; returned codes were {returned_codes[:8]!r}."
            continue
        entry = entries[0]
        expected_fields = {"criterion_code", "behaviours", "coaching_feedback"} if require_feedback else {"criterion_code", "behaviours"}
        if set(entry) != expected_fields or not isinstance(entry.get("behaviours"), list):
            for behaviour_id in requested_behaviours[code]:
                errors[behaviour_id] = "Criterion entry has missing or extra fields; numeric model grades are forbidden."
            continue
        coaching = entry.get("coaching_feedback")
        if require_feedback and (not isinstance(coaching, str) or not coaching.strip() or len(coaching) > 300):
            for behaviour_id in requested_behaviours[code]:
                errors[behaviour_id] = "Missing or overlong criterion coaching feedback."
        elif isinstance(coaching, str):
            feedback[code] = coaching.strip()

        behaviour_entries: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in entry["behaviours"]:
            if not isinstance(item, dict) or item.get("behaviour_id") not in requested_behaviours[code]:
                continue
            behaviour_entries[item["behaviour_id"]].append(item)
        for behaviour_id in requested_behaviours[code]:
            candidates = behaviour_entries.get(behaviour_id, [])
            if len(candidates) != 1:
                errors[behaviour_id] = "Missing or duplicate behavior assessment."
                continue
            item = candidates[0]
            required = {"behaviour_id", "status", "evidence_ids", "fact_ids", "reason"}
            if set(item) != required:
                errors[behaviour_id] = "Behavior entry has missing or extra fields; do not assign numeric marks."
                continue
            status = item.get("status")
            evidence_ids = item.get("evidence_ids")
            fact_ids = item.get("fact_ids")
            reason = item.get("reason")
            if status not in BEHAVIOUR_STATUSES - {"model_unavailable", "not_observable"}:
                errors[behaviour_id] = "Unknown behavior state."
                continue
            if (
                not isinstance(evidence_ids, list)
                or len(evidence_ids) > 2
                or len(evidence_ids) != len(set(evidence_ids))
                or any(evidence_id not in evidence_catalog for evidence_id in evidence_ids)
            ):
                errors[behaviour_id] = "Evidence IDs must resolve to exact saved student sentences."
                continue
            if (
                not isinstance(fact_ids, list)
                or len(fact_ids) > 4
                or len(fact_ids) != len(set(fact_ids))
                or any(fact_id not in fact_catalog for fact_id in fact_ids)
            ):
                errors[behaviour_id] = "Fact IDs must resolve to the supplied case fact catalog."
                continue
            if not isinstance(reason, str) or not reason.strip() or len(reason) > 260:
                errors[behaviour_id] = "A concise explanation is required for every behavior decision."
                continue
            if status == "deficient" and not _DEFICIENCY_REASON_MARKERS.search(reason):
                errors[behaviour_id] = "Deficient requires an explicit contradiction, unsupported assertion, or other demonstrable error; absence is not deficiency."
                continue
            if status in _POSITIVE_STATES and not evidence_ids:
                errors[behaviour_id] = "Positive or deficient behavior findings require exact student evidence IDs."
                continue
            if status in {"demonstrated", "partially_demonstrated"} and behaviour_id in _FACT_REQUIRED_FOR_POSITIVE and not fact_ids:
                errors[behaviour_id] = "This factual behavior finding must cite canonical case fact IDs."
                continue
            if (
                status in {"demonstrated", "partially_demonstrated"}
                and behaviour_id == "FNU02"
                and (not any(item.startswith("AF") for item in fact_ids) or not any(item.startswith("DF") for item in fact_ids))
            ):
                errors[behaviour_id] = "Distinguishing agreed and disputed facts must cite both fact types."
                continue
            if (
                status in {"demonstrated", "partially_demonstrated"}
                and behaviour_id == "FNU05"
                and not any(item.startswith("DF") for item in fact_ids)
            ):
                errors[behaviour_id] = "A causal-limits finding must cite a disputed or unresolved case fact."
                continue
            if status in _NO_CITATION_STATES and evidence_ids:
                errors[behaviour_id] = "Unscored or non-demonstration states must not cite a sentence as positive evidence."
                continue
            has_opportunity = bool(opportunity_map.get(behaviour_id, False))
            if status in _POSITIVE_STATES | {"not_demonstrated", "insufficient_evidence"} and not has_opportunity:
                errors[behaviour_id] = "The frozen hearing state shows no meaningful opportunity for this behavior."
                continue
            if status == "not_observable" and has_opportunity:
                errors[behaviour_id] = "The frozen hearing state shows an opportunity; use an evidence-based behavior state."
                continue
            if status in {"not_demonstrated", "insufficient_evidence"} and not has_opportunity:
                errors[behaviour_id] = "The frozen hearing state shows no opportunity; mark this behavior not_observable."
                continue
            if behaviour_id in _FACT_SENSITIVE_BEHAVIOURS and status == "deficient" and fact_catalog and not fact_ids:
                errors[behaviour_id] = "A factual deficiency must cite one or more canonical case fact IDs."
                continue

            quotes = [evidence_catalog[evidence_id] for evidence_id in evidence_ids]
            gate = _BEHAVIOUR_EVIDENCE_GATES.get(behaviour_id)
            if status in {"demonstrated", "partially_demonstrated"} and gate and not any(gate.search(quote) for quote in quotes):
                errors[behaviour_id] = "The selected student sentence does not support the behavior described by this ID."
                continue
            if (
                status in {"demonstrated", "partially_demonstrated"}
                and behaviour_id == "ESC01"
                and all(len(quote.split()) <= 4 for quote in quotes)
            ):
                errors[behaviour_id] = "A short formal greeting alone does not establish professional courtroom language."
                continue
            if status in {"demonstrated", "partially_demonstrated"} and behaviour_id in {"CRE03", "ESC05"}:
                cited_turns = {evidence_id.split("-", 1)[0] for evidence_id in evidence_ids}
                if len(cited_turns) < 2:
                    errors[behaviour_id] = "This behavior must be supported across at least two saved student turns."
                    continue
            valid[code][behaviour_id] = {
                "behaviour_id": behaviour_id,
                "status": status,
                "evidence_ids": evidence_ids,
                "evidence_quotes": quotes,
                "fact_ids": fact_ids,
                "reason": reason.strip(),
            }
    return valid, errors, feedback


class HybridBehaviourEvaluator:
    """Extract semantic behavior states with Qwen and score them deterministically."""

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client
        self.request_count = 0
        self.model_generation_seconds = 0.0
        self.validation_seconds = 0.0

    async def _complete_json(self, messages: list[LLMMessage], schema: dict[str, Any]):
        complete_json = getattr(self.llm_client, "complete_json", None)
        started = time.perf_counter()
        if callable(complete_json):
            response = await complete_json(
                messages,
                temperature=0.0,
                max_tokens=2600,
                timeout_seconds=120.0,
                response_schema=schema,
            )
        else:
            response = await self.llm_client.complete(
                messages,
                temperature=0.0,
                max_tokens=2600,
                timeout_seconds=120.0,
            )
        self.request_count += 1
        self.model_generation_seconds += time.perf_counter() - started
        return response

    async def evaluate(
        self,
        context: Any,
        evidence_catalog: dict[str, str],
        *,
        existing_assessments: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        started = time.perf_counter()
        facts = _fact_catalog(context)
        opportunity_map = build_opportunity_map(context)
        prompt_context = _compact_context(context, evidence_catalog, facts)
        results: dict[str, dict[str, Any]] = {}
        existing_by_code = {item.get("criterion_code"): item for item in existing_assessments or []}

        for code in CRITERION_WEIGHTS:
            previous = existing_by_code.get(code)
            if (
                previous
                and previous.get("assessment_method") == ASSESSMENT_METHOD
                and previous.get("rubric_version") == RUBRIC_VERSION
                and previous.get("assessment_status") != "not_assessed"
            ):
                try:
                    breakdown = json.loads(previous.get("behaviour_breakdown_json") or "[]")
                except (TypeError, json.JSONDecodeError):
                    breakdown = []
                results[code] = {
                    "criterion_code": code,
                    "assessment_status": previous["assessment_status"],
                    "score": previous.get("score"),
                    "explanation": previous.get("explanation") or "",
                    "feedback": previous.get("feedback") or "",
                    "evidence_quote": previous.get("evidence_quote"),
                    "assessment_method": ASSESSMENT_METHOD,
                    "rubric_version": RUBRIC_VERSION,
                    "behaviour_breakdown": breakdown,
                }

        for code, specs in BEHAVIOUR_RUBRIC.items():
            if code not in results and not any(opportunity_map.get(spec.behaviour_id, False) for spec in specs):
                results[code] = self._not_observed_criterion(code)

        criterion_groups = (
            ("advocacy", ("anticipating_counter_moves", "knowing_when_not_to_fight", "radical_clarity", "empathy_self_control")),
            ("record", ("commercial_acumen", "unshakable_credibility", "fact_nuance", "evidence_handling")),
        )
        for group_name, group_codes_tuple in criterion_groups:
            group_codes = [
                code for code in group_codes_tuple
                if code not in results
                and any(opportunity_map.get(spec.behaviour_id, False) for spec in BEHAVIOUR_RUBRIC[code])
            ]
            if not group_codes:
                continue
            behaviour_ids = {
                code: [spec.behaviour_id for spec in BEHAVIOUR_RUBRIC[code] if opportunity_map.get(spec.behaviour_id, False)]
                for code in group_codes
            }
            try:
                group_results = await self._evaluate_group(
                    group_name,
                    group_codes,
                    behaviour_ids,
                    evidence_catalog,
                    facts,
                    opportunity_map,
                    prompt_context,
                )
            except (LLMError, RubricScoringError) as exc:
                logger.warning("Hybrid evaluation group %s unavailable (%s).", group_name, type(exc).__name__)
                group_results = {
                    code: self._unavailable_criterion(code, str(exc)) for code in group_codes
                }
            results.update(group_results)

        total_seconds = time.perf_counter() - started
        logger.info(
            "Hybrid evaluation complete method=%s rubric=%s requests=%s generation_seconds=%.2f validation_seconds=%.2f total_seconds=%.2f coverage=%s/8",
            ASSESSMENT_METHOD,
            RUBRIC_VERSION,
            self.request_count,
            self.model_generation_seconds,
            self.validation_seconds,
            total_seconds,
            sum(item.get("assessment_status") == "assessed" for item in results.values()),
        )
        for code in CRITERION_WEIGHTS:
            results.setdefault(code, self._unavailable_criterion(code, "No valid behavior result was returned."))
        return [results[code] for code in CRITERION_WEIGHTS]

    @staticmethod
    def _not_observed_criterion(code: str) -> dict[str, Any]:
        components = [
            {
                "behaviour_id": spec.behaviour_id,
                "title": spec.title,
                "allocation": spec.allocation,
                "status": "not_observable",
                "earned_points": None,
                "evidence_ids": [],
                "evidence_quotes": [],
                "fact_ids": [],
                "reason": "The saved hearing state supplied no meaningful opportunity for this behavior.",
                "feedback": "",
            }
            for spec in BEHAVIOUR_RUBRIC[code]
        ]
        return {
            "criterion_code": code,
            "assessment_status": "not_observed",
            "score": None,
            "explanation": "The saved hearing state did not provide a meaningful opportunity to observe this criterion.",
            "feedback": "This criterion can be assessed after the hearing presents a relevant opportunity.",
            "evidence_quote": None,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": RUBRIC_VERSION,
            "behaviour_breakdown": {
                "assessment_method": ASSESSMENT_METHOD,
                "rubric_version": RUBRIC_VERSION,
                "behaviours": components,
                "observable_behaviours": 0,
                "observable_component_weight": 0,
                "earned_component_points": 0.0,
                "minimum_behaviours_required": MIN_OBSERVABLE_BEHAVIOURS,
                "minimum_component_weight_required": MIN_OBSERVABLE_COMPONENT_WEIGHT,
                "model_unavailable_behaviours": 0,
                "inference_requests_for_group": 0,
                "model_generation_seconds_for_group": 0.0,
                "validation_seconds_for_group": 0.0,
                "validation_errors": {},
            },
        }

    async def _evaluate_group(
        self,
        group_name: str,
        criterion_codes: list[str],
        behaviour_ids: dict[str, list[str]],
        evidence_catalog: dict[str, str],
        facts: dict[str, dict[str, str]],
        opportunity_map: dict[str, bool],
        prompt_context: str,
    ) -> dict[str, dict[str, Any]]:
        requests_before = self.request_count
        generation_before = self.model_generation_seconds
        validation_before = self.validation_seconds
        fact_text = "\n".join(f"{key}: [{value['status']}] {value['text']}" for key, value in facts.items()) or "No canonical case facts supplied."
        rubric_lines = [
            f"- {spec.behaviour_id} ({spec.allocation} of 100 component points): {spec.title}. {spec.description}"
            for code in criterion_codes
            for spec in BEHAVIOUR_RUBRIC[code]
        ]
        requested = {code: list(ids) for code, ids in behaviour_ids.items()}
        schema = _response_schema(criterion_codes, list(evidence_catalog), list(facts), requested, require_feedback=True)
        messages = [
            LLMMessage(
                role="system",
                content=(
                    "You are Courtly's semantic behavior assessor. You identify what the Student Advocate actually demonstrated; "
                    "you do not assign scores, percentages, points, pass/fail, or academic eligibility. Python owns all numerical scoring. "
                    "Only exact saved Student Advocate evidence IDs may support positive or deficient behavior findings. Opposing Counsel, "
                    "Judge, witness, case files, and exhibits are contextual inputs, not student evidence. Do not infer admissions from "
                    "presentation. Distinguish demonstrated, partially_demonstrated, deficient, not_demonstrated, not_observable, and "
                    "insufficient_evidence. Use not_demonstrated only when a genuine opportunity existed; Python verifies that from saved "
                    "turn and case state. Use not_observable when that stage/state supplied no meaningful opportunity. Use insufficient_evidence "
                    "when there was an opportunity but saved student evidence cannot support a conclusion. Deficient requires an exact sentence "
                    "showing the weakness. Do not reward participation, long speech, legal terminology, politeness alone, exhibit naming alone, "
                    "or the absence of errors. Do not score emotion, personality, confidence, or appearance. Use fact IDs only from the supplied "
                    "canonical case fact list. Return one compact JSON object with exactly the requested behavior IDs."
                ),
            ),
            LLMMessage(
                role="user",
                content=(
                    f"Assess these {len(criterion_codes)} rubric criteria and their behavior IDs for group {group_name}.\n"
                    "Use only these exact canonical criterion_code values; one criteria entry is required for every line below:\n"
                    + "\n".join(f"- criterion_code={code}: {CRITERION_TITLES[code]}" for code in criterion_codes)
                    + "\n\n"
                    "Python confirmed a meaningful saved-transcript opportunity for each requested behavior ID. Do not use not_observable.\n"
                    f"BEHAVIOURS AND INTERNAL ALLOCATIONS (not official criterion weights):\n{chr(10).join(rubric_lines)}\n\n"
                    f"CANONICAL CASE FACTS:\n{fact_text}\n\n"
                    f"SAVED HEARING CONTEXT AND STUDENT EVIDENCE BANK:\n{prompt_context}\n\n"
                    "For each behavior return behaviour_id, status, evidence_ids, fact_ids, and a concise reason. For positive or deficient "
                    "findings cite 1–2 exact student evidence IDs. For not_demonstrated, not_observable, or insufficient_evidence use an empty "
                    "evidence_ids array and explain why. Return one short coaching_feedback sentence per criterion. The response must not contain "
                    "a score, marks, point total, percentage, or criterion score."
                ),
            ),
        ]
        response = await self._complete_json(messages, schema)
        validation_started = time.perf_counter()
        parsed, invalid, feedback = _parse_group(
            response.text,
            criterion_codes,
            requested,
            evidence_catalog,
            facts,
            opportunity_map,
            require_feedback=True,
        )
        self.validation_seconds += time.perf_counter() - validation_started
        initial_invalid = dict(invalid)

        if invalid:
            logger.warning(
                "Hybrid group %s has %s invalid behavior components; validation=%s; preserving valid entries and repairing only affected IDs.",
                group_name,
                len(initial_invalid),
                initial_invalid,
            )
            repair_by_criterion: dict[str, list[str]] = {code: [] for code in criterion_codes}
            for code, ids in requested.items():
                repair_by_criterion[code] = [behaviour_id for behaviour_id in ids if behaviour_id in invalid]
            repair_by_criterion = {code: ids for code, ids in repair_by_criterion.items() if ids}
            repair_schema = _response_schema(
                list(repair_by_criterion),
                list(evidence_catalog),
                list(facts),
                repair_by_criterion,
                require_feedback=False,
            )
            repair_ids = ", ".join(invalid)
            repair_rubric_lines = [
                f"- {spec.behaviour_id}: {spec.title}. {spec.description}"
                for code in repair_by_criterion
                for spec in BEHAVIOUR_RUBRIC[code]
                if spec.behaviour_id in invalid
            ]
            repair_criterion_lines = [
                f"- criterion_code={code}: {CRITERION_TITLES[code]}"
                for code in repair_by_criterion
            ]
            repair_messages = [
                LLMMessage(
                    role="system",
                    content=(
                        "Repair only the specified invalid behavior assessments. Do not return scores or rewrite valid behavior IDs. "
                        "Use only saved Student Advocate sentences as evidence; case facts are context, not student evidence."
                    ),
                ),
                LLMMessage(
                    role="user",
                    content=(
                        f"Repair only these behavior IDs: {repair_ids}.\nValidation findings: "
                        + "; ".join(f"{key}: {value}" for key, value in invalid.items())
                        + "\nCANONICAL CRITERION CODES:\n"
                        + "\n".join(repair_criterion_lines)
                        + "\nBEHAVIOR DEFINITIONS:\n"
                        + "\n".join(repair_rubric_lines)
                        + "\nCANONICAL FACT IDS:\n"
                        + fact_text
                        + "\nSTUDENT EVIDENCE IDs AND EXACT SENTENCES:\n"
                        + "\n".join(f"{evidence_id}: {sentence}" for evidence_id, sentence in evidence_catalog.items())
                        + "\nSAVED HEARING CONTEXT:\n"
                        + prompt_context
                    ),
                ),
            ]
            try:
                repaired = await self._complete_json(repair_messages, repair_schema)
                repair_validation_started = time.perf_counter()
                repaired_behaviours, remaining, _repair_feedback = _parse_group(
                    repaired.text,
                    list(repair_by_criterion),
                    repair_by_criterion,
                    evidence_catalog,
                    facts,
                    opportunity_map,
                    require_feedback=False,
                )
                self.validation_seconds += time.perf_counter() - repair_validation_started
                for code, observations in repaired_behaviours.items():
                    parsed.setdefault(code, {}).update(observations)
                invalid = remaining
            except LLMError as exc:
                logger.warning("Hybrid behavior repair unavailable (%s).", type(exc).__name__)

        result: dict[str, dict[str, Any]] = {}
        for code in criterion_codes:
            components = list(parsed.get(code, {}).values())
            components.extend(
                {
                    "behaviour_id": spec.behaviour_id,
                    "status": "not_observable",
                    "evidence_ids": [],
                    "evidence_quotes": [],
                    "fact_ids": [],
                    "reason": "The saved hearing state supplied no meaningful opportunity for this behavior.",
                }
                for spec in BEHAVIOUR_RUBRIC[code]
                if not opportunity_map.get(spec.behaviour_id, False)
            )
            if not feedback.get(code):
                feedback[code] = "Use the saved record to support each point and identify what the evidence does not establish."
            scored = score_criterion_behaviours(code, components, opportunity_map)
            primary_quote = next(
                (
                    quote
                    for component in scored["behaviours"]
                    if component["status"] in {"demonstrated", "partially_demonstrated"}
                    for quote in component["evidence_quotes"]
                ),
                None,
            )
            if scored["assessment_status"] == "assessed":
                explanation = (
                    f"Deterministic {RUBRIC_VERSION} behavior score: {scored['earned_component_points']:.1f} of "
                    f"{scored['observable_component_weight']} observable component points across "
                    f"{scored['observable_behaviours']} behavior components. The model identified behavior states and evidence; "
                    "Python applied the published component allocations."
                )
            elif scored["assessment_status"] == "not_observed":
                explanation = "The saved hearing state did not provide a meaningful opportunity to observe this criterion."
            elif scored["assessment_status"] == "not_assessed":
                explanation = "The model behavior assessment was unavailable after one bounded component repair; no numeric score was assigned."
            else:
                explanation = (
                    f"Only {scored['observable_behaviours']} of five behavior components and "
                    f"{scored['observable_component_weight']} of 100 component points were sufficiently observable; "
                    "the minimum evidence requirement was not met, so no numeric score was assigned."
                )
            breakdown = {
                "assessment_method": ASSESSMENT_METHOD,
                "rubric_version": RUBRIC_VERSION,
                "behaviours": scored["behaviours"],
                "observable_behaviours": scored["observable_behaviours"],
                "observable_component_weight": scored["observable_component_weight"],
                "earned_component_points": scored["earned_component_points"],
                "minimum_behaviours_required": scored["minimum_behaviours_required"],
                "minimum_component_weight_required": scored["minimum_component_weight_required"],
                "model_unavailable_behaviours": scored["model_unavailable_behaviours"],
                "validation_errors": {
                    behaviour_id: reason for behaviour_id, reason in invalid.items()
                    if behaviour_id in {item.behaviour_id for item in BEHAVIOUR_RUBRIC[code]}
                },
                "inference_requests_for_group": self.request_count - requests_before,
                "model_generation_seconds_for_group": round(self.model_generation_seconds - generation_before, 3),
                "validation_seconds_for_group": round(self.validation_seconds - validation_before, 3),
            }
            result[code] = {
                "criterion_code": code,
                "assessment_status": scored["assessment_status"],
                "score": scored["score"],
                "explanation": explanation,
                "feedback": feedback[code],
                "evidence_quote": primary_quote,
                "assessment_method": ASSESSMENT_METHOD,
                "rubric_version": RUBRIC_VERSION,
                "behaviour_breakdown": breakdown,
            }
        return result

    @staticmethod
    def _unavailable_criterion(code: str, reason: str) -> dict[str, Any]:
        return {
            "criterion_code": code,
            "assessment_status": "not_assessed",
            "score": None,
            "explanation": f"Hybrid model assessment unavailable: {reason[:220]}",
            "feedback": "Retry the assessment when the evaluator is available.",
            "evidence_quote": None,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": RUBRIC_VERSION,
            "behaviour_breakdown": [],
        }
