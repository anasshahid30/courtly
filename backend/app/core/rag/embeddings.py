"""
Courtly RAG — Embedding Provider Abstraction.

Providers:
  MockEmbeddingProvider    — Deterministic hash-based vectors for testing.
                             Never produces random vectors; same text always
                             yields the same embedding across process restarts.
  OpenAIEmbeddingProvider  — Calls the OpenAI embeddings endpoint via httpx
                             (the same client already used by the LLM layer).

Factory function get_embedding_provider() selects the correct implementation
based on RAG settings.

IMPORTANT: Mock embeddings are only for testing. They preserve relative similarity
between semantically identical inputs but do NOT support meaningful semantic search.
"""

from __future__ import annotations

import hashlib
import json
import math
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.rag.config import RAGSettings, get_rag_settings


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""


class EmbeddingConfigError(EmbeddingError):
    """Raised when the embedding provider is misconfigured."""


class EmbeddingProvider(ABC):
    """Abstract embedding provider."""

    @property
    @abstractmethod
    def model_name(self) -> str: ...

    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """
        Embeds a batch of texts.

        Returns:
            List of float vectors, one per input text.

        Raises:
            EmbeddingError: On provider failure or bad response.
            EmbeddingConfigError: On missing/invalid configuration.
        """


# ── Mock Provider ─────────────────────────────────────────────────────────────

class MockEmbeddingProvider(EmbeddingProvider):
    """
    Deterministic hash-based embedding provider for testing and offline development.

    Produces 384-dimensional unit vectors derived deterministically from the SHA-256
    hash of the input text. The same text always produces the same vector.

    Properties:
    - Identical texts have cosine similarity 1.0.
    - Different texts have similarity < 1.0 (hash randomises direction).
    - Semantically similar texts are NOT necessarily close in this space.
    - Never produces random vectors — safe for idempotency testing.

    DO NOT use in production. This is for test isolation only.
    """

    _DIMENSION = 384  # Different from production to catch model-switch bugs early

    @property
    def model_name(self) -> str:
        return "mock-hash-embedding-v1"

    @property
    def dimension(self) -> int:
        return self._DIMENSION

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._text_to_vector(t) for t in texts]

    @staticmethod
    def _text_to_vector(text: str) -> list[float]:
        """Deterministic unit vector from SHA-256 hash bytes."""
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        # Expand to required dimension by cycling hash bytes
        raw: list[float] = []
        dim = MockEmbeddingProvider._DIMENSION
        while len(raw) < dim:
            # Re-hash with iteration counter for additional entropy
            extra = hashlib.sha256(digest + len(raw).to_bytes(4, "big")).digest()
            for byte in extra:
                raw.append(float(byte) - 127.5)
        raw = raw[:dim]
        # Normalise to unit vector
        norm = math.sqrt(sum(x * x for x in raw))
        if norm == 0:
            return [0.0] * dim
        return [x / norm for x in raw]


# ── OpenAI Provider ───────────────────────────────────────────────────────────

class OpenAIEmbeddingProvider(EmbeddingProvider):
    """
    Embeds text using the OpenAI embeddings API (or any OpenAI-compatible endpoint).
    Uses httpx — the same client the LLM layer uses. No new dependencies.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        base_url: str = "https://api.openai.com/v1",
        dimension: int = 1536,
        timeout_seconds: float = 30.0,
    ) -> None:
        if not api_key or not api_key.strip():
            raise EmbeddingConfigError(
                "OpenAIEmbeddingProvider requires a non-empty EMBEDDING_API_KEY."
            )
        self._api_key = api_key.strip()
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._dimension = dimension
        self._timeout = timeout_seconds

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        payload: dict[str, Any] = {
            "input": texts,
            "model": self._model,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self._base_url}/embeddings",
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )
        except httpx.TimeoutException as exc:
            raise EmbeddingError(
                f"Embedding request timed out after {self._timeout}s."
            ) from exc
        except (httpx.ConnectError, httpx.NetworkError) as exc:
            raise EmbeddingError(
                "Cannot connect to embedding provider endpoint."
            ) from exc

        if resp.status_code in (401, 403):
            raise EmbeddingConfigError(
                "Embedding provider authentication failed. Check EMBEDDING_API_KEY."
            )
        if resp.status_code >= 400:
            raise EmbeddingError(
                f"Embedding provider returned HTTP {resp.status_code}."
            )

        try:
            data = resp.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise EmbeddingError("Embedding provider returned non-JSON response.") from exc

        if "data" not in data or not isinstance(data["data"], list):
            raise EmbeddingError("Unexpected embedding API response structure.")

        try:
            vectors = [item["embedding"] for item in data["data"]]
        except (KeyError, TypeError) as exc:
            raise EmbeddingError("Embedding API response missing 'embedding' field.") from exc

        # Validate dimensions
        for vec in vectors:
            if len(vec) != self._dimension:
                raise EmbeddingError(
                    f"Embedding dimension mismatch: expected {self._dimension}, "
                    f"got {len(vec)}. The configured EMBEDDING_MODEL may have changed."
                )

        return vectors


# ── Factory ───────────────────────────────────────────────────────────────────

def get_embedding_provider(settings: RAGSettings | None = None) -> EmbeddingProvider:
    """
    Returns the configured EmbeddingProvider.

    Raises:
        EmbeddingConfigError: If the provider is configured as 'openai' but no
                              EMBEDDING_API_KEY is set.
    """
    cfg = settings or get_rag_settings()
    provider = cfg.EMBEDDING_PROVIDER

    if provider in ("mock", "test", "offline"):
        return MockEmbeddingProvider()

    if provider in ("openai", "openai_compatible", "openai-compatible"):
        if not cfg.EMBEDDING_API_KEY or not cfg.EMBEDDING_API_KEY.strip():
            raise EmbeddingConfigError(
                f"EMBEDDING_PROVIDER='{provider}' requires EMBEDDING_API_KEY. "
                "Set EMBEDDING_PROVIDER=mock for offline use."
            )
        return OpenAIEmbeddingProvider(
            api_key=cfg.EMBEDDING_API_KEY,
            model=cfg.EMBEDDING_MODEL,
            base_url=cfg.EMBEDDING_BASE_URL,
            dimension=cfg.EMBEDDING_DIMENSION,
        )

    raise EmbeddingConfigError(
        f"Unknown EMBEDDING_PROVIDER='{provider}'. "
        "Supported values: 'mock', 'openai'."
    )
