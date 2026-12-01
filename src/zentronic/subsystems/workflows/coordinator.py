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
    WorkflowShareRecord,
    WorkflowTaskAttemptRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.tasks.service import (
    TaskSubmissionService,
    TaskWorkerClaimProjection,
)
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


class WorkflowTaskCancellationNotRequested(WorkflowExecutionTransitionError):
    """A worker attempted to acknowledge cancellation without both durable requests."""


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
    already_terminal: bool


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
        task_submission_service: TaskSubmissionService | None = None,
    ) -> None:
        """Initialize execution coordination with explicit platform service owners.

        Args:
            authorization: Persistent authorization service for workflow operations.
            audit: Audit writer used within the caller's transaction.
            validator: Optional canonical definition validator.
            handler_registry: Optional allow-list of installed task handlers.
            task_submission_service: Tasks-owned queue contract used to verify worker claims.

        """
        self._authorization = authorization
        self._audit = audit
        self._validator = validator or WorkflowDefinitionValidator()
        self._handler_registry = handler_registry or WorkflowTaskHandlerRegistry()
        self._task_submission_service = task_submission_service

    @staticmethod
    def _validate_json_object(name: str, value: dict[str, object]) -> None:
        """Reject non-object or non-portable JSON values before persistence.

        Args:
            name: Field name included in validation errors.
            value: JSON object to validate.

        Raises:
            ValueError: If the value is not an object or contains non-finite/non-JSON data.

        """
        if not isinstance(value, dict):
            raise ValueError(f"{name} must be a JSON object")
        try:
            json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must contain only finite JSON values") from exc

    @staticmethod
    def _projection(execution: WorkflowExecutionRecord) -> WorkflowExecutionProjection:
        """Map a persistence record to its stable execution projection.

        Args:
            execution: Workflow execution persistence record.

        Returns:
            Safe execution identity and lifecycle metadata.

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
            execution: Locked execution record receiving the event.
            event_type: Canonical lifecycle event identifier.
            actor_user_id: Initiating user responsible for the transition, if present.
            metadata: Non-secret JSON-compatible event metadata.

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

    @staticmethod
    async def _executable_workflow(
        session: AsyncSession, principal: Principal, workflow_id: UUID
    ) -> WorkflowRecord:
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
        if workflow.created_by_user_id != principal.user_id:
            share = await session.scalar(
                select(WorkflowShareRecord.id)
                .where(
                    WorkflowShareRecord.organization_id == principal.organization_id,
                    WorkflowShareRecord.workflow_id == workflow_id,
                    WorkflowShareRecord.recipient_id == principal.user_id,
                    WorkflowShareRecord.expires_at > func.clock_timestamp(),
                )
                .limit(1)
                .with_for_update(read=True, key_share=True)
            )
            if share is None:
                raise KeyError("Workflow not found")
        return workflow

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
        """Create an execution against an exact published workflow version.

        Input and context values may contain only non-secret data and authorized resource
        references. Secret material belongs in the Secrets subsystem, never execution state.

        Args:
            session: Active database session; transaction ownership remains with caller.
            principal: Authenticated initiating principal.
            workflow_id: Workflow identity to execute.
            workflow_version_id: Exact published version pinned to this execution.
            input_data: JSON object validated against the workflow input contract.
            context_data: Optional non-secret execution context.
            trigger_type: Supported source that initiated the execution.
            trigger_reference: Optional bounded reference to the triggering event or schedule.
            idempotency_key: Optional initiator-scoped key for duplicate-safe invocation.
            correlation_id: Optional external correlation identifier.
            deadline_at: Optional timezone-aware execution deadline.

        Returns:
            Stable execution projection, including the pinned workflow version.

        Raises:
            AuthorizationDenied: If the principal cannot execute the workflow.
            KeyError: If the workflow or published version is unavailable.
            ValueError: If input, context, metadata, or deadline values are invalid.
            WorkflowExecutionIdempotencyConflict: If the key is reused for a different request.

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
        workflow = await self._executable_workflow(session, principal, workflow_id)
        if idempotency_key is not None:
            if not idempotency_key or len(idempotency_key) > 255:
                raise ValueError("Idempotency key must contain 1-255 characters")
            lock_key = (
                f"workflow-execution:{principal.organization_id}:{principal.user_id}:"
                f"{idempotency_key}"
            )
            await session.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(lock_key, 0)))
            )
            existing = await session.scalar(
                select(WorkflowExecutionRecord).where(
                    WorkflowExecutionRecord.organization_id == principal.organization_id,
                    WorkflowExecutionRecord.created_by_user_id == principal.user_id,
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

    async def queue_execution(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> WorkflowExecutionProjection:
        """Authorize and move a newly created execution into the durable queue state.

        Args:
            session: Active database session; transaction ownership remains with caller.
            principal: Initiating principal authorized to execute the workflow.
            execution_id: Newly created execution to queue.

        Returns:
            Stable execution projection after the queue transition.

        Raises:
            AuthorizationDenied: If the execution does not belong to the initiating user.
            KeyError: If the execution is unavailable in the principal's organization.
            WorkflowExecutionTransitionError: If its current state cannot be queued.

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
            raise AuthorizationDenied("Only the initiating user may queue this execution")
        await self._authorization.authorize(
            session,
            principal,
            action="execute",
            resource_type="workflow",
            resource_id=str(execution.workflow_id),
        )
        await self._executable_workflow(session, principal, execution.workflow_id)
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

    async def _load_worker_task_claim(
        self,
        session: AsyncSession,
        claim: WorkflowTaskWorkerClaim,
        *,
        execution_id: UUID,
        task_execution_id: UUID,
    ) -> tuple[
        TaskWorkerClaimProjection,
        WorkflowExecutionRecord,
        WorkflowTaskExecutionRecord,
        WorkflowTaskAttemptRecord,
        Principal,
    ]:
        """Verify the queue lease through Tasks and load coordinator-owned Workflow state.

        Args:
            session: Active database session and caller-owned transaction.
            claim: Queue-verified worker identity and delegated authority.
            execution_id: Workflow execution associated with the queue task.
            task_execution_id: Logical Workflow task execution being claimed.

        Returns:
            Verified queue claim, locked execution/task/attempt records, and initiating principal.

        Raises:
            AuthorizationDenied: If the worker claim lacks valid delegated identity.
            RuntimeError: If the Tasks service integration is unavailable.
            ValueError: If queue payload, task linkage, or attempt identity is inconsistent.

        """
        if (
            not claim.worker_id
            or claim.attempt_number < 1
            or claim.submitted_by_user_id is None
            or "workflow:execute" not in claim.delegated_scopes
        ):
            raise AuthorizationDenied("Workflow worker claim lacks a valid delegated identity")
        if self._task_submission_service is None:
            raise RuntimeError("Task submission service is required for Workflow worker execution")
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
        expected_payload = {
            "execution_id": str(execution_id),
            "task_execution_id": str(task_execution_id),
            "attempt_number": claim.attempt_number,
        }
        queue_task = await self._task_submission_service.require_workflow_worker_claim(
            session,
            task_id=claim.queue_task_id,
            worker_id=claim.worker_id,
            organization_id=claim.organization_id,
            submitted_by_user_id=claim.submitted_by_user_id,
            delegated_scopes=claim.delegated_scopes,
            expected_payload=expected_payload,
        )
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
                WorkflowTaskExecutionRecord.queue_task_id == queue_task.task_id,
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
                WorkflowTaskAttemptRecord.queue_task_id == queue_task.task_id,
            )
            .with_for_update()
        )
        if attempt is None:
            raise ValueError("Workflow task attempt does not match the durable queue task")
        return queue_task, execution, task, attempt, principal

    @staticmethod
    def _has_cancellation_request(
        execution: WorkflowExecutionRecord, queue_task: TaskWorkerClaimProjection
    ) -> bool:
        """Require both durable Workflow and queue cancellation requests.

        Args:
            execution: Locked Workflow execution record.
            queue_task: Verified queue claim for the linked delivery.

        Returns:
            True if the execution is cancelling and both requests are recorded.
        """
        return (
            execution.status == WorkflowExecutionStatus.CANCELLING.value
            and execution.cancel_requested_at is not None
            and queue_task.cancel_requested_at is not None
        )

    async def start_task_attempt(
        self,
        session: AsyncSession,
        claim: WorkflowTaskWorkerClaim,
        *,
        execution_id: UUID,
        task_execution_id: UUID,
    ) -> WorkflowTaskStartResult:
        """Start or recover a leased task attempt without duplicating completed work.

        Args:
            session: Active database session and caller-owned transaction.
            claim: Queue-verified worker identity and delegated authority.
            execution_id: Workflow execution containing the task.
            task_execution_id: Logical task execution whose attempt is started.

        Returns:
            Result indicating whether recovery is required or the task is already terminal.

        Raises:
            AuthorizationDenied: If the queue claim or initiating principal is invalid.
            WorkflowExecutionTransitionError: If execution, task, or attempt state is illegal.
            ValueError: If the persisted task and immutable workflow definition disagree.

        """
        queue_task, execution, task, attempt, principal = await self._load_worker_task_claim(
            session,
            claim,
            execution_id=execution_id,
            task_execution_id=task_execution_id,
        )
        terminal_states = {
            ("succeeded", "succeeded"),
            ("failed", "failed"),
            ("cancelled", "cancelled"),
        }
        if (task.status, attempt.status) in terminal_states:
            return WorkflowTaskStartResult(recovery_required=False, already_terminal=True)
        recovery = task.status == "running" and attempt.status == "running"
        if not recovery and (task.status != "queued" or attempt.status != "queued"):
            raise WorkflowExecutionTransitionError(
                f"Workflow task cannot start from task={task.status}, attempt={attempt.status}"
            )
        status = WorkflowExecutionStatus(execution.status)
        if self._has_cancellation_request(execution, queue_task):
            await self.fail_task_attempt(
                session,
                claim,
                execution_id=execution_id,
                task_execution_id=task_execution_id,
                error_code="TASK_CANCELLED",
                cancelled=True,
            )
            return WorkflowTaskStartResult(recovery_required=False, already_terminal=True)
        try:
            await self._executable_workflow(session, principal, execution.workflow_id)
        except KeyError:
            await self.fail_task_attempt(
                session,
                claim,
                execution_id=execution_id,
                task_execution_id=task_execution_id,
                error_code="WORKFLOW_ACCESS_REVOKED",
                cancelled=False,
            )
            return WorkflowTaskStartResult(recovery_required=False, already_terminal=True)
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
        await self._append_event(
            session,
            execution,
            event_type="task.recovered" if recovery else "task.started",
            actor_user_id=principal.user_id,
            metadata={
                "task_id": task.task_id,
                "task_execution_id": str(task.id),
                "attempt_number": attempt.attempt_number,
                "worker_id": claim.worker_id,
            },
        )
        await self._audit.record(
            session,
            action="workflow.task.recovered" if recovery else "workflow.task.started",
            outcome="success",
            organization_id=claim.organization_id,
            principal_id=principal.user_id,
        )
        return WorkflowTaskStartResult(recovery_required=recovery, already_terminal=False)

    async def complete_task_attempt(
        self,
        session: AsyncSession,
        claim: WorkflowTaskWorkerClaim,
        *,
        execution_id: UUID,
        task_execution_id: UUID,
        output_data: dict[str, object],
    ) -> bool:
        """Persist a successful result and complete the Workflow when all tasks finish.

        Args:
            session: Active database session and caller-owned transaction.
            claim: Queue-verified worker identity and delegated authority.
            execution_id: Workflow execution containing the task.
            task_execution_id: Logical task execution being completed.
            output_data: JSON-compatible task output, excluding secret material.

        Returns:
            True when the caller should stop dispatching work for this execution.

        Raises:
            AuthorizationDenied: If the queue claim or initiating principal is invalid.
            ValueError: If output data is not a finite JSON object.
            WorkflowExecutionTransitionError: If the task attempt is not running.

        """
        self._validate_json_object("workflow task output", output_data)
        queue_task, execution, task, attempt, principal = await self._load_worker_task_claim(
            session,
            claim,
            execution_id=execution_id,
            task_execution_id=task_execution_id,
        )
        if task.status == "succeeded" and attempt.status == "succeeded":
            return execution.status == WorkflowExecutionStatus.COMPLETED.value
        if task.status != "running" or attempt.status != "running":
            raise WorkflowExecutionTransitionError("Only a running task attempt can succeed")
        if self._has_cancellation_request(execution, queue_task):
            await self.fail_task_attempt(
                session,
                claim,
                execution_id=execution_id,
                task_execution_id=task_execution_id,
                error_code="TASK_CANCELLED",
                cancelled=True,
            )
            return True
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
        await self._append_event(
            session,
            execution,
            event_type="task.succeeded",
            actor_user_id=principal.user_id,
            metadata={
                "task_id": task.task_id,
                "task_execution_id": str(task.id),
                "attempt_number": attempt.attempt_number,
                "output_fields": sorted(output_data),
            },
        )
        unfinished = await session.scalar(
            select(func.count(WorkflowTaskExecutionRecord.id)).where(
                WorkflowTaskExecutionRecord.execution_id == execution.id,
                WorkflowTaskExecutionRecord.status.not_in(("succeeded", "skipped")),
            )
        )
        completed = not unfinished
        if completed:
            current = WorkflowExecutionStatus(execution.status)
            WorkflowExecutionStateMachine.transition(current, WorkflowExecutionStatus.COMPLETED)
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
            execution.status = WorkflowExecutionStatus.COMPLETED.value
            execution.completed_at = now
            await session.flush()
            await self._append_event(
                session,
                execution,
                event_type="execution.completed",
                actor_user_id=principal.user_id,
                metadata={
                    "status": WorkflowExecutionStatus.COMPLETED.value,
                    "task_count": len(rows),
                },
            )
            await self._audit.record(
                session,
                action="workflow.execution.completed",
                outcome="success",
                organization_id=claim.organization_id,
                principal_id=principal.user_id,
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
        """Persist a failed or cancelled attempt and transition its Workflow execution.

        For cancellation, record each acknowledgement while the execution is
        locked. Emit the terminal execution event only after all queued and
        running tasks have settled.

        Args:
            session: Active database session and caller-owned transaction.
            claim: Queue-verified worker identity and delegated authority.
            execution_id: Workflow execution containing the task.
            task_execution_id: Logical task execution whose attempt failed.
            error_code: Bounded, non-secret error category.
            cancelled: Whether the worker is acknowledging Workflow-owned cancellation.

        Raises:
            AuthorizationDenied: If the queue claim or initiating principal is invalid.
            ValueError: If the error code is empty or exceeds the supported length.
            WorkflowExecutionTransitionError: If the task attempt cannot fail from its state.
            WorkflowTaskCancellationNotRequested: If cancellation is acknowledged without
                both durable requests.

        """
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
        valid_state = (task.status, attempt.status) in {
            ("queued", "queued"),
            ("running", "running"),
        }
        if not valid_state:
            raise WorkflowExecutionTransitionError("Only a queued or running task attempt can fail")
        current = WorkflowExecutionStatus(execution.status)
        has_request = self._has_cancellation_request(execution, queue_task)
        if cancelled and not has_request:
            raise WorkflowTaskCancellationNotRequested(
                "Workflow task cancellation requires execution and queue cancellation requests"
            )
        cancelled = has_request
        if cancelled:
            error_code = "TASK_CANCELLED"
        target = WorkflowExecutionStatus.CANCELLED if cancelled else WorkflowExecutionStatus.FAILED
        WorkflowExecutionStateMachine.transition(current, target)
        now = datetime.now(UTC)
        task_status = "cancelled" if cancelled else "failed"
        task.status = task_status
        task.finished_at = now
        task.last_error_code = error_code
        attempt.status = task_status
        attempt.finished_at = now
        attempt.error_code = error_code
        await session.flush()
        await self._append_event(
            session,
            execution,
            event_type="task.cancelled" if cancelled else "task.failed",
            actor_user_id=principal.user_id,
            metadata={
                "task_id": task.task_id,
                "task_execution_id": str(task.id),
                "attempt_number": attempt.attempt_number,
                "error_code": error_code,
            },
        )
        await self._audit.record(
            session,
            action="workflow.task.cancelled" if cancelled else "workflow.task.failed",
            outcome="success",
            organization_id=claim.organization_id,
            principal_id=principal.user_id,
        )
        if cancelled:
            active_tasks = await session.scalar(
                select(func.count(WorkflowTaskExecutionRecord.id)).where(
                    WorkflowTaskExecutionRecord.execution_id == execution.id,
                    WorkflowTaskExecutionRecord.status.in_(("queued", "running")),
                )
            )
            if active_tasks:
                return
        execution.status = target.value
        execution.failure_code = None if cancelled else error_code
        execution.completed_at = now
        await self._append_event(
            session,
            execution,
            event_type="execution.cancelled" if cancelled else "execution.failed",
            actor_user_id=principal.user_id,
            metadata={
                "from_status": current.value,
                "to_status": target.value,
                "failure_code": None if cancelled else error_code,
            },
        )
        await self._audit.record(
            session,
            action=("workflow.execution.cancelled" if cancelled else "workflow.execution.failed"),
            outcome="success",
            organization_id=claim.organization_id,
            principal_id=principal.user_id,
        )

    async def request_cancellation(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> WorkflowExecutionProjection:
        """Stop new Workflow work and request cancellation of scheduled deliveries.

        The caller commits Workflow state, queue signals, history and audit together.
        Repeat the request to reconcile deliveries that have settled since the
        previous call. A live leased delivery must acknowledge cancellation before
        the execution becomes terminal.

        Args:
            session: Active session in the caller's transaction.
            principal: Tenant-scoped operator with Workflow management permission.
            execution_id: Execution to cancel.

        Returns:
            The persisted cancelling or cancelled execution projection.

        Raises:
            AuthorizationDenied: If the caller cannot manage the execution.
            KeyError: If the execution cannot be found in the caller's tenant.
            RuntimeError: If a scheduled delivery cannot be resolved through Tasks.
            WorkflowExecutionTransitionError: If cancellation is illegal from the
                current execution state.

        """
        execution = await session.scalar(
            select(WorkflowExecutionRecord)
            .where(
                WorkflowExecutionRecord.id == execution_id,
                WorkflowExecutionRecord.organization_id == principal.organization_id,
                WorkflowExecutionRecord.created_by_user_id == principal.user_id,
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
        current = WorkflowExecutionStatus(execution.status)
        if current == WorkflowExecutionStatus.CANCELLED:
            return self._projection(execution)
        WorkflowExecutionStateMachine.transition(current, WorkflowExecutionStatus.CANCELLED)
        if execution.cancel_requested_at is None:
            execution.cancel_requested_at = datetime.now(UTC)
            await self._append_event(
                session,
                execution,
                event_type="execution.cancel_requested",
                actor_user_id=principal.user_id,
                metadata={"from_status": current.value},
            )
            await self._audit.record(
                session,
                action="workflow.execution.cancel_requested",
                outcome="success",
                organization_id=principal.organization_id,
                principal_id=principal.user_id,
            )
        tasks = (
            await session.scalars(
                select(WorkflowTaskExecutionRecord)
                .where(
                    WorkflowTaskExecutionRecord.execution_id == execution_id,
                    WorkflowTaskExecutionRecord.status.in_(
                        ("pending", "ready", "waiting", "queued", "running")
                    ),
                )
                .order_by(WorkflowTaskExecutionRecord.task_id)
                .with_for_update()
            )
        ).all()
        draining = False
        for task in tasks:
            if task.status in {"queued", "running"}:
                if task.queue_task_id is None or self._task_submission_service is None:
                    raise RuntimeError("Workflow queue delivery cannot be resolved")
                queue_status = await self._task_submission_service.cancel_workflow_delivery(
                    session,
                    organization_id=principal.organization_id,
                    task_id=task.queue_task_id,
                    expected_payload={
                        "execution_id": str(execution_id),
                        "task_execution_id": str(task.id),
                        "attempt_number": task.attempt_count,
                    },
                )
                if queue_status == "requested":
                    draining = True
                    continue
                attempt = await session.scalar(
                    select(WorkflowTaskAttemptRecord)
                    .where(
                        WorkflowTaskAttemptRecord.task_execution_id == task.id,
                        WorkflowTaskAttemptRecord.attempt_number == task.attempt_count,
                        WorkflowTaskAttemptRecord.queue_task_id == task.queue_task_id,
                    )
                    .with_for_update()
                )
                if attempt is None or attempt.status not in {"queued", "running"}:
                    raise RuntimeError("Workflow queue delivery has no matching active attempt")
                attempt.status = "cancelled"
                attempt.finished_at = datetime.now(UTC)
                attempt.error_code = "TASK_CANCELLED"
            task.status = "cancelled"
            task.finished_at = datetime.now(UTC)
            task.last_error_code = "TASK_CANCELLED"
            await self._append_event(
                session,
                execution,
                event_type="task.cancelled",
                actor_user_id=principal.user_id,
                metadata={"task_id": task.task_id, "task_execution_id": str(task.id)},
            )

        if draining:
            if current != WorkflowExecutionStatus.CANCELLING:
                WorkflowExecutionStateMachine.transition(
                    current, WorkflowExecutionStatus.CANCELLING
                )
            execution.status = WorkflowExecutionStatus.CANCELLING.value
            await session.flush()
        else:
            execution.status = WorkflowExecutionStatus.CANCELLED.value
            execution.completed_at = datetime.now(UTC)
            await self._append_event(
                session,
                execution,
                event_type="execution.cancelled",
                actor_user_id=principal.user_id,
                metadata={"from_status": current.value, "to_status": execution.status},
            )
            await self._audit.record(
                session,
                action="workflow.execution.cancelled",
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
        """Apply one authorized, row-locked execution transition and append history.

        Args:
            session: Active database session and caller-owned transaction.
            principal: Principal authorized to manage the execution.
            execution_id: Execution whose state is changing.
            target_status: Requested lifecycle state.
            metadata: Optional non-secret JSON object recorded with the transition.

        Returns:
            Stable execution projection after the transition.

        Raises:
            AuthorizationDenied: If the principal cannot manage the execution.
            KeyError: If the execution is not available in the principal's organization.
            ValueError: If transition metadata is not a finite JSON object.
            WorkflowExecutionTransitionError: If the transition violates the lifecycle graph
                or unfinished task executions prevent completion.

        """
        execution = await session.scalar(
            select(WorkflowExecutionRecord)
            .where(
                WorkflowExecutionRecord.id == execution_id,
                WorkflowExecutionRecord.organization_id == principal.organization_id,
                WorkflowExecutionRecord.created_by_user_id == principal.user_id,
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
