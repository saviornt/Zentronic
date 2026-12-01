"""PostgreSQL task queue primitives using row-level locking."""

from datetime import UTC, datetime, timedelta
import json
import re
from uuid import UUID, uuid4

from sqlalchemy import case, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models import TaskAttempt, TaskRecord
from zentronic.infrastructure.database.models_security import HarnessIdentity
from zentronic.infrastructure.database.tenant_scope import bind_tenant_scope

_SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "passwd",
    "secret",
    "secret_value",
    "secret_key",
    "secret_material",
    "client_secret",
    "access_token",
    "refresh_token",
    "id_token",
    "token",
    "api_key",
    "authorization",
    "credential",
    "credentials",
    "private_key",
    "privatekey",
    "bearer_token",
    "cookie",
    "session_cookie",
    "session_token",
    "database_url",
    "connection_string",
    "smtp_password",
}
_SCOPE = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")


class PostgresTaskQueue:
    """Persist and lease tasks without treating a transient queue as authority."""

    async def submit(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        task_type: str,
        payload: dict[str, object],
        idempotency_key: str | None = None,
        max_attempts: int = 5,
        submitted_by_user_id: UUID | None = None,
        submitted_by_service_identity_id: UUID | None = None,
        execution_target: str = "platform",
        delegated_scopes: list[str] | None = None,
    ) -> TaskRecord:
        """Insert a durable task or reuse an identical submission.

        The caller owns authorization and transaction commit. Idempotency is
        scoped to the organization; conflicting requests are rejected.

        Args:
            session: Active session in the caller-owned transaction.
            organization_id: Organization owning the task.
            task_type: Handler identifier.
            payload: Bounded JSON input without embedded credentials.
            idempotency_key: Optional key for replaying the same request.
            max_attempts: Maximum permitted attempts, from 1 to 20.
            submitted_by_user_id: Optional initiating user identifier.
            submitted_by_service_identity_id: Optional initiating service identity.
            execution_target: Platform or harness UUID target.
            delegated_scopes: Bounded permissions already delegated by the caller.

        Returns:
            The inserted or matching existing task.

        Raises:
            ValueError: If input is invalid or idempotency conflicts.
            RuntimeError: If an inserted or conflicting record cannot be loaded.

        """

        if not task_type or len(task_type) > 160:
            raise ValueError("Invalid task type")
        try:
            serialized_payload = json.dumps(payload, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Task payload must be JSON-serializable") from exc
        if len(serialized_payload.encode("utf-8")) > 1_048_576:
            raise ValueError("Task payload exceeds the 1 MiB limit")

        def contains_sensitive_key(value: object) -> bool:
            if isinstance(value, dict):
                return any(
                    str(key).casefold() in _SENSITIVE_KEYS or contains_sensitive_key(child)
                    for key, child in value.items()
                )
            if isinstance(value, list):
                return any(contains_sensitive_key(child) for child in value)
            return False

        if contains_sensitive_key(payload):
            raise ValueError("Task payload must reference secrets, not embed credentials")
        if not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        if idempotency_key is not None and not 1 <= len(idempotency_key) <= 255:
            raise ValueError("idempotency_key must contain 1 to 255 characters")
        if not execution_target or len(execution_target) > 200:
            raise ValueError("execution_target must contain 1 to 200 characters")
        if submitted_by_user_id is not None and submitted_by_service_identity_id is not None:
            raise ValueError("A task cannot have both human and service initiators")
        if execution_target != "platform":
            prefix, separator, target_id = execution_target.partition(":")
            if prefix != "harness" or not separator:
                raise ValueError("Execution target must be platform or a registered harness")
            try:
                UUID(target_id)
            except ValueError as exc:
                raise ValueError("Harness execution target must contain a UUID") from exc
        scopes = sorted(set(delegated_scopes or []))
        if len(scopes) > 100 or any(not _SCOPE.fullmatch(scope) for scope in scopes):
            raise ValueError("Delegated scopes must be bounded resource:action keys")
        values = {
            "id": uuid4(),
            "organization_id": organization_id,
            "submitted_by_user_id": submitted_by_user_id,
            "submitted_by_service_identity_id": submitted_by_service_identity_id,
            "execution_target": execution_target,
            "delegated_scopes": scopes,
            "task_type": task_type,
            "payload": payload,
            "idempotency_key": idempotency_key,
            "max_attempts": max_attempts,
        }
        if idempotency_key is None:
            task_values = {key: value for key, value in values.items() if key != "idempotency_key"}
            task = TaskRecord(**task_values)
            session.add(task)
            await session.flush()
            return task

        inserted_id = await session.scalar(
            pg_insert(TaskRecord)
            .values(**values)
            .on_conflict_do_nothing(
                index_elements=[
                    TaskRecord.organization_id,
                    TaskRecord.submitted_by_user_id,
                    TaskRecord.submitted_by_service_identity_id,
                    TaskRecord.idempotency_key,
                ],
                index_where=TaskRecord.idempotency_key.is_not(None),
            )
            .returning(TaskRecord.id)
        )
        if inserted_id is not None:
            inserted_task = await session.get(TaskRecord, inserted_id)
            if inserted_task is None:
                raise RuntimeError("Inserted task could not be loaded")
            return inserted_task

        existing = await session.scalar(
            select(TaskRecord)
            .where(
                TaskRecord.organization_id == organization_id,
                TaskRecord.idempotency_key == idempotency_key,
                TaskRecord.submitted_by_user_id == submitted_by_user_id,
                TaskRecord.submitted_by_service_identity_id == submitted_by_service_identity_id,
            )
            .with_for_update()
        )
        if existing is None:
            raise RuntimeError("Idempotent task conflict could not be resolved")
        same_request = (
            existing.task_type == task_type
            and existing.payload == payload
            and existing.execution_target == execution_target
            and existing.delegated_scopes == scopes
            and existing.submitted_by_user_id == submitted_by_user_id
            and existing.submitted_by_service_identity_id == submitted_by_service_identity_id
            and existing.max_attempts == max_attempts
        )
        if not same_request:
            raise ValueError("Idempotency key was already used for a different task request")
        return existing

    async def request_cancel(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        organization_id: UUID,
    ) -> str | None:
        """Request cancellation within the owning organization.

        Pending tasks become cancelled; leased tasks receive cancellation intent.
        The caller owns authorization and transaction commit.

        Args:
            session: Active session in the caller-owned transaction.
            task_id: Identifier of the task.
            organization_id: Organization owning the task.

        Returns:
            The outcome or existing state; None if not found in scope.

        """
        task = await session.scalar(
            select(TaskRecord)
            .where(
                TaskRecord.id == task_id,
                TaskRecord.organization_id == organization_id,
            )
            .with_for_update()
        )
        if task is None:
            return None
        if task.status == "pending":
            task.status = "cancelled"
            task.cancel_requested_at = datetime.now(UTC)
            task.available_at = datetime.now(UTC)
            await session.flush()
            return "cancelled"
        if task.status == "leased":
            task.cancel_requested_at = task.cancel_requested_at or datetime.now(UTC)
            await session.flush()
            return "requested"
        return task.status

    async def execution_target_active(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
    ) -> bool:
        """Check the execution target of a matching leased task.

        This lookup does not verify lease expiry or grant delegated authority.

        Args:
            session: Active session in the caller-owned transaction.
            task_id: Identifier of the task.
            worker_id: Identity of the worker recorded on the lease.

        Returns:
            True for a platform target or active, unrevoked harness in scope.

        """
        row = await session.execute(
            select(
                TaskRecord.organization_id,
                TaskRecord.execution_target,
            ).where(
                TaskRecord.id == task_id,
                TaskRecord.status == "leased",
                TaskRecord.worker_id == worker_id,
            )
        )
        task_scope = row.one_or_none()
        if task_scope is None:
            return False
        organization_id, execution_target = task_scope
        if execution_target == "platform":
            return True
        prefix, separator, raw_id = execution_target.partition(":")
        if prefix != "harness" or not separator:
            return False
        try:
            harness_id = UUID(raw_id)
        except ValueError:
            return False
        await bind_tenant_scope(session, organization_id)
        return (
            await session.scalar(
                select(HarnessIdentity.id).where(
                    HarnessIdentity.id == harness_id,
                    HarnessIdentity.organization_id == organization_id,
                    HarnessIdentity.is_active.is_(True),
                    HarnessIdentity.revoked_at.is_(None),
                )
            )
            is not None
        )

    async def cancellation_requested(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
    ) -> bool:
        """Check cancellation intent for a leased task.

        This check does not establish that the lease is unexpired.

        Args:
            session: Active session in the caller-owned transaction.
            task_id: Identifier of the task.
            worker_id: Identity of the worker recorded on the lease.

        Returns:
            True if the matching leased task has a cancellation request.

        """
        value = await session.scalar(
            select(TaskRecord.cancel_requested_at).where(
                TaskRecord.id == task_id,
                TaskRecord.status == "leased",
                TaskRecord.worker_id == worker_id,
            )
        )
        return value is not None

    async def claim(
        self,
        session: AsyncSession,
        *,
        worker_id: str,
        lease_seconds: int = 60,
        organization_id: UUID | None = None,
        task_types: tuple[str, ...] | None = None,
    ) -> TaskRecord | None:
        """Atomically claim one due platform task using SKIP LOCKED.

        The claim increments attempts and remains subject to caller commit.
        An empty task-type filter claims nothing.

        Args:
            session: Active session in the caller-owned transaction.
            worker_id: Identity of the worker acquiring the lease.
            lease_seconds: Lease duration, from 5 to 3600 seconds.
            organization_id: Optional organization filter; None spans organizations.
            task_types: Optional filter for supported task types.

        Returns:
            The leased task, or None if no eligible task is available.

        Raises:
            ValueError: If worker, duration, or task-type filters are invalid.

        """

        if not worker_id or len(worker_id) > 128 or not 5 <= lease_seconds <= 3600:
            raise ValueError("Invalid worker or lease configuration")
        if task_types is not None and any(not value or len(value) > 160 for value in task_types):
            raise ValueError("Task type filters must contain valid task type names")
        if task_types == ():
            return None
        now = datetime.now(UTC)
        statement = select(TaskRecord).where(
            TaskRecord.status == "pending",
            TaskRecord.execution_target == "platform",
            TaskRecord.available_at <= now,
            TaskRecord.attempts < TaskRecord.max_attempts,
        )
        if organization_id is not None:
            statement = statement.where(TaskRecord.organization_id == organization_id)
        if task_types is not None:
            statement = statement.where(TaskRecord.task_type.in_(task_types))
        task = await session.scalar(
            statement.order_by(TaskRecord.available_at, TaskRecord.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if task is None:
            return None
        task.status = "leased"
        task.worker_id = worker_id
        task.lease_expires_at = now + timedelta(seconds=lease_seconds)
        task.attempts += 1
        await session.flush()
        return task

    async def recover_expired(
        self, session: AsyncSession, *, organization_id: UUID | None = None
    ) -> int:
        """Recover up to 500 expired platform leases.

        Cancel requested tasks first, fail exhausted tasks, and requeue others.
        Settle running attempts as cancelled or abandoned and clear leases.

        Args:
            session: Active session in the caller-owned transaction.
            organization_id: Optional organization filter; None spans organizations.

        Returns:
            Number of tasks recovered.

        """
        now = datetime.now(UTC)
        statement = select(TaskRecord.id).where(
            TaskRecord.status == "leased",
            TaskRecord.execution_target == "platform",
            TaskRecord.lease_expires_at < now,
        )
        if organization_id is not None:
            statement = statement.where(TaskRecord.organization_id == organization_id)
        expired_ids = list(
            (
                await session.scalars(
                    statement.order_by(TaskRecord.lease_expires_at)
                    .with_for_update(skip_locked=True)
                    .limit(500)
                )
            ).all()
        )
        if not expired_ids:
            return 0
        await session.execute(
            update(TaskRecord)
            .where(TaskRecord.id.in_(expired_ids))
            .values(
                status=case(
                    (TaskRecord.cancel_requested_at.is_not(None), "cancelled"),
                    (TaskRecord.attempts >= TaskRecord.max_attempts, "failed"),
                    else_="pending",
                ),
                worker_id=None,
                lease_expires_at=None,
                available_at=now,
            )
        )
        cancelled_ids = select(TaskRecord.id).where(
            TaskRecord.id.in_(expired_ids),
            TaskRecord.cancel_requested_at.is_not(None),
        )
        await session.execute(
            update(TaskAttempt)
            .where(
                TaskAttempt.task_id.in_(expired_ids),
                TaskAttempt.status == "running",
            )
            .values(
                status=case(
                    (TaskAttempt.task_id.in_(cancelled_ids), "cancelled"),
                    else_="abandoned",
                ),
                error=case(
                    (TaskAttempt.task_id.in_(cancelled_ids), "TASK_CANCELLED"),
                    else_="LEASE_EXPIRED",
                ),
                finished_at=now,
            )
        )
        return len(expired_ids)

    async def renew(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
        lease_seconds: int = 60,
    ) -> bool:
        """Extend a currently owned, unexpired lease.

        Cancellation prevents renewal.

        Args:
            session: Active session in the caller-owned transaction.
            task_id: Identifier of the task.
            worker_id: Identity of the worker recorded on the lease.
            lease_seconds: Requested lease duration in seconds.

        Returns:
            True if the lease was renewed.

        Raises:
            ValueError: If the requested lease duration is invalid.

        """

        if not 5 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 5 and 3600")
        now = datetime.now(UTC)
        result = await session.execute(
            update(TaskRecord)
            .where(
                TaskRecord.id == task_id,
                TaskRecord.status == "leased",
                TaskRecord.worker_id == worker_id,
                TaskRecord.lease_expires_at > now,
                TaskRecord.cancel_requested_at.is_(None),
            )
            .values(lease_expires_at=now + timedelta(seconds=lease_seconds))
            .returning(TaskRecord.id)
        )
        return result.scalar_one_or_none() is not None

    async def complete(self, session: AsyncSession, *, task_id: UUID, worker_id: str) -> bool:
        """Settle a task under a live worker lease.

        A pending cancellation takes precedence over successful completion.

        Args:
            session: Active session in the caller-owned transaction.
            task_id: Identifier of the task.
            worker_id: Identity of the worker recorded on the lease.

        Returns:
            True if the task was settled; False if the lease was lost.

        """

        now = datetime.now(UTC)
        result = await session.execute(
            update(TaskRecord)
            .where(
                TaskRecord.id == task_id,
                TaskRecord.status == "leased",
                TaskRecord.worker_id == worker_id,
                TaskRecord.lease_expires_at > now,
            )
            .values(
                status=case(
                    (TaskRecord.cancel_requested_at.is_not(None), "cancelled"),
                    else_="completed",
                ),
                worker_id=None,
                lease_expires_at=None,
            )
            .returning(TaskRecord.id)
        )
        return result.scalar_one_or_none() is not None

    async def fail(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
        error_code: str,
        retry_delay_seconds: int = 30,
    ) -> bool:
        """Record failure under a live worker lease.

        Cancellation takes precedence. Permanent target or delegation errors
        and exhausted attempts fail terminally; otherwise the task is requeued.

        Args:
            session: Active session in the caller-owned transaction.
            task_id: Identifier of the task.
            worker_id: Identity of the worker recorded on the lease.
            error_code: Short non-sensitive failure code.
            retry_delay_seconds: Delay before another attempt, from 1 to 86400.

        Returns:
            True if the task was updated; False if the lease was lost.

        Raises:
            ValueError: If the error code or retry delay is invalid.

        """

        if not error_code or len(error_code) > 120:
            raise ValueError("error_code must be a short non-sensitive code")
        if not 1 <= retry_delay_seconds <= 86400:
            raise ValueError("retry delay is outside supported bounds")
        now = datetime.now(UTC)
        task = await session.scalar(
            select(TaskRecord)
            .where(
                TaskRecord.id == task_id,
                TaskRecord.status == "leased",
                TaskRecord.worker_id == worker_id,
                TaskRecord.lease_expires_at > now,
            )
            .with_for_update()
        )
        if task is None:
            return False
        task.last_error = error_code
        task.worker_id = None
        task.lease_expires_at = None
        if task.cancel_requested_at is not None:
            task.status = "cancelled"
        elif error_code in {
            "HARNESS_UNAVAILABLE",
            "HARNESS_REVOKED",
            "TASK_TARGET_NOT_ALLOWED",
            "TASK_DELEGATION_INSUFFICIENT",
        }:
            task.status = "failed"
        elif task.attempts >= task.max_attempts:
            task.status = "failed"
        else:
            task.status = "pending"
            task.available_at = now + timedelta(seconds=retry_delay_seconds)
        await session.flush()
        return True
