from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_DEFAULT_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    COURTLY_ENV: str = "development"
    JWT_SECRET: str = DEV_DEFAULT_SECRET
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=480, ge=1, le=10080)
    SESSION_COOKIE_SECURE: bool | None = None
    SESSION_IDLE_TIMEOUT_MINUTES: int = Field(default=30, ge=5, le=480)
    SESSION_ABSOLUTE_TIMEOUT_MINUTES: int = Field(default=480, ge=15, le=10080)
    DATABASE_URL: str = "sqlite:///./courtly_demo.db"
    CORS_ORIGINS: str = (
        "http://localhost:3000,http://127.0.0.1:3000,http://192.168.1.42:3000,"
        "http://localhost:3001,http://127.0.0.1:3001,http://192.168.1.42:3001"
    )
    TRUSTED_PROXY_IPS: str = ""

    # AI / LLM Configuration
    LLM_PROVIDER: str = "mock"
    LLM_API_KEY: str | None = None
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL: str = "gpt-4o-mini"
    # Optional role-specific model IDs (for example separate Ollama tags).
    # When unset, each agent continues using LLM_MODEL.
    LLM_JUDGE_MODEL: str | None = None
    LLM_OPPOSING_COUNSEL_MODEL: str | None = None
    LLM_WITNESS_MODEL: str | None = None
    LLM_EVALUATOR_MODEL: str | None = None
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_TOKENS: int = 1000
    LLM_TIMEOUT_SECONDS: float = 30.0
    # Hybrid behavior scoring remains opt-in until real Qwen acceptance checks pass.
    EVALUATOR_MODE: Literal["legacy", "hybrid"] = "legacy"

    # Subscription pricing remains unset until commercial terms are approved.
    PRO_PRICE_AMOUNT: float | None = Field(default=None, ge=0)
    PRO_PRICE_CURRENCY: str | None = Field(default=None, min_length=3, max_length=3)

    # Local demonstration controls. Demo upgrades are unavailable unless explicitly enabled.
    DEMO_SUBSCRIPTIONS_ENABLED: bool = False
    DEMO_GUEST_ALL_LEVELS: bool = False
    DEMO_SUBSCRIPTION_DAYS: int = Field(default=30, ge=1, le=3650)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def trusted_proxy_ips(self) -> set[str]:
        return {address.strip() for address in self.TRUSTED_PROXY_IPS.split(",") if address.strip()}

    @model_validator(mode="after")
    def validate_jwt_secret(self) -> "Settings":
        secret = (self.JWT_SECRET or "").strip()
        if len(secret) < 32 or secret == DEV_DEFAULT_SECRET:
            environment = self.COURTLY_ENV.strip().lower()
            if environment == "production":
                message = (
                    "Production configuration error: JWT_SECRET must be configured with "
                    "a secure secret of at least 32 characters."
                )
            else:
                message = (
                    "Development configuration error: JWT_SECRET must be configured with "
                    "a secure secret of at least 32 characters; the built-in default is disabled."
                )
            raise ValueError(
                message
            )
        environment = self.COURTLY_ENV.strip().lower()
        origins = self.cors_origins_list
        if "*" in origins:
            raise ValueError("CORS_ORIGINS must list explicit trusted origins; wildcard credentials are not allowed.")
        for origin in origins:
            parsed = urlsplit(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path not in {"", "/"}:
                raise ValueError("CORS_ORIGINS entries must be exact HTTP or HTTPS origins without paths.")
        if self.SESSION_COOKIE_SECURE is None:
            self.SESSION_COOKIE_SECURE = environment == "production"
        if environment == "production" and not self.SESSION_COOKIE_SECURE:
            raise ValueError("Production configuration error: SESSION_COOKIE_SECURE must be enabled.")
        if environment == "production" and any(urlsplit(origin).scheme != "https" for origin in origins):
            raise ValueError("Production configuration error: every CORS_ORIGINS entry must use HTTPS.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
