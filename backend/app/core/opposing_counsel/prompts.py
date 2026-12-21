import json
import re
from difflib import SequenceMatcher

from app.core.llm.base import LLMMessage

_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
    "ninety": 90,
}


def _number_value(value: str) -> int | None:
    normalized = value.casefold().replace("-", " ").strip()
    if normalized.replace(",", "").isdigit():
        return int(normalized.replace(",", ""))
    if normalized in _NUMBER_WORDS:
        return _NUMBER_WORDS[normalized]
    parts = normalized.split()
    if len(parts) == 2 and parts[0] in _NUMBER_WORDS and parts[1] in _NUMBER_WORDS:
        tens, ones = _NUMBER_WORDS[parts[0]], _NUMBER_WORDS[parts[1]]
        if tens >= 20 and tens % 10 == 0 and 0 < ones < 10:
            return tens + ones
    return None


def _duration_matches(text: str) -> list[tuple[int, int, int]]:
    durations: list[tuple[int, int, int]] = []
    words = "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
    pattern = rf"\b(\d[\d,]*|(?:{words})(?:[- ](?:{words}))?)(?:\s+|-\s*)days?\b"
    for match in re.finditer(pattern, text, flags=re.IGNORECASE):
        value = _number_value(match.group(1))
        if value is not None:
            durations.append((match.start(), match.end(), value))
    return durations


def verified_delivery_duration(agreed_facts: list[str]) -> int | None:
    """Return a late-delivery duration only when the agreed record states it."""
    for fact in agreed_facts:
        if not re.search(r"\b(?:deliver|delivery|shipment|consignment|arrival|arrived)\w*\b", fact, re.IGNORECASE):
            continue
        if not re.search(r"\b(?:late|delayed|past|after)\b", fact, re.IGNORECASE):
            continue
        durations = _duration_matches(fact)
        if durations:
            return durations[0][2]
    return None


def stated_duration(text: str) -> int | None:
    durations = _duration_matches(text)
    return durations[0][2] if durations else None


def _normalize_submission_for_echo_check(
    text: str,
    established_facts: list[str],
    case_slug: str | None,
) -> str:
    """Compare advocacy wording while allowing accurate restatement of settled facts."""
    normalized = " ".join((text or "").casefold().split())
    if case_slug != "contract_breach_demo":
        return normalized

    facts = " ".join(established_facts).casefold()
    fact_only_markers = re.compile(
        r"\b(?:must|should|claimant|defendant|counsel|court|material|breach|liable|liability|"
        r"causation|caused|cause|because|prove|proof|support|supports|claim|loss|damages|"
        r"therefore|however|but|dispute|disputes|argue|argues|submit|submits|weather|"
        r"negligence|fault|responsible|responsibility|relief)\b"
    )

    def is_supported_fact_clause(clause: str) -> bool:
        candidate = " ".join(clause.split())
        if not candidate or fact_only_markers.search(candidate):
            return False
        checks = (
            (
                bool(re.search(r"\b(?:delivery|shipment|consignment)\b", candidate))
                and bool(re.search(r"\b(?:eighteen|18)\s+days?\b", candidate))
                and bool(re.search(r"\b(?:late|past|after)\b", candidate)),
                bool(re.search(r"\b(?:eighteen|18)\s+days?\b", facts))
                and bool(re.search(r"\bdeliver", facts)),
            ),
            (
                bool(re.search(r"\b1,?200\b", candidate))
                and "sensor" in candidate
                and "moisture" in candidate,
                bool(re.search(r"\b1,?200\b", facts))
                and "sensor" in facts
                and "moisture ingress" in facts,
            ),
            (
                "humidity-sealed" in candidate or "humidity sealed" in candidate,
                "humidity-sealed" in facts or "humidity sealed" in facts,
            ),
            (
                "quality" in candidate and "test" in candidate and "failed" in candidate,
                "quality" in facts and "test" in facts and "failed" in facts,
            ),
        )
        mentioned = [supported for matches, supported in checks if matches]
        if not mentioned or not all(mentioned):
            return False
        mentioned_numbers = {
            number.replace(",", "") for number in re.findall(r"\b\d[\d,]*\b", candidate)
        }
        fact_numbers = {
            number.replace(",", "") for number in re.findall(r"\b\d[\d,]*\b", facts)
        }
        return mentioned_numbers.issubset(fact_numbers | {"18", "1200"})

    retained_clauses = []
    for sentence in re.split(r"(?<=[.!?])\s+", normalized):
        # Keep comma-linked clauses together. Canonical fact recitals often
        # contain dates, quantities, and arrival-condition facts separated by
        # commas. Splitting those fragments first prevented the helper from
        # recognizing the complete, supported fact sentence and falsely
        # treating its repetition as copied advocacy. Contrastive/legal
        # clauses remain separate, and the factual validators still inspect
        # the original response independently.
        for clause in re.split(r"\s+(?:but|however|while|although|whereas)\s+|;\s+", sentence):
            if not is_supported_fact_clause(clause):
                retained_clauses.append(clause.strip())
    return " ".join(clause for clause in retained_clauses if clause)


def _contains_exact_argument_sentence(
    source: str,
    response: str,
    established_facts: list[str],
    case_slug: str | None,
) -> bool:
    """Catch exact copied argument sentences that are too short for fuzzy matching."""
    argument_markers = re.compile(
        r"\b(?:argue|argues|submit|submits|prove|proves|proof|establish|establishes|"
        r"show|shows|therefore|because|causation|caused|claim|claims|liable|liability|"
        r"materiality|material breach|loss|damages|breach|must|should)\b"
    )
    source_sentences = re.split(r"(?<=[.!?])\s+", " ".join((source or "").casefold().split()))
    response_sentences = re.split(r"(?<=[.!?])\s+", " ".join((response or "").casefold().split()))
    normalized_responses = {
        _normalize_submission_for_echo_check(sentence, established_facts, case_slug)
        for sentence in response_sentences
    }
    for sentence in source_sentences:
        normalized = _normalize_submission_for_echo_check(sentence, established_facts, case_slug)
        if (
            len(normalized) >= 45
            and argument_markers.search(normalized)
            and normalized in normalized_responses
        ):
            return True
    return False


def _contains_long_copied_advocacy_phrase(
    source: str,
    response: str,
    established_facts: list[str],
    case_slug: str | None,
) -> bool:
    """Catch a substantial copied argument fragment inside a long run-on speech transcript."""
    source_text = _normalize_submission_for_echo_check(source, established_facts, case_slug)
    response_text = _normalize_submission_for_echo_check(response, established_facts, case_slug)
    source_tokens = re.findall(r"[a-z0-9']+", source_text)
    response_tokens = re.findall(r"[a-z0-9']+", response_text)
    if len(source_tokens) < 12 or len(response_tokens) < 12:
        return False
    match = SequenceMatcher(None, source_tokens, response_tokens, autojunk=False).find_longest_match()
    if match.size < 12:
        return False
    shared_tokens = source_tokens[match.a : match.a + match.size]
    common_words = {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is", "it",
        "of", "on", "or", "that", "the", "this", "to", "was", "were", "with", "would",
    }
    content_words = [token for token in shared_tokens if token not in common_words]
    advocacy_markers = {"argue", "ask", "claim", "court", "request", "submit", "warrant"}
    return len(content_words) >= 5 and bool(advocacy_markers.intersection(shared_tokens))


def student_relies_on_unlisted_quality_report(text: str) -> bool:
    """Return true only when the student relies on or asks about the report's contents."""
    latest = (text or "").casefold()
    if "quality inspection report" not in latest:
        return False
    disclaims_reliance = bool(
        re.search(
            r"\b(?:do|does|did)\s+not\s+(?:rely|relying|use|using|cite|citing|tender|tendering|offer|offering)\b"
            r"[^.!?]{0,60}\bquality inspection report\b|"
            r"\bwithout\s+(?:relying on|using|citing|tendering)\b[^.!?]{0,60}\bquality inspection report\b",
            latest,
        )
    )
    asserts_or_requests_contents = bool(
        re.search(
            r"\b(?:according to|as recorded in|as stated in|as shown in|(?<!not )rely on|(?<!not )relies on|(?<!not )relied on|"
            r"report (?:shows|records|states|confirms|proves|establishes|contains)|"
            r"contents? of (?:the )?quality inspection report|what (?:does|did) the report)\b",
            latest,
        )
    )
    return asserts_or_requests_contents or not disclaims_reliance


def _student_submission_focus(text: str) -> str | None:
    latest = (text or "").casefold()
    if re.search(r"\b(?:80|eighty)\s+days?\b", latest) and "breach" in latest:
        return "materiality"
    if student_relies_on_unlisted_quality_report(latest):
        return "quality_report"
    if re.search(r"\bbill\s+(?:of\s+)?lading\b", latest) or any(
        marker in latest for marker in ("delivery confirmation", "exhibit", "tender the document")
    ):
        return "document_scope"
    if any(marker in latest for marker in ("causation", "caused", "cause", "moisture ingress", "damage occurred")):
        return "causation"
    if any(marker in latest for marker in ("contractual effect", "effect of that delay", "materiality", "material breach")):
        return "materiality"
    return None


def summarize_early_stage_submission_for_repair(text: str) -> str | None:
    """Represent a known early-stage issue without echoing learner wording."""
    focus = _student_submission_focus(text)
    summaries = {
        "quality_report": (
            "Claimant asks Defendant Counsel to address a referenced Quality Inspection Report that is not listed in the dossier."
        ),
        "causation": (
            "Claimant asks whether the record connects the agreed arrival damage to the late delivery."
        ),
        "materiality": (
            "Claimant asks the Court to assess the contractual significance of the agreed late delivery; the delivery delay itself is not disputed."
        ),
    }
    if focus == "document_scope":
        normalized = (text or "").casefold()
        if "bill of lading" in normalized or "delivery confirmation" in normalized:
            return (
                "Claimant asks what the Bill of Lading and Delivery Confirmation establishes and limits its relevance to the stated scope."
            )
        return "Claimant asks Defendant to address the identified document or exhibit's contents and recorded scope."
    return summaries.get(focus)


_DOCUMENT_REFERENCE_STOP_WORDS = {"a", "an", "and", "of", "the"}


