"""
Courtly HTTPX-based LLM Client.
Connects to OpenAI-compatible chat completion endpoints using httpx.
Supports custom base URLs (e.g. OpenAI, Google Gemini OpenAI-compat, local vLLM/Ollama).
Handles authentication, timeouts, transient retries, and safe error masking.
"""

import asyncio
import logging
import time
from typing import Any

import httpx

from app.core.llm.base import LLMClient, LLMMessage, LLMResponse, LLMUsage
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMTimeoutError,
)
from app.core.prompt_safety import escape_control_tokens

TRANSIENT_STATUS_CODES = {500, 502, 503, 504}

# Per-call latency is logged here (not inside the courtroom services) so every
# model-backed component is measured at one genuine choke point. The label lets
# the profiler attribute a call to Judge, Opposing Counsel, Witness, Client, or
# the Evaluator without changing any behaviour.
latency_log = logging.getLogger("courtly.llm.latency")


class HTTPXLLMClient(LLMClient):
    """
    Asynchronous LLM client communicating with an OpenAI-compatible REST API.
    Uses httpx for connection pooling, streaming, and configurable timeouts.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        default_temperature: float = 0.2,
        default_max_tokens: int = 1000,
        default_timeout_seconds: float = 30.0,
        max_retries: int = 2,
        http_client: httpx.AsyncClient | None = None,
        agent_label: str = "llm",
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMConfigurationError("API key must be provided to initialize HTTPXLLMClient.")

        self._api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.default_temperature = default_temperature
        self.default_max_tokens = default_max_tokens
        self.default_timeout_seconds = default_timeout_seconds
        self.max_retries = max_retries
        self._custom_client = http_client
        self.agent_label = agent_label

    def _get_headers(self) -> dict[str, str]:
        """Returns request headers. Never log or leak this dictionary."""
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    async def _send_request(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, Any],
        timeout: float,
    ) -> dict[str, Any]:
        """Executes the HTTP POST with limited transient error retries."""
        url = f"{self.base_url}/chat/completions"
        headers = self._get_headers()
        attempts = 0
        max_attempts = 1 + max(0, self.max_retries)

        while True:
            attempts += 1
            try:
                response = await client.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=timeout,
                )
            except httpx.TimeoutException as exc:
                raise LLMTimeoutError(
                    f"LLM provider request timed out after {timeout} seconds."
                ) from exc
            except (httpx.ConnectError, httpx.NetworkError) as exc:
                if attempts < max_attempts:
                    await asyncio.sleep(0.2 * attempts)
                    continue
                raise LLMAPIError(
                    "LLM provider network connection failed."
                ) from exc

            # Handle status codes
            if response.status_code in (401, 403):
                raise LLMAuthenticationError(
                    "LLM provider authentication failed. Check configured API key."
                )

            if response.status_code in TRANSIENT_STATUS_CODES:
                if attempts < max_attempts:
                    await asyncio.sleep(0.3 * attempts)
                    continue
                raise LLMAPIError(
                    f"LLM provider transient service error (HTTP {response.status_code}).",
                    status_code=response.status_code,
                )

            if response.status_code >= 400:
                safe_detail = self._extract_error_detail(response)
                raise LLMAPIError(
                    f"LLM provider request error (HTTP {response.status_code}): {safe_detail}",
                    status_code=response.status_code,
                )

            try:
                return response.json()
            except Exception as exc:
                raise LLMAPIError("LLM provider returned non-JSON payload.") from exc

    def _extract_error_detail(self, response: httpx.Response) -> str:
        """Safely extracts error message without leaking sensitive request information."""
        try:
            data = response.json()
            if isinstance(data, dict):
                error_obj = data.get("error")
                if isinstance(error_obj, dict) and "message" in error_obj:
                    msg = str(error_obj["message"])
                    # Filter out possible accidental token reflections
                    if self._api_key in msg:
                        msg = msg.replace(self._api_key, "[REDACTED]")
                    return msg
                if "detail" in data:
                    return str(data["detail"])
        except (ValueError, KeyError, TypeError):
            return "Request was rejected by LLM provider."
        return "Request was rejected by LLM provider."

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResponse:
        return await self._complete(
            messages, temperature, max_tokens, timeout_seconds, response_format=None
        )

    async def complete_json(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Request JSON, optionally constrained by a provider-supported JSON Schema."""
        response_format: dict[str, Any]
        if response_schema is None:
            response_format = {"type": "json_object"}
        else:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "courtly_evaluation",
                    "strict": True,
                    "schema": response_schema,
                },
            }
        return await self._complete(
            messages,
            temperature,
            max_tokens,
            timeout_seconds,
            response_format=response_format,
        )

    async def _complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None,
        max_tokens: int | None,
        timeout_seconds: float | None,
        response_format: dict[str, Any] | None,
    ) -> LLMResponse:
        if not messages:
            raise LLMAPIError("Cannot complete empty messages list.")

        timeout = timeout_seconds if timeout_seconds is not None else self.default_timeout_seconds
        temp = temperature if temperature is not None else self.default_temperature
        tokens = max_tokens if max_tokens is not None else self.default_max_tokens

        payload = {
            "model": self.model,
            # Local model servers tokenise literals such as "<|im_start|>" as real role boundaries.
            "messages": [{"role": m.role, "content": escape_control_tokens(m.content)} for m in messages],
            "temperature": temp,
            "max_tokens": tokens,
        }
        if response_format is not None:
            payload["response_format"] = response_format

        started = time.perf_counter()
        try:
            if self._custom_client is not None:
                raw_data = await self._send_request(self._custom_client, payload, timeout)
            else:
                async with httpx.AsyncClient() as client:
                    raw_data = await self._send_request(client, payload, timeout)
        except Exception as exc:  # noqa: BLE001 - log latency then re-raise unchanged
            latency_log.info(
                "llm_call agent=%s model=%s outcome=error error=%s elapsed_s=%.2f",
                self.agent_label,
                self.model,
                type(exc).__name__,
                time.perf_counter() - started,
            )
            raise
        elapsed = time.perf_counter() - started
        _usage = raw_data.get("usage") if isinstance(raw_data, dict) else None
        latency_log.info(
            "llm_call agent=%s model=%s outcome=ok prompt_tokens=%s completion_tokens=%s elapsed_s=%.2f",
            self.agent_label,
            self.model,
            (_usage or {}).get("prompt_tokens", "?"),
            (_usage or {}).get("completion_tokens", "?"),
            elapsed,
        )

        # Parse OpenAI-compatible response
        choices = raw_data.get("choices")
        if not choices or not isinstance(choices, list):
            raise LLMAPIError("LLM provider response missing valid 'choices' list.")

        first_choice = choices[0]
        if not isinstance(first_choice, dict) or "message" not in first_choice:
            raise LLMAPIError("LLM provider response choice missing 'message' object.")

        msg_obj = first_choice["message"]
        content = msg_obj.get("content")
        if content is None:
            content = ""

        # Extract usage if present
        usage_obj = None
        raw_usage = raw_data.get("usage")
        if isinstance(raw_usage, dict):
            usage_obj = LLMUsage(
                prompt_tokens=int(raw_usage.get("prompt_tokens", 0)),
                completion_tokens=int(raw_usage.get("completion_tokens", 0)),
                total_tokens=int(raw_usage.get("total_tokens", 0)),
            )

        return LLMResponse(
            text=str(content).strip(),
            model=raw_data.get("model", self.model),
            role=msg_obj.get("role", "assistant"),
            usage=usage_obj,
            is_mock=False,
            raw_response=raw_data,
        )
