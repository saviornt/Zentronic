"""Validated platform configuration."""

from functools import lru_cache
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings loaded from environment variables and an optional local env file."""

    model_config = SettingsConfigDict(
        env_prefix="ZENTRONIC_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_url: SecretStr = SecretStr(
        "postgresql+asyncpg://zentronic:change-me@localhost:5432/zentronic"
    )
    database_pool_size: int = Field(default=5, ge=1, le=100)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    storage_root: str = "./var/artifacts"
    secrets_master_key: SecretStr | None = None
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    session_cookie_name: str = "zentronic_session"
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict"] = "lax"
    session_idle_timeout_seconds: int = Field(default=1800, ge=300, le=86400)
    session_absolute_timeout_seconds: int = Field(default=28800, ge=900, le=604800)
    auth_throttle_key: SecretStr = SecretStr(
        "development-only-throttle-key-change-before-production"
    )
    auth_failure_limit: int = Field(default=8, ge=3, le=20)
    auth_throttle_window_seconds: int = Field(default=900, ge=60, le=86400)
    auth_throttle_lock_seconds: int = Field(default=900, ge=60, le=86400)

    @model_validator(mode="after")
    def validate_database(self) -> Self:
        """Require PostgreSQL and production-safe session and key configuration."""

        parsed = urlsplit(self.database_url.get_secret_value())
        if parsed.scheme != "postgresql+asyncpg":
            raise ValueError("Database URL must use postgresql+asyncpg")
        if self.environment in {"staging", "production"}:
            if not self.session_cookie_secure:
                raise ValueError("Secure session cookies are required in production")
            if (
                self.auth_throttle_key.get_secret_value()
                == "development-only-throttle-key-change-before-production"
            ):
                raise ValueError("ZENTRONIC_AUTH_THROTTLE_KEY must be configured in production")
            if self.secrets_master_key is None:
                raise ValueError("ZENTRONIC_SECRETS_MASTER_KEY is required in production")
            if parsed.password in {None, "", "change-me"}:
                raise ValueError("Production database password must be configured")
        if not self.session_cookie_name or len(self.session_cookie_name) > 64 or any(char.isspace() for char in self.session_cookie_name):
            raise ValueError("Session cookie name must be a bounded token")
        if len(self.auth_throttle_key.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("Authentication throttle key must contain at least 32 bytes")
        if self.session_idle_timeout_seconds > self.session_absolute_timeout_seconds:
            raise ValueError("Session idle timeout cannot exceed absolute lifetime")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process settings snapshot."""

    return Settings()
