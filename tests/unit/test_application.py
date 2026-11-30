"""Application configuration and construction tests."""

import pytest
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings


def test_factory_registers_versioned_health_routes() -> None:
    """Application construction does not initialize database connections."""

    app = create_app(Settings())
    paths = set(app.openapi()["paths"])
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths


def test_invalid_pool_size_is_rejected() -> None:
    """Pool configuration is bounded."""

    with pytest.raises(ValueError):
        Settings(database_pool_size=0)


def test_production_rejects_placeholder_database_password() -> None:
    """Production rejects the documented development database credential."""

    with pytest.raises(ValueError):
        Settings(
            environment="production",
            database_url=SecretStr(
                "postgresql+asyncpg://zentronic:change-me@localhost:5432/zentronic"
            ),
        )


def test_hs512_requires_algorithm_sized_signing_key() -> None:
    """HS512 keys must satisfy the algorithm's 512-bit minimum key length."""
    with pytest.raises(ValueError):
        Settings(
            jwt_algorithm="HS512",
            jwt_signing_key=SecretStr("x" * 32),
        )
    Settings(
        jwt_algorithm="HS512",
        jwt_signing_key=SecretStr("x" * 64),
    )


def test_cors_rejects_credentials_and_wildcard_hosts() -> None:
    """CORS origins must be explicit origins without credentials or wildcard hosts."""
    with pytest.raises(ValueError):
        Settings(cors_allowed_origins=["https://user:password@example.test"])
    with pytest.raises(ValueError):
        Settings(cors_allowed_origins=["https://*.example.test"])


def test_session_cookie_name_must_be_a_cookie_token() -> None:
    """Cookie names cannot contain separators or whitespace."""
    with pytest.raises(ValueError):
        Settings(session_cookie_name="session; Secure")
