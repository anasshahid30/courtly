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
    provider = (cfg.LLM_PROVIDER or "mock").strip().lower()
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
        if not cfg.LLM_API_KEY or not cfg.LLM_API_KEY.strip():
            raise LLMConfigurationError(
                f"LLM_PROVIDER is set to '{provider}', but LLM_API_KEY is not configured. "
                "Set LLM_API_KEY in environment or use LLM_PROVIDER=mock."
            )
        return HTTPXLLMClient(
            api_key=cfg.LLM_API_KEY,
            base_url=cfg.LLM_BASE_URL,
            model=model,
            default_temperature=cfg.LLM_TEMPERATURE,
            default_max_tokens=cfg.LLM_MAX_TOKENS,
            default_timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
        )

    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{provider}'. Supported providers are: 'mock', 'openai', 'ollama'."
    )
