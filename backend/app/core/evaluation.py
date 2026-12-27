"""LLM-backed assessment of a completed courtroom transcript."""

import json
import logging
import math
import re
from typing import Any

from app.core.config import settings
from app.core.context.service import CourtroomContextService
from app.core.llm.base import LLMClient, LLMMessage
from app.core.llm.exceptions import LLMError
from app.core.rag.config import rag_settings
from app.core.rag.context import retrieve_prompt_rag_context
from app.core.rag.retrieval import LegalRetrievalService, get_retrieval_service
from app.core.scoring import CRITERION_WEIGHTS, REQUIRED_CRITERIA
from app.models import User

CRITERION_GUIDANCE = {
    "anticipating_counter_moves": "Anticipates and answers the opposing case and likely counter-moves.",
    "knowing_when_not_to_fight": "Uses judgment about which points to contest and which to concede.",
    "radical_clarity": "Presents submissions in a clear, focused, well-organized way.",
    "commercial_acumen": "Connects the dispute and requested relief to practical commercial consequences.",
    "unshakable_credibility": "Maintains candour, accuracy, and professional credibility.",
    "empathy_self_control": "Shows composure, respect, and appropriate control under pressure.",
    "fact_nuance": "Distinguishes agreed facts, disputed assertions, and evidentiary limits.",
    "evidence_handling": "Uses only admitted evidence as evidence and handles objections and foundations appropriately.",
}

CRITERION_SCORING_NOTES = {
    "anticipating_counter_moves": (
        "Credit a direct, record-grounded answer to an actual opposing submission; do not demand speculative arguments."
    ),
    "knowing_when_not_to_fight": (
        "Assess whether the student narrows the dispute, acknowledges evidentiary limits, or makes a justified concession. "
        "Do not require conceding an agreed fact that can properly support the student's position, and do not penalize "
        "a missing concession unless the transcript shows a specific weak point that should be conceded. Acknowledging "
        "that causation or amount must be proven is not itself a concession of an adverse case point."
    ),
    "radical_clarity": (
        "Assess whether the student's actual words are understandable and focused. Moving between connected facts is not "
        "by itself disorganization; do not require a rigid speech formula."
    ),
    "commercial_acumen": (
        "Credit relevant practical consequences or proportionate relief actually discussed. Do not require invented "
        "financial figures, production impacts, or commercial details absent from the record."
    ),
    "unshakable_credibility": (
        "Assess accuracy, candour, and appropriate confidence. Credit express respect for gaps in proof; do not demand "
        "extra factual detail that the dossier does not supply. Inventing a contract term, damages amount, causal fact, "
        "or legal authority is a serious credibility weakness; fluent or confident delivery does not offset it."
    ),
    "empathy_self_control": (
        "Assess respect, composure, and appropriate courtroom control when observable. Do not penalize the student for "
        "not expressing emotion, discussing empathy, or making a concession. Unsupported personal insults or accusations "
        "against a party are contrary conduct; a formal address such as 'Your Honor' alone does not establish composure."
    ),
    "fact_nuance": (
        "Credit accurate distinctions among agreed facts, allegations, evidentiary limits, and unresolved causation. "
        "Do not call a careful distinction a lack of context or reward unsupported detail. Treat invented amounts, contract "
        "terms, causation, or observations as a serious fact-nuance failure."
    ),
    "evidence_handling": (
        "Assess how the student identifies and uses evidence in the actual transcript. Presentation is not admission: "
        "credit accurate qualification of an exhibit's status, and do not penalize the student for not citing an exhibit "
        "before it is presented or admitted. Do not treat an unadmitted exhibit as proof; reliance on invented contents, "
        "unsupported causal claims, or fabricated authorities is a serious evidence-handling failure."
    ),
}

CRITERION_SCORING_ANCHORS = {
    "anticipating_counter_moves": (
        "1-19: misses or materially misstates the known opposing point; 20-39: names the disagreement without a relevant answer; "
        "40-54: identifies one counterpoint but leaves the response unsupported; 55-69: gives a relevant but incomplete answer; "
        "70-79: directly answers an actual counterpoint with record support; 80-89: answers material counterpoints while preserving "
        "unresolved issues; 90-100: anticipates likely replies precisely and answers them without factual overreach."
    ),
    "knowing_when_not_to_fight": (
        "1-19: insists on a point the saved record disproves; 20-39: pursues a weak point without addressing its limits; "
        "40-54: recognizes a limit but does not adapt the position; 55-69: makes a relevant but incomplete narrowing choice; "
        "70-79: expressly makes a justified concession, acknowledges a specific limit, or narrows issues; 80-89: prioritizes "
        "issues and explains why a limited position is stronger; 90-100: shows exceptional strategic discipline across the record. "
        "Do not require a formal concession when the student accurately narrows or separates issues."
    ),
    "radical_clarity": (
        "1-19: the submission is materially incoherent; 20-39: the main point is difficult to identify; 40-54: identifies a point "
        "but leaves its reasoning unclear; 55-69: understandable with noticeable organization gaps; 70-79: focused sequence with "
        "a clear issue and reason; 80-89: concise, well-organized reasoning that connects the record to the request; "
        "90-100: exceptionally precise, economical, and easy to follow. Do not equate politeness or simple participation with clarity."
    ),
    "commercial_acumen": (
        "1-19: invents or ignores the practical consequences; 20-39: requests a remedy with no commercial reason; 40-54: identifies "
        "a possible business issue but does not explain it; 55-69: links a consequence or remedy to the record incompletely; "
        "70-79: explains a supported practical impact or proportionate remedy; 80-89: weighs practical consequences and remedy scope "
        "against the evidence; 90-100: gives an unusually precise, balanced commercial analysis. A request for compensation alone "
        "does not demonstrate commercial reasoning; invented figures are never required or rewarded."
    ),
    "unshakable_credibility": (
        "1-19: relies on a material falsehood or fabrication; 20-39: materially overstates what the record proves; 40-54: makes "
        "relevant submissions with serious accuracy gaps; 55-69: mostly accurate but insufficiently careful about limits; "
        "70-79: accurately distinguishes proof from inference and calibrates claims; 80-89: remains candid and accurate across "
        "contested issues; 90-100: exemplary precision and candour throughout. Confidence and fluent delivery do not establish credibility."
    ),
    "empathy_self_control": (
        "1-19: abusive or seriously uncontrolled conduct; 20-39: repeated disrespect or aggression; 40-54: a specific lapse in "
        "control or respect; 55-69: professional conduct with limited evidence under pressure; 70-79: observable respect and "
        "composure during a real disagreement; 80-89: consistently constructive control under challenge; 90-100: exceptional "
        "professional restraint under sustained pressure. A greeting or polite address alone is not high-band evidence."
    ),
    "fact_nuance": (
        "1-19: materially misstated facts; 20-39: treats disputed matters as established; 40-54: recites facts without separating "
        "their status; 55-69: makes a partial distinction but overstates an inference; 70-79: clearly separates agreed facts, "
        "disputes, and evidentiary limits; 80-89: handles several factual distinctions and causal uncertainty accurately; "
        "90-100: exceptional precision about what is known, disputed, and unproved. Recitation alone is not analysis."
    ),
    "evidence_handling": (
        "1-19: fabricates evidence or treats known inadmissible material as proof; 20-39: names a document or witness without "
        "explaining its use; 40-54: identifies relevant material but leaves its significance unclear; 55-69: explains a limited "
        "proposition while missing a foundation, status, or limitation; 70-79: explains what evidence supports and what it cannot "
        "establish; 80-89: uses foundation, status, and corroboration carefully; 90-100: exceptionally exact evidence analysis. "
        "Naming or presenting an exhibit is not the same as explaining its significance or establishing admission."
    ),
}

