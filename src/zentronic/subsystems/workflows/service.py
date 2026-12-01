"""Authorized Workflow definition registry and immutable publication service."""

from dataclasses import dataclass
import hashlib
import json
import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_workflows import (
    WorkflowRecord,
    WorkflowShareRecord,
    WorkflowVersionRecord,
)
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.identity.service import IdentityService
from zentronic.subsystems.workflows.definitions import WorkflowDefinitionDocument
from zentronic.subsystems.workflows.handlers import WorkflowTaskHandlerRegistry
from zentronic.subsystems.workflows.validation import WorkflowDefinitionValidator


_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True, slots=True)
class WorkflowProjection:
    """Tenant-scoped workflow metadata without exposing persistence models.

    Attributes:
        workflow_id: Stable workflow identity.
        organization_id: Tenant that owns the workflow.
        name: Human-readable workflow name.
        slug: Account-unique workflow key within the tenant.
        description: Human-readable workflow description.
        created_at: Creation timestamp.
        archived_at: Archive timestamp, when the workflow is archived.

    """

    workflow_id: UUID
    organization_id: UUID
    name: str
    slug: str
    description: str
    created_at: datetime
    archived_at: datetime | None


@dataclass(frozen=True, slots=True)
class WorkflowVersionProjection:
    """Immutable workflow version metadata without exposing mutable ORM entities.

    Attributes:
        version_id: Stable identity of the immutable version record.
        workflow_id: Workflow that owns this version.
        version_number: Monotonically increasing version number within the workflow.
        definition_hash: SHA-256 digest of the canonical definition document.
        created_at: Draft creation timestamp.
        published_at: Publication timestamp, or None while the version is a draft.

    """

    version_id: UUID
    workflow_id: UUID
    version_number: int
    definition_hash: str
    created_at: datetime
    published_at: datetime | None


