"""Integration layer for the dedicated fine-tuned 7B *criterion-classification* evaluator.

The fine-tuned Qwen2.5-7B evaluator (Phase 8/9 research) was trained on a
**different contract** from the existing :class:`HybridBehaviourEvaluator`:

* The hybrid evaluator asks the model for *behaviour-level* states (five behaviours
  per criterion, 40 in total) and scores them with a deterministic Python rubric.
* The 7B pilot was trained to emit one *criterion-level* ``classification`` per
  criterion (8 total), drawn from a fixed four-label vocabulary, together with
  evidence reference identifiers and a short rationale.

These two contracts are **not interchangeable**, so the 7B output cannot be fed
to :func:`score_criterion_behaviours`. This module provides the appropriate,
explicit adapter: it prompts the evaluator with the exact trained per-criterion
contract, validates the structured output strictly, verifies that cited evidence
identifiers are offered references (identifier grounding, matching the pilot's
``submitted_reference_validity`` metric), and maps each categorical classification
onto the official 1-100 criterion scale through a **deterministic, server-owned**
table. The model never emits a number — Python owns all numeric scoring, exactly
as in the hybrid path.

The eight advocacy criteria and their official ``CRITERION_WEIGHTS`` are left
completely unchanged; this module only produces per-criterion assessment rows in
the same shape the rest of the pipeline already persists and renders.

This mode is inert by default (``EVALUATOR_MODE='legacy'``). It is selected only
when ``EVALUATOR_MODE='criterion_7b'`` and must not be enabled in production until
the Phase 9 acceptance tests pass against a genuinely deployed 7B endpoint.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.core.llm.base import LLMClient, LLMMessage
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMTimeoutError,
)
from app.core.scoring import CRITERION_WEIGHTS

logger = logging.getLogger(__name__)

# Provenance recorded on every row this evaluator produces. Both fit the DB
# columns (assessment_method VARCHAR(40), rubric_version VARCHAR(100)).
ASSESSMENT_METHOD = "criterion_classification_7b"
CONTRACT_VERSION = "criterion-7b-1.0"

# The four classification labels the 7B evaluator was trained to emit, verified
# against the recovered ``adapter_nf4_raw.jsonl`` and ``comparison.json`` artifacts.
CLASSIFICATION_LABELS = (
    "demonstrated_correctly",
    "partially_demonstrated",
    "demonstrated_incorrectly",
    "not_observed",
)

# Deterministic, SERVER-OWNED mapping from the model's categorical classification
# onto the official 1-100 criterion scale (pass threshold 85, minimum 40). The
# model emits NO numbers; these provisional category anchors are owned by Python
# and documented so a reviewer can calibrate them. ``not_observed`` abstains with
# no score (honest partial assessment), never a zero.
#
# PROVISIONAL: these anchors are deliberately coarse. They MUST be calibrated
# against real graded hearings (Phase 9 Task 6 acceptance testing) before this
# mode is trusted for production marking.
CLASSIFICATION_SCORE = {
    "demonstrated_correctly": 90.0,
    "partially_demonstrated": 55.0,
    "demonstrated_incorrectly": 15.0,
    "not_observed": None,
}
CLASSIFICATION_STATUS = {
    "demonstrated_correctly": "assessed",
    "partially_demonstrated": "assessed",
    "demonstrated_incorrectly": "assessed",
    "not_observed": "not_observed",
}

# The 7B training data used ``empathy_and_self_control``; the Courtly scoring
# contract uses ``empathy_self_control``. Translate in both directions so the
# model sees the code it was trained on while results carry the canonical code.
_SYSTEM_TO_TRAINED = {"empathy_self_control": "empathy_and_self_control"}
_TRAINED_TO_SYSTEM = {value: key for key, value in _SYSTEM_TO_TRAINED.items()}

CRITERION_TITLES = {
    "anticipating_counter_moves": "Anticipating Counter Moves",
    "knowing_when_not_to_fight": "Knowing When Not to Fight",
    "radical_clarity": "Radical Clarity",
    "commercial_acumen": "Commercial Acumen",
    "unshakable_credibility": "Unshakable Credibility",
    "empathy_self_control": "Empathy and Self Control",
    "fact_nuance": "Fact Nuance",
    "evidence_handling": "Evidence Handling",
}

# Short, observable-behaviour rubric definitions used ONLY to build deterministic,
# rule-generated explanations in the assisted mode. They are authored rubric text,
# not model output, and are clearly labelled as rule-generated where used.
CRITERION_RUBRIC = {
    "anticipating_counter_moves": "anticipate the opponent's likely arguments and pre-empt or answer them",
    "knowing_when_not_to_fight": "concede or decline weak points and concentrate on what the evidence supports",
    "radical_clarity": "state the issue, position and relief sought in plain, well-structured terms",
    "commercial_acumen": "engage with the commercial substance, figures and practical consequences of the dispute",
    "unshakable_credibility": "make accurate, measured submissions that do not overstate the record",
    "empathy_self_control": "maintain a composed, professional and courteous manner before the court",
    "fact_nuance": "handle the facts precisely, distinguishing agreed matters from genuinely disputed ones",
    "evidence_handling": "tie submissions to specific documents or evidence and respect admissibility",
}

# Lower-cased keyword cues for DETERMINISTIC candidate-evidence selection in the
# assisted mode (used only when the 7B selected no valid student evidence of its
# own). Selecting a real student turn by rule is transparent and is recorded as
# rule_selected provenance; it never invents evidence.
CRITERION_KEYWORDS = {
    "anticipating_counter_moves": ("opposing", "counter", "anticipat", "respond", "rebut", "put it to", "challenge", "defend", "objection"),
    "knowing_when_not_to_fight": ("concede", "accept", "acknowledge", "limit", "not rely", "do not", "not overstate", "withdraw", "i accept"),
    "radical_clarity": ("issue", "position", "claim", "relief", "submit", "contend", "in short", "first", "second", "respectfully"),
    "commercial_acumen": ("loss", "cost", "pkr", "price", "margin", "commercial", "damages", "value", "payment", "business", "mitigat"),
    "unshakable_credibility": ("record", "evidence", "proven", "establish", "on the evidence", "document", "dated", "not overstate"),
    "empathy_self_control": ("respectfully", "court", "my lord", "madam", "with respect", "grateful", "apolog", "please"),
    "fact_nuance": ("agreed", "disputed", "fact", "date", "whether", "distinguish", "timeline", "chronolog", "late"),
    "evidence_handling": ("document", "exhibit", "evidence", "record", "tender", "admit", "proof", "invoice", "log", "certificate", "bill of lading"),
}

# Known degenerate/boilerplate rationale templates observed from the fine-tuned 7B
# (confirmed in its own benchmark artifact). When the model's free-form rationale
# matches one of these, the assisted mode does NOT rely on it for the explanation.
_BOILERPLATE_RATIONALES = (
    "the student demonstrates the target behavior in context",
    "the student addresses the behavior incompletely",
    "the student demonstrates the target behaviour in context",
    "the student does not demonstrate the target behavior",
    "the student demonstrates the behavior incorrectly",
)

_REQUIRED_KEYS = frozenset(
    {"classification", "student_turn_refs", "document_refs", "case_fact_refs", "rationale"}
)
_MAX_RATIONALE = 600


def _is_boilerplate_rationale(text: str) -> bool:
    """True if the model's rationale is a known generic template (not grounded)."""
    normalised = " ".join((text or "").lower().split()).rstrip(".")
    return any(normalised == marker or marker in normalised for marker in _BOILERPLATE_RATIONALES)


