"""Application configuration and construction tests."""

import pytest

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings


def test_factory_registers_versioned_health_routes() -> None:
    """Application construction does not initialize database connections."""

    app = create_app(Settings())
    paths = {route.path for route in app.routes}
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths


def test_invalid_pool_size_is_rejected() -> None:
    """Pool configuration is bounded."""

    with pytest.raises(ValueError):
        Settings(database_pool_size=0)


def test_production_requires_database_credentials_and_secret_key() -> None:
    """Production rejects known development credentials."""

    with pytest.raises(ValueError):
        Settings(environment="production")
