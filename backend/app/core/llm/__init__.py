"""
Courtly LLM Package.
Exports LLM client abstractions, schemas, exceptions, and the provider factory.
"""

from app.core.llm.base import LLMClient, LLMMessage, LLMResponse, LLMUsage
from app.core.llm.exceptions import (
    LLMAPIError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMTimeoutError,
)
from app.core.llm.factory import describe_evaluator, get_llm_client
from app.core.llm.httpx_client import HTTPXLLMClient
from app.core.llm.mock_client import MockLLMClient

__all__ = [
    "HTTPXLLMClient",
    "describe_evaluator",
    "LLMAPIError",
    "LLMAuthenticationError",
    "LLMClient",
    "LLMConfigurationError",
    "LLMError",
    "LLMMessage",
    "LLMResponse",
    "LLMTimeoutError",
    "LLMUsage",
    "MockLLMClient",
    "get_llm_client",
]
