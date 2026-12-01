"""Transactional Workflow execution creation and lifecycle coordination."""

from dataclasses import dataclass
from datetime import UTC, datetime
import json
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionEventRecord,
    WorkflowExecutionRecord,
    WorkflowRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.workflows.definitions import WorkflowDefinitionDocument
from zentronic.subsystems.workflows.handlers import WorkflowTaskHandlerRegistry
from zentronic.subsystems.workflows.execution import (
    WorkflowExecutionStateMachine,
    WorkflowExecutionStatus,
    WorkflowExecutionTransitionError,
    WorkflowTriggerType,
)
from zentronic.subsystems.workflows.validation import WorkflowDefinitionValidator


class WorkflowExecutionIdempotencyConflict(ValueError):
    """Raised when an idempotency key is reused for a different execution request."""


@dataclass(frozen=True, slots=True)
class WorkflowExecutionProjection:
    """Stable execution identity and lifecycle projection."""

    execution_id: UUID
    organization_id: UUID
    workflow_id: UUID
    workflow_version_id: UUID
    status: WorkflowExecutionStatus
    trigger_type: WorkflowTriggerType
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class WorkflowExecutionCoordinator:
    """Create authorized executions and serialize lifecycle transitions."""

    def __init__(
        self,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
        validator: WorkflowDefinitionValidator | None = None,
        handler_registry: WorkflowTaskHandlerRegistry | None = None,
    ) -> None:
        """Initialize coordinator dependencies for the legacy execution contract.

        Args:
            authorization: Service enforcing tenant-scoped workflow permissions.
            audit: Audit writer sharing the caller's transaction.
            validator: Optional canonical definition validator.
            handler_registry: Optional registry of trusted task handlers.

        """
        self._authorization = authorization
        self._audit = audit
        self._validator = validator or WorkflowDefinitionValidator()
        self._handler_registry = handler_registry or WorkflowTaskHandlerRegistry()

    @staticmethod
    def _validate_json_object(name: str, value: dict[str, object]) -> None:
        """Reject non-object or non-portable JSON values before persistence.

        Args:
            name: Field label used in validation errors.
            value: Candidate JSON object.

        Raises:
            ValueError: If the value is not a dictionary or contains non-finite/non-JSON data.

        """
        if not isinstance(value, dict):
            raise ValueError(f"{name} must be a JSON object")
        try:
            json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must contain only finite JSON values") from exc

    @staticmethod
    def _projection(execution: WorkflowExecutionRecord) -> WorkflowExecutionProjection:
        """Map a persisted execution to a stable application projection.

        Args:
            execution: Persisted execution row.

        Returns:
            Stable execution identity and lifecycle projection.

        """
        return WorkflowExecutionProjection(
            execution_id=execution.id,
            organization_id=execution.organization_id,
            workflow_id=execution.workflow_id,
            workflow_version_id=execution.workflow_version_id,
            status=WorkflowExecutionStatus(execution.status),
            trigger_type=WorkflowTriggerType(execution.trigger_type),
            created_at=execution.created_at,
            started_at=execution.started_at,
            completed_at=execution.completed_at,
        )

    async def _append_event(
        self,
        session: AsyncSession,
        execution: WorkflowExecutionRecord,
        *,
        event_type: str,
        actor_user_id: UUID | None,
        metadata: dict[str, object],
    ) -> None:
        """Append an event while the caller holds the execution row lock.

        Args:
            session: Active database session and caller-owned transaction.
            execution: Locked execution receiving the next sequenced event.
            event_type: Canonical lifecycle event identifier.
            actor_user_id: Responsible user, if present.
            metadata: Non-secret event details.

        """
        latest_sequence = await session.scalar(
            select(func.max(WorkflowExecutionEventRecord.sequence_number)).where(
                WorkflowExecutionEventRecord.execution_id == execution.id
            )
        )
        session.add(
            WorkflowExecutionEventRecord(
                execution_id=execution.id,
                sequence_number=(latest_sequence or 0) + 1,
                event_type=event_type,
                event_metadata=metadata,
                actor_user_id=actor_user_id,
            )
        )
        await session.flush()

    async def create_execution(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        workflow_id: UUID,
        workflow_version_id: UUID,
        input_data: dict[str, object],
        context_data: dict[str, object] | None = None,
        trigger_type: WorkflowTriggerType = WorkflowTriggerType.MANUAL,
        trigger_reference: str | None = None,
        idempotency_key: str | None = None,
        correlation_id: str | None = None,
        deadline_at: datetime | None = None,
    ) -> WorkflowExecutionProjection:
        """Create an execution against an exact published version.

        Input/context values must contain only non-secret data and authorized resource
        references. Secret material belongs in the Secrets subsystem, never execution state.
        """
        trigger_type = WorkflowTriggerType(trigger_type)
        self._validate_json_object("input_data", input_data)
        self._validate_json_object("context_data", context_data or {})
        if trigger_reference is not None and len(trigger_reference) > 255:
            raise ValueError("Trigger reference exceeds 255 characters")
        if correlation_id is not None and len(correlation_id) > 128:
            raise ValueError("Correlation ID exceeds 128 characters")
        if deadline_at is not None and (
            deadline_at.tzinfo is None or deadline_at.utcoffset() is None
        ):
            raise ValueError("Execution deadline must be timezone-aware")

        await self._authorization.authorize(
            session,
            principal,
            action="execute",
            resource_type="workflow",
            resource_id=str(workflow_id),
        )
        if idempotency_key is not None:
            if not idempotency_key or len(idempotency_key) > 255:
                raise ValueError("Idempotency key must contain 1-255 characters")
            lock_key = f"workflow-execution:{principal.organization_id}:{idempotency_key}"
            await session.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(lock_key, 0)))
            )
            existing = await session.scalar(
                select(WorkflowExecutionRecord).where(
                    WorkflowExecutionRecord.organization_id == principal.organization_id,
                    WorkflowExecutionRecord.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                if (
                    existing.workflow_id != workflow_id
                    or existing.workflow_version_id != workflow_version_id
                    or existing.input_data != input_data
                    or existing.context_data != (context_data or {})
                    or existing.trigger_type != trigger_type.value
                    or existing.trigger_reference != trigger_reference
                    or existing.correlation_id != correlation_id
                    or existing.deadline_at != deadline_at
                ):
                    raise WorkflowExecutionIdempotencyConflict(
                        "Idempotency key was already used for a different execution request"
                    )
                return self._projection(existing)

        workflow = await session.scalar(
            select(WorkflowRecord)
            .where(
                WorkflowRecord.id == workflow_id,
                WorkflowRecord.organization_id == principal.organization_id,
                WorkflowRecord.archived_at.is_(None),
            )
            .with_for_update()
        )
        if workflow is None:
            raise KeyError("Workflow not found")
        version = await session.scalar(
            select(WorkflowVersionRecord).where(
                WorkflowVersionRecord.id == workflow_version_id,
                WorkflowVersionRecord.workflow_id == workflow.id,
                WorkflowVersionRecord.published_at.is_not(None),
            )
        )
        if version is None:
            raise KeyError("Published workflow version not found")

        definition = WorkflowDefinitionDocument.model_validate(version.definition)
        self._validator.validate(definition)
        await self._handler_registry.validate_definition(definition)
        execution = WorkflowExecutionRecord(
            organization_id=principal.organization_id,
            workflow_id=workflow.id,
            workflow_version_id=version.id,
            status=WorkflowExecutionStatus.CREATED.value,
            trigger_type=trigger_type.value,
            trigger_reference=trigger_reference,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            input_data=input_data,
            context_data=context_data or {},
            created_by_user_id=principal.user_id,
            deadline_at=deadline_at,
        )
        session.add(execution)
        await session.flush()

        task_rows = [
            WorkflowTaskExecutionRecord(
                execution_id=execution.id,
                task_id=task.id,
                task_type=task.type.value,
                status="ready" if not task.depends_on else "pending",
                input_data={},
            )
            for task in definition.tasks
        ]
        session.add_all(task_rows)
        await self._append_event(
            session,
            execution,
            event_type="execution.created",
            actor_user_id=principal.user_id,
            metadata={
                "status": WorkflowExecutionStatus.CREATED.value,
                "workflow_version_id": str(version.id),
                "task_count": len(task_rows),
            },
        )
        await self._audit.record(
            session,
            action="workflow.execution.created",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._projection(execution)

    async def _require_initiator_execution(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> WorkflowExecutionRecord:
        """Lock an execution and re-authorize its initiating human principal.

        Args:
            session: Active database session; caller owns the transaction.
            principal: Initiating human principal whose execution authority is revalidated.
            execution_id: Tenant-scoped execution identifier.

        Returns:
            Locked execution row.

        Raises:
            AuthorizationDenied: If the principal is not the initiator or lacks execute permission.
            KeyError: If the execution is unavailable in the principal's organization.

        """
        execution = await session.scalar(
            select(WorkflowExecutionRecord)
            .where(
                WorkflowExecutionRecord.id == execution_id,
                WorkflowExecutionRecord.organization_id == principal.organization_id,
            )
            .with_for_update()
        )
        if execution is None:
            raise KeyError("Workflow execution not found")
        if execution.created_by_user_id != principal.user_id:
            raise AuthorizationDenied("Only the initiating user may advance this execution")
        await self._authorization.authorize(
            session,
            principal,
            action="execute",
            resource_type="workflow",
            resource_id=str(execution.workflow_id),
        )
        return execution

    async def queue_execution(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> WorkflowExecutionProjection:
        """Authorize and queue a newly created execution in the caller's transaction.

        Args:
            session: Active database session; caller owns the transaction.
            principal: Initiating human principal whose execution authority is revalidated.
            execution_id: Tenant-scoped execution identifier.

        Returns:
            Stable execution identity and lifecycle projection.

        Raises:
            AuthorizationDenied: If the principal is not the initiator or lacks execute permission.
            KeyError: If the execution is unavailable in the principal's organization.
            WorkflowExecutionTransitionError: If the requested lifecycle change is illegal.

        """
        execution = await self._require_initiator_execution(
            session, principal, execution_id=execution_id
        )
        current = WorkflowExecutionStatus(execution.status)
        if current in {WorkflowExecutionStatus.QUEUED, WorkflowExecutionStatus.RUNNING}:
            return self._projection(execution)
        if current != WorkflowExecutionStatus.CREATED:
            raise WorkflowExecutionTransitionError(
                f"Workflow execution cannot be queued from {current.value}"
            )
        WorkflowExecutionStateMachine.transition(current, WorkflowExecutionStatus.QUEUED)
        execution.status = WorkflowExecutionStatus.QUEUED.value
        await self._append_event(
            session,
            execution,
            event_type="execution.queued",
            actor_user_id=principal.user_id,
            metadata={"status": WorkflowExecutionStatus.QUEUED.value},
        )
        await self._audit.record(
            session,
            action="workflow.execution.queued",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._projection(execution)

    async def start_execution_from_worker(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> WorkflowExecutionProjection:
        """Move a queued execution to running under initiating-user authority.

        The caller is responsible for establishing worker delegation; this method does not
        verify a queue lease. An already running execution is returned unchanged.

        Args:
            session: Active database session; caller owns the transaction.
            principal: Initiating human principal whose execution authority is revalidated.
            execution_id: Tenant-scoped execution identifier.

        Returns:
            Stable execution identity and lifecycle projection.

        Raises:
            AuthorizationDenied: If the principal is not the initiator or lacks execute permission.
            KeyError: If the execution is unavailable in the principal's organization.
            WorkflowExecutionTransitionError: If the requested lifecycle change is illegal.

        """
        execution = await self._require_initiator_execution(
            session, principal, execution_id=execution_id
        )
        current = WorkflowExecutionStatus(execution.status)
        if current == WorkflowExecutionStatus.RUNNING:
            return self._projection(execution)
        if current != WorkflowExecutionStatus.QUEUED:
            raise WorkflowExecutionTransitionError(
                f"Worker cannot start Workflow execution from {current.value}"
            )
        WorkflowExecutionStateMachine.transition(current, WorkflowExecutionStatus.RUNNING)
        execution.status = WorkflowExecutionStatus.RUNNING.value
        execution.started_at = datetime.now(UTC)
        await self._append_event(
            session,
            execution,
            event_type="execution.started",
            actor_user_id=principal.user_id,
            metadata={
                "from_status": current.value,
                "to_status": WorkflowExecutionStatus.RUNNING.value,
            },
        )
        await self._audit.record(
            session,
            action="workflow.execution.started",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._projection(execution)

    async def record_task_event(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
        task_id: str,
        event_type: str,
        metadata: dict[str, object] | None = None,
    ) -> None:
        """Append an allow-listed task event under initiating-user authority.

        Args:
            session: Active database session; caller owns the transaction.
            principal: Initiating human principal whose execution authority is revalidated.
            execution_id: Tenant-scoped execution identifier.
            task_id: Logical task identifier of at most 64 characters.
            event_type: Allowed task lifecycle event identifier.
            metadata: Optional finite JSON details that cannot override task_id.

        Raises:
            AuthorizationDenied: If the principal is not the initiator or lacks execute permission.
            KeyError: If the execution is unavailable in the principal's organization.
            ValueError: If the event type, task ID, or metadata is invalid.
            WorkflowExecutionTransitionError: If the requested lifecycle change is illegal.

        """
        allowed_events = {
            "task.started",
            "task.succeeded",
            "task.failed",
            "task.cancelled",
            "task.recovered",
        }
        if event_type not in allowed_events:
            raise ValueError("Unsupported Workflow task event type")
        if not task_id or len(task_id) > 64:
            raise ValueError("Workflow task event requires a valid task ID")
        details = metadata or {}
        if "task_id" in details:
            raise ValueError("Task event metadata cannot override task_id")
        self._validate_json_object("task event metadata", details)
        execution = await self._require_initiator_execution(
            session, principal, execution_id=execution_id
        )
        if WorkflowExecutionStatus(execution.status) not in {
            WorkflowExecutionStatus.RUNNING,
            WorkflowExecutionStatus.CANCELLING,
        }:
            raise WorkflowExecutionTransitionError(
                "Task lifecycle events require a running or cancelling execution"
            )
        await self._append_event(
            session,
            execution,
            event_type=event_type,
            actor_user_id=principal.user_id,
            metadata={"task_id": task_id, **details},
        )

    async def complete_execution_from_worker(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> bool:
        """Complete an execution only after every logical task succeeds or is skipped.

        Args:
            session: Active database session; caller owns the transaction.
            principal: Initiating human principal whose execution authority is revalidated.
            execution_id: Tenant-scoped execution identifier.

        Returns:
            True if completed or already complete; false if tasks are absent or unfinished.

        Raises:
            AuthorizationDenied: If the principal is not the initiator or lacks execute permission.
            KeyError: If the execution is unavailable in the principal's organization.
            WorkflowExecutionTransitionError: If the requested lifecycle change is illegal.

        """
        execution = await self._require_initiator_execution(
            session, principal, execution_id=execution_id
        )
        await session.flush()
        task_statuses = list(
            (
                await session.scalars(
                    select(WorkflowTaskExecutionRecord.status).where(
                        WorkflowTaskExecutionRecord.execution_id == execution.id
                    )
                )
            ).all()
        )
        if not task_statuses or any(
            status not in {"succeeded", "skipped"} for status in task_statuses
        ):
            return False
        current = WorkflowExecutionStatus(execution.status)
        if current == WorkflowExecutionStatus.COMPLETED:
            return True
        if current != WorkflowExecutionStatus.RUNNING:
            raise WorkflowExecutionTransitionError(
                f"Worker cannot complete Workflow execution from {current.value}"
            )
        WorkflowExecutionStateMachine.transition(current, WorkflowExecutionStatus.COMPLETED)
        execution.status = WorkflowExecutionStatus.COMPLETED.value
        execution.completed_at = datetime.now(UTC)
        await self._append_event(
            session,
            execution,
            event_type="execution.completed",
            actor_user_id=principal.user_id,
            metadata={
                "from_status": current.value,
                "to_status": WorkflowExecutionStatus.COMPLETED.value,
                "task_count": len(task_statuses),
            },
        )
        await self._audit.record(
            session,
            action="workflow.execution.completed",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return True

    async def fail_execution_from_worker(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
        failure_code: str,
    ) -> WorkflowExecutionProjection:
        """Persist terminal failure under initiating-user authority.

        Args:
            session: Active database session; caller owns the transaction.
            principal: Initiating human principal whose execution authority is revalidated.
            execution_id: Tenant-scoped execution identifier.
            failure_code: Non-secret failure category of 1-100 characters.

        Returns:
            Stable execution identity and lifecycle projection.

        Raises:
            AuthorizationDenied: If the principal is not the initiator or lacks execute permission.
            KeyError: If the execution is unavailable in the principal's organization.
            ValueError: If the failure code length is invalid.
            WorkflowExecutionTransitionError: If the requested lifecycle change is illegal.

        """
        if not failure_code or len(failure_code) > 100:
            raise ValueError("Workflow failure code must contain 1-100 characters")
        execution = await self._require_initiator_execution(
            session, principal, execution_id=execution_id
        )
        current = WorkflowExecutionStatus(execution.status)
        if current == WorkflowExecutionStatus.FAILED:
            return self._projection(execution)
        if current not in {
            WorkflowExecutionStatus.QUEUED,
            WorkflowExecutionStatus.RUNNING,
            WorkflowExecutionStatus.CANCELLING,
        }:
            raise WorkflowExecutionTransitionError(
                f"Worker cannot fail Workflow execution from {current.value}"
            )
        WorkflowExecutionStateMachine.transition(current, WorkflowExecutionStatus.FAILED)
        execution.status = WorkflowExecutionStatus.FAILED.value
        execution.failure_code = failure_code
        execution.completed_at = datetime.now(UTC)
        await self._append_event(
            session,
            execution,
            event_type="execution.failed",
            actor_user_id=principal.user_id,
            metadata={
                "from_status": current.value,
                "to_status": WorkflowExecutionStatus.FAILED.value,
                "failure_code": failure_code,
            },
        )
        await self._audit.record(
            session,
            action="workflow.execution.failed",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._projection(execution)

    async def transition_execution(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
        target_status: WorkflowExecutionStatus,
        metadata: dict[str, object] | None = None,
    ) -> WorkflowExecutionProjection:
        """Apply an authorized, row-locked execution transition and append history.

        Args:
            session: Active database session; caller owns the transaction.
            principal: Tenant-scoped principal with workflow management authority.
            execution_id: Execution whose status is changing.
            target_status: Requested lifecycle state.
            metadata: Optional finite JSON details for the transition event.

        Returns:
            Stable execution identity and lifecycle projection.

        Raises:
            AuthorizationDenied: If the principal cannot manage the workflow.
            KeyError: If the execution is unavailable in the principal's organization.
            ValueError: If transition metadata is not a finite JSON object.
            WorkflowExecutionTransitionError: If the transition is illegal or tasks remain
                unfinished when completion is requested.

        """
        execution = await session.scalar(
            select(WorkflowExecutionRecord)
            .where(
                WorkflowExecutionRecord.id == execution_id,
                WorkflowExecutionRecord.organization_id == principal.organization_id,
            )
            .with_for_update()
        )
        if execution is None:
            raise KeyError("Workflow execution not found")
        await self._authorization.authorize(
            session,
            principal,
            action="manage_execution",
            resource_type="workflow",
            resource_id=str(execution.workflow_id),
        )

        current_status = WorkflowExecutionStatus(execution.status)
        if current_status == target_status:
            return self._projection(execution)
        WorkflowExecutionStateMachine.transition(current_status, target_status)

        if target_status == WorkflowExecutionStatus.COMPLETED:
            unfinished_count = await session.scalar(
                select(func.count(WorkflowTaskExecutionRecord.id)).where(
                    WorkflowTaskExecutionRecord.execution_id == execution.id,
                    WorkflowTaskExecutionRecord.status.not_in(
                        ("succeeded", "skipped", "compensated")
                    ),
                )
            )
            if unfinished_count:
                raise WorkflowExecutionTransitionError(
                    "Workflow execution cannot complete while task executions remain unfinished"
                )

        if metadata:
            self._validate_json_object("transition metadata", metadata)

        now = datetime.now(UTC)
        execution.status = target_status.value
        if target_status == WorkflowExecutionStatus.RUNNING and execution.started_at is None:
            execution.started_at = now
        if target_status == WorkflowExecutionStatus.CANCELLING:
            execution.cancel_requested_at = now
        if target_status in {
            WorkflowExecutionStatus.CANCELLED,
            WorkflowExecutionStatus.COMPLETED,
            WorkflowExecutionStatus.FAILED,
            WorkflowExecutionStatus.TIMED_OUT,
            WorkflowExecutionStatus.COMPENSATED,
        }:
            execution.completed_at = now
        await session.flush()

        event_metadata: dict[str, object] = {
            "from_status": current_status.value,
            "to_status": target_status.value,
        }
        if metadata:
            event_metadata["details"] = metadata
        await self._append_event(
            session,
            execution,
            event_type="execution.status_changed",
            actor_user_id=principal.user_id,
            metadata=event_metadata,
        )
        await self._audit.record(
            session,
            action="workflow.execution.transitioned",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._projection(execution)
