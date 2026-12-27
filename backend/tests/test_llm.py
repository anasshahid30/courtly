"""
Tests for Courtly LLM Client Abstraction (Task 5B).
Covers Settings defaults, MockLLMClient, HTTPXLLMClient, factory selection,
error handling, timeout handling, and transient retry behavior.
Runs completely offline without real API keys or network access.
"""

import asyncio

import httpx
import pytest

from app.core.config import Settings
from app.core.llm import (
    HTTPXLLMClient,
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMMessage,
    LLMTimeoutError,
    MockLLMClient,
    describe_evaluator,
    get_llm_client,
)


@pytest.fixture(autouse=True)
def _isolate_from_dotenv(monkeypatch):
    """These are hermetic Settings/factory unit tests (see module docstring):
    build Settings from explicit kwargs and declared defaults only, never from
    the developer's backend/.env. Without this, the live evaluator wiring
    (LLM_EVALUATOR_* in .env) would leak into constructions that assert the
    behaviour of an unset evaluator endpoint. Scoped to this module so other
    suites that legitimately read .env are unaffected."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)


# ---------------------------------------------------------------------------
# 1. Settings Defaults
# ---------------------------------------------------------------------------


def test_settings_llm_defaults():
    """Settings class must provide sensible offline defaults without requiring an API key."""
    settings = Settings(_env_file=None)
    assert settings.LLM_PROVIDER == "mock"
    assert settings.LLM_API_KEY is None
    assert settings.LLM_BASE_URL == "https://api.openai.com/v1"
    assert settings.LLM_MODEL == "gpt-4o-mini"
    assert settings.LLM_JUDGE_MODEL is None
    assert settings.LLM_OPPOSING_COUNSEL_MODEL is None
    assert settings.LLM_WITNESS_MODEL is None
    assert settings.LLM_EVALUATOR_MODEL is None
    assert settings.LLM_TEMPERATURE == 0.2
    assert settings.LLM_MAX_TOKENS == 1000
    assert settings.LLM_TIMEOUT_SECONDS == 30.0


# ---------------------------------------------------------------------------
# 2. MockLLMClient Responses & Overrides
# ---------------------------------------------------------------------------


def test_mock_client_default_response():
    """MockLLMClient generates deterministic offline responses with is_mock=True."""
    client = MockLLMClient(model="mock-v1")
    messages = [LLMMessage(role="user", content="General courtroom observation.")]

    response = asyncio.run(client.complete(messages))

    assert response.is_mock is True
    assert response.model == "mock-v1"
    assert "Mock trial dialogue" in response.text
    assert len(client.call_history) == 1
    assert client.call_history[0][0].content == "General courtroom observation."


def test_mock_client_preset_response_and_error():
    """Mock client supports preset response and preset error overrides for tests."""
    client = MockLLMClient()

    # Preset response override
    client.set_response("Custom bench submission response.")
    res = asyncio.run(client.complete([LLMMessage(role="user", content="Ping")]))
    assert res.text == "Custom bench submission response."

    # Preset error override
    client.set_error(LLMTimeoutError("Simulated timeout error"))
    with pytest.raises(LLMTimeoutError) as exc_info:
        asyncio.run(client.complete([LLMMessage(role="user", content="Ping")]))
    assert "Simulated timeout error" in str(exc_info.value)

    # Clear overrides
    client.clear_overrides()
    res_after = asyncio.run(client.complete([LLMMessage(role="user", content="Ping")]))
    assert "Mock trial dialogue" in res_after.text


# ---------------------------------------------------------------------------
# 3. MockLLMClient Role Handling
# ---------------------------------------------------------------------------


def test_mock_client_persona_role_handling():
    """Mock client adjusts default dialogue depending on participant role context."""
    client = MockLLMClient()

    # Judge context
    judge_res = asyncio.run(
        client.complete([
            LLMMessage(role="system", content="You are the Presiding Judge in the Commercial Court."),
            LLMMessage(role="user", content="Claimant is ready to deliver opening submissions."),
        ])
    )
    assert "The Court notes" in judge_res.text or "Proceed" in judge_res.text

    # Opposing counsel context
    counsel_res = asyncio.run(
        client.complete([
            LLMMessage(role="system", content="You are Opposing Counsel Eleanor Davies representing Solis Logistics."),
            LLMMessage(role="user", content="The delay caused catastrophic spoilage."),
        ])
    )
    assert "Defendant disputes" in counsel_res.text or "Master Freight Agreement" in counsel_res.text

    # Witness context
    witness_res = asyncio.run(
        client.complete([
            LLMMessage(role="system", content="You are witness Elena Rostova giving direct testimony."),
            LLMMessage(role="user", content="Did you inspect the sensor cargo?"),
        ])
    )
    assert "containers" in witness_res.text or "intake log" in witness_res.text

    # Custom role response override
    client.set_role_response("custom_expert", "The optical sensors showed 85% humidity condensation.")
    custom_res = asyncio.run(
        client.complete([LLMMessage(role="user", content="Calling custom_expert to the stand.")])
    )
    assert "85% humidity condensation" in custom_res.text


# ---------------------------------------------------------------------------
# 4. Provider Factory Selection
# ---------------------------------------------------------------------------


def test_factory_returns_mock_client_by_default():
    """Factory selects MockLLMClient when LLM_PROVIDER is 'mock' or default."""
    settings = Settings(LLM_PROVIDER="mock")
    client = get_llm_client(settings)
    assert isinstance(client, MockLLMClient)


def test_factory_rejects_mock_llm_in_production():
    """Production must never silently fall back to the mock language model."""
    settings = Settings(
        COURTLY_ENV="production",
        CORS_ORIGINS="https://courtly.example.edu",
        JWT_SECRET="test-production-secret-that-is-not-the-default",
        LLM_PROVIDER="mock",
    )
    with pytest.raises(LLMConfigurationError, match="unavailable when COURTLY_ENV is 'production'"):
        get_llm_client(settings)


def test_factory_returns_httpx_client_for_openai():
    """Factory selects HTTPXLLMClient when LLM_PROVIDER is 'openai' and key is provided."""
    settings = Settings(
        LLM_PROVIDER="openai",
        LLM_API_KEY="test-valid-key",
        LLM_MODEL="gpt-4o",
    )
    client = get_llm_client(settings)
    assert isinstance(client, HTTPXLLMClient)
    assert client.model == "gpt-4o"


def test_factory_selects_ollama_httpx_configuration():
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama",
        LLM_BASE_URL="http://localhost:11434/v1",
        LLM_MODEL="qwen2.5:3b",
        LLM_TIMEOUT_SECONDS=120.0,
    )
    client = get_llm_client(settings)
    assert isinstance(client, HTTPXLLMClient)
    assert client.base_url == "http://localhost:11434/v1"
    assert client.model == "qwen2.5:3b"
    assert client.default_timeout_seconds == 120.0


def test_factory_selects_models_independently_per_agent_and_keeps_base_default():
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_BASE_URL="http://127.0.0.1:11434/v1",
        LLM_MODEL="qwen2.5:3b",
        LLM_JUDGE_MODEL="courtly-qwen2.5-3b-v2-adapter",
        LLM_EVALUATOR_MODEL="qwen2.5:7b",
    )

    assert get_llm_client(settings).model == "qwen2.5:3b"
    assert get_llm_client(settings, agent="judge").model == "courtly-qwen2.5-3b-v2-adapter"
    assert get_llm_client(settings, agent="opposing_counsel").model == "qwen2.5:3b"
    assert get_llm_client(settings, agent="witness").model == "qwen2.5:3b"
    assert get_llm_client(settings, agent="evaluator").model == "qwen2.5:7b"


def test_evaluator_model_defaults_to_existing_model_when_unset():
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_MODEL="qwen2.5:3b",
        LLM_EVALUATOR_MODEL=None,
    )

    assert get_llm_client(settings, agent="evaluator").model == "qwen2.5:3b"


def test_evaluator_endpoint_defaults_to_shared_endpoint_when_unset():
    """With no evaluator overrides the evaluator shares the common endpoint/key."""
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_BASE_URL="http://127.0.0.1:11434/v1",
        LLM_MODEL="qwen2.5:3b",
    )
    shared = get_llm_client(settings)
    evaluator = get_llm_client(settings, agent="evaluator")
    assert isinstance(evaluator, HTTPXLLMClient)
    assert evaluator.base_url == shared.base_url == "http://127.0.0.1:11434/v1"


def test_evaluator_uses_separate_endpoint_when_configured_and_leaves_other_agents():
    """A configured evaluator endpoint redirects only the evaluator, not other agents."""
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_BASE_URL="http://127.0.0.1:11434/v1",
        LLM_MODEL="qwen2.5:3b",
        LLM_EVALUATOR_PROVIDER="openai_compatible",
        LLM_EVALUATOR_BASE_URL="https://evaluator.example/v1",
        LLM_EVALUATOR_API_KEY="eval-endpoint-key",
        LLM_EVALUATOR_MODEL="courtly-qwen2.5-7b-evaluator",
    )

    evaluator = get_llm_client(settings, agent="evaluator")
    assert isinstance(evaluator, HTTPXLLMClient)
    assert evaluator.base_url == "https://evaluator.example/v1"
    assert evaluator.model == "courtly-qwen2.5-7b-evaluator"
    assert evaluator._api_key == "eval-endpoint-key"

    # Judge, opposing counsel, witness and the shared default stay on Ollama.
    for agent in (None, "judge", "opposing_counsel", "witness"):
        client = get_llm_client(settings, agent=agent)
        assert isinstance(client, HTTPXLLMClient)
        assert client.base_url == "http://127.0.0.1:11434/v1"
        assert client._api_key == "ollama-local"


def test_evaluator_separate_endpoint_without_key_is_rejected():
    """Security: a separate evaluator endpoint must not inherit the shared LLM_API_KEY."""
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_BASE_URL="http://127.0.0.1:11434/v1",
        LLM_MODEL="qwen2.5:3b",
        LLM_EVALUATOR_BASE_URL="https://evaluator.example/v1",
    )
    with pytest.raises(LLMConfigurationError, match="LLM_EVALUATOR_API_KEY is not set"):
        get_llm_client(settings, agent="evaluator")
    # Other agents are unaffected and continue to use the shared endpoint/key.
    assert get_llm_client(settings, agent="judge").base_url == "http://127.0.0.1:11434/v1"


def test_evaluator_separate_provider_without_key_is_rejected():
    """A separate real evaluator provider also requires its own credential."""
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_MODEL="qwen2.5:3b",
        LLM_EVALUATOR_PROVIDER="openai",
    )
    with pytest.raises(LLMConfigurationError, match="LLM_EVALUATOR_API_KEY is not set"):
        get_llm_client(settings, agent="evaluator")


def test_evaluator_partial_override_with_key_falls_back_provider_and_model():
    """With an evaluator key present, unset provider/model fall back to shared values."""
    settings = Settings(
        LLM_PROVIDER="ollama",
        LLM_API_KEY="ollama-local",
        LLM_BASE_URL="http://127.0.0.1:11434/v1",
        LLM_MODEL="qwen2.5:3b",
        LLM_EVALUATOR_BASE_URL="https://evaluator.example/v1",
        LLM_EVALUATOR_API_KEY="eval-endpoint-key",
    )
    evaluator = get_llm_client(settings, agent="evaluator")
    assert evaluator.base_url == "https://evaluator.example/v1"
    assert evaluator._api_key == "eval-endpoint-key"  # never the shared key
    assert evaluator.model == "qwen2.5:3b"  # model falls back to shared


def test_describe_evaluator_reports_provenance_without_secret():
    """Provenance descriptor exposes the resolved model/endpoint but never the key value."""
    shared = describe_evaluator(
        Settings(
            LLM_PROVIDER="ollama",
            LLM_API_KEY="ollama-local",
            LLM_BASE_URL="http://127.0.0.1:11434/v1",
            LLM_MODEL="qwen2.5:3b",
        )
    )
    assert shared["model"] == "qwen2.5:3b"
    assert shared["uses_separate_endpoint"] is False
    assert shared["api_key_configured"] is True
    assert "ollama-local" not in str(shared)

    separate = describe_evaluator(
        Settings(
            LLM_PROVIDER="ollama",
            LLM_API_KEY="ollama-local",
            LLM_BASE_URL="http://127.0.0.1:11434/v1",
            LLM_MODEL="qwen2.5:3b",
            LLM_EVALUATOR_BASE_URL="https://evaluator.example/v1",
            LLM_EVALUATOR_MODEL="courtly-qwen2.5-7b-evaluator",
        )
    )
    assert separate["uses_separate_endpoint"] is True
    assert separate["base_url"] == "https://evaluator.example/v1"
    assert separate["model"] == "courtly-qwen2.5-7b-evaluator"


def test_factory_rejects_unknown_agent_name():
    settings = Settings(LLM_PROVIDER="ollama", LLM_API_KEY="ollama-local")
    with pytest.raises(LLMConfigurationError, match="Unsupported LLM agent"):
        get_llm_client(settings, agent="judge_and_jury")


def test_factory_rejects_missing_ollama_without_mock_fallback():
    settings = Settings(LLM_PROVIDER="ollama", LLM_API_KEY=None)
    with pytest.raises(LLMConfigurationError, match="LLM_API_KEY is not configured"):
        get_llm_client(settings)


def test_factory_unsupported_provider_raises_error():
    """Factory raises LLMConfigurationError if an unknown provider name is supplied."""
    settings = Settings(LLM_PROVIDER="unknown_ai_vendor")
    with pytest.raises(LLMConfigurationError) as exc_info:
        get_llm_client(settings)
    assert "Unsupported LLM_PROVIDER" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 5. Missing API Key Behavior
# ---------------------------------------------------------------------------


def test_factory_missing_api_key_raises_error():
    """Factory raises LLMConfigurationError if a real provider is chosen without an API key."""
    # Omitted API key
    settings_no_key = Settings(LLM_PROVIDER="openai", LLM_API_KEY=None)
    with pytest.raises(LLMConfigurationError) as exc_info:
        get_llm_client(settings_no_key)
    assert "LLM_API_KEY is not configured" in str(exc_info.value)

    # Empty whitespace API key
    settings_blank_key = Settings(LLM_PROVIDER="openai", LLM_API_KEY="   ")
    with pytest.raises(LLMConfigurationError) as exc_info2:
        get_llm_client(settings_blank_key)
    assert "LLM_API_KEY is not configured" in str(exc_info2.value)


def test_httpx_client_init_rejects_empty_api_key():
    """Direct instantiation of HTTPXLLMClient rejects empty or whitespace-only key."""
    with pytest.raises(LLMConfigurationError):
        HTTPXLLMClient(api_key="")


# ---------------------------------------------------------------------------
# 6. Successful HTTP Response Parsing
# ---------------------------------------------------------------------------


def test_httpx_client_successful_response():
    """HTTPXLLMClient correctly parses OpenAI-compatible response and usage data."""
    mock_response_payload = {
        "id": "chatcmpl-test-123",
        "object": "chat.completion",
        "created": 1700000000,
        "model": "gpt-4o-mini-2024-07-18",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "May it please the court, the delay was beyond carrier control.",
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 42,
            "completion_tokens": 14,
            "total_tokens": 56,
        },
    }

    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer mock-secret-key"
        return httpx.Response(200, json=mock_response_payload)

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)

    client = HTTPXLLMClient(
        api_key="mock-secret-key",
        http_client=http_client,
    )

    response = asyncio.run(
        client.complete([
            LLMMessage(role="system", content="Act as Opposing Counsel."),
            LLMMessage(role="user", content="Please explain the transit delay."),
        ])
    )

    assert response.is_mock is False
    assert response.text == "May it please the court, the delay was beyond carrier control."
    assert response.model == "gpt-4o-mini-2024-07-18"
    assert response.usage is not None
    assert response.usage.prompt_tokens == 42
    assert response.usage.completion_tokens == 14
    assert response.usage.total_tokens == 56


def test_ollama_compatible_request_and_response():
    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "http://localhost:11434/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer ollama"
        body = httpx.Response(200, content=request.content).json()
        assert body["model"] == "qwen2.5:3b"
        assert body["messages"] == [{"role": "user", "content": "Return valid JSON."}]
        return httpx.Response(200, json={
            "model": "qwen2.5:3b",
            "choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}],
        })

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(mock_handler))
    client = HTTPXLLMClient(
        api_key="ollama",
        base_url="http://localhost:11434/v1",
        model="qwen2.5:3b",
        http_client=http_client,
    )
    response = asyncio.run(client.complete([LLMMessage(role="user", content="Return valid JSON.")]))
    assert response.text == '{"ok": true}'
    assert response.model == "qwen2.5:3b"


def test_httpx_json_completion_requests_provider_json_mode():
    def mock_handler(request: httpx.Request) -> httpx.Response:
        body = httpx.Response(200, content=request.content).json()
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(200, json={
            "model": "qwen2.5:3b",
            "choices": [{"message": {"role": "assistant", "content": '{"scores": []}'}}],
        })

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(mock_handler))
    client = HTTPXLLMClient(
        api_key="ollama",
        base_url="http://localhost:11434/v1",
        model="qwen2.5:3b",
        http_client=http_client,
    )
    response = asyncio.run(client.complete_json([LLMMessage(role="user", content="Return JSON.")]))
    assert response.text == '{"scores": []}'


def test_httpx_json_completion_sends_strict_json_schema_response_format():
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["score"],
        "properties": {"score": {"type": "number", "minimum": 0, "maximum": 100}},
    }

    def mock_handler(request: httpx.Request) -> httpx.Response:
        body = httpx.Response(200, content=request.content).json()
        assert body["response_format"] == {
            "type": "json_schema",
            "json_schema": {
                "name": "courtly_evaluation",
                "strict": True,
                "schema": schema,
            },
        }
        return httpx.Response(200, json={
            "model": "qwen2.5:3b",
            "choices": [{"message": {"role": "assistant", "content": '{"score": 70}'}}],
        })

    client = HTTPXLLMClient(
        api_key="ollama",
        base_url="http://localhost:11434/v1",
        model="qwen2.5:3b",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)),
    )
    response = asyncio.run(
        client.complete_json(
            [LLMMessage(role="user", content="Return the score.")],
            response_schema=schema,
        )
    )
    assert response.text == '{"score": 70}'


# ---------------------------------------------------------------------------
# 7. HTTP Error Handling & Credential Safety
# ---------------------------------------------------------------------------


def test_httpx_client_authentication_error():
    """HTTP 401 returns LLMAuthenticationError and never reflects the API key."""
    secret_key = "super-secret-sk-12345"

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": f"Invalid key: {secret_key}"}})

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key=secret_key, http_client=http_client)

    with pytest.raises(LLMAuthenticationError) as exc_info:
        asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))

    err_msg = str(exc_info.value)
    assert secret_key not in err_msg
    assert "authentication failed" in err_msg.lower()


def test_httpx_client_bad_request_error():
    """HTTP 400 returns LLMAPIError with safe detail and status_code."""
    secret_key = "sensitive-api-token"

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": f"Token limit exceeded with key {secret_key}"}})

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key=secret_key, http_client=http_client)

    with pytest.raises(LLMAPIError) as exc_info:
        asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))

    err_msg = str(exc_info.value)
    assert secret_key not in err_msg
    assert exc_info.value.status_code == 400


# ---------------------------------------------------------------------------
# 8. Malformed Provider Response
# ---------------------------------------------------------------------------


def test_httpx_client_malformed_missing_choices():
    """Response missing 'choices' raises LLMAPIError."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "test", "usage": {}})

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key="key", http_client=http_client)

    with pytest.raises(LLMAPIError) as exc_info:
        asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))

    assert "missing valid 'choices'" in str(exc_info.value)