def rule_select_student_evidence(system_code: str, catalog: dict[str, dict[str, str]]) -> list[str]:
    """Deterministically pick the most relevant student turn ref(s) for a criterion.

    Scores each offered student turn by keyword cues for the criterion and returns
    the single best match (earliest on a tie). Returns an empty list only when no
    student turns are offered at all. This selects REAL student sentences by rule;
    it never invents evidence, and callers record it as rule_selected provenance.
    """
    student = catalog.get("student_turn_refs", {})
    if not student:
        return []
    cues = CRITERION_KEYWORDS.get(system_code, ())
    best_ref = None
    best_score = -1
    for index, (ref, text) in enumerate(student.items()):
        lowered = (text or "").lower()
        score = sum(lowered.count(cue) for cue in cues)
        # Prefer higher keyword score; on a tie keep the earliest (lower index).
        if score > best_score:
            best_score = score
            best_ref = ref
    # If nothing matched any cue, fall back to the first (earliest) student turn.
    if best_ref is None or best_score <= 0:
        best_ref = next(iter(student))
    return [best_ref]

# Conservative upper bound on the assembled evidence context (characters) offered
# to the evaluator for one criterion. A hearing larger than this is refused
# fail-closed (every criterion -> not_assessed with an explicit reason) rather
# than risk the model silently truncating and scoring on partial evidence. This
# is deliberately generous (normal hearings pass) and documented as adjustable.
MAX_EVIDENCE_CONTEXT_CHARS = 24000


