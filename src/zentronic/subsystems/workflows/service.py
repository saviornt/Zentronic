"""Authorized Workflow definition registry and immutable publication service."""

from dataclasses import dataclass
import hashlib
import json
import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_workflows import (
    WorkflowRecord,
    WorkflowVersionRecord,
)
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.workflows.definitions import WorkflowDefinitionDocument
from zentronic.subsystems.workflows.handlers import WorkflowTaskHandlerRegistry
from zentronic.subsystems.workflows.validation import WorkflowDefinitionValidator


_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True, slots=True)
class WorkflowProjection:
    """Tenant-scoped workflow metadata without exposing persistence models."""

    workflow_id: UUID
    organization_id: UUID
    name: str
    slug: str
    description: str
    created_at: datetime
    archived_at: datetime | None


@dataclass(frozen=True, slots=True)
class WorkflowVersionProjection:
    """Immutable workflow version metadata without exposing mutable ORM entities."""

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
        self._authorization = authorization
        self._audit = audit
        self._validator = validator or WorkflowDefinitionValidator()
        self._handler_registry = handler_registry or WorkflowTaskHandlerRegistry()

    @staticmethod
    def _workflow_projection(workflow: WorkflowRecord) -> WorkflowProjection:
        """Map a workflow row to a stable application-service projection."""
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
        """Map a version row to a stable application-service projection."""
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
        """Serialize the validated document canonically and return its SHA-256 digest."""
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
        """Create an organization-owned workflow identity and audit the change."""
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
                WorkflowRecord.slug == slug,
            )
        )
        if duplicate is not None:
            raise ValueError("Workflow slug already exists in this organization")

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
        """Create the next draft version under a tenant lock and audit the change."""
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
        """Validate and publish a draft version; the database freezes it on commit."""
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