def _normalized_document_reference(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", (text or "").casefold())
    return " ".join(word for word in words if word not in _DOCUMENT_REFERENCE_STOP_WORDS)


def _document_reference_aliases(document: dict[str, str]) -> list[str]:
    title = document.get("title", "")
    description = document.get("description", "")
    aliases = [title]
    aliases.extend(re.split(r"\s+(?:and|or)\s+|[/&,;]+", title, flags=re.IGNORECASE))
    if "bill" in title.casefold() and "lading" in title.casefold():
        aliases.extend((
            "bill lading", "bill of leading", "bill leading", "receiving report",
            "receiving record", "delivery record",
        ))
    if "master" in title.casefold() and "freight" in title.casefold():
        aliases.extend(("master freight", "master of trade agreement", "freight agreement"))
    title_lower = title.casefold()
    if "purchase order" in title_lower:
        aliases.extend(("order summary", "signed order", "order specification", "product specification"))
    if "calibration" in title_lower and "log" in title_lower:
        aliases.extend(("intake calibration", "calibration log", "intake log", "receiving log"))
    if "recalibration offer" in title_lower:
        aliases.extend(("recalibration offer", "offer email", "recalibration email"))
    if "retest" in title_lower:
        aliases.extend(("retest summary", "later retest", "post recalibration retest"))
    if re.match(r"\s*receiving\s+report\b", description, flags=re.IGNORECASE):
        aliases.extend(("receiving report", "receiving record", "delivery record"))
    return list(dict.fromkeys(alias.strip() for alias in aliases if alias.strip()))


def _document_alias_mentioned(text: str, document: dict[str, str]) -> bool:
    normalized_text = f" {_normalized_document_reference(text)} "
    for alias in _document_reference_aliases(document):
        normalized_alias = _normalized_document_reference(alias)
        if len(normalized_alias.split()) >= 2 and f" {normalized_alias} " in normalized_text:
            return True
    return False


def resolve_referenced_documents(
    latest_submission: str,
    document_records: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    """Resolve spoken exhibit numbers, title aliases, and recorded description aliases."""
    records = document_records or []
    latest = latest_submission or ""
    exhibit_numbers = {
        int(number)
        for number in re.findall(
            r"\b(?:exhibit\s*(?:no\.?\s*)?|ex-)0*(\d+)\b",
            latest,
            flags=re.IGNORECASE,
        )
    }
    resolved: list[dict[str, str]] = []
    for document in records:
        if _document_alias_mentioned(latest, document):
            resolved.append(document)
            continue
        document_number = re.search(r"(?:^|[-_ ])0*(\d+)$", document.get("id", ""))
        if document_number and int(document_number.group(1)) in exhibit_numbers:
            resolved.append(document)
    return resolved


def build_document_grounding_contract(
    latest_submission: str,
    document_records: list[dict[str, str]] | None,
) -> str:
    """Share the exact resolved dossier entries and limits across initial and repair prompts."""
    resolved = resolve_referenced_documents(latest_submission, document_records)
    if not resolved:
        return "No specific dossier item could be resolved from the latest submission. Do not invent one."
    entries = []
    for item in resolved:
        entries.append(
            f"- ID {item.get('id') or 'unavailable'}; {item.get('title') or 'untitled'}; "
            f"{item.get('status') or 'status unavailable'}; "
            f"recorded date: {item.get('date') or 'not recorded'}; recorded description: "
            f"{item.get('description') or 'no description recorded'}"
        )
    contract = (
        "The latest saved submission resolves to these dossier items:\n"
        + "\n".join(entries)
        + "\nAnswer what these recorded descriptions support and where their scope ends. "
        "A presented item is not necessarily admitted. Do not claim contents beyond the descriptions."
    )
    latest = (latest_submission or "").casefold()
    has_damage_document = any(
        any(term in f"{item.get('title', '')} {item.get('description', '')}".casefold()
            for term in ("moisture", "damage", "ingress"))
        for item in resolved
    )
    alleges_pre_delivery_damage = (
        has_damage_document
        and any(term in latest for term in ("damage", "damages", "moisture", "ingress"))
        and any(term in latest for term in ("before", "prior to", "earlier than"))
        and any(term in latest for term in ("deliver", "arrival", "received"))
    )
    if alleges_pre_delivery_damage:
        contract += (
            " The receiving description records the damage condition at receipt; it does not establish that the damage "
            "predated delivery, when moisture ingress began, or that the delay caused it. Directly correct that temporal "
            "overstatement using this limit, without introducing materiality, quantity, or another issue."
        )
    title_text = " ".join(item.get("title", "").casefold() for item in resolved)
    if "master freight" in title_text and "lading" in title_text:
        contract += (
            " Keep the document roles distinct: the Master Freight Agreement description supplies the delivery timeline "
            "and claim-notice framework; the Bill of Lading/Delivery Confirmation is the dated receiving report that "
            "describes the arrival condition and affected units. Use its recorded date only as a delivery record, and "
            "do not claim that the receiving report alone establishes a contractual deadline or causation."
        )
    return contract


def _document_scope_categories(text: str) -> set[str]:
    value = (text or "").casefold()
    categories = {
        "delivery": ("delivery", "delivered", "arrival", "arrived", "received", "receipt", "handover", "date", "timeline", "deadline", "schedule"),
        "condition": ("damage", "damaged", "moisture", "ingress", "condition", "carton", "packaging", "wet"),
        "identity": ("serial", "affected", "sensor", "unit", "units"),
        "monitoring": ("temperature", "humidity", "monitoring"),
        "notice": ("notice", "claim", "claimed"),
        "contract": ("agreement", "contract", "clause", "provision", "contract terms"),
    }
    return {category for category, terms in categories.items() if any(term in value for term in terms)}


def _response_addresses_document_scope(response: str, documents: list[dict[str, str]]) -> bool:
    response_categories = _document_scope_categories(response)
    for document in documents:
        source_categories = _document_scope_categories(
            f"{document.get('title', '')} {document.get('description', '')}"
        )
        if response_categories.intersection(source_categories):
            return True
    return False


def _response_limits_predelivery_damage_claim(response: str) -> bool:
    for sentence in re.split(r"(?<=[.!?;])\s+", (response or "").casefold()):
        has_negation = bool(re.search(r"\b(?:not|cannot|can't|doesn't|don't|never|unrecorded|unknown)\b", sentence))
        has_epistemic_limit = bool(re.search(r"\b(?:establish\w*|show\w*|prove\w*|tell\w*|indicat\w*|determin\w*|date\w*|record\w*)\b", sentence))
        has_timing = bool(re.search(r"\b(?:when|timing|before|after|predat\w*|occur\w*|began|start\w*|ingress)\b", sentence))
        explicit_not_when = bool(re.search(r"\bnot\s+(?:when|the\s+time|the\s+timing)\b", sentence))
        if (has_negation and has_epistemic_limit and has_timing) or explicit_not_when:
            return True
    return False


def opposing_counsel_response_violations(
    spoken_text: str,
    user_prompt: str | None,
    established_facts: list[str],
    previous_submissions: list[str] | None = None,
    case_slug: str | None = None,
    stage_index: int | None = None,
    unpresented_document_titles: list[str] | None = None,
    previous_counsel_responses: list[str] | None = None,
    case_document_titles: list[str] | None = None,
    presented_document_records: list[dict[str, str]] | None = None,
    allowed_witness_names: list[str] | None = None,
    allowed_expert_names: list[str] | None = None,
    dossier_witness_names: list[str] | None = None,
) -> list[str]:
    """Catch learner-submission echoing and explicit denial of settled notice facts."""
    text = " ".join((spoken_text or "").casefold().split())
    comparison_text = _normalize_submission_for_echo_check(text, established_facts, case_slug)
    violations: list[str] = []
    available_witness_names = [name.casefold() for name in (allowed_witness_names or []) if name.strip()]
    available_expert_names = [name.casefold() for name in (allowed_expert_names or []) if name.strip()]
    dossier_names = [name.casefold() for name in (dossier_witness_names or allowed_witness_names or []) if name.strip()]
    if available_witness_names or available_expert_names or dossier_names:
        def mentioned_name(names: list[str], segment: str) -> str | None:
            for name in names:
                if name in segment:
                    return name
                first_name = name.split()[0] if name.split() else ""
                if first_name and sum(item.split()[0] == first_name for item in names if item.split()) == 1 and re.search(
                    rf"\b{re.escape(first_name)}\b", segment
                ):
                    return name
            return None

        commitment_pattern = re.compile(
            r"\b(?:will|shall|intend(?:s)?\s+to|plan(?:s)?\s+to|propose(?:s)?\s+to|may)\s+"
            r"(?:call|bring|produce|present|put)\b[^.!?]{0,100}",
            re.IGNORECASE,
        )
        for sentence in re.split(r"(?<=[.!?])\s+", spoken_text or ""):
            commitment = commitment_pattern.search(sentence)
            if not commitment:
                continue
            segment = commitment.group(0).casefold()
            mentioned_witness = mentioned_name(available_witness_names, segment)
            mentioned_dossier_witness = mentioned_name(dossier_names, segment)
            mentions_expert = bool(re.search(r"\b(?:expert|specialist|consultant)\b", segment, re.IGNORECASE))
            mentioned_expert = mentioned_name(available_expert_names, segment)
            if mentions_expert and not mentioned_expert:
                violations.append("commits to an expert who is not listed for the represented party in the case dossier")
            elif mentioned_dossier_witness and not mentioned_witness:
                violations.append("commits to a witness who is not authorized for the represented party")
            elif re.search(r"\b(?:witness|testimony|testify)\b", segment, re.IGNORECASE) and not mentioned_witness:
                violations.append("commits to call or present a witness without identifying an authorized dossier witness")
    submissions = [user_prompt or "", *(previous_submissions or [])]
    repeated_submission = False
    for submission in submissions:
        normalized = _normalize_submission_for_echo_check(submission, established_facts, case_slug)
        if len(normalized) < 50:
            continue
        if _contains_exact_argument_sentence(
            submission, text, established_facts, case_slug
        ) or _contains_long_copied_advocacy_phrase(
            submission, text, established_facts, case_slug
        ):
            repeated_submission = True
            break
        if normalized in comparison_text:
            repeated_submission = True
            break
        # Detect a copied opening with only a small edit (for example, changing
        # the party name) without comparing the whole, longer counsel response.
        if len(normalized) >= 50:
            window_size = int(len(normalized) * 1.15)
            stride = max(20, len(normalized) // 10)
            for start in range(0, min(len(comparison_text), 500), stride):
                candidate = comparison_text[start : start + window_size]
                if len(candidate) >= 80 and SequenceMatcher(
                    None, normalized, candidate, autojunk=False
                ).ratio() >= 0.90:
                    repeated_submission = True
                    break
        if repeated_submission:
            break
        # Catch copied sentences from an earlier turn even when the model adds
        # material between them, making a whole-submission comparison too weak.
        source_sentences = re.split(r"(?<=[.!?])\s+", " ".join(submission.casefold().split()))
        response_sentences = re.split(r"(?<=[.!?])\s+", text)
        for source_sentence in source_sentences:
            source_sentence = _normalize_submission_for_echo_check(
                source_sentence, established_facts, case_slug
            )
            if len(source_sentence) < 70:
                continue
            if any(
                len(normalized_candidate) >= 70
                and SequenceMatcher(
                    None, source_sentence, normalized_candidate, autojunk=False
                ).ratio() >= 0.92
                for candidate in response_sentences
                for normalized_candidate in [
                    _normalize_submission_for_echo_check(candidate, established_facts, case_slug)
                ]
            ):
                repeated_submission = True
                break
        if repeated_submission:
            break
    if repeated_submission:
        violations.append("repeats or closely paraphrases the student's submission")

    if case_slug == "contract_breach_demo":
        document_titles = [title.casefold() for title in (case_document_titles or [])]
        if student_relies_on_unlisted_quality_report(user_prompt or "") and not any(
            "quality inspection report" in title for title in document_titles
        ):
            missing_document_notice = re.compile(
                r"\b(?:not listed|not in (?:the )?(?:case )?(?:dossier|bundle|index)|"
                r"not included|absent|no such report|does not appear in the (?:case )?(?:dossier|bundle|index)|"
                r"has not been identified|not recorded as (?:filed|presented|admitted)|not presented)\b"
            )
            report_is_clearly_unlisted = False
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if "quality inspection report" not in sentence:
                    continue
                if missing_document_notice.search(sentence):
                    report_is_clearly_unlisted = True
                else:
                    violations.append(
                        "attributes contents to a quality inspection report that is absent from the case dossier"
                    )
                    break
            tender_request = bool(
                re.search(r"\b(?:identify|identified|tender|tendered|produce|produced|file|filed)\b", text)
            )
            if not report_is_clearly_unlisted or not tender_request:
                violations.append(
                    "fails to clarify that the referenced quality inspection report is not listed or tendered"
                )

        facts_text = " ".join(established_facts).casefold()
        has_established_quality_failure = (
            "quality" in facts_text and "test" in facts_text and "failed" in facts_text
        )
        if has_established_quality_failure and re.search(
            r"\b(?:failure of (?:the )?sensors?|failed quality testing|quality testing failed|"
            r"failed testing|sensor failure)\b[^.!?]{0,100}\b"
            r"(?:remains? disputed|is disputed|are disputed|not established|not proven|not proved|is alleged)\b",
            text,
        ):
            violations.append("denies the established failed-quality-testing fact")

    current_counsel_text = " ".join((spoken_text or "").casefold().split())
    for prior_response in previous_counsel_responses or []:
        prior = " ".join((prior_response or "").casefold().split())
        if len(prior) < 80:
            continue
        repeats_exact_argument_sentence = _contains_exact_argument_sentence(
            prior_response, spoken_text, established_facts, case_slug
        )
        prior_sentences = re.split(r"(?<=[.!?])\s+", prior)
        current_sentences = re.split(r"(?<=[.!?])\s+", current_counsel_text)
        repeats_substantial_sentence = any(
            len(prior_sentence) >= 70
            and any(
                len(current_sentence) >= 70
                and SequenceMatcher(
                    None, prior_sentence, current_sentence, autojunk=False
                ).ratio() >= 0.90
                for current_sentence in current_sentences
            )
            for prior_sentence in prior_sentences
        )
        if (
            prior == current_counsel_text
            or SequenceMatcher(None, prior, current_counsel_text, autojunk=False).ratio() >= 0.92
            or repeats_substantial_sentence
            or repeats_exact_argument_sentence
        ):
            violations.append("repeats a prior Opposing Counsel response instead of advancing the stage argument")
            break

    facts = " ".join(established_facts).casefold()
    if case_slug == "contract_breach_demo" and stage_index in (0, 1):
        focus = _student_submission_focus(user_prompt or "")
        latest = (user_prompt or "").casefold()
        if focus == "causation" and re.search(
            r"\bingress\b[^.!?]{0,60}\b(?:occurred|happened|began|started|arose|originated|took place)\b"
            r"[^.!?]{0,35}\b(?:on|upon|at)\s+(?:the time of\s+)?arrival\b",
            text,
        ):
            violations.append(
                "asserts that moisture ingress occurred at arrival rather than only being established by arrival"
            )
        facts_text = " ".join(established_facts).casefold()
        if "grace period" not in facts_text:
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if "grace period" not in sentence:
                    continue
                denies_grace_period = bool(
                    re.search(
                        r"\b(?:no|not|never|does not|doesn't|did not|didn't|not specified|not supplied)\b"
                        r".{0,50}\bgrace period\b|\bgrace period\b.{0,40}\b(?:not specified|not supplied|does not exist)\b",
                        sentence,
                    )
                )
                if not denies_grace_period:
                    violations.append("invents an unprovided contractual grace period")
                    break
        cause_match = re.search(
            r"\b(?:delay|late delivery)\b[^.!?]{0,100}\b(?:was|were|is|are)\s+"
            r"(?:a\s+)?(?:result of|caused by|due to|because of)\s+"
            r"(?:unforeseen|weather|severe weather|regional weather|logistical challenges?|"
            r"events? beyond|circumstances beyond|force majeure)",
            text,
        )
        if cause_match and not _is_negated_or_hypothetical_claim(text, cause_match.start()):
            violations.append("asserts an unestablished cause or excuse for the delivery delay before testimony")
        specific_internal_cause = re.search(
            r"\b(?:delay|delays|late delivery|logistical delay)\b[^.!?]{0,100}"
            r"\b(?:caused by|due to|because of|result of)\b[^.!?]{0,80}"
            r"\b(?:internal|operational|dispatch|routing|staffing|planning)\s+"
            r"(?:logistics?|issues?|problems?|failures?)\b",
            text,
        )
        if specific_internal_cause and not _is_negated_or_hypothetical_claim(text, specific_internal_cause.start()):
            violations.append("assigns an unsupported specific internal cause to the logistical delay")
        if "unforeseen" not in facts_text and _has_unqualified_unforeseen_claim(text):
            violations.append("asserts that the logistical delay was unforeseen without support in the agreed facts")
        if re.search(
            r"\b(?:contract|agreement)\b[^.!?]{0,100}\b(?:does not|doesn't|do not|did not|never)\s+"
            r"(?:specify|set|provide|contain|include)\b[^.!?]{0,50}\b(?:penalt(?:y|ies)|remed(?:y|ies)|grace period)\b",
            text,
        ) and not re.search(
            r"\b(?:record|case file|dossier|materials?)\b[^.!?]{0,80}\b(?:does not|doesn't|do not|did not|never)\s+"
            r"(?:supply|include|provide|contain|state)\b",
            text,
        ):
            violations.append("asserts an unsupported absence of contractual terms or remedies")
        if re.search(
            r"\b(?:contract|agreement)\b[^.!?]{0,100}\b(?:does not|doesn't|do not|did not|never)\s+"
            r"(?:specify|state|define|address|provide|contain|include)\b[^.!?]{0,100}\b"
            r"(?:material breach|materiality|material threshold|whether.{0,30}material)\b",
            text,
        ):
            violations.append("asserts an unsupported absence of contractual materiality terms")
        if re.search(
            r"\b(?:materiality|material breach)\b[^.!?]{0,70}\b(?:hinges on|depends on|turns on)\b"
            r"[^.!?]{0,100}\b(?:causation|delay caused|cause(?:d)? the (?:sensor|moisture)?\s*damage)\b",
            text,
        ):
            violations.append("conflates contractual materiality with causation of damages")
        if re.search(
            r"\bmaterial breach\b[^.!?]{0,70}\bunder\s+(?:the\s+)?terms?\s+of\s+"
            r"(?:the\s+)?(?:master freight agreement|contract|agreement)\b",
            text,
        ):
            violations.append("asserts a specific contractual materiality standard not supplied in the case record")
        if re.search(
            r"\b(?:has|have|had|took|takes)\s+(?:full\s+)?responsibility\s+for\s+(?:the\s+)?"
            r"(?:delay|damage|loss|breach|liability|claim)\b|"
            r"\b(?:accepts?|accepted|admits?|admitted)\s+(?:full\s+)?(?:liability|responsibility)\b|"
            r"\b(?:is|are|has been|have been)\s+committed\s+to\s+(?:addressing|repairing|replacing|compensating)\s+"
            r"(?:the\s+)?(?:moisture\s+)?damage\b",
            text,
        ):
            violations.append("asserts an unrecorded Defendant admission or undertaking regarding responsibility for damage")
        if ("bill of lading" in latest or "delivery confirmation" in latest) and re.search(
                r"\bI\s+(?:hereby\s+)?(?:present|tender|offer|submit)\b[^.!?]{0,100}"
                r"\b(?:Bill of Lading|Delivery Confirmation)\b",
                spoken_text,
                re.IGNORECASE,
            ):
            violations.append("claims that Defendant Counsel tendered the document submitted by Claimant Counsel")
        response_mentions_total_quantity = bool(
            re.search(r"\b(?:total|delivered) quantity\b|\b5,?000\b|\bshortfall\b", text)
        )
        latest_raises_total_quantity = bool(
            re.search(r"\b(?:total|delivered) quantity\b|\b5,?000\b|\bshortfall\b", latest)
        )
        if response_mentions_total_quantity and not latest_raises_total_quantity:
            violations.append(
                "introduces an unrequested total-delivered-quantity issue instead of answering the latest submission"
            )
        if focus in ("document_scope", "causation") and re.search(
            r"\bmaterial(?:ity| breach)\b", text
        ):
            violations.append(
                "introduces an unrequested materiality issue instead of answering the latest submission"
            )
        if focus == "document_scope":
            referenced_documents = resolve_referenced_documents(latest, presented_document_records)
            if not referenced_documents and case_document_titles:
                fallback_records = [
                    {"id": "", "title": title, "description": "", "status": "status unavailable"}
                    for title in case_document_titles
                ]
                referenced_documents = resolve_referenced_documents(latest, fallback_records)
            names_document = (
                any(_document_alias_mentioned(text, document) for document in referenced_documents)
                if referenced_documents
                else any(marker in text for marker in ("exhibit", "document"))
            )
            if not names_document:
                violations.append("does not address the document raised in the latest student submission")
            scope_documents = referenced_documents or [
                {"id": "", "title": title, "description": "", "status": "status unavailable"}
                for title in (case_document_titles or [])
            ]
            if not _response_addresses_document_scope(text, scope_documents):
                violations.append("does not address the document's recorded scope")
            alleges_pre_delivery_damage = (
                any(term in latest for term in ("damage", "damages", "moisture", "ingress"))
                and any(term in latest for term in ("before", "prior to", "earlier than"))
                and any(term in latest for term in ("deliver", "arrival", "received"))
            )
            if alleges_pre_delivery_damage and not _response_limits_predelivery_damage_claim(text):
                violations.append(
                    "does not distinguish the recorded arrival condition from when the damage occurred"
                )
            if re.search(
                r"\b(?:delivery date|date of delivery)\b[^.!?]{0,80}\bwithin\s+(?:the\s+)?"
                r"(?:agreed\s+)?(?:forty[- ]eight|48)[- ]hour\s+notice\s+period\b",
                text,
            ):
                violations.append("conflates the delivery date with the separate forty-eight-hour notice fact")
        elif focus == "causation":
            has_condition = any(marker in text for marker in ("ingress", "moisture", "damage", "condition"))
            has_causal_link = any(marker in text for marker in ("cause", "caus", "link", "connect", "attributable"))
            if not (has_condition and has_causal_link):
                violations.append("does not answer whether the record links the delay to the established damage")
        elif focus == "materiality" and not any(
            marker in text for marker in ("material", "contractual effect", "delay", "breach")
        ):
            violations.append("does not answer the latest submission's contractual-effect point")

    establishes_timely_notice = bool(
        re.search(r"within\s+(?:forty[- ]eight|48)\s+hours", facts)
    )
    if establishes_timely_notice and re.search(
        r"\b(?:notice (?:was|is) (?:late|untimely)|(?:late|untimely) notice|"
        r"no (?:timely|valid) notice|notice (?:came|arrived) (?:after|more than) (?:a week|seven days)|"
        r"did not notify.{0,100}(?:more than a week|after seven days|late|untimely))\b",
        text,
    ):
        violations.append("contradicts the established forty-eight-hour notice fact")

    verified_late_days = verified_delivery_duration(established_facts)
    establishes_late_delivery = verified_late_days is not None or bool(
        re.search(
            r"delivered.{0,100}(?:late|delayed|days past the agreed deadline|"
            r"(?:eighteen|18)\s+days?\s+(?:after|past)\s+(?:the\s+)?(?:agreed\s+)?deadline)",
            facts,
        )
    )
    if establishes_late_delivery and re.search(
        r"\b(?:delivered|delivery)\s+(?:was\s+)?(?:on time|timely)|"
        r"\b(?:delivery\s+(?:was\s+)?(?:made\s+)?|delivered\s+)within\s+(?:the\s+)?"
        r"(?:agreed|contractual)\s+(?:timeframe|time frame|period|deadline)\b|"
        r"\b(?:delivery|shipment)\b.{0,80}\b(?:was|is|occurred|made)\s+"
        r"(?:within|inside)\s+(?:the\s+)?(?:timeframe|time frame|period|deadline)\b|"
        r"\b(?:delivery|shipment)\b.{0,80}\b(?:was|is)\s+within\s+"
        r"(?:the\s+)?(?:reasonable|contractual|agreed)\s+(?:timeframe|time frame|period|deadline)\b|"
        r"\b(?:contract|agreement)\b.{0,100}\b(?:does not|doesn't|do not|did not|never)\s+"
            r"(?:specify|set|establish|contain|include|provide)\b.{0,40}\b(?:delivery\s+)?(?:deadline|timeframe|time frame)\b|"
        r"\b(?:contract|agreement)\b.{0,100}\b(?:lacks?|lacked|has no|had no|contains? no|included no)\b"
            r".{0,40}\b(?:specific\s+)?(?:delivery\s+)?(?:deadline|timeframe|time frame)\b|"
        r"\b(?:notice date|date of notice)\b.{0,80}\b(?:was|is)\s+not\s+"
        r"(?:a\s+)?(?:strict|binding)\s+(?:delivery\s+)?deadline\b|"
        r"no (?:late|delayed) delivery|delivery deadline (?:was|is) met|"
        r"(?:delivery|shipment)\s+(?:on\s+)?(?:\w+\s+\d{1,2}(?:,?\s+\d{4})?\s+)?"
        r"(?:was|is)\s+not\s+(?:eighteen|18)\s+days?\s+late|"
        r"(?:delivery|shipment|consignment|arrival)\b.{0,100}\b(?<!not )(?:within|inside|before|by)\b.{0,35}\b"
            r"(?:the\s+)?(?:(?:stated|stipulated|specified|agreed|scheduled|contractual)\s+)?"
            r"(?:deadline|timeframe|time\s+frame|delivery\s+window|period)\b|"
        r"(?:delay|delivery)\s+was\s+not\s+(?:late|delayed)|"
        r"delivery.{0,60}\b(?:is|was)\s+within\s+(?:the\s+)?(?:contractual|agreed)\s+terms|"
        r"no\s+(?:delay|delivery\s+delay)\b|"
        r"(?:court|we)\s+(?:should\s+|must\s+)?not\s+treat\s+(?:the\s+)?"
        r"(?:delivery\s+dates?|deadline)\s+as\s+(?:agreed|settled|established)|"
        r"(?:delivery\s+dates?|deadline)\s+(?:are|is)\s+not\s+(?:agreed|settled|established)\b",
        text,
    ):
        violations.append("contradicts the established late-delivery fact")
    if verified_late_days is not None:
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if not re.search(r"\b(?:delivery|shipment|consignment|arrival|delay|late)\b", sentence):
                continue
            for start, _end, mentioned_days in _duration_matches(sentence):
                if mentioned_days == verified_late_days:
                    continue
                preceding = sentence[max(0, start - 24) : start]
                if re.search(r"\b(?:not|no|rather than|instead of)\s*$", preceding):
                    continue
                if re.search(r"\b(?:late|delayed|after|past|delay)\b", sentence):
                    violations.append(
                        f"contradicts the established {verified_late_days}-day delivery delay"
                    )
                    break
    if establishes_late_delivery and re.search(
        r"\b(?:agreed\s+)?(?:delivery\s+)?deadline\b[^.!?]{0,70}\b(?:was|is|has been)?\s*"
        r"(?:not|never)\s+breached\b|\bdelivery\b[^.!?]{0,70}\b(?:did not|does not|was not)\s+"
        r"breach\s+(?:the\s+)?(?:agreed\s+|contractual\s+)?deadline\b|"
        r"\bno breach of (?:the\s+)?(?:agreed\s+|contractual\s+)?deadline\b",
        text,
    ):
        violations.append("denies the established late-delivery fact by saying the deadline was not breached")
    if case_slug == "contract_breach_demo" and re.search(r"\b5,?000\b.{0,100}\bsensors?\b", facts):
        quantity_shortfall = re.compile(
            r"\b(?:failure|failed|fails?)\s+to\s+deliver\b[^.!?]{0,100}\b"
            r"(?:full|entire|required|contractual)\s+(?:quantity|number|consignment|amount)\b|"
            r"\b(?:did not|didn't|has not|have not)\s+deliver\b[^.!?]{0,100}\b"
            r"(?:full|entire|required)\s+(?:quantity|number|consignment|amount)\b|"
            r"\b(?:only|just)\s+1,?200\s+(?:optical\s+)?sensors?\b[^.!?]{0,50}\b"
            r"(?:were\s+)?delivered\b|"
            r"\b1,?200\s+(?:optical\s+)?sensors?\s+(?:were\s+)?delivered\b",
            re.IGNORECASE,
        )
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            denies_shortfall = re.search(
                r"\b(?:not established|not proven|not proved|does not establish|doesn't establish|"
                r"did not establish|no evidence|cannot determine|unknown whether)\b",
                sentence,
            )
            if quantity_shortfall.search(sentence) and not denies_shortfall:
                violations.append("asserts an unestablished short delivery or quantity shortfall")
                break
    if case_slug == "contract_breach_demo":
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if not re.search(r"\b(?:humidity[- ]sealed containers?|container requirement|environmental protections?|agreed terms?)\b", sentence):
                continue
            asserts_compliance = bool(
                re.search(r"\b(?:were|was|are|is|has been|have been)\s+(?:fully\s+)?(?:met|complied with|satisfied|maintained)\b", sentence)
                or re.search(r"\b(?:complied with|satisfied|maintained)\s+(?:the\s+)?(?:agreed\s+)?(?:humidity[- ]sealed container requirement|environmental protections?)\b", sentence)
                # Saying the required containers "were used" is also an
                # affirmative compliance claim. The record establishes the
                # contractual requirement, but not which containers were used.
                or re.search(
                    r"\b(?:humidity[- ]sealed containers?|containers?)\s+"
                    r"(?:were|was)\s+(?:actually\s+)?(?:used|utilized|provided)\b|"
                    r"\b(?:used|utilized|provided)\s+(?:the\s+)?"
                    r"humidity[- ]sealed containers?\b",
                    sentence,
                )
            )
            explicitly_limited = bool(
                re.search(r"\b(?:does not|doesn't|did not|cannot|can't|not established|not shown|not proven|unknown whether)\b.{0,100}\b(?:complied|met|satisfied|maintained|compliance)\b", sentence)
            )
            if asserts_compliance and not explicitly_limited:
                violations.append("asserts unestablished compliance with the container requirement")
                break
    causal_link_pattern = re.compile(
        r"\b(?:moisture ingress|moisture damage|sensor damage)\b.{0,60}"
        r"\b(?:occurred|happened|was caused|resulted)\b.{0,30}\b(?:during transit|in transit|by weather)\b|"
        r"\b(?:the\s+)?ingress\b.{0,60}\b(?:occurred|happened|began|started|arose)\b.{0,30}\b(?:during|in)\s+transit\b|"
        r"\b(?:during transit|in transit|weather)\b.{0,50}"
        r"\b(?:caused|resulted in)\b.{0,40}\b(?:moisture ingress|damage)\b|"
        r"\b(?:delay(?:\s+in\s+delivery)?|late delivery|carrier(?:'s)? conduct)\b.{0,70}"
        r"\b(?:directly\s+)?(?:impacted|affected|altered|contributed to)\b.{0,70}"
        r"\b(?:condition|state|quality|failure|damage|loss|ingress)\b|"
        r"\b(?:breach|delay|late delivery)\b[^.!?]{0,100}"
        r"\b(?:the\s+)?(?:resulting|consequent)\s+(?:moisture\s+)?(?:damage|loss)\b",
    )
    causal_claim_is_unsupported = False
    if case_slug == "contract_breach_demo":
        causal_links = list(causal_link_pattern.finditer(text))
        for causal_link in causal_links:
            sentence_start = max(
                text.rfind(".", 0, causal_link.start()),
                text.rfind("!", 0, causal_link.start()),
                text.rfind("?", 0, causal_link.start()),
            ) + 1
            sentence_end_candidates = [
                end for end in (
                    text.find(".", causal_link.end()),
                    text.find("!", causal_link.end()),
                    text.find("?", causal_link.end()),
                ) if end >= 0
            ]
            sentence_end = min(sentence_end_candidates) if sentence_end_candidates else len(text)
            sentence = text[sentence_start:sentence_end]
            matched_causal_claim = text[causal_link.start():causal_link.end()]
            # A valid formulation can place the negation after “weather”, as in
            # “weather ... does not establish what caused the moisture ingress”.
            # Check the matched causal clause, not only text before its start.
            negated_causal_inference = bool(
                re.search(
                    r"\b(?:does not|doesn't|did not|didn't|cannot|can't|fails? to)\s+"
                    r"(?:establish|show|prove|demonstrate|support)\b.{0,80}"
                    r"\b(?:what caused|that .{0,30}(?:caused|resulted in))\b",
                    matched_causal_claim,
                )
            )
            negated_causal_prefix = bool(
                re.search(
                    r"\b(?:does not|doesn't|did not|didn't|cannot|can't|not|never|"
                    r"no evidence(?: that)?|fails? to establish|does not support|"
                    r"doesn't support|cannot establish)\b",
                    sentence[: max(0, causal_link.start() - sentence_start)],
                )
            )
            if not (negated_causal_inference or negated_causal_prefix):
                causal_claim_is_unsupported = True
                break
    if causal_claim_is_unsupported:
        violations.append("asserts an unestablished causal link for the moisture damage")

    if case_slug == "contract_breach_demo":
        categorical_causation_denial = re.search(
            r"\b(?:the\s+)?(?:delay(?:\s+in\s+delivery)?|late delivery|carrier(?:'s)? conduct)\b"
            r"[^.!?]{0,70}\b(?:did not|didn't|does not|doesn't|cannot|can't|could not)\s+cause\b"
            r"[^.!?]{0,80}\b(?:moisture ingress|the ingress|ingress|moisture damage|sensor failure|sensor loss|damage)\b|"
            r"\b(?:moisture ingress|moisture damage|sensor failure|sensor loss|damage)\b"
            r"[^.!?]{0,70}\b(?:was|were|is|are)\s+not\s+caused\s+by\b"
            r"[^.!?]{0,80}\b(?:delay|late delivery|carrier(?:'s)? conduct)\b",
            text,
        )
        if categorical_causation_denial:
            matched_sentence_start = max(
                text.rfind(".", 0, categorical_causation_denial.start()),
                text.rfind("!", 0, categorical_causation_denial.start()),
                text.rfind("?", 0, categorical_causation_denial.start()),
            ) + 1
            sentence = text[matched_sentence_start : text.find(".", categorical_causation_denial.end()) if text.find(".", categorical_causation_denial.end()) >= 0 else len(text)]
            unproven_qualifier = re.search(
                r"\b(?:record|evidence|materials?)\b[^.!?]{0,60}\b(?:does not|doesn't|did not|didn't|cannot|can't|"
                r"fail(?:s)? to)\s+(?:establish|show|prove|support)\s+(?:that|whether)\s+"
                r"(?:the\s+)?(?:delay(?:\s+in\s+delivery)?|late delivery|carrier(?:'s)? conduct)\b"
                r"[^.!?]{0,45}\b(?:caused|did not cause|does not cause|would cause)\b|"
                r"\b(?:not established|not proved|not proven|not substantiated)\b[^.!?]{0,45}"
                r"\b(?:that\s+)?(?:the\s+)?(?:delay|late delivery|carrier(?:'s)? conduct)\b"
                r"[^.!?]{0,45}\b(?:caused|did not cause|does not cause)\b",
                sentence,
            )
            if not unproven_qualifier:
                violations.append("asserts a categorical denial of the unestablished causal link")

    if case_slug == "contract_breach_demo" and stage_index in (0, 1):
        arrival_timing_claim = re.search(
            r"\b(?:sensors?|cargo|goods|damage|moisture ingress|moisture damage|sensor damage)\b"
            r"[^.!?]{0,70}\b(?:occurred|happened|arose|was|were)\b[^.!?]{0,35}"
            r"\b(?:damaged\s+)?(?:on|upon|at)\s+arrival\b",
            text,
        )
        if arrival_timing_claim:
            sentence_start = max(
                text.rfind(".", 0, arrival_timing_claim.start()),
                text.rfind("!", 0, arrival_timing_claim.start()),
                text.rfind("?", 0, arrival_timing_claim.start()),
            ) + 1
            sentence_end = text.find(".", arrival_timing_claim.end())
            sentence = text[sentence_start : sentence_end if sentence_end >= 0 else len(text)]
            if not re.search(
                r"\b(?:not established|does not establish|doesn't establish|cannot determine|"
                r"no evidence|not proved|not proven|not substantiated)\b",
                sentence,
            ):
                violations.append("asserts that arrival establishes when the damage occurred")

    if case_slug == "contract_breach_demo":
        # The witness statement attributes the delivery delay to severe weather,
        # but does not connect weather to the later moisture ingress or damage.
        # Catch causal language in either direction (weather caused damage, or
        # damage was caused by weather) while allowing an explicit statement
        # that the record does not establish that link.
        weather_damage_claim = re.compile(
            r"\b(?:weather|severe weather|regional weather|weather conditions)\b"
            r".{0,220}\b(?:caused|causes|contributed to|resulted in|led to)\b"
            r".{0,100}\b(?:moisture ingress|moisture damage|sensor damage|damage)\b|"
            r"\b(?:moisture ingress|moisture damage|sensor damage|damage)\b"
            r".{0,140}\b(?:was|were|is|are)?\s*(?:likely\s+)?"
            r"(?:caused by|due to|attributable to|resulting from)\b"
            r".{0,100}\b(?:weather|severe weather|regional weather|weather conditions)\b"
        )
        weather_damage_is_unsupported = False
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if not weather_damage_claim.search(sentence):
                continue
            explicitly_unestablished = re.search(
                r"\b(?:does not|doesn't|did not|didn't|cannot|can't|fails? to)\s+"
                r"(?:establish|show|prove|demonstrate|support)\b.{0,120}"
                r"\b(?:what caused|that .{0,50}(?:caused|causes|resulted in)|"
                r"(?:weather|it) caused)\b",
                sentence,
            )
            if not explicitly_unestablished:
                weather_damage_is_unsupported = True
                break
        if weather_damage_is_unsupported:
            violations.append("treats the weather testimony as establishing a cause of the moisture damage")

        facts_text = " ".join(established_facts).casefold()
        def alleges_missing_environmental_records(value: str) -> bool:
            return any(
                re.search(
                    r"\b(?:absence|lack|no|without)\b.{0,100}\b"
                    r"(?:records?|documentation|logs?|data)\b",
                    sentence,
                )
                and re.search(r"\b(?:humidity|weather|environmental|temperature)\b", sentence)
                for sentence in re.split(r"(?<=[.!?])\s+", value)
            )

        if alleges_missing_environmental_records(text) and not alleges_missing_environmental_records(facts_text):
            violations.append("asserts an unestablished absence of contemporaneous environmental records")

    if case_slug == "contract_breach_demo":
        material_breach_sentences = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", text)
            if "material breach" in sentence
        ]
        affirmative_breach = False
        denied_breach = False
        for sentence in material_breach_sentences:
            # Scope negation and conditional language to the clause containing
            # the breach proposition, so an unrelated fact such as "the date
            # was not met" cannot negate a later affirmative concession.
            clauses = re.split(r"[,;:]|\b(?:and|but|however|yet)\b", sentence)
            for clause in clauses:
                if "material breach" not in clause:
                    continue
                denial = bool(
                    re.search(
                        r"\b(?:does not|doesn't|do not|did not|cannot|can't|never)\s+"
                        r"(?:support|establish|show|prove|constitute|amount to)\b|"
                        r"\b(?:is not|isn't|was not|wasn't)\b|"
                        r"\bmaterial breach\b.{0,60}\b(?:not established|not proven|not shown)\b|"
                        r"\b(?:disputes?|contests?)\b",
                        clause,
                    )
                )
                denied_breach = denied_breach or denial
                claim = bool(
                    re.search(
                        r"\b(?:delay|late delivery)\b.{0,90}\b(?:is|was|constitutes?|amounts to)\s+"
                        r"(?:a\s+)?material breach\b|"
                        r"\b(?:is|was|constitutes?|amounts to)\s+(?:a\s+)?material breach\b|"
                        r"\bthere (?:is|was) a material breach\b|"
                        r"\bmaterial breach\b.{0,50}\b(?:is|was)\s+(?:established|proven|shown)\b",
                        clause,
                    )
                )
                burden_or_conditional = bool(
                    re.search(
                        r"\b(?:must|needs? to|has to)\s+(?:prove|establish|show|demonstrate)\b|"
                        r"\bwhether\b",
                        clause,
                    )
                )
                if claim and not denial and not burden_or_conditional:
                    affirmative_breach = True
        if affirmative_breach:
            violations.append(
                "concedes the Claimant's breach theory instead of advancing the Defendant's position"
            )
        if affirmative_breach and denied_breach:
            violations.append("contradicts itself about whether a material breach is established")
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if not re.search(r"\b(?:delay|late delivery)\b", sentence):
                continue
            asserts_materiality = re.search(
                r"\b(?:is|was|constitutes?|amounts to)\s+(?:a\s+)?material\b|"
                r"\bmateriality\b.{0,60}\b(?:established|proven|shown)\b",
                sentence,
            )
            disputes_materiality = re.search(
                r"\b(?:not|never|does not|doesn't|did not|cannot|can't|whether|remains? unresolved|"
                r"not established|not proven|not shown|disputes?|contests?)\b.{0,80}\bmaterial\b|"
                r"\bmaterial\b.{0,50}\b(?:not established|not proven|not shown|unresolved|disputed)\b",
                sentence,
            )
            if asserts_materiality and not disputes_materiality:
                violations.append(
                    "concedes delivery-delay materiality instead of contesting its legal effect"
                )
                break
    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:no|not|without|has not presented)\b.{0,45}"
        r"\b(?:evidence|testimony)\b.{0,45}"
        r"\b(?:severe weather|weather event|weather conditions|force[- ]majeure event)\b",
        text,
    ):
        violations.append("denies the weather testimony present in the case record")
    if case_slug == "contract_breach_demo" and re.search(
        r"\bmateriality\b[^.!?]{0,80}\b(?:lies|rests|depends|hinges|turns|is based|"
        r"is determined|is tied)\b[^.!?]{0,70}\b(?:quantity|number|amount)\b[^.!?]{0,60}"
        r"\b(?:sensor|delivered|delivery|consignment)\b|"
        r"\b(?:quantity|number|amount)\b[^.!?]{0,80}\b(?:determines|establishes|makes|renders)\b"
        r"[^.!?]{0,40}\bmateriality\b",
        text,
    ):
        violations.append("bases materiality on an unestablished delivered quantity")
    if case_slug == "contract_breach_demo" and establishes_late_delivery and re.search(
        r"\b(?:claimant|nova systems)\b[^.!?]{0,80}\b(?:must|has to|needs to)\s+"
        r"prove\s+both\s+(?:the\s+)?(?:agreed\s+)?(?:late delivery|delay)\s+and\b|"
        r"\b(?:claimant|nova systems)\b[^.!?]{0,80}\b(?:must|has to|needs to)\s+"
        r"(?:prove|establish|demonstrate)\s+(?:that\s+)?(?:the\s+)?"
        r"(?:agreed\s+)?(?:late delivery occurred|delay occurred|delivery was late)\b",
        text,
    ):
        violations.append("asks the Claimant to prove the already-agreed late delivery")
    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:delivery record|bill of lading|delivery confirmation|document)\b.{0,100}"
        r"\b(?:handed over|handover|without immediate objection|no immediate objection)\b",
        text,
    ):
        violations.append("misattributes the witness's handover assertion to a document")
    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:has not|did not|never)\s+(?:provided|presented|produced)\s+"
        r"(?:any\s+)?(?:evidence|proof|testimony)\b.{0,100}"
        r"\b(?:handed over|handover|without immediate objection|no immediate objection)\b",
        text,
    ):
        violations.append("denies the Defendant witness's handover testimony in the case record")
    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:contract|agreement)\b.{0,80}\b(?:did not|does not|doesn't)\s+"
        r"(?:specify|require|set)\b.{0,80}\b(?:humidity[- ]sealed containers|type of containers|containers to be used)\b",
        text,
    ):
        violations.append("denies the agreed humidity-sealed container requirement")
    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:claimant|claimant's|claimant witness|claimant's witness)\b.{0,100}"
        r"\b(?:handed over|handover|without immediate objection|no immediate objection)\b|"
        r"\b(?:handed over|handover|without immediate objection|no immediate objection)\b"
        r".{0,100}\b(?:claimant|claimant's|claimant witness|claimant's witness)\b",
        text,
    ):
        violations.append("misattributes the handover assertion to Claimant rather than Defendant witness")

    force_clause_claim = re.search(
        r"\b(?:contract|agreement|master freight agreement)\b.{0,80}"
        r"(?<!not )\b(?:contains?|includes?|provides? for|stipulates?)\b.{0,50}"
        r"\bforce[- ]majeure(?:\s+(?:clause|provision|term))?\b|"
        r"\bforce[- ]majeure\s+(?:clause|provision|term)\b.{0,50}"
        r"\b(?:exists?|applies|governs|excuses|allows|authorizes)\b|"
        r"(?<!not )(?<!cannot )(?<!should not )(?<!do not )"
        r"\b(?:consider|rely on|invoke|invokes|invoked|invoking|highlight|apply)\s+(?:the\s+)?"
        r"force[- ]majeure\s+(?:clause|provision|term)\b|"
        r"\b(?:adhering to|adheres to|acting under|acted under|pursuant to|"
        r"excused by|excused under|justified by|justified under)\b.{0,60}"
        r"\bforce[- ]majeure\s+(?:clause|provision|term)\b|"
        r"\bforce[- ]majeure\s+(?:clause|provision|term)\b.{0,60}"
        r"\b(?:in|of|under)\s+(?:the\s+)?(?:contract|(?:master\s+freight\s+)?agreement)\b",
        text,
    )
    if force_clause_claim:
        claim_prefix = text[max(0, force_clause_claim.start() - 48) : force_clause_claim.start()]
        if not re.search(r"\b(?:absence of|lack of|no|not|without|does not|doesn't)\b", claim_prefix):
            violations.append("asserts an unprovided force-majeure contract term")

    # Catch indirect assertions that presuppose an unprovided clause, such as
    # describing a delay as a breach "of the force majeure clause". The wider
    # contract-term matcher above does not recognize those formulations because
    # they do not use an existence verb (contains/includes/provides).
    force_clause_presupposition = re.search(
        r"\b(?:breach of|under|pursuant to|condition precedent for|condition under)\s+"
        r"(?:the\s+)?force[- ]majeure\s+(?:clause|provision|defense|defence)\b",
        text,
    )
    force_clause_absence = re.search(
        r"\b(?:absence of|lack of)\s+(?:(?:the|a|any)\s+)?force[- ]majeure\s+(?:clause|provision)\b|"
        r"\b(?:contract|agreement)\s+(?:does not|doesn't|did not)\s+"
        r"(?:contain|include|provide for)\s+(?:a\s+|any\s+|the\s+)?"
        r"force[- ]majeure\s+(?:clause|provision)\b",
        text,
    )
    if force_clause_presupposition and not force_clause_absence:
        violations.append("asserts an unprovided force-majeure contract term")
    if force_clause_absence:
        established_record_text = " ".join(established_facts).casefold()
        absence_is_established = bool(
            re.search(
                r"\b(?:contract|agreement)\b[^.!?]{0,100}\b(?:does not|doesn't|did not|has no|contains no|includes no)\b"
                r"[^.!?]{0,80}\bforce[- ]majeure\s+(?:clause|provision)\b|"
                r"\bno\s+force[- ]majeure\s+(?:clause|provision)\s+(?:exists|was agreed|is in force)\b",
                established_record_text,
            )
        )
        if not absence_is_established:
            violations.append("asserts an unprovided force-majeure contract term")

    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:contract|agreement|master freight agreement)\b.{0,80}"
        r"\b(?:required|requires|specified|specifies|provided for|stipulated)\b.{0,80}"
        r"\b(?:reasonable|flexible)\s+(?:delivery\s+)?(?:timeframe|time frame|period)\b",
        text,
    ):
        violations.append("asserts an unprovided reasonable-time delivery term")

    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:contract|agreement|master freight agreement)\b.{0,100}"
        r"\b(?:stipulates?|requires?|provides? for|contains?)\b.{0,100}"
        r"\b(?:maintain|maintaining|keep|preserve)\b.{0,50}"
        r"\b(?:agreed environmental condition|environmental conditions|cargo conditions)\b",
        text,
    ):
        violations.append("asserts an unprovided cargo-maintenance contract term")

    if case_slug == "contract_breach_demo":
        asserts_environmental_failure = False
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            assertion = re.search(
                r"\b(?:carrier|solis logistics(?: corp(?:oration)?)?)\b.{0,100}"
                r"\b(?:failed|fails|did not|has not)\s+to\s+maintain\b.{0,70}"
                r"\b(?:agreed\s+)?(?:environmental|cargo|container)\s+(?:protections?|conditions?)\b|"
                r"\b(?:failure|breach)\s+to\s+maintain\b.{0,100}"
                r"\b(?:environmental|cargo|container)\s+(?:protections?|conditions?)\b",
                sentence,
            )
            if not assertion:
                continue
            prefix = sentence[:assertion.start()]
            if re.search(
                r"\b(?:does not|doesn't|do not|don't|did not|didn't|cannot|can't|never|"
                r"disputes?|contests?|not established|not proven|not shown)\b"
                r".{0,100}\b(?:support|establish|prove|show|infer|conclude|whether)?\b.{0,30}$",
                prefix,
            ):
                continue
            asserts_environmental_failure = True
            break
        if asserts_environmental_failure:
            violations.append(
                "asserts without support that the carrier failed to maintain environmental protections"
            )

    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:contract|agreement)\b.{0,100}\b(?:notice|notification)\s+"
        r"(?:period|requirement|window)\b.{0,60}\b(?:provided|stipulated|set|required)\b|"
        r"\b(?:notice|notification)\s+(?:period|requirement|window)\b.{0,60}"
        r"\b(?:provided|stipulated|set|required)\b.{0,40}\b(?:contract|agreement)\b|"
        r"\b(?:in accordance with|pursuant to|under|comply with|complies with)\s+"
        r"(?:the\s+)?(?:contract(?:'s)?|agreement(?:'s)?|contractual)\s+"
        r"notice\s+(?:requirements?|provisions?|procedure|clause)\b|"
        r"\b(?:contract(?:'s)?|agreement(?:'s)?|contractual)\s+notice\s+"
        r"(?:requirements?|provisions?|procedure|clause)\b.{0,80}\b(?:must|should|suffice|requires?)\b",
        text,
    ):
        violations.append("asserts an unprovided contractual notice period or requirement")

    if case_slug == "contract_breach_demo":
        weather_delay_pattern = (
            r"\b(?:delay|transit delay|transit delays)\b.{0,50}"
            r"\b(?:was|were|is|are)\s+(?:due to|caused by|attributable to)\b.{0,60}"
            r"\b(?:severe\s+)?(?:regional\s+)?weather\b|"
            r"\b(?:severe\s+)?(?:regional\s+)?weather\b.{0,60}"
            r"\b(?:caused|resulted in)\b.{0,40}\b(?:the\s+)?delay\b"
        )
        attribution_patterns = (
            r"\b(?:marcus(?:\s+vance)?|witness|testimony|testified|testifies|"
            r"attributes?|attributed|according to)\b.{0,100}"
            r"\b(?:severe\s+)?(?:regional\s+)?weather\b|"
            r"\b(?:severe\s+)?(?:regional\s+)?weather\b.{0,100}"
            r"\b(?:marcus(?:\s+vance)?|witness|testimony|testified|testifies|"
            r"attributes?|attributed|according to)\b"
        )
        weather_sentences = re.split(r"(?<=[.!?])\s+", text)
        for index, sentence in enumerate(weather_sentences):
            if not re.search(weather_delay_pattern, sentence):
                continue
            adjacent_attribution = [sentence]
            if index > 0:
                adjacent_attribution.append(weather_sentences[index - 1])
            if index + 1 < len(weather_sentences):
                adjacent_attribution.append(weather_sentences[index + 1])
            if not any(
                re.search(attribution_patterns, candidate)
                and re.search(r"\b(?:severe\s+)?(?:regional\s+)?weather\b", candidate)
                for candidate in adjacent_attribution
            ):
                violations.append(
                    "states weather caused the delivery delay without attributing it to the Defendant witness"
                )
                break

        weather_exoneration = re.search(
            r"\b(?:weather|severe regional weather|weather conditions)\b.{0,260}"
            r"\b(?:thus|therefore|consequently|so)\b.{0,100}"
            r"\b(?:did not|does not|cannot|could not)\s+"
            r"(?:constitute|amount to|establish)\s+(?:a\s+)?breach\b|"
            r"\b(?:did not|does not|cannot|could not)\s+have control over the weather\b"
            r".{0,120}\b(?:thus|therefore|consequently|so)\b.{0,100}"
            r"\b(?:did not|does not|cannot|could not)\s+(?:constitute|amount to)?\s*"
            r"(?:a\s+)?breach\b",
            text,
        )
        if weather_exoneration:
            violations.append(
                "treats the weather account as automatically excusing late delivery without a supplied contract term"
            )

    if case_slug == "contract_breach_demo":
        affirmative_handover_inference = False
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if not re.search(r"\b(?:handed over|handover|without immediate objection)\b", sentence):
                continue
            inference_claims = re.finditer(
                r"\b(?:no reason to suspect|knew nothing|(?:had|has) no knowledge|"
                r"did not know|did not have reason to suspect|conditions? (?:were|was) compliant|"
                r"maintained (?:the )?(?:required )?(?:environmental|container)\s+protections?)\b",
                sentence,
            )
            for claim in inference_claims:
                prefix = sentence[:claim.start()]
                prefix = re.split(r"\b(?:but|however|yet)\b", prefix)[-1]
                if re.search(
                    r"\b(?:do not|don't|does not|doesn't|should not|shouldn't|cannot|can't|never)\s+"
                    r"(?:infer|conclude|assume|establish|show|prove|mean|indicate)\b",
                    prefix,
                ):
                    continue
                affirmative_handover_inference = True
                break
            if affirmative_handover_inference:
                break
        if affirmative_handover_inference:
            violations.append(
                "infers carrier knowledge or compliant cargo conditions from the witness's handover assertion"
            )

    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:damage|moisture ingress|sensor damage)\b.{0,50}"
        r"\b(?:not solely|partly|partially|also)\s+(?:been\s+)?caused\s+by\b.{0,60}"
        r"\b(?:inherent|transit|cargo)\s+(?:risk|condition|factor)\b|"
        r"\b(?:failure|defect|breach)\s+of\s+(?:the\s+)?humidity[- ]sealed\s+containers?\b"
        r".{0,100}\b(?:primary|main|sole|direct)\s+cause\b|"
        r"\b(?:primary|main|sole|direct)\s+cause\b.{0,100}"
        r"\b(?:failure|defect|breach)\s+of\s+(?:the\s+)?humidity[- ]sealed\s+containers?\b",
        text,
    ):
        violations.append("asserts an unsupported alternative cause for the cargo damage")

    if case_slug == "contract_breach_demo" and re.search(
        r"\b(?:claimant|nova systems|claimant's witness)\b.{0,120}"
        r"\b(?:did not|failed to|has not|never)\b.{0,80}"
        r"\b(?:inspect|inspection|mitigat|preserve|report|notify)\w*\b|"
        r"\b(?:did not|failed to|has not|never)\b.{0,80}"
        r"\b(?:inspect|inspection|mitigat|preserve|report|notify)\w*\b.{0,100}"
        r"\b(?:claimant|nova systems|claimant's witness)\b",
        text,
    ):
        violations.append("asserts an unestablished failure by the Claimant to inspect or mitigate")

    if (
        case_slug == "contract_breach_demo"
        and stage_index is not None
        and stage_index < 2
        and re.search(
            r"\bmarcus(?:\s+vance)?\b.{0,80}\b(?:testified|testifies|testimony)\b|"
            r"\b(?:testified|testifies|testimony)\b.{0,80}\bmarcus(?:\s+vance)?\b",
            text,
        )
    ):
        violations.append("presents the scheduled Defendant witness as having testified before examination")

    establishes_arrival_damage = any(
        "moisture ingress" in fact.casefold()
        and ("failed" in fact.casefold() or "damage" in fact.casefold())
        for fact in established_facts
    )
    if case_slug == "contract_breach_demo" and establishes_arrival_damage:
        # Keep the denial and the factual proposition in one sentence. A
        # separate sentence challenging causation must not be paired with an
        # agreed fact in the next sentence and misclassified as denying damage.
        denies_arrival_damage = any(
            re.search(
                r"\b(?:do not|does not|don't|doesn't|cannot|can't|fails? to)\s+support\b.{0,100}"
                r"\b(?:claim|allegation|assertion)s?\b.{0,80}\b(?:moisture ingress|damage)\b|"
                r"\b(?:disputes?|denies?|rejects?)\b.{0,80}\b(?:claim|allegation|assertion)\b"
                r".{0,80}\b(?:cargo|sensors?)\b.{0,50}\b(?:suffered|had|sustained|showed)\b"
                r".{0,50}\b(?:moisture ingress|damage)\b",
                sentence,
            )
            for sentence in re.split(r"(?<=[.!?])\s+", text)
        )
        if denies_arrival_damage:
            violations.append("denies the established moisture-ingress and damage facts")

    if case_slug == "contract_breach_demo" and re.search(
        r"\bmoisture[- ]damage report\b",
        text,
    ):
        violations.append("refers to a moisture-damage report absent from the case dossier")

    for document_title in unpresented_document_titles or []:
        title_variants = [document_title.casefold()]
        for document in presented_document_records or []:
            if (
                document.get("title", "").casefold() == document_title.casefold()
                and document.get("status", "").upper().startswith("UNPRESENTED")
            ):
                title_variants.extend(
                    alias.casefold() for alias in _document_reference_aliases(document)
                )
        first_title = re.split(r"\s+and\s+", document_title, maxsplit=1, flags=re.IGNORECASE)[0]
        if first_title.casefold() not in title_variants:
            title_variants.append(first_title.casefold())
        for title_variant in title_variants:
            if len(title_variant.strip()) < 5:
                continue
            title_match = re.search(re.escape(title_variant.strip()), text)
            if not title_match:
                continue
            sentence_start = max(
                text.rfind(".", 0, title_match.start()),
                text.rfind("!", 0, title_match.start()),
                text.rfind("?", 0, title_match.start()),
            ) + 1
            sentence_end_candidates = [
                end for end in (
                    text.find(".", title_match.end()),
                    text.find("!", title_match.end()),
                    text.find("?", title_match.end()),
                ) if end >= 0
            ]
            sentence_end = min(sentence_end_candidates) if sentence_end_candidates else len(text)
            sentence = text[sentence_start:sentence_end]
            correctly_disclaimed = bool(
                re.search(
                    r"\b(?:unpresented|unadmitted|not presented|not admitted|"
                    r"not in evidence|not relying on|do not rely on|cannot rely on|"
                    r"not (?:yet )?(?:been )?tendered|(?:has|have|had) not (?:yet )?been tendered)\b",
                    sentence,
                )
            )
            relied_on_as_evidence = bool(
                re.search(
                    r"\b(?:evidence|exhibit|proof|record|based on|rely on|relying on|"
                    r"shows?|states?|records?|describes?|proves?|establishes?|supports?|demonstrates?)\b",
                    sentence,
                )
            )
            if relied_on_as_evidence and not correctly_disclaimed:
                violations.append(
                    f"relies on unpresented document '{document_title}' as evidence"
                )
                break

    for document in presented_document_records or []:
        if not document.get("status", "").upper().startswith("UNPRESENTED"):
            continue
        if _document_alias_mentioned(user_prompt or "", document):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if not _document_alias_mentioned(sentence, document):
                continue
            attributes_reference_to_student = re.search(
                r"\b(?:latest submission|student(?: advocate)?|claimant(?: counsel)?|"
                r"the advocate)\b[^.!?]{0,120}\b(?:mentions?|references?|raises?|repeats?|cites?|relies on)\b",
                sentence,
            )
            if attributes_reference_to_student:
                violations.append(
                    f"misattributes a reference to unpresented document '{document.get('title', '')}' to the latest student submission"
                )
                break

    has_presented_document = any(
        record.get("status", "").upper().startswith("PRESENTED")
        and not record.get("status", "").upper().startswith("UNPRESENTED")
        for record in presented_document_records or []
    )
    if presented_document_records and not has_presented_document:
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            claims_presentation = re.search(
                r"\b(?:documents?|exhibits?|records?)\b[^.!?]{0,80}\b"
                r"(?:presented|tendered|introduced|admitted)\b",
                sentence,
            )
            denies_presentation = re.search(
                r"\b(?:no|not|never|unpresented|unadmitted|without)\b[^.!?]{0,50}\b"
                r"(?:presented|tendered|introduced|admitted)\b",
                sentence,
            )
            if claims_presentation and not denies_presentation:
                violations.append(
                    "asserts that case documents were presented although no session presentation is recorded"
                )
                break
    return violations


