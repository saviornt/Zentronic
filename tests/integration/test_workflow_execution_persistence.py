"""PostgreSQL acceptance for durable Workflow execution state and event history."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Organization, User
from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionEventRecord,
    WorkflowExecutionRecord,
    WorkflowRecord,
    WorkflowTaskAttemptRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Workflow execution persistence acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_execution_state_and_attempt_history_are_persisted() -> None:
    """Execution, logical task, attempt, and event rows preserve workflow identity."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    organization_id = uuid4()
    workflow_id = uuid4()
    version_id = uuid4()
    execution_id = uuid4()
    task_execution_id = uuid4()
    attempt_id = uuid4()
    event_id = uuid4()
    try:
        async with factory() as session, session.begin():
            organization = Organization(id=organization_id, name=f"execution-{uuid4()}")
            user = User(
                email=f"workflow-execution-{uuid4()}@example.test",
                password_hash="test-only-password-hash",
            )
            session.add_all([organization, user])
            await session.flush()
            creator_user_id = user.id
            workflow = WorkflowRecord(
                id=workflow_id,
                organization_id=organization.id,
                name="Execution workflow",
                slug=f"execution-{uuid4().hex}",
                created_by_user_id=user.id,
            )
            version = WorkflowVersionRecord(
                id=version_id,
                workflow_id=workflow.id,
                version_number=1,
                definition={"schema_version": "1.0", "name": "Execution workflow", "tasks": []},
                definition_hash="b" * 64,
                created_by_user_id=user.id,
                published_at=datetime.now(UTC),
            )
            execution = WorkflowExecutionRecord(
                id=execution_id,
                organization_id=organization.id,
                workflow_id=workflow.id,
                workflow_version_id=version.id,
                status="queued",
                trigger_type="manual",
                idempotency_key=f"request-{uuid4()}",
                input_data={"request": "accepted"},
                context_data={"tenant": str(organization.id)},
                created_by_user_id=user.id,
            )
            session.add_all([workflow, version])
            await session.flush()
            session.add(execution)
            await session.flush()

            task_execution = WorkflowTaskExecutionRecord(
                id=task_execution_id,
                execution_id=execution.id,
                task_id="prepare",
                task_type="transform",
                status="queued",
                attempt_count=1,
                max_attempts=3,
                input_data={"value": 1},
            )
            attempt = WorkflowTaskAttemptRecord(
                id=attempt_id,
                task_execution_id=task_execution.id,
                attempt_number=1,
                status="queued",
                worker_identity="worker-test",
            )
            event = WorkflowExecutionEventRecord(
                id=event_id,
                execution_id=execution.id,
                sequence_number=1,
                event_type="execution.queued",
                event_metadata={"status": "queued"},
                actor_user_id=user.id,
            )
            session.add(task_execution)
            await session.flush()
            session.add_all([attempt, event])
            await session.flush()

        async with factory() as session:
            stored_execution = await session.get(WorkflowExecutionRecord, execution_id)
            stored_task = await session.get(WorkflowTaskExecutionRecord, task_execution_id)
            stored_attempt = await session.get(WorkflowTaskAttemptRecord, attempt_id)
            stored_event = await session.get(WorkflowExecutionEventRecord, event_id)
            assert stored_execution is not None
            assert stored_execution.workflow_version_id == version_id
            assert stored_execution.input_data == {"request": "accepted"}
            assert stored_task is not None and stored_task.attempt_count == 1
            assert stored_attempt is not None and stored_attempt.attempt_number == 1
            assert stored_event is not None
            assert stored_event.event_metadata == {"status": "queued"}

        async with factory() as session:
            stored_event = await session.get(WorkflowExecutionEventRecord, event_id)
            assert stored_event is not None
            stored_event.event_metadata = {"status": "tampered"}
            with pytest.raises(DBAPIError, match="Workflow execution events are append-only"):
                await session.flush()
            await session.rollback()

        async with factory() as session:
            stored_event = await session.get(WorkflowExecutionEventRecord, event_id)
            assert stored_event is not None
            await session.delete(stored_event)
            with pytest.raises(DBAPIError, match="Workflow execution events are append-only"):
                await session.flush()
            await session.rollback()

        async with factory() as session:
            other_organization = Organization(name=f"wrong-tenant-{uuid4()}")
            session.add(other_organization)
            await session.flush()
            invalid_execution = WorkflowExecutionRecord(
                organization_id=other_organization.id,
                workflow_id=workflow_id,
                workflow_version_id=version_id,
                status="queued",
                trigger_type="manual",
                input_data={},
                context_data={},
                created_by_user_id=creator_user_id,
            )
            session.add(invalid_execution)
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()
    finally:
        await engine.dispose()
