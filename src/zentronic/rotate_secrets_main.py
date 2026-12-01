"""Re-encrypt supported persisted ciphertext with the configured active key."""

import argparse
import asyncio
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.events.outbox import Outbox
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.identity.security import MFAService
from zentronic.subsystems.secrets.service import SecretService


async def _run(rotate_tenant_key: UUID | None) -> None:
    """Re-encrypt secret records, MFA factors, and queued recovery tokens in batches.

    Retain historical decryption keys while rotating. Commit each batch with its
    audit event and print aggregate counts only. Skipped locked rows may require a
    subsequent scan; completing this command alone does not prove key retirement
    is safe.

    Args:
        rotate_tenant_key: Tenant whose new data key to activate instead of scanning.

    Raises:
        RuntimeError: If the active master key is not configured.

    """
    settings = get_settings()
    if settings.secrets_master_key is None:
        raise RuntimeError("ZENTRONIC_SECRETS_MASTER_KEY is required")
    encryption = LocalEncryptedSecrets(
        settings.secrets_master_key.get_secret_value(),
        key_id=settings.secrets_master_key_id,
        legacy_key_id=settings.secrets_legacy_key_id,
        decryption_keys={
            key_id: key.get_secret_value()
            for key_id, key in settings.secrets_decryption_keys.items()
        },
    )
    audit = AuditService()
    authorization = PersistentAuthorizationService()
    secret_service = SecretService(encryption, authorization, audit)
    mfa_service = MFAService(encryption)
    outbox = Outbox()
    engine = create_database_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    secret_cursor = None
    mfa_cursor = None
    outbox_cursor = None
    totals = {"secrets": 0, "mfa_factors": 0, "outbox_tokens": 0}
    try:
        if rotate_tenant_key is not None:
            async with factory.begin() as session:
                await secret_service.activate_tenant_secret_key(
                    session, organization_id=rotate_tenant_key
                )
            print("Activated a new tenant vault key. Historical key material remains available.")
            return
        while True:
            async with factory() as session, session.begin():
                secret_count, secret_cursor = await secret_service.rotate_encryption_batch(
                    session, after_id=secret_cursor, limit=100
                )
                mfa_count, mfa_cursor = await mfa_service.rotate_encryption_batch(
                    session, after_id=mfa_cursor, limit=100
                )
                outbox_count, outbox_cursor = await outbox.rotate_encrypted_payloads(
                    session,
                    encryption,
                    after_id=outbox_cursor,
                    limit=100,
                )
                totals["secrets"] += secret_count
                totals["mfa_factors"] += mfa_count
                totals["outbox_tokens"] += outbox_count
                if secret_count or mfa_count or outbox_count:
                    await audit.record(
                        session,
                        action="platform.encryption_key_rotation",
                        outcome="success",
                        detail=f"rotated_records={secret_count + mfa_count + outbox_count}",
                    )
            if secret_cursor is None and mfa_cursor is None and outbox_cursor is None:
                break
    finally:
        await engine.dispose()
    print(
        "Migrated or rewrapped "
        f"{totals['secrets']} secret(s), "
        f"{totals['mfa_factors']} MFA factor(s), and "
        f"{totals['outbox_tokens']} outbox token(s) with key ID "
        f"{encryption.active_key_id}."
    )


def main() -> None:
    """Run the encryption rotation scan in a dedicated asyncio event loop."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--activate-tenant-key",
        type=UUID,
        metavar="ORGANIZATION_ID",
        help="activate a new tenant vault key without re-encrypting historical records",
    )
    asyncio.run(_run(parser.parse_args().activate_tenant_key))


if __name__ == "__main__":
    main()
