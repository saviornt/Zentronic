"""Single-iteration durable task worker; scheduling belongs to process supervisor."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.infrastructure.database.models import TaskAttempt, TaskRecord
from zentronic.infrastructure.tasks.interfaces import TaskQueue
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.observability.metrics import TASK_EXECUTIONS


@dataclass(frozen=True, slots=True)
class TaskExecutionContext:
    """Platform worker identity and explicit, non-inherited task delegation.

    Attributes:
        task_id: Durable task identifier.
        organization_id: Tenant owning the task.
        worker_id: Process identity holding the claim.
        execution_target: Registered execution boundary.
        submitted_by_user_id: Original human submitter, if applicable.
        submitted_by_service_identity_id: Original service submitter, if applicable.
        delegated_scopes: Explicit permissions available to the handler.
        attempt_number: Current delivery attempt number.
        cancellation_requested: Cooperative cancellation signal shared with the handler.

    """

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
        """Require an explicitly delegated scope before a handler performs an operation.

        Args:
            scope: Canonical resource:action scope required by the operation.

        Raises:
            PermissionError: If the scope was not delegated to this task attempt.
        """
        if scope not in self.delegated_scopes:
            raise PermissionError("Task execution lacks the required delegated scope")

    def raise_if_cancelled(self) -> None:
        """Raise cancellation when the worker has requested that the handler stop.

        Raises:
            asyncio.CancelledError: If cancellation has been requested.
        """
        if self.cancellation_requested.is_set():
            raise asyncio.CancelledError


TaskHandler = Callable[[TaskExecutionContext, dict[str, Any]], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class TaskHandlerRegistration:
    """Operator-registered handler contract with required delegated scopes.

    Attributes:
        handler: Asynchronous callable receiving the execution context and payload.
        required_scopes: Delegated permissions required before invocation.
        allowed_execution_targets: Permitted target types; Phase 1 accepts platform only.

    """

    handler: TaskHandler
    required_scopes: tuple[str, ...]
    allowed_execution_targets: tuple[str, ...] = ("platform",)

    def __post_init__(self) -> None:
        """Reject empty handlers, malformed scopes, and unknown target types.

        Raises:
            ValueError: If the handler, required scopes, or execution targets are invalid.
        """
        scope_pattern = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")
        if not callable(self.handler):
            raise ValueError("Task handler must be callable")
        if any(not scope_pattern.fullmatch(scope) for scope in self.required_scopes):
            raise ValueError("Task handler required scopes are invalid")
        if not self.allowed_execution_targets or any(
            target != "platform" for target in self.allowed_execution_targets
        ):
            raise ValueError("Phase 1 platform workers may execute platform-targeted handlers only")


class TaskWorker:
    """Claim, execute outside transactions, and persist task outcomes.

    Each iteration recovers expired leases before claiming eligible tasks. Handlers
    must tolerate retries and cooperate with cancellation; loss of a lease prevents
    stale completion but cannot undo external side effects.

    """

    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        handlers: dict[str, TaskHandlerRegistration],
        *,
        worker_id: str,
        lease_seconds: int = 60,
        cancellation_grace_seconds: int = 10,
        shutdown_grace_seconds: int = 30,
        organization_id: UUID | None = None,
        queue: TaskQueue | None = None,
    ) -> None:
        """Configure a worker with explicit handlers and bounded lifecycle timings.

        Args:
            factory: Session factory used for short database transactions.
            handlers: Allow-listed task handler registrations keyed by task type.
            worker_id: Stable identifier for this worker process.
            lease_seconds: Duration for which a claimed task lease remains valid.
            cancellation_grace_seconds: Maximum time allowed for cooperative cancellation.
            shutdown_grace_seconds: Maximum time allowed for an active task during shutdown.
            organization_id: Optional tenant scope for queue claims.
            queue: Optional queue adapter; defaults to the PostgreSQL implementation.

        Raises:
            ValueError: If worker identity or lifecycle timing values are invalid.
        """
        if not worker_id or len(worker_id) > 128:
            raise ValueError("Invalid worker identity")
        if not 15 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 15 and 3600")
        if not 0 <= cancellation_grace_seconds <= 60:
            raise ValueError("cancellation grace must be between 0 and 60 seconds")
        if not 1 <= shutdown_grace_seconds <= 300:
            raise ValueError("shutdown grace must be between 1 and 300 seconds")
        self._factory = factory
        self._handlers = handlers
        self._worker_id = worker_id
        self._lease_seconds = lease_seconds
        self._cancellation_grace_seconds = cancellation_grace_seconds
        self._shutdown_grace_seconds = shutdown_grace_seconds
        self._organization_id = organization_id
        self._queue = queue if queue is not None else PostgresTaskQueue()

    async def _heartbeat(
        self,
        task_id: UUID,
        stopped: asyncio.Event,
        cancellation_requested: asyncio.Event,
    ) -> str | None:
        """Renew an owned lease and signal when execution should stop.

        Args:
            task_id: Identifier of the task whose lease is being renewed.
            stopped: Event set when the execution loop no longer needs heartbeats.
            cancellation_requested: Event shared with the handler for cooperative cancellation.

        Returns:
            The stop reason, or None when the worker stopped the heartbeat normally.
        """

        interval = max(5, self._lease_seconds // 3)
        while True:
            try:
                await asyncio.wait_for(stopped.wait(), timeout=interval)
                return None
            except TimeoutError:
                async with self._factory() as session, session.begin():
                    if await self._queue.cancellation_requested(
                        session, task_id=task_id, worker_id=self._worker_id
                    ):
                        cancellation_requested.set()
                        return "cancelled"
                    renewed = await self._queue.renew(
                        session,
                        task_id=task_id,
                        worker_id=self._worker_id,
                        lease_seconds=self._lease_seconds,
                    )
                if not renewed:
                    cancellation_requested.set()
                    return "lease_lost"

    async def run_once(self) -> bool:
        """Claim, execute, and persist one task outcome.

        The handler runs outside database transactions. Lease renewal and final
        completion/failure are persisted through the queue contract. Attempt metadata is
        persisted separately from handler execution. A lost claim is recorded as
        abandoned rather than accepted as a successful completion.

        Returns:
            True when a task was claimed and processed; False when no eligible task is found.

        Raises:
            RuntimeError: If the queue returns a non-platform execution target.
        """

        cancellation_requested = asyncio.Event()
        async with self._factory() as session, session.begin():
            await self._queue.recover_expired(session, organization_id=self._organization_id)
            task = await self._queue.claim(
                session,
                worker_id=self._worker_id,
                lease_seconds=self._lease_seconds,
                organization_id=self._organization_id,
                task_types=tuple(self._handlers),
            )
            if task is None:
                return False
            if task.execution_target != "platform":
                raise RuntimeError("Platform task queue returned a non-platform execution target")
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
        heartbeat = asyncio.create_task(self._heartbeat(task_id, stopped, cancellation_requested))
        error_code = ""
        handler_task: asyncio.Future[None] | None = None
        try:
            registration = self._handlers.get(task_type)
            target_type = task.execution_target.partition(":")[0]
            if registration is None:
                error_code = "HANDLER_NOT_REGISTERED"
            elif target_type not in registration.allowed_execution_targets:
                error_code = "TASK_TARGET_NOT_ALLOWED"
            elif any(
                scope not in execution_context.delegated_scopes
                for scope in registration.required_scopes
            ):
                error_code = "TASK_DELEGATION_INSUFFICIENT"
            else:
                handler_task = asyncio.ensure_future(
                    registration.handler(execution_context, payload)
                )
                done, _ = await asyncio.wait(
                    {handler_task, heartbeat},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if heartbeat in done and not stopped.is_set():
                    try:
                        heartbeat_reason = heartbeat.result()
                    except Exception:
                        heartbeat_reason = "lease_lost"
                    if heartbeat_reason == "cancelled":
                        try:
                            await asyncio.wait_for(
                                handler_task,
                                timeout=self._cancellation_grace_seconds,
                            )
                        except Exception:
                            if not handler_task.done():
                                handler_task.cancel()
                                await asyncio.gather(handler_task, return_exceptions=True)
                        except asyncio.CancelledError:
                            pass
                        error_code = "TASK_CANCELLED"
                    else:
                        handler_task.cancel()
                        await asyncio.gather(handler_task, return_exceptions=True)
                        error_code = "LEASE_LOST"
                else:
                    try:
                        await handler_task
                    except asyncio.CancelledError:
                        error_code = "TASK_CANCELLED"
                    except Exception as exc:
                        error_code = type(exc).__name__
        finally:
            if handler_task is not None and not handler_task.done():
                handler_task.cancel()
                await asyncio.gather(handler_task, return_exceptions=True)
            stopped.set()
            if not heartbeat.done():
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
        """Stop claiming work on signal and bound the grace period for active work.

        Cancel active execution after the configured shutdown grace. Expired claims
        are recoverable by a later worker or maintenance pass; handlers must not
        suppress cancellation indefinitely.

        Args:
            stop_event: Event set by the process supervisor to request shutdown.
            poll_interval_seconds: Delay between empty-queue polls.

        Raises:
            ValueError: If the polling interval is outside the supported range.
        """
        if not 0.1 <= poll_interval_seconds <= 60:
            raise ValueError("Poll interval must be between 0.1 and 60 seconds")
        while not stop_event.is_set():
            run_task = asyncio.create_task(self.run_once())
            stop_task = asyncio.create_task(stop_event.wait())
            done, _ = await asyncio.wait(
                {run_task, stop_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if stop_task in done and not run_task.done():
                try:
                    await asyncio.wait_for(run_task, timeout=self._shutdown_grace_seconds)
                except TimeoutError:
                    run_task.cancel()
                    await asyncio.gather(run_task, return_exceptions=True)
                finally:
                    if not stop_task.done():
                        stop_task.cancel()
                    await asyncio.gather(stop_task, return_exceptions=True)
                break
            stop_task.cancel()
            await asyncio.gather(stop_task, return_exceptions=True)
            processed = run_task.result()
            if not processed:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=poll_interval_seconds)
                except TimeoutError:
                    continue
