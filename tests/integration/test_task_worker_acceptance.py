"""PostgreSQL acceptance coverage for supervised platform task execution and retry."""

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models import TaskAttempt, TaskRecord
from zentronic.infrastructure.database.models_identity import Organization
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.infrastructure.tasks.worker import (
    TaskExecutionContext,
    TaskHandlerRegistration,
    TaskWorker,
)


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Task worker acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_platform_worker_executes_records_attempts_and_retries() -> None:
    """Run a real worker iteration against PostgreSQL and verify durable retry state."""
    settings = get_settings()
    engine = create_database_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    calls = 0
    observed: list[tuple[int, dict[str, object]]] = []

    async def handler(context: TaskExecutionContext, payload: dict[str, object]) -> None:
        nonlocal calls
        calls += 1
        observed.append((context.attempt_number, payload))
        if calls == 1:
            raise RuntimeError("transient test failure")

    task_id: UUID | None = None
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-acceptance-{uuid4()}")
            session.add(organization)
            await session.flush()
            task = await PostgresTaskQueue().submit(
                session,
                organization_id=organization.id,
                task_type="acceptance.retry",
                payload={"value": "durable"},
                idempotency_key=f"worker-{uuid4()}",
            )
            task_id = task.id

        worker = TaskWorker(
            factory,
            {"acceptance.retry": TaskHandlerRegistration(handler, required_scopes=())},
            worker_id=f"acceptance-{uuid4()}",
            lease_seconds=15,
            organization_id=organization.id,
        )
        assert task_id is not None
        assert await worker.run_once() is True
        async with factory() as session, session.begin():
            task = await session.get(TaskRecord, task_id)
            assert task is not None
            assert task.status == "pending"
            assert task.attempts == 1
            assert task.last_error == "RuntimeError"
            task.available_at = datetime.now(UTC) - timedelta(seconds=1)

        assert await worker.run_once() is True
        async with factory() as session:
            task = await session.get(TaskRecord, task_id)
            assert task is not None
            assert task.status == "completed"
            assert task.attempts == 2
            attempts = list(
                (
                    await session.scalars(
                        select(TaskAttempt)
                        .where(TaskAttempt.task_id == task_id)
                        .order_by(TaskAttempt.attempt_number)
                    )
                ).all()
            )
            assert [attempt.status for attempt in attempts] == ["failed", "completed"]
            assert [attempt.attempt_number for attempt in attempts] == [1, 2]

        assert observed == [
            (1, {"value": "durable"}),
            (2, {"value": "durable"}),
        ]
    finally:
        await engine.dispose()