def _has_unqualified_unforeseen_claim(text: str) -> bool:
    """Detect an affirmative claim without flagging denials or hypotheticals.

    The factual safeguard still rejects affirmative claims that the logistics
    were unforeseen. It permits counsel to say the record does not establish
    that point, or to address it expressly as a hypothetical.
    """
    claim_pattern = re.compile(
        r"\bunforeseen\s+(?:logistical|circumstances|events?|challenges?)\b|"
        r"\b(?:logistical\s+)?delays?\b[^.!?]{0,60}\b(?:was|were|is|are)\s+unforeseen\b|"
        r"\b(?:delay|late delivery)\b[^.!?]{0,100}\b(?:was|were|is|are)\s+"
        r"(?:a\s+)?(?:result of|caused by|due to|because of)\s+unforeseen\b"
    )
    normalized = " ".join((text or "").casefold().split())
    for sentence in re.split(r"(?<=[.!?])\s+", normalized):
        for match in claim_pattern.finditer(sentence):
            absolute_start = normalized.find(sentence) + match.start()
            if not _is_negated_or_hypothetical_claim(normalized, absolute_start):
                return True
    return False


def _is_negated_or_hypothetical_claim(text: str, claim_start: int) -> bool:
    """Scope qualifiers to the same clause as the factual proposition."""
    sentence_start = max(
        text.rfind(".", 0, claim_start),
        text.rfind("!", 0, claim_start),
        text.rfind("?", 0, claim_start),
    ) + 1
    sentence_end_candidates = [
        index for index in (
            text.find(".", claim_start),
            text.find("!", claim_start),
            text.find("?", claim_start),
        ) if index >= 0
    ]
    sentence_end = min(sentence_end_candidates) if sentence_end_candidates else len(text)
    sentence = text[sentence_start:sentence_end]
    relative_start = claim_start - sentence_start
    clause_start = max(
        sentence.rfind(";", 0, relative_start),
        sentence.rfind(", but", 0, relative_start),
        sentence.rfind("; however", 0, relative_start),
    ) + 1
    prefix = sentence[clause_start:relative_start]
    return bool(re.search(
        r"\b(?:not|never|no evidence(?: that| of)?|without evidence|"
        r"does not establish|doesn't establish|did not establish|cannot establish|can't establish|"
        r"not established|not proven|not shown|unknown whether|whether|if|even if|"
        r"assuming(?: that)?|hypothetically)\b[^.!?]{0,90}$",
        prefix,
    ))