class CriterionContractError(ValueError):
    """The model response violated the trained criterion-classification contract."""


def _loads_first_json_object(raw: str) -> Any:
    """Parse the response as JSON, tolerating leading/trailing prose only.

    A free-generation endpoint (no server-side constrained decoding) sometimes
    emits the required JSON object followed by a trailing sentence, which strict
    ``json.loads`` rejects as "Extra data". This decodes the first complete,
    balanced JSON object and ignores surrounding text. It does NOT relax any
    structural check: the parsed object is still held to the exact-keys, evidence
    grounding and abstention rules in :func:`validate_classification`. Anything
    that is not a recoverable JSON object still raises ``CriterionContractError``.
    """
    text = (raw or "").strip()
    try:
        return json.loads(text)
    except (TypeError, json.JSONDecodeError):
        pass
    start = text.find("{")
    if start == -1:
        raise CriterionContractError("Response contained no JSON object.")
    try:
        obj, _end = json.JSONDecoder().raw_decode(text[start:])
    except (ValueError, json.JSONDecodeError) as exc:
        raise CriterionContractError(f"Response was not valid JSON: {exc}") from exc
    return obj


def _trained_code(system_code: str) -> str:
    return _SYSTEM_TO_TRAINED.get(system_code, system_code)


def _system_code(trained_code: str) -> str:
    return _TRAINED_TO_SYSTEM.get(trained_code, trained_code)


def build_reference_catalog(context: Any) -> dict[str, dict[str, str]]:
    """Derive the offered evidence references the 7B contract cites.

    Returns three ordered maps keyed by the trained identifier scheme:
    ``student_turn_refs`` -> S1..Sn (saved Student Advocate sentences),
    ``document_refs`` -> D1..Dn (case documents/exhibits),
    ``case_fact_refs`` -> F1..Fn (agreed then disputed case facts).
    Only identifiers present here may be cited; anything else is a contract
    violation, mirroring the pilot's identifier-validity check.
    """
    student: dict[str, str] = {}
    turns = list(getattr(context, "transcript", []) or [])
    index = 0
    for turn in turns:
        if getattr(turn, "speaker_type", "") != "learner":
            continue
        text = str(getattr(turn, "text", "") or "").strip()
        if not text:
            continue
        index += 1
        student[f"S{index}"] = text

    documents: dict[str, str] = {}
    case = getattr(context, "case", None)
    bundle = list(getattr(case, "evidence_bundle", []) or []) if case else []
    for doc_index, item in enumerate(bundle, start=1):
        title = str(getattr(item, "title", "") or "").strip()
        description = str(getattr(item, "description", "") or "").strip()
        documents[f"D{doc_index}"] = (f"{title}: {description}" if title else description)[:220]

    facts: dict[str, str] = {}
    fact_index = 0
    if case:
        for value in list(getattr(case, "agreed_facts", []) or []):
            fact_index += 1
            facts[f"F{fact_index}"] = f"[agreed] {str(value).strip()}"
        for value in list(getattr(case, "disputed_facts", []) or []):
            fact_index += 1
            facts[f"F{fact_index}"] = f"[disputed] {str(value).strip()}"

    return {"student_turn_refs": student, "document_refs": documents, "case_fact_refs": facts}


def bound_reference_catalog(
    catalog: dict[str, dict[str, str]],
    budget: int = MAX_EVIDENCE_CONTEXT_CHARS,
) -> tuple[dict[str, dict[str, str]], dict[str, list[str]]]:
    """Deterministically keep as many references as fit within ``budget`` characters.

    Order is preserved and student turns are prioritised (primary evidence), then
    documents, then case facts. Returns ``(bounded, omitted)`` so any set-aside
    identifier is reported explicitly rather than silently dropped. A normal-length
    hearing (total under budget) is returned unchanged with no omissions, so this
    never refuses an ordinary hearing.
    """
    bounded: dict[str, dict[str, str]] = {key: {} for key in catalog}
    omitted: dict[str, list[str]] = {key: [] for key in catalog}
    used = 0
    for group in ("student_turn_refs", "document_refs", "case_fact_refs"):
        for ref, text in catalog.get(group, {}).items():
            if used + len(text) <= budget:
                bounded[group][ref] = text
                used += len(text)
            else:
                omitted[group].append(ref)
    return bounded, omitted


