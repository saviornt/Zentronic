"""PostgreSQL acceptance tests for supervised platform task execution."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import TaskAttempt, TaskRecord
from zentronic.infrastructure.database.models_identity import Organization
from zentronic.infrastructure.tasks.worker import TaskHandlerRegistration, TaskWorker


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Platform worker acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_worker_executes_registered_platform_task_and_records_attempt() -> None:
    """A real worker executes its registered handler and persists its outcome."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    task_type = f"acceptance.success.{uuid4().hex}"
    handled: list[tuple[str, int]] = []

    async def handler(context, payload: dict[str, object]) -> None:
        context.require_scope("artifact:read")
        handled.append((str(context.task_id), context.attempt_number))
        assert payload == {"value": "accepted"}

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-success-{uuid4()}")
            session.add(organization)
            await session.flush()
            task = TaskRecord(
                organization_id=organization.id,
                task_type=task_type,
                payload={"value": "accepted"},
                delegated_scopes=["artifact:read"],
                max_attempts=2,
            )
            session.add(task)
            await session.flush()
            task_id = task.id

        worker = TaskWorker(
            factory,
            {
                task_type: TaskHandlerRegistration(
                    handler=handler,
                    required_scopes=("artifact:read",),
                )
            },
            worker_id=f"acceptance-worker-{uuid4()}",
        )
        assert await worker.run_once() is True

        async with factory() as session:
            persisted = await session.get(TaskRecord, task_id)
            attempt = await session.scalar(
                select(TaskAttempt).where(TaskAttempt.task_id == task_id)
            )
            assert persisted is not None
            assert persisted.status == "completed"
            assert persisted.attempts == 1
            assert attempt is not None
            assert attempt.status == "completed"
            assert attempt.error is None
            assert handled == [(str(task_id), 1)]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_persists_handler_failure_and_retries_task() -> None:
    """A failed handler is recorded and the durable task is rescheduled."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    task_type = f"acceptance.failure.{uuid4().hex}"

    async def handler(context, payload: dict[str, object]) -> None:
        raise RuntimeError("failure details must not be persisted")

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-failure-{uuid4()}")
            session.add(organization)
            await session.flush()
            task = TaskRecord(
                organization_id=organization.id,
                task_type=task_type,
                payload={},
                max_attempts=2,
            )
            session.add(task)
            await session.flush()
            task_id = task.id

        worker = TaskWorker(
            factory,
            {task_type: TaskHandlerRegistration(handler=handler, required_scopes=())},
            worker_id=f"acceptance-worker-{uuid4()}",
        )
        assert await worker.run_once() is True

        async with factory() as session:
            persisted = await session.get(TaskRecord, task_id)
            attempt = await session.scalar(
                select(TaskAttempt).where(TaskAttempt.task_id == task_id)
            )
            assert persisted is not None
            assert persisted.status == "pending"
            assert persisted.attempts == 1
            assert persisted.last_error == "RuntimeError"
            assert attempt is not None
            assert attempt.status == "failed"
            assert attempt.error == "RuntimeError"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_does_not_claim_tasks_without_a_registered_handler() -> None:
    """A worker cannot consume or poison another worker's task type."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    task_type = f"acceptance.unhandled.{uuid4().hex}"

    async def unrelated_handler(context, payload: dict[str, object]) -> None:
        return None

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-unhandled-{uuid4()}")
            session.add(organization)
            await session.flush()
            task = TaskRecord(
                organization_id=organization.id,
                task_type=task_type,
                payload={},
            )
            session.add(task)
            await session.flush()
            task_id = task.id

        worker = TaskWorker(
            factory,
            {
                f"another.type.{uuid4().hex}": TaskHandlerRegistration(
                    handler=unrelated_handler,
                    required_scopes=(),
                )
            },
            worker_id=f"acceptance-worker-{uuid4()}",
        )
        assert await worker.run_once() is False

        async with factory() as session:
            persisted = await session.get(TaskRecord, task_id)
            assert persisted is not None
            assert persisted.status == "pending"
            assert persisted.attempts == 0
    finally:
        await engine.dispose()
