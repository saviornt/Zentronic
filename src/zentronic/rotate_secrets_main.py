"""Rotate persisted secret ciphertext to the configured active encryption key."""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.secrets.service import SecretService


async def _run() -> None:
    """Re-encrypt all active secret records in bounded committed batches."""
    settings = get_settings()
    if settings.secrets_master_key is None:
        raise RuntimeError("ZENTRONIC_SECRETS_MASTER_KEY is required")
    encryption = LocalEncryptedSecrets(
        settings.secrets_master_key.get_secret_value(),
        key_id=settings.secrets_master_key_id,
        decryption_keys={
            key_id: key.get_secret_value()
            for key_id, key in settings.secrets_decryption_keys.items()
        },
    )
    service = SecretService(
        encryption,
        PersistentAuthorizationService(),
        AuditService(),
    )
    engine = create_database_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    cursor = None
    total = 0
    try:
        while True:
            async with factory() as session, session.begin():
                rotated, cursor = await service.rotate_encryption_batch(
                    session, after_id=cursor, limit=100
                )
            total += rotated
            if cursor is None:
                break
    finally:
        await engine.dispose()
    print(f"Re-encrypted {total} secret record(s) with key ID {encryption.active_key_id}.")


def main() -> None:
    """Console entrypoint."""
    asyncio.run(_run())


if __name__ == "__main__":
    main()
