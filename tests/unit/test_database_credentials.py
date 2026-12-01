"""Validate separate migration and runtime credential configuration."""

from pydantic import SecretStr, ValidationError
import pytest

from zentronic.core.config import Settings
from zentronic.infrastructure.database.engine import create_database_engine


@pytest.mark.asyncio
async def test_database_engine_keeps_runtime_login_when_migration_login_is_set() -> None:
    """The application engine never selects the configured migration identity."""
    settings = Settings(
        environment="test",
        database_url=SecretStr("postgresql+asyncpg://runtime@localhost/zentronic"),
        migration_database_url=SecretStr("postgresql+asyncpg://migrator@localhost/zentronic"),
    )
    engine = create_database_engine(settings)
    try:
        assert engine.url.username == "runtime"
    finally:
        await engine.dispose()


def test_migration_login_must_differ_from_runtime_login() -> None:
    """A configured migration URL cannot reuse the application login."""
    with pytest.raises(ValidationError, match="must differ"):
        Settings(
            environment="test",
            database_url=SecretStr("postgresql+asyncpg://runtime@localhost/zentronic"),
            migration_database_url=SecretStr("postgresql+asyncpg://runtime@localhost/zentronic"),
        )
