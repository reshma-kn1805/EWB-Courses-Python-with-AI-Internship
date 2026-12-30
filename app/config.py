"""Application settings loaded from environment variables and optional .env file."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration for CR Desk."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CR Desk"
    app_version: str = "1.0.0"
    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000, ge=1, le=65535)

    database_url: str = Field(default="sqlite:///./crdesk.db")

    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    ollama_model: str = Field(default="llama3.2:3b")
    ollama_timeout_seconds: float = Field(default=90.0, gt=0.0, le=600.0)

    fts_max_results: int = Field(default=5, ge=1, le=20)
    log_level: str = Field(default="INFO")

    # Read-only public demo mode (off by default for normal private instance).
    demo_mode: bool = Field(default=False)
    demo_max_question_length: int = Field(default=300, ge=20, le=2000)
    demo_rate_limit_requests: int = Field(default=10, ge=1, le=1000)
    demo_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
