"""Transactional Workflow execution creation and lifecycle coordination."""

from dataclasses import dataclass
from datetime import UTC, datetime
import json
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models import TaskRecord
from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionEventRecord,
    WorkflowExecutionRecord,
    WorkflowRecord,
    WorkflowTaskAttemptRecord,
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


@dataclass(frozen=True, slots=True)
class WorkflowTaskStartResult:
    """Result of claiming a persisted task attempt for execution or recovery."""

    recovery_required: bool
    already_succeeded: bool


@dataclass(frozen=True, slots=True)
class WorkflowTaskWorkerClaim:
    """Queue-verified worker identity and delegated authority for one task attempt."""

    queue_task_id: UUID
    worker_id: str
    organization_id: UUID
    submitted_by_user_id: UUID | None
    delegated_scopes: tuple[str, ...]
    attempt_number: int


class WorkflowExecutionCoordinator:
    """Create authorized executions and serialize lifecycle transitions."""

    def __init__(
        self,
        authorization: PersistentAuthorizationService,
        audit: AuditService,
        validator: WorkflowDefinitionValidator | None = None,
        handler_registry: WorkflowTaskHandlerRegistry | None = None,
    ) -> None:
        self._authorization = authorization
        self._audit = audit
        self._validator = validator or WorkflowDefinitionValidator()
        self._handler_registry = handler_registry or WorkflowTaskHandlerRegistry()

    @staticmethod
    def _validate_json_object(name: str, value: dict[str, object]) -> None:
        """Reject non-object or non-portable JSON values before persistence."""
        if not isinstance(value, dict):
            raise ValueError(f"{name} must be a JSON object")
        try:
            json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must contain only finite JSON values") from exc

    @staticmethod
    def _projection(execution: WorkflowExecutionRecord) -> WorkflowExecutionProjection:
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
        """Append an event while the caller holds the execution row lock."""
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
        """Lock an execution and re-authorize its initiating human principal."""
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
        """Authorize and move a newly created execution into the durable queue state."""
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
        """Move a queued execution to running after a delegated worker claims its task."""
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
        """Append one allow-listed task lifecycle event to the execution history."""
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
        """Complete an execution only after every logical task has succeeded or skipped."""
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
        """Persist a terminal worker failure without requiring manage_execution."""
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

    async def cancel_execution_from_worker(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> WorkflowExecutionProjection:
        """Persist a worker-observed cancellation under the initiating user's delegation."""
        execution = await self._require_initiator_execution(
            session, principal, execution_id=execution_id
        )
        current = WorkflowExecutionStatus(execution.status)
        if current == WorkflowExecutionStatus.CANCELLED:
            return self._projection(execution)
        if current not in {
            WorkflowExecutionStatus.QUEUED,
            WorkflowExecutionStatus.RUNNING,
            WorkflowExecutionStatus.CANCELLING,
        }:
            raise WorkflowExecutionTransitionError(
                f"Worker cannot cancel Workflow execution from {current.value}"
            )
        WorkflowExecutionStateMachine.transition(current, WorkflowExecutionStatus.CANCELLED)
        execution.status = WorkflowExecutionStatus.CANCELLED.value
        execution.cancel_requested_at = execution.cancel_requested_at or datetime.now(UTC)
        execution.completed_at = datetime.now(UTC)
        await self._append_event(
            session,
            execution,
            event_type="execution.cancelled",
            actor_user_id=principal.user_id,
            metadata={
                "from_status": current.value,
                "to_status": WorkflowExecutionStatus.CANCELLED.value,
            },
        )
        await self._audit.record(
            session,
            action="workflow.execution.cancelled",
            outcome="success",
            organization_id=principal.organization_id,
            principal_id=principal.user_id,
        )
        return self._projection(execution)

    async def _load_worker_task_claim(
        self,
        session: AsyncSession,
        claim: WorkflowTaskWorkerClaim,
        *,
        execution_id: UUID,
        task_execution_id: UUID,
    ) -> tuple[
        TaskRecord,
        WorkflowExecutionRecord,
        WorkflowTaskExecutionRecord,
        WorkflowTaskAttemptRecord,
        Principal,
    ]:
        """Verify the live queue lease, initiating user, scope, and linked Workflow records."""
        if (
            not claim.worker_id
            or claim.attempt_number < 1
            or claim.submitted_by_user_id is None
            or "workflow:execute" not in claim.delegated_scopes
        ):
            raise AuthorizationDenied("Workflow worker claim lacks a valid delegated identity")
        queue_task = await session.scalar(
            select(TaskRecord)
            .where(
                TaskRecord.id == claim.queue_task_id,
                TaskRecord.organization_id == claim.organization_id,
                TaskRecord.task_type == "workflow.task.execute",
                TaskRecord.status == "leased",
                TaskRecord.worker_id == claim.worker_id,
                TaskRecord.lease_expires_at > datetime.now(UTC),
            )
            .with_for_update()
        )
        if queue_task is None:
            raise AuthorizationDenied("Workflow worker does not own a live queue lease")
        expected_payload = {
            "execution_id": str(execution_id),
            "task_execution_id": str(task_execution_id),
            "attempt_number": claim.attempt_number,
        }
        if queue_task.payload != expected_payload:
            raise ValueError("Workflow queue payload does not match the claimed task attempt")
        if (
            queue_task.submitted_by_user_id != claim.submitted_by_user_id
            or tuple(queue_task.delegated_scopes)
            != tuple(sorted(set(claim.delegated_scopes)))
        ):
            raise AuthorizationDenied(
                "Workflow worker identity differs from the persisted delegation"
            )
        principal = Principal(claim.submitted_by_user_id, claim.organization_id)
        execution = await session.scalar(
            select(WorkflowExecutionRecord)
            .where(
                WorkflowExecutionRecord.id == execution_id,
                WorkflowExecutionRecord.organization_id == claim.organization_id,
                WorkflowExecutionRecord.created_by_user_id == claim.submitted_by_user_id,
            )
            .with_for_update()
        )
        if execution is None:
            raise AuthorizationDenied("Workflow execution does not belong to the initiating user")
        await self._authorization.authorize(
            session,
            principal,
            action="execute",
            resource_type="workflow",
            resource_id=str(execution.workflow_id),
        )
        task = await session.scalar(
            select(WorkflowTaskExecutionRecord)
            .where(
                WorkflowTaskExecutionRecord.id == task_execution_id,
                WorkflowTaskExecutionRecord.execution_id == execution.id,
                WorkflowTaskExecutionRecord.queue_task_id == queue_task.id,
            )
            .with_for_update()
        )
        if task is None:
            raise ValueError("Queue task is not linked to this Workflow task execution")
        if task.attempt_count != claim.attempt_number:
            raise ValueError("Workflow task attempt counter does not match the queue payload")
        attempt = await session.scalar(
            select(WorkflowTaskAttemptRecord)
            .where(
                WorkflowTaskAttemptRecord.task_execution_id == task.id,
                WorkflowTaskAttemptRecord.attempt_number == claim.attempt_number,
                WorkflowTaskAttemptRecord.queue_task_id == queue_task.id,
            )
            .with_for_update()
        )
        if attempt is None:
            raise ValueError("Workflow task attempt does not match the durable queue task")
        return queue_task, execution, task, attempt, principal

    async def start_task_attempt(
        self,
        session: AsyncSession,
        claim: WorkflowTaskWorkerClaim,
        *,
        execution_id: UUID,
        task_execution_id: UUID,
    ) -> WorkflowTaskStartResult:
        """Start or recover a leased task attempt without duplicating completed work."""
        _, execution, task, attempt, principal = await self._load_worker_task_claim(
            session,
            claim,
            execution_id=execution_id,
            task_execution_id=task_execution_id,
        )
        if task.status == "succeeded" and attempt.status == "succeeded":
            return WorkflowTaskStartResult(recovery_required=False, already_succeeded=True)
        recovery = task.status == "running" and attempt.status == "running"
        if not recovery and (task.status != "queued" or attempt.status != "queued"):
            raise WorkflowExecutionTransitionError(
                f"Workflow task cannot start from task={task.status}, attempt={attempt.status}"
            )
        status = WorkflowExecutionStatus(execution.status)
        if status == WorkflowExecutionStatus.QUEUED:
            WorkflowExecutionStateMachine.transition(status, WorkflowExecutionStatus.RUNNING)
            execution.status = WorkflowExecutionStatus.RUNNING.value
            execution.started_at = execution.started_at or datetime.now(UTC)
            await self._append_event(
                session,
                execution,
                event_type="execution.started",
                actor_user_id=principal.user_id,
                metadata={"from_status": status.value, "to_status": "running"},
            )
            await self._audit.record(
                session,
                action="workflow.execution.started",
                outcome="success",
                organization_id=claim.organization_id,
                principal_id=principal.user_id,
            )
        elif status != WorkflowExecutionStatus.RUNNING:
            raise WorkflowExecutionTransitionError(
                f"Workflow execution cannot run a task from {status.value}"
            )
        now = datetime.now(UTC)
        task.status = "running"
        task.started_at = task.started_at or now
        attempt.status = "running"
        attempt.worker_identity = claim.worker_id
        attempt.started_at = attempt.started_at or now
        await session.flush()
        await self.record_task_event(
            session,
            principal,
            execution_id=execution.id,
            task_id=task.task_id,
            event_type="task.recovered" if recovery else "task.started",
            metadata={
                "task_execution_id": str(task.id),
                "attempt_number": attempt.attempt_number,
                "worker_id": claim.worker_id,
            },
        )
        return WorkflowTaskStartResult(recovery_required=recovery, already_succeeded=False)

    async def complete_task_attempt(
        self,
        session: AsyncSession,
        claim: WorkflowTaskWorkerClaim,
        *,
        execution_id: UUID,
        task_execution_id: UUID,
        output_data: dict[str, object],
    ) -> bool:
        """Persist a successful result and complete the Workflow when all tasks finish."""
        self._validate_json_object("workflow task output", output_data)
        _, execution, task, attempt, principal = await self._load_worker_task_claim(
            session,
            claim,
            execution_id=execution_id,
            task_execution_id=task_execution_id,
        )
        if task.status == "succeeded" and attempt.status == "succeeded":
            return execution.status == WorkflowExecutionStatus.COMPLETED.value
        if task.status != "running" or attempt.status != "running":
            raise WorkflowExecutionTransitionError("Only a running task attempt can succeed")
        now = datetime.now(UTC)
        task.status = "succeeded"
        task.output_data = output_data
        task.finished_at = now
        task.last_error_code = None
        attempt.status = "succeeded"
        attempt.finished_at = now
        attempt.error_code = None
        attempt.error_message = None
        await session.flush()
        await self.record_task_event(
            session,
            principal,
            execution_id=execution.id,
            task_id=task.task_id,
            event_type="task.succeeded",
            metadata={
                "task_execution_id": str(task.id),
                "attempt_number": attempt.attempt_number,
                "output_fields": sorted(output_data),
            },
        )
        rows = list(
            (
                await session.scalars(
                    select(WorkflowTaskExecutionRecord)
                    .where(WorkflowTaskExecutionRecord.execution_id == execution.id)
                    .order_by(WorkflowTaskExecutionRecord.task_id)
                )
            ).all()
        )
        execution.output_data = {row.task_id: row.output_data or {} for row in rows}
        await session.flush()
        completed = await self.complete_execution_from_worker(
            session, principal, execution_id=execution.id
        )
        await self._audit.record(
            session,
            action="workflow.task.succeeded",
            outcome="success",
            organization_id=claim.organization_id,
            principal_id=principal.user_id,
        )
        return completed

    async def fail_task_attempt(
        self,
        session: AsyncSession,
        claim: WorkflowTaskWorkerClaim,
        *,
        execution_id: UUID,
        task_execution_id: UUID,
        error_code: str,
        cancelled: bool = False,
    ) -> None:
        """Persist a failed/cancelled attempt through coordinator-owned lifecycle methods."""
        if not error_code or len(error_code) > 100:
            raise ValueError("Workflow task error code must contain 1-100 characters")
        queue_task, execution, task, attempt, principal = await self._load_worker_task_claim(
            session,
            claim,
            execution_id=execution_id,
            task_execution_id=task_execution_id,
        )
        if task.status in {"failed", "cancelled"} and attempt.status in {"failed", "cancelled"}:
            return
        if task.status != "running" or attempt.status != "running":
            raise WorkflowExecutionTransitionError("Only a running task attempt can fail")
        effective_cancelled = cancelled and queue_task.cancel_requested_at is not None
        now = datetime.now(UTC)
        task_status = "cancelled" if effective_cancelled else "failed"
        task.status = task_status
        task.finished_at = now
        task.last_error_code = error_code
        attempt.status = task_status
        attempt.finished_at = now
        attempt.error_code = error_code
        await session.flush()
        await self.record_task_event(
            session,
            principal,
            execution_id=execution.id,
            task_id=task.task_id,
            event_type="task.cancelled" if effective_cancelled else "task.failed",
            metadata={
                "task_execution_id": str(task.id),
                "attempt_number": attempt.attempt_number,
                "error_code": error_code,
            },
        )
        if effective_cancelled:
            await self.cancel_execution_from_worker(
                session, principal, execution_id=execution.id
            )
        else:
            await self.fail_execution_from_worker(
                session,
                principal,
                execution_id=execution.id,
                failure_code=error_code,
            )

    async def transition_execution(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
        target_status: WorkflowExecutionStatus,
        metadata: dict[str, object] | None = None,
    ) -> WorkflowExecutionProjection:
        """Apply one authorized, row-locked execution transition and append history."""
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
