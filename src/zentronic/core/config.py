"""Validated platform configuration."""

from functools import lru_cache
import re
from typing import Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings loaded from environment variables and an optional local env file.

    The ``ZENTRONIC_`` prefix applies to environment settings. Staging and production
    require explicit credentials, secure cookies, trusted hosts and recovery
    delivery. Secret values must not be included in diagnostic output.

    Attributes:
        environment: Deployment profile controlling additional validation.
        log_level: Process logging threshold.
        database_url: Confidential async PostgreSQL runtime connection URL.
        migration_database_url: Separate confidential URL for schema migrations.
        database_pool_size: Persistent connection pool capacity.
        database_max_overflow: Additional connections permitted above pool capacity.
        storage_root: Filesystem root for artifact bytes.
        secrets_master_key: Active encryption key, if configured.
        secrets_master_key_id: Identifier of the active encryption key.
        secrets_legacy_key_id: Key identifier for legacy ciphertext, if configured.
        secrets_decryption_keys: Historical encryption keys indexed by identifier.
        crypto_profile: Deployment cryptographic policy.
        api_socket_path: Private Unix socket for reference PQC ingress.
        api_host: API listener host setting.
        api_port: API listener port setting.
        session_cookie_name: Browser session cookie name.
        session_cookie_secure: Whether cookies require HTTPS.
        session_cookie_samesite: Browser cross-site cookie policy.
        session_idle_timeout_seconds: Session inactivity limit in seconds.
        session_absolute_timeout_seconds: Session lifetime limit in seconds.
        auth_throttle_key: Confidential shared identifier-digest key.
        auth_failure_limit: Failure threshold for authentication throttling.
        auth_throttle_window_seconds: Counting window in seconds.
        auth_throttle_lock_seconds: Lock duration in seconds.
        public_base_url: Public URL used to construct recovery links.
        smtp_host: Optional recovery email server.
        smtp_port: Email server port.
        smtp_sender: Recovery message sender address.
        smtp_username: Optional email server account.
        smtp_password: Confidential email server credential.
        smtp_starttls: Enable explicit SMTP TLS upgrade.
        smtp_implicit_tls: Enable TLS from the start of the SMTP connection.
        cors_allowed_origins: Explicit permitted browser origins.
        trusted_hosts: Accepted HTTP host patterns.
        metrics_enabled: Whether to register the metrics endpoint.
        metrics_auth_token: Optional confidential metrics bearer token.
        worker_organization_id: Tenant owned by this task worker process.
        worker_cross_tenant_dispatch: Explicit platform authority for global task claims.
        outbox_organization_id: Tenant owned by this outbox process, or None for platform events.
        outbox_retention_days: Delivered and failed event retention interval.
        inbox_retention_days: Processed-event deduplication retention interval.
        otlp_endpoint: Optional trace exporter HTTP endpoint.
        otlp_headers: Confidential exporter header configuration.
        jwt_issuer: Expected and issued JWT issuer.
        jwt_audience: Expected and issued JWT audience.
        jwt_algorithm: Configured JWT signature algorithm.
        jwt_active_key_id: Current signing key identifier.
        jwt_signing_key: Confidential active JWT signing material.
        jwt_verification_keys: Verification keyring indexed by key identifier.
        jwt_access_ttl_seconds: Service access-token lifetime in seconds.

    """

    model_config = SettingsConfigDict(
        env_prefix="ZENTRONIC_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_url: SecretStr = SecretStr(
        "postgresql+asyncpg://zentronic_runtime:change-me@localhost:5432/zentronic"
    )
    migration_database_url: SecretStr | None = None
    database_pool_size: int = Field(default=5, ge=1, le=100)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    storage_root: str = "./var/artifacts"
    secrets_master_key: SecretStr | None = None
    secrets_master_key_id: str = "v1"
    secrets_legacy_key_id: str | None = None
    secrets_decryption_keys: dict[str, SecretStr] = Field(default_factory=dict)
    crypto_profile: Literal["standard", "pqc-beta"] = "standard"
    api_socket_path: str | None = None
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
    public_base_url: str = "http://localhost:8000"
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_sender: str | None = None
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    smtp_implicit_tls: bool = False
    cors_allowed_origins: list[str] = Field(default_factory=list)
    trusted_hosts: list[str] = Field(default_factory=list)
    metrics_enabled: bool = True
    metrics_auth_token: SecretStr | None = None
    worker_organization_id: UUID | None = None
    worker_cross_tenant_dispatch: bool = False
    outbox_organization_id: UUID | None = None
    outbox_retention_days: int = Field(default=30, ge=7, le=3650)
    inbox_retention_days: int = Field(default=90, ge=7, le=3650)
    otlp_endpoint: str | None = None
    otlp_headers: SecretStr | None = None
    jwt_issuer: str = "zentronic-platform"
    jwt_audience: str = "zentronic-api"
    jwt_algorithm: Literal[
        "HS256", "HS384", "HS512", "RS256", "RS384", "RS512", "ES256", "ES384", "ES512"
    ] = "HS256"
    jwt_active_key_id: str = "dev"
    jwt_signing_key: SecretStr | None = None
    jwt_verification_keys: dict[str, SecretStr] = Field(default_factory=dict)
    jwt_access_ttl_seconds: int = Field(default=300, ge=30, le=900)

    @field_validator(
        "secrets_master_key",
        "smtp_password",
        "otlp_headers",
        "jwt_signing_key",
        "metrics_auth_token",
        mode="before",
    )
    @classmethod
    def empty_secrets_are_unset(cls, value: object) -> object:
        """Treat blank optional secret settings as absent rather than empty credentials.

        Args:
            value: Unvalidated input from the settings source.

        Returns:
            None for an empty string; otherwise the original value.

        """
        return None if value == "" else value

    @field_validator(
        "smtp_host",
        "smtp_sender",
        "smtp_username",
        "otlp_endpoint",
        "secrets_legacy_key_id",
        mode="before",
    )
    @classmethod
    def empty_optional_strings_are_unset(cls, value: object) -> object:
        """Treat blank optional endpoint and identity settings as absent.

        Args:
            value: Unvalidated input from the settings source.

        Returns:
            None for an empty string; otherwise the original value.

        """
        return None if value == "" else value

    @model_validator(mode="after")
    def validate_database(self) -> Self:
        """Require PostgreSQL and enforce cross-field deployment constraints.

        Validate cookie, keyring, origin, host, telemetry, SMTP and public URL
        settings, including stricter staging and production requirements. This
        validation does not establish database connectivity or prove that external
        services are operational.

        Returns:
            The validated settings instance.

        Raises:
            ValueError: If the configured values violate a cross-field constraint.

        """

        if self.worker_organization_id is not None and self.worker_cross_tenant_dispatch:
            raise ValueError("A task worker must select tenant scope or platform dispatch")
        parsed = urlsplit(self.database_url.get_secret_value())
        if parsed.scheme != "postgresql+asyncpg":
            raise ValueError("Database URL must use postgresql+asyncpg")
        if self.migration_database_url is not None:
            migration = urlsplit(self.migration_database_url.get_secret_value())
            if migration.scheme != "postgresql+asyncpg":
                raise ValueError("Migration database URL must use postgresql+asyncpg")
            if migration.username == parsed.username:
                raise ValueError("Migration database login must differ from the runtime login")
        if self.environment in {"staging", "production"}:
            if not self.trusted_hosts or any("*" in host for host in self.trusted_hosts):
                raise ValueError("Explicit trusted hosts are required outside development")
            if self.metrics_enabled and self.metrics_auth_token is None:
                raise ValueError("A metrics bearer token is required when metrics are enabled")
            if not self.session_cookie_secure:
                raise ValueError("Secure session cookies are required outside development")
            if self.jwt_signing_key is None:
                raise ValueError("JWT signing key is required outside development")
            if (
                self.auth_throttle_key.get_secret_value()
                == "development-only-throttle-key-change-before-production"
            ):
                raise ValueError("ZENTRONIC_AUTH_THROTTLE_KEY must be configured in production")
            if self.secrets_master_key is None:
                raise ValueError("ZENTRONIC_SECRETS_MASTER_KEY is required in production")
            if parsed.password in {None, "", "change-me"}:
                raise ValueError("Production database password must be configured")
        if (
            not self.secrets_master_key_id
            or len(self.secrets_master_key_id) > 32
            or any(not (char.isalnum() or char in "_-") for char in self.secrets_master_key_id)
        ):
            raise ValueError("Secrets master key ID must be a bounded identifier")
        if self.secrets_legacy_key_id is not None:
            if len(self.secrets_legacy_key_id) > 32 or any(
                not (char.isalnum() or char in "_-") for char in self.secrets_legacy_key_id
            ):
                raise ValueError("Legacy secrets key ID is invalid")
            if (
                self.secrets_legacy_key_id != self.secrets_master_key_id
                and self.secrets_legacy_key_id not in self.secrets_decryption_keys
            ):
                raise ValueError("Legacy secrets key must be present in the decryption keyring")
        for origin in self.cors_allowed_origins:
            parsed_origin = urlsplit(origin)
            if (
                parsed_origin.scheme not in {"http", "https"}
                or not parsed_origin.netloc
                or parsed_origin.path
                or parsed_origin.query
                or parsed_origin.fragment
                or parsed_origin.username is not None
                or parsed_origin.password is not None
                or "*" in parsed_origin.netloc
                or origin == "*"
            ):
                raise ValueError("CORS origins must be explicit HTTP(S) origins without paths")
        if any(
            not host
            or any(char.isspace() for char in host)
            or "/" in host
            or "@" in host
            or "?" in host
            or "#" in host
            for host in self.trusted_hosts
        ):
            raise ValueError("Trusted hosts must be explicit host patterns")
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,64}", self.session_cookie_name):
            raise ValueError("Session cookie name must be a valid cookie token")
        if not self.jwt_issuer or not self.jwt_audience or not self.jwt_active_key_id:
            raise ValueError("JWT issuer, audience, and active key ID are required")
        if len(self.jwt_active_key_id) > 64 or any(
            not (char.isalnum() or char in "_-") for char in self.jwt_active_key_id
        ):
            raise ValueError("JWT active key ID is invalid")
        if self.jwt_signing_key is not None and self.jwt_algorithm.startswith("HS"):
            minimum_key_length = {"HS256": 32, "HS384": 48, "HS512": 64}[self.jwt_algorithm]
            if len(self.jwt_signing_key.get_secret_value().encode("utf-8")) < minimum_key_length:
                raise ValueError(
                    f"{self.jwt_algorithm} signing keys must contain at least "
                    f"{minimum_key_length} bytes"
                )
        if (
            self.jwt_algorithm.startswith(("RS", "ES"))
            and self.jwt_signing_key is not None
            and "PRIVATE KEY" not in self.jwt_signing_key.get_secret_value()
        ):
            raise ValueError("Asymmetric JWT signing key must be a PEM private key")

        if self.jwt_signing_key is not None and self.jwt_algorithm.startswith("HS"):
            active_verification_key = self.jwt_verification_keys.get(self.jwt_active_key_id)
            if (
                active_verification_key is not None
                and active_verification_key.get_secret_value()
                != self.jwt_signing_key.get_secret_value()
            ):
                raise ValueError("Active HMAC verification key must match the signing key")
            for key in self.jwt_verification_keys.values():
                if len(key.get_secret_value().encode("utf-8")) < minimum_key_length:
                    raise ValueError("JWT HMAC verification key is too short")
        if self.jwt_signing_key is not None and self.jwt_algorithm.startswith(("RS", "ES")):
            if self.jwt_active_key_id not in self.jwt_verification_keys:
                raise ValueError("Active asymmetric JWT public key is required")
            active_public_key = self.jwt_verification_keys[
                self.jwt_active_key_id
            ].get_secret_value()
            if "PUBLIC KEY" not in active_public_key:
                raise ValueError("Active asymmetric JWT verification key must be a PEM public key")
        for key_id in self.jwt_verification_keys:
            if (
                not key_id
                or len(key_id) > 64
                or any(not (char.isalnum() or char in "_-") for char in key_id)
            ):
                raise ValueError("JWT verification key ID is invalid")
        if self.otlp_endpoint is not None:
            parsed_otlp = urlsplit(self.otlp_endpoint)
            if (
                parsed_otlp.scheme not in {"http", "https"}
                or not parsed_otlp.netloc
                or parsed_otlp.username is not None
                or parsed_otlp.password is not None
                or parsed_otlp.fragment
            ):
                raise ValueError("OTLP endpoint must be a credential-free HTTP(S) URL")
        if self.otlp_headers is not None and self.otlp_endpoint is None:
            raise ValueError("OTLP headers require an OTLP endpoint")
        if self.smtp_host is not None:
            if self.smtp_sender is None:
                raise ValueError("SMTP sender is required when SMTP is configured")
            if self.smtp_starttls == self.smtp_implicit_tls:
                raise ValueError("Configure exactly one SMTP TLS mode")
            if (self.smtp_username is None) != (self.smtp_password is None):
                raise ValueError("SMTP username and password must be configured together")
        if self.environment in {"staging", "production"}:
            base_url = urlsplit(self.public_base_url)
            if (
                base_url.scheme != "https"
                or not base_url.netloc
                or base_url.username is not None
                or base_url.password is not None
                or base_url.query
                or base_url.fragment
            ):
                raise ValueError(
                    "Public base URL must be a credential-free HTTPS URL outside development"
                )
            if self.smtp_host is None or self.smtp_sender is None:
                raise ValueError(
                    "SMTP delivery is required for account recovery outside development"
                )
        if len(self.auth_throttle_key.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("Authentication throttle key must contain at least 32 bytes")
        if (
            self.metrics_auth_token is not None
            and len(self.metrics_auth_token.get_secret_value().encode("utf-8")) < 32
        ):
            raise ValueError("Metrics bearer token must contain at least 32 bytes")
        if self.session_idle_timeout_seconds > self.session_absolute_timeout_seconds:
            raise ValueError("Session idle timeout cannot exceed absolute lifetime")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached process settings snapshot.

    Environment changes are not automatically reflected after the first successful
    load. Callers requiring different settings should construct them explicitly.

    Returns:
        Validated process settings.

    """

    return Settings()
