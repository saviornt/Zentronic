"""Platform task submission with explicit authorization and execution delegation."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import HarnessIdentity, ServiceIdentity
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.infrastructure.database.models import TaskRecord
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import (
    AuthorizationDenied,
    Principal,
    ServicePrincipal,
)
from zentronic.subsystems.authorization.service import PersistentAuthorizationService


class TaskSubmissionService:
    """Authorize task submission without inheriting submitter authority at execution."""

    def __init__(
        self,
        queue: PostgresTaskQueue,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
    ) -> None:
        self._queue = queue
        self._authorization = authorization
        self._audit = audit

    async def _validate_target(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        execution_target: str,
    ) -> None:
        """Require platform execution or an active harness registered to this tenant."""
        if execution_target == "platform":
            return
        prefix, separator, raw_id = execution_target.partition(":")
        if prefix != "harness" or not separator:
            raise ValueError("Execution target must be platform or a registered harness")
        try:
            harness_id = UUID(raw_id)
        except ValueError as exc:
            raise ValueError("Harness target must contain a UUID") from exc
        harness = await session.scalar(
            select(HarnessIdentity.id).where(
                HarnessIdentity.id == harness_id,
                HarnessIdentity.organization_id == organization_id,
                HarnessIdentity.is_active.is_(True),
                HarnessIdentity.revoked_at.is_(None),
            )
        )
        if harness is None:
            raise KeyError("Harness not found")

    async def submit_for_human(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        task_type: str,
        payload: dict[str, object],
        execution_target: str = "platform",
        delegated_scopes: list[str] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 5,
    ) -> TaskRecord:
        """Submit under human authority and persist only explicitly delegated scopes."""
        await self._authorization.authorize(
            session, principal, action="submit", resource_type="task"
        )
        scopes = sorted(set(delegated_scopes or []))
        for scope in scopes:
            resource_type, action = scope.split(":", 1)
            await self._authorization.authorize(
                session,
                principal,
                action=action,
                resource_type=resource_type,
            )
        if execution_target != "platform":
            if "harness:execute" not in scopes:
                raise AuthorizationDenied("Harness execution requires explicit delegation")
            await self._authorization.authorize(
                session, principal, action="execute", resource_type="harness"
            )
        await self._validate_target(
            session,
            organization_id=principal.organization_id,
            execution_target=execution_target,
        )
        task = await self._queue.submit(
            session,
            organization_id=principal.organization_id,
            task_type=task_type,
            payload=payload,
            idempotency_key=idempotency_key,
            max_attempts=max_attempts,
            submitted_by_user_id=principal.user_id,
            execution_target=execution_target,
            delegated_scopes=scopes,
        )
        await self._audit.record(
            session,
            action="task.submitted",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return task

    async def submit_for_service(
        self,
        session: AsyncSession,
        principal: ServicePrincipal,
        *,
        task_type: str,
        payload: dict[str, object],
        execution_target: str = "platform",
        delegated_scopes: list[str] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 5,
    ) -> TaskRecord:
        """Submit under service scopes without impersonating a human or harness."""
        if "task:submit" not in principal.scopes:
            raise AuthorizationDenied("The service token lacks task:submit")
        identity = await session.scalar(
            select(ServiceIdentity.id)
            .where(
                ServiceIdentity.id == principal.service_identity_id,
                ServiceIdentity.organization_id == principal.organization_id,
                ServiceIdentity.is_active.is_(True),
                ServiceIdentity.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if identity is None:
            raise AuthorizationDenied("The service identity is no longer active")
        scopes = sorted(set(delegated_scopes or []))
        if any(scope not in principal.scopes for scope in scopes):
            raise AuthorizationDenied("Task delegation exceeds the service token scopes")
        if execution_target != "platform" and (
            "harness:execute" not in scopes or "harness:execute" not in principal.scopes
        ):
            raise AuthorizationDenied("Harness execution requires explicit delegation")
        await self._validate_target(
            session,
            organization_id=principal.organization_id,
            execution_target=execution_target,
        )
        task = await self._queue.submit(
            session,
            organization_id=principal.organization_id,
            task_type=task_type,
            payload=payload,
            idempotency_key=idempotency_key,
            max_attempts=max_attempts,
            submitted_by_service_identity_id=principal.service_identity_id,
            execution_target=execution_target,
            delegated_scopes=scopes,
        )
        await self._audit.record(
            session,
            action="task.submitted",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.service_identity_id,
        )
        return task