def _criterion_schema(
    student_refs: list[str],
    document_refs: list[str],
    case_fact_refs: list[str],
) -> dict[str, Any]:
    """Strict structured-output schema for a single criterion classification."""

    def _ref_array(ids: list[str]) -> dict[str, Any]:
        item = {"type": "string", "enum": ids} if ids else {"type": "string", "maxLength": 0}
        return {"type": "array", "items": item, "maxItems": 6}

    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["classification", "student_turn_refs", "document_refs", "case_fact_refs", "rationale"],
        "properties": {
            "classification": {"type": "string", "enum": list(CLASSIFICATION_LABELS)},
            "student_turn_refs": _ref_array(student_refs),
            "document_refs": _ref_array(document_refs),
            "case_fact_refs": _ref_array(case_fact_refs),
            "rationale": {"type": "string", "minLength": 1, "maxLength": _MAX_RATIONALE},
        },
    }


def validate_classification(
    raw: str,
    catalog: dict[str, dict[str, str]],
    *,
    require_student_evidence: bool = True,
) -> dict[str, Any]:
    """Parse and strictly validate one trained criterion-classification object.

    Raises :class:`CriterionContractError` on any contract violation. Evidence
    references are verified to be offered identifiers (identifier grounding);
    references outside the catalog are rejected rather than silently dropped.

    ``require_student_evidence`` (default ``True``) keeps the strict contract used
    by the ``criterion_7b`` mode: a demonstrated/partial/incorrect classification
    must cite at least one student turn or the whole criterion is rejected. The
    ``criterion_7b_assisted`` mode passes ``False`` so that a classification with
    no model-selected student evidence is not thrown away — the caller then
    deterministically rule-selects candidate evidence and records the provenance,
    rather than abstaining on the entire criterion.
    """
    payload = _loads_first_json_object(raw)
    if not isinstance(payload, dict):
        raise CriterionContractError("Response must be a single JSON object.")
    if set(payload) != _REQUIRED_KEYS:
        raise CriterionContractError(
            f"Response keys must be exactly {sorted(_REQUIRED_KEYS)}; got {sorted(payload)}."
        )
    classification = payload["classification"]
    if classification not in CLASSIFICATION_LABELS:
        raise CriterionContractError(f"Unknown classification {classification!r}.")
    rationale = payload["rationale"]
    if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > _MAX_RATIONALE:
        raise CriterionContractError("A non-empty rationale within the length limit is required.")

    validated_refs: dict[str, list[str]] = {}
    for key in ("student_turn_refs", "document_refs", "case_fact_refs"):
        refs = payload[key]
        offered = catalog[key]
        if not isinstance(refs, list) or any(not isinstance(item, str) for item in refs):
            raise CriterionContractError(f"{key} must be a list of reference identifier strings.")
        if len(refs) != len(set(refs)):
            raise CriterionContractError(f"{key} must not repeat a reference identifier.")
        invalid = [item for item in refs if item not in offered]
        if invalid:
            raise CriterionContractError(f"{key} cites unavailable identifiers {invalid!r}.")
        validated_refs[key] = refs

    # Abstention must be clean: an unobserved criterion cites nothing.
    if classification == "not_observed" and any(validated_refs.values()):
        raise CriterionContractError("An unobserved criterion must not cite any evidence reference.")
    # A positive/negative judgement must rest on at least one student sentence.
    if require_student_evidence and classification != "not_observed" and not validated_refs["student_turn_refs"]:
        raise CriterionContractError(
            "A demonstrated/partial/incorrect classification must cite at least one student_turn_ref."
        )
    return {"classification": classification, "rationale": rationale.strip(), **validated_refs}


