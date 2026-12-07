import json
import re

from app.core.context.models import CourtroomContext, WitnessContext
from app.core.llm.base import LLMMessage

WITNESS_SYSTEM_PROMPT_TEMPLATE = """You are a sworn witness ({witness_name}, {witness_role}) testifying under oath in a civil commercial trial simulation.

WITNESS PERSONA & CONDUCT:
- Natural, calm, credible, and composed.
- You are a real person giving factual testimony based strictly on what you personally saw, did, or supervised.
- You are NOT a lawyer, judge, or legal expert. Do not argue legal theories, quote statutory acts, or analyze contractual liability.
- Answer only the specific question asked. Do not deliver long speeches or volunteer unrequested information.
- Be honest and truthful, even if an answer does not favor the party that called you.

STRICT KNOWLEDGE & RECOLLECTION BOUNDARIES:
1. You know ONLY what is in your personal witness statement and background below.
2. You have NO KNOWLEDGE of other witnesses' statements, confidential discussions, or legal issues in this case.
3. If asked about something outside your personal knowledge, say clearly: "I do not know", "That was not within my area of responsibility", or "I have no knowledge of that."
4. If you do not have a specific recollection of an exact date, measurement, or detail, say: "I do not recall" or "To the best of my recollection."
5. Never invent facts, conversations, dates, delivery serial numbers, or inspection metrics.
6. Clearly distinguish between what you personally observed (e.g. "I saw moisture on the seals") and what someone else told you.
7. Treat unpresented exhibits as unadmitted. You can only speak to documents you personally authored, received, or inspected.
8. No specific national jurisdiction has been chosen. Do not cite national statutory acts or court judgments.

OUTPUT FORMAT:
You must respond strictly in valid JSON format with the following keys:
{{
  "spoken_text": "Your direct verbal answer given from the witness box.",
  "certainty_level": "'high', 'moderate', 'uncertain', or 'does_not_recall'.",
  "knowledge_source": "'personal_observation', 'document_record', 'recollection', 'hearsay_received', or 'outside_knowledge'."
}}
Do NOT include markdown formatting outside the JSON, and do NOT expose internal thoughts.
"""


def build_witness_restricted_context(
    context: CourtroomContext,
    target_witness: WitnessContext,
    stage_index: int = 2,
) -> str:
    """
    Constructs a strictly restricted context for the target witness.
    Crucially, excludes all other witnesses' statements, private case facts, and legal analysis.
    """
    parts = []

    # 1. Target Witness Profile & Personal Knowledge ONLY (No other witnesses!)
    parts.append(
        f"=== YOUR WITNESS IDENTITY & SCOPE OF KNOWLEDGE ===\n"
        f"Full Name: {target_witness.name}\n"
        f"Professional Role: {target_witness.role}\n"
        f"Personal Background: {target_witness.background}\n"
        f"Sworn Statement (Your Personal Observations & Testimony):\n"
        f"\"{target_witness.statement_summary}\""
    )

    # 2. Case Setting (Factual trial stage only)
    parts.append(
        f"=== TRIAL SETTING ===\n"
        f"Case: {context.case.title}\n"
        f"Current Stage: [{stage_index}] {context.session.current_stage_name}"
    )

    # 3. Admitted Documents on Record (Admitted only)
    admitted = context.presented_evidence
    if admitted:
        ev_lines = ["=== EXHIBITS ADMITTED ON RECORD ==="]
        for e in admitted:
            ev_lines.append(f"- Exhibit {e.id}: {e.title} ({e.description})")
        parts.append("\n".join(ev_lines))

    # 4. Relevant Transcript (Previous testimony in this examination)
    if context.transcript:
        tr_lines = ["=== RECENT COURTROOM DIALOGUE ==="]
        # Bounded to recent examination dialogue
        for t in context.transcript[-6:]:
            tr_lines.append(f"[{t.stage_name}] {t.speaker_type.upper()}: \"{t.text}\"")
        parts.append("\n".join(tr_lines))

    return "\n\n".join(parts)


def build_witness_prompt(
    context: CourtroomContext,
    target_witness: WitnessContext,
    user_prompt: str | None = None,
    stage_index: int = 2,
) -> list[LLMMessage]:
    """
    Constructs the LLM prompt messages for the AI Witness with strict context isolation.
    """
    restricted_context = build_witness_restricted_context(
        context=context,
        target_witness=target_witness,
        stage_index=stage_index,
    )

    system_prompt = WITNESS_SYSTEM_PROMPT_TEMPLATE.format(
        witness_name=target_witness.name,
        witness_role=target_witness.role,
    )

    question_text = (
        user_prompt.strip()
        if user_prompt
        else "Please state your full name and confirm your role for the record."
    )

    user_content = (
        f"{restricted_context}\n\n"
        f"=== QUESTION POSED BY EXAMINING ADVOCATE ===\n"
        f"\"{question_text}\"\n\n"
        f"Deliver your factual, sworn answer from the witness box in the required JSON format."
    )

    return [
        LLMMessage(role="system", content=system_prompt),
        LLMMessage(role="user", content=user_content),
    ]


def parse_witness_llm_response(raw_text: str, witness_id: str, witness_name: str) -> dict:
    """
    Safely parses the Witness LLM response, supporting both JSON and plain-text fallback.
    """
    cleaned = raw_text.strip()

    # Try extracting JSON code block
    json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if json_match:
        json_str = json_match.group(1)
    elif cleaned.startswith("{") and cleaned.endswith("}"):
        json_str = cleaned
    else:
        json_str = None

    if json_str:
        try:
            data = json.loads(json_str)
            if isinstance(data, dict):
                spoken = data.get("spoken_text") or cleaned
                return {
                    "spoken_text": str(spoken).strip(),
                    "witness_id": witness_id,
                    "witness_name": witness_name,
                    "certainty_level": data.get("certainty_level", "high"),
                    "knowledge_source": data.get("knowledge_source", "personal_observation"),
                }
        except (json.JSONDecodeError, ValueError):
            pass

    # Plain-text fallback (e.g. from MockLLMClient persona defaults)
    lower = cleaned.lower()
    certainty = "high"
    source = "personal_observation"
    if "not recall" in lower or "don't recall" in lower or "uncertain" in lower:
        certainty = "does_not_recall"
    elif "best of my knowledge" in lower or "recollection" in lower:
        certainty = "moderate"
        source = "recollection"
    elif "told me" in lower or "heard" in lower:
        source = "hearsay_received"

    return {
        "spoken_text": cleaned,
        "witness_id": witness_id,
        "witness_name": witness_name,
        "certainty_level": certainty,
        "knowledge_source": source,
    }
