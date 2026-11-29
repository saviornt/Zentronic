"""Asynchronous PostgreSQL engine construction."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from zentronic.core.config import Settings


def create_database_engine(settings: Settings) -> AsyncEngine:
    """Create the process-owned database engine."""

    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
    )
