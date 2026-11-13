from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    demo_mode: bool = True
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-5.6-sol"
    openai_reasoning_effort: Literal["high"] = "high"
    agent_orchestrator: Literal["langgraph", "legacy"] = "langgraph"
    amap_maps_api_key: SecretStr | None = None
    auth_token_secret: SecretStr | None = None
    amap_mcp_base_url: str = "https://mcp.amap.com/mcp"
    weather_provider: Literal["random", "open-meteo"] = "random"
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )
    provider_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    tool_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    tool_max_attempts: int = Field(default=2, ge=1, le=5)
    tool_concurrency_limit: int = Field(default=4, ge=1, le=32)
    tool_retry_delay_seconds: float = Field(default=0.05, ge=0, le=5)
    conversation_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    max_history_messages: int = Field(default=30, ge=2, le=200)
    max_agent_iterations: int = Field(default=8, ge=1, le=20)
    max_request_bytes: int = Field(default=16_384, ge=1024, le=1_048_576)
    preference_db_path: Path = Path("data/preferences.db")
    runtime_db_path: Path = Path("data/runtime.db")
    knowledge_dir: Path = Path("knowledge")
    knowledge_top_k: int = Field(default=3, ge=1, le=10)
    knowledge_max_document_bytes: int = Field(default=65_536, ge=1024, le=1_048_576)

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("openai_base_url")
    @classmethod
    def normalize_openai_base_url(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        if normalized.endswith("/responses"):
            normalized = normalized.removesuffix("/responses")
        if not normalized.startswith(("https://", "http://")):
            raise ValueError("OPENAI_BASE_URL must be an HTTP(S) URL")
        return normalized

    @property
    def amap_mcp_url(self) -> str | None:
        if self.amap_maps_api_key is None:
            return None
        key = self.amap_maps_api_key.get_secret_value()
        return f"{self.amap_mcp_base_url}?key={key}"

    def validate_runtime(self) -> list[str]:
        issues: list[str] = []
        if self.openai_model != "gpt-5.6-sol":
            issues.append("OPENAI_MODEL must be gpt-5.6-sol")
        if self.openai_reasoning_effort != "high":
            issues.append("OPENAI_REASONING_EFFORT must be high")
        if not self.demo_mode and self.openai_api_key is None:
            issues.append("OPENAI_API_KEY is required outside demo mode")
        if not self.demo_mode and self.amap_maps_api_key is None:
            issues.append("AMAP_MAPS_API_KEY is required outside demo mode")
        if not self.demo_mode and self.auth_token_secret is None:
            issues.append("AUTH_TOKEN_SECRET is required outside demo mode")
        return issues


@lru_cache
def get_settings() -> Settings:
    return Settings()
