"""
Courtly RAG Configuration.

All RAG settings are read from the application environment. The system degrades
gracefully when RAG_ENABLED is false or when no embedding provider key is set.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parents[3]


class RAGSettings(BaseSettings):
    """RAG-specific configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Feature flag ──────────────────────────────────────────────────────
    # Set RAG_ENABLED=false to run Courtly without any RAG functionality.
    # The application starts and all existing courtroom features work normally.
    COURTLY_ENV: str = "development"
    RAG_ENABLED: bool = True
    # Explicit opt-in required to run mock hash embeddings when COURTLY_ENV=production
    RAG_ALLOW_MOCK_IN_PRODUCTION: bool = False

    # ── Embedding provider ────────────────────────────────────────────────
    # Supported values: "local_onnx" | "openai" | "mock"
    # "mock" uses a deterministic hash-based embedding (testing/offline only).
    # Real local semantic embeddings are the default. Mock hashing must be an
    # explicit test/offline choice and is never selected as a silent fallback.
    EMBEDDING_PROVIDER: str = "local_onnx"

    # OpenAI-compatible embedding model name
    EMBEDDING_MODEL: str = "text-embedding-3-small"

    # API key for the embedding provider (OpenAI or compatible endpoint).
    # Leave blank when EMBEDDING_PROVIDER=mock.
    EMBEDDING_API_KEY: str | None = None

    # Base URL for the embedding API endpoint.
    EMBEDDING_BASE_URL: str = "https://api.openai.com/v1"

    # Expected vector dimension — validated against stored index to detect
    # incompatible model switches. text-embedding-3-small produces 1536 dims.
    EMBEDDING_DIMENSION: int = 1536
    LOCAL_EMBEDDING_MODEL_PATH: str = str(_BACKEND_ROOT / "models" / "multilingual-e5-small")

    # ── Vector store ──────────────────────────────────────────────────────
    # SQLite database file for the vector store.
    # Defaults to a sibling file next to courtly.db.
    VECTOR_STORE_PATH: str = str(_BACKEND_ROOT / "courtly_rag.db")

    # ── Retrieval parameters ──────────────────────────────────────────────
    # Number of top passages to return per query.
    RAG_TOP_K: int = 5

    # Minimum combined cosine/lexical score for a result to be included.
    # Calibrated against the synthetic teaching corpus to reject unrelated
    # queries while preserving the tested contract-law paraphrases.
    RAG_SCORE_THRESHOLD: float = 0.70

    # Hybrid retrieval combines vector cosine similarity with lexical keyword matching
    # so exact legal terms and offline mock mode retrieve relevant passages accurately.
    RAG_HYBRID_ENABLED: bool = True

    # Maximum seconds to wait for retrieval before failing open in courtroom turns.
    # First local E5 session construction has measured 2.3–4.5s on this host.
    # Keep room for cold-start variance while retaining a bounded fail-open.
    RAG_RETRIEVAL_TIMEOUT_SECONDS: float = 10.0

    # ── Chunking parameters ───────────────────────────────────────────────
    # Approximate character target per chunk (not a hard limit).
    RAG_CHUNK_SIZE: int = 800

    # Overlap in characters between consecutive chunks from the same document.
    RAG_CHUNK_OVERLAP: int = 100

    @field_validator("EMBEDDING_PROVIDER", mode="before")
    @classmethod
    def normalise_provider(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("LOCAL_EMBEDDING_MODEL_PATH", "VECTOR_STORE_PATH", mode="after")
    @classmethod
    def resolve_backend_relative_path(cls, value: str) -> str:
        """Resolve relative RAG paths from backend root, independent of process CWD."""
        path = Path(value).expanduser()
        return str(path if path.is_absolute() else (_BACKEND_ROOT / path).resolve())

    @property
    def is_production(self) -> bool:
        return self.COURTLY_ENV.strip().lower() == "production"

    @property
    def is_mock_provider(self) -> bool:
        return self.EMBEDDING_PROVIDER in ("mock", "test", "offline")

    @property
    def is_local_provider(self) -> bool:
        return self.EMBEDDING_PROVIDER in ("local", "local_onnx", "onnx")

    @property
    def effective_embedding_model(self) -> str:
        if self.is_mock_provider:
            return "mock-hash-embedding-v1"
        if self.is_local_provider:
            return "intfloat/multilingual-e5-small"
        return self.EMBEDDING_MODEL

    @property
    def effective_embedding_dimension(self) -> int:
        if self.is_mock_provider or self.is_local_provider:
            return 384
        return self.EMBEDDING_DIMENSION

    @property
    def effective_embedding_provider(self) -> str:
        if self.is_mock_provider:
            return "mock"
        if self.is_local_provider:
            return "local_onnx"
        return self.EMBEDDING_PROVIDER

    @property
    def rag_mode(self) -> str:
        """
        Explicit operational mode:
        - 'disabled': RAG_ENABLED=false
        - 'mock': offline deterministic hash embeddings (not genuine semantic search)
        - 'real': local ONNX or external OpenAI-compatible semantic embeddings
        - 'unavailable': enabled but misconfigured or blocked in production
        """
        if not self.RAG_ENABLED:
            return "disabled"
        if self.unavailable_reason is not None:
            return "unavailable"
        if self.is_mock_provider:
            return "mock"
        if self.is_local_provider:
            return "local"
        return "real"

    @property
    def is_configured(self) -> bool:
        """True when RAG is enabled and embedding can actually run."""
        if not self.RAG_ENABLED:
            return False
        return self.unavailable_reason is None

    @property
    def unavailable_reason(self) -> str | None:
        """Human-readable reason why RAG is unavailable, or None if available."""
        if not self.RAG_ENABLED:
            return "RAG is disabled (RAG_ENABLED=false)."
        if self.is_mock_provider:
            if self.is_production and not self.RAG_ALLOW_MOCK_IN_PRODUCTION:
                return (
                    "Production deployment cannot use mock hash embeddings by default. "
                    "Configure EMBEDDING_PROVIDER=openai with EMBEDDING_API_KEY, set "
                    "RAG_ENABLED=false, or explicitly set RAG_ALLOW_MOCK_IN_PRODUCTION=true."
                )
            return None
        if self.is_local_provider:
            model_path = Path(self.LOCAL_EMBEDDING_MODEL_PATH).expanduser()
            if not (model_path / "onnx" / "model.onnx").is_file() or not (
                model_path / "tokenizer.json"
            ).is_file():
                return (
                    "Local embedding model files are missing at "
                    f"'{model_path}'. Run backend/scripts/download_local_embedding_model.py."
                )
            try:
                import importlib.util

                missing = [
                    name
                    for name in ("onnxruntime", "numpy", "tokenizers")
                    if importlib.util.find_spec(name) is None
                ]
            except (ImportError, ValueError):
                missing = ["onnxruntime", "numpy", "tokenizers"]
            if missing:
                return "Local embedding dependencies missing: " + ", ".join(missing)
            return None
        if self.EMBEDDING_PROVIDER not in (
            "openai", "openai_compatible", "openai-compatible",
            "local", "local_onnx", "onnx",
        ):
            return (
                f"Unknown EMBEDDING_PROVIDER='{self.EMBEDDING_PROVIDER}'. "
                "Supported values: 'mock', 'openai'."
            )
        if self.is_local_provider:
            return None
        if not (self.EMBEDDING_API_KEY and self.EMBEDDING_API_KEY.strip()):
            return (
                f"RAG embedding provider '{self.EMBEDDING_PROVIDER}' requires EMBEDDING_API_KEY "
                "but none is configured. Set RAG_ENABLED=false to suppress this, or "
                "set EMBEDDING_PROVIDER=mock for offline operation."
            )
        return None


@lru_cache
def get_rag_settings() -> RAGSettings:
    return RAGSettings()


rag_settings = get_rag_settings()
