"""Alembic environment for asynchronous PostgreSQL migrations."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from zentronic.core.config import get_settings
from zentronic.infrastructure.database import (
    models,  # noqa: F401
    models_identity,  # noqa: F401
    models_security,  # noqa: F401
    models_workflows,  # noqa: F401
)
from zentronic.infrastructure.database.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def _migration_url() -> str:
    settings = get_settings()
    if settings.migration_database_url is not None:
        return settings.migration_database_url.get_secret_value()
    if settings.environment in {"staging", "production"}:
        raise RuntimeError("ZENTRONIC_MIGRATION_DATABASE_URL is required for deployment migrations")
    return settings.database_url.get_secret_value()


def run_migrations_offline() -> None:
    """Render migrations without opening a database connection."""

    context.configure(
        url=_migration_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run migrations on the synchronous connection facade."""

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations with an async engine and a non-pooling connection."""

    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = _migration_url()
    engine = async_engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
