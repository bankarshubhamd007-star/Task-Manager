"""Application configuration loaded from environment variables (12-factor style)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings validated at startup."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Task Manager API"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # PostgreSQL connection settings (psycopg v3 driver).
    # Override via DATABASE_URL / TEST_DATABASE_URL in .env or environment.
    database_url: str = Field(
        default="postgresql+psycopg://postgres@localhost:5432/taskdb",
        description="SQLAlchemy connection URL for the primary PostgreSQL database.",
    )
    test_database_url: str | None = Field(
        default=None,
        description="Optional SQLAlchemy connection URL for the isolated PostgreSQL test DB.",
    )
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60)
    db_echo: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance so .env is parsed once per process."""
    return Settings()
