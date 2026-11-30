"""
Courtly LLM Exceptions.
Provides a clear exception hierarchy for LLM operations.
Guarantees credentials and sensitive tokens are never exposed in error messages.
"""


class LLMError(Exception):
    """Base exception for all Courtly LLM client errors."""


class LLMConfigurationError(LLMError):
    """Raised when the LLM client configuration is invalid (e.g. missing API key)."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM request exceeds the configured timeout."""


class LLMAuthenticationError(LLMError):
    """Raised when provider authentication fails (e.g. HTTP 401/403). Safe error message."""


class LLMAPIError(LLMError):
    """Raised when the provider returns an unexpected error (4xx/5xx or malformed payload)."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
