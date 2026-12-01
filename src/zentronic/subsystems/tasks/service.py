"""Platform task application service with explicit authorization and execution delegation."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.tasks.interfaces import TaskQueue
from zentronic.infrastructure.database.models import TaskRecord
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import (
    AuthorizationDenied,
    Principal,
    ServicePrincipal,
)
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.harnesses.service import HarnessRegistryService
from zentronic.subsystems.identity.service_identity import ServiceIdentityService


@dataclass(frozen=True, slots=True)
class TaskSubmissionResult:
    """Stable task submission response independent of persistence models.

    Attributes:
        task_id: Durable task identifier, including on an idempotent replay.
        status: Current queue state.

    """

    task_id: UUID
    status: str


@dataclass(frozen=True, slots=True)
class TaskStateResult:
    """Authorized task state projection returned to API adapters.

    Attributes:
        task_id: Durable task identifier.
        task_type: Handler selection key.
        status: Current durable queue state.
        attempts: Recorded claim count.
        max_attempts: Configured attempt limit.
        execution_target: Platform or harness execution boundary.
        delegated_scopes: Explicit delegated permissions.
        cancel_requested: Whether cancellation intent is recorded.
        created_at: Task creation timestamp.
        available_at: Earliest eligible delivery time.

    """

    task_id: UUID
    task_type: str
    status: str
    attempts: int
    max_attempts: int
    execution_target: str
    delegated_scopes: tuple[str, ...]
    cancel_requested: bool
    created_at: datetime
    available_at: datetime


@dataclass(frozen=True, slots=True)
class TaskWorkerClaimProjection:
    """Verified queue-lease details exposed without leaking the TaskRecord model.

    Attributes:
        task_id: Persisted platform queue task identifier.
        organization_id: Tenant that owns the task.
        task_type: Registered platform task type.
        worker_id: Worker currently holding the live lease.
        submitted_by_user_id: Human principal that initiated the Workflow execution.
        delegated_scopes: Canonical scopes persisted for this queue task.
        cancel_requested_at: Timestamp of an explicit cancellation request, if any.

    """

    task_id: UUID
    organization_id: UUID
    task_type: str
    worker_id: str
    submitted_by_user_id: UUID
    delegated_scopes: tuple[str, ...]
    cancel_requested_at: datetime | None


class TaskSubmissionService:
    """Authorize task submission without inheriting submitter authority at execution."""

    def __init__(
        self,
        queue: TaskQueue,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
        harness_registry: HarnessRegistryService | None = None,
        service_identity: ServiceIdentityService | None = None,
    ) -> None:
        """Initialize task submission with queue, authorization, and audit services.

        Args:
            queue: Platform task queue adapter.
            authorization: Persistent authorization service for human principals.
            audit: Audit writer that participates in the caller's transaction.
            harness_registry: Optional service used to validate harness execution targets.
            service_identity: Optional service used to revalidate service principals.
        """
        self._queue = queue
        self._authorization = authorization
        self._audit = audit
        self._harness_registry = harness_registry
        self._service_identity = service_identity

    async def _validate_target(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        execution_target: str,
    ) -> None:
        """Require platform execution or an active harness registered to this tenant.

        Args:
            session: Active database session.
            organization_id: Tenant that must own the execution target.
            execution_target: Either platform or a harness UUID target.

        Raises:
            ValueError: If the target syntax or harness identifier is invalid.
            RuntimeError: If harness registry integration is unavailable.
            KeyError: If the target harness is not active for the organization.
        """
        if execution_target == "platform":
            return
        prefix, separator, raw_id = execution_target.partition(":")
        if prefix != "harness" or not separator:
            raise ValueError("Execution target must be platform or a registered harness")
        try:
            harness_id = UUID(raw_id)
        except ValueError as exc:
            raise ValueError("Harness target must contain a UUID") from exc
        if self._harness_registry is None:
            raise RuntimeError("Harness registry service is unavailable")
        await self._harness_registry.require_active(
            session,
            organization_id=organization_id,
            harness_id=harness_id,
        )

    @staticmethod
    def _state(task: TaskRecord) -> TaskStateResult:
        """Map persistence state to an explicit internal API projection.

        Args:
            task: Persisted task record to project.

        Returns:
            A stable task-state response without exposing the ORM entity.
        """
        return TaskStateResult(
            task_id=task.id,
            task_type=task.task_type,
            status=task.status,
            attempts=task.attempts,
            max_attempts=task.max_attempts,
            execution_target=task.execution_target,
            delegated_scopes=tuple(task.delegated_scopes),
            cancel_requested=task.cancel_requested_at is not None,
            created_at=task.created_at,
            available_at=task.available_at,
        )

    async def _require_active_service(
        self, session: AsyncSession, principal: ServicePrincipal
    ) -> None:
        """Recheck service-principal activity at the application-service boundary.

        Args:
            session: Active database session.
            principal: Service principal whose current status is checked.

        Raises:
            RuntimeError: If the service identity integration is unavailable.
            AuthorizationDenied: If the service identity is inactive or revoked.
        """
        if self._service_identity is None:
            raise RuntimeError("Service identity service is unavailable")
        await self._service_identity.require_active(
            session,
            service_identity_id=principal.service_identity_id,
            organization_id=principal.organization_id,
            lock=True,
        )

    @staticmethod
    async def _private_task(
        session: AsyncSession,
        principal: Principal | ServicePrincipal,
        task_id: UUID,
        *,
        lock: bool = False,
    ) -> TaskRecord | None:
        owner = (
            TaskRecord.submitted_by_user_id == principal.user_id
            if isinstance(principal, Principal)
            else TaskRecord.submitted_by_service_identity_id == principal.service_identity_id
        )
        query = select(TaskRecord).where(
            TaskRecord.id == task_id,
            TaskRecord.organization_id == principal.organization_id,
            owner,
        )
        return await session.scalar(query.with_for_update() if lock else query)

    async def get_for_human(
        self, session: AsyncSession, principal: Principal, *, task_id: UUID
    ) -> TaskStateResult | None:
        """Authorize and return a task owned by the human principal within the tenant.

        Args:
            session: Active database session.
            principal: Authenticated human principal requesting task state.
            task_id: Identifier of the task to retrieve.

        Returns:
            Authorized task state, or None when the task is unavailable to the principal.

        Raises:
            AuthorizationDenied: If the principal lacks task-read permission.
        """
        await self._authorization.authorize(
            session,
            principal,
            action="read",
            resource_type="task",
            resource_id=str(task_id),
        )
        task = await self._private_task(session, principal, task_id)
        return self._state(task) if task is not None else None

    async def get_for_service(
        self, session: AsyncSession, principal: ServicePrincipal, *, task_id: UUID
    ) -> TaskStateResult | None:
        """Enforce token scope and service ownership before returning task state.

        Args:
            session: Active database session.
            principal: Service principal whose token scopes are evaluated.
            task_id: Identifier of the task to retrieve.

        Returns:
            Authorized task state, or None when the task is unavailable to the principal.

        Raises:
            AuthorizationDenied: If the token lacks task:read or the identity is inactive.
        """
        if "task:read" not in principal.scopes:
            raise AuthorizationDenied("The service token lacks task:read")
        await self._require_active_service(session, principal)
        task = await self._private_task(session, principal, task_id)
        return self._state(task) if task is not None else None

    async def cancel_for_human(
        self, session: AsyncSession, principal: Principal, *, task_id: UUID
    ) -> str | None:
        """Authorize cancellation and record its audit event in the caller transaction.

        Args:
            session: Active database session owned by the caller.
            principal: Authenticated human principal requesting cancellation.
            task_id: Identifier of the task to cancel.

        Returns:
            The queue cancellation result, or None when the task is not cancellable.

        Raises:
            AuthorizationDenied: If the principal lacks task-cancel permission.
        """
        await self._authorization.authorize(
            session,
            principal,
            action="cancel",
            resource_type="task",
            resource_id=str(task_id),
        )
        if await self._private_task(session, principal, task_id, lock=True) is None:
            return None
        result = await self._queue.request_cancel(
            session, task_id=task_id, organization_id=principal.organization_id
        )
        if result is not None:
            await self._audit.record(
                session,
                action="task.cancel_requested",
                outcome="success",
                organization_id=principal.organization_id,
                principal_id=principal.user_id,
            )
        return result

    async def cancel_for_service(
        self, session: AsyncSession, principal: ServicePrincipal, *, task_id: UUID
    ) -> str | None:
        """Enforce service scope, tenant ownership, and audit cancellation.

        Args:
            session: Active database session owned by the caller.
            principal: Service principal requesting cancellation.
            task_id: Identifier of the task to cancel.

        Returns:
            The queue cancellation result, or None when the task is not cancellable.

        Raises:
            AuthorizationDenied: If the token lacks task:cancel or the identity is inactive.
        """
        if "task:cancel" not in principal.scopes:
            raise AuthorizationDenied("The service token lacks task:cancel")
        await self._require_active_service(session, principal)
        if await self._private_task(session, principal, task_id, lock=True) is None:
            return None
        result = await self._queue.request_cancel(
            session, task_id=task_id, organization_id=principal.organization_id
        )
        if result is not None:
            await self._audit.record(
                session,
                action="task.cancel_requested",
                outcome="success",
                organization_id=principal.organization_id,
                principal_id=principal.service_identity_id,
            )
        return result

    async def cancel_workflow_delivery(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        task_id: UUID,
        expected_payload: dict[str, object],
    ) -> str:
        """Cancel one platform delivery after verifying its exact Workflow linkage.

        The Workflow coordinator authorizes the operator and owns the transaction.

        Args:
            session: Active session shared by the Workflow cancellation transaction.
            organization_id: Organization owning the Workflow execution.
            task_id: Platform queue identifier linked to the Workflow attempt.
            expected_payload: Exact execution, task and attempt identifiers.

        Returns:
            The durable queue cancellation outcome.

        Raises:
            RuntimeError: If the linked Workflow queue delivery cannot be verified.

        """
        verified = await session.scalar(
            select(TaskRecord.id)
            .where(
                TaskRecord.id == task_id,
                TaskRecord.organization_id == organization_id,
                TaskRecord.task_type == "workflow.task.execute",
                TaskRecord.execution_target == "platform",
                TaskRecord.payload == expected_payload,
            )
            .with_for_update()
        )
        if verified is None:
            raise RuntimeError("Workflow queue cancellation could not verify the delivery")
        result = await self._queue.request_cancel(
            session, task_id=verified, organization_id=organization_id
        )
        if result is None:
            raise RuntimeError("Workflow queue delivery disappeared during cancellation")
        return result

    async def require_workflow_worker_claim(
        self,
        session: AsyncSession,
        *,
        task_id: UUID,
        worker_id: str,
        organization_id: UUID,
        submitted_by_user_id: UUID | None,
        delegated_scopes: tuple[str, ...],
        expected_payload: dict[str, object],
    ) -> TaskWorkerClaimProjection:
        """Verify a live Workflow queue lease and return an ownership-safe projection.

        Args:
            session: Active database session; caller owns transaction boundaries.
            task_id: Platform queue task identifier.
            worker_id: Worker identity that must own the current lease.
            organization_id: Tenant that must own the task.
            submitted_by_user_id: Human initiator bound to the queue task.
            delegated_scopes: Delegated scopes supplied by the worker claim.
            expected_payload: Exact internal payload expected for this task attempt.

        Returns:
            Verified queue-lease projection without exposing the persistence entity.

        Raises:
            AuthorizationDenied: If the task is not leased by this worker or its initiator
                and delegated scopes differ from persisted values.
            ValueError: If the persisted queue payload differs from the expected payload.

        """
        if not worker_id or submitted_by_user_id is None:
            raise AuthorizationDenied("Workflow queue claim requires a worker and human initiator")
        task = await session.scalar(
            select(TaskRecord)
            .where(
                TaskRecord.id == task_id,
                TaskRecord.organization_id == organization_id,
                TaskRecord.task_type == "workflow.task.execute",
                TaskRecord.execution_target == "platform",
                TaskRecord.status == "leased",
                TaskRecord.worker_id == worker_id,
                TaskRecord.lease_expires_at > datetime.now(UTC),
            )
            .with_for_update()
        )
        if task is None:
            raise AuthorizationDenied("Worker does not own a live Workflow task lease")
        if (
            task.submitted_by_user_id != submitted_by_user_id
            or task.submitted_by_service_identity_id is not None
            or tuple(task.delegated_scopes) != tuple(sorted(set(delegated_scopes)))
        ):
            raise AuthorizationDenied("Worker identity differs from the persisted task delegation")
        if task.payload != expected_payload:
            raise ValueError("Workflow queue payload does not match the claimed task attempt")
        return TaskWorkerClaimProjection(
            task_id=task.id,
            organization_id=task.organization_id,
            task_type=task.task_type,
            worker_id=worker_id,
            submitted_by_user_id=submitted_by_user_id,
            delegated_scopes=tuple(task.delegated_scopes),
            cancel_requested_at=task.cancel_requested_at,
        )

    async def submit_for_workflow(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        workflow_id: UUID,
        execution_id: UUID,
        task_execution_id: UUID,
        attempt_number: int,
        delegated_scopes: list[str],
    ) -> TaskSubmissionResult:
        """Queue one Workflow task under the initiating user's explicit delegation.

        This internal path does not require the human to hold generic task:submit
        permission. It requires workflow:execute and every handler-declared scope.

        Args:
            session: Active database session; caller owns transaction boundaries.
            principal: Human principal that initiated the Workflow execution.
            workflow_id: Workflow whose execution owns the logical task.
            execution_id: Durable Workflow execution identifier.
            task_execution_id: Logical Workflow task execution identifier.
            attempt_number: Positive logical attempt number selected by Workflow.
            delegated_scopes: Explicit least-privilege scopes required for this task.

        Returns:
            Stable queue task identifier and initial delivery status.

        Raises:
            AuthorizationDenied: If the principal cannot execute the Workflow or lacks a
                required handler-declared scope.
            ValueError: If the attempt number or delegated-scope format is invalid.

        """
        if attempt_number < 1:
            raise ValueError("Workflow task attempt number must be positive")
        scopes = sorted(set(delegated_scopes))
        if "workflow:execute" not in scopes:
            raise AuthorizationDenied("Workflow task delegation requires workflow:execute")
        await self._authorization.authorize(
            session,
            principal,
            action="execute",
            resource_type="workflow",
            resource_id=str(workflow_id),
        )
        for scope in scopes:
            try:
                resource_type, action = scope.split(":", 1)
            except ValueError as exc:
                raise ValueError("Delegated scopes must use resource:action keys") from exc
            if scope != "workflow:execute":
                await self._authorization.authorize(
                    session,
                    principal,
                    action=action,
                    resource_type=resource_type,
                )
        idempotency_key = f"workflow-task:{execution_id}:{task_execution_id}:{attempt_number}"
        task = await self._queue.submit(
            session,
            organization_id=principal.organization_id,
            task_type="workflow.task.execute",
            payload={
                "execution_id": str(execution_id),
                "task_execution_id": str(task_execution_id),
                "attempt_number": attempt_number,
            },
            idempotency_key=idempotency_key,
            # Queue delivery retries recover interrupted worker leases; Workflow owns
            # the separate logical task-attempt counter and retry policy.
            max_attempts=5,
            submitted_by_user_id=principal.user_id,
            delegated_scopes=scopes,
        )
        await self._audit.record(
            session,
            action="workflow.task.queued",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return TaskSubmissionResult(task_id=task.id, status=task.status)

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
    ) -> TaskSubmissionResult:
        """Submit under human authority and persist only explicitly delegated scopes.

        Args:
            session: Active database session owned by the caller.
            principal: Authenticated human principal submitting the task.
            task_type: Registered task handler type.
            payload: JSON-compatible task input.
            execution_target: Platform or authorized harness execution target.
            delegated_scopes: Optional scopes explicitly delegated to the task.
            idempotency_key: Optional key for duplicate-safe submission.
            max_attempts: Maximum number of queue delivery attempts.

        Returns:
            Stable task identifier and initial queue status.

        Raises:
            AuthorizationDenied: If submission or requested delegation is not authorized.
            ValueError: If the execution target or task request is invalid.
        """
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
        return TaskSubmissionResult(task_id=task.id, status=task.status)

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
    ) -> TaskSubmissionResult:
        """Submit under service scopes without impersonating a human or harness.

        Args:
            session: Active database session owned by the caller.
            principal: Service principal submitting the task.
            task_type: Registered task handler type.
            payload: JSON-compatible task input.
            execution_target: Platform or explicitly delegated harness target.
            delegated_scopes: Optional subset of the service token's scopes.
            idempotency_key: Optional key for duplicate-safe submission.
            max_attempts: Maximum number of queue delivery attempts.

        Returns:
            Stable task identifier and initial queue status.

        Raises:
            AuthorizationDenied: If token scopes or requested delegation are insufficient.
            ValueError: If the execution target or task request is invalid.
        """
        if "task:submit" not in principal.scopes:
            raise AuthorizationDenied("The service token lacks task:submit")
        await self._require_active_service(session, principal)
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
        return TaskSubmissionResult(task_id=task.id, status=task.status)
