"""
Courtly Deterministic Mock LLM Client.
Provides predictable responses for testing and offline development.
Supports participant persona simulation (Judge, Opposing Counsel, Witness)
and customizable errors/overrides for testing edge cases.
"""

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

        # Persona-based default mock responses
        if any(k in combined_text for k in ("judge", "justice", "bench", "presiding")):
            text = "The Court notes Counsel's submission. Proceed with your advocacy."
        elif any(k in combined_text for k in ("opposing counsel", "defendant counsel", "eleanor davies", "objection")):
            text = "Counsel for the Defendant disputes that characterisation under the terms of the Master Freight Agreement."
        elif any(k in combined_text for k in ("witness", "elena rostova", "marcus vance", "testimony")):
            text = "To the best of my knowledge, the containers were delivered with signs of moisture ingress as recorded in the intake log."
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
