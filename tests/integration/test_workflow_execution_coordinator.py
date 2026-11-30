"""PostgreSQL acceptance for Workflow execution creation and lifecycle coordination."""

import os
from datetime import UTC, datetime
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
from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionEventRecord,
    WorkflowExecutionRecord,
    WorkflowRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.workflows.coordinator import (
    WorkflowExecutionCoordinator,
    WorkflowExecutionIdempotencyConflict,
)
from zentronic.subsystems.workflows.definitions import WorkflowTaskDefinition, WorkflowTaskType
from zentronic.subsystems.workflows.handlers import (
    WorkflowTaskExecutionContext,
    WorkflowTaskHandlerRegistry,
    WorkflowTaskResult,
    WorkflowTaskValidationContext,
)
from zentronic.subsystems.workflows.execution import (
    WorkflowExecutionStatus,
    WorkflowExecutionTransitionError,
)


class _TestWorkflowTaskHandler:
    """Explicit test double; never registered by production startup."""

    async def validate(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskValidationContext,
    ) -> None:
        return None

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        return WorkflowTaskResult(output_data={})

    async def cancel(self, task_execution_id: UUID) -> None:
        return None

    async def recover(
        self,
        task_execution_id: UUID,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult | None:
        return None


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Workflow execution coordinator acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_coordinator_creates_idempotent_execution_and_serializes_transitions() -> None:
    """Execution creation and lifecycle transitions persist atomically with event history."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-coordinator-{uuid4()}")
            user = User(
                email=f"workflow-coordinator-{uuid4()}@example.test",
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
                for action in ("execute", "manage_execution")
            )
            await session.flush()

            workflow_id = uuid4()
            workflow = WorkflowRecord(
                id=workflow_id,
                organization_id=organization.id,
                name="Coordinator workflow",
                slug=f"coordinator-{uuid4().hex[:8]}",
                created_by_user_id=user.id,
            )
            session.add(workflow)
            await session.flush()
            version = WorkflowVersionRecord(
                workflow_id=workflow_id,
                version_number=1,
                definition={
                    "schema_version": "1.0",
                    "name": "Coordinator workflow",
                    "tasks": [
                        {"id": "first", "type": "transform"},
                        {"id": "second", "type": "condition", "depends_on": ["first"]},
                    ],
                },
                definition_hash="c" * 64,
                created_by_user_id=user.id,
                published_at=datetime.now(UTC),
            )
            session.add(version)
            await session.flush()

            principal = Principal(user.id, organization.id)
            coordinator = WorkflowExecutionCoordinator(
                PersistentAuthorizationService(),
                AuditService(),
                handler_registry=WorkflowTaskHandlerRegistry(
                    {
                        WorkflowTaskType.TRANSFORM: _TestWorkflowTaskHandler(),
                        WorkflowTaskType.CONDITION: _TestWorkflowTaskHandler(),
                    }
                ),
            )
            key = f"request-{uuid4()}"
            execution = await coordinator.create_execution(
                session,
                principal,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": 10},
                idempotency_key=key,
            )
            assert execution.status == WorkflowExecutionStatus.CREATED

            repeated = await coordinator.create_execution(
                session,
                principal,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": 10},
                idempotency_key=key,
            )
            assert repeated.execution_id == execution.execution_id

            with pytest.raises(WorkflowExecutionIdempotencyConflict):
                await coordinator.create_execution(
                    session,
                    principal,
                    workflow_id=workflow.id,
                    workflow_version_id=version.id,
                    input_data={"value": 11},
                    idempotency_key=key,
                )

            tasks = list(
                (
                    await session.scalars(
                        select(WorkflowTaskExecutionRecord).where(
                            WorkflowTaskExecutionRecord.execution_id == execution.execution_id
                        )
                    )
                ).all()
            )
            assert {task.status for task in tasks} == {"ready", "pending"}

            queued = await coordinator.transition_execution(
                session,
                principal,
                execution_id=execution.execution_id,
                target_status=WorkflowExecutionStatus.QUEUED,
            )
            running = await coordinator.transition_execution(
                session,
                principal,
                execution_id=execution.execution_id,
                target_status=WorkflowExecutionStatus.RUNNING,
            )
            assert queued.status == WorkflowExecutionStatus.QUEUED
            assert running.started_at is not None

            with pytest.raises(
                WorkflowExecutionTransitionError,
                match="task executions remain unfinished",
            ):
                await coordinator.transition_execution(
                    session,
                    principal,
                    execution_id=execution.execution_id,
                    target_status=WorkflowExecutionStatus.COMPLETED,
                )

            failed = await coordinator.transition_execution(
                session,
                principal,
                execution_id=execution.execution_id,
                target_status=WorkflowExecutionStatus.FAILED,
            )
            assert failed.completed_at is not None

            events = list(
                (
                    await session.scalars(
                        select(WorkflowExecutionEventRecord)
                        .where(WorkflowExecutionEventRecord.execution_id == execution.execution_id)
                        .order_by(WorkflowExecutionEventRecord.sequence_number)
                    )
                ).all()
            )
            assert [event.sequence_number for event in events] == [1, 2, 3, 4]
            assert [event.event_type for event in events] == [
                "execution.created",
                "execution.status_changed",
                "execution.status_changed",
                "execution.status_changed",
            ]
            audit_actions = {
                event.action
                for event in (
                    await session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.organization_id == organization.id,
                            AuditEvent.principal_id == user.id,
                        )
                    )
                ).all()
            }
            assert "workflow.execution.created" in audit_actions
            assert "workflow.execution.transitioned" in audit_actions
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_coordinator_rejects_unauthorized_execution_creation() -> None:
    """Execution cannot be created without the workflow execute permission."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-execution-denied-{uuid4()}")
            user = User(
                email=f"workflow-execution-denied-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user])
            await session.flush()
            session.add(Membership(organization_id=organization.id, user_id=user.id, role="member"))
            await session.flush()
            workflow_id = uuid4()
            workflow = WorkflowRecord(
                id=workflow_id,
                organization_id=organization.id,
                name="Denied execution",
                slug=f"denied-{uuid4().hex[:8]}",
                created_by_user_id=user.id,
            )
            session.add(workflow)
            await session.flush()
            version = WorkflowVersionRecord(
                workflow_id=workflow_id,
                version_number=1,
                definition={
                    "schema_version": "1.0",
                    "name": "Denied execution",
                    "tasks": [{"id": "start", "type": "transform"}],
                },
                definition_hash="d" * 64,
                created_by_user_id=user.id,
                published_at=datetime.now(UTC),
            )
            session.add(version)
            await session.flush()

            coordinator = WorkflowExecutionCoordinator(
                PersistentAuthorizationService(),
                AuditService(),
            )
            with pytest.raises(AuthorizationDenied):
                await coordinator.create_execution(
                    session,
                    Principal(user.id, organization.id),
                    workflow_id=workflow.id,
                    workflow_version_id=version.id,
                    input_data={},
                )
            count = await session.scalar(
                select(WorkflowExecutionRecord.id).where(
                    WorkflowExecutionRecord.workflow_id == workflow.id
                )
            )
            assert count is None
    finally:
        await engine.dispose()
