"""Deterministic FastAPI resource lifecycle."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
import logging

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.bootstrap.container import ApplicationContainer
from zentronic.bootstrap.registry import SubsystemRegistry
from zentronic.core.config import Settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.email.smtp import SMTPEmailSender
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.storage.filesystem import FilesystemStorage
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.identity.security import AuthenticationThrottleService, MFAService
from zentronic.subsystems.identity.service import IdentityService
from zentronic.subsystems.identity.recovery import PasswordResetService
from zentronic.subsystems.secrets.service import SecretService
from zentronic.subsystems.storage.service import ArtifactService
from zentronic.observability.tracing import configure_tracing

logger = logging.getLogger(__name__)


@asynccontextmanager
async def application_lifespan(app: FastAPI, settings: Settings) -> AsyncIterator[None]:
    """Initialize mandatory services and release acquired resources on failure."""

    engine = create_database_engine(settings)
    registry = SubsystemRegistry()
    container: ApplicationContainer | None = None
    telemetry_shutdown = None
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        telemetry_shutdown = configure_tracing(settings)
        encoded_key = (
            settings.secrets_master_key.get_secret_value()
            if settings.secrets_master_key is not None
            else None
        )
        secrets = (
            LocalEncryptedSecrets(
                encoded_key,
                key_id=settings.secrets_master_key_id,
                decryption_keys={
                    key_id: key.get_secret_value()
                    for key_id, key in settings.secrets_decryption_keys.items()
                },
            )
            if encoded_key
            else None
        )
        if settings.environment == "production" and secrets is None:
            raise ValueError("ZENTRONIC_SECRETS_MASTER_KEY is required in production")
        session_factory = async_sessionmaker(
            engine, expire_on_commit=False, autoflush=False
        )
        identity = IdentityService(
            idle_timeout=timedelta(seconds=settings.session_idle_timeout_seconds),
            absolute_timeout=timedelta(
                seconds=settings.session_absolute_timeout_seconds
            ),
        )
        authorization = PersistentAuthorizationService()
        audit = AuditService()
        storage = FilesystemStorage(settings.storage_root)
        container = ApplicationContainer(
            settings=settings,
            database_engine=engine,
            session_factory=session_factory,
            storage=storage,
            secrets=secrets,
            identity=identity,
            recovery=PasswordResetService(identity),
            email_sender=(
                SMTPEmailSender(
                    host=settings.smtp_host,
                    port=settings.smtp_port,
                    sender=settings.smtp_sender,
                    username=settings.smtp_username,
                    password=settings.smtp_password,
                    starttls=settings.smtp_starttls,
                    implicit_tls=settings.smtp_implicit_tls,
                )
                if settings.smtp_host is not None and settings.smtp_sender is not None
                else None
            ),
            mfa=MFAService(secrets) if secrets is not None else None,
            throttle=AuthenticationThrottleService(
                digest_key=settings.auth_throttle_key.get_secret_value().encode("utf-8"),
                failure_limit=settings.auth_failure_limit,
                window_seconds=settings.auth_throttle_window_seconds,
                lock_seconds=settings.auth_throttle_lock_seconds,
            ),
            authorization=authorization,
            audit=audit,
            secret_service=SecretService(secrets, authorization, audit) if secrets else None,
            artifact_service=ArtifactService(storage, authorization, audit),
            registry=registry,
        )
        app.state.container = container
        await registry.initialize_and_start(container)
        container.ready = True
        logger.info("Zentronic startup complete")
        yield
    finally:
        try:
            if container is not None:
                container.ready = False
                await registry.stop()
        finally:
            try:
                if telemetry_shutdown is not None:
                    telemetry_shutdown()
            finally:
                await engine.dispose()
                logger.info("Zentronic shutdown complete")
