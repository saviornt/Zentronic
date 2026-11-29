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
