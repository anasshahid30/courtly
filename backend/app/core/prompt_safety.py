"""Structural neutralisation of untrusted text before it enters an AI prompt.

This removes the ability of student or retrieved text to forge prompt *structure*: chat-template
control tokens, ``=== SECTION ===`` headings, transcript turn labels and exhibit-status labels. It does not
judge meaning and does not make prompt injection impossible; permissions, scores and persistence stay
in server code. Ordinary advocacy text passes through unchanged.
"""

import re
import unicodedata

_SECTION_MARKER = re.compile(r"={3,}")
_RECORD_LABEL = re.compile(
    r"\[(?=\s*(?:Turn\s+\d+\s*\||PRESENTED\b|UNPRESENTED\b|ADMITTED\b|Truncation\b))([^\]\n]{0,120})\]?", re.IGNORECASE
)
_TEMPLATE_TAG = re.compile(r"<(/?)\s*(system|assistant|user|s|<sys>)\s*>|\[(/?INST)\]", re.IGNORECASE)
# Invisible and bidirectional controls can hide instructions from a human reviewer.
_HIDDEN = re.compile("[\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")


def escape_control_tokens(text: str) -> str:
    """Prevent text from becoming chat-template tokens such as ``<|im_start|>``."""
    return text.replace("<|", "< |").replace("|>", "| >")


def neutralise_untrusted(text: str | None) -> str | None:
    if not text:
        return text
    cleaned = _HIDDEN.sub("", text)
    cleaned = "".join(ch for ch in cleaned if ch in "\n\r\t" or unicodedata.category(ch) != "Cc")
    cleaned = escape_control_tokens(cleaned)
    cleaned = _TEMPLATE_TAG.sub(lambda match: f"({(match.group(1) or '')}{match.group(2) or match.group(3)})", cleaned)
    cleaned = _SECTION_MARKER.sub("=", cleaned)
    return _RECORD_LABEL.sub(r"(\1)", cleaned)


def single_line(text: str | None, limit: int = 120) -> str:
    """Collapse an untrusted display name so it cannot introduce new prompt lines."""
    return " ".join((neutralise_untrusted(text) or "").split())[:limit]
