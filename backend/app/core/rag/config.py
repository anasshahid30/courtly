"""
Courtly RAG Configuration.

All RAG settings are read from the application environment. The system degrades
gracefully when RAG_ENABLED is false or when no embedding provider key is set.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    RAG_ENABLED: bool = True

    # ── Embedding provider ────────────────────────────────────────────────
    # Supported values: "openai" | "mock"
    # "mock" uses a deterministic hash-based embedding (testing/offline only).
    EMBEDDING_PROVIDER: str = "mock"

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

    # ── Vector store ──────────────────────────────────────────────────────
    # SQLite database file for the vector store.
    # Defaults to a sibling file next to courtly.db.
    VECTOR_STORE_PATH: str = "./courtly_rag.db"

    # ── Retrieval parameters ──────────────────────────────────────────────
    # Number of top passages to return per query.
    RAG_TOP_K: int = 5

    # Minimum cosine similarity score for a result to be included.
    # Range: 0.0–1.0. Set to 0.0 to disable threshold filtering.
    RAG_SCORE_THRESHOLD: float = 0.30

    # ── Chunking parameters ───────────────────────────────────────────────
    # Approximate character target per chunk (not a hard limit).
    RAG_CHUNK_SIZE: int = 800

    # Overlap in characters between consecutive chunks from the same document.
    RAG_CHUNK_OVERLAP: int = 100

    @field_validator("EMBEDDING_PROVIDER", mode="before")
    @classmethod
    def normalise_provider(cls, v: str) -> str:
        return v.strip().lower()

    @property
    def is_configured(self) -> bool:
        """True when RAG is enabled and embedding can actually run."""
        if not self.RAG_ENABLED:
            return False
        if self.EMBEDDING_PROVIDER == "mock":
            return True
        # Real provider requires an API key
        return bool(self.EMBEDDING_API_KEY and self.EMBEDDING_API_KEY.strip())

    @property
    def unavailable_reason(self) -> str | None:
        """Human-readable reason why RAG is unavailable, or None if available."""
        if not self.RAG_ENABLED:
            return "RAG is disabled (RAG_ENABLED=false)."
        if self.EMBEDDING_PROVIDER != "mock" and not (
            self.EMBEDDING_API_KEY and self.EMBEDDING_API_KEY.strip()
        ):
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
