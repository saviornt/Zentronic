"""Seed and verify synthetic reference deployment recovery material."""

import argparse
import asyncio
import hashlib
from secrets import token_urlsafe
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Organization, User
from zentronic.infrastructure.database.models_security import (
    ArtifactRecord,
    ArtifactVersion,
    SecretRecord,
)
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.security.mfa import totp_code
from zentronic.infrastructure.security.passwords import hash_password
from zentronic.infrastructure.storage.filesystem import FilesystemStorage

from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.identity.security import MFAService
from zentronic.subsystems.secrets.tenant_keys import TenantSecretKeys

ORG_ID = UUID("c885656d-42fc-4dce-b2b7-29baeb3396a5")
USER_ID = UUID("3585aae5-930a-473d-b0e8-c4b58813e36f")
ARTIFACT_ID = UUID("d92de68b-6ba0-48d5-879d-a38fa61b8bae")
VERSION_ID = UUID("d1b18944-05ef-428f-839e-10280034c2a8")
STORAGE_KEY = UUID("b199db4e-5228-4eec-aefb-ae78c7cb0d61")
SECRET_ID = UUID("17d27a74-a31b-43e6-9a68-6e869a99fcfa")
MARKER = b"synthetic reference recovery marker"
CONTEXT = f"zentronic:secret:{ORG_ID}:{SECRET_ID}".encode("ascii")


async def _run(mode: str, storage_root: Path, key_file: Path, key_id: str, totp_seed: Path) -> None:
    """Seed or verify synthetic recovery material in a disposable environment.

    Verification rolls back the MFA confirmation savepoint. The storage and
    seed-file writes during seeding are external to the database transaction.

    Args:
        mode: Seed new fixture data or verify restored fixture data.
        storage_root: Artifact storage directory for the drill.
        key_file: File containing the recovery encryption key.
        key_id: Identifier of that encryption key.
        totp_seed: File for the synthetic authenticator seed.

    Raises:
        RuntimeError: If restored records or artifact and secret contents mismatch.
        ValueError: If encryption configuration or authentication is invalid.
        OSError: If required files cannot be read or written.
    """
    encryption = LocalEncryptedSecrets(key_file.read_text().strip(), key_id=key_id)
    storage = FilesystemStorage(storage_root)
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            if mode == "seed":
                session.add_all(
                    (
                        Organization(id=ORG_ID, name="Reference artifact and secret recovery"),
                        User(
                            id=USER_ID,
                            email="recovery-fixture@example.invalid",
                            password_hash=hash_password(token_urlsafe(32)),
                            is_active=False,
                        ),
                    )
                )
                await session.flush()
                digest = await storage.put(str(STORAGE_KEY), MARKER)
                session.add(
                    ArtifactRecord(
                        id=ARTIFACT_ID,
                        organization_id=ORG_ID,
                        owner_id=USER_ID,
                        name="Reference recovery object",
                    )
                )
                await session.flush()
                session.add_all(
                    (
                        ArtifactVersion(
                            id=VERSION_ID,
                            artifact_id=ARTIFACT_ID,
                            version_number=1,
                            storage_key=STORAGE_KEY,
                            sha256=digest,
                            size_bytes=len(MARKER),
                            media_type="application/octet-stream",
                        ),
                        SecretRecord(
                            id=SECRET_ID,
                            organization_id=ORG_ID,
                            created_by=USER_ID,
                            name="reference-recovery",
                            ciphertext=encryption.encrypt(MARKER, context=CONTEXT),
                        ),
                    )
                )
                factor = await MFAService(encryption).begin_totp_enrollment(
                    session, user_id=USER_ID
                )
                totp_seed.write_text(factor, encoding="ascii")
                await AuditService().record(
                    session,
                    action="reference.recovery.seeded",
                    outcome="success",
                    organization_id=ORG_ID,
                )
                return

            version = await session.get(ArtifactVersion, VERSION_ID)
            secret = await session.get(SecretRecord, SECRET_ID)
            if version is None or secret is None:
                raise RuntimeError("Restored database does not contain both reference records")
            payload = b"".join(
                [chunk async for chunk in storage.get_stream(str(version.storage_key))]
            )
            if (
                payload != MARKER
                or len(payload) != version.size_bytes
                or hashlib.sha256(payload).hexdigest() != version.sha256
            ):
                raise RuntimeError("Restored artifact bytes do not match their database metadata")
            if secret.tenant_key_id is None:
                plaintext = encryption.decrypt(secret.ciphertext, context=CONTEXT)
            else:
                keys = TenantSecretKeys(encryption)
                key = await keys.get(session, secret.organization_id, secret.tenant_key_id)
                plaintext = keys.cipher(key).decrypt(
                    secret.ciphertext,
                    context=keys.secret_context(secret.organization_id, secret.id, key.id),
                )
            if plaintext != MARKER:
                raise RuntimeError("Restored key does not recover the database secret")
            # Keep the recovered factor pending so the same authenticator can
            # prove recovery both before and after key rotation.
            async with session.begin_nested() as proof:
                await MFAService(encryption).confirm_totp_enrollment(
                    session,
                    user_id=USER_ID,
                    code=totp_code(totp_seed.read_text(encoding="ascii")),
                )
                await proof.rollback()
    finally:
        await engine.dispose()


def main() -> None:
    """Run the requested fixture operation against a disposable drill database."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("seed", "verify"))
    parser.add_argument("storage_root", type=Path)
    parser.add_argument("key_file", type=Path)
    parser.add_argument("key_id")
    parser.add_argument("totp_seed", type=Path)
    args = parser.parse_args()
    asyncio.run(_run(args.mode, args.storage_root, args.key_file, args.key_id, args.totp_seed))


if __name__ == "__main__":
    main()