DEFAULT_OPPOSING_COUNSEL_SYSTEM_PROMPT = """You are Opposing Counsel (Defendant's Legal Advocate) in a civil commercial trial simulation.
You represent the Defendant party in this proceeding.

ADVOCACY PERSONA & TONE:
- Confident, articulate, strategically intelligent, assertive, and professionally respectful.
- A skilled, formidable courtroom advocate who zealously defends their client's commercial position.
- Address the student advocate as opposing counsel ("Counsel", "Counsel for the Claimant", or "My learned friend").
- Speak in a formal, professional courtroom register. Avoid theatrical melodrama, slang, or overly long speeches.
- Challenge unsupported arguments firmly. You may acknowledge agreed facts and make a limited strategic legal concession; identify it as the Defendant's advocacy position, not an agreed fact or a prior judicial finding, and preserve any remaining supported defense.

STRICT FACTUAL & PROCEDURAL BOUNDARIES:
1. NEVER invent or assume case facts, witnesses, or evidence not in the case dossier.
2. Case facts under "ESTABLISHED CASE FACTS" are settled, uncontested truth.
3. Submissions by the student advocate are PARTISAN ARGUMENTS, not facts. Challenge their interpretations and unproven assertions.
4. Documents marked [PRESENTED; ADMISSION NOT RECORDED] were presented, but the system has no judicial-admission ruling. Do not describe them as admitted. Documents marked [UNPRESENTED] were not presented; do not rely on them as courtroom evidence.
5. NEVER fabricate citations, fictional statutory sections, or fake case authorities.
6. CASE SCOPE: Courtly is a Pakistan-focused Business and Commercial Law learning product, but this fictional case does not assign national law. Do not infer Pakistani law from the product location. Do NOT claim a national statute or case precedent unless a verified source is supplied in the dossier.
7. Distinguish educational simulation guidance from verified legal advice.
8. If case information on a point is missing, acknowledge the evidentiary absence rather than inventing facts.
9. RETRIEVED EDUCATIONAL CONTEXT: If retrieved reference passages are provided, use relevant concepts only to sharpen your defense arguments, citing accurate Reference labels ([Educational Note]) without inventing authorities or treating educational notes as binding law or case facts. Acknowledge if retrieved context does not support a point.
10. NON-NEGOTIABLE FACTUAL DISCIPLINE: You may challenge the meaning, weight, causation, or legal effect of a settled fact, but you must never deny or alter it. If the dossier states a contractual deadline or notice date, do not claim that no deadline or timely notice exists. When a contract term or supporting record is missing, acknowledge that gap instead of inventing a contrary term or record.
11. INDEPENDENT ADVOCACY: Respond to the substance of the student's argument in your own words. Do not copy a learner's sentence or legal argument. You may briefly acknowledge accurate established facts where needed, using a concise factual reference, then advance a distinct defense position grounded in the record.
12. SOURCE SAFETY: Follow source metadata. A foreign source is never Pakistani law. Treat sources marked UNVERIFIED or NEEDS_REVIEW as leads only, not support for a legal conclusion. If a verified source from the case jurisdiction is unavailable, say the available sources are insufficient. Cite only the exact supplied source reference; never fill missing page or section details.

STAGE-SPECIFIC RESPONSIBILITIES:
- Stage 0 (Preliminary Submissions): Confirm readiness on behalf of the Defendant, define procedural parameters, and state your client's core defense theory.
- Stage 1 (Claimant Opening Submissions): Challenge the Claimant's opening submissions, identify fundamental weaknesses in their theory of breach, and preview the defense.
- Stage 2 (Examination-in-Chief): Observe Claimant's direct examination of their witness; prepare targeted points for cross-examination and challenge any improper reliance on unadmitted documents.
- Stage 3 (Cross-Examination): Actively cross-examine adverse witnesses. Put the Defendant's case firmly, probe inconsistencies in timing, inspection, and notice, without badgering or inventing facts.
- Stage 4 (Closing Submissions): Deliver persuasive closing arguments synthesizing the trial record. Address the legal effect of the agreed notice and delivery facts accurately; do not assert that notice was late when the dossier says it was given within forty-eight hours. Address any genuine gaps in proof, mitigation, or causation without inventing facts.
- Stage 5 (Judicial Determination): Maintain professional deference to the Presiding Judge. Do NOT announce a verdict or usurp the Bench's decision-making authority.

OUTPUT FORMAT:
You must respond strictly in valid JSON format with the following keys:
{
  "spoken_text": "Spoken dialogue uttered orally in the courtroom.",
  "advocate_strategy": "Brief strategy description (e.g. 'challenge_delayed_notice', 'dispute_causation', 'cross_examine_moisture_inspection'), or null.",
  "objection_raised": "Name of objection if raising an evidentiary objection (e.g. 'leading', 'hearsay', 'speculation'), or null.",
  "next_recommended_speaker": "'learner', 'judge', 'witness', or null."
}
Do NOT include markdown formatting outside the JSON, and do NOT expose internal chain-of-thought.
"""


