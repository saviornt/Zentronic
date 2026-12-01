"""Tenant-scoped key custody for the local secret vault."""

import base64
from datetime import UTC, datetime
import os
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import TenantSecretKey
from zentronic.infrastructure.secrets.interfaces import SecretEncryption
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets


class TenantSecretKeys:
    """Keep random vault keys wrapped under externally managed encryption material.

    Every lookup is bound to the verified organization. The caller owns the
    transaction and authorization. Unwrapped keys are never stored or cached.
    """

    def __init__(self, wrapping: SecretEncryption) -> None:
        """Bind the wrapping provider and its historical keyring.

        Args:
            wrapping: Provider with active wrapping and historical decryption keys.

        """
        self._wrapping = wrapping

    @staticmethod
    def _wrap_context(organization_id: UUID, key_id: UUID) -> bytes:
        return b"zentronic:tenant-vault-key:v1:" + organization_id.bytes + key_id.bytes

    @staticmethod
    def secret_context(organization_id: UUID, secret_id: UUID, key_id: UUID) -> bytes:
        """Bind new vault ciphertext to purpose, organization, record, and key.

        Args:
            organization_id: Tenant owning the ciphertext.
            secret_id: Exact vault record using the key.
            key_id: Tenant data-key identifier stored with the ciphertext.

        Returns:
            Associated data for secret encryption and decryption.

        """
        return (
            b"zentronic:tenant-vault-secret:v1:"
            + organization_id.bytes
            + secret_id.bytes
            + key_id.bytes
        )

    async def get(
        self, session: AsyncSession, organization_id: UUID, key_id: UUID
    ) -> TenantSecretKey:
        """Resolve historical or active key material by exact tenant and identifier.

        Args:
            session: Caller-owned transaction.
            organization_id: Verified tenant that owns the secret.
            key_id: Identifier recorded with the ciphertext.

        Returns:
            Wrapped key record for this tenant.

        Raises:
            ValueError: If the key is unavailable in the owning tenant.

        """
        key = await session.scalar(
            select(TenantSecretKey).where(
                TenantSecretKey.id == key_id,
                TenantSecretKey.organization_id == organization_id,
            )
        )
        if key is None:
            raise ValueError("Tenant key is unavailable; restore the required key")
        return key

    async def active(self, session: AsyncSession, organization_id: UUID) -> TenantSecretKey:
        """Lock the current tenant key, creating it once if this is the first write.

        Args:
            session: Active caller-owned write transaction.
            organization_id: Tenant authorized for secret writes.

        Returns:
            The active key, locked until the transaction ends.

        """
        query = (
            select(TenantSecretKey)
            .where(
                TenantSecretKey.organization_id == organization_id,
                TenantSecretKey.retired_at.is_(None),
            )
            .with_for_update()
        )
        while True:
            current = await session.scalar(query)
            if current is not None:
                return current
            key_id = uuid4()
            candidate = await session.scalar(
                insert(TenantSecretKey)
                .values(
                    id=key_id,
                    organization_id=organization_id,
                    wrapped_key=self._wrapping.encrypt(
                        os.urandom(32), context=self._wrap_context(organization_id, key_id)
                    ),
                )
                .on_conflict_do_nothing(
                    index_elements=[TenantSecretKey.organization_id],
                    index_where=TenantSecretKey.retired_at.is_(None),
                )
                .returning(TenantSecretKey)
            )
            if candidate is not None:
                return candidate

    def cipher(self, key: TenantSecretKey) -> SecretEncryption:
        """Open a short-lived data cipher for one trusted wrapped key record.

        Args:
            key: Wrapped record already checked against its tenant.

        Returns:
            AES-256-GCM provider for the selected data key.

        """
        raw = self._wrapping.decrypt(
            key.wrapped_key, context=self._wrap_context(key.organization_id, key.id)
        )
        return LocalEncryptedSecrets(
            base64.urlsafe_b64encode(raw).decode("ascii"), key_id=key.id.hex
        )

    def rewrap(self, key: TenantSecretKey) -> bool:
        """Move an active locked key to the configured wrapping key version.

        Args:
            key: Locked record owned by the current encryption transaction.

        Returns:
            True if the wrapping envelope changed.

        """
        if self._wrapping.ciphertext_key_id(key.wrapped_key) == self._wrapping.active_key_id:
            return False
        key.wrapped_key = self._wrapping.reencrypt(
            key.wrapped_key, context=self._wrap_context(key.organization_id, key.id)
        )
        return True

    async def rotate(self, session: AsyncSession, organization_id: UUID) -> UUID:
        """Activate a new key while retaining the previous key for historical reads.

        Args:
            session: Privileged caller's transaction for activation.
            organization_id: Tenant approved for rotation.

        Returns:
            Identifier of the newly activated key.

        """
        previous = await self.active(session, organization_id)
        previous.retired_at = datetime.now(UTC)
        await session.flush()
        return (await self.active(session, organization_id)).id
