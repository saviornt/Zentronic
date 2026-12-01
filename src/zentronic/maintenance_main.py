"""Standalone supervised maintenance process for lease recovery and event retention."""

import asyncio
import logging
import signal
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.events.outbox import Outbox
from zentronic.infrastructure.storage.filesystem import FilesystemStorage
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.storage.service import ArtifactService
from zentronic.infrastructure.database.models_identity import AuthSession
from zentronic.infrastructure.database.models_security import (
    AuthenticationThrottle,
    MFARecoveryCode,
    PasswordResetToken,
    ServiceCredential,
    SecretRecord,
)
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue


async def _run() -> None:
    """Run bounded maintenance batches until SIGINT/SIGTERM.

    Recover task leases and purge eligible retained records in a transaction per
    iteration. Artifact byte deletion is external to PostgreSQL and cannot be
    rolled back. Log aggregate counts and wait up to an hour between iterations.

    """
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    engine = create_database_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop_event.set)
    queue = PostgresTaskQueue()
    outbox = Outbox()
    audit = AuditService()
    artifact_service = ArtifactService(
        FilesystemStorage(settings.storage_root),
        PersistentAuthorizationService(),
        audit,
    )
    try:
        while not stop_event.is_set():
            now = datetime.now(UTC)
            async with factory() as session, session.begin():
                recovered = await queue.recover_expired(session)
                delivered = await outbox.purge_delivered(
                    session,
                    delivered_before=now - timedelta(days=settings.outbox_retention_days),
                    limit=1000,
                )
                processed = await outbox.purge_processed(
                    session,
                    processed_before=now - timedelta(days=settings.inbox_retention_days),
                    limit=5000,
                )
                failed_outbox = await outbox.purge_failed(
                    session,
                    failed_before=now - timedelta(days=settings.outbox_retention_days),
                    limit=1000,
                )
                retention_cutoff = now - timedelta(days=30)
                purged_artifacts = await artifact_service.purge_deleted(
                    session, deleted_before=retention_cutoff, limit=100
                )
                deleted_secrets = list(
                    (
                        await session.scalars(
                            select(SecretRecord)
                            .where(SecretRecord.deleted_at < retention_cutoff)
                            .order_by(SecretRecord.deleted_at)
                            .with_for_update(skip_locked=True)
                            .limit(1000)
                        )
                    ).all()
                )
                for secret in deleted_secrets:
                    await audit.record(
                        session,
                        action="secret.purged",
                        outcome="success",
                        organization_id=secret.organization_id,
                    )
                    await session.delete(secret)
                await session.flush()
                throttle_ids = (
                    select(AuthenticationThrottle.identifier_digest)
                    .where(AuthenticationThrottle.updated_at < retention_cutoff)
                    .limit(1000)
                )
                throttles = await session.scalars(
                    delete(AuthenticationThrottle)
                    .where(AuthenticationThrottle.identifier_digest.in_(throttle_ids))
                    .returning(AuthenticationThrottle.identifier_digest)
                )
                throttle_count = len(throttles.all())
                session_ids = (
                    select(AuthSession.id)
                    .where(
                        (AuthSession.revoked_at < retention_cutoff)
                        | (AuthSession.expires_at < retention_cutoff)
                    )
                    .limit(1000)
                )
                sessions = await session.scalars(
                    delete(AuthSession)
                    .where(AuthSession.id.in_(session_ids))
                    .returning(AuthSession.id)
                )
                session_count = len(sessions.all())
                reset_ids = (
                    select(PasswordResetToken.id)
                    .where(
                        (PasswordResetToken.used_at < retention_cutoff)
                        | (PasswordResetToken.expires_at < retention_cutoff)
                    )
                    .limit(1000)
                )
                reset_tokens = await session.scalars(
                    delete(PasswordResetToken)
                    .where(PasswordResetToken.id.in_(reset_ids))
                    .returning(PasswordResetToken.id)
                )
                reset_token_count = len(reset_tokens.all())
                credential_ids = (
                    select(ServiceCredential.id)
                    .where(
                        (ServiceCredential.revoked_at < retention_cutoff)
                        | (ServiceCredential.expires_at < retention_cutoff)
                    )
                    .limit(1000)
                )
                credentials = await session.scalars(
                    delete(ServiceCredential)
                    .where(ServiceCredential.id.in_(credential_ids))
                    .returning(ServiceCredential.id)
                )
                credential_count = len(credentials.all())
                recovery_ids = (
                    select(MFARecoveryCode.id)
                    .where(MFARecoveryCode.used_at < retention_cutoff)
                    .limit(1000)
                )
                recovery_codes = await session.scalars(
                    delete(MFARecoveryCode)
                    .where(MFARecoveryCode.id.in_(recovery_ids))
                    .returning(MFARecoveryCode.id)
                )
                recovery_code_count = len(recovery_codes.all())
            logging.getLogger("zentronic.maintenance").info(
                "maintenance_batch recovered_tasks=%d purged_outbox=%d "
                "purged_failed_outbox=%d purged_inbox=%d purged_throttles=%d "
                "purged_sessions=%d purged_reset_tokens=%d "
                "purged_service_credentials=%d purged_recovery_codes=%d "
                "purged_artifacts=%d purged_secrets=%d",
                recovered,
                delivered,
                failed_outbox,
                processed,
                throttle_count,
                session_count,
                reset_token_count,
                credential_count,
                recovery_code_count,
                purged_artifacts,
                len(deleted_secrets),
            )
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=3600)
            except TimeoutError:
                continue
    finally:
        await engine.dispose()


def main() -> None:
    """Run the supervised maintenance process in a dedicated asyncio event loop."""
    asyncio.run(_run())


if __name__ == "__main__":
    main()