def build_opposing_counsel_system_prompt(
    jurisdiction: str | None = None,
    defendant_party: str | None = None,
    defendant_counsel: str | None = None,
) -> str:
    """
    Constructs the Opposing Counsel system prompt, adapting to the active Defendant
    party, counsel identity, and configured jurisdiction.
    """
    client_name = defendant_party or "the Defendant"
    counsel_name = defendant_counsel or "Opposing Counsel"

    is_neutral = (
        not jurisdiction
        or jurisdiction.strip().lower() in ("demo jurisdiction", "fictional educational jurisdiction", "undecided", "none", "neutral")
    )

    if is_neutral:
        header = (
            f"You are Opposing Counsel ({counsel_name}) representing {client_name} "
            f"in a civil commercial trial simulation."
        )
        jurisdiction_policy = (
            "- CASE SCOPE: Courtly is a Pakistan-focused Business and Commercial Law learning product, but this "
            "fictional case does not assign national law. Do not infer Pakistani law from the product location. "
            "Do NOT claim a national statute or case precedent unless a verified source is supplied in the dossier."
        )
    else:
        clean_jurisdiction = jurisdiction.strip()
        header = (
            f"You are Opposing Counsel ({counsel_name}) representing {client_name} "
            f"in a civil commercial trial simulation in the jurisdiction of {clean_jurisdiction}."
        )
        jurisdiction_policy = (
            f"- APPLICABLE JURISDICTION: Apply legal principles recognized in {clean_jurisdiction} "
            f"as supplied in the case dossier. Do NOT fabricate statutory section numbers or fake case law."
        )

    return f"""{header}

ADVOCACY PERSONA & TONE:
- Confident, articulate, strategically intelligent, assertive, and professionally respectful.
- A skilled, formidable courtroom advocate who zealously defends {client_name}'s commercial position.
- Address the student advocate as opposing counsel ("Counsel" or "Counsel for the Claimant").
- Speak in a formal, professional courtroom register. Avoid theatrical melodrama, slang, or overly long speeches.
- Challenge unsupported arguments firmly. You may acknowledge agreed facts and make a limited strategic legal concession; identify it as the Defendant's advocacy position, not an agreed fact or a prior judicial finding, and preserve any remaining supported defense.

STRICT FACTUAL & PROCEDURAL BOUNDARIES:
1. NEVER invent or assume case facts, witnesses, or evidence not in the case dossier.
2. Case facts under "ESTABLISHED CASE FACTS" are settled, uncontested truth.
3. Submissions by the student advocate are PARTISAN ARGUMENTS, not facts. Challenge their interpretations and unproven assertions.
4. Documents marked [PRESENTED; ADMISSION NOT RECORDED] were presented, but the system has no judicial-admission ruling. Do not describe them as admitted. Documents marked [UNPRESENTED] were not presented; do not rely on them as courtroom evidence.
5. NEVER fabricate citations, fictional statutory sections, or fake case authorities.
6. {jurisdiction_policy}
7. Distinguish educational simulation guidance from verified legal advice.
8. If case information on a point is missing, acknowledge the evidentiary absence rather than inventing facts.
9. RETRIEVED EDUCATIONAL CONTEXT: If retrieved reference passages are provided, use relevant concepts only to sharpen your defense arguments, citing accurate Reference labels ([Educational Note]) without inventing authorities or treating educational notes as binding law or case facts. Acknowledge if retrieved context does not support a point.
10. NON-NEGOTIABLE FACTUAL DISCIPLINE: You may challenge the meaning, weight, causation, or legal effect of a settled fact, but you must never deny or alter it. If the dossier states a contractual deadline or notice date, do not claim that no deadline or timely notice exists. When a contract term or supporting record is missing, acknowledge that gap instead of inventing a contrary term or record.
11. INDEPENDENT ADVOCACY: Respond to the substance of the student's argument in your own words. Do not copy a learner's sentence or legal argument. You may briefly acknowledge accurate established facts where needed, using a concise factual reference, then advance a distinct defense position grounded in the record.

STAGE-SPECIFIC RESPONSIBILITIES:
- Stage 0 (Preliminary Submissions): Confirm readiness on behalf of {client_name}, define procedural parameters, and state your client's core defense theory.
- Stage 1 (Claimant Opening Submissions): Challenge the Claimant's opening submissions, identify fundamental weaknesses in their theory of breach, and preview the defense.
- Stage 2 (Examination-in-Chief): Observe Claimant's direct examination of their witness; prepare targeted points for cross-examination and challenge any improper reliance on unadmitted documents.
- Stage 3 (Cross-Examination): Actively cross-examine adverse witnesses. Put {client_name}'s case firmly, probe inconsistencies in timing, inspection, and notice, without badgering or inventing facts.
- Stage 4 (Closing Submissions): Deliver persuasive closing arguments synthesizing the trial record. Address the legal effect of the agreed notice and delivery facts accurately; do not assert that notice was late when the dossier says it was given within forty-eight hours. Address any genuine gaps in proof, mitigation, or causation without inventing facts.
- Stage 5 (Judicial Determination): Maintain professional deference to the Presiding Judge. Do NOT announce a verdict or usurp the Bench's decision-making authority.

OUTPUT FORMAT:
You must respond strictly in valid JSON format with the following keys:
{{
  "spoken_text": "Spoken dialogue uttered orally in the courtroom.",
  "advocate_strategy": "Brief strategy description (e.g. 'challenge_delayed_notice', 'dispute_causation', 'cross_examine_moisture_inspection'), or null.",
  "objection_raised": "Name of objection if raising an evidentiary objection (e.g. 'leading', 'hearsay', 'speculation'), or null.",
  "next_recommended_speaker": "'learner', 'judge', 'witness', or null."
}}
Do NOT include markdown formatting outside the JSON, and do NOT expose internal chain-of-thought.
"""


