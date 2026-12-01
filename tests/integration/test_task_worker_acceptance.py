"""PostgreSQL acceptance coverage for supervised platform task execution and retry."""

import asyncio
import os
import signal
from pathlib import Path
import sys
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


@pytest.mark.asyncio
async def test_worker_shutdown_is_bounded_and_expired_lease_is_recovered() -> None:
    """A stuck handler is cancelled at shutdown and its durable attempt is abandoned."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    started = asyncio.Event()
    never_finish = asyncio.Event()
    organization_id: UUID | None = None
    task_id: UUID | None = None

    async def blocked_handler(context: TaskExecutionContext, payload: dict[str, object]) -> None:
        started.set()
        await never_finish.wait()

    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-shutdown-{uuid4()}")
            session.add(organization)
            await session.flush()
            organization_id = organization.id
            task = await PostgresTaskQueue().submit(
                session,
                organization_id=organization.id,
                task_type="acceptance.blocked",
                payload={},
                idempotency_key=f"shutdown-{uuid4()}",
            )
            task_id = task.id

        assert organization_id is not None
        assert task_id is not None
        worker = TaskWorker(
            factory,
            {"acceptance.blocked": TaskHandlerRegistration(blocked_handler, required_scopes=())},
            worker_id=f"shutdown-{uuid4()}",
            lease_seconds=15,
            shutdown_grace_seconds=1,
            organization_id=organization_id,
        )
        stop_event = asyncio.Event()
        runner = asyncio.create_task(worker.run_forever(stop_event, poll_interval_seconds=0.1))
        await asyncio.wait_for(started.wait(), timeout=5)
        stop_event.set()
        await asyncio.wait_for(runner, timeout=5)

        async with factory() as session, session.begin():
            task = await session.get(TaskRecord, task_id)
            assert task is not None
            assert task.status == "leased"
            task.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await session.flush()
            assert (
                await PostgresTaskQueue().recover_expired(session, organization_id=organization_id)
                == 1
            )

        async with factory() as session:
            task = await session.get(TaskRecord, task_id)
            assert task is not None
            assert task.status == "pending"
            attempts = list(
                (
                    await session.scalars(select(TaskAttempt).where(TaskAttempt.task_id == task_id))
                ).all()
            )
            assert len(attempts) == 1
            assert attempts[0].status == "abandoned"
            assert attempts[0].error == "LEASE_EXPIRED"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_hard_killed_worker_is_recovered_by_replacement_process(tmp_path) -> None:
    """A supervisor backs off, restarts a killed worker, and recovers its durable lease."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    marker = tmp_path / "worker-process"
    root = Path(__file__).resolve().parents[2]
    handler_path = str(Path(__file__).resolve().parent)
    existing_pythonpath = os.environ.get("PYTHONPATH", "")
    env = {
        **os.environ,
        "ZENTRONIC_TASK_HANDLERS": "worker_process_handlers:build_handlers",
        "PYTHONPATH": os.pathsep.join(
            value for value in (handler_path, str(root), existing_pythonpath) if value
        ),
    }
    env.pop("ZENTRONIC_WORKER_ID", None)
    supervisor: asyncio.subprocess.Process | None = None

    async def wait_for_marker(
        path: Path, process: asyncio.subprocess.Process, timeout: float = 20
    ) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if path.exists():
                return
            if process.returncode is not None:
                _, stderr = await process.communicate()
                raise AssertionError(
                    f"Worker exited before creating {path.name}: "
                    f"{stderr.decode('utf-8', errors='replace')}"
                )
            await asyncio.sleep(0.05)
        raise AssertionError(f"Worker did not create {path.name} within {timeout} seconds")

    task_id: UUID | None = None
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-process-kill-{uuid4()}")
            session.add(organization)
            await session.flush()
            task = await PostgresTaskQueue().submit(
                session,
                organization_id=organization.id,
                task_type="acceptance.process_kill",
                payload={"mode": "block", "marker": str(marker)},
                idempotency_key=f"process-kill-{uuid4()}",
            )
            task_id = task.id

        env["ZENTRONIC_WORKER_ORGANIZATION_ID"] = str(organization.id)
        env.pop("ZENTRONIC_WORKER_CROSS_TENANT_DISPATCH", None)
        supervisor = await asyncio.create_subprocess_exec(
            sys.executable,
            str(root / "scripts" / "reference_worker_supervisor.py"),
            cwd=root,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        assert supervisor.stdout is not None
        first_line = await asyncio.wait_for(supervisor.stdout.readline(), timeout=10)
        first_pid = int(first_line.removeprefix(b"worker_pid="))
        assert first_pid > 1
        await wait_for_marker(marker.with_suffix(".started"), supervisor)
        first_worker_id = marker.with_suffix(".started").read_text(encoding="utf-8")

        killed_at = asyncio.get_running_loop().time()
        os.kill(first_pid, signal.SIGKILL)

        assert task_id is not None
        async with factory() as session, session.begin():
            task = await session.get(TaskRecord, task_id)
            assert task is not None
            assert task.status == "leased"
            assert task.worker_id == first_worker_id
            task.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            task.payload = {**task.payload, "mode": "complete"}

        backoff = await asyncio.wait_for(supervisor.stdout.readline(), timeout=5)
        assert backoff.strip() == b"worker_restart_delay_seconds=1"
        second_line = await asyncio.wait_for(supervisor.stdout.readline(), timeout=5)
        second_pid = int(second_line.removeprefix(b"worker_pid="))
        assert second_pid != first_pid
        assert asyncio.get_running_loop().time() - killed_at >= 0.9
        await wait_for_marker(marker.with_suffix(".completed"), supervisor)
        second_worker_id = marker.with_suffix(".completed").read_text(encoding="utf-8")
        assert second_worker_id != first_worker_id

        completion_deadline = asyncio.get_running_loop().time() + 10
        while asyncio.get_running_loop().time() < completion_deadline:
            async with factory() as status_session:
                recovered_task = await status_session.get(TaskRecord, task_id)
                if recovered_task is not None and recovered_task.status == "completed":
                    break
            await asyncio.sleep(0.05)
        else:
            raise AssertionError("Replacement worker did not persist task completion")

        async with factory() as session:
            task = await session.get(TaskRecord, task_id)
            assert task is not None
            assert task.status == "completed"
            assert task.worker_id is None
            attempts = list(
                (
                    await session.scalars(
                        select(TaskAttempt)
                        .where(TaskAttempt.task_id == task_id)
                        .order_by(TaskAttempt.attempt_number)
                    )
                ).all()
            )
            assert [attempt.status for attempt in attempts] == ["abandoned", "completed"]
            assert [attempt.worker_id for attempt in attempts] == [
                first_worker_id,
                second_worker_id,
            ]

        async with factory() as session, session.begin():
            assert not await PostgresTaskQueue().complete(
                session, task_id=task_id, worker_id=first_worker_id
            )
        supervisor.terminate()
        assert await asyncio.wait_for(supervisor.wait(), timeout=15) == 0
    finally:
        if supervisor is not None and supervisor.returncode is None:
            supervisor.terminate()
            await asyncio.wait_for(supervisor.wait(), timeout=15)
        await engine.dispose()


@pytest.mark.asyncio
async def test_platform_worker_never_claims_harness_targeted_tasks() -> None:
    """A registered platform handler cannot claim a valid harness-targeted queue row."""
    engine = create_database_engine(get_settings())
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def handler(context: TaskExecutionContext, payload: dict[str, object]) -> None:
        raise AssertionError("Platform worker must never invoke a harness-targeted task")

    task_id: UUID | None = None
    organization_id: UUID | None = None
    try:
        async with factory() as session, session.begin():
            organization = Organization(name=f"worker-harness-isolation-{uuid4()}")
            session.add(organization)
            await session.flush()
            organization_id = organization.id
            task = await PostgresTaskQueue().submit(
                session,
                organization_id=organization.id,
                task_type="acceptance.harness-isolation",
                payload={},
                execution_target=f"harness:{uuid4()}",
                delegated_scopes=["harness:execute"],
            )
            task_id = task.id

        assert task_id is not None
        assert organization_id is not None
        worker = TaskWorker(
            factory,
            {
                "acceptance.harness-isolation": TaskHandlerRegistration(
                    handler,
                    required_scopes=(),
                )
            },
            worker_id=f"platform-only-{uuid4()}",
            organization_id=organization_id,
        )
        assert await worker.run_once() is False
        async with factory() as session:
            task = await session.get(TaskRecord, task_id)
            assert task is not None
            assert task.status == "pending"
            assert task.attempts == 0
            assert task.worker_id is None
    finally:
        await engine.dispose()
