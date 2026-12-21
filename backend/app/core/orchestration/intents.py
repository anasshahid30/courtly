"""Small, deterministic recognition of explicit courtroom procedure requests."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any


@dataclass(frozen=True)
class ProceduralIntent:
    kind: str
    has_substantive_argument: bool


_INTENT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "call_client_representative",
        re.compile(
            r"\b(?:call|invite|examine|question|have|permit|request permission to examine)\b"
            r".{0,65}\b(?:my|our|the)?\s*client(?:\s+representative)?\b|"
            r"\bclient(?:\s+representative)?\b.{0,55}\b(?:testify|take the stand|be examined)\b|"
            r"\b(?:call|examine|question)\s+(?:the\s+)?representative\s+of\s+(?:my|our)\s+client\b|"
            r"\b(?:call|invite|examine|question)\s+(?:the\s+)?(?:authorized|authorised|client\s+)?representative\s+of\s+[a-z][\w& .'-]{1,70}",
            re.IGNORECASE,
        ),
    ),
    (
        "objection",
        re.compile(
            r"\b(?:i\s+)?object\b\s*(?:[,.:;]|\b(?:to|because|that|on)\b|$)|\bobjection\b",
            re.IGNORECASE,
        ),
    ),
    (
        "cross_examination",
        re.compile(
            r"\bcross[- ]?examin(?:e|ation|ing)\b|\bquestion\s+(?:the\s+)?(?:opposing|defence|defense)\s+witness\b",
            re.IGNORECASE,
        ),
    ),
    (
        "call_witness",
        re.compile(
            r"\b(?:call|invite|examine|question)\b.{0,55}\b(?:my|our|the|a|an)?\s*(?:witness|withness|expert|specialist|testify|testimony|take the stand)\b|"
            r"\b(?:would like|want|request permission)\b.{0,60}\b(?:witness|withness|testify|take the stand)\b|"
            r"\b(?:call|invite|examine|question)\b.{0,55}\bto\s+(?:testify|take the stand)\b|"
            r"\b(?:i\s+(?:call|invite)|may i call|please call|i request permission to examine)\s+(?:mr|mrs|ms|miss|dr|professor)\.?\s+[a-z][a-z'-]*(?:\s+[a-z][a-z'-]*)?\b|"
            r"\b[a-z][a-z'-]*(?:\s+[a-z][a-z'-]*)?\s+to testify\b",
            re.IGNORECASE,
        ),
    ),
    (
        "present_exhibit",
        re.compile(
            r"\b(?:present|tender|submit|produce|file)\b.{0,55}\b(?:exhibit|document|evidence|bundle item)\b|"
            r"\b(?:exhibit|document|evidence)\b.{0,45}\b(?:present|tender|submit|produce|file)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "advance_proceedings",
        re.compile(
            r"\b(?:advance|move|proceed|go)\b.{0,35}\b(?:next stage|proceedings|hearing)\b|"
            r"\b(?:next stage|advance the stage)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "closing_submissions",
        re.compile(r"\b(?:closing|final)\s+submissions?\b|\bclose\s+(?:my|our|the)\s+case\b", re.IGNORECASE),
    ),
    (
        "request_judgment",
        re.compile(r"\b(?:request|ask for|seek|deliver|give)\b.{0,35}\b(?:judgment|judgement|verdict)\b", re.IGNORECASE),
    ),
    (
        "clarification",
        re.compile(
            r"\b(?:please|could you|could the court|may i|can the court)\s+clarify\b|"
            r"\brequest(?:ing)?\s+clarification\b|\bi(?:'m| am)\s+unclear\s+(?:about|on)\b",
            re.IGNORECASE,
        ),
    ),
)

_SUBSTANTIVE_MARKER = re.compile(
    r"\b(?:contract|delivery|delay|late|breach|liability|causation|cause|damage|damages|"
    r"sensor|quality|testing|notice|compensation|loss|payment|mitigation|fault)\b",
    re.IGNORECASE,
)

_DIRECT_QUESTION = re.compile(
    r"^\s*(?:who|what|when|where|why|how|which|did|does|do|is|are|was|were|can|could|would|will|have|has|had)\b|"
    r"^\s*(?:please\s+)?(?:tell|explain|describe|confirm|identify|state)\b|"
    r"\bplease\s+(?:tell|explain|describe|confirm|identify|state)\b|"
    r"\b(?:ask|tell me)\b[^.!?]{0,30}\b(?:whether|if|what|when|where|why|how)\b|\?",
    re.IGNORECASE,
)


def detect_procedural_intent(text: str | None, witness_names: list[str] | None = None) -> ProceduralIntent | None:
    """Return only high-confidence explicit actions; ordinary arguments stay on the AI path."""
    if not isinstance(text, str) or not text.strip():
        return None
    kind = next((name for name, pattern in _INTENT_PATTERNS if pattern.search(text)), None)
    if kind is None and witness_names:
        lowered = text.casefold()
        explicit_action = re.search(
            r"\b(?:call|invite|examine|question|ask|request permission)\b|\bto testify\b|\btake the stand\b",
            text,
            re.IGNORECASE,
        )
        candidate = extract_requested_witness_name(text)
        known_reference = resolve_witness_reference(
            candidate,
            [{"name": name} for name in witness_names if name],
        ) if candidate else None
        names_mentioned = any(name and name.casefold() in lowered for name in witness_names)
        if explicit_action and (names_mentioned or known_reference is not None):
            kind = "call_witness"
    if kind is None:
        return None
    return ProceduralIntent(kind=kind, has_substantive_argument=bool(_SUBSTANTIVE_MARKER.search(text)))


def is_direct_witness_question(text: str | None) -> bool:
    """Identify question-shaped utterances that can be sent to a sworn witness."""
    return isinstance(text, str) and bool(_DIRECT_QUESTION.search(text.strip()))


def extract_requested_witness_name(text: str | None, witness_names: list[str] | None = None) -> str | None:
    """Extract an explicit named witness after a call, invitation, examination, or question verb."""
    if not isinstance(text, str):
        return None
    for name in witness_names or []:
        if name and name.casefold() in text.casefold():
            return name
    patterns = (
        r"\b(?:call|invite|examine|question)\s+((?:mr|mrs|ms|miss|dr|professor)\.?\s+[A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*)?)",
        r"\b(?:call|invite|examine|question)\s+(?!my\b|our\b|the\b|a\b|an\b|first\b|next\b|opposing\b|defence\b|defense\b)([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*)?)",
        r"\b(?:like|want|request permission)\s+([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*)?)\s+to\s+(?:testify|speak|take the stand)\b",
        r"\b([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*)?)\s+to testify\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            candidate = " ".join(match.group(1).strip(" ,.!?").split())
            if candidate.casefold() not in {"my witness", "our witness", "the witness", "a witness", "my", "our", "the"}:
                return candidate
    return None


def resolve_witness_reference(candidate: str | None, witnesses: list[Any]) -> Any | None:
    """Match a dossier witness exactly or tolerate a clear ASR spelling variation."""
    if not candidate:
        return None

    def witness_name(witness: Any) -> str:
        if isinstance(witness, dict):
            return str(witness.get("name", ""))
        return str(getattr(witness, "name", ""))

    normalized_candidate = " ".join(re.findall(r"[a-z0-9]+", candidate.casefold()))
    if not normalized_candidate:
        return None
    ranked: list[tuple[float, Any]] = []
    for witness in witnesses:
        name = witness_name(witness)
        normalized_name = " ".join(re.findall(r"[a-z0-9]+", name.casefold()))
        if not normalized_name:
            continue
        if normalized_candidate == normalized_name:
            return witness
        candidate_words = normalized_candidate.split()
        name_words = normalized_name.split()
        if len(candidate_words) == 1:
            score = max((SequenceMatcher(None, candidate_words[0], word, autojunk=False).ratio() for word in name_words), default=0.0)
            if score >= 0.78:
                ranked.append((score, witness))
            continue
        token_scores = [
            max((SequenceMatcher(None, word, target, autojunk=False).ratio() for target in name_words), default=0.0)
            for word in candidate_words
        ]
        score = sum(token_scores) / max(len(candidate_words), len(name_words))
        if score >= 0.78:
            ranked.append((score, witness))
    ranked.sort(key=lambda item: item[0], reverse=True)
    if not ranked or (len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.08):
        return None
    return ranked[0][1]