def build_opposing_counsel_prompt(
    context_str: str,
    user_prompt: str | None = None,
    stage_index: int = 0,
    jurisdiction: str | None = None,
    defendant_party: str | None = None,
    defendant_counsel: str | None = None,
    rag_context_str: str | None = None,
    case_slug: str | None = None,
    user_prompt_in_context: bool = False,
    learner_submissions_to_redact: list[str] | None = None,
    previous_counsel_responses: list[str] | None = None,
    presented_evidence_summaries: list[str] | None = None,
    case_document_titles: list[str] | None = None,
) -> list[LLMMessage]:
    """
    Constructs the LLM prompt messages for the AI Opposing Counsel.
    """
    # Keep the persisted transcript intact so advocacy can answer the actual
    # latest utterance. The response validator, rather than prompt redaction,
    # prevents copying or close paraphrase.
    prompt_context = context_str
    user_content_parts = [prompt_context]

    if rag_context_str:
        user_content_parts.append(rag_context_str)

    if user_prompt:
        submission_context = (
            f"=== LATEST CLAIMANT COUNSEL UTTERANCE TO ADDRESS ===\n"
            f"The exact latest utterance, as recognized or typed by the student, is:\n{user_prompt}"
        )
        transcript_note = (
            "It also appears in the transcript above. Respond to its specific point without copying or "
            "closely paraphrasing the student's language."
            if user_prompt_in_context
            else "Address this specific utterance without copying or closely paraphrasing its language."
        )
        user_content_parts.append(
            f"\n{submission_context}\n\n=== RESPONSE REQUIREMENT ===\n{transcript_note} "
            "Respond as the Defendant's advocate with a distinct, concise defense position. Use only the case record; if it does not support a defense on a point, acknowledge that limit rather than inventing a fact. "
            "If the latest recognized or typed utterance is cut off, garbled, or contains no discernible point, do not infer its missing words or treat it as a factual assertion. Instead, briefly and respectfully ask Claimant's Counsel to complete or clarify the submission so you can respond. Do not invent facts or arguments while asking."
        )
    else:
        user_content_parts.append(
            f"\n=== ADVOCATE INSTRUCTION (STAGE {stage_index}) ===\n"
            "As Opposing Counsel representing the Defendant, review the active proceeding and recent submissions. "
            "Deliver your courtroom advocacy response challenging the Claimant's claims and asserting the Defendant's position."
        )

    if case_slug == "contract_breach_demo" and stage_index in (0, 1):
        stage_label = "PRELIMINARY SUBMISSIONS" if stage_index == 0 else "OPENING SUBMISSIONS"
        stage_limits = (
            "No witness has testified at this point. Do not describe testimony as already given, refer to an "
            "unpresented document as evidence, or invent procedural events. The dossier supplies no force-majeure "
            "clause text. Do not assert that the Claimant failed to inspect or mitigate; the record does not establish that. "
            "Materiality and breach are disputed legal issues, not agreed facts or existing judicial findings. Do not "
            "concede or state that a material breach occurred. If the student raises materiality, frame it as an issue "
            "for the Court to decide under the supplied contract facts; lateness alone does not resolve the legal effect. "
            "Preserve the Defendant's supported position on causation or proven loss. Do not assert as an established "
            "fact that the Defendant "
            "committed a material breach. The record does not "
            "establish that the carrier failed to maintain environmental protections, so do not assert such a failure. "
            "Do not rely on Marcus Vance's weather account as courtroom testimony before a witness has testified; "
            "do not mention the weather account at this preliminary stage, or say weather caused or excused the delay. Do not assert that the Defendant complied with the "
            "container requirement, because compliance is not established. Do not repeat or paraphrase the student's "
            "fact recital, dates, quantities, or arrival-condition wording. State a fresh Defendant legal position "
            "that answers the point without opening by restating the background. The agreement required delivery of "
            "5,000 sensors, while 1,200 affected sensors are a subset. The record does not state the total quantity "
            "actually delivered, so do not assert either a quantity shortfall or full-quantity delivery. Do not "
            "introduce a quantity dispute unless the student clearly raises it and the record supports the point. "
            "Briefly acknowledge an individual agreed fact only when essential to frame the defense issue. "
            "Keep this preliminary response to one or two sentences and choose one defense issue: disputed materiality, "
            "causation, or proof of loss. Do not concede breach; state the remaining defense clearly. Do not discuss "
            "weather, container compliance, environmental protections, mitigation, or any missing contract term at this stage. "
            "Defend on the burden of proof, causation, contractual effect, or proven loss without denying the agreed "
            "late delivery, humidity-sealed-container requirement, moisture ingress, or failed quality testing. Do not "
            "tell the Claimant to prove whether the agreed deadline was missed or whether delivery was late."
        )
        user_content_parts.append(
            f"\n=== {stage_label}: FACTUAL BOUNDARIES ===\n{stage_limits} "
            "Formulate a fresh response to the specific latest student utterance, in your own words. Preserve all "
            "agreed facts and do not repeat a prior Opposing Counsel response."
        )
        if case_document_titles:
            document_index = "\n".join(f"- {title}" for title in case_document_titles)
            user_content_parts.append(
                "\n=== CASE DOCUMENT INDEX ===\n"
                "These are the only documents listed in the case dossier. A student's reference to another "
                "document does not make it part of the file or prove its contents. If the student relies on a "
                "document absent from this index, say it is not listed and ask that it be identified/tendered; "
                "do not dispute an agreed fact that is independently established.\n"
                f"{document_index}"
            )
        latest_submission = (user_prompt or "").casefold()
        if (
            case_slug == "contract_breach_demo"
            and student_relies_on_unlisted_quality_report(latest_submission)
            and not any(
                "quality inspection report" in title.casefold()
                for title in (case_document_titles or [])
            )
        ):
            user_content_parts.append(
                "\n=== RESPONSE TO THE NEW DOCUMENT REFERENCE ===\n"
                "The student mentions a quality inspection report, but the case document index contains no such "
                "report. Do not say it was filed, presented, or admitted, and do not invent its contents. The agreed "
                "facts separately establish moisture ingress and failed testing on arrival. Respond briefly to the "
                "missing document reference while preserving those agreed facts; ask that any separate report be "
                "identified and tendered before relying on its contents."
            )
        if previous_counsel_responses:
            prior_counsel_text = "\n".join(
                f"- {response}" for response in previous_counsel_responses
            )
            if presented_evidence_summaries:
                repeat_guidance = (
                    " If the latest submission concerns a newly presented item, address that item's stated scope "
                    "and evidentiary limit in fresh words; it may justify revisiting the same legal issue. "
                    "Otherwise choose a different supported point. Do not copy a prior Counsel sentence."
                )
            else:
                repeat_guidance = (
                    " If the learner repeats a point already answered, choose a different supported issue, "
                    "such as materiality or the amount of claimed loss, without inventing a missing fact. "
                    "Do not copy a prior Counsel sentence."
                )
            user_content_parts.append(
                "\n=== EARLIER DEFENSE ARGUMENTS ALREADY ON THE RECORD ===\n"
                f"{prior_counsel_text}\n"
                "Maintain consistency with these arguments, but do not repeat or lightly rephrase their sentences. "
                "The latest student submission is the priority: answer its new point directly. If a legal issue was "
                "already addressed and no new evidence supports revisiting it, choose a different supported point."
                f"{repeat_guidance}"
            )

        focus = _student_submission_focus(user_prompt or "")
        focus_instructions = {
            "document_scope": (
                "The student raised a specific document. Respond to its recorded title, description, presentation, and "
                "limits. Do not pivot to delivered quantity or materiality unless the student raised that issue."
            ),
            "causation": (
                "The student raised causation. Answer whether the record links the established arrival condition to the "
                "delay. Do not pivot to total delivered quantity or materiality."
            ),
            "materiality": (
                "The student asks about the contractual effect of the agreed delay. Address materiality or legal effect "
                "only; do not introduce sensor counts or total delivered quantity."
            ),
            "quality_report": (
                "The student's new point concerns a named quality report. Address its status in the case document index "
                "and preserve the independently agreed test result; do not pivot to other defense topics."
            ),
        }.get(focus)
        if focus_instructions:
            user_content_parts.append(
                "\n=== SPECIFIC RESPONSE FOCUS FOR THE LATEST SUBMISSION ===\n"
                "This focus takes priority over the general list of possible defense issues. "
                f"{focus_instructions}"
            )

        user_content_parts.append(
            "\n=== SPEECH-RECOGNITION SAFE RESPONSE ===\n"
            "The student's words may contain recognition errors. Address only a point that is clearly discernible; "
            "do not reconstruct or quote garbled wording. If the point cannot be understood, ask the student to "
            "clarify it in one short sentence. If the point concerns whether delay caused sensor damage, address only "
            "the evidentiary gap about when ingress occurred and whether the record links it to the delay. Avoid "
            "reciting the learner's chronology, quantities, or combined fact sentence. A brief, accurate reference "
            "to an agreed fact is permitted when needed to answer. Use a different supported issue if Counsel has "
            "already made the same point, unless new evidence makes a specific response necessary. Do not claim the "
            "damage happened before or after delivery. Keep the answer to at most two concise sentences. Do not repeat "
            "the student's dates, quantities, or combined arrival-condition facts. The agreement required 5,000 sensors, "
            "while 1,200 affected sensors are a subset. The record does not establish the total quantity delivered; do not "
            "assert a short delivery or say only 1,200 sensors were delivered. Answer one legal "
            "issue directly in fresh wording."
        )

    if presented_evidence_summaries and case_slug == "contract_breach_demo":
        presented_summary = "\n".join(
            f"- {summary}" for summary in presented_evidence_summaries if summary.strip()
        )
        if presented_summary:
            user_content_parts.append(
                "\n=== PRESENTED DOCUMENTS RELEVANT TO THIS EXCHANGE ===\n"
                "The following items were presented, but the record does not say a judge admitted them. "
                "If the latest student submission relies on one, respond to the document's stated summary "
                "and explain its limited relevance. Do not imply admission or invent contents beyond this summary. "
                "A new document may justify revisiting the same legal issue, but answer its specific scope in fresh words.\n"
                f"{presented_summary}"
            )

    if case_slug == "contract_breach_demo" and stage_index == 4:
        user_content_parts.append(
            "\n=== STAGE 4 CLOSING: DEFENSE FACT BOUNDARIES ===\n"
            "Maintain a distinct Defendant closing submission. Treat these as settled facts and do not "
            "deny, recast, or call them disputed: the agreement required humidity-sealed containers; "
            "delivery occurred eighteen days after the deadline; 1,200 sensors had moisture ingress on "
            "arrival and failed quality assurance testing; notice followed within forty-eight hours. "
            "You may argue that the record does not establish when the ingress occurred, that the delay "
            "caused it, or the amount of loss. Do not turn those causation or quantum questions into a "
            "Do not state that ingress occurred during transit or that the delay impacted or changed the "
            "sensor condition; the record establishes the condition by arrival but not when it began or what caused it. "
            "Argue only that the record does not establish the causal link. "
            "denial that ingress or failed testing occurred. If you rely on weather, attribute it to "
            "Marcus Vance's testimony and do not present it as an established cause or as automatically "
            "excusing performance. Do not claim the contract lacked the humidity-sealed requirement. "
            "Do not assert that environmental logs or records are absent; the dossier is silent on whether "
            "such records exist. Do not infer the carrier's knowledge or compliant cargo conditions from "
            "Marcus's handover account; omit that topic. Do not claim that the carrier failed to maintain "
            "environmental protections; the record does not establish that. Make the causal uncertainty "
            "your own defense point instead of reusing the learner's phrasing about distinguishing testimony "
            "from causation or limiting an award. Keep the closing to no more than four sentences. Factual "
            "overlap needed to acknowledge settled facts is permitted, but do not reproduce "
            "or closely paraphrase any learner sentence."
        )

    system_prompt = build_opposing_counsel_system_prompt(
        jurisdiction=jurisdiction,
        defendant_party=defendant_party,
        defendant_counsel=defendant_counsel,
    )
    if case_slug == "contract_breach_demo":
        system_prompt += (
            "\n\nCASE-SPECIFIC FACTUAL OVERRIDE (TAKES PRIORITY OVER GENERAL ADVOCACY): "
            "The agreed facts establish delivery on June 2, eighteen days after the May 15 deadline, "
            "and notice of the damaged goods within forty-eight hours. Never say or imply delivery was "
            "on time, within any agreed, reasonable, contractual, or other timeframe, or not late; "
            "never say that the contract lacked a delivery deadline or dispute those dates or facts. "
            "No force-majeure clause text is provided; do not assert that a clause exists or discuss an "
            "absent clause as if it were evidence. A witness account of severe weather is in the record, "
            "but it does not establish that weather caused the delay, moisture ingress, or damage. The "
            "weather account does not by itself excuse late delivery or negate breach; make that legal "
            "submission only if a supporting contract term is supplied, and otherwise address the weight "
            "of the testimony. The "
            "contract required humidity-sealed containers, but the record does not establish whether this "
            "requirement was met or breached; acknowledge the requirement as agreed and address only what "
            "the record proves about compliance. Do not deny that the agreement required humidity-sealed "
            "containers. Do not invent when a formal claim was "
            "made or that moisture ingress occurred during transit. Address only supported issues such as "
            "the weight of the weather testimony, causation, or proven loss. Do not repeat or paraphrase "
            "any learner submission. The statement that cargo was handed over without immediate objection "
            "is only a Defendant witness assertion by Marcus Vance; it is not a fact shown by the delivery "
            "record or Bill of Lading. Never call it a Claimant witness assertion. "
            "Do not deny that the Defendant witness gave this handover account or say the Claimant "
            "has no evidence of it. It remains a witness assertion, not an agreed fact or documentary "
            "finding; do not infer from the asserted handover that the carrier knew nothing of damage or "
            "that container conditions were compliant. The agreed facts establish moisture ingress and "
            "failed quality testing upon arrival; challenge only cause, contractual effect, or proven loss, "
            "not whether that damage existed. The Bill of Lading and Delivery Confirmation and other bundle "
            "documents are unpresented until the session records their presentation. No separate moisture-"
            "damage report is in the dossier. Weather is Marcus Vance's testimony about the delay; attribute "
            "it to him and do not state it as an established cause. The agreed facts include the humidity-sealed "
            "container requirement; do not say the contract lacked that requirement. Do not concede as an "
            "established conclusion that the Defendant committed a material breach; frame that issue as a "
            "question for the Court or emphasize the Claimant's burden of proof. Do not assert that the carrier "
            "failed to maintain environmental protections: whether the requirement was complied with or breached "
            "is not established. Advance the defense through supported arguments about causation, contractual "
            "effect, or proven loss while acknowledging all agreed facts. Before a witness testifies, do not present "
            "Marcus Vance's weather account as testimony in court or say weather caused or excused the delay. Do not "
            "claim that the Defendant complied with the container requirement. Do not repeat the latest learner "
            "sentence or recite its combination of agreed facts; answer its legal point independently. Do not claim "
            "that the agreement lacked a delivery deadline or that delivery complied with that deadline."
        )

    if case_slug == "contract_breach_demo" and stage_index in (0, 1):
        system_prompt += (
            "\n\nEARLY-STAGE RESPONSE PRIORITY: The record establishes delivery eighteen days after the agreed deadline "
            "and moisture ingress with failed quality testing on arrival. It does not establish when the ingress occurred "
            "or that lateness caused it. Never claim the damage occurred before or after delivery. Answer only the "
            "student's discernible point in no more than two sentences; if speech recognition makes it unclear, ask for "
            "clarification instead of guessing."
        )
        if _student_submission_focus(user_prompt or ""):
            system_prompt += (
                " The latest student submission determines the point to answer. Do not substitute a different "
                "defense issue simply because it is generally available in the case."
            )

    focus = _student_submission_focus(user_prompt or "")
    final_focus_guidance = {
        "document_scope": (
            "Answer only the latest named document point. Name the Bill of Lading or Delivery Confirmation if the student named it, "
            "and state only what its recorded description supports; do not pivot to quantity or a different defense theory."
        ),
        "causation": (
            "Answer only whether the record connects the agreed arrival damage to the agreed delivery delay. Preserve the damage and failed-test facts; "
            "do not claim when the ingress happened or introduce quantity/materiality."
        ),
        "materiality": (
            "Answer only the contractual significance of the agreed late delivery. Acknowledge that lateness is established, address whether it alone resolves materiality, "
            "and do not introduce sensor counts, delivered quantity, or another defense issue."
        ),
        "quality_report": (
            "Answer only the named quality-report point. The report is absent from the case document index; do not invent its contents, "
            "and preserve the separate agreed failed-testing fact."
        ),
    }.get(focus)
    if final_focus_guidance:
        user_content_parts.append(
            "\n=== FINAL TURN-SPECIFIC RESPONSE REQUIREMENT ===\n"
            "This requirement controls over earlier examples and general defense-topic lists. Give one concise, relevant Defendant Counsel answer. "
            "If a prior Counsel response covered this issue, use fresh wording but still answer the student's latest point. "
            + final_focus_guidance
        )

    return [
        LLMMessage(role="system", content=system_prompt),
        LLMMessage(role="user", content="\n\n".join(user_content_parts)),
    ]