SCORE_CALIBRATION = (
    "Return exactly one decision per criterion: assess, not_observed, or insufficient_evidence. The backend derives the saved status from that decision. Use assess only when saved student words give a reasonable opportunity and relevant evidence; then provide score 1-100 and one evidence ID. Use not_observed only when the hearing gave no reasonable opportunity; use insufficient_evidence when an opportunity existed but the words do not support a defensible score. For either unscored decision, explain why; any score or evidence ID you accidentally include will be discarded by the backend. Never use zero as a failure substitute. Apply the criterion-specific anchors exactly: 1-19 fundamentally incorrect, unsupported, or irrelevant; 20-39 weak with serious reasoning or evidence gaps; 40-54 basic understanding with substantial weaknesses; 55-69 competent but incomplete; 70-79 strong only when the criterion behavior is explicit and supported; 80-89 advanced, well-supported, and strategically effective; 90-100 exceptional, precise, persuasive, and thoroughly supported. A number in a high band needs evidence of that skill in the selected saved sentence and an explanation that matches it. Do not award a default 75-85 for participation, generic fluency, factual recitation, a polite greeting, naming an exhibit, or asking for compensation. If the quote does not show the skill, choose insufficient_evidence rather than infer it. Do not lower a score for an unrequested action or infer inability from an opportunity the hearing did not provide."
)

_CONCESSION_WORD = re.compile(r"\b(conced(?:e|ed|ing)|concession)\b", re.IGNORECASE)
_EXPLICIT_CONCESSION_IN_QUOTE = re.compile(
    r"\b(?:i|we|the student|student|the advocate|advocate|the claimant|claimant|the defendant|defendant|counsel)\s+"
    r"(?:expressly\s+|hereby\s+)?conced(?:e|ed|es|ing)\b|"
    r"\b(?:i|we)\s+(?:make|offer|enter)\s+(?:an?\s+)?concession\b|"
    r"\b(?:the\s+)?(?:student|advocate|claimant|defendant)(?:'s)?\s+(?:explicit\s+)?concession\b|"
    r"\b(?:i|we)\s+(?:will\s+not|no\s+longer)\s+(?:pursue|press|maintain|seek)\s+"
    r"(?:the\s+)?(?:claim|argument|point|request)\b|"
    r"\b(?:i|we)\s+(?:withdraw|abandon|waive)\s+(?:the\s+|our\s+|this\s+)?"
    r"(?:claim|argument|point|request)\b",
    re.IGNORECASE,
)
_NON_POSITIONAL_CONCESSION = re.compile(
    r"\bconced\w*\s+(?:the\s+)?need\s+(?:for|to)\s+(?:additional\s+)?"
    r"(?:evidence|proof|causation|amount)\b|"
    r"\bwhich\b[^.!?\n]{0,70}\bto\s+conced\w*\b|"
    r"\b(?:points?|issues?|arguments?)\s+to\s+conced\w*\b|"
    r"\bunderstanding\s+of\s+when\s+to\s+conced\w*\b",
    re.IGNORECASE,
)
_ACKNOWLEDGED_EVIDENTIARY_LIMIT = re.compile(
    r"\b(?:i|we|the student|the advocate)\s+(?:expressly\s+)?"
    r"(?:accept|acknowledge|recognize|note)\b[^.!?\n]{0,140}"
    r"\b(?:record|evidence|transcript)\b[^.!?\n]{0,90}"
    r"\b(?:does\s+not|doesn't|cannot|can\s+not|fails\s+to)\b[^.!?\n]{0,45}"
    r"\b(?:establish|show|prove|identify)\b",
    re.IGNORECASE,
)
_SEPARATE_ISSUES_NARROWING = re.compile(
    r"\b(?:assess|consider|treat|address|decide|evaluate)\b[^.!?\n]{0,100}"
    r"\b(?:distinct|separate|independently)\b|"
    r"\b(?:reserve|limit|narrow)\w*\b[^.!?\n]{0,70}\b(?:for proof|to what is established|to the record)\b",
    re.IGNORECASE,
)
_FORCED_CONCESSION_FEEDBACK = re.compile(
    r"\b(?:must|should|need(?:s)?\s+to|required|requires?|necessary)\b[^.!?\n]{0,100}\bconced\w*\b|"
    r"\bconcession\b[^.!?\n]{0,100}\b(?:required|necessary|must)\b|"
    r"\bconsider\s+(?:making|offering)\s+(?:an?\s+)?concession\b",
    re.IGNORECASE,
)
_OBSERVED_SELF_CONTROL_BREACH = re.compile(
    r"\b(?:insult\w*|disrespect\w*|aggress\w*|hostile|abusive|threat\w*|interrupt\w*|"
    r"shout\w*|yell\w*|derogatory|personal attack|contempt\w*|demean\w*|disrupt\w*|"
    r"you are (?:a\s+)?(?:corrupt|fool|liar|idiot|stupid|incompetent)\b)",
    re.IGNORECASE,
)
_NEGATIVE_SELF_CONTROL_RATIONALE = re.compile(
    r"\b(?:shows?|demonstrates?|indicates?)\s+(?:a\s+)?(?:lack of|poor|inadequate)\s+"
    r"(?:respect|control|composure)\b|"
    r"\b(?:is|was|seems?)\s+(?:disrespectful|rude|unprofessional|aggressive|hostile|insulting)\b|"
    r"\bbelow[- ]40\b",
    re.IGNORECASE,
)
_POSITIVE_CREDIBILITY_RATIONALE = re.compile(
    r"\b(?:without|no|not)\b[^.!?\n]{0,50}\b(?:unsupported|inaccurate|invented|false|misleading)\b|"
    r"\b(?:maintain\w*|demonstrat\w*|show\w*)\b[^.!?\n]{0,50}\b(?:credibility|candou?r|accuracy)\b",
    re.IGNORECASE,
)
_EXCEPTIONAL_SCORE_RATIONALE = re.compile(
    r"\b(?:exceptional\w*|exemplary|outstanding|remarkable|particularly effective|unusually strong)\b",
    re.IGNORECASE,
)
_COMMERCIAL_BRIDGE = re.compile(
    r"\b(?:production|financial|revenue|costs?|business|commercial|operational|disruption|profit|"
    r"replacement|remedy|compensation|damages\b|loss(?:es)?|customers?|sales|inventory|service|"
    r"relief|recover(?:y|ies)?)\b",
    re.IGNORECASE,
)
_COMMERCIAL_OPERATIONAL_IMPACT = re.compile(
    r"\b(?:production|assembly|revenue|replacement\s+cost|lost\s+orders?|customers?|inventory|"
    r"business\s+disruption|operational\s+impact|supply\s+chain|profit|service\s+interruption)\b",
    re.IGNORECASE,
)
_PROPORTIONATE_RELIEF = re.compile(
    r"\b(?:proportionate|proportional|limit\s+(?:the\s+)?relief|relief\s+limited|"
    r"remedy\s+should\s+match|confine\s+(?:the\s+)?(?:request|relief)|only\s+(?:to\s+)?(?:the\s+)?(?:loss|amount|relief)\s+proved)\b",
    re.IGNORECASE,
)
_FACT_NUANCE_EVIDENCE = re.compile(
    r"\b(?:disputed|unresolved|not\s+established|does\s+not\s+establish|"
    r"cannot\s+(?:prove|show)|separate\s+(?:facts|issues|questions)|distinct\s+(?:facts|issues|questions)|"
    r"distinguish\w*|distinction|unknown|uncertain|only\s+(?:establishes|shows|proves))\b",
    re.IGNORECASE,
)
_EVIDENCE_SIGNIFICANCE = re.compile(
    r"\b(?:records?|shows?|establishes?|supports?|demonstrates?|corroborates?|authenticates?|foundation|"
    r"admitted|admission|not\s+admitted|does\s+not\s+establish|cannot\s+establish|proves?)\b",
    re.IGNORECASE,
)
_FORMAL_ADDRESS_ONLY = re.compile(
    r"^\s*(?:thank\s+you[, ]+)?(?:your\s+)?(?:honou?r|honourable\s+court|judge|court)[.!?\s]*$",
    re.IGNORECASE,
)
_UNSUPPORTED_DAMAGE_TIMING = re.compile(
    r"\b(?:damage|damages|moisture|ingress)\b[^.!?\n]{0,90}\b(?:before\s+(?:the\s+)?(?:product|goods|shipment)\s+(?:was|were\s+)?delivered|"
    r"caused\s+by\s+late\s+delivery|resulted\s+from\s+the\s+delay)\b",
    re.IGNORECASE,
)
_MODEL_WRITTEN_QUOTATION = re.compile(
    r"[\"“][^\"”\n]{5,}[\"”]|"
    r"\b(?:the\s+)?(?:student'?s|saved|transcript)\s+(?:statement|sentence|words|submission)\s*[,;:]?\s*['“]",
    re.IGNORECASE,
)


