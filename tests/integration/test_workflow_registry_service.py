"""PostgreSQL acceptance for authorized Workflow registry and version publication."""

import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import (
    AuditEvent,
    Membership,
    Organization,
    User,
)
from zentronic.infrastructure.database.models_security import SubjectGrant
from zentronic.infrastructure.database.models_workflows import WorkflowVersionRecord
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.workflows.definitions import (
    WorkflowTaskDefinition,
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)
from zentronic.subsystems.workflows.handlers import (
    WorkflowTaskExecutionContext,
    WorkflowTaskHandlerRegistry,
    WorkflowTaskResult,
    WorkflowTaskValidationContext,
)
from zentronic.subsystems.workflows.service import WorkflowRegistryService
from zentronic.subsystems.workflows.validation import WorkflowDefinitionValidationError




class _TestWorkflowTaskHandler:
    """Explicit test double; never registered by production startup."""

    async def validate(self, task_definition: WorkflowTaskDefinition, context: WorkflowTaskValidationContext) -> None:
        return None

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        from zentronic.subsystems.workflows.handlers import WorkflowTaskResult

        return WorkflowTaskResult(output_data={})

    async def cancel(self, task_execution_id: UUID) -> None:
        return None

    async def recover(
        self, task_execution_id: UUID, context: WorkflowTaskExecutionContext
    ) -> WorkflowTaskResult | None:
        return None


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Workflow registry acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_registry_creates_validated_versions_and_publishes_immutably() -> None:
    """Workflow changes are tenant-authorized, audited, hashed, and published once."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-registry-{uuid4()}")
            user = User(
                email=f"workflow-registry-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user])
            await session.flush()
            session.add(Membership(organization_id=organization.id, user_id=user.id, role="admin"))
            session.add_all(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action=action,
                    resource_type="workflow",
                )
                for action in ("create", "update", "publish")
            )
            await session.flush()

            principal = Principal(user.id, organization.id)
            service = WorkflowRegistryService(
                PersistentAuthorizationService(),
                AuditService(),
                handler_registry=WorkflowTaskHandlerRegistry(
                    {
                        WorkflowTaskType.TRANSFORM: _TestWorkflowTaskHandler(),
                        WorkflowTaskType.APPROVAL: _TestWorkflowTaskHandler(),
                    }
                ),
            )
            workflow = await service.create_workflow(
                session,
                principal,
                name="Approval Flow",
                slug=f"approval-flow-{uuid4().hex[:8]}",
                description="Registry acceptance",
            )
            definition = WorkflowDefinitionDocument(
                name="Approval Flow",
                tasks=[
                    WorkflowTaskDefinition(id="prepare", type=WorkflowTaskType.TRANSFORM),
                    WorkflowTaskDefinition(
                        id="approve",
                        type=WorkflowTaskType.APPROVAL,
                        depends_on=["prepare"],
                    ),
                ],
            )
            draft = await service.create_version(
                session,
                principal,
                workflow_id=workflow.workflow_id,
                definition=definition,
            )
            assert draft.version_number == 1
            assert len(draft.definition_hash) == 64
            assert draft.published_at is None

            published = await service.publish_version(
                session,
                principal,
                workflow_id=workflow.workflow_id,
                version_id=draft.version_id,
            )
            assert published.published_at is not None
            repeated_publish = await service.publish_version(
                session,
                principal,
                workflow_id=workflow.workflow_id,
                version_id=draft.version_id,
            )
            assert repeated_publish.published_at == published.published_at

            version = await session.get(WorkflowVersionRecord, draft.version_id)
            assert version is not None
            assert version.definition_hash == draft.definition_hash
            assert {
                event.action
                for event in (
                    await session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.organization_id == organization.id,
                            AuditEvent.principal_id == user.id,
                        )
                    )
                ).all()
            } >= {
                "workflow.created",
                "workflow.version.created",
                "workflow.version.published",
            }
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_registry_rejects_unauthorized_and_invalid_graph_publication() -> None:
    """Unauthorized principals and cyclic definitions cannot create versions."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-deny-{uuid4()}")
            other_organization = Organization(name=f"workflow-deny-other-{uuid4()}")
            user = User(
                email=f"workflow-deny-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, other_organization, user])
            await session.flush()
            session.add_all(
                [
                    Membership(
                        organization_id=organization.id,
                        user_id=user.id,
                        role="member",
                    ),
                    Membership(
                        organization_id=other_organization.id,
                        user_id=user.id,
                        role="member",
                    ),
                ]
            )
            await session.flush()
            principal = Principal(user.id, organization.id)
            service = WorkflowRegistryService(
                PersistentAuthorizationService(),
                AuditService(),
            )
            with pytest.raises(AuthorizationDenied):
                await service.create_workflow(
                    session,
                    principal,
                    name="Denied",
                    slug="denied",
                )

            session.add_all(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action=action,
                    resource_type="workflow",
                )
                for action in ("create", "update", "publish")
            )
            await session.flush()
            workflow = await service.create_workflow(
                session,
                principal,
                name="Cyclic",
                slug=f"cyclic-{uuid4().hex[:8]}",
            )
            cyclic = WorkflowDefinitionDocument(
                name="Cyclic",
                tasks=[
                    WorkflowTaskDefinition(
                        id="first",
                        type=WorkflowTaskType.TRANSFORM,
                        depends_on=["second"],
                    ),
                    WorkflowTaskDefinition(
                        id="second",
                        type=WorkflowTaskType.TRANSFORM,
                        depends_on=["first"],
                    ),
                ],
            )
            with pytest.raises(WorkflowDefinitionValidationError):
                await service.create_version(
                    session,
                    principal,
                    workflow_id=workflow.workflow_id,
                    definition=cyclic,
                )
            count = await session.scalar(
                select(WorkflowVersionRecord.id).where(
                    WorkflowVersionRecord.workflow_id == workflow.workflow_id
                )
            )
            assert count is None
    finally:
        await engine.dispose()
