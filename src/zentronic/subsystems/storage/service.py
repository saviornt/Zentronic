"""Authorization-aware artifact metadata and streaming storage service."""

import re
from collections.abc import AsyncIterable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import ArtifactRecord, ArtifactVersion
from zentronic.infrastructure.storage.interfaces import ArtifactStorage
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService

_MEDIA_TYPE = re.compile(r"^[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+$")


class ArtifactService:
    """Keep artifact bytes outside PostgreSQL and authorize all metadata operations.

    The caller owns the database transaction. Object storage operates outside
    it. Upload methods remove newly stored bytes if persistence or auditing
    fails before returning. A later rollback requires separate storage cleanup.

    """

    def __init__(
        self,
        storage: ArtifactStorage,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
    ) -> None:
        """Bind artifact storage, authorization, and auditing for artifact operations.

        Args:
            storage: Adapter owning physical artifact bytes.
            authorization: Service enforcing organization-scoped artifact permissions.
            audit: Audit writer participating in metadata transactions.

        """

        self._storage = storage
        self._authorization = authorization
        self._audit = audit

    async def create(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        name: str,
        chunks: AsyncIterable[bytes],
        media_type: str,
    ) -> tuple[ArtifactRecord, ArtifactVersion]:
        """Stream a new artifact and persist immutable metadata for version one.

        Args:
            session: Active session for metadata and audit writes.
            principal: User whose organization and identity own the artifact.
            name: Display name.
            chunks: Stream of artifact bytes.
            media_type: Content type to store in version metadata.

        Returns:
            The artifact and first version records.

        Raises:
            AuthorizationDenied: If creation is denied.
            ValueError: If the name or media type is invalid.

        """
        if not name or len(name) > 255 or any(ord(char) < 32 for char in name):
            raise ValueError("Invalid artifact name")
        if not _MEDIA_TYPE.fullmatch(media_type):
            raise ValueError("Invalid media type")
        await self._authorization.authorize(
            session, principal, action="create", resource_type="artifact"
        )
        artifact_id, storage_key = uuid4(), uuid4()
        digest, size = await self._storage.put_stream(str(storage_key), chunks)
        artifact = ArtifactRecord(
            id=artifact_id,
            organization_id=principal.organization_id,
            owner_id=principal.user_id,
            name=name,
        )
        version = ArtifactVersion(
            artifact_id=artifact_id,
            version_number=1,
            storage_key=storage_key,
            sha256=digest,
            size_bytes=size,
            media_type=media_type,
        )
        try:
            session.add_all((artifact, version))
            await session.flush()
            await self._audit.record(
                session,
                action="artifact.created",
                outcome="success",
                organization_id=principal.organization_id,
                principal_id=principal.user_id,
            )
        except BaseException:
            await self._storage.delete(str(storage_key))
            raise
        return artifact, version

    async def add_version(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        artifact_id: UUID,
        chunks: AsyncIterable[bytes],
        media_type: str,
    ) -> ArtifactVersion:
        """Append an immutable version without overwriting previously stored bytes.

        The artifact row is locked while assigning a version number. Storage errors
        propagate to the caller.

        Args:
            session: Active session for version and audit writes.
            principal: User requesting the update in their organization.
            artifact_id: Artifact that will own the new version.
            chunks: Stream of replacement content.
            media_type: Content type to store in version metadata.

        Returns:
            The newly persisted immutable version record.

        Raises:
            AuthorizationDenied: If the principal cannot update the artifact.
            KeyError: If the artifact is not available in the principal's organization.
            ValueError: If the media type is invalid.

        """
        if not _MEDIA_TYPE.fullmatch(media_type):
            raise ValueError("Invalid media type")
        artifact = await session.scalar(
            select(ArtifactRecord)
            .where(
                ArtifactRecord.id == artifact_id,
                ArtifactRecord.organization_id == principal.organization_id,
                ArtifactRecord.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if artifact is None:
            raise KeyError("Artifact not found")
        await self._authorization.authorize(
            session,
            principal,
            action="update",
            resource_type="artifact",
            resource_id=str(artifact_id),
        )
        current_version = await session.scalar(
            select(func.max(ArtifactVersion.version_number)).where(
                ArtifactVersion.artifact_id == artifact_id
            )
        )
        storage_key = uuid4()
        digest, size = await self._storage.put_stream(str(storage_key), chunks)
        version = ArtifactVersion(
            artifact_id=artifact_id,
            version_number=(current_version or 0) + 1,
            storage_key=storage_key,
            sha256=digest,
            size_bytes=size,
            media_type=media_type,
        )
        try:
            session.add(version)
            await session.flush()
            await self._audit.record(
                session,
                action="artifact.version_created",
                outcome="success",
                organization_id=principal.organization_id,
                principal_id=principal.user_id,
            )
        except BaseException:
            await self._storage.delete(str(storage_key))
            raise
        return version

    async def latest_version(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        artifact_id: UUID,
    ) -> tuple[ArtifactRecord, ArtifactVersion]:
        """Authorize and return the latest version metadata.

        Args:
            session: Active session for the lookup and read audit.
            principal: User requesting access within their organization.
            artifact_id: Artifact whose current version is requested.

        Returns:
            The artifact record and latest version metadata.

        Raises:
            AuthorizationDenied: If the principal cannot read the artifact.
            KeyError: If the artifact or its latest version is unavailable.

        """
        artifact = await session.scalar(
            select(ArtifactRecord).where(
                ArtifactRecord.id == artifact_id,
                ArtifactRecord.organization_id == principal.organization_id,
                ArtifactRecord.deleted_at.is_(None),
            )
        )
        if artifact is None:
            raise KeyError("Artifact not found")
        await self._authorization.authorize(
            session,
            principal,
            action="read",
            resource_type="artifact",
            resource_id=str(artifact_id),
        )
        version = await session.scalar(
            select(ArtifactVersion)
            .where(ArtifactVersion.artifact_id == artifact_id)
            .order_by(ArtifactVersion.version_number.desc())
            .limit(1)
        )
        if version is None:
            raise KeyError("Artifact version not found")
        await self._audit.record(
            session,
            action="artifact.read",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return artifact, version

    async def purge_deleted(
        self,
        session: AsyncSession,
        *,
        deleted_before: datetime,
        limit: int = 100,
    ) -> int:
        """Permanently remove expired soft-deleted artifact bytes and metadata.

        Locks eligible records and skips rows being handled by another transaction.
        Physical deletion precedes the database commit and cannot be rolled back.

        Args:
            session: Active session for retention and audit writes.
            deleted_before: Exclusive timezone-aware cutoff.
            limit: Maximum number of artifacts to purge.

        Returns:
            Number of artifacts purged by this batch.

        Raises:
            ValueError: If the cutoff is naive or the batch limit is outside 1 through 1000.

        """
        if deleted_before.tzinfo is None or not 1 <= limit <= 1000:
            raise ValueError("A timezone-aware cutoff and bounded limit are required")
        artifacts = list(
            (
                await session.scalars(
                    select(ArtifactRecord)
                    .where(ArtifactRecord.deleted_at < deleted_before)
                    .order_by(ArtifactRecord.deleted_at)
                    .with_for_update(skip_locked=True)
                    .limit(limit)
                )
            ).all()
        )
        if not artifacts:
            return 0
        artifact_ids = [artifact.id for artifact in artifacts]
        versions = list(
            (
                await session.scalars(
                    select(ArtifactVersion).where(ArtifactVersion.artifact_id.in_(artifact_ids))
                )
            ).all()
        )
        for version in versions:
            await self._storage.delete(str(version.storage_key))
        for artifact in artifacts:
            await self._audit.record(
                session,
                action="artifact.purged",
                outcome="success",
                organization_id=artifact.organization_id,
            )
            await session.delete(artifact)
        await session.flush()
        return len(artifacts)

    async def delete(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        artifact_id: UUID,
    ) -> None:
        """Soft-delete an artifact; physical bytes remain for retention cleanup.

        Args:
            session: Active session for metadata and audit writes.
            principal: User requesting deletion within their organization.
            artifact_id: Artifact to hide from active views.

        Raises:
            AuthorizationDenied: If the principal cannot delete the artifact.
            KeyError: If the artifact is not available in the principal's organization.

        """
        artifact = await session.scalar(
            select(ArtifactRecord)
            .where(
                ArtifactRecord.id == artifact_id,
                ArtifactRecord.organization_id == principal.organization_id,
                ArtifactRecord.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if artifact is None:
            raise KeyError("Artifact not found")
        await self._authorization.authorize(
            session,
            principal,
            action="delete",
            resource_type="artifact",
            resource_id=str(artifact_id),
        )
        artifact.deleted_at = datetime.now(UTC)
        await self._audit.record(
            session,
            action="artifact.deleted",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
