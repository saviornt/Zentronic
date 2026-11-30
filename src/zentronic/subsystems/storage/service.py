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
    """Keep artifact bytes outside PostgreSQL and authorize all metadata operations."""

    def __init__(
        self,
        storage: ArtifactStorage,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
    ) -> None:
        """Bind artifact storage, authorization, and auditing for artifact operations."""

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
        """Stream a new artifact and persist immutable metadata for version one."""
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
        """Append an immutable version without overwriting previously stored bytes."""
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
        """Authorize and return the latest version metadata."""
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
        """Permanently remove expired soft-deleted artifact bytes and metadata."""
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
        """Soft-delete an artifact; physical bytes remain for retention cleanup."""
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
