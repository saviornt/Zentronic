"""Task queue contract consumed by submission services and worker processes."""

from typing import Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models import TaskRecord


@runtime_checkable
class TaskQueue(Protocol):
    """Durable task operations required by platform application services and workers."""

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
    ) -> TaskRecord: ...

    async def request_cancel(
        self, session: AsyncSession, *, task_id: UUID, organization_id: UUID
    ) -> str | None: ...

    async def claim(
        self,
        session: AsyncSession,
        *,
        worker_id: str,
        lease_seconds: int = 60,
        organization_id: UUID | None = None,
        task_types: tuple[str, ...] | None = None,
    ) -> TaskRecord | None: ...

    async def recover_expired(
        self, session: AsyncSession, *, organization_id: UUID | None = None
    ) -> int: ...

    async def cancellation_requested(
        self, session: AsyncSession, *, task_id: UUID, worker_id: str
    ) -> bool: ...

    async def renew(
        self, session: AsyncSession, *, task_id: UUID, worker_id: str, lease_seconds: int = 60
    ) -> bool: ...

    async def complete(self, session: AsyncSession, *, task_id: UUID, worker_id: str) -> bool: ...

    async def fail(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
        error_code: str,
        retry_delay_seconds: int = 30,
    ) -> bool: ...
