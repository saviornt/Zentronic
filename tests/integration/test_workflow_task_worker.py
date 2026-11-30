"""PostgreSQL acceptance for Workflow task execution through the durable platform worker."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import TaskRecord
from zentronic.infrastructure.database.models_identity import Membership, Organization, User
from zentronic.infrastructure.database.models_security import SubjectGrant
from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionEventRecord,
    WorkflowExecutionRecord,
    WorkflowRecord,
    WorkflowTaskAttemptRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.infrastructure.tasks.worker import TaskWorker
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.tasks.service import TaskSubmissionService
from zentronic.subsystems.workflows.coordinator import WorkflowExecutionCoordinator
from zentronic.subsystems.workflows.handlers import WorkflowTaskHandlerRegistry
from zentronic.subsystems.workflows.scheduler import WorkflowTaskScheduler
from zentronic.subsystems.workflows.worker import build_workflow_task_handlers
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Workflow task worker acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_worker_executes_sequential_transforms_and_completes_workflow() -> None:
    """A completed predecessor unlocks its successor and finalizes the execution."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"workflow-worker-{uuid4()}")
            user = User(
                email=f"workflow-worker-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user])
            await session.flush()
            session.add(Membership(organization_id=organization.id, user_id=user.id, role="member"))
            session.add(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action="execute",
                    resource_type="workflow",
                )
            )
            await session.flush()

            workflow = WorkflowRecord(
                organization_id=organization.id,
                name="Worker sequential flow",
                slug=f"worker-sequential-{uuid4().hex[:8]}",
                created_by_user_id=user.id,
            )
            session.add(workflow)
            await session.flush()
            version = WorkflowVersionRecord(
                workflow_id=workflow.id,
                version_number=1,
                definition={
                    "schema_version": "1.0",
                    "name": "Worker sequential flow",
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
                definition_hash="f" * 64,
                created_by_user_id=user.id,
                published_at=datetime.now(UTC),
            )
            session.add(version)
            await session.flush()

            authorization = PersistentAuthorizationService()
            audit = AuditService()
            registry = WorkflowTaskHandlerRegistry()
            coordinator = WorkflowExecutionCoordinator(
                authorization, audit, handler_registry=registry
            )
            execution = await coordinator.create_execution(
                session,
                Principal(user.id, organization.id),
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "durable"},
            )
            scheduler = WorkflowTaskScheduler(
                TaskSubmissionService(PostgresTaskQueue(), authorization, audit),
                coordinator,
                registry,
            )
            scheduled = await scheduler.schedule_ready_tasks(
                session,
                Principal(user.id, organization.id),
                execution_id=execution.execution_id,
            )
            assert len(scheduled.queued_task_execution_ids) == 1
            execution_id = execution.execution_id
            organization_id = organization.id
            user_id = user.id

        worker = TaskWorker(
            factory,
            build_workflow_task_handlers(factory),
            worker_id=f"workflow-worker-{uuid4()}",
            organization_id=organization_id,
        )
        assert await worker.run_once() is True

        async with factory() as session:
            execution = await session.get(WorkflowExecutionRecord, execution_id)
            assert execution is not None
            assert execution.status == "running"
            first = await session.scalar(
                select(WorkflowTaskExecutionRecord).where(
                    WorkflowTaskExecutionRecord.execution_id == execution_id,
                    WorkflowTaskExecutionRecord.task_id == "first",
                )
            )
            second = await session.scalar(
                select(WorkflowTaskExecutionRecord).where(
                    WorkflowTaskExecutionRecord.execution_id == execution_id,
                    WorkflowTaskExecutionRecord.task_id == "second",
                )
            )
            assert first is not None and first.status == "succeeded"
            assert first.output_data == {"value": "durable"}
            first_queue_task_id = first.queue_task_id
            assert first_queue_task_id is not None
            assert second is not None and second.status == "queued"
            assert second.queue_task_id is not None

        assert await worker.run_once() is True

        async with factory() as session:
            execution = await session.get(WorkflowExecutionRecord, execution_id)
            assert execution is not None
            assert execution.status == "completed"
            assert execution.output_data == {
                "first": {"value": "durable"},
                "second": {"previous_value": "durable"},
            }
            tasks = list(
                (
                    await session.scalars(
                        select(WorkflowTaskExecutionRecord)
                        .where(WorkflowTaskExecutionRecord.execution_id == execution_id)
                        .order_by(WorkflowTaskExecutionRecord.task_id)
                    )
                ).all()
            )
            assert [task.status for task in tasks] == ["succeeded", "succeeded"]
            attempts = list(
                (
                    await session.scalars(
                        select(WorkflowTaskAttemptRecord)
                        .where(
                            WorkflowTaskAttemptRecord.task_execution_id.in_(
                                [task.id for task in tasks]
                            )
                        )
                        .order_by(WorkflowTaskAttemptRecord.created_at)
                    )
                ).all()
            )
            assert len(attempts) == 2
            assert [attempt.status for attempt in attempts] == ["succeeded", "succeeded"]
            assert all(attempt.worker_identity is not None for attempt in attempts)
            events = list(
                (
                    await session.scalars(
                        select(WorkflowExecutionEventRecord)
                        .where(WorkflowExecutionEventRecord.execution_id == execution_id)
                        .order_by(WorkflowExecutionEventRecord.sequence_number)
                    )
                ).all()
            )
            event_types = [event.event_type for event in events]
            assert event_types.count("task.started") == 2
            assert event_types.count("task.succeeded") == 2
            assert event_types[-1] == "execution.completed"
            assert all(event.actor_user_id == user_id for event in events)
            event_count = len(events)

        # Simulate duplicate queue delivery after the logical task result committed
        # but before the original queue acknowledgement was observed.
        async with factory() as session, session.begin():
            queue_task = await session.get(TaskRecord, first_queue_task_id)
            assert queue_task is not None
            queue_task.status = "pending"
            queue_task.worker_id = None
            queue_task.lease_expires_at = None
            queue_task.available_at = datetime.now(UTC)

        assert await worker.run_once() is True
        async with factory() as session:
            replayed_events = list(
                (
                    await session.scalars(
                        select(WorkflowExecutionEventRecord)
                        .where(WorkflowExecutionEventRecord.execution_id == execution_id)
                        .order_by(WorkflowExecutionEventRecord.sequence_number)
                    )
                ).all()
            )
            assert len(replayed_events) == event_count
            persisted_execution = await session.get(WorkflowExecutionRecord, execution_id)
            assert persisted_execution is not None
            assert persisted_execution.status == "completed"

        async with factory() as session, session.begin():
            failing_execution = await coordinator.create_execution(
                session,
                Principal(user_id, organization_id),
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={},
            )
            failure_schedule = await scheduler.schedule_ready_tasks(
                session,
                Principal(user_id, organization_id),
                execution_id=failing_execution.execution_id,
            )
            assert len(failure_schedule.queued_task_execution_ids) == 1
            failing_execution_id = failing_execution.execution_id

        # The transform references input.value, so the absent field must fail the
        # Workflow task and execution without marking the generic queue delivery failed.
        assert await worker.run_once() is True
        async with factory() as session:
            failed_execution = await session.get(
                WorkflowExecutionRecord, failing_execution_id
            )
            assert failed_execution is not None
            assert failed_execution.status == "failed"
            assert failed_execution.failure_code == "ValueError"
            failed_task = await session.scalar(
                select(WorkflowTaskExecutionRecord).where(
                    WorkflowTaskExecutionRecord.execution_id == failing_execution_id
                )
            )
            assert failed_task is not None and failed_task.status == "failed"
            failed_attempt = await session.scalar(
                select(WorkflowTaskAttemptRecord).where(
                    WorkflowTaskAttemptRecord.task_execution_id == failed_task.id
                )
            )
            assert failed_attempt is not None and failed_attempt.status == "failed"
            failed_event_types = list(
                (
                    await session.scalars(
                        select(WorkflowExecutionEventRecord.event_type)
                        .where(
                            WorkflowExecutionEventRecord.execution_id == failing_execution_id
                        )
                        .order_by(WorkflowExecutionEventRecord.sequence_number)
                    )
                ).all()
            )
            assert "task.failed" in failed_event_types
            assert "execution.failed" in failed_event_types
    finally:
        await engine.dispose()
