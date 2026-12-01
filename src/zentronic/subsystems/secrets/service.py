"""Authorization-aware encrypted secret persistence and key rotation."""

from dataclasses import dataclass
import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import SecretRecord
from zentronic.infrastructure.secrets.interfaces import SecretEncryption
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService


@dataclass(frozen=True, slots=True)
class SecretProjection:
    """Safe secret metadata projection; plaintext and ciphertext are never included.

    Attributes:
        id: Organization-scoped secret identifier.
        name: Secret's registered name.
        version: Version of the secret record, advanced by updates and key rotation.

    """

    id: UUID
    name: str
    version: int


_SECRET_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$")


class SecretService:
    """Persist ciphertext only and authorize every secret operation.

    The caller owns the database transaction. Secret operations add their audit
    records to that transaction. A caller that handles a denied operation must
    decide whether to commit its denial audit entry.

    """

    def __init__(
        self,
        encryption: SecretEncryption,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
    ) -> None:
        """Bind encryption, authorization, and auditing for organization secrets.

        Args:
            encryption: Provider configured with active and required historical keys.
            authorization: Service enforcing organization-scoped secret permissions.
            audit: Audit writer participating in secret transactions.

        """

        self._encryption = encryption
        self._authorization = authorization
        self._audit = audit

    @staticmethod
    def _context(organization_id: UUID, secret_id: UUID) -> bytes:
        """Bind ciphertext to the exact tenant and secret record."""
        return f"zentronic:secret:{organization_id}:{secret_id}".encode("ascii")

    async def _record_denial(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        action: str,
        request_id: str | None = None,
    ) -> None:
        """Record a tenant-scoped secret access denial without exposing resource details."""
        await self._audit.record(
            session,
            action=f"secret.{action}",
            outcome="denied",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
            request_id=request_id,
        )

    async def _authorize(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        action: str,
        resource_id: str | None = None,
        request_id: str | None = None,
    ) -> None:
        """Enforce secret authorization and persist denials in the caller transaction."""
        try:
            await self._authorization.authorize(
                session,
                principal,
                action=action,
                resource_type="secret",
                resource_id=resource_id,
            )
        except AuthorizationDenied:
            await self._record_denial(session, principal, action=action, request_id=request_id)
            raise

    async def create(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        name: str,
        value: bytes,
        request_id: str | None = None,
    ) -> SecretProjection:
        """Create a new encrypted secret after an explicit authorization decision.

        Args:
            session: Active session in the caller's transaction.
            principal: User whose account will own the secret within the tenant.
            name: Unique secret name within the owner's tenant account.
            value: Secret bytes to encrypt. Never include them in telemetry.
            request_id: Optional correlation ID for audit records.

        Returns:
            Metadata for the new version, excluding secret material.

        Raises:
            AuthorizationDenied: If the principal cannot create organization secrets.
            ValueError: If the name or value is invalid, or the name is already in use.

        """
        if not _SECRET_NAME.fullmatch(name):
            raise ValueError("Secret name contains unsupported characters")
        if not value or len(value) > 1_048_576:
            raise ValueError("Secret value must contain between 1 byte and 1 MiB")
        await self._authorize(session, principal, action="create", request_id=request_id)
        secret_id = uuid4()
        record = await session.scalar(
            insert(SecretRecord)
            .values(
                id=secret_id,
                organization_id=principal.organization_id,
                name=name,
                ciphertext=self._encryption.encrypt(
                    value, context=self._context(principal.organization_id, secret_id)
                ),
                version=1,
                created_by=principal.user_id,
            )
            .on_conflict_do_nothing(constraint="uq_platform_secrets_account_name")
            .returning(SecretRecord)
        )
        if record is None:
            raise ValueError("Secret name already exists for this account")
        await self._audit.record(
            session,
            action="secret.created",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
            request_id=request_id,
        )
        return SecretProjection(id=record.id, name=record.name, version=record.version)

    async def read(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        secret_id: UUID,
        request_id: str | None = None,
    ) -> tuple[SecretProjection, bytes]:
        """Authorize and decrypt one secret; plaintext is returned only to the caller.

        Args:
            session: Active session for the read and its audit record.
            principal: User requesting access within their organization.
            secret_id: Identifier of the active secret.
            request_id: Optional correlation ID for audit records.

        Returns:
            Safe metadata and plaintext bytes. Protect the plaintext from storage and logging.

        Raises:
            AuthorizationDenied: If the principal cannot read the secret.
            KeyError: If the secret is absent from the principal's tenant account.
            ValueError: If the encryption provider rejects the stored ciphertext.

        """
        record = await session.scalar(
            select(SecretRecord).where(
                SecretRecord.id == secret_id,
                SecretRecord.organization_id == principal.organization_id,
                SecretRecord.created_by == principal.user_id,
                SecretRecord.deleted_at.is_(None),
            )
        )
        if record is None:
            await self._record_denial(session, principal, action="read", request_id=request_id)
            raise KeyError("Secret not found")
        await self._authorize(
            session,
            principal,
            action="read",
            resource_id=str(secret_id),
            request_id=request_id,
        )
        try:
            value = self._encryption.decrypt(
                record.ciphertext,
                context=self._context(principal.organization_id, secret_id),
            )
        except ValueError:
            await self._audit.record(
                session,
                action="secret.decrypt",
                outcome="failure",
                organization_id=principal.organization_id,
                principal_id=principal.user_id,
                request_id=request_id,
            )
            raise
        await self._audit.record(
            session,
            action="secret.read",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
            request_id=request_id,
        )
        return SecretProjection(id=record.id, name=record.name, version=record.version), value

    async def update(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        secret_id: UUID,
        value: bytes,
        request_id: str | None = None,
    ) -> SecretProjection:
        """Replace secret material and increment its metadata version.

        The record is locked until the caller's transaction ends, serializing updates.

        Args:
            session: Active session in the caller's transaction.
            principal: User requesting the update within their organization.
            secret_id: Identifier of the active secret.
            value: Replacement plaintext bytes.
            request_id: Optional correlation ID for audit records.

        Returns:
            Safe metadata for the new version.

        Raises:
            AuthorizationDenied: If the principal cannot update the secret.
            KeyError: If the secret is absent from the principal's tenant account.
            ValueError: If the replacement value is empty or larger than 1 MiB.

        """
        if not value or len(value) > 1_048_576:
            raise ValueError("Secret value must contain between 1 byte and 1 MiB")
        record = await session.scalar(
            select(SecretRecord)
            .where(
                SecretRecord.id == secret_id,
                SecretRecord.organization_id == principal.organization_id,
                SecretRecord.created_by == principal.user_id,
                SecretRecord.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if record is None:
            await self._record_denial(session, principal, action="update", request_id=request_id)
            raise KeyError("Secret not found")
        await self._authorize(
            session,
            principal,
            action="update",
            resource_id=str(secret_id),
            request_id=request_id,
        )
        record.ciphertext = self._encryption.encrypt(
            value, context=self._context(principal.organization_id, secret_id)
        )
        record.version += 1
        record.updated_at = datetime.now(UTC)
        await self._audit.record(
            session,
            action="secret.updated",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
            request_id=request_id,
        )
        return SecretProjection(id=record.id, name=record.name, version=record.version)

    async def delete(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        secret_id: UUID,
        request_id: str | None = None,
    ) -> None:
        """Soft-delete a secret after authorization while preserving auditability.

        Clear current ciphertext while retaining the record, and audit the deletion
        in the caller's transaction.

        Args:
            session: Active session in the caller's deletion transaction.
            principal: User requesting deletion within their organization.
            secret_id: Identifier of the active secret.
            request_id: Optional correlation ID for audit records.

        Raises:
            AuthorizationDenied: If the principal cannot delete the secret.
            KeyError: If the secret is absent from the principal's tenant account.

        """
        record = await session.scalar(
            select(SecretRecord)
            .where(
                SecretRecord.id == secret_id,
                SecretRecord.organization_id == principal.organization_id,
                SecretRecord.created_by == principal.user_id,
                SecretRecord.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if record is None:
            await self._record_denial(session, principal, action="delete", request_id=request_id)
            raise KeyError("Secret not found")
        await self._authorize(
            session,
            principal,
            action="delete",
            resource_id=str(secret_id),
            request_id=request_id,
        )
        record.deleted_at = datetime.now(UTC)
        record.ciphertext = b""
        record.version += 1
        await self._audit.record(
            session,
            action="secret.deleted",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
            request_id=request_id,
        )

    async def rotate_encryption_batch(
        self,
        session: AsyncSession,
        *,
        after_id: UUID | None = None,
        limit: int = 100,
    ) -> tuple[int, UUID | None]:
        """Re-encrypt a bounded batch with the active key; old keys must remain loaded.

        Call from trusted maintenance. Locks are held until the caller commits or
        rolls back. Rows locked by another transaction are skipped.

        Args:
            session: Active session in the caller's rotation transaction.
            after_id: Exclusive cursor for the next batch, or None to start a scan.
            limit: Maximum number of active records to examine.

        Returns:
            Number of records changed and the final examined ID, if a row was examined.

        Raises:
            ValueError: If the limit is invalid or a selected ciphertext cannot be opened.

        """
        if not 1 <= limit <= 1000:
            raise ValueError("Rotation batch size must be between 1 and 1000")
        query = select(SecretRecord).where(SecretRecord.deleted_at.is_(None))
        if after_id is not None:
            query = query.where(SecretRecord.id > after_id)
        records = list(
            (
                await session.scalars(
                    query.order_by(SecretRecord.id).with_for_update(skip_locked=True).limit(limit)
                )
            ).all()
        )
        rotated = 0
        for record in records:
            key_id = self._encryption.ciphertext_key_id(record.ciphertext)
            if key_id == self._encryption.active_key_id:
                continue
            record.ciphertext = self._encryption.reencrypt(
                record.ciphertext,
                context=self._context(record.organization_id, record.id),
            )
            record.version += 1
            record.updated_at = datetime.now(UTC)
            rotated += 1
        if rotated:
            await self._audit.record(
                session,
                action="secret.encryption_key_rotated",
                outcome="success",
                detail=f"rotated_records={rotated}",
            )
        return rotated, (records[-1].id if records else None)
