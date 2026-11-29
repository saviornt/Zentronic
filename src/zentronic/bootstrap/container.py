"""Explicit process-scoped dependency container."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from zentronic.bootstrap.registry import SubsystemRegistry
from zentronic.core.config import Settings
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.storage.filesystem import FilesystemStorage


@dataclass(slots=True)
class ApplicationContainer:
    """Own process-scoped infrastructure and subsystem services."""

    settings: Settings
    database_engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    storage: FilesystemStorage
    secrets: LocalEncryptedSecrets | None
    registry: SubsystemRegistry
    ready: bool = False
