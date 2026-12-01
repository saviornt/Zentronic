"""Asynchronous PostgreSQL engine construction."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from zentronic.core.config import Settings


def create_database_engine(settings: Settings) -> AsyncEngine:
    """Create the process-owned database engine.

    Enable pool pre-ping and apply the configured connection limits. The caller
    owns engine disposal; constructing the engine does not establish readiness.

    Args:
        settings: Database URL and connection-pool configuration.

    Returns:
        Asynchronous SQLAlchemy engine for the application database.

    """

    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
    )
