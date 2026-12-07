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

import asyncio
import hashlib
import json
import math
import os
from abc import ABC, abstractmethod
from pathlib import Path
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
    def provider_name(self) -> str:
        return "custom"

    @property
    @abstractmethod
    def model_name(self) -> str: ...

    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @property
    def model_identity(self) -> str:
        return f"{self.provider_name}:{self.model_name}:{self.dimension}"

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts, returning one vector per input."""

    async def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return await self.embed(texts)

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return await self.embed(texts)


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
    def provider_name(self) -> str:
        return "mock"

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
        transport: httpx.AsyncBaseTransport | None = None,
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
        self._transport = transport

    @property
    def provider_name(self) -> str:
        return "openai"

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
            async with httpx.AsyncClient(transport=self._transport) as client:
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
        except (httpx.ConnectError, httpx.NetworkError, httpx.HTTPError) as exc:
            raise EmbeddingError(
                "Cannot connect to embedding provider endpoint."
            ) from exc

        if resp.status_code in (401, 403):
            raise EmbeddingConfigError(
                "Embedding provider authentication failed. Check EMBEDDING_API_KEY."
            )
        if resp.status_code == 429:
            retry_after = resp.headers.get("retry-after")
            suffix = f" Retry after {retry_after}s." if retry_after else ""
            raise EmbeddingError(
                f"Embedding provider rate limit exceeded (HTTP 429).{suffix}"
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
            ordered_items = sorted(
                enumerate(data["data"]),
                key=lambda pair: int(pair[1].get("index", pair[0])),
            )
            vectors = [item["embedding"] for _, item in ordered_items]
        except (KeyError, TypeError, ValueError) as exc:
            raise EmbeddingError("Embedding API response missing valid 'embedding' field.") from exc

        if len(vectors) != len(texts):
            raise EmbeddingError(
                f"Embedding count mismatch: sent {len(texts)} inputs, received {len(vectors)} vectors."
            )

        # Validate dimensions and numeric values
        for vec in vectors:
            if not isinstance(vec, list) or len(vec) != self._dimension:
                actual_len = len(vec) if isinstance(vec, list) else "non-list"
                raise EmbeddingError(
                    f"Embedding dimension mismatch: expected {self._dimension}, "
                    f"got {actual_len}. The configured EMBEDDING_MODEL may have changed."
                )
            if not all(isinstance(v, (int, float)) for v in vec):
                raise EmbeddingError("Embedding vector contains non-numeric values.")

        return [[float(v) for v in vec] for vec in vectors]


class LocalONNXEmbeddingProvider(EmbeddingProvider):
    """CPU ONNX Runtime implementation of multilingual-e5-small."""

    _DIMENSION = 384
    _MAX_TOKENS = 512

    def __init__(self, model_path: str | Path) -> None:
        self._model_path = Path(model_path).expanduser().resolve()
        model_file = self._model_path / "onnx" / "model.onnx"
        tokenizer_file = self._model_path / "tokenizer.json"
        if not model_file.is_file() or not tokenizer_file.is_file():
            raise EmbeddingConfigError(
                "Local multilingual-e5-small files are missing. Download the pinned model "
                "with `python scripts/download_local_embedding_model.py`."
            )
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise EmbeddingConfigError(
                "Local ONNX embeddings require onnxruntime, numpy, and tokenizers. "
                "Install backend requirements first."
            ) from exc

        self._np = np
        self._tokenizer = Tokenizer.from_file(str(tokenizer_file))
        pad_id = self._tokenizer.token_to_id("<pad>")
        if pad_id is None:
            raise EmbeddingConfigError("The local embedding tokenizer has no <pad> token.")
        self._tokenizer.enable_truncation(max_length=self._MAX_TOKENS)
        self._tokenizer.enable_padding(pad_id=pad_id, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(model_file), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input_names = {item.name for item in self._session.get_inputs()}
        self._output_name = self._session.get_outputs()[0].name
        self._model = "intfloat/multilingual-e5-small"

    @property
    def provider_name(self) -> str:
        return "local_onnx"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._DIMENSION

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await self.embed_documents(texts)

    async def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return await self._encode(texts, prefix="query: ")

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return await self._encode(texts, prefix="passage: ")

    async def _encode(self, texts: list[str], *, prefix: str) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._encode_sync, texts, prefix)

    def _encode_sync(self, texts: list[str], prefix: str) -> list[list[float]]:
        encoded = self._tokenizer.encode_batch([prefix + text for text in texts])
        inputs = {
            "input_ids": self._np.asarray([item.ids for item in encoded], dtype=self._np.int64),
            "attention_mask": self._np.asarray(
                [item.attention_mask for item in encoded], dtype=self._np.int64
            ),
        }
        if "token_type_ids" in self._input_names:
            inputs["token_type_ids"] = self._np.asarray(
                [item.type_ids for item in encoded], dtype=self._np.int64
            )
        hidden = self._session.run([self._output_name], inputs)[0]
        mask = inputs["attention_mask"].astype(self._np.float32)[..., None]
        pooled = (hidden * mask).sum(axis=1) / self._np.maximum(mask.sum(axis=1), 1.0)
        norms = self._np.linalg.norm(pooled, axis=1, keepdims=True)
        normalized = pooled / self._np.maximum(norms, 1e-12)
        return normalized.astype(self._np.float32).tolist()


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
        if cfg.is_production and not cfg.RAG_ALLOW_MOCK_IN_PRODUCTION:
            raise EmbeddingConfigError(
                "Mock embedding provider is disallowed in production unless "
                "RAG_ALLOW_MOCK_IN_PRODUCTION=true is explicitly set."
            )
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

    if provider in ("local", "local_onnx", "onnx"):
        return LocalONNXEmbeddingProvider(cfg.LOCAL_EMBEDDING_MODEL_PATH)

    raise EmbeddingConfigError(
        f"Unknown EMBEDDING_PROVIDER='{provider}'. "
        "Supported values: 'mock', 'openai'."
    )
