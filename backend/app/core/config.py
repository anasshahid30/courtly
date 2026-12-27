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
    # Extra Host header values to accept. CORS origin hosts and loopback are always accepted.
    ALLOWED_HOSTS: str = ""
    # JSON-lines security events; relative paths resolve from the backend directory. Blank disables the file.
    SECURITY_AUDIT_LOG_PATH: str = "./logs/security-audit.log"
    # Bounds on simultaneous expensive work in this process.
    AI_MAX_CONCURRENT_PER_USER: int = Field(default=3, ge=1, le=20)
    AI_MAX_CONCURRENT_TOTAL: int = Field(default=10, ge=1, le=100)
    TRANSCRIPTION_MAX_CONCURRENT_TOTAL: int = Field(default=6, ge=1, le=50)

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
    # Optional evaluator-only inference endpoint. These let the future fine-tuned
    # 7B Evaluator run on a separate inference server (for example a hosted Kaggle
    # endpoint) while the Judge, Opposing Counsel, Witness and AI Client keep using
    # the shared LLM_PROVIDER/LLM_BASE_URL/LLM_API_KEY. When any is left unset the
    # evaluator falls back to the shared value, so default behaviour is unchanged.
    LLM_EVALUATOR_PROVIDER: str | None = None
    LLM_EVALUATOR_BASE_URL: str | None = None
    LLM_EVALUATOR_API_KEY: str | None = None
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_TOKENS: int = 1000
    LLM_TIMEOUT_SECONDS: float = 30.0
    # Hybrid behavior scoring remains opt-in until real Qwen acceptance checks pass.
    # 'criterion_7b' selects the dedicated fine-tuned 7B criterion-classification
    # evaluator (Phase 9). Both non-legacy modes stay opt-in; the 7B mode must not
    # be enabled in production until its acceptance tests pass against a real endpoint.
    EVALUATOR_MODE: Literal["legacy", "hybrid", "criterion_7b", "criterion_7b_assisted"] = "legacy"

    # Phase 11 sequential model residency (low-memory single-host deployments).
    # When True, the simulation model (Ollama) is unloaded from memory immediately
    # before a dedicated-endpoint 7B evaluation runs, so the 3B and 7B never sit
    # resident together and exhaust RAM. Ollama reloads the simulation model
    # lazily on the next courtroom turn and the 7B evaluator idle-unloads on its
    # own, so the behaviour is fully reversible and inert by default. Only acts
    # when the evaluator uses a SEPARATE endpoint from the simulation model;
    # unloading is best-effort and never fails an evaluation.
    EVALUATOR_SEQUENTIAL_MEMORY: bool = False
    # Seconds to wait for the simulation model to actually leave memory after the
    # unload request, before proceeding with the 7B evaluation. 0 disables waiting.
    EVALUATOR_SEQUENTIAL_UNLOAD_TIMEOUT: float = Field(default=20.0, ge=0.0, le=120.0)
    # Per-request timeout (seconds) for a single criterion call to the dedicated
    # evaluator endpoint. The FIRST call to a lazily-loaded local 7B includes the
    # model-load cost, which on a CPU/low-VRAM host can exceed the old hardcoded
    # 120s and time out the opening criterion. Generous by default so a cold start
    # succeeds; a genuinely hung call still abstains after this bound.
    EVALUATOR_REQUEST_TIMEOUT_SECONDS: float = Field(default=300.0, ge=10.0, le=1800.0)

    # Published Courtly Pro price; payment processing remains separately disabled.
    PRO_PRICE_AMOUNT: float | None = Field(default=27999, ge=0)
    PRO_PRICE_CURRENCY: str | None = Field(default="PKR", min_length=3, max_length=3)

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

    @property
    def is_production(self) -> bool:
        return self.COURTLY_ENV.strip().lower() == "production"

    @property
    def allowed_hosts(self) -> list[str]:
        hosts = {"localhost", "127.0.0.1", "[::1]"}
        hosts.update(host.strip().lower() for host in self.ALLOWED_HOSTS.split(",") if host.strip())
        hosts.update(host for origin in self.cors_origins_list if (host := urlsplit(origin).hostname))
        if not self.is_production:
            hosts.add("testserver")
        return sorted(hosts)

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
