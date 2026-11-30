"""Task queue contract consumed by submission services and worker processes."""

from typing import Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models import TaskRecord


@runtime_checkable
class TaskQueue(Protocol):
    """Durable task operations required by platform application services and workers.

    Callers own the supplied session and transaction. Implementations use the
    organization to scope submission and cancellation and verify worker ownership
    when changing leased tasks.

    """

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
        """Submit an organization-scoped task, reusing matching idempotent submissions.

        Args:
            session: Active session in the caller's submission transaction.
            organization_id: Organization that owns the new task.
            task_type: Registered handler identifier.
            payload: JSON input for the handler.
            idempotency_key: Optional organization-scoped key for request replay.
            max_attempts: Maximum number of execution attempts.
            submitted_by_user_id: User initiating the task, when applicable.
            submitted_by_service_identity_id: Service identity initiating the task, when applicable.
            execution_target: Platform or registered harness execution boundary.
            delegated_scopes: Explicit scopes to make available to the handler.

        Returns:
            The persisted task or the matching record from an earlier submission.

        """

    async def request_cancel(
        self, session: AsyncSession, *, task_id: UUID, organization_id: UUID
    ) -> str | None:
        """Cancel a pending task or request cooperative cancellation of a leased task.

        Args:
            session: Active session in the caller's transaction.
            task_id: Task to cancel.
            organization_id: Organization authorized to request cancellation.

        Returns:
            The outcome or current state, or None if the task is outside the scope.

        """

    async def claim(
        self,
        session: AsyncSession,
        *,
        worker_id: str,
        lease_seconds: int = 60,
        organization_id: UUID | None = None,
        task_types: tuple[str, ...] | None = None,
    ) -> TaskRecord | None:
        """Lease one due task within the optional organization and task-type filters.

        Args:
            session: Active session in the caller's claim transaction.
            worker_id: Identity of the worker acquiring the lease.
            lease_seconds: Duration of the claim.
            organization_id: Optional filter for the task's owning organization.
            task_types: Optional filter for supported handlers.

        Returns:
            The claimed task, or None when no eligible task is available.

        """

    async def recover_expired(
        self, session: AsyncSession, *, organization_id: UUID | None = None
    ) -> int:
        """Recover expired leases and return the number of tasks processed."""

    async def cancellation_requested(
        self, session: AsyncSession, *, task_id: UUID, worker_id: str
    ) -> bool:
        """Check whether cancellation was requested for the worker's leased task."""

    async def renew(
        self, session: AsyncSession, *, task_id: UUID, worker_id: str, lease_seconds: int = 60
    ) -> bool:
        """Extend a live lease and return whether the worker still owned it."""

    async def complete(self, session: AsyncSession, *, task_id: UUID, worker_id: str) -> bool:
        """Complete the task and return whether the worker still held a live lease."""

    async def fail(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
        error_code: str,
        retry_delay_seconds: int = 30,
    ) -> bool:
        """Record an attempt failure and return whether the leased task was updated.

        Args:
            session: Active session in the caller's transaction.
            task_id: Task whose execution attempt failed.
            worker_id: Worker that owns the current lease.
            error_code: Bounded failure category without sensitive details.
            retry_delay_seconds: Delay before a retry becomes eligible.

        Returns:
            Whether the current lease was valid and the outcome was recorded.

        """
