"""PostgreSQL acceptance tests for supervised platform task execution."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import TaskAttempt, TaskRecord
from zentronic.infrastructure.database.models_identity import Organization
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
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


@pytest.mark.asyncio
async def test_worker_shutdown_is_bounded_and_expired_lease_is_recoverable() -> None:
    """A stuck handler is cancelled on shutdown and its lease can be recovered."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    task_type = f"acceptance.shutdown.{uuid4().hex}"
    handler_started = asyncio.Event()

    async def handler(context, payload: dict[str, object]) -> None:
        handler_started.set()
        await asyncio.Event().wait()

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-shutdown-{uuid4()}")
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
            shutdown_grace_seconds=1,
        )
        stop_event = asyncio.Event()
        supervisor = asyncio.create_task(worker.run_forever(stop_event, poll_interval_seconds=0.1))
        await asyncio.wait_for(handler_started.wait(), timeout=5)
        stop_event.set()
        await asyncio.wait_for(supervisor, timeout=3)

        async with factory() as session, session.begin():
            persisted = await session.get(TaskRecord, task_id)
            assert persisted is not None
            assert persisted.status == "leased"
            persisted.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await session.flush()
            recovered = await PostgresTaskQueue().recover_expired(session)
            assert recovered >= 1

        async with factory() as session:
            persisted = await session.get(TaskRecord, task_id)
            attempt = await session.scalar(
                select(TaskAttempt).where(TaskAttempt.task_id == task_id)
            )
            assert persisted is not None
            assert persisted.status == "pending"
            assert attempt is not None
            assert attempt.status == "abandoned"
            assert attempt.error == "LEASE_EXPIRED"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_cancels_handler_and_fences_lost_lease() -> None:
    """A worker stops after lease ownership changes and cannot overwrite the new owner."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    task_type = f"acceptance.lease-loss.{uuid4().hex}"
    worker_id = f"acceptance-worker-{uuid4()}"
    handler_started = asyncio.Event()
    handler_cancelled = asyncio.Event()

    async def handler(context, payload: dict[str, object]) -> None:
        handler_started.set()
        try:
            await asyncio.Event().wait()
        finally:
            handler_cancelled.set()

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-lease-loss-{uuid4()}")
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
            worker_id=worker_id,
            lease_seconds=15,
            cancellation_grace_seconds=1,
        )
        running = asyncio.create_task(worker.run_once())
        await asyncio.wait_for(handler_started.wait(), timeout=5)

        async with factory() as session, session.begin():
            persisted = await session.get(TaskRecord, task_id)
            assert persisted is not None
            assert persisted.worker_id == worker_id
            persisted.worker_id = "replacement-worker"

        await asyncio.wait_for(handler_cancelled.wait(), timeout=8)
        assert await asyncio.wait_for(running, timeout=3) is True

        async with factory() as session, session.begin():
            persisted = await session.get(TaskRecord, task_id)
            attempt = await session.scalar(
                select(TaskAttempt).where(TaskAttempt.task_id == task_id)
            )
            assert persisted is not None
            assert persisted.status == "leased"
            assert persisted.worker_id == "replacement-worker"
            assert attempt is not None
            assert attempt.status == "abandoned"
            assert attempt.error == "LEASE_LOST"
            persisted.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await session.flush()
            recovered = await PostgresTaskQueue().recover_expired(session)
            assert recovered >= 1

        async with factory() as session:
            persisted = await session.get(TaskRecord, task_id)
            assert persisted is not None
            assert persisted.status == "pending"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_restart_recovers_orphaned_attempt_after_process_loss() -> None:
    """A replacement worker recovers an expired lease left by a vanished process."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    task_type = f"acceptance.process-loss.{uuid4().hex}"
    crashed_worker_id = f"crashed-worker-{uuid4()}"
    replacement_worker_id = f"replacement-worker-{uuid4()}"
    handled: list[int] = []

    async def handler(context, payload: dict[str, object]) -> None:
        handled.append(context.attempt_number)

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-process-loss-{uuid4()}")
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
            claimed = await PostgresTaskQueue().claim(
                session,
                worker_id=crashed_worker_id,
                lease_seconds=5,
                task_types=(task_type,),
            )
            assert claimed is not None
            session.add(
                TaskAttempt(
                    task_id=task_id,
                    worker_id=crashed_worker_id,
                    attempt_number=1,
                    status="running",
                )
            )

        # Model a process disappearing without running worker cleanup.
        async with factory() as session, session.begin():
            persisted = await session.get(TaskRecord, task_id)
            assert persisted is not None
            persisted.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)

        replacement = TaskWorker(
            factory,
            {task_type: TaskHandlerRegistration(handler=handler, required_scopes=())},
            worker_id=replacement_worker_id,
        )
        assert await replacement.run_once() is True

        async with factory() as session:
            persisted = await session.get(TaskRecord, task_id)
            attempts = list(
                (
                    await session.scalars(
                        select(TaskAttempt)
                        .where(TaskAttempt.task_id == task_id)
                        .order_by(TaskAttempt.attempt_number)
                    )
                ).all()
            )
            assert persisted is not None
            assert persisted.status == "completed"
            assert persisted.attempts == 2
            assert [
                (attempt.attempt_number, attempt.status, attempt.error) for attempt in attempts
            ] == [
                (1, "abandoned", "LEASE_EXPIRED"),
                (2, "completed", None),
            ]
            assert handled == [2]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_workers_claim_a_task_only_once() -> None:
    """Two independent workers cannot claim or execute the same pending task."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    task_type = f"acceptance.concurrent-claim.{uuid4().hex}"
    worker_ids = (f"concurrent-worker-a-{uuid4()}", f"concurrent-worker-b-{uuid4()}")
    handled: list[tuple[str, int]] = []

    async def handler(context, payload: dict[str, object]) -> None:
        handled.append((str(context.task_id), context.attempt_number))
        await asyncio.sleep(0.05)

    registration = TaskHandlerRegistration(handler=handler, required_scopes=())
    workers = [
        TaskWorker(factory, {task_type: registration}, worker_id=worker_id)
        for worker_id in worker_ids
    ]

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-concurrent-claim-{uuid4()}")
            session.add(organization)
            await session.flush()
            task = TaskRecord(
                organization_id=organization.id,
                task_type=task_type,
                payload={"value": "single-claim"},
                max_attempts=2,
            )
            session.add(task)
            await session.flush()
            task_id = task.id

        results = await asyncio.gather(*(worker.run_once() for worker in workers))
        assert sorted(results) == [False, True]
        assert handled == [(str(task_id), 1)]

        async with factory() as session:
            persisted = await session.get(TaskRecord, task_id)
            attempts = list(
                (
                    await session.scalars(
                        select(TaskAttempt).where(TaskAttempt.task_id == task_id)
                    )
                ).all()
            )
            assert persisted is not None
            assert persisted.status == "completed"
            assert persisted.attempts == 1
            assert len(attempts) == 1
            assert attempts[0].status == "completed"
            assert attempts[0].worker_id in worker_ids
    finally:
        await engine.dispose()