class WorkflowRegistryService:
    """Create tenant-owned workflows and publish validated immutable versions."""

    def __init__(
        self,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
        validator: WorkflowDefinitionValidator | None = None,
        handler_registry: WorkflowTaskHandlerRegistry | None = None,
    ) -> None:
        """Initialize the registry with authorization, audit, and validation owners.

        Args:
            authorization: Persistent authorization service for workflow operations.
            audit: Audit service that writes within the caller's transaction.
            validator: Optional canonical workflow-definition validator.
            handler_registry: Optional allow-list used to validate executable task types.

        """
        self._authorization = authorization
        self._audit = audit
        self._identity = IdentityService()
        self._validator = validator or WorkflowDefinitionValidator()
        self._handler_registry = handler_registry or WorkflowTaskHandlerRegistry()

    @staticmethod
    def _workflow_projection(workflow: WorkflowRecord) -> WorkflowProjection:
        """Map a workflow row to a stable application-service projection.

        Args:
            workflow: Tenant-scoped workflow persistence record.

        Returns:
            Safe workflow metadata without exposing the ORM entity.

        """
        return WorkflowProjection(
            workflow_id=workflow.id,
            organization_id=workflow.organization_id,
            name=workflow.name,
            slug=workflow.slug,
            description=workflow.description,
            created_at=workflow.created_at,
            archived_at=workflow.archived_at,
        )

    @staticmethod
    def _version_projection(version: WorkflowVersionRecord) -> WorkflowVersionProjection:
        """Map a version row to a stable application-service projection.

        Args:
            version: Immutable workflow version persistence record.

        Returns:
            Safe version metadata without exposing the ORM entity.

        """
        return WorkflowVersionProjection(
            version_id=version.id,
            workflow_id=version.workflow_id,
            version_number=version.version_number,
            definition_hash=version.definition_hash,
            created_at=version.created_at,
            published_at=version.published_at,
        )

    @staticmethod
    def _canonical_definition(
        definition: WorkflowDefinitionDocument,
    ) -> tuple[dict[str, object], str]:
        """Serialize a workflow definition canonically and calculate its SHA-256 digest.

        Args:
            definition: Validated workflow definition document.

        Returns:
            A tuple containing the JSON-compatible document and its SHA-256 digest.

        """
        document = definition.model_dump(mode="json")
        canonical = json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        return document, hashlib.sha256(canonical).hexdigest()

    async def create_workflow(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        name: str,
        slug: str,
        description: str = "",
    ) -> WorkflowProjection:
        """Create an account-private workflow identity and audit the change.

        Args:
            session: Active database session; transaction ownership remains with caller.
            principal: Authenticated principal whose organization owns the workflow.
            name: Human-readable workflow name.
            slug: Lowercase, hyphen-separated account-unique workflow key.
            description: Optional human-readable description.

        Returns:
            Safe projection of the created workflow identity.

        Raises:
            AuthorizationDenied: If the principal cannot create workflows.
            ValueError: If the name, slug, or description is invalid or the slug exists.

        """
        if not name or name != name.strip() or len(name) > 160:
            raise ValueError("Workflow name must be 1-160 trimmed characters")
        if not _SLUG.fullmatch(slug) or len(slug) > 160:
            raise ValueError(
                "Workflow slug must be lowercase alphanumeric words separated by hyphens"
            )
        if len(description) > 2000:
            raise ValueError("Workflow description exceeds 2000 characters")

        await self._authorization.authorize(
            session,
            principal,
            action="create",
            resource_type="workflow",
        )
        duplicate = await session.scalar(
            select(WorkflowRecord.id).where(
                WorkflowRecord.organization_id == principal.organization_id,
                WorkflowRecord.created_by_user_id == principal.user_id,
                WorkflowRecord.slug == slug,
            )
        )
        if duplicate is not None:
            raise ValueError("Workflow slug already exists for this account")

        workflow = WorkflowRecord(
            organization_id=principal.organization_id,
            name=name,
            slug=slug,
            description=description,
            created_by_user_id=principal.user_id,
        )
        session.add(workflow)
        await session.flush()
        await self._audit.record(
            session,
            action="workflow.created",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._workflow_projection(workflow)

    async def create_version(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        workflow_id: UUID,
        definition: WorkflowDefinitionDocument,
    ) -> WorkflowVersionProjection:
        """Create the next draft version under a tenant lock and audit the change.

        Args:
            session: Active database session; transaction ownership remains with caller.
            principal: Authenticated principal authorized to update the workflow.
            workflow_id: Workflow receiving the new version.
            definition: Canonical definition document to validate and persist.

        Returns:
            Projection of the newly created immutable-version identity.

        Raises:
            AuthorizationDenied: If the principal cannot update the workflow.
            KeyError: If the workflow is unavailable in the principal's organization.
            ValueError: If the definition graph or handler contracts are invalid.

        """
        await self._authorization.authorize(
            session,
            principal,
            action="update",
            resource_type="workflow",
            resource_id=str(workflow_id),
        )
        workflow = await session.scalar(
            select(WorkflowRecord)
            .where(
                WorkflowRecord.id == workflow_id,
                WorkflowRecord.organization_id == principal.organization_id,
                WorkflowRecord.created_by_user_id == principal.user_id,
                WorkflowRecord.archived_at.is_(None),
            )
            .with_for_update()
        )
        if workflow is None:
            raise KeyError("Workflow not found")

        self._validator.validate(definition)
        document, definition_hash = self._canonical_definition(definition)
        latest_version = await session.scalar(
            select(func.max(WorkflowVersionRecord.version_number)).where(
                WorkflowVersionRecord.workflow_id == workflow.id
            )
        )
        version = WorkflowVersionRecord(
            workflow_id=workflow.id,
            version_number=(latest_version or 0) + 1,
            definition=document,
            definition_hash=definition_hash,
            created_by_user_id=principal.user_id,
        )
        session.add(version)
        await session.flush()
        await self._audit.record(
            session,
            action="workflow.version.created",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._version_projection(version)

    async def publish_version(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        workflow_id: UUID,
        version_id: UUID,
    ) -> WorkflowVersionProjection:
        """Validate and publish a draft version; the database freezes it on commit.

        Args:
            session: Active database session; transaction ownership remains with caller.
            principal: Authenticated principal authorized to publish the workflow.
            workflow_id: Workflow that owns the draft version.
            version_id: Draft version to validate and publish.

        Returns:
            Projection of the published immutable version.

        Raises:
            AuthorizationDenied: If the principal cannot publish the workflow.
            KeyError: If the workflow or version is unavailable in the organization.
            ValueError: If the definition, handler registration, or digest is invalid.

        """
        await self._authorization.authorize(
            session,
            principal,
            action="publish",
            resource_type="workflow",
            resource_id=str(workflow_id),
        )
        workflow = await session.scalar(
            select(WorkflowRecord)
            .where(
                WorkflowRecord.id == workflow_id,
                WorkflowRecord.organization_id == principal.organization_id,
                WorkflowRecord.created_by_user_id == principal.user_id,
                WorkflowRecord.archived_at.is_(None),
            )
            .with_for_update()
        )
        if workflow is None:
            raise KeyError("Workflow not found")

        version = await session.scalar(
            select(WorkflowVersionRecord)
            .where(
                WorkflowVersionRecord.id == version_id,
                WorkflowVersionRecord.workflow_id == workflow.id,
            )
            .with_for_update()
        )
        if version is None:
            raise KeyError("Workflow version not found")
        if version.published_at is not None:
            return self._version_projection(version)

        definition = WorkflowDefinitionDocument.model_validate(version.definition)
        self._validator.validate(definition)
        await self._handler_registry.validate_definition(definition)
        _, expected_hash = self._canonical_definition(definition)
        if expected_hash != version.definition_hash:
            raise ValueError("Workflow version definition digest does not match its content")

        version.published_at = datetime.now(UTC)
        await session.flush()
        await self._audit.record(
            session,
            action="workflow.version.published",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._version_projection(version)

    async def share_execution(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        workflow_id: UUID,
        recipient_id: UUID,
        expires_at: datetime,
    ) -> UUID:
        """Grant a current tenant member expiring permission to invoke a Workflow.

        Args:
            session: Caller-owned transaction for the grant and audit.
            principal: Authenticated Workflow owner with execute permission.
            workflow_id: Workflow to share.
            recipient_id: Other tenant member receiving the share.
            expires_at: Future timezone-aware expiration.

        Returns:
            Share identifier for revocation.

        Raises:
            AuthorizationDenied: If the owner lacks execute permission.
            KeyError: If the Workflow or recipient is unavailable.
            ValueError: If the expiration or recipient is invalid.

        """
        if recipient_id == principal.user_id or (
            expires_at.utcoffset() is None or expires_at <= datetime.now(UTC)
        ):
            raise ValueError("Workflow share requires another account and a future expiry")
        await self._authorization.authorize(
            session,
            principal,
            action="execute",
            resource_type="workflow",
            resource_id=str(workflow_id),
        )
        await self._lock_owned_workflow(session, principal, workflow_id)
        member = await self._identity.membership_id(
            session, user_id=recipient_id, organization_id=principal.organization_id
        )
        if member is None:
            raise KeyError("Workflow share recipient not found")
        share = WorkflowShareRecord(
            organization_id=principal.organization_id,
            workflow_id=workflow_id,
            recipient_id=recipient_id,
            expires_at=expires_at,
        )
        try:
            async with session.begin_nested():
                session.add(share)
                await session.flush()
        except IntegrityError as exc:
            if "fk_workflow_share_tenant_recipient" not in str(exc.orig):
                raise
            raise KeyError("Workflow share recipient not found") from exc
        await self._audit.record(
            session,
            action="workflow.share_created",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return share.id

    async def revoke_execution_share(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        workflow_id: UUID,
        share_id: UUID,
    ) -> None:
        """Revoke a previously granted share as the owner in the caller transaction.

        Args:
            session: Transaction for revocation and audit.
            principal: Authenticated owner and current tenant member.
            workflow_id: Workflow belonging to the owner.
            share_id: Share identifier within the Workflow.

        Raises:
            KeyError: If the owner, Workflow or share is unavailable.

        """
        await self._lock_owned_workflow(session, principal, workflow_id)
        member = await self._identity.membership_id(
            session, user_id=principal.user_id, organization_id=principal.organization_id
        )
        share = await session.scalar(
            select(WorkflowShareRecord).where(
                WorkflowShareRecord.id == share_id,
                WorkflowShareRecord.organization_id == principal.organization_id,
                WorkflowShareRecord.workflow_id == workflow_id,
            )
        )
        if member is None or share is None:
            raise KeyError("Workflow share not found")
        await session.delete(share)
        await self._audit.record(
            session,
            action="workflow.share_revoked",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )

    @staticmethod
    async def _lock_owned_workflow(
        session: AsyncSession, principal: Principal, workflow_id: UUID
    ) -> None:
        owned_id = await session.scalar(
            select(WorkflowRecord.id)
            .where(
                WorkflowRecord.id == workflow_id,
                WorkflowRecord.organization_id == principal.organization_id,
                WorkflowRecord.created_by_user_id == principal.user_id,
                WorkflowRecord.archived_at.is_(None),
            )
            .with_for_update()
        )
        if owned_id is None:
            raise KeyError("Workflow not found")
