"""Single-iteration durable task worker; scheduling belongs to process supervisor."""

import asyncio
from dataclasses import dataclass
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.infrastructure.database.models import TaskAttempt, TaskRecord
from zentronic.infrastructure.database.models_security import HarnessIdentity
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.observability.metrics import TASK_EXECUTIONS

@dataclass(frozen=True, slots=True)
class TaskExecutionContext:
    """Platform worker identity and explicit, non-inherited task delegation."""

    task_id: UUID
    organization_id: UUID
    worker_id: str
    execution_target: str
    submitted_by_user_id: UUID | None
    submitted_by_service_identity_id: UUID | None
    delegated_scopes: tuple[str, ...]
    attempt_number: int
    cancellation_requested: asyncio.Event

    def require_scope(self, scope: str) -> None:
        """Fail closed when a handler attempts an operation not explicitly delegated."""
        if scope not in self.delegated_scopes:
            raise PermissionError("Task execution lacks the required delegated scope")

    def raise_if_cancelled(self) -> None:
        """Allow cooperative handlers to stop promptly after a cancellation request."""
        if self.cancellation_requested.is_set():
            raise asyncio.CancelledError


TaskHandler = Callable[[TaskExecutionContext, dict[str, Any]], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class TaskHandlerRegistration:
    """Operator-registered handler contract with required delegated scopes."""

    handler: TaskHandler
    required_scopes: tuple[str, ...]
    allowed_execution_targets: tuple[str, ...] = ("platform",)

    def __post_init__(self) -> None:
        """Reject empty handlers, malformed scopes, and unknown target types."""
        import re

        scope_pattern = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")
        if not callable(self.handler):
            raise ValueError("Task handler must be callable")
        if any(not scope_pattern.fullmatch(scope) for scope in self.required_scopes):
            raise ValueError("Task handler required scopes are invalid")
        if not self.allowed_execution_targets or any(
            target not in {"platform", "harness"}
            for target in self.allowed_execution_targets
        ):
            raise ValueError("Task handler execution targets are invalid")


class TaskWorker:
    """Claim, execute outside transactions, and persist task outcomes."""

    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        handlers: dict[str, TaskHandlerRegistration],
        *,
        worker_id: str,
        lease_seconds: int = 60,
    ) -> None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("Invalid worker identity")
        if not 15 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 15 and 3600")
        self._factory = factory
        self._handlers = handlers
        self._worker_id = worker_id
        self._lease_seconds = lease_seconds
        self._queue = PostgresTaskQueue()

    async def _heartbeat(
        self,
        task_id: UUID,
        stopped: asyncio.Event,
        cancellation_requested: asyncio.Event,
    ) -> None:
        """Renew an owned lease until execution completes or ownership is lost."""

        interval = max(5, self._lease_seconds // 3)
        while True:
            try:
                await asyncio.wait_for(stopped.wait(), timeout=interval)
                return
            except TimeoutError:
                async with self._factory() as session, session.begin():
                    if await self._queue.cancellation_requested(
                        session, task_id=task_id, worker_id=self._worker_id
                    ):
                        cancellation_requested.set()
                        return
                    renewed = await self._queue.renew(
                        session,
                        task_id=task_id,
                        worker_id=self._worker_id,
                        lease_seconds=self._lease_seconds,
                    )
                if not renewed:
                    cancellation_requested.set()
                    return

    async def run_once(self) -> bool:
        """Execute one available task; return False when the queue is empty."""

        cancellation_requested = asyncio.Event()
        async with self._factory() as session, session.begin():
            await self._queue.recover_expired(session)
            task = await self._queue.claim(
                session, worker_id=self._worker_id, lease_seconds=self._lease_seconds
            )
            if task is None:
                return False
            target_available = (
                task.execution_target == "platform"
                or "harness:execute" in task.delegated_scopes
            )
            if target_available and task.execution_target != "platform":
                prefix, separator, raw_id = task.execution_target.partition(":")
                try:
                    harness_id = UUID(raw_id) if prefix == "harness" and separator else None
                except ValueError:
                    harness_id = None
                target_available = harness_id is not None and await session.scalar(
                    select(HarnessIdentity.id).where(
                        HarnessIdentity.id == harness_id,
                        HarnessIdentity.organization_id == task.organization_id,
                        HarnessIdentity.is_active.is_(True),
                        HarnessIdentity.revoked_at.is_(None),
                    )
                ) is not None
            task_id = task.id
            task_type = task.task_type
            payload = dict(task.payload)
            execution_context = TaskExecutionContext(
                task_id=task.id,
                organization_id=task.organization_id,
                worker_id=self._worker_id,
                execution_target=task.execution_target,
                submitted_by_user_id=task.submitted_by_user_id,
                submitted_by_service_identity_id=task.submitted_by_service_identity_id,
                delegated_scopes=tuple(task.delegated_scopes),
                attempt_number=task.attempts,
                cancellation_requested=cancellation_requested,
            )
            attempt = TaskAttempt(
                task_id=task_id,
                worker_id=self._worker_id,
                attempt_number=task.attempts,
                status="running",
            )
            session.add(attempt)
            await session.flush()
            attempt_id = attempt.id

        stopped = asyncio.Event()
        heartbeat = asyncio.create_task(
            self._heartbeat(task_id, stopped, cancellation_requested)
        )
        try:
            registration = self._handlers.get(task_type)
            target_type = task.execution_target.partition(":")[0]
            if not target_available:
                error_code = "HARNESS_UNAVAILABLE"
            elif registration is None:
                error_code = "HANDLER_NOT_REGISTERED"
            elif target_type not in registration.allowed_execution_targets:
                error_code = "TASK_TARGET_NOT_ALLOWED"
            elif any(
                scope not in execution_context.delegated_scopes
                for scope in registration.required_scopes
            ):
                error_code = "TASK_DELEGATION_INSUFFICIENT"
            else:
                try:
                    await registration.handler(execution_context, payload)
                except asyncio.CancelledError:
                    error_code = "TASK_CANCELLED"
                except Exception as exc:
                    error_code = type(exc).__name__
                else:
                    error_code = ""
        finally:
            stopped.set()
            try:
                await heartbeat
            except Exception:
                error_code = "HEARTBEAT_FAILED"

        async with self._factory() as session, session.begin():
            if error_code:
                updated = await self._queue.fail(
                    session,
                    task_id=task_id,
                    worker_id=self._worker_id,
                    error_code=error_code[:120],
                )
            else:
                updated = await self._queue.complete(
                    session, task_id=task_id, worker_id=self._worker_id
                )
            attempt_record = await session.get(TaskAttempt, attempt_id)
            task_status = await session.scalar(
                select(TaskRecord.status).where(TaskRecord.id == task_id)
            )
            cancelled = task_status == "cancelled"
            if attempt_record is not None:
                attempt_record.status = (
                    "abandoned"
                    if not updated
                    else "cancelled"
                    if cancelled
                    else "failed"
                    if error_code
                    else "completed"
                )
                attempt_record.error = (
                    "LEASE_LOST"
                    if not updated
                    else "TASK_CANCELLED"
                    if cancelled
                    else error_code or None
                )
                attempt_record.finished_at = datetime.now(UTC)
            outcome = (
                "lease_lost"
                if not updated
                else "cancelled"
                if cancelled
                else "failure"
                if error_code
                else "success"
            )
            TASK_EXECUTIONS.labels(outcome).inc()
        return True

    async def run_forever(
        self,
        stop_event: asyncio.Event,
        *,
        poll_interval_seconds: float = 1.0,
    ) -> None:
        """Run until signalled; finish the current task before stopping claims."""
        if not 0.1 <= poll_interval_seconds <= 60:
            raise ValueError("Poll interval must be between 0.1 and 60 seconds")
        while not stop_event.is_set():
            processed = await self.run_once()
            if not processed:
                try:
                    await asyncio.wait_for(
                        stop_event.wait(), timeout=poll_interval_seconds
                    )
                except TimeoutError:
                    continue
