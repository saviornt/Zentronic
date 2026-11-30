"""PostgreSQL acceptance for durable Workflow task queue scheduling."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import TaskRecord
from zentronic.infrastructure.database.models_identity import Membership, Organization, User
from zentronic.infrastructure.database.models_security import SubjectGrant
from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionRecord,
    WorkflowRecord,
    WorkflowTaskAttemptRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.tasks.service import TaskSubmissionService
from zentronic.subsystems.workflows.coordinator import WorkflowExecutionCoordinator
from zentronic.subsystems.workflows.handlers import WorkflowTaskHandlerRegistry
from zentronic.subsystems.workflows.scheduler import WorkflowTaskScheduler


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Workflow task scheduler acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_scheduler_queues_only_dependency_ready_tasks_idempotently() -> None:
    """The planner gates queue delivery and workflow state changes atomically."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-scheduler-{uuid4()}")
            user = User(
                email=f"workflow-scheduler-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            other_user = User(
                email=f"workflow-scheduler-other-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user, other_user])
            await session.flush()
            session.add_all(
                [
                    Membership(organization_id=organization.id, user_id=user.id, role="member"),
                    Membership(
                        organization_id=organization.id, user_id=other_user.id, role="member"
                    ),
                ]
            )
            session.add_all(
                [
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=user.id,
                        action="execute",
                        resource_type="workflow",
                    ),
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=other_user.id,
                        action="execute",
                        resource_type="workflow",
                    ),
                ]
            )
            await session.flush()

            workflow_id = uuid4()
            workflow = WorkflowRecord(
                id=workflow_id,
                organization_id=organization.id,
                name="Sequential flow",
                slug=f"sequential-{uuid4().hex[:8]}",
                created_by_user_id=user.id,
            )
            session.add(workflow)
            await session.flush()
            version = WorkflowVersionRecord(
                workflow_id=workflow.id,
                version_number=1,
                definition={
                    "schema_version": "1.0",
                    "name": "Sequential flow",
                    "tasks": [
                        {
                            "id": "first",
                            "type": "transform",
                            "parameters": {"assign": {"value": "input.value"}},
                        },
                        {
                            "id": "second",
                            "type": "transform",
                            "depends_on": ["first"],
                            "parameters": {
                                "assign": {"previous_value": "tasks.first.output.value"}
                            },
                        },
                    ],
                },
                definition_hash="e" * 64,
                created_by_user_id=user.id,
                published_at=datetime.now(UTC),
            )
            session.add(version)
            await session.flush()

            authorization = PersistentAuthorizationService()
            audit = AuditService()
            queue = PostgresTaskQueue()
            registry = WorkflowTaskHandlerRegistry()
            coordinator = WorkflowExecutionCoordinator(
                authorization, audit, handler_registry=registry
            )
            execution = await coordinator.create_execution(
                session,
                Principal(user.id, organization.id),
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "ready"},
            )
            scheduler = WorkflowTaskScheduler(
                TaskSubmissionService(queue, authorization, audit),
                coordinator,
                registry,
            )

            first_task = await session.scalar(
                select(WorkflowTaskExecutionRecord).where(
                    WorkflowTaskExecutionRecord.execution_id == execution.execution_id,
                    WorkflowTaskExecutionRecord.task_id == "first",
                )
            )
            assert first_task is not None
            first_task.task_type = "condition"
            with pytest.raises(ValueError, match="immutable definition"):
                await scheduler.schedule_ready_tasks(
                    session,
                    Principal(user.id, organization.id),
                    execution_id=execution.execution_id,
                )
            queued_state = await session.get(WorkflowExecutionRecord, execution.execution_id)
            assert queued_state is not None
            assert queued_state.status == "created"
            first_task.task_type = "transform"

            result = await scheduler.schedule_ready_tasks(
                session,
                Principal(user.id, organization.id),
                execution_id=execution.execution_id,
            )

            assert len(result.queued_task_execution_ids) == 1
            assert result.blocked_task_ids == ("second",)
            assert result.available_slots == 10
            persisted_execution = await session.get(WorkflowExecutionRecord, execution.execution_id)
            assert persisted_execution is not None
            assert persisted_execution.status == "queued"
            logical_tasks = list(
                (
                    await session.scalars(
                        select(WorkflowTaskExecutionRecord)
                        .where(WorkflowTaskExecutionRecord.execution_id == execution.execution_id)
                        .order_by(WorkflowTaskExecutionRecord.task_id)
                    )
                ).all()
            )
            first, second = logical_tasks
            assert first.status == "queued"
            assert first.attempt_count == 1
            assert first.queue_task_id is not None
            assert second.status == "pending"
            queue_task = await session.get(TaskRecord, first.queue_task_id)
            assert queue_task is not None
            assert queue_task.task_type == "workflow.task.execute"
            assert queue_task.status == "pending"
            assert queue_task.max_attempts == 5
            assert queue_task.payload == {
                "execution_id": str(execution.execution_id),
                "task_execution_id": str(first.id),
                "attempt_number": 1,
            }
            assert queue_task.delegated_scopes == ["workflow:execute"]
            assert queue_task.submitted_by_user_id == user.id
            workflow_attempts = list(
                (
                    await session.scalars(
                        select(WorkflowTaskAttemptRecord).where(
                            WorkflowTaskAttemptRecord.task_execution_id == first.id
                        )
                    )
                ).all()
            )
            assert len(workflow_attempts) == 1
            assert workflow_attempts[0].status == "queued"
            assert workflow_attempts[0].queue_task_id == queue_task.id

            replay = await scheduler.schedule_ready_tasks(
                session,
                Principal(user.id, organization.id),
                execution_id=execution.execution_id,
            )
            assert replay.queued_task_execution_ids == ()
            with pytest.raises(AuthorizationDenied, match="initiating user"):
                await scheduler.schedule_ready_tasks(
                    session,
                    Principal(other_user.id, organization.id),
                    execution_id=execution.execution_id,
                )
            count = await session.scalar(
                select(func.count())
                .select_from(TaskRecord)
                .where(
                    TaskRecord.organization_id == organization.id,
                    TaskRecord.task_type == "workflow.task.execute",
                )
            )
            assert count == 1
    finally:
        await engine.dispose()
