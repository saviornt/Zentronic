"""PostgreSQL acceptance for Workflow task execution through the durable platform worker."""

import asyncio
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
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
from zentronic.infrastructure.tasks.worker import TaskExecutionContext, TaskWorker
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.tasks.service import TaskSubmissionService
from zentronic.subsystems.workflows.coordinator import (
    WorkflowExecutionCoordinator,
    WorkflowTaskWorkerClaim,
)
from zentronic.subsystems.workflows.execution import (
    WorkflowExecutionStatus,
    WorkflowExecutionTransitionError,
)
from zentronic.subsystems.workflows.handlers import WorkflowTaskHandlerRegistry
from zentronic.subsystems.workflows.scheduler import WorkflowTaskScheduler
from zentronic.subsystems.workflows.service import WorkflowRegistryService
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
            other_user = User(
                email=f"workflow-other-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user, other_user])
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
            session.add(
                Membership(organization_id=organization.id, user_id=other_user.id, role="member")
            )
            session.add(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=other_user.id,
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
                        {
                            "id": "verify",
                            "type": "condition",
                            "depends_on": ["second"],
                            "parameters": {
                                "source": "tasks.second.output.previous_value",
                                "equals": "durable",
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
            queue = PostgresTaskQueue()
            tasks = TaskSubmissionService(queue, authorization, audit)
            coordinator = WorkflowExecutionCoordinator(
                authorization, audit, handler_registry=registry, task_submission_service=tasks
            )
            assert not await authorization.is_authorized(
                session,
                Principal(user.id, organization.id),
                action="manage_execution",
                resource_type="workflow",
                resource_id=str(workflow.id),
            )
            execution = await coordinator.create_execution(
                session,
                Principal(user.id, organization.id),
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "durable"},
            )
            scheduler = WorkflowTaskScheduler(
                tasks,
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
            other_user_id = other_user.id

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

        assert await worker.run_once() is True

        async with factory() as session:
            execution = await session.get(WorkflowExecutionRecord, execution_id)
            assert execution is not None
            assert execution.status == "completed"
            assert execution.output_data == {
                "first": {"value": "durable"},
                "second": {"previous_value": "durable"},
                "verify": {"matched": True},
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
            assert [task.status for task in tasks] == ["succeeded", "succeeded", "succeeded"]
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
            assert len(attempts) == 3
            assert [attempt.status for attempt in attempts] == [
                "succeeded",
                "succeeded",
                "succeeded",
            ]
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
            assert event_types.count("task.started") == 3
            assert event_types.count("task.succeeded") == 3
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
            failed_execution = await session.get(WorkflowExecutionRecord, failing_execution_id)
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
                        .where(WorkflowExecutionEventRecord.execution_id == failing_execution_id)
                        .order_by(WorkflowExecutionEventRecord.sequence_number)
                    )
                ).all()
            )
            assert failed_event_types[-2:] == ["task.failed", "execution.failed"]
            assert failed_event_types.count("execution.failed") == 1
            failed_queue_task_id = failed_task.queue_task_id
            assert failed_queue_task_id is not None
            failed_completed_at = failed_execution.completed_at
            assert failed_completed_at is not None

        # Re-deliver a failed logical attempt without changing its terminal history.
        async with factory() as session, session.begin():
            queue_task = await session.get(TaskRecord, failed_queue_task_id)
            assert queue_task is not None
            queue_task.status = "pending"
            queue_task.worker_id = None
            queue_task.lease_expires_at = None
            queue_task.available_at = datetime.now(UTC)

        assert await worker.run_once() is True
        async with factory() as session:
            replayed_failure = await session.get(WorkflowExecutionRecord, failing_execution_id)
            assert replayed_failure is not None
            assert replayed_failure.status == "failed"
            assert replayed_failure.failure_code == "ValueError"
            assert replayed_failure.completed_at == failed_completed_at
            replayed_failure_events = list(
                (
                    await session.scalars(
                        select(WorkflowExecutionEventRecord.event_type)
                        .where(WorkflowExecutionEventRecord.execution_id == failing_execution_id)
                        .order_by(WorkflowExecutionEventRecord.sequence_number)
                    )
                ).all()
            )
            assert replayed_failure_events == failed_event_types

        principal = Principal(user_id, organization_id)
        worker_id = f"workflow-cancel-{uuid4()}"
        async with factory() as session, session.begin():
            # Management authority is needed only for the explicit cancellation below.
            session.add(
                SubjectGrant(
                    organization_id=organization_id,
                    subject_id=user_id,
                    action="manage_execution",
                    resource_type="workflow",
                )
            )
            await session.flush()
            cancellation = await coordinator.create_execution(
                session,
                principal,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "durable"},
            )
            cancellation_id = cancellation.execution_id
            schedule = await scheduler.schedule_ready_tasks(
                session, principal, execution_id=cancellation_id
            )
            (task_execution_id,) = schedule.queued_task_execution_ids
            queued = await queue.claim(
                session,
                worker_id=worker_id,
                organization_id=organization_id,
                task_types=("workflow.task.execute",),
            )
            assert queued is not None
            claim = WorkflowTaskWorkerClaim(
                queue_task_id=queued.id,
                worker_id=worker_id,
                organization_id=organization_id,
                submitted_by_user_id=user_id,
                delegated_scopes=tuple(queued.delegated_scopes),
                attempt_number=1,
            )
            await authorization.authorize(
                session,
                Principal(other_user_id, organization_id),
                action="execute",
                resource_type="workflow",
                resource_id=str(workflow.id),
            )
            alternate = Principal(other_user_id, organization_id)
            with pytest.raises(KeyError, match="Workflow not found"):
                await coordinator.create_execution(
                    session,
                    alternate,
                    workflow_id=workflow.id,
                    workflow_version_id=version.id,
                    input_data={"value": "independent"},
                )
            share_registry = WorkflowRegistryService(authorization, audit)
            share_id = await share_registry.share_execution(
                session,
                principal,
                workflow_id=workflow.id,
                recipient_id=other_user_id,
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
            alternate_execution = await coordinator.create_execution(
                session,
                alternate,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "independent"},
            )
            assert alternate_execution.execution_id != cancellation_id
            with pytest.raises(AuthorizationDenied, match="initiating user"):
                await coordinator.start_task_attempt(
                    session,
                    replace(claim, submitted_by_user_id=other_user_id),
                    execution_id=cancellation_id,
                    task_execution_id=task_execution_id,
                )
            with pytest.raises(AuthorizationDenied, match="initiating user"):
                await coordinator.start_task_attempt(
                    session,
                    replace(claim, submitted_by_user_id=uuid4()),
                    execution_id=cancellation_id,
                    task_execution_id=task_execution_id,
                )
            await share_registry.revoke_execution_share(
                session, principal, workflow_id=workflow.id, share_id=share_id
            )
            with pytest.raises(KeyError, match="Workflow not found"):
                await coordinator.queue_execution(
                    session, alternate, execution_id=alternate_execution.execution_id
                )
            await coordinator.start_task_attempt(
                session, claim, execution_id=cancellation_id, task_execution_id=task_execution_id
            )
            await coordinator.transition_execution(
                session,
                principal,
                execution_id=cancellation_id,
                target_status=WorkflowExecutionStatus.CANCELLING,
            )
            with pytest.raises(WorkflowExecutionTransitionError, match="queue cancellation"):
                await coordinator.fail_task_attempt(
                    session,
                    claim,
                    execution_id=cancellation_id,
                    task_execution_id=task_execution_id,
                    error_code="TASK_CANCELLED",
                    cancelled=True,
                )
            result = await coordinator.request_cancellation(
                session, principal, execution_id=cancellation_id
            )
            assert result.status == WorkflowExecutionStatus.CANCELLING

        cancellation_args = {
            "execution_id": cancellation_id,
            "task_execution_id": task_execution_id,
        }
        async with factory() as session, session.begin():
            transaction = await session.begin_nested()
            await coordinator.fail_task_attempt(
                session, claim, **cancellation_args, error_code="TASK_CANCELLED", cancelled=True
            )
            await transaction.rollback()
        async with factory() as session, session.begin():
            transaction = await session.begin_nested()
            assert await coordinator.complete_task_attempt(
                session, claim, **cancellation_args, output_data={"value": "late result"}
            )
            settled = await session.get(WorkflowTaskExecutionRecord, task_execution_id)
            assert settled is not None and settled.status == "cancelled"
            assert settled.output_data is None
            await transaction.rollback()
        async with factory() as session:
            row = await session.get(WorkflowExecutionRecord, cancellation_id)
            assert row is not None and row.status == "cancelling"
            stored_task = await session.get(WorkflowTaskExecutionRecord, task_execution_id)
            assert stored_task is not None and stored_task.status == "running"

        context = TaskExecutionContext(
            task_id=claim.queue_task_id,
            organization_id=organization_id,
            worker_id=worker_id,
            execution_target="platform",
            submitted_by_user_id=user_id,
            submitted_by_service_identity_id=None,
            delegated_scopes=claim.delegated_scopes,
            attempt_number=1,
            cancellation_requested=asyncio.Event(),
        )
        handler = build_workflow_task_handlers(factory)["workflow.task.execute"].handler
        await handler(
            context,
            {
                "execution_id": str(cancellation_id),
                "task_execution_id": str(task_execution_id),
                "attempt_number": 1,
            },
        )
        async with factory() as session, session.begin():
            for _ in range(2):
                await coordinator.fail_task_attempt(
                    session, claim, **cancellation_args, error_code="TASK_CANCELLED", cancelled=True
                )

        async with factory() as session:
            row = await session.get(WorkflowExecutionRecord, cancellation_id)
            assert row is not None and row.status == "cancelled" and row.failure_code is None
            stored_task = await session.get(WorkflowTaskExecutionRecord, task_execution_id)
            assert stored_task is not None and stored_task.status == "cancelled"
            stored_attempt = await session.scalar(
                select(WorkflowTaskAttemptRecord).where(
                    WorkflowTaskAttemptRecord.task_execution_id == task_execution_id
                )
            )
            assert stored_attempt is not None and stored_attempt.status == "cancelled"
            events = (
                await session.scalars(
                    select(WorkflowExecutionEventRecord)
                    .where(WorkflowExecutionEventRecord.execution_id == cancellation_id)
                    .order_by(WorkflowExecutionEventRecord.sequence_number)
                )
            ).all()
            assert [event.event_type for event in events[-2:]] == [
                "task.cancelled",
                "execution.cancelled",
            ]
            assert sum(event.event_type == "execution.cancelled" for event in events) == 1
            assert events[-1].sequence_number == events[-2].sequence_number + 1
            with pytest.raises(DBAPIError, match="append-only"):
                async with session.begin_nested():
                    await session.execute(
                        update(WorkflowExecutionEventRecord)
                        .where(
                            WorkflowExecutionEventRecord.execution_id == cancellation_id,
                            WorkflowExecutionEventRecord.sequence_number
                            == events[-1].sequence_number,
                        )
                        .values(event_type="execution.failed")
                    )
        async with factory() as session, session.begin():
            queued_execution = await coordinator.create_execution(
                session,
                principal,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                input_data={"value": "durable"},
            )
            await scheduler.schedule_ready_tasks(
                session, principal, execution_id=queued_execution.execution_id
            )
            with pytest.raises(KeyError, match="Workflow execution not found"):
                await coordinator.request_cancellation(
                    session,
                    Principal(user_id, uuid4()),
                    execution_id=queued_execution.execution_id,
                )
            for _ in range(2):
                result = await coordinator.request_cancellation(
                    session, principal, execution_id=queued_execution.execution_id
                )
                assert result.status == WorkflowExecutionStatus.CANCELLED

        async with factory() as session:
            queued_events = list(
                await session.scalars(
                    select(WorkflowExecutionEventRecord.event_type)
                    .where(
                        WorkflowExecutionEventRecord.execution_id == queued_execution.execution_id
                    )
                    .order_by(WorkflowExecutionEventRecord.sequence_number)
                )
            )
            assert queued_events[-5:] == [
                "execution.cancel_requested",
                "task.cancelled",
                "task.cancelled",
                "task.cancelled",
                "execution.cancelled",
            ]
    finally:
        await engine.dispose()
