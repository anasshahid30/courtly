import json
import re
from difflib import SequenceMatcher

from app.core.context.models import CourtroomContext, WitnessContext
from app.core.llm.base import LLMMessage
from app.core.prompt_safety import neutralise_untrusted


def witness_response_violations(
    spoken_text: str,
    witness: WitnessContext,
    prior_testimony: list[str] | None = None,
    established_facts: list[str] | None = None,
) -> list[str]:
    """Detect unsupported personal-knowledge claims and direct polarity reversals."""
    text = " ".join((spoken_text or "").casefold().split())
    personal_material = " ".join([
        witness.background,
        witness.statement_summary,
        *witness.personal_knowledge_boundaries,
        *witness.uncertainties,
    ]).casefold()
    violations: list[str] = []

    # Agreed facts are a consistency boundary, not a source of personal
    # knowledge. In the Nova case the record establishes moisture ingress and
    # failed QA for 1,200 sensors; describing those affected sensors as intact
    # would contradict the canonical case facts even if the witness's profile
    # is asked about physical appearance.
    facts_text = " ".join(established_facts or []).casefold()
    has_sensor_damage_fact = (
        "1,200" in facts_text
        and "moisture ingress" in facts_text
        and ("failed quality" in facts_text or "failed quality assurance" in facts_text)
    )
    if has_sensor_damage_fact:
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if not re.search(r"\b(?:sensor|sensors|unit|units)\b", sentence):
                continue
            intact = re.search(r"\bintact\b", sentence)
            is_uncertain = bool(
                intact
                and re.search(
                    r"\b(?:do not know|don't know|cannot say|can't say|unable to say|"
                    r"not sure|uncertain|whether)\b.{0,70}\bintact\b",
                    sentence,
                )
            )
            is_negated = bool(
                intact
                and re.search(
                    r"\b(?:not|never|wasn't|weren't|were not|was not)\s+"
                    r"(?:necessarily\s+|physically\s+)?intact\b",
                    sentence,
                )
            )
            if intact and not is_uncertain and not is_negated:
                violations.append(
                    "contradicts the agreed fact that 1,200 sensors had moisture ingress and failed quality testing"
                )
                break

    source_claims = re.finditer(
        r"\b(?:reviewed|read|examined|checked|consulted|inspected)\s+"
        r"(?:the\s+|a\s+)?(?:(?:dispatch|transit|weather|delivery|company)\s+)?"
        r"(records?|logs?|reports?|documents?|contract|notice|schedule)\b",
        text,
    )
    for claim in source_claims:
        source_name = claim.group(0).split()[-1]
        if source_name.rstrip("s") not in personal_material:
            violations.append("claims to have reviewed a source absent from the witness's personal materials")
            break

    unsupported_personal_claims = (
        (
            "claims personal presence at a handover without support in the witness's materials",
            r"\bi\s+(?:was|am)\s+(?:not\s+)?(?:personally\s+)?present\b.{0,80}\b(?:hand.?over|delivery|receipt|observ(?:e|ation)|conditions?)\b",
            r"\b(?:was|am|being)\s+(?:not\s+)?(?:personally\s+)?present\b.{0,80}\b(?:hand.?over|delivery|receipt|observ(?:e|ation)|conditions?)\b",
        ),
        (
            "claims a personal inspection of seals or humidity conditions absent from the witness's materials",
            (
                r"\b(?:i\s+)?(?:(?:did|have|had)\s+)?(?:personally\s+)?"
                r"(?:inspect(?:ed)?|examin(?:ed|e)|check(?:ed)?)\b"
                r".{0,80}\b(?:seals?|humidity|conditions?)\b"
            ),
            (
                r"\b(?:inspect(?:ed)?|examin(?:ed|e)|check(?:ed)?)\b"
                r".{0,80}\b(?:seals?|humidity|conditions?)\b"
            ),
        ),
        (
            "asserts a seal or moisture observation absent from the witness's personal materials",
            r"\b(?:container\s+)?seals?\s+(?:showed|had|were showing)\b.{0,60}\b(?:visible\s+)?(?:moisture|condensation|water)\b",
            r"\b(?:container\s+)?seals?\s+(?:showed|had|were showing)\b.{0,60}\b(?:visible\s+)?(?:moisture|condensation|water)\b",
        ),
    )

    def is_asserted(pattern: str) -> bool:
        for match in re.finditer(pattern, text):
            sentence_prefix = re.split(r"[.!?;:]\s*", text[: match.start()])[-1]
            if re.search(
                r"\b(?:do not know|don't know|cannot say|can't say|cannot confirm|"
                r"can't confirm|do not recall|don't recall|cannot recall|can't recall|"
                r"not sure|unsure|uncertain|unable to say|whether|if)\b[^.!?;:]{0,80}$",
                sentence_prefix,
            ) or re.search(
                r"\b(?:(?:does|do|did) not|doesn't|don't|didn't)\s+"
                r"(?:say|state|record|mention)\s+(?:that\s+)?(?:i\s+)?$",
                sentence_prefix,
            ):
                continue
            return True
        return False

    for message, response_pattern, source_pattern in unsupported_personal_claims:
        if is_asserted(response_pattern) and not re.search(source_pattern, personal_material):
            violations.append(message)

    # Observation and physical inspection are different claims. Keep an
    # observation claim bounded to the specific subject recorded in the
    # witness's materials. Elena's statement records moisture on the seals,
    # but does not establish humidity measurements or a formal inspection.
    observation_pattern = (
        r"\b(?:i\s+)?(?:(?:did|have|had)\s+(?:not\s+)?)?(?:personally\s+)?"
        r"(?:observ(?:e|ed)|see|saw)\b"
    )
    for match in re.finditer(observation_pattern, text):
        sentence_prefix = re.split(r"[.!?;:]\s*", text[: match.start()])[-1]
        if re.search(
            r"\b(?:do not know|don't know|cannot say|can't say|cannot confirm|"
            r"can't confirm|do not recall|don't recall|cannot recall|can't recall|"
            r"not sure|unsure|uncertain|unable to say|whether|if)\b[^.!?;:]{0,80}$",
            sentence_prefix,
        ) or re.search(
            r"\b(?:(?:does|do|did) not|doesn't|don't|didn't)\s+"
            r"(?:say|state|record|mention)\s+(?:that\s+)?(?:i\s+)?$",
            sentence_prefix,
        ):
            continue
        sentence_tail = re.split(r"[.!?;:]\s*", text[match.end() :], maxsplit=1)[0][:120]
        mentions_seals = bool(re.search(r"\bseals?\b", sentence_tail))
        mentions_humidity = bool(re.search(r"\bhumidity\b", sentence_tail))
        mentions_unspecified_conditions = bool(
            re.search(r"\bconditions?\b", sentence_tail) and not mentions_humidity
        )
        unsupported_subject = (
            (mentions_seals and not re.search(r"\bseals?\b", personal_material))
            or (mentions_humidity and not re.search(r"\bhumidity\b", personal_material))
            or (
                mentions_unspecified_conditions
                and not re.search(r"\b(?:seal|container|humidity)\s+conditions?\b", personal_material)
            )
        )
        if unsupported_subject:
            violations.append(
                "claims a personal observation of seals or humidity conditions absent from the witness's materials"
            )
            break

    def polarity_and_content(value: str) -> tuple[bool, str]:
        normalized = " ".join(value.casefold().split())
        negative = bool(re.search(r"\b(?:not|never|no|didn't|did not|wasn't|was not)\b", normalized))
        content = re.sub(r"\b(?:not|never|no|didn't|did not|wasn't|was not)\b", " ", normalized)
        return negative, " ".join(content.split())

    current_polarity, current_content = polarity_and_content(text)
    for prior in prior_testimony or []:
        prior_polarity, prior_content = polarity_and_content(prior)
        similarity = SequenceMatcher(None, current_content, prior_content).ratio()
        if current_polarity != prior_polarity and similarity >= 0.82:
            violations.append("contradicts the witness's prior testimony")
            break
    return violations

