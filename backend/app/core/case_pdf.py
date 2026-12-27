"""Small, deterministic PDF renderer for canonical Courtly case data."""

from __future__ import annotations

import re
from typing import Any

import fitz

PAGE_WIDTH = 595.0
PAGE_HEIGHT = 842.0
LEFT = 54.0
RIGHT = 54.0
TOP = 68.0
BOTTOM = 58.0
INK = (0.07, 0.12, 0.16)
MUTED = (0.31, 0.39, 0.43)
TEAL = (0.10, 0.24, 0.28)
GOLD = (0.68, 0.49, 0.20)


def _plain(text: str) -> str:
    """Keep content readable with the built-in PDF fonts on every platform."""
    return (
        str(text)
        .replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2022", "-")
        .replace("\u00a0", " ")
    )


def _wrap(text: str, width: float, size: float, font: str) -> list[str]:
    lines: list[str] = []
    for paragraph in _plain(text).splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        line = words[0]
        for word in words[1:]:
            candidate = f"{line} {word}"
            if fitz.get_text_length(candidate, fontname=font, fontsize=size) <= width:
                line = candidate
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def _new_page(pdf: fitz.Document, case_title: str, label: str) -> tuple[fitz.Page, float]:
    page = pdf.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    page.draw_line((LEFT, 42), (PAGE_WIDTH - RIGHT, 42), color=GOLD, width=1.2)
    page.insert_text((LEFT, 31), "COURTLY  |  FICTIONAL EDUCATIONAL MATERIAL", fontname="hebo", fontsize=8, color=TEAL)
    short_title = _plain(case_title)
    page.insert_text((LEFT, 57), short_title[:84], fontname="helv", fontsize=8, color=MUTED)
    y = TOP
    if label:
        page.insert_text((LEFT, y), _plain(label), fontname="hebo", fontsize=8.5, color=GOLD)
        y += 18
    return page, y


def _write_block(
    pdf: fitz.Document,
    page: fitz.Page,
    y: float,
    text: str,
    *,
    font: str = "helv",
    size: float = 9.4,
    color: tuple[float, float, float] = INK,
    gap: float = 5.5,
    case_title: str,
    label: str,
) -> tuple[fitz.Page, float]:
    width = PAGE_WIDTH - LEFT - RIGHT
    line_height = size * 1.42
    for line in _wrap(text, width, size, font):
        if y + line_height > PAGE_HEIGHT - BOTTOM:
            page, y = _new_page(pdf, case_title, label)
        if line:
            page.insert_text((LEFT, y + size), line, fontname=font, fontsize=size, color=color)
        y += line_height
    return page, y + gap


def _write_document(
    pdf: fitz.Document,
    case_title: str,
    item: dict[str, Any],
    *,
    start_new_page: bool = True,
) -> fitz.Page:
    page, y = _new_page(pdf, case_title, "CASE MATERIAL")
    title = _plain(item.get("title") or "Untitled document")
    page.insert_text((LEFT, y + 20), title[:100], fontname="tiro", fontsize=19, color=INK)
    y += 38
    meta = "   |   ".join(
        part for part in (
            f"Reference: {item.get('id', 'Not assigned')}",
            f"Date: {item.get('date', 'Not supplied')}",
            f"Type: {item.get('document_type', 'Case document')}",
        ) if part
    )
    page, y = _write_block(pdf, page, y, meta, size=8, color=MUTED, gap=14, case_title=case_title, label="CASE MATERIAL")
    description = _plain(item.get("description", ""))
    if description:
        page, y = _write_block(pdf, page, y, description, size=9, color=MUTED, gap=10, case_title=case_title, label="CASE MATERIAL")
    content = _plain(item.get("content", ""))
    if not content:
        content = "Full text is not supplied in this document. Use the stated summary and preserve its evidentiary limits."
    for block in re.split(r"\n\s*\n", content):
        page, y = _write_block(pdf, page, y, block.strip(), size=9.25, color=INK, gap=6, case_title=case_title, label="CASE MATERIAL")
    return page


