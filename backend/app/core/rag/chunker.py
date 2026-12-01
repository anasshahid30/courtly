"""
Courtly RAG — Document Chunker.

Responsibility: Convert a raw text document into a list of DocumentChunks.

Design:
  - Cleans whitespace and normalises encoding.
  - Splits on structural boundaries (double newlines / section headings) first.
  - Applies a sliding-window character budget within each section.
  - Preserves heading context in every chunk so LLM context is not ambiguous.
  - Attaches metadata to every chunk.
  - Produces stable chunk_id values derived from document_id + sequence
    so re-ingestion is idempotent.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from app.core.rag.models import DocumentChunk, DocumentMetadata

# ── Text cleaning ─────────────────────────────────────────────────────────────


def clean_text(raw: str) -> str:
    """
    Normalises a raw document string:
    - Unicode NFKC normalisation (removes ligatures, normalises spaces).
    - Collapses runs of whitespace within lines.
    - Preserves paragraph breaks (double newlines).
    - Removes trailing whitespace from each line.
    - Strips the document as a whole.
    """
    # Unicode normalisation
    text = unicodedata.normalize("NFKC", raw)
    # Normalise line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse multiple blank lines to at most two
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Remove trailing whitespace per line
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)
    # Collapse multiple spaces within a line (but not newlines)
    text = re.sub(r"[^\S\n]+", " ", text)
    return text.strip()


def is_heading(line: str) -> bool:
    """
    Returns True if the line looks like a section heading.
    Heuristics: starts with '#', or is short (< 80 chars) and ends without
    terminal punctuation, and the next line is blank.
    """
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith("#"):
        return True
    # Numbered headings like "1. Contract Formation" or "1.1 Offer"
    return bool(re.match(r"^\d+(\.\d+)*\.?\s+[A-Z]", stripped) and len(stripped) < 80)


# ── Chunking ──────────────────────────────────────────────────────────────────


def chunk_document(
    text: str,
    metadata: DocumentMetadata,
    chunk_size: int = 800,
    chunk_overlap: int = 100,
) -> list[DocumentChunk]:
    """
    Splits cleaned text into overlapping chunks, preserving section headings.

    Algorithm:
      1. Split the document into structural sections at heading boundaries.
      2. Within each section, apply a sliding window of `chunk_size` characters
         with `chunk_overlap` lookback.
      3. Each chunk carries the section heading for context.
      4. Assign a stable chunk_id from the document_id + sequence.
    """
    cleaned = clean_text(text)
    if not cleaned:
        return []

    sections = _split_into_sections(cleaned)
    chunks: list[DocumentChunk] = []
    sequence = 0

    for section_heading, section_body in sections:
        section_chunks = _chunk_section(
            section_heading=section_heading,
            body=section_body,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        for chunk_text in section_chunks:
            if not chunk_text.strip():
                continue
            chunk_id = _make_chunk_id(metadata.document_id, sequence)
            chunk_meta = metadata.model_copy(
                update={"section": section_heading or metadata.section}
            )
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=metadata.document_id,
                    sequence=sequence,
                    text=chunk_text.strip(),
                    metadata=chunk_meta,
                )
            )
            sequence += 1

    return chunks


def _split_into_sections(text: str) -> list[tuple[str | None, str]]:
    """
    Splits text into (heading, body) pairs at heading boundaries.
    Returns [(heading_or_None, body_text), ...].
    """
    lines = text.split("\n")
    sections: list[tuple[str | None, str]] = []
    current_heading: str | None = None
    current_body_lines: list[str] = []

    for line in lines:
        if is_heading(line):
            # Save previous section
            body = "\n".join(current_body_lines).strip()
            if body or current_heading is not None:
                sections.append((current_heading, body))
            current_heading = line.strip().lstrip("#").strip()
            current_body_lines = []
        else:
            current_body_lines.append(line)

    # Remaining
    body = "\n".join(current_body_lines).strip()
    if body or current_heading is not None:
        sections.append((current_heading, body))

    # If no sections were found, treat entire text as one section
    if not sections:
        sections = [(None, text)]

    return sections


def _chunk_section(
    section_heading: str | None,
    body: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    """
    Applies sliding-window chunking to a single section body.
    Prepends the section heading to every chunk for context.
    """
    prefix = f"{section_heading}\n\n" if section_heading else ""
    if not body:
        if prefix:
            return [prefix.strip()]
        return []

    # Try to split on paragraph boundaries first
    paragraphs = [p.strip() for p in re.split(r"\n\n+", body) if p.strip()]

    if not paragraphs:
        return [prefix + body] if (prefix + body).strip() else []

    chunks: list[str] = []
    current = prefix
    for para in paragraphs:
        candidate = current + para + "\n\n"
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current.strip():
                chunks.append(current.strip())
            # If the paragraph itself is longer than chunk_size, subdivide it
            if len(prefix + para) > chunk_size:
                sub_chunks = _hard_split(prefix + para, chunk_size, chunk_overlap)
                chunks.extend(sub_chunks)
                current = prefix
            else:
                # Start a new chunk with overlap from end of previous chunk
                if chunks:
                    overlap_text = _tail_chars(chunks[-1], chunk_overlap)
                    current = prefix + overlap_text + para + "\n\n"
                else:
                    current = prefix + para + "\n\n"

    if current.strip():
        chunks.append(current.strip())

    return chunks if chunks else [(prefix + body).strip()] if (prefix + body).strip() else []


def _hard_split(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Character-level sliding window split as a fallback for very long paragraphs."""
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = end - chunk_overlap
    return [c for c in chunks if c]


def _tail_chars(text: str, n: int) -> str:
    """Returns the last n characters of text, up to the nearest word boundary."""
    if len(text) <= n:
        return text
    tail = text[-n:]
    # Try to start at a word boundary
    space_idx = tail.find(" ")
    if space_idx > 0:
        return tail[space_idx + 1 :]
    return tail


def _make_chunk_id(document_id: str, sequence: int) -> str:
    """Stable chunk identifier derived from document_id and sequence number."""
    raw = f"{document_id}::{sequence}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]