def test_httpx_client_non_json_response():
    """Non-JSON response raises LLMAPIError."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"Bad Gateway HTML", headers={"content-type": "text/html"})

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key="key", http_client=http_client)

    with pytest.raises(LLMAPIError) as exc_info:
        asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))

    assert "non-JSON payload" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 9. Timeout Handling
# ---------------------------------------------------------------------------


def test_httpx_client_timeout_handling():
    """Timeout during provider request raises LLMTimeoutError."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Connection timed out waiting for server")

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key="key", http_client=http_client)

    with pytest.raises(LLMTimeoutError) as exc_info:
        asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))

    assert "timed out" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 10. Retry Behavior
# ---------------------------------------------------------------------------


def test_httpx_client_retries_transient_error_and_succeeds():
    """HTTPXLLMClient retries on transient 503 and succeeds on subsequent attempt."""
    attempts = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"error": "Service temporarily unavailable"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "Recovered response"}}],
                "model": "gpt-4o-mini",
            },
        )

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key="key", max_retries=2, http_client=http_client)

    response = asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))
    assert attempts == 2
    assert response.text == "Recovered response"


def test_httpx_client_no_retry_on_client_error():
    """HTTPXLLMClient does NOT retry on 4xx client errors (e.g. 401 Unauthorized)."""
    attempts = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"error": {"message": "Invalid key"}})

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key="key", max_retries=2, http_client=http_client)

    with pytest.raises(LLMAuthenticationError):
        asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))

    assert attempts == 1, "Must not retry on authentication failure"


def test_httpx_client_exhausted_retries_raises_api_error():
    """HTTPXLLMClient raises LLMAPIError after exhausting configured retries on 500."""
    attempts = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(500, json={"error": "Internal server error"})

    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = HTTPXLLMClient(api_key="key", max_retries=2, http_client=http_client)

    with pytest.raises(LLMAPIError) as exc_info:
        asyncio.run(client.complete([LLMMessage(role="user", content="Test")]))

    assert attempts == 3  # Initial + 2 retries
    assert exc_info.value.status_code == 500