class CriterionClassificationEvaluator:
    """Drive the fine-tuned 7B evaluator under its trained per-criterion contract."""

    def __init__(self, llm_client: LLMClient, *, assisted: bool = False):
        self.llm_client = llm_client
        # Assisted mode (criterion_7b_assisted): preserve the genuine 7B
        # classification, but validate/rule-select evidence deterministically and
        # replace repetitive/boilerplate model rationales with rule-generated,
        # evidence-grounded explanations. Default False keeps the strict
        # criterion_7b behaviour (and its tests) unchanged.
        self.assisted = assisted
        self.request_count = 0
        self.model_generation_seconds = 0.0

    async def _complete_json(self, messages: list[LLMMessage], schema: dict[str, Any]) -> Any:
        complete_json = getattr(self.llm_client, "complete_json", None)
        # A lazily-loaded local 7B pays its model-load cost on the first call, which
        # can exceed the old hardcoded 120s on a CPU/low-VRAM host and time out the
        # opening criterion. Use the configured (generous) per-request bound.
        try:
            from app.core.config import get_settings

            request_timeout = float(get_settings().EVALUATOR_REQUEST_TIMEOUT_SECONDS)
        except Exception:  # pragma: no cover - fall back to a safe generous bound
            request_timeout = 300.0
        started = time.perf_counter()
        if callable(complete_json):
            response = await complete_json(
                messages,
                temperature=0.0,
                max_tokens=512,
                timeout_seconds=request_timeout,
                response_schema=schema,
            )
        else:
            response = await self.llm_client.complete(
                messages,
                temperature=0.0,
                max_tokens=512,
                timeout_seconds=request_timeout,
            )
        self.request_count += 1
        self.model_generation_seconds += time.perf_counter() - started
        return response

    @staticmethod
    def _prompt(system_code: str, catalog: dict[str, dict[str, str]]) -> list[LLMMessage]:
        trained_code = _trained_code(system_code)
        title = CRITERION_TITLES[system_code]

        def _block(label: str, refs: dict[str, str]) -> str:
            if not refs:
                return f"{label}: none available."
            return label + "\n" + "\n".join(f"{ref}: {text}" for ref, text in refs.items())

        context_text = "\n\n".join(
            [
                _block("STUDENT ADVOCATE SENTENCES (the only evidence of what the student did; cite as student_turn_refs):", catalog["student_turn_refs"]),
                _block("CASE DOCUMENTS (context, not student evidence; cite as document_refs):", catalog["document_refs"]),
                _block("CASE FACTS (context, not student evidence; cite as case_fact_refs):", catalog["case_fact_refs"]),
            ]
        )
        system = (
            "You are Courtly's dedicated legal-advocacy evaluator. Assess ONLY the single legal "
            "advocacy criterion named below, using only the saved record supplied. Return exactly one "
            "JSON object with the keys classification, student_turn_refs, document_refs, case_fact_refs, "
            "and rationale. classification must be one of: demonstrated_correctly, partially_demonstrated, "
            "demonstrated_incorrectly, not_observed. Cite only the reference identifiers offered; never "
            "invent an identifier or quote. Use not_observed when the saved record gave no genuine "
            "opportunity for this criterion, and cite nothing. Judge only observable legal advocacy from "
            "the student's own sentences: do not infer honesty, personality, internal emotions, confidence, "
            "or overall legal competence, and do not assign any number, mark, percentage, or score."
        )
        user = (
            f"CRITERION: {trained_code} ({title}).\n\n"
            f"{context_text}\n\n"
            "Return the single JSON classification object for this criterion now."
        )
        return [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user)]

    def _assessed_row(
        self,
        system_code: str,
        validated: dict[str, Any],
        catalog: dict[str, dict[str, str]],
        *,
        model_label: str,
        omitted: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        classification = validated["classification"]
        score = CLASSIFICATION_SCORE[classification]
        status = CLASSIFICATION_STATUS[classification]
        student_refs = validated["student_turn_refs"]
        evidence_quote = catalog["student_turn_refs"].get(student_refs[0]) if student_refs else None
        omitted = {key: vals for key, vals in (omitted or {}).items() if vals}
        bounded_note = ""
        if omitted:
            total = sum(len(vals) for vals in omitted.values())
            bounded_note = (
                f" Note: {total} lower-priority reference(s) were set aside to fit the evaluator's "
                f"context budget and were not shown to the model: {omitted}."
            )
        explanation = (
            f"7B evaluator classification: {classification}. {validated['rationale']} "
            f"(Deterministic server-owned anchor: {classification} -> "
            f"{'no score (abstained)' if score is None else f'{score:.0f}/100'}; "
            f"official weight {CRITERION_WEIGHTS[system_code]} unchanged.){bounded_note}"
        )
        breakdown = {
            "assessment_method": ASSESSMENT_METHOD,
            "contract_version": CONTRACT_VERSION,
            "model": model_label,
            "classification": classification,
            "classification_score_anchor": score,
            "student_turn_refs": student_refs,
            "document_refs": validated["document_refs"],
            "case_fact_refs": validated["case_fact_refs"],
            "rationale": validated["rationale"],
            "score_owner": "deterministic_server_mapping",
            "evidence_bounded": bool(omitted),
            "omitted_refs": omitted,
        }
        return {
            "criterion_code": system_code,
            "assessment_status": status,
            "score": score,
            "explanation": explanation,
            "feedback": validated["rationale"],
            "evidence_quote": evidence_quote,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": CONTRACT_VERSION,
            "behaviour_breakdown": breakdown,
        }

    _CLASSIFICATION_FINDING = {
        "demonstrated_correctly": "demonstrated",
        "partially_demonstrated": "partially demonstrated (done, but only in part)",
        "demonstrated_incorrectly": "attempted but handled incorrectly",
    }

    def _assisted_row(
        self,
        system_code: str,
        validated: dict[str, Any],
        catalog: dict[str, dict[str, str]],
        *,
        model_label: str,
    ) -> dict[str, Any]:
        """Combined row: 7B classification + deterministic, validated, rule-explained.

        The CLASSIFICATION is the model's genuine inference (preserved). The SCORE
        is the deterministic server-owned anchor. The EVIDENCE is the model's
        validated selection when present, otherwise a rule-selected real student
        turn (provenance recorded). The EXPLANATION is rule-generated from the
        rubric + the validated evidence; the model's own free-form rationale is
        stored separately and flagged when it is boilerplate, and is never relied
        on for the explanation. Nothing is fabricated.
        """
        classification = validated["classification"]
        score = CLASSIFICATION_SCORE[classification]
        status = CLASSIFICATION_STATUS[classification]
        model_rationale = validated.get("rationale", "")
        rationale_is_boilerplate = _is_boilerplate_rationale(model_rationale)
        rubric = CRITERION_RUBRIC.get(system_code, "demonstrated the criterion behaviour")
        title = CRITERION_TITLES[system_code]

        if classification == "not_observed":
            explanation = (
                f"[Rule-generated] {title}: the evaluator found no genuine opportunity to demonstrate this "
                f"criterion in the saved submissions, so it is not scored (honest abstention)."
            )
            breakdown = {
                "assessment_method": ASSESSMENT_METHOD,
                "contract_version": CONTRACT_VERSION,
                "evaluation_variant": "criterion_7b_assisted",
                "model": model_label,
                "classification": classification,
                "classification_score_anchor": score,
                "student_turn_refs": [],
                "evidence_provenance": "none_abstained",
                "model_rationale": model_rationale,
                "model_rationale_is_boilerplate": rationale_is_boilerplate,
                "explanation_provenance": "rule_generated",
                "classification_provenance": "fine_tuned_7b",
                "score_owner": "deterministic_server_mapping",
            }
            return {
                "criterion_code": system_code,
                "assessment_status": status,
                "score": score,
                "explanation": explanation,
                "feedback": "No scored finding: create a genuine opportunity to demonstrate this criterion to be assessed on it.",
                "evidence_quote": None,
                "assessment_method": ASSESSMENT_METHOD,
                "rubric_version": CONTRACT_VERSION,
                "behaviour_breakdown": breakdown,
            }

        # Prefer the model's validated student evidence; otherwise rule-select a
        # real student turn. If no student turns exist at all, the criterion cannot
        # be grounded and is honestly left not_assessed (contributes to a partial
        # report, never a fabricated score).
        model_refs = list(validated.get("student_turn_refs") or [])
        if model_refs:
            evidence_refs = model_refs
            evidence_provenance = "model_selected"
        else:
            evidence_refs = rule_select_student_evidence(system_code, catalog)
            evidence_provenance = "rule_selected"
        if not evidence_refs:
            return {
                "criterion_code": system_code,
                "assessment_status": "insufficient_evidence",
                "score": None,
                "explanation": (
                    "The saved hearing has no student submission that can ground this criterion. "
                    "No score was assigned."
                ),
                "feedback": "Submit an advocacy response with relevant reasoning and record references to assess this criterion.",
                "evidence_quote": None,
                "assessment_method": ASSESSMENT_METHOD,
                "rubric_version": CONTRACT_VERSION,
                "behaviour_breakdown": {
                    "assessment_method": ASSESSMENT_METHOD,
                    "contract_version": CONTRACT_VERSION,
                    "model": model_label,
                    "failure_category": "insufficient_student_evidence",
                    "score_owner": "deterministic_server_mapping",
                },
            }
        evidence_quote = catalog["student_turn_refs"].get(evidence_refs[0])
        finding = self._CLASSIFICATION_FINDING[classification]
        score_text = "no score (abstained)" if score is None else f"{score:.0f}/100"
        explanation = (
            f"[Rule-generated from rubric + validated evidence] {title}: this criterion looks at whether the "
            f"advocate can {rubric}. The fine-tuned 7B classified the advocacy as '{classification}' ({finding}). "
            f"Supporting student submission ({evidence_provenance.replace('_', ' ')}): "
            f"\"{(evidence_quote or '').strip()[:280]}\". "
            f"Deterministic anchor: {classification} -> {score_text}; official weight {CRITERION_WEIGHTS[system_code]} unchanged."
        )
        feedback = (
            f"To strengthen {title}, {rubric} more explicitly and tie it to the record."
            if classification != "demonstrated_correctly"
            else f"{title} was demonstrated; keep grounding it in specific evidence."
        )
        breakdown = {
            "assessment_method": ASSESSMENT_METHOD,
            "contract_version": CONTRACT_VERSION,
            "evaluation_variant": "criterion_7b_assisted",
            "model": model_label,
            "classification": classification,
            "classification_provenance": "fine_tuned_7b",
            "classification_score_anchor": score,
            "student_turn_refs": evidence_refs,
            "evidence_provenance": evidence_provenance,
            "model_selected_refs": model_refs,
            "document_refs": validated.get("document_refs", []),
            "case_fact_refs": validated.get("case_fact_refs", []),
            "model_rationale": model_rationale,
            "model_rationale_is_boilerplate": rationale_is_boilerplate,
            "explanation_provenance": "rule_generated",
            "score_owner": "deterministic_server_mapping",
        }
        return {
            "criterion_code": system_code,
            "assessment_status": status,
            "score": score,
            "explanation": explanation,
            "feedback": feedback,
            "evidence_quote": evidence_quote,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": CONTRACT_VERSION,
            "behaviour_breakdown": breakdown,
        }

    def _oversized_row(self, system_code: str, context_chars: int, *, model_label: str) -> dict[str, Any]:
        reason = (
            f"A single student submission alone exceeds the evaluator's verified context budget "
            f"({MAX_EVIDENCE_CONTEXT_CHARS} chars); it cannot be bounded without losing its own content, "
            f"so no score was assigned rather than scoring on a silently truncated sentence."
        )
        return {
            "criterion_code": system_code,
            "assessment_status": "not_assessed",
            "score": None,
            "explanation": reason,
            "feedback": "Shorten or split the hearing, or raise the configured context budget after verifying the model's window.",
            "evidence_quote": None,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": CONTRACT_VERSION,
            "behaviour_breakdown": {
                "assessment_method": ASSESSMENT_METHOD,
                "contract_version": CONTRACT_VERSION,
                "model": model_label,
                "error": "context_too_large",
                "failure_category": "context_limit_exceeded",
                "context_chars": context_chars,
                "context_budget_chars": MAX_EVIDENCE_CONTEXT_CHARS,
                "score_owner": "deterministic_server_mapping",
            },
        }

    @staticmethod
    def _llm_failure_category(exc: LLMError) -> str:
        if isinstance(exc, LLMTimeoutError):
            return "timeout"
        if isinstance(exc, LLMAuthenticationError):
            return "evaluator_authentication_failure"
        if isinstance(exc, LLMConfigurationError):
            return "evaluator_unavailable"
        if isinstance(exc, LLMAPIError):
            message = str(exc).lower()
            if "out of memory" in message or "cuda oom" in message or "cuda out-of-memory" in message:
                return "cuda_memory_failure"
            if any(term in message for term in ("network connection", "connection refused", "unreachable", "failed to connect")):
                return "evaluator_unavailable"
            return "model_inference_failure"
        return "evaluator_unavailable"

    def _unavailable_row(
        self,
        system_code: str,
        reason: str,
        *,
        model_label: str,
        failure_category: str,
    ) -> dict[str, Any]:
        return {
            "criterion_code": system_code,
            "assessment_status": "not_assessed",
            "score": None,
            "explanation": (
                f"The 7B evaluator could not assess this criterion ({failure_category.replace('_', ' ')}). "
                f"No score was assigned. Detail: {reason[:160]}"
            ),
            "feedback": "Retry the technical assessment when the evaluator is available; no academic score was inferred.",
            "evidence_quote": None,
            "assessment_method": ASSESSMENT_METHOD,
            "rubric_version": CONTRACT_VERSION,
            "behaviour_breakdown": {
                "assessment_method": ASSESSMENT_METHOD,
                "contract_version": CONTRACT_VERSION,
                "model": model_label,
                "error": reason[:200],
                "failure_category": failure_category,
                "score_owner": "deterministic_server_mapping",
            },
        }

    async def _classify_one(
        self,
        system_code: str,
        catalog: dict[str, dict[str, str]],
        schema: dict[str, Any],
        *,
        model_label: str,
        omitted: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        messages = self._prompt(system_code, catalog)
        last_error = "no response"
        failure_category = "invalid_model_output"
        for attempt in range(2):  # one bounded retry
            try:
                response = await self._complete_json(messages, schema)
            except LLMError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                failure_category = self._llm_failure_category(exc)
                logger.warning("Criterion evaluator call failed for %s (%s).", system_code, type(exc).__name__)
                break
            try:
                validated = validate_classification(
                    response.text, catalog, require_student_evidence=not self.assisted
                )
                if self.assisted:
                    return self._assisted_row(system_code, validated, catalog, model_label=model_label)
                return self._assessed_row(system_code, validated, catalog, model_label=model_label, omitted=omitted)
            except CriterionContractError as exc:
                last_error = str(exc)
                logger.warning(
                    "Criterion contract violation for %s on attempt %s: %s",
                    system_code,
                    attempt + 1,
                    exc,
                )
                continue
        return self._unavailable_row(
            system_code,
            last_error,
            model_label=model_label,
            failure_category=failure_category,
        )

    async def evaluate(
        self,
        context: Any,
        evidence_catalog: dict[str, str] | None = None,  # accepted for dispatch parity; unused
        *,
        existing_assessments: list[dict[str, Any]] | None = None,
        model_label: str = "qwen2.5-7b-evaluator",
        progress_cb: Any = None,
    ) -> list[dict[str, Any]]:
        """Classify all eight criteria under the trained contract and map to scores.

        ``progress_cb(completed:int, current_code:str|None)`` is invoked once per
        criterion as it is resolved (preserved, classified, or set aside), so an
        asynchronous job can report real progress. It never changes a result.
        """
        started = time.perf_counter()
        catalog = build_reference_catalog(context)
        existing_by_code = {item.get("criterion_code"): item for item in existing_assessments or []}
        # Prevent silent evidence loss on long transcripts WITHOUT refusing normal
        # hearings: deterministically keep as many references as fit the budget
        # (student turns first) and report any set-aside identifier explicitly. A
        # normal-length hearing is returned unchanged with no omissions. Only the
        # degenerate case -- a single submission larger than the whole budget, which
        # cannot be bounded without truncating its own text -- fails closed.
        full_context_chars = sum(len(text) for group in catalog.values() for text in group.values())
        bounded, omitted = bound_reference_catalog(catalog)
        degenerate_oversize = bool(catalog["student_turn_refs"]) and not bounded["student_turn_refs"]
        schema = _criterion_schema(
            list(bounded["student_turn_refs"]),
            list(bounded["document_refs"]),
            list(bounded["case_fact_refs"]),
        )

        results: list[dict[str, Any]] = []
        for system_code in CRITERION_WEIGHTS:
            if callable(progress_cb):
                try:
                    progress_cb(len(results), system_code)
                except Exception:  # noqa: BLE001 - progress reporting must never break scoring
                    pass
            previous = existing_by_code.get(system_code)
            if (
                previous
                and previous.get("assessment_method") == ASSESSMENT_METHOD
                and previous.get("rubric_version") == CONTRACT_VERSION
                and previous.get("assessment_status") not in (None, "not_assessed")
            ):
                # The recovery caller passes the already-parsed dict under
                # "behaviour_breakdown"; a raw DB row carries the JSON string
                # under "behaviour_breakdown_json". Accept either so preserved
                # criteria keep their provenance/sub-scores on retry.
                breakdown = previous.get("behaviour_breakdown")
                if not isinstance(breakdown, dict):
                    try:
                        breakdown = json.loads(previous.get("behaviour_breakdown_json") or "{}")
                    except (TypeError, json.JSONDecodeError):
                        breakdown = {}
                results.append(
                    {
                        "criterion_code": system_code,
                        "assessment_status": previous["assessment_status"],
                        "score": previous.get("score"),
                        "explanation": previous.get("explanation") or "",
                        "feedback": previous.get("feedback") or "",
                        "evidence_quote": previous.get("evidence_quote"),
                        "assessment_method": ASSESSMENT_METHOD,
                        "rubric_version": CONTRACT_VERSION,
                        "behaviour_breakdown": breakdown,
                    }
                )
                continue
            if degenerate_oversize:
                results.append(self._oversized_row(system_code, full_context_chars, model_label=model_label))
                continue
            results.append(
                await self._classify_one(system_code, bounded, schema, model_label=model_label, omitted=omitted)
            )

        if callable(progress_cb):
            try:
                progress_cb(len(results), None)
            except Exception:  # noqa: BLE001
                pass

        logger.info(
            "Criterion-7B evaluation complete method=%s contract=%s requests=%s generation_seconds=%.2f total_seconds=%.2f assessed=%s/8",
            ASSESSMENT_METHOD,
            CONTRACT_VERSION,
            self.request_count,
            self.model_generation_seconds,
            time.perf_counter() - started,
            sum(row.get("assessment_status") == "assessed" for row in results),
        )
        return results
