"""
Courtly Deterministic Mock LLM Client.
Provides predictable responses for testing and offline development.
Supports participant persona simulation (Judge, Opposing Counsel, Witness)
and customizable errors/overrides for testing edge cases.
"""

import json
import re

from app.core.llm.base import LLMClient, LLMMessage, LLMResponse, LLMUsage


class MockLLMClient(LLMClient):
    """
    Deterministic mock LLM client for automated testing and offline development.
    Never calls external network endpoints or leaks secrets.
    """

    def __init__(self, model: str = "mock-courtly-llm") -> None:
        self.model = model
        self.call_history: list[list[LLMMessage]] = []
        self._preset_response: str | None = None
        self._preset_error: Exception | None = None
        self._custom_role_responses: dict[str, str] = {}

    def set_response(self, text: str) -> None:
        """Sets a fixed response for subsequent complete calls."""
        self._preset_response = text

    def set_error(self, error: Exception) -> None:
        """Configures the client to raise the given error on subsequent calls."""
        self._preset_error = error

    def set_role_response(self, role_keyword: str, text: str) -> None:
        """Configures specific responses when a role keyword is detected in messages."""
        self._custom_role_responses[role_keyword.lower()] = text

    def clear_overrides(self) -> None:
        """Clears all preset responses, errors, and call history."""
        self._preset_response = None
        self._preset_error = None
        self._custom_role_responses.clear()
        self.call_history.clear()

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResponse:
        self.call_history.append(list(messages))

        if self._preset_error is not None:
            raise self._preset_error

        if self._preset_response is not None:
            return LLMResponse(
                text=self._preset_response,
                model=self.model,
                role="assistant",
                usage=LLMUsage(prompt_tokens=10, completion_tokens=15, total_tokens=25),
                is_mock=True,
                raw_response={"mock": True, "preset": True},
            )

        # Inspect messages for role indicators
        combined_text = " ".join(f"{m.role}: {m.content}" for m in messages).lower()

        # Check custom role responses first
        for keyword, reply in self._custom_role_responses.items():
            if keyword in combined_text:
                return LLMResponse(
                    text=reply,
                    model=self.model,
                    role="assistant",
                    usage=LLMUsage(prompt_tokens=12, completion_tokens=18, total_tokens=30),
                    is_mock=True,
                    raw_response={"mock": True, "matched_keyword": keyword},
                )

        # Inspect system prompt first so participant personas do not collide on transcript keywords
        system_msg = next((m.content for m in messages if m.role == "system"), "").lower()
        user_msg = next((m.content for m in messages if m.role == "user"), "").lower()

        if "you are a sworn witness" in system_msg:
            text = self._build_witness_mock_response(system_msg, user_msg)
        elif "you are opposing counsel" in system_msg:
            ref = self._extract_first_rag_reference(user_msg)
            spoken = (
                "Counsel for the Defendant disputes the Claimant's characterization. "
                "Severe regional weather affected transit and the Claimant has not established "
                "timely contractual notice or causation under the Master Freight Agreement."
            )
            if ref:
                spoken += f" (See {ref}.)"
            text = json.dumps(
                {
                    "spoken_text": spoken,
                    "advocate_strategy": "challenge_claimant_submissions",
                    "objection_raised": None,
                    "next_recommended_speaker": "judge",
                }
            )
        elif "presiding judge" in system_msg:
            text = self._build_judge_mock_response(user_msg)
        elif any(k in combined_text for k in ("opposing counsel", "defendant counsel", "eleanor davies")):
            text = "Counsel for the Defendant disputes that characterisation under the terms of the Master Freight Agreement."
        elif any(k in combined_text for k in ("witness", "elena rostova", "marcus vance", "testimony")):
            text = "To the best of my knowledge, the containers were delivered with signs of moisture ingress as recorded in the intake log."
        elif any(k in combined_text for k in ("judge", "justice", "bench", "presiding")):
            text = "The Court notes Counsel's submission. Proceed with your advocacy."
        else:
            text = "Mock trial dialogue response recorded for offline proceeding."

        return LLMResponse(
            text=text,
            model=self.model,
            role="assistant",
            usage=LLMUsage(prompt_tokens=15, completion_tokens=20, total_tokens=35),
            is_mock=True,
            raw_response={"mock": True, "type": "persona_default"},
        )

    def _build_witness_mock_response(self, system_msg: str, user_msg: str) -> str:
        """Generates a stage- and boundary-aware sworn mock witness response."""
        q_marker = "=== question posed by examining advocate ==="
        question = user_msg.split(q_marker, 1)[1] if q_marker in user_msg else user_msg

        is_elena = "elena rostova" in system_msg
        is_marcus = "marcus vance" in system_msg

        elena_out_of_bounds = ("dispatch", "fleet", "weather", "regional depot", "marcus", "other witness", "outside")
        marcus_out_of_bounds = ("procurement", "quality assurance", "humidity seal", "opening", "elena", "other witness", "outside")

        if is_elena and any(term in question for term in elena_out_of_bounds):
            return json.dumps(
                {
                    "spoken_text": "I do not know; that was outside my direct personal observation and responsibilities.",
                    "certainty_level": "uncertain",
                    "knowledge_source": "outside_knowledge",
                }
            )
        if is_marcus and any(term in question for term in marcus_out_of_bounds):
            return json.dumps(
                {
                    "spoken_text": "I do not know; I was not present for the receiving warehouse quality inspection.",
                    "certainty_level": "uncertain",
                    "knowledge_source": "outside_knowledge",
                }
            )
        if is_elena:
            return json.dumps(
                {
                    "spoken_text": (
                        "I supervised the component intake on June 2, 2025. The container seals showed visible "
                        "moisture ingress upon opening, and 1,200 optical sensors failed quality assurance testing."
                    ),
                    "certainty_level": "high",
                    "knowledge_source": "personal_observation",
                }
            )
        if is_marcus:
            return json.dumps(
                {
                    "spoken_text": (
                        "I managed carrier dispatch for shipment #SL-884. Severe regional weather conditions delayed "
                        "transit, and the cargo was handed over at the receiving bay without an immediate objection."
                    ),
                    "certainty_level": "high",
                    "knowledge_source": "personal_observation",
                }
            )
        return json.dumps(
            {
                "spoken_text": "To the best of my recollection, I can only speak to events I personally observed.",
                "certainty_level": "moderate",
                "knowledge_source": "recollection",
            }
        )

    def _extract_first_rag_reference(self, user_msg: str) -> str | None:
        """Extracts the first retrieved Reference label if RAG context was injected."""
        if "=== retrieved legal educational context" not in user_msg:
            return None
        match = re.search(r"(?i)^reference:\s*(.+)$", user_msg, re.MULTILINE)
        return match.group(1).strip() if match else None

    def _build_judge_mock_response(self, user_msg: str) -> str:
        """Generates a judicial direction, objection ruling, or Stage 5 determination."""
        ref = self._extract_first_rag_reference(user_msg)
        if "=== pending objection requiring bench ruling ===" in user_msg:
            type_match = re.search(r"objection type:\s*([a-z_]+)", user_msg)
            obj_type = type_match.group(1) if type_match else "other"
            sustained_types = {"hearsay", "leading", "speculation", "lack_of_foundation", "argumentative"}
            ruling = "sustained" if obj_type in sustained_types else "overruled"
            reasoning = (
                f"Objection on grounds of {obj_type.replace('_', ' ')} is {ruling} under the applicable "
                "simulation evidentiary rules."
            )
            spoken = (
                f"Objection {ruling}. {reasoning} Counsel will proceed accordingly."
            )
            return json.dumps(
                {
                    "spoken_text": spoken,
                    "procedural_action": f"{ruling}_objection",
                    "ruling": ruling,
                    "reasoning": reasoning,
                    "next_recommended_speaker": "learner",
                }
            )

        if "[5] judicial determination" in user_msg:
            spoken = (
                "Having considered the agreed facts, admitted exhibits, witness testimony, and counsel "
                "submissions on the record in Nova Systems v. Solis Logistics, the Court finds that the "
                "eighteen-day delivery delay and moisture damage to 1,200 optical sensors establish a "
                "breach of delivery and environmental protection obligations under the Master Freight "
                "Agreement, with timely notice given within forty-eight hours. Judgment is entered "
                "accordingly, and these proceedings are now concluded."
            )
            if ref:
                spoken += f" (Background reference: {ref}.)"
            return json.dumps(
                {
                    "spoken_text": spoken,
                    "procedural_action": "deliver_final_judgment",
                    "ruling": None,
                    "reasoning": None,
                    "next_recommended_speaker": None,
                }
            )

        if ref:
            return f"The Court notes Counsel's submission and the relevant educational framing ({ref}). Proceed with your advocacy."
        return "The Court notes Counsel's submission. Proceed with your advocacy."