def render_case_pdf(case_data: dict[str, Any], document_id: str | None = None) -> bytes:
    """Render one document or a full case bundle from the canonical JSON."""
    case_title = str(case_data.get("title") or "Courtly Case File")
    documents = case_data.get("documents") if isinstance(case_data.get("documents"), list) else []
    if document_id is not None:
        documents = [item for item in documents if isinstance(item, dict) and item.get("id") == document_id]
        if not documents:
            raise KeyError(document_id)

    pdf = fitz.open()
    cover = pdf.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    cover.draw_rect(fitz.Rect(0, 0, PAGE_WIDTH, 13), color=TEAL, fill=TEAL)
    cover.insert_text((LEFT, 102), "COURTLY  |  LEGAL PRACTICE ENVIRONMENT", fontname="hebo", fontsize=10, color=TEAL)
    cover.insert_textbox(
        fitz.Rect(LEFT, 150, PAGE_WIDTH - RIGHT, 280),
        _plain(case_title),
        fontname="tiro", fontsize=28, color=INK, lineheight=1.2,
    )
    cover.insert_text((LEFT, 314), f"CASE REFERENCE  {case_data.get('case_reference', 'COURTLY EDUCATIONAL')}", fontname="hebo", fontsize=9, color=GOLD)
    cover.insert_text((LEFT, 342), f"LEVEL {case_data.get('level_number', '')}  |  {case_data.get('practice_area', 'Commercial Law')}", fontname="helv", fontsize=10, color=MUTED)
    cover.insert_textbox(
        fitz.Rect(LEFT, 385, PAGE_WIDTH - RIGHT, 545),
        _plain(case_data.get("summary", "")),
        fontname="helv", fontsize=11, color=INK, lineheight=1.35,
    )
    cover.draw_rect(fitz.Rect(LEFT, 610, PAGE_WIDTH - RIGHT, 704), color=(0.88, 0.89, 0.88), fill=(0.98, 0.98, 0.97), width=0.7)
    cover.insert_textbox(
        fitz.Rect(LEFT + 14, 626, PAGE_WIDTH - RIGHT - 14, 692),
        "FICTIONAL EDUCATIONAL SIMULATION. This case file is designed for learning and advocacy practice. It is not legal advice, not a real dispute, and not an authentic court record. Legal provisions must be read from the cited official source.",
        fontname="helv", fontsize=9, color=MUTED, lineheight=1.35,
    )

    if document_id is None:
        narrative = case_data.get("main_narrative")
        if isinstance(narrative, str) and narrative.strip():
            page, y = _new_page(pdf, case_title, "MAIN DOSSIER")
            page.insert_text((LEFT, y + 20), "Case dossier", fontname="tiro", fontsize=22, color=INK)
            y += 42
            for block in re.split(r"\n\s*\n", narrative.strip()):
                page, y = _write_block(pdf, page, y, block, size=9.4, gap=7, case_title=case_title, label="MAIN DOSSIER")

        for section_name, items in (
            ("Chronology", case_data.get("chronology", [])),
            ("Legal reference booklet", case_data.get("legal_authorities", [])),
        ):
            if items:
                page, y = _new_page(pdf, case_title, "STUDENT REFERENCE")
                page.insert_text((LEFT, y + 20), section_name, fontname="tiro", fontsize=19, color=INK)
                y += 36
                for item in items:
                    text = item if isinstance(item, str) else " | ".join(f"{key}: {value}" for key, value in item.items() if value not in (None, ""))
                    page, y = _write_block(pdf, page, y, text, size=8.8, gap=7, case_title=case_title, label="STUDENT REFERENCE")

    for item in documents:
        if isinstance(item, dict):
            _write_document(pdf, case_title, item)

    total = len(pdf)
    for index, page in enumerate(pdf, start=1):
        page.draw_line((LEFT, PAGE_HEIGHT - 39), (PAGE_WIDTH - RIGHT, PAGE_HEIGHT - 39), color=(0.82, 0.84, 0.84), width=0.45)
        page.insert_text((LEFT, PAGE_HEIGHT - 24), "Courtly | Fictional educational case material", fontname="helv", fontsize=7.5, color=MUTED)
        page.insert_text((PAGE_WIDTH - RIGHT - 76, PAGE_HEIGHT - 24), f"Page {index} of {total}", fontname="helv", fontsize=7.5, color=MUTED)
    result = pdf.tobytes(garbage=4, deflate=True)
    pdf.close()
    return result
