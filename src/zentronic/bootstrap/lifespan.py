"""Deterministic FastAPI resource lifecycle."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.bootstrap.container import ApplicationContainer
from zentronic.bootstrap.registry import SubsystemRegistry
from zentronic.core.config import Settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.storage.filesystem import FilesystemStorage

logger = logging.getLogger(__name__)


@asynccontextmanager
async def application_lifespan(
    app: FastAPI, settings: Settings
) -> AsyncIterator[None]:
    """Initialize mandatory services and release acquired resources on failure."""

    engine = create_database_engine(settings)
    registry = SubsystemRegistry()
    container: ApplicationContainer | None = None
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        key = (
            settings.secrets_master_key.get_secret_value()
            if settings.secrets_master_key
            else None
        )
        secrets = LocalEncryptedSecrets(key) if key else None
        if settings.environment == "production" and secrets is None:
            raise ValueError("ZENTRONIC_SECRETS_MASTER_KEY is required in production")
        container = ApplicationContainer(
            settings=settings,
            database_engine=engine,
            session_factory=async_sessionmaker(
                engine, expire_on_commit=False, autoflush=False
            ),
            storage=FilesystemStorage(settings.storage_root),
            secrets=secrets,
            registry=registry,
        )
        app.state.container = container
        await registry.initialize_and_start(container)
        container.ready = True
        logger.info("Zentronic startup complete")
        yield
    finally:
        if container is not None:
            container.ready = False
            await registry.stop()
        await engine.dispose()
        logger.info("Zentronic shutdown complete")