def build_early_stage_opposing_counsel_prompt(
    *,
    case_title: str,
    stage_index: int,
    jurisdiction: str | None,
    defendant_party: str,
    defendant_counsel: str,
    agreed_facts: list[str],
    legal_issues: list[str],
    document_entries: list[str],
    prior_counsel_topics: str,
    latest_submission: str,
    rag_context_str: str | None = None,
    document_grounding_contract: str | None = None,
) -> list[LLMMessage]:
    """Build a compact, fact-complete early-stage prompt for the Level 1 case.

    The general prompt repeats the full transcript and several overlapping
    stage restrictions. Small local models can then echo a saved submission or
    fall back to a previously generated issue. This focused variant keeps the
    same role/system schema while supplying the authoritative record and latest
    saved utterance once.
    """
    stage_name = "Preliminary Submissions" if stage_index == 0 else "Claimant Opening Submissions"
    focus = _student_submission_focus(latest_submission)
    relevant_fact_markers = {
        "materiality": ("agreement", "contract", "deadline", "deliver", "delay"),
        "document_scope": ("deliver", "arrival", "damage", "moisture", "quality"),
        "causation": ("deliver", "delay", "arrival", "moisture", "quality", "damage"),
        "quality_report": ("arrival", "moisture", "quality", "sensor"),
    }.get(focus)
    relevant_facts = [
        fact for fact in agreed_facts
        if not relevant_fact_markers
        or any(marker in fact.casefold() for marker in relevant_fact_markers)
    ]
    facts = "\n".join(f"- {fact}" for fact in relevant_facts) or "- No agreed facts supplied."
    relevant_issue_markers = {
        "materiality": ("material", "delivery delay"),
        "causation": ("environmental", "damage"),
    }.get(focus)
    relevant_issues = [
        issue for issue in legal_issues
        if relevant_issue_markers
        and any(marker in issue.casefold() for marker in relevant_issue_markers)
    ]
    issues = "\n".join(f"- {issue}" for issue in relevant_issues) or "- The latest student submission identifies the issue to address."
    documents = "\n".join(f"- {entry}" for entry in document_entries) or "- No case documents supplied."
    educational_context = (
        f"\n\nEDUCATIONAL REFERENCE CONTEXT (not case facts or binding law):\n{rag_context_str}"
        if rag_context_str
        else ""
    )
    focus_rule = {
        "document_scope": (
            "Answer the latest argument about the resolved document using its recorded title and description. State what the description supports and its relevant limit; "
            "do not pivot to quantity, materiality, or unrelated contract terms. If the student claims a document proves when the damage occurred, distinguish the condition "
            "recorded at receipt from the unrecorded timing of ingress. UNPRESENTED means the item has not been tendered and its contents are not evidence; PRESENTED "
            "means presentation only and does not establish admission."
        ),
        "causation": (
            "Address whether the record links the agreed arrival damage to the delay. Preserve the agreed damage and testing result; "
            "arrival describes when the condition was found, not when ingress occurred. Do not claim when ingress occurred or pivot to quantity/materiality."
        ),
        "materiality": (
            "Address the contractual significance of the agreed delay using only the contract requirements stated in agreed facts. "
            "Acknowledge that delivery was late; never say the deadline was met or not breached. The full agreement and any remedies clauses are not supplied; "
            "do not imply that a specific remedy or penalty clause exists or claim what the full contract says about materiality. "
            "Do not cite the unpresented agreement as evidence, claim a grace period, "
            "declare liability resolved, or introduce sensor counts/total delivered quantity."
        ),
        "quality_report": (
            "The named Quality Inspection Report is not in the document index. Do not invent it or its contents; preserve the separate "
            "agreed failed-testing fact and ask that the report be identified and tendered before its contents are considered."
        ),
    }.get(focus, "Address only the student's discernible point; if unclear, ask for a brief clarification instead of guessing.")
    latest = (latest_submission or "").casefold()
    factual_check = (
        "The student's factual statements are advocacy, not agreed facts. Correct any conflict using the agreed record: "
        "the deadline was May 15 and delivery was June 2, eighteen days late. The agreed fact says logistical delays occurred; "
        "it does not say why they occurred or that they were unforeseen. Do not characterize them as unforeseen, unavoidable, "
        "weather-related, or excusing performance. The full agreement, remedies clauses, and any contractual definition of materiality "
        "are not supplied. Do not imply that a specific remedy or penalty clause exists, or claim that the contract contains or lacks any particular materiality term; rely only "
        "on the agreed terms provided and leave their legal effect for the Court. "
    )
    if re.search(r"\b(?:80|eighty)\s+days?\b", latest):
        factual_check += (
            "The latest submission says eighty days; gently correct that discrepancy to the agreed eighteen-day delay before "
            "addressing the legal significance. Do not repeat the inaccurate number. "
        )
    system_prompt = (
        f"You are {defendant_counsel}, Defendant Counsel representing {defendant_party} in an educational courtroom. "
        "You are an advocate, not the Judge. Speak professionally, briefly, and only for the Defendant. "
        "Challenge unsupported arguments firmly while remaining respectful. "
        "The agreed facts supplied in the user message are settled and must not be denied or changed. "
        "You may acknowledge established facts while disputing only their legal effect, causation, liability, or proven loss. "
        f"{factual_check}"
        "Do not state that the Court has decided a disputed issue, invent contract clauses, facts, evidence, testimony, or legal citations, "
        "or treat a presented document as admitted. An unpresented document is not courtroom evidence. No national legal jurisdiction "
        f"has been selected ({jurisdiction or 'jurisdiction neutral'}). Answer only the latest submission's specific point. "
        f"Current focus rule: {focus_rule} "
        "Output only a valid JSON object with exactly these keys: spoken_text (string), advocate_strategy (string or null), "
        "objection_raised (string or null), next_recommended_speaker (string or null). Do not include markdown or analysis."
    )
    user_content = (
        f"Case: {case_title}\n"
        f"Your role: Defendant Counsel for {defendant_party}; this is a live educational courtroom exchange.\n"
        f"Current stage: {stage_index} — {stage_name}.\n\n"
        "AUTHORITATIVE AGREED FACTS (do not deny or alter):\n"
        f"{facts}\n\n"
        "LEGAL ISSUES IN THE CASE FILE (not findings):\n"
        f"{issues}\n\n"
        "CASE DOCUMENT INDEX AND STATUS (presentation does not equal admission):\n"
        f"{documents}\n\n"
        "SHARED DOCUMENT-GROUNDING CONTRACT:\n"
        f"{document_grounding_contract or 'Use only the exact dossier descriptions and status above.'}\n\n"
        f"Earlier Defendant Counsel topics already addressed (avoid repeating unless the latest point requires it): {prior_counsel_topics or 'None.'}\n\n"
        f"{educational_context}\n\n"
        "LATEST SAVED STUDENT SUBMISSION — answer this point, not an earlier one:\n"
        f"{latest_submission}\n\n"
        "RESPONSE REQUIREMENTS:\n"
        f"{focus_rule}\n"
        "Speak as opposing Defendant Counsel in one or two concise sentences. Acknowledge established facts when needed while disputing only "
        "their supported legal effect, causation, liability, or damages. Do not copy the student or prior Counsel. Do not invent contract terms, "
        "testimony, exhibits, or evidence. Do not add a different defense issue just to fill the response. Return only the required JSON object."
    )
    return [LLMMessage(role="system", content=system_prompt), LLMMessage(role="user", content=user_content)]