class EvaluationError(ValueError):
    """The evaluator did not return a complete, valid rubric assessment."""


EVALUATION_TIMEOUT_SECONDS = 120.0
ASSESSMENT_STATUSES = ("assessed", "insufficient_evidence", "not_observed")
PERSISTED_ASSESSMENT_STATUSES = (*ASSESSMENT_STATUSES, "not_assessed")
ASSESSMENT_DECISION_TO_STATUS = {
    "assess": "assessed",
    "insufficient_evidence": "insufficient_evidence",
    "not_observed": "not_observed",
}
EVALUATION_GROUPS = (
    (
        "advocacy",
        (
            "radical_clarity",
            "anticipating_counter_moves",
            "knowing_when_not_to_fight",
            "empathy_self_control",
        ),
    ),
    (
        "record_analysis",
        (
            "commercial_acumen",
            "unshakable_credibility",
            "fact_nuance",
            "evidence_handling",
        ),
    ),
)
logger = logging.getLogger(__name__)


def _build_evaluation_response_schema(
    criterion_codes: list[str],
    evidence_ids: list[str],
    *,
    single_object: bool = False,
    evidence_ids_by_criterion: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Build a strict provider schema for an initial report or bounded repair."""
    if not criterion_codes or not evidence_ids:
        raise EvaluationError("Evaluator schema requires criteria and saved student evidence IDs.")
    allowed_repair_evidence = {
        evidence_id
        for code in criterion_codes
        for evidence_id in (evidence_ids_by_criterion or {}).get(code, [])
    }
    schema_evidence_ids = sorted(allowed_repair_evidence) or evidence_ids
    required = [
        "criterion_code",
        "decision",
        "score",
        "evidence_id",
        "explanation",
        "feedback",
    ]
    common_properties = {
        "criterion_code": {"type": "string", "enum": criterion_codes},
        "decision": {"type": "string", "enum": list(ASSESSMENT_DECISION_TO_STATUS)},
        "explanation": {"type": "string", "minLength": 1, "maxLength": 500},
        "feedback": {"type": "string", "minLength": 1, "maxLength": 300},
    }
    # Keep the provider schema flat. Qwen's constrained decoder ignored oneOf
    # branches tying status to score/evidence. The model now returns one decision;
    # the backend derives the persisted status and discards score/evidence for
    # unscored decisions before validating assessed results.
    score_item = {
        "type": "object",
        "additionalProperties": False,
        "required": required,
        "properties": {
            **common_properties,
            "score": {"type": ["number", "null"], "minimum": 1, "maximum": 100},
            "evidence_id": {
                "type": ["string", "null"],
                "enum": [*schema_evidence_ids, None],
            },
        },
    }
    if single_object:
        return score_item
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["scores"],
        "properties": {
            "scores": {
                "type": "array",
                "minItems": len(criterion_codes),
                "maxItems": len(criterion_codes),
                "items": score_item,
            }
        },
    }


def _shows_strategic_judgment(sentence: str) -> bool:
    """Recognize explicit concessions, evidentiary limits, or issue narrowing."""
    return bool(
        _EXPLICIT_CONCESSION_IN_QUOTE.search(sentence)
        or _ACKNOWLEDGED_EVIDENTIARY_LIMIT.search(sentence)
        or _SEPARATE_ISSUES_NARROWING.search(sentence)
    )


def _evidence_alignment_error(
    criterion_code: str,
    explanation: str,
    feedback: str,
    evidence_quote: str,
    student_submissions: list[str],
    *,
    score: float | None = None,
    case_context: str | None = None,
) -> str | None:
    """Reject observed criterion claims whose cited sentence cannot support them."""
    rationale = f"{explanation} {feedback}".casefold()
    quote = evidence_quote.casefold()
    if criterion_code == "anticipating_counter_moves":
        topics = [
            topic for topic in ("cause", "causation", "ingress", "delay", "deadline")
            if topic in rationale
        ]
        claims_response = bool(
            re.search(r"\b(?:directly\s+)?(?:address\w*|answer\w*|respond\w*)\b", rationale)
            and re.search(r"\b(?:opposing|opponent|defen[cs]e|counter[- ]move|counsel)\b", rationale)
        )
        if claims_response and topics and not any(topic in quote for topic in topics):
            return "Evaluator evidence citation does not support its stated response to opposing counsel."

    if criterion_code == "commercial_acumen":
        claims_delay_loss_link = bool(
            re.search(
                r"\b(?:connect\w*|link\w*|tie\w*|attribute\w*)\b[^.!?\n]{0,70}"
                r"\b(?:delay|late|deadline)\b[^.!?\n]{0,50}\b(?:loss|damage|harm|impact)\b",
                rationale,
            )
        )
        quote_has_delay = bool(re.search(r"\b(?:delay|late|deadline)\b", quote))
        quote_has_loss = bool(re.search(r"\b(?:loss|damage|harm|impact|cost)\w*\b", quote))
        quote_has_link = bool(
            re.search(r"\b(?:connect\w*|link\w*|caus\w*|result\w*|lead\w*|because|due to)\b", quote)
        )
        if claims_delay_loss_link and not (quote_has_delay and quote_has_loss and quote_has_link):
            return "Commercial-acumen evidence does not support the claimed connection between delay and loss."

        asserts_commercial_link = bool(
            re.search(
                r"\b(?:production|financial|revenue|costs?|business|commercial|operational|"
                r"disruption|profit|practical|economic)\b",
                explanation,
            )
            and not re.search(r"\b(?:not|no|without|insufficient)\b", explanation)
        )
        # A case fact that goods failed testing is not, by itself, proof that
        # the student connected it to a business impact or proportionate relief.
        # Require that bridge in the cited learner sentence before crediting it.
        commercial_bridge = _COMMERCIAL_BRIDGE.search(quote)
        if asserts_commercial_link and not commercial_bridge:
            return (
                "70+ commercial-acumen score attribution claims a practical commercial consequence, but the cited student words "
                "state no business impact or proportionate relief."
            )

    if (
        criterion_code == "evidence_handling"
        and re.search(
            r"\breserv\w*\b[^.!?\n]{0,70}\b(?:cause|causation|ingress|proof)\b", rationale
        )
        and (
            not re.search(r"\breserv\w*\b", quote)
            or not re.search(
            r"\b(?:cause|causation|ingress|proof)\b", quote
            )
        )
    ):
        return "Evaluator evidence citation does not support its stated reservation of causation for proof."

    if criterion_code == "fact_nuance" and re.search(
        r"\b(?:separat\w*|distinct|distinguish\w*)\b[^.!?\n]{0,80}\b(?:cause|causation|delay|ingress)\b",
        rationale,
    ):
        has_issue_separation = bool(re.search(r"\b(?:separat\w*|distinct|distinguish\w*)\b", quote))
        has_both_issue_terms = bool(
            re.search(r"\b(?:cause|causation|ingress)\b|\bwhen\s+moisture\s+entered\b", quote)
            and re.search(r"\b(?:delay|late|deadline)\b", quote)
        )
        if not has_issue_separation and not has_both_issue_terms:
            return "Evaluator evidence citation does not support its stated distinction between delay and cause."

    if score is not None and score >= 70:
        if criterion_code == "knowing_when_not_to_fight" and not _shows_strategic_judgment(evidence_quote):
            return (
                "A 70+ strategic-judgment score requires explicit strategic judgment evidence: a supported concession, evidentiary limit, "
                "or issue-narrowing choice in the cited student words."
            )
        if criterion_code == "fact_nuance" and not _FACT_NUANCE_EVIDENCE.search(evidence_quote):
            return "A 70+ fact-nuance score requires an explicit distinction or evidentiary limit in the cited words."
        if criterion_code == "commercial_acumen" and not (
            _COMMERCIAL_OPERATIONAL_IMPACT.search(evidence_quote) or _PROPORTIONATE_RELIEF.search(evidence_quote)
        ):
            return (
                "A 70+ commercial-acumen score requires a supported practical impact or a reasoned proportionate remedy; "
                "a damage reference or request for compensation alone is insufficient."
            )
        if criterion_code == "evidence_handling" and not _EVIDENCE_SIGNIFICANCE.search(evidence_quote):
            return (
                "A 70+ evidence-handling score requires the cited words to explain evidence significance, status, "
                "or limitation; naming an exhibit alone is insufficient."
            )
        if criterion_code == "empathy_self_control" and _FORMAL_ADDRESS_ONLY.fullmatch(evidence_quote):
            return "A 70+ empathy/self-control score cannot rely on a polite greeting alone."
        if (
            criterion_code == "unshakable_credibility"
            and case_context
            and (
                re.search(
                    r"(?:disputed|unresolved|not\s+(?:known|established|proved))[^.!?\n]{0,100}"
                    r"\b(?:cause|causation|timing|ingress)\b",
                    case_context,
                    re.IGNORECASE,
                )
                or re.search(
                    r"\b(?:cause|causation|timing|ingress)\b[^.!?\n]{0,80}"
                    r"\b(?:disputed|unresolved|not\s+(?:known|established|proved))\b",
                    case_context,
                    re.IGNORECASE,
                )
                or re.search(
                    r"\bnot\s+(?:its\s+)?(?:cause|causation|timing|ingress)\b",
                    case_context,
                    re.IGNORECASE,
                )
                or re.search(
                    r"\b(?:does\s+not|do\s+not|doesn't|don't)\s+(?:establish|prove|show|resolve)\w*"
                    r"[^.!?\n]{0,80}\b(?:cause|causation|timing|ingress)\b",
                    case_context,
                    re.IGNORECASE,
                )
            )
            and _UNSUPPORTED_DAMAGE_TIMING.search(evidence_quote)
        ):
            return (
                "A 70+ credibility score cannot endorse a definite damage-timing claim when the case record leaves that timing unresolved."
            )

    if score is not None and score < 40:
        strong_evidence_is_cited = (
            criterion_code == "knowing_when_not_to_fight" and _shows_strategic_judgment(evidence_quote)
        ) or (
            criterion_code == "commercial_acumen"
            and (_COMMERCIAL_OPERATIONAL_IMPACT.search(evidence_quote) or _PROPORTIONATE_RELIEF.search(evidence_quote))
        ) or (
            criterion_code == "unshakable_credibility"
            and _ACKNOWLEDGED_EVIDENTIARY_LIMIT.search(evidence_quote)
        ) or (
            criterion_code == "fact_nuance" and _FACT_NUANCE_EVIDENCE.search(evidence_quote)
        ) or (
            criterion_code == "evidence_handling" and _EVIDENCE_SIGNIFICANCE.search(evidence_quote)
        )
        if strong_evidence_is_cited:
            return (
                f"A score below 40 conflicts with the cited student words that explicitly demonstrate {criterion_code}; "
                "reassess the score and make the explanation match the evidence."
            )

    if (
        criterion_code == "unshakable_credibility"
        and re.search(
            r"\b(?:does not|doesn't|fails to|not explicitly)\b[^.!?\n]{0,70}"
            r"\b(?:acknowledge|address|recognize)\w*\b[^.!?\n]{0,60}\b(?:cause|causation|ingress)\b",
            rationale,
        )
        and any(
            _ACKNOWLEDGED_EVIDENTIARY_LIMIT.search(sentence)
            or re.search(r"\breserv\w*\b[^.!?\n]{0,60}\b(?:cause|causation|ingress)\b", sentence, re.IGNORECASE)
            for sentence in student_submissions
        )
    ):
        return "Evaluator explanation conflicts with a saved student acknowledgment of the evidentiary limit."
    return None


def _build_student_evidence_catalog(student_submissions: list[str]) -> dict[str, str]:
    """Split saved student turns into exact, addressable sentences for model selection."""
    catalog: dict[str, str] = {}
    for turn_number, submission in enumerate(student_submissions, start=1):
        # Split only at sentence-ending punctuation followed by whitespace. The
        # returned values remain exact substrings of the saved learner turn.
        fragments = re.split(r"(?<=[.!?])\s+", submission.strip())
        for sentence_number, fragment in enumerate(fragments, start=1):
            sentence = fragment.strip()
            if sentence:
                catalog[f"T{turn_number:02d}-S{sentence_number:02d}"] = sentence
    return catalog


def _repair_evidence_constraints(
    criterion_codes: list[str],
    validation_errors: list[str],
    evidence_catalog: dict[str, str],
) -> dict[str, list[str]]:
    """Narrow repairs to server-verified evidence when a specific fact is required."""
    combined_errors = " ".join(validation_errors).casefold()
    constraints: dict[str, list[str]] = {}
    if (
        "commercial_acumen" in criterion_codes
        and any("commercial-acumen attribution" in error.casefold() for error in validation_errors)
    ):
        commercial_ids = [
            evidence_id
            for evidence_id, sentence in evidence_catalog.items()
            if _COMMERCIAL_BRIDGE.search(sentence)
        ]
        if commercial_ids:
            constraints["commercial_acumen"] = commercial_ids
    if (
        "knowing_when_not_to_fight" in criterion_codes
        and any(term in combined_errors for term in ("strategic judgment", "strategic narrowing", "concession"))
    ):
        strategic_ids = [
            evidence_id
            for evidence_id, sentence in evidence_catalog.items()
            if _shows_strategic_judgment(sentence)
        ]
        # An empty candidate set deliberately leaves the full bank available:
        # the model must be able to report insufficient evidence instead of
        # being forced to select a fabricated concession.
        if strategic_ids:
            constraints["knowing_when_not_to_fight"] = strategic_ids
    return constraints


def _targeted_evaluation_repair(error: EvaluationError) -> str:
    """Give Qwen a specific correction while retaining strict parsing and one retry."""
    message = str(error)
    if "decision must be one of" in message or "legacy assessment_status" in message:
        return (
            "Return one decision field only. Choose assess, not_observed, or insufficient_evidence. Do not return an assessment_status field. "
            "The backend derives the saved status from decision. For assess, provide a score and exact evidence_id; for either unscored "
            "decision, provide a truthful reason and null score/evidence_id."
        )
    if "must have a finite numeric score" in message:
        return (
            "This criterion is assessed, so provide a finite numeric score from 1 to 100 and one exact evidence_id. "
            "Use decision=not_observed or decision=insufficient_evidence only if the saved transcript genuinely supports it."
        )
    if "model-written quotation" in message:
        return (
            "Remove every model-written quotation from explanation and feedback. Paraphrase only, using claims supported by the selected evidence_id. "
            "The server will append the exact saved student sentence itself."
        )
    if "score above 89" in message:
        return (
            "A 90+ score is not supported by a generic explanation. Use 80-89 for advanced but non-exceptional work, "
            "or the 70-79 anchor when the behavior is strong but less complete; "
            "reserve 90+ for specifically exceptional conduct described in the exact quote. Keep every quote verbatim."
        )
    if "below-40 empathy/self-control" in message:
        return (
            "Do not score empathy/self-control below 40 unless the quoted student words show actual disrespect, insult, "
            "aggression, interruption, or loss of control. Neutral speech or no emotional display is not a defect. "
            "If no such conduct appears, choose decision=assess with a score of 40 or higher and do not describe the student as disrespectful, "
            "uncontrolled, or lacking composure."
        )
    if "unsupported empathy/self-control criticism" in message:
        return (
            "Repair only empathy_self_control. Do not claim the student lacked respect, composure, or control from neutral "
            "factual submissions or a formal address. A negative assessment needs quoted student misconduct. If the transcript "
            "gave an opportunity but contains too little conduct to assess, use decision=insufficient_evidence; use decision=not_observed "
            "only when there was no reasonable opportunity. Preserve any actually supported positive assessment."
        )
    if "Commercial-acumen attribution" in message:
        return (
            "Repair only commercial_acumen. A fact that items were damaged or failed testing does not by itself show that the "
            "student connected it to a practical business impact or proportionate relief. Credit only a student sentence that states "
            "that connection. If there was an opportunity but no supported connection, choose decision=insufficient_evidence; choose "
            "not_observed only when there was no reasonable opportunity. Do not invent impacts, loss, relief, or facts."
        )
    if "positive credibility explanation conflicts" in message:
        return (
            "Use 40 or higher unless the selected student sentence contains a serious false or unsupported factual claim. "
            "For a below-40 score, explicitly explain the serious fault in that exact sentence. Do not describe that student "
            "as accurate, credible, or free of unsupported claims. If the sentence does not show a serious fault, raise the score."
        )
    if (
        "strategic judgment" in message
        or "strategic narrowing" in message
        or "mandatory concession" in message
    ):
        return (
            "Reassess knowing_when_not_to_fight against every listed saved student sentence. The transcript may demonstrate "
            "sound judgment by expressly acknowledging a specific evidentiary limit and narrowing or separating the issues; "
            "a formal concession is not required. Select the exact supporting evidence_id and use assessed when that conduct "
            "is present, and do not tell the student to concede a point the record already treats carefully."
        )
    if "evidence citation does not support" in message or "conflicts with a saved student acknowledgment" in message:
        return (
            "Repair only this criterion. Select an evidence_id whose exact saved student sentence supports every factual "
            "claim in the explanation, or revise the explanation and feedback to make only claims that sentence supports. "
            "Do not infer or attribute facts from another sentence to the selected evidence. Do not invent evidence."
        )
    if "unobserved criterion" in message or "insufficient-evidence criterion" in message:
        return (
            "Choose decision=assess only when a saved sentence supports a numeric score. Choose not_observed only when there was no "
            "reasonable opportunity, and insufficient_evidence only when the available evidence cannot support a conclusion. "
            "For either unscored decision, explain the limitation without a quotation. Do not downgrade an invalid assessment to an "
            "unscored decision unless the transcript genuinely supports it."
        )
    if "evidence" in message and ("exact excerpt" in message or "evidence_id" in message):
        return (
            "Choose one valid evidence_id exactly as printed in the STUDENT EVIDENCE BANK. Do not invent, paraphrase, "
            "or output a quote; the server will attach the selected saved sentence verbatim."
        )
    return "Correct the specific validation issue stated below; do not change the schema or invent evidence."


class CourtroomEvaluationService:
    def __init__(
        self,
        llm_client: LLMClient,
        context_service: CourtroomContextService | None = None,
        retrieval_service: LegalRetrievalService | None = None,
        evaluation_mode: str | None = None,
    ):
        self.llm_client = llm_client
        self.evaluation_mode = evaluation_mode or settings.EVALUATOR_MODE
        self.context_service = context_service or CourtroomContextService()
        self.retrieval_service = (
            retrieval_service
            if retrieval_service is not None
            else (get_retrieval_service() if rag_settings.RAG_ENABLED else None)
        )

    @staticmethod
    def _build_rag_query(context: Any, student_turns: list[Any]) -> str:
        """Build a bounded query from the stage, assigned role, case and saved record."""
        latest = " ".join(turn.text.strip() for turn in student_turns[-2:])[-180:]
        recent = " ".join(
            f"{turn.speaker_type}: {turn.text.strip()[:90]}"
            for turn in getattr(context, "transcript", [])[-3:]
        )[-70:]
        case = getattr(context, "case", None)
        session = getattr(context, "session", None)
        issues = "; ".join(getattr(case, "legal_issues", [])[:3])[:75]
        facts = "; ".join(getattr(case, "agreed_facts", [])[:3])[:75]
        presented = "; ".join(
            f"{item.id} {item.title}"
            for item in getattr(context, "presented_evidence", [])[:3]
        )[:70]
        query = (
            f"Evaluator; student role {getattr(session, 'student_role', 'unknown')}; "
            f"stage {getattr(session, 'current_stage_name', 'unknown')}; "
            f"case {getattr(case, 'title', 'unknown')}; "
            f"jurisdiction {getattr(case, 'jurisdiction', 'unknown')}. "
            f"Latest saved student argument: {latest}. Legal issues: {issues}. "
            f"Agreed case facts: {facts}. Presented exhibits (not automatically admitted): {presented}. "
            f"Recent transcript: {recent}"
        )
        return query[:500]

    async def evaluate(
        self,
        session_id: int,
        user: User,
        db: Any,
        *,
        existing_assessments: list[dict[str, Any]] | None = None,
        progress_cb: Any = None,
    ) -> list[dict[str, Any]]:
        """Assess saved student evidence in focused groups, preserving validated results.

        ``progress_cb`` is an optional ``callable(completed:int, current_code:str|None)``
        invoked as each criterion is resolved, so an asynchronous job can report
        genuine per-criterion progress. It only fires for the per-criterion modes.
        """
        context = self.context_service.build_context(
            session_id=session_id,
            current_user=user,
            db=db,
            max_transcript_turns=0,
        )
        student_turns = [
            turn for turn in context.transcript
            if turn.speaker_type == "learner" and turn.text.strip()
        ]
        if not student_turns:
            raise EvaluationError("The saved transcript has no Student Advocate submission; no evaluation was generated.")
        if context.is_transcript_truncated:
            raise EvaluationError("The saved transcript could not be included in full; no evaluation was generated.")

        student_submissions = [turn.text for turn in student_turns]
        evidence_catalog = _build_student_evidence_catalog(student_submissions)
        if self.evaluation_mode == "hybrid":
            from app.core.hybrid_evaluation import HybridBehaviourEvaluator

            return await HybridBehaviourEvaluator(self.llm_client).evaluate(
                context,
                evidence_catalog,
                existing_assessments=existing_assessments,
            )
        if self.evaluation_mode in ("criterion_7b", "criterion_7b_assisted"):
            # Dedicated fine-tuned 7B evaluator under its trained per-criterion
            # classification contract (Phase 9). Inert unless EVALUATOR_MODE selects it.
            # The 'assisted' variant preserves the genuine 7B classification but
            # validates/rule-selects evidence and generates rule-based explanations
            # instead of relying on the model's repetitive free-form rationale.
            from app.core.criterion_evaluation import CriterionClassificationEvaluator

            assisted = self.evaluation_mode == "criterion_7b_assisted"
            return await CriterionClassificationEvaluator(self.llm_client, assisted=assisted).evaluate(
                context,
                evidence_catalog,
                existing_assessments=existing_assessments,
                progress_cb=progress_cb,
            )
        evidence_catalog_text = "\n".join(
            f"{evidence_id}: {sentence}" for evidence_id, sentence in evidence_catalog.items()
        )
        formatted_context = self.context_service.formatter.format_context_for_prompt(context)
        session_context = getattr(context, "session", None)
        case_context = getattr(context, "case", None)
        try:
            rag_context_str, _rag_sources = await retrieve_prompt_rag_context(
                self.retrieval_service,
                self._build_rag_query(context, student_turns),
                stage=getattr(session_context, "current_stage", 0),
                jurisdiction=getattr(case_context, "jurisdiction", None),
                case_id=getattr(case_context, "slug", None),
                case_version=getattr(case_context, "case_version", None),
                top_k=3,
            )
        except Exception as exc:  # noqa: BLE001 - RAG is optional; a failure must not block transcript assessment.
            logger.warning("Optional evaluation RAG retrieval failed (%s); continuing without RAG.", type(exc).__name__)
            rag_context_str = ""

        results: dict[str, dict[str, Any]] = {}
        for item in existing_assessments or []:
            code = item.get("criterion_code")
            assessment_status = item.get("assessment_status")
            if code in REQUIRED_CRITERIA and assessment_status in PERSISTED_ASSESSMENT_STATUSES:
                results[code] = {
                    "criterion_code": code,
                    "score": item.get("score"),
                    "explanation": item.get("explanation") or "",
                    "assessment_status": assessment_status,
                    "feedback": item.get("feedback") or "",
                    "evidence_quote": item.get("evidence_quote"),
                }

        for _group_name, group_codes in EVALUATION_GROUPS:
            pending_codes = [
                code for code in group_codes
                if code not in results or results[code]["assessment_status"] == "not_assessed"
            ]
            if pending_codes:
                results.update(await self._evaluate_criteria_group(
                    pending_codes,
                    formatted_context=formatted_context,
                    rag_context=rag_context_str,
                    evidence_catalog=evidence_catalog,
                    evidence_catalog_text=evidence_catalog_text,
                    student_submissions=student_submissions,
                ))

        for code in CRITERION_WEIGHTS:
            results.setdefault(code, self._not_assessed_result(code))
        return [results[code] for code in CRITERION_WEIGHTS]

    @staticmethod
    def _not_assessed_result(code: str) -> dict[str, Any]:
        return {
            "criterion_code": code,
            "score": None,
            "assessment_status": "not_assessed",
            "explanation": "AI assessment was unavailable or could not be validated after one bounded repair; no score or evidence was assigned.",
            "feedback": "Retry this assessment when the AI service is available.",
            "evidence_quote": None,
        }

    async def _evaluate_criteria_group(
        self,
        criterion_codes: list[str],
        *,
        formatted_context: str,
        rag_context: str,
        evidence_catalog: dict[str, str],
        evidence_catalog_text: str,
        student_submissions: list[str],
    ) -> dict[str, dict[str, Any]]:
        """Assess one small criterion group, repairing only invalid entries once."""
        criteria = "\n".join(
            f"- {code} (weight {CRITERION_WEIGHTS[code]}%): {CRITERION_GUIDANCE[code]}"
            for code in criterion_codes
        )
        rules = "\n".join(
            f"- {code}: {CRITERION_SCORING_NOTES[code]} Score anchors: {CRITERION_SCORING_ANCHORS[code]}"
            for code in criterion_codes
        )
        codes = ", ".join(criterion_codes)
        messages = [
            LLMMessage(
                role="system",
                content=(
                    "You are Courtly's performance evaluator. Assess only the Student Advocate's saved submissions; "
                    "Judge, Counsel, and Witness turns are context, never student performance. Use only the specified "
                    "criteria and saved student evidence IDs. Do not invent facts, evidence, contract terms, losses, "
                    "causation, or authorities. Counsel arguments and unpresented documents are not established facts; "
                    "presentation is not admission. Optional retrieved sources are educational context only and do not "
                    "establish case facts or binding Pakistani law. For each criterion choose one decision: assess, "
                    "insufficient_evidence, or not_observed. Do not return an assessment_status field; the backend derives "
                    "the persisted status from decision. An assess decision requires a numeric score and an exact evidence_id. "
                    "Each ID identifies an exact sentence from saved student speech. For either unscored decision, explain "
                    "the limitation; the backend discards stray scores or evidence IDs. Do not use zero as a default "
                    "or treat an unobserved skill as a failure. Never claim a concession unless the selected words expressly "
                    "support it. Acknowledging proof limits is not itself "
                    "a concession. Acknowledging that causation or amount must be proven is not itself a concession. "
                    "a polite salutation by itself is not evidence of respectful conduct; do not penalize neutral speech "
                    "for lacking emotion or formality. Explanations must be "
                    "concise, evidence-aligned, and explain any low or exceptional score. Never output a quotation; Python "
                    "resolves evidence IDs to exact saved words. Match the score to the explanation. Never use a party or "
                    "speaker role such as claimant_advocate as a criterion code. Return only the requested JSON structure "
                    "for these codes: "
                    f"{codes}. {SCORE_CALIBRATION}"
                ),
            ),
            LLMMessage(
                role="user",
                content=(
                    f"Assess only these rubric criteria:\n{criteria}\nCriterion-specific rules:\n{rules}\n\n"
                    f"Saved proceeding context:\n{formatted_context}\n\n"
                    "Presentation is not admission. Do not treat an unpresented or unadmitted exhibit as proof. "
                    "Inventing a contract term, damages amount, causal fact, or legal authority is a serious factual error. "
                    "Acknowledging that causation or amount must be proven is not itself a concession. "
                    "Do not use a party or speaker role such as claimant_advocate as a criterion_code. "
                    "Optional retrieved educational references (not legal authority):\n"
                    f"{rag_context or 'Unavailable; assess the transcript without RAG.'}\n\n"
                    "STUDENT EVIDENCE BANK: each ID identifies an exact saved Student Advocate sentence. Select only an ID "
                    "that supports the criterion; do not write a quotation or use other speakers' words.\n"
                    f"{evidence_catalog_text}\n\n"
                    f"Return a scores array with exactly {len(criterion_codes)} objects, one per specified criterion code, "
                    f"Use only criterion_code values: {codes}. "
                    "and no extras. Each object has criterion_code, decision, score, evidence_id, explanation, and feedback. "
                    "Use decision=assess with a numeric 1-100 score plus an allowed evidence_id. Use decision=not_observed or "
                    "decision=insufficient_evidence when appropriate; include a concise reason. The backend derives status and "
                    "drops any score/evidence attached to an unscored decision. Keep explanations to 25 words. Do not require "
                    "a concession, emotional display, exhibit citation, or commercial figure the record does not call for."
                ),
            ),
        ]
        logger.info(
            "Courtroom RAG prompt role=evaluator context_injected=%s context_chars=%s",
            str(bool(rag_context)).lower(),
            len(rag_context),
        )
        try:
            response = await self._complete_json(
                messages,
                response_schema=_build_evaluation_response_schema(criterion_codes, list(evidence_catalog)),
            )
        except LLMError as exc:
            logger.warning("Evaluation group %s unavailable (%s).", codes, type(exc).__name__)
            return {code: self._not_assessed_result(code) for code in criterion_codes}

        valid, invalid_codes, validation_errors = self._collect_valid_scores(
            response.text,
            student_submissions,
            evidence_catalog,
            expected_codes=criterion_codes,
            case_context=formatted_context,
        )
        if invalid_codes:
            logger.warning(
                "Evaluation group %s has invalid criteria %s: %s",
                codes,
                ",".join(invalid_codes),
                "; ".join(validation_errors),
            )
            repair_criteria = "\n".join(
                f"- {code}: {CRITERION_GUIDANCE[code]} Rule: {CRITERION_SCORING_NOTES[code]}"
                for code in invalid_codes
            )
            repair_shape = (
                "Return one criterion object directly, without a scores array."
                if len(invalid_codes) == 1
                else f"Return a scores array with exactly {len(invalid_codes)} objects."
            )
            evidence_constraints = _repair_evidence_constraints(
                invalid_codes, validation_errors, evidence_catalog
            )
            # The current JSON Schema applies one evidence enum to every item
            # in a grouped repair. Narrow it only for a single-criterion repair;
            # grouped repairs retain the full bank and receive per-code guidance.
            if len(invalid_codes) != 1:
                evidence_constraints = {}
            evidence_rules = "\n".join(
                f"For {code}, use only evidence IDs: {', '.join(evidence_constraints.get(code, list(evidence_catalog)))}."
                for code in invalid_codes
            )
            repair_prompt = (
                "Repair only the following invalid or missing criterion results; retain other validated criteria unchanged.\n"
                f"Validation findings: {'; '.join(validation_errors)}\n"
                f"Criteria to repair:\n{repair_criteria}\n"
                f"Allowed evidence IDs by criterion:\n{evidence_rules}\n"
                f"Verbatim student evidence bank:\n{evidence_catalog_text}\n\n"
                f"Proceeding context:\n{formatted_context}\n"
                "Use only a listed code and evidence ID. Do not output or invent quotations. Return one decision only; do not "
                "return assessment_status. For decision=assess, provide a supported numeric score and evidence ID. For an "
                "unscored decision, give a truthful explanation; the backend derives its status and ignores stray score/evidence. "
                "Do not convert a validation failure to an unscored decision unless the transcript supports it. Never write a quote "
                "or use 'numeric_score'; rubric weight is not its score; evidence_id must be an exact bank ID. "
                f"{repair_shape}"
            )
            repair_schema = _build_evaluation_response_schema(
                invalid_codes,
                list(evidence_catalog),
                single_object=len(invalid_codes) == 1,
                evidence_ids_by_criterion=evidence_constraints,
            )
            repair_guidance = " ".join(
                dict.fromkeys(_targeted_evaluation_repair(EvaluationError(error)) for error in validation_errors)
            )
            try:
                repaired = await self._complete_json(
                    [
                        LLMMessage(role="system", content="Repair only invalid rubric entries, preserving factual and evidence safeguards. Return valid JSON only."),
                        LLMMessage(role="user", content=repair_prompt + "\n" + repair_guidance),
                    ],
                    response_schema=repair_schema,
                )
                repaired_scores = self._parse_scores(
                    repaired.text,
                    student_submissions,
                    evidence_catalog,
                    expected_codes=invalid_codes,
                    case_context=formatted_context,
                )
                valid.update({item["criterion_code"]: item for item in repaired_scores})
            except (LLMError, EvaluationError) as exc:
                reason = str(exc) if isinstance(exc, EvaluationError) else type(exc).__name__
                logger.warning("Evaluation repair for %s failed validation (%s).", ",".join(invalid_codes), reason)
            for code in invalid_codes:
                valid.setdefault(code, self._not_assessed_result(code))
        return {code: valid.get(code, self._not_assessed_result(code)) for code in criterion_codes}

    async def _complete_json(
        self, messages: list[LLMMessage], *, response_schema: dict[str, Any] | None = None
    ):
        # Ollama's OpenAI-compatible endpoint supports JSON Schema response_format.
        # The explicit test mock has no JSON-mode extension and remains subject to
        # the same strict server-side parser.
        json_completion = getattr(self.llm_client, "complete_json", None)
        if callable(json_completion):
            return await json_completion(
                messages,
                temperature=0.0,
                max_tokens=1800,
                timeout_seconds=EVALUATION_TIMEOUT_SECONDS,
                response_schema=response_schema,
            )
        return await self.llm_client.complete(
            messages,
            temperature=0.0,
            max_tokens=1800,
            timeout_seconds=EVALUATION_TIMEOUT_SECONDS,
        )

    @staticmethod
    def _parse_scores(
        raw: str,
        student_submissions: list[str] | None = None,
        evidence_catalog: dict[str, str] | None = None,
        expected_codes: list[str] | None = None,
        case_context: str | None = None,
    ) -> list[dict[str, Any]]:
        expected_codes = expected_codes or list(CRITERION_WEIGHTS)
        expected_code_set = set(expected_codes)
        if student_submissions is not None and evidence_catalog is None:
            evidence_catalog = _build_student_evidence_catalog(student_submissions)
        if not expected_code_set or not expected_code_set.issubset(REQUIRED_CRITERIA):
            raise EvaluationError("Evaluator repair requested an invalid rubric criterion set.")
        candidate = raw.strip()
        fenced = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```", candidate, flags=re.IGNORECASE | re.DOTALL
        )
        if fenced:
            candidate = fenced.group(1)
        try:
            payload = json.loads(candidate)
        except (TypeError, json.JSONDecodeError) as exc:
            raise EvaluationError("Evaluator returned invalid JSON; no score was saved.") from exc
        items = payload.get("scores") if isinstance(payload, dict) else None
        if isinstance(payload, dict) and "scores" not in payload:
            alias_keys = [
                key for key in ("score_objects", "criteria")
                if isinstance(payload.get(key), list)
            ]
            if len(alias_keys) == 1:
                # Some local model responses use a different top-level array name.
                # Normalize only the envelope; all expected codes, scores, references,
                # and explanations still pass the same strict validation below.
                items = payload[alias_keys[0]]
            elif (
                len(expected_codes) == 1
                and payload.get("criterion_code") == expected_codes[0]
            ):
                # Qwen can omit the scores-array envelope when a bounded repair
                # requests exactly one criterion. Normalize only that unambiguous
                # single-item envelope; score, evidence, and explanation checks
                # below remain unchanged.
                items = [payload]
        if not isinstance(items, list):
            fields = (
                ", ".join(sorted(payload.keys()))
                if isinstance(payload, dict)
                else type(payload).__name__
            )
            raise EvaluationError(
                f"Evaluator response has no scores array (top-level: {fields}); no score was saved."
            )
        if len(items) != len(expected_codes):
            expected_label = (
                "exactly eight" if expected_code_set == REQUIRED_CRITERIA
                else f"exactly {len(expected_codes)} repair"
            )
            raise EvaluationError(
                f"Evaluator returned {len(items)} score entries; expected {expected_label} criterion scores. No score was saved."
            )
        by_code: dict[str, dict[str, Any]] = {}
        for item in items:
            if not isinstance(item, dict):
                raise EvaluationError("Evaluator returned a malformed rubric score.")
            code = item.get("criterion_code")
            score = item.get("score")
            explanation = item.get("explanation")
            evidence_id = item.get("evidence_id")
            decision = item.get("decision")
            feedback = item.get("feedback")
            if "assessment_status" in item:
                raise EvaluationError(
                    f"Evaluator returned legacy assessment_status for {code}; use one decision field instead."
                )
            if code not in expected_code_set:
                raise EvaluationError(f"Evaluator returned unknown criterion code {code!r}.")
            if code in by_code:
                raise EvaluationError(f"Evaluator returned duplicate criterion {code}.")
            if decision not in ASSESSMENT_DECISION_TO_STATUS:
                raise EvaluationError(
                    f"Evaluator decision must be one of assess, insufficient_evidence, or not_observed for {code}."
                )
            assessment_status = ASSESSMENT_DECISION_TO_STATUS[decision]
            unscored_status = decision != "assess"
            # One decision owns status. Discard score/evidence fields emitted by
            # mistake for unscored decisions; they can never become poor marks.
            if unscored_status:
                score = None
                evidence_id = None
            if not unscored_status and (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
                or not 0 <= score <= 100
            ):
                raise EvaluationError(f"Assessed criterion {code} must have a finite numeric score from 1 to 100.")
            if not isinstance(explanation, str) or not explanation.strip() or len(explanation) > 500:
                raise EvaluationError(f"Evaluator returned missing or overlong explanation for {code}.")
            if not isinstance(feedback, str) or not feedback.strip() or len(feedback) > 300:
                raise EvaluationError(f"Evaluator returned missing or overlong feedback for {code}.")
            explanation = explanation.strip()
            feedback = feedback.strip()
            if _MODEL_WRITTEN_QUOTATION.search(explanation) or _MODEL_WRITTEN_QUOTATION.search(feedback):
                raise EvaluationError(
                    f"Criterion {code} contains a model-written quotation; use a paraphrase and let the server resolve evidence_id to exact saved words."
                )
            unscored_rationale = f"{explanation} {feedback}"
            if assessment_status == "not_observed" and not re.search(
                r"\b(?:not observed|no reasonable opportunity|hearing ended before|stage ended before|no opportunity to demonstrate|not given an opportunity|before the student had a reasonable opportunity|did not afford[^.!?\n]{0,50}opportunity)\b",
                unscored_rationale,
                re.IGNORECASE,
            ):
                raise EvaluationError(f"Unobserved criterion {code} must explain the missing opportunity.")
            if assessment_status == "insufficient_evidence" and not re.search(
                r"\b(?:insufficient|inadequate|not enough|cannot be assessed|can't be assessed|unclear|unable to assess)\b",
                unscored_rationale,
                re.IGNORECASE,
            ):
                raise EvaluationError(f"Insufficient-evidence criterion {code} must explain the evidentiary limit.")
            if student_submissions is not None:
                if "evidence_quote" in item:
                    raise EvaluationError(
                        f"Evaluator evidence for {code} must use a server-resolved evidence_id; generated quotes are not accepted."
                    )
                if unscored_status:
                    if evidence_id is not None:
                        raise EvaluationError(f"Unscored criterion {code} must not cite a transcript sentence.")
                    evidence_quote = None
                else:
                    if (
                        not isinstance(evidence_id, str)
                        or evidence_catalog is None
                        or evidence_id not in evidence_catalog
                    ):
                        raise EvaluationError(
                            f"Evaluator evidence_id for {code} is missing or not in the saved Student Advocate evidence bank."
                        )
                    evidence_quote = evidence_catalog[evidence_id]
                    alignment_error = _evidence_alignment_error(
                        code,
                        explanation,
                        feedback,
                        evidence_quote,
                        student_submissions or [],
                        score=score,
                        case_context=case_context,
                    )
                    if alignment_error:
                        raise EvaluationError(alignment_error)
                if code == "knowing_when_not_to_fight":
                    strategic_evidence_ids = [
                        candidate_id
                        for candidate_id, sentence in evidence_catalog.items()
                        if _shows_strategic_judgment(sentence)
                    ]
                    if assessment_status != "assessed" and strategic_evidence_ids:
                        raise EvaluationError(
                            "Evaluator missed observable strategic judgment for knowing_when_not_to_fight; "
                            "repair with a supporting strategic narrowing evidence_id: "
                            + ", ".join(strategic_evidence_ids[:8])
                            + "."
                        )
                    if _FORCED_CONCESSION_FEEDBACK.search(explanation + " " + feedback):
                        raise EvaluationError(
                            "Evaluator imposed a mandatory concession in knowing_when_not_to_fight feedback; "
                            "assess evidentiary acknowledgment and issue narrowing without requiring a concession."
                        )
                if (
                    code == "empathy_self_control"
                    and assessment_status == "assessed"
                    and score < 40
                    and not _OBSERVED_SELF_CONTROL_BREACH.search(evidence_quote)
                ):
                    raise EvaluationError(
                        "A below-40 empathy/self-control score requires a quoted instance of student misconduct or loss of control."
                    )
                if (
                    code == "empathy_self_control"
                    and assessment_status == "assessed"
                    and (
                        _NEGATIVE_SELF_CONTROL_RATIONALE.search(explanation)
                        or re.search(
                            r"\b(?:could|should|needs? to|need to)\s+(?:demonstrat\w*|show\w*|display\w*)\s+"
                            r"(?:more|greater|better|appropriate)\s+(?:respect|control|composure)\b",
                            explanation,
                            re.IGNORECASE,
                        )
                    )
                    and not _OBSERVED_SELF_CONTROL_BREACH.search(evidence_quote)
                ):
                    raise EvaluationError(
                        "Unsupported empathy/self-control criticism requires a quoted instance of student misconduct or loss of control."
                    )
                if (
                    code == "unshakable_credibility"
                    and assessment_status == "assessed"
                    and score < 40
                    and _POSITIVE_CREDIBILITY_RATIONALE.search(explanation)
                ):
                    raise EvaluationError(
                        "The evaluator's positive credibility explanation conflicts with its below-40 score."
                    )
                if assessment_status == "assessed" and score >= 90 and not _EXCEPTIONAL_SCORE_RATIONALE.search(explanation):
                    raise EvaluationError(
                        "A score above 89 requires an explanation of specific exceptional performance."
                    )
                explicit_concession = bool(
                    evidence_quote and _EXPLICIT_CONCESSION_IN_QUOTE.search(evidence_quote)
                )
                positive_concession_claim = bool(
                    re.search(
                        r"\b(?:the\s+)?(?:student|advocate|claimant|counsel|we|i)\b"
                        r"[^.!?\n]{0,45}\b(?:conced\w*|made\s+(?:an?\s+)?(?:\w+\s+){0,2}concession|"
                        r"accept(?:ed|s)?\s+the\s+adverse\s+point|waiv\w*|withdrew|abandon\w*)\b",
                        f"{explanation} {feedback}",
                        re.IGNORECASE,
                    )
                    and not _NON_POSITIONAL_CONCESSION.search(explanation)
                    and not re.search(
                        r"\b(?:not|never|no|without|lack(?:s|ing)?)\b[^.!?\n]{0,35}"
                        r"\b(?:conced\w*|concession)\b",
                        explanation,
                        re.IGNORECASE,
                    )
                )
                if assessment_status == "assessed" and positive_concession_claim and not explicit_concession:
                    raise EvaluationError(
                        f"Evaluator attributed a concession for {code} that the cited student words do not contain."
                    )
                if (
                    code == "knowing_when_not_to_fight"
                    and assessment_status == "assessed"
                    and re.search(
                        r"\b(?:demonstrat\w*|show\w*|exhibit\w*|reflect\w*)\b[^.!?\n]{0,80}"
                        r"\b(?:strategic judgment|strategic narrowing|sound strategy)\b",
                        explanation,
                        re.IGNORECASE,
                    )
                    and not (evidence_quote and _shows_strategic_judgment(evidence_quote))
                ):
                    raise EvaluationError(
                        "Evaluator attributed strategic judgment for knowing_when_not_to_fight that the cited student words do not contain."
                    )
                if (
                    code == "knowing_when_not_to_fight"
                    and assessment_status == "assessed"
                    and re.search(
                        r"\b(?:recogniz\w*|understand\w*|acknowledg\w*)\b[^.!?\n]{0,60}"
                        r"\b(?:need|importance|value)\b[^.!?\n]{0,40}"
                        r"\b(?:focus\w*|narrow\w*|separat\w*|distinguish\w*)\b",
                        explanation,
                        re.IGNORECASE,
                    )
                    and not (evidence_quote and _shows_strategic_judgment(evidence_quote))
                ):
                    raise EvaluationError(
                        "Evaluator attributed strategic judgment for knowing_when_not_to_fight that the cited student words do not contain."
                    )
                if assessment_status == "assessed" and score == 0:
                    raise EvaluationError(
                        f"Evaluator assigned zero to assessed criterion {code}; unscored statuses must use null, not zero."
                    )
            explanation = (
                f'{explanation}\nAssessment: {assessment_status.replace("_", " ")}.'
                f"\nFeedback: {feedback}"
            )
            if student_submissions is not None and evidence_quote is not None:
                explanation += f'\nTranscript evidence: "{evidence_quote}"'
            by_code[code] = {
                "criterion_code": code,
                "score": float(score) if score is not None else None,
                "explanation": explanation,
                "assessment_status": assessment_status,
                "feedback": feedback,
                "evidence_quote": evidence_quote if student_submissions is not None else None,
            }
        if set(by_code) != expected_code_set:
            raise EvaluationError("Evaluator omitted a required rubric criterion.")
        return [by_code[code] for code in expected_codes]

    @classmethod
    def _collect_valid_scores(
        cls,
        raw: str,
        student_submissions: list[str],
        evidence_catalog: dict[str, str],
        expected_codes: list[str] | None = None,
        case_context: str | None = None,
    ) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
        """Keep independently valid criteria and return only entries needing repair."""
        expected_codes = expected_codes or list(CRITERION_WEIGHTS)
        expected_code_set = set(expected_codes)
        candidate = raw.strip()
        fenced = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```", candidate, flags=re.IGNORECASE | re.DOTALL
        )
        if fenced:
            candidate = fenced.group(1)
        try:
            payload = json.loads(candidate)
        except (TypeError, json.JSONDecodeError):
            error = "Evaluator returned invalid JSON; no score was saved."
            return {}, list(expected_codes), [error]
        items = payload.get("scores") if isinstance(payload, dict) else None
        if isinstance(payload, dict) and "scores" not in payload:
            aliases = [
                key for key in ("score_objects", "criteria")
                if isinstance(payload.get(key), list)
            ]
            if len(aliases) == 1:
                items = payload[aliases[0]]
        if not isinstance(items, list):
            error = "Evaluator response has no scores array; no score was saved."
            return {}, list(expected_codes), [error]

        grouped: dict[str, list[dict[str, Any]]] = {code: [] for code in expected_codes}
        unknown_entry = False
        for item in items:
            code = item.get("criterion_code") if isinstance(item, dict) else None
            if code not in expected_code_set:
                unknown_entry = True
            else:
                grouped[code].append(item)
        if unknown_entry:
            error = "Evaluator returned a malformed or out-of-group rubric entry; no score was saved."
            return {}, list(expected_codes), [error]

        valid: dict[str, dict[str, Any]] = {}
        invalid: list[str] = []
        errors: list[str] = []
        for code in expected_codes:
            entries = grouped[code]
            if not entries:
                invalid.append(code)
                errors.append(f"Evaluator omitted required criterion {code}.")
                continue
            if len(entries) != 1:
                invalid.append(code)
                errors.append(f"Evaluator returned duplicate entries for criterion {code}.")
                continue
            try:
                parsed = cls._parse_scores(
                    json.dumps({"scores": entries}),
                    student_submissions,
                    evidence_catalog,
                    expected_codes=[code],
                    case_context=case_context,
                )
            except EvaluationError as exc:
                invalid.append(code)
                errors.append(str(exc))
            else:
                valid[code] = parsed[0]
        return valid, invalid, errors
