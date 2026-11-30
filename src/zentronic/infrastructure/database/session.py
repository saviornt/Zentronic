"""Scoped asynchronous database session dependencies."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


async def session_scope(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield a session scoped to one request or unit of work.

    Args:
        factory: Session factory configured for the application database.

    Yields:
        An asynchronous SQLAlchemy session. The caller owns transaction boundaries.
    """

    async with factory() as session:
        yield session