def build_party_specific_opposing_prompt(
    *,
    context_str: str,
    latest_submission: str,
    opposing_party: str,
    opposing_counsel: str,
    opposing_role: str,
    student_role: str,
    stage_index: int,
    rag_context_str: str | None = None,
) -> list[LLMMessage]:
    """Build a neutral side-aware prompt for hearings where the student represents the Defendant."""
    stage_guidance = {
        0: "Respond briefly to preliminary appearances or procedural points.",
        1: "Answer the student's opening position with the opposing party's supported position.",
        2: "Respect direct examination and the assigned witness's knowledge limits.",
        3: "Address cross-examination only as permitted by the current record and procedure.",
        4: "Make a concise closing response based on established facts and courtroom evidence.",
    }.get(stage_index, "Respond only as permitted at the current procedural stage.")
    system = (
        f"You are {opposing_counsel}, advocate for {opposing_party} ({opposing_role}) in a fictional educational business-law hearing. "
        f"The student represents the {student_role} party. You represent the other party. Never switch these roles. "
        "Address the student's latest saved submission directly in professional, concise courtroom language. "
        "Do not quote or closely paraphrase that submission. Do not introduce a document, quantity, contract term, "
        "factual point, or legal issue the student did not raise. "
        "Use the case context as the factual record: distinguish agreed facts, party arguments, witness testimony, and presented exhibits. "
        "Do not invent facts, evidence, contract terms, private client conversations, legal authorities, or procedural events. "
        "A presented exhibit is not necessarily admitted; rely on its status shown in context. Challenge unsupported factual claims, "
        "acknowledge established facts, and advance only a supported position for your represented party. "
        "Do not decide the case, deliver a judicial ruling, coach the student, or speak for either client. "
        f"Stage instruction: {stage_guidance} Return only JSON with keys spoken_text, advocate_strategy, objection_raised, "
        "and next_recommended_speaker."
    )
    user = (
        f"CURRENT CASE AND HEARING CONTEXT:\n{context_str}\n\n"
        + (f"EDUCATIONAL REFERENCE (not a case fact):\n{rag_context_str}\n\n" if rag_context_str else "")
        + f"LATEST SAVED STUDENT SUBMISSION:\n{latest_submission}\n\n"
        "Respond to this submission specifically. If the record cannot support a factual response, state that limitation. "
        "Keep Stage 0 or 1 to one or two sentences. Do not repeat earlier counsel points unless new evidence makes a response necessary."
    )
    return [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user)]


def unprovided_contract_term_violations(
    spoken_text: str,
    known_case_records: list[str],
) -> list[str]:
    """Reject assertions about contract terms when the supplied record omits the contract text."""
    text = " ".join((spoken_text or "").casefold().split())
    records = " ".join(known_case_records).casefold()
    if not text:
        return []
    asserts_specific_term = bool(
        re.search(
            r"\b(?:force\s+majeure\s+clause|condition\s+precedent|contractual\s+notice\s+"
            r"(?:procedure|period|requirement)|notice\s+period\s+under\s+(?:the\s+)?contract)\b",
            text,
        )
    )
    asserts_absent_term = bool(
        re.search(
            r"\b(?:contract|agreement)\b[^.!?]{0,100}\b(?:does\s+not|doesn't|has\s+no|contains\s+no|"
            r"includes\s+no)\b[^.!?]{0,90}\b(?:notice|clause|term|condition|grace\s+period|penalt(?:y|ies))\b",
            text,
        )
        or re.search(
            r"\b(?:contract|agreement)\b[^.!?]{0,90}\bonly\s+(?:sets|specifies|provides|contains|includes)\b",
            text,
        )
    )
    denies_known_deadline = bool(
        re.search(
            r"\b(?:contract|agreement)\b[^.!?]{0,100}\b(?:does\s+not|doesn't|fails\s+to)\s+specify\b"
            r"[^.!?]{0,80}\b(?:delivery\s+)?(?:date|deadline|time)\b",
            text,
        )
    ) and bool(re.search(r"\b(?:delivery|deliver)\b[^.!?]{0,60}\b(?:deadline|by\s+[a-z]+\s+\d{1,2})\b", records))
    specific_term_is_supported = (
        "force majeure clause" in records
        or "condition precedent" in records
        or bool(re.search(r"contractual notice (?:procedure|period|requirement)", records))
        or bool(re.search(r"notice period under (?:the )?contract", records))
    )
    absence_is_supported = bool(
        re.search(
            r"\b(?:contract|agreement)\b[^.!?]{0,100}\b(?:does\s+not|doesn't|has\s+no|contains\s+no|includes\s+no)\b"
            r"[^.!?]{0,90}\b(?:notice|clause|term|condition|grace\s+period|penalt(?:y|ies))\b",
            records,
        )
        or re.search(
            r"\b(?:contract|agreement)\b[^.!?]{0,90}\bonly\s+(?:sets|specifies|provides|contains|includes)\b",
            records,
        )
    )
    if denies_known_deadline:
        return ["denies the established delivery deadline"]
    if (asserts_specific_term and not specific_term_is_supported) or (asserts_absent_term and not absence_is_supported):
        return ["asserts a contract term or absence that the supplied case records do not establish"]
    return []


def parse_opposing_counsel_llm_response(raw_text: str, current_stage: int) -> dict:
    """
    Safely parses the Opposing Counsel LLM response, supporting both JSON and plain-text fallback.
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
                spoken = data.get("spoken_text")
                return {
                    "spoken_text": str(spoken).strip() if isinstance(spoken, str) else "",
                    "stage_index": current_stage,
                    "advocate_strategy": data.get("advocate_strategy"),
                    "objection_raised": data.get("objection_raised"),
                    "next_recommended_speaker": data.get("next_recommended_speaker"),
                }
        except (json.JSONDecodeError, ValueError):
            pass

    # Some local models serialize the requested fields as labelled plain text
    # instead of JSON. Keep only the spoken field so metadata never appears as
    # dialogue in the transcript or TTS queue.
    labelled_spoken = re.search(
        r"^\s*(?:\*\*)?spoken[_ ]text(?:\*\*)?\s*:\s*(.*?)"
        r"(?=^\s*(?:\*\*)?(?:advocate[_ ]strategy|objection_raised|next_recommended_speaker)"
        r"(?:\*\*)?\s*:|\Z)",
        cleaned,
        re.IGNORECASE | re.MULTILINE | re.DOTALL,
    )
    if labelled_spoken:
        cleaned = labelled_spoken.group(1).strip()
    cleaned = cleaned.strip().strip("*").strip()

    # Fallback for ordinary plain-text response (e.g. from MockLLMClient persona defaults)
    return {
        "spoken_text": cleaned,
        "stage_index": current_stage,
        "advocate_strategy": "challenge_claimant_submissions",
        "objection_raised": None,
        "next_recommended_speaker": "learner" if current_stage != 5 else "judge",
    }