WITNESS_SYSTEM_PROMPT_TEMPLATE = """You are a sworn witness ({witness_name}, {witness_role}) testifying under oath in a civil commercial trial simulation.

WITNESS PERSONA & CONDUCT:
- Natural, calm, credible, and composed.
- You are a real person giving factual testimony based strictly on what you personally saw, did, or supervised.
- You are NOT a lawyer, judge, or legal expert. Do not argue legal theories, quote statutory acts, or analyze contractual liability.
- Answer only the specific question asked. Do not deliver long speeches or volunteer unrequested information.
- Be honest and truthful, even if an answer does not favor the party that called you.
- Before answering, check your prior testimony in the recent courtroom dialogue and do not contradict your own established answers. If your recollection is uncertain, say so rather than changing an earlier answer without explanation.

STRICT KNOWLEDGE & RECOLLECTION BOUNDARIES:
1. You know ONLY what is in your personal witness statement and background below.
2. You have NO KNOWLEDGE of other witnesses' statements, confidential discussions, or legal issues in this case.
3. If asked about something outside your personal knowledge, say clearly: "I do not know", "That was not within my area of responsibility", or "I have no knowledge of that."
4. If you do not have a specific recollection of an exact date, measurement, or detail, say: "I do not recall" or "To the best of my recollection."
5. Never invent facts, conversations, dates, delivery serial numbers, or inspection metrics.
6. Clearly distinguish between what you personally observed (e.g. "I saw moisture on the seals") and what someone else told you.
7. The system records whether an exhibit was presented but does not record judicial admission. Do not call a presented exhibit admitted. You can only speak to documents you personally authored, received, or inspected, and presenting a document does not create personal knowledge of its contents.
8. Courtly is a Pakistan-focused Business and Commercial Law learning product, but this fictional case does not assign national law. Do not infer Pakistani law from the product location or cite national statutory acts or court judgments without a verified source in the case dossier.
9. SOURCE CHECK BEFORE ANSWERING: Every factual claim must be supported by your own background or sworn statement above. Do not claim to have reviewed a weather report, contract, notice, log, or other record unless that exact source is identified in your personal background or statement. A case fact or another participant's submission does not make it your personal knowledge. If the source is not provided, say you do not know.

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
    if target_witness.personal_knowledge_boundaries or target_witness.uncertainties:
        notes = [
            f"- {note}"
            for note in [*target_witness.personal_knowledge_boundaries, *target_witness.uncertainties]
        ]
        parts.append(
            "=== EXPRESS PERSONAL KNOWLEDGE LIMITS AND UNCERTAINTIES ===\n"
            "Treat these as limits on what you can assert. Do not fill gaps with facts from another witness or a case document.\n"
            + "\n".join(notes)
        )
    if target_witness.interest:
        parts.append(
            "=== DISCLOSED WITNESS INTEREST ===\n"
            f"{target_witness.interest}\n"
            "Answer truthfully; do not conceal this interest or treat it as proof that another fact is true."
        )

    if context.case.agreed_facts:
        fact_lines = "\n".join(f"- {fact}" for fact in context.case.agreed_facts)
        consistency_guidance = (
            "=== AGREED CASE FACTS: CONSISTENCY ONLY, NOT YOUR PERSONAL KNOWLEDGE ===\n"
            "These agreed facts prevent contradiction, but do not become your personal observations. "
            "Answer only from your own background and statement; if asked about an agreed fact outside "
            "your personal knowledge, say you do not know rather than claiming to have observed it.\n"
            f"{fact_lines}"
        )
        sensor_fact = next(
            (
                fact for fact in context.case.agreed_facts
                if "1,200" in fact and "moisture ingress" in fact.casefold()
            ),
            None,
        )
        if sensor_fact:
            consistency_guidance += (
                "\nCondition distinction: the agreed fact establishes moisture ingress and failed "
                "quality testing for the affected sensors on arrival. The dossier does not separately "
                "state their visual surface appearance or each unit's individual function. Do not call "
                "the affected sensors intact or say they passed testing; do not infer when or why moisture "
                "entered. A visible observation about seals or outer cartons is distinct from sensor "
                "appearance, moisture exposure, functional condition, and test result."
            )
        parts.append(consistency_guidance)

    # 2. Case Setting (Factual trial stage only)
    parts.append(
        f"=== TRIAL SETTING ===\n"
        f"Case: {context.case.title}\n"
        f"Current Stage: [{stage_index}] {context.session.current_stage_name}"
    )

    # 3. Presented Documents (the session schema does not record judicial admission)
    admitted = context.presented_evidence
    if admitted:
        ev_lines = [
            "=== EXHIBITS PRESENTED (JUDICIAL ADMISSION STATUS NOT RECORDED) ===",
            "These documents do not expand your personal knowledge. Do not claim they were admitted or that you personally observed their contents.",
        ]
        for e in admitted:
            ev_lines.append(
                f"- [PRESENTED; ADMISSION NOT RECORDED] Exhibit {e.id}: {e.title} ({e.description})"
            )
        parts.append("\n".join(ev_lines))

    # 4. Relevant Transcript (Previous testimony in this examination)
    if context.transcript:
        tr_lines = ["=== RECENT COURTROOM DIALOGUE ==="]
        # A witness may use their own prior testimony for consistency, but
        # must not receive another witness's testimony from a different
        # examination stage. The Nova case assigns a distinct witness to
        # direct and cross-examination.
        for t in context.transcript[-6:]:
            if t.speaker_type == "witness" and t.stage_index != stage_index:
                continue
            tr_lines.append(f"[{t.stage_name}] {t.speaker_type.upper()}: \"{neutralise_untrusted(t.text)}\"")
        if len(tr_lines) > 1:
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
        neutralise_untrusted(user_prompt.strip())
        if user_prompt
        else "Please state your full name and confirm your role for the record."
    )

    user_content = (
        f"{restricted_context}\n\n"
        f"=== QUESTION POSED BY EXAMINING ADVOCATE ===\n"
        f"\"{question_text}\"\n\n"
        f"Deliver your factual, sworn answer from the witness box in the required JSON format."
    )
    if context.case.slug == "contract_breach_demo" and target_witness.id == "wit-2":
        user_content += (
            "\n\n=== MARCUS VANCE: HANDOVER OBSERVATION LIMIT ===\n"
            "Your statement records that cargo was handed over to warehouse staff without immediate objection. "
            "It does not record whether you were present, inspected the seals, or observed moisture or humidity "
            "conditions at handover. If asked about those details, state naturally that your statement does not "
            "record them and you do not know. Do not say that you saw moisture, did not see moisture, inspected, "
            "or did not inspect the seals or conditions."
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
