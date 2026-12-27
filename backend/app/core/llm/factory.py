"""
Courtly LLM Client Factory.
Selects and initializes the appropriate LLMClient implementation based on application settings.
Supports offline mock mode without credentials, and validates required configuration for real providers.
"""

from app.core.config import Settings, get_settings
from app.core.llm.base import LLMClient
from app.core.llm.exceptions import LLMConfigurationError
from app.core.llm.httpx_client import HTTPXLLMClient
from app.core.llm.mock_client import MockLLMClient


def get_llm_client(
    settings: Settings | None = None,
    *,
    agent: str | None = None,
) -> LLMClient:
    """
    Factory function returning the configured LLM client.

    If LLM_PROVIDER is 'mock', returns MockLLMClient.
    If LLM_PROVIDER is 'openai', 'openai_compatible', or 'ollama', validates that LLM_API_KEY
    is present and returns an HTTPXLLMClient.
    Raises LLMConfigurationError if configuration is missing or provider is unsupported.
    """
    cfg = settings or get_settings()
    agent_models = {
        "judge": cfg.LLM_JUDGE_MODEL,
        "opposing_counsel": cfg.LLM_OPPOSING_COUNSEL_MODEL,
        "witness": cfg.LLM_WITNESS_MODEL,
        "evaluator": cfg.LLM_EVALUATOR_MODEL,
    }
    if agent is not None and agent not in agent_models:
        raise LLMConfigurationError(
            f"Unsupported LLM agent '{agent}'. Supported agents are: "
            "'judge', 'opposing_counsel', 'witness', and 'evaluator'."
        )

    # Resolve provider/endpoint/key. Only the evaluator may be redirected to a
    # separate inference endpoint; when its overrides are unset it falls back to
    # the shared values, leaving every other agent's behaviour unchanged.
    provider = (cfg.LLM_PROVIDER or "mock").strip()
    base_url = cfg.LLM_BASE_URL
    api_key = cfg.LLM_API_KEY
    if agent == "evaluator":
        eval_provider_set = bool((cfg.LLM_EVALUATOR_PROVIDER or "").strip())
        eval_base_set = bool((cfg.LLM_EVALUATOR_BASE_URL or "").strip())
        eval_key_set = bool((cfg.LLM_EVALUATOR_API_KEY or "").strip())
        resolved_provider = (cfg.LLM_EVALUATOR_PROVIDER.strip() if eval_provider_set else provider).lower()
        # Security: a separate evaluator endpoint or provider must carry its own
        # credential. Never fall back to the shared LLM_API_KEY across an endpoint
        # boundary, or a real provider secret could be sent to a different server.
        if (eval_base_set or eval_provider_set) and resolved_provider not in ("mock", "test", "offline") and not eval_key_set:
            raise LLMConfigurationError(
                "A separate evaluator endpoint or provider is configured "
                "(LLM_EVALUATOR_BASE_URL/LLM_EVALUATOR_PROVIDER) but LLM_EVALUATOR_API_KEY is not set. "
                "Refusing to send the shared LLM_API_KEY to a different endpoint; "
                "configure an evaluator-specific credential."
            )
        if eval_provider_set:
            provider = cfg.LLM_EVALUATOR_PROVIDER.strip()
        if eval_base_set:
            base_url = cfg.LLM_EVALUATOR_BASE_URL.strip()
        if eval_key_set:
            api_key = cfg.LLM_EVALUATOR_API_KEY
    provider = provider.lower()

    model = (agent_models.get(agent) if agent else None) or cfg.LLM_MODEL
    model = model.strip()
    if not model:
        raise LLMConfigurationError("Configured LLM model identifier cannot be blank.")

    if provider in ("mock", "test", "offline"):
        if cfg.COURTLY_ENV.strip().lower() == "production":
            raise LLMConfigurationError(
                "Mock LLM providers are unavailable when COURTLY_ENV is 'production'. "
                "Configure a supported hosted provider or disable production startup."
            )
        return MockLLMClient(model=model)

    if provider in ("openai", "openai_compatible", "openai-compatible", "ollama"):
        if not api_key or not api_key.strip():
            raise LLMConfigurationError(
                f"LLM_PROVIDER is set to '{provider}', but LLM_API_KEY is not configured. "
                "Set LLM_API_KEY in environment or use LLM_PROVIDER=mock."
            )
        return HTTPXLLMClient(
            api_key=api_key,
            base_url=base_url,
            model=model,
            default_temperature=cfg.LLM_TEMPERATURE,
            default_max_tokens=cfg.LLM_MAX_TOKENS,
            default_timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
            agent_label=agent or "default",
        )

    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{provider}'. Supported providers are: 'mock', 'openai', 'ollama'."
    )


def describe_evaluator(settings: Settings | None = None) -> dict[str, object]:
    """Report the evaluator's resolved model provenance without exposing secrets.

    Returns the provider, model identifier, inference endpoint and whether the
    evaluator is running on a dedicated endpoint separate from the shared agents.
    Intended for startup logging, health output and evaluation provenance; it
    never returns the API key value, only whether one is present.
    """
    cfg = settings or get_settings()
    uses_separate_endpoint = bool(
        (cfg.LLM_EVALUATOR_PROVIDER or "").strip()
        or (cfg.LLM_EVALUATOR_BASE_URL or "").strip()
        or (cfg.LLM_EVALUATOR_API_KEY or "").strip()
    )
    provider = (cfg.LLM_EVALUATOR_PROVIDER or cfg.LLM_PROVIDER or "mock").strip().lower()
    base_url = (cfg.LLM_EVALUATOR_BASE_URL or "").strip() or cfg.LLM_BASE_URL
    model = (cfg.LLM_EVALUATOR_MODEL or cfg.LLM_MODEL).strip()
    api_key = (cfg.LLM_EVALUATOR_API_KEY or "").strip() or (cfg.LLM_API_KEY or "")
    return {
        "provider": provider,
        "model": model,
        "base_url": base_url if provider not in ("mock", "test", "offline") else None,
        "uses_separate_endpoint": uses_separate_endpoint,
        "evaluator_mode": cfg.EVALUATOR_MODE,
        "api_key_configured": bool(api_key.strip()),
    }
