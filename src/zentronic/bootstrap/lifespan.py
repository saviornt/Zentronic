"""Deterministic FastAPI resource lifecycle."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
import logging

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.bootstrap.container import ApplicationContainer
from zentronic.bootstrap.modules import ArtifactStorageSubsystem
from zentronic.bootstrap.registry import SubsystemRegistry
from zentronic.core.config import Settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.security.tokens import TokenPolicy
from zentronic.infrastructure.storage.filesystem import FilesystemStorage
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.identity.security import AuthenticationThrottleService, MFAService
from zentronic.subsystems.identity.service import IdentityService
from zentronic.subsystems.harnesses.service import HarnessRegistryService
from zentronic.subsystems.identity.recovery import PasswordResetService
from zentronic.subsystems.identity.service_identity import ServiceIdentityService
from zentronic.subsystems.secrets.service import SecretService
from zentronic.subsystems.storage.service import ArtifactService
from zentronic.subsystems.tasks.service import TaskSubmissionService
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.observability.tracing import configure_tracing

logger = logging.getLogger(__name__)


@asynccontextmanager
async def application_lifespan(app: FastAPI, settings: Settings) -> AsyncIterator[None]:
    """Initialize mandatory services and release acquired resources on failure.

    Own the database engine, subsystem lifecycle and tracing shutdown. Mark the
    container ready only after subsystem startup; clear readiness before stopping
    modules. Dispose the engine even when subsystem or telemetry cleanup fails.

    Args:
        app: FastAPI application receiving the process-scoped container.
        settings: Validated application configuration.

    Yields:
        Control to the application after successful startup.

    Raises:
        ValueError: If production encryption is unavailable or configuration is invalid.
        BaseExceptionGroup: If subsystem startup and rollback both fail, or shutdown
            encounters subsystem errors.

    """

    engine = create_database_engine(settings)
    registry = SubsystemRegistry([ArtifactStorageSubsystem()])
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
                legacy_key_id=settings.secrets_legacy_key_id,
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
        session_factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        identity = IdentityService(
            idle_timeout=timedelta(seconds=settings.session_idle_timeout_seconds),
            absolute_timeout=timedelta(seconds=settings.session_absolute_timeout_seconds),
        )
        audit = AuditService()
        authorization = PersistentAuthorizationService(identity)
        storage = FilesystemStorage(settings.storage_root)
        signing_key = (
            settings.jwt_signing_key.get_secret_value()
            if settings.jwt_signing_key is not None
            else None
        )
        verification_keys = {
            key_id: key.get_secret_value() for key_id, key in settings.jwt_verification_keys.items()
        }
        if signing_key is not None and settings.jwt_algorithm.startswith("HS"):
            verification_keys.setdefault(settings.jwt_active_key_id, signing_key)
        token_policy = (
            TokenPolicy(
                issuer=settings.jwt_issuer,
                audience=settings.jwt_audience,
                algorithm=settings.jwt_algorithm,
                signing_key=signing_key,
                verification_key=verification_keys[settings.jwt_active_key_id],
                verification_keys=verification_keys,
                key_id=settings.jwt_active_key_id,
                access_ttl=timedelta(seconds=settings.jwt_access_ttl_seconds),
            )
            if signing_key is not None
            else None
        )
        service_identity = ServiceIdentityService(authorization, audit, token_policy)
        harness_registry = HarnessRegistryService(authorization, audit)
        task_submission = TaskSubmissionService(
            PostgresTaskQueue(),
            authorization,
            audit,
            harness_registry,
            service_identity,
        )
        container = ApplicationContainer(
            settings=settings,
            database_engine=engine,
            session_factory=session_factory,
            storage=storage,
            secrets=secrets,
            identity=identity,
            recovery=PasswordResetService(identity, secrets=secrets),
            token_policy=token_policy,
            service_identity=service_identity,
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
            artifact_service=ArtifactService(storage, authorization, audit, identity),
            task_submission=task_submission,
            harness_registry=harness_registry,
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
