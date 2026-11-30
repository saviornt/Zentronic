"""Durable queue scheduling for dependency-ready Workflow task executions."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionRecord,
    WorkflowTaskAttemptRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.tasks.service import TaskSubmissionService
from zentronic.subsystems.workflows.coordinator import WorkflowExecutionCoordinator
from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
)
from zentronic.subsystems.workflows.handlers import WorkflowTaskHandlerRegistry
from zentronic.subsystems.workflows.planner import WorkflowExecutionPlanner


@dataclass(frozen=True, slots=True)
class WorkflowTaskSchedulingResult:
    """Stable result of one transactionally persisted scheduling pass."""

    execution_id: UUID
    queued_task_execution_ids: tuple[UUID, ...]
    newly_ready_task_ids: tuple[str, ...]
    blocked_task_ids: tuple[str, ...]
    active_task_count: int
    available_slots: int


class WorkflowTaskScheduler:
    """Plan and enqueue ready Workflow tasks while PostgreSQL remains authoritative."""

    def __init__(
        self,
        task_submission: TaskSubmissionService,
        coordinator: WorkflowExecutionCoordinator,
        handler_registry: WorkflowTaskHandlerRegistry,
        planner: WorkflowExecutionPlanner | None = None,
    ) -> None:
        """Initialize scheduling with the platform queue and Workflow owners.

        Args:
            task_submission: Platform task submission service used for queue delivery.
            coordinator: Workflow state owner used to validate execution transitions.
            handler_registry: Allow-list of installed task handlers and delegated scopes.
            planner: Optional deterministic planner; defaults to the standard planner.

        """
        self._task_submission = task_submission
        self._coordinator = coordinator
        self._handler_registry = handler_registry
        self._planner = planner or WorkflowExecutionPlanner()

    async def schedule_ready_tasks(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        execution_id: UUID,
    ) -> WorkflowTaskSchedulingResult:
        """Queue only dependency-ready tasks within the caller's transaction.

        Args:
            session: Active database session; transaction ownership stays with the caller.
            principal: Initiating human principal whose current authority is revalidated.
            execution_id: Workflow execution whose ready tasks should be scheduled.

        Returns:
            Persisted scheduling result with queue identifiers and readiness counts.

        Raises:
            KeyError: If the execution or its published workflow version is unavailable.
            ValueError: If persisted task rows disagree with the immutable definition or
                an attempt limit has been exhausted.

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
        if execution.created_by_user_id is None:
            raise ValueError(
                "Service-initiated Workflow scheduling requires the service-principal path"
            )
        version = await session.scalar(
            select(WorkflowVersionRecord).where(
                WorkflowVersionRecord.id == execution.workflow_version_id,
                WorkflowVersionRecord.workflow_id == execution.workflow_id,
                WorkflowVersionRecord.published_at.is_not(None),
            )
        )
        if version is None:
            raise KeyError("Published workflow version not found")
        definition = WorkflowDefinitionDocument.model_validate(version.definition)
        await self._handler_registry.validate_definition(definition)
        definition_tasks = {task.id: task for task in definition.tasks}
        task_rows = list(
            (
                await session.scalars(
                    select(WorkflowTaskExecutionRecord)
                    .where(WorkflowTaskExecutionRecord.execution_id == execution.id)
                    .order_by(WorkflowTaskExecutionRecord.task_id)
                    .with_for_update()
                )
            ).all()
        )
        task_by_id = {task.task_id: task for task in task_rows}
        if set(task_by_id) != set(definition_tasks):
            raise ValueError("Persisted Workflow task rows do not match the immutable definition")
        for task_id, task in task_by_id.items():
            if task.task_type != definition_tasks[task_id].type.value:
                raise ValueError(
                    f"Persisted task type does not match immutable definition for {task_id}"
                )
        plan = self._planner.plan(
            definition,
            {task.task_id: task.status for task in task_rows},
        )

        await self._coordinator.queue_execution(
            session,
            principal,
            execution_id=execution.id,
        )
        for task_id in plan.newly_ready_task_ids:
            task_by_id[task_id].status = "ready"

        queued_ids: list[UUID] = []
        for task_id in plan.dispatch_task_ids:
            task = task_by_id[task_id]
            if task.status != "ready":
                continue
            task_type = definition_tasks[task_id].type
            self._handler_registry.get(task_type)
            delegated_scopes = sorted(
                {"workflow:execute", *self._handler_registry.required_scopes_for(task_type)}
            )
            attempt_number = task.attempt_count + 1
            if attempt_number > task.max_attempts:
                raise ValueError("Workflow task exhausted its configured attempt limit")
            submission = await self._task_submission.submit_for_workflow(
                session,
                principal,
                workflow_id=execution.workflow_id,
                execution_id=execution.id,
                task_execution_id=task.id,
                attempt_number=attempt_number,
                delegated_scopes=delegated_scopes,
            )
            task.attempt_count = attempt_number
            task.status = "queued"
            task.queue_task_id = submission.task_id
            task.idempotency_key = f"workflow-task:{execution.id}:{task.id}:{attempt_number}"
            session.add(
                WorkflowTaskAttemptRecord(
                    task_execution_id=task.id,
                    attempt_number=task.attempt_count,
                    status="queued",
                    queue_task_id=submission.task_id,
                )
            )
            queued_ids.append(task.id)

        await session.flush()
        return WorkflowTaskSchedulingResult(
            execution_id=execution.id,
            queued_task_execution_ids=tuple(queued_ids),
            newly_ready_task_ids=plan.newly_ready_task_ids,
            blocked_task_ids=plan.blocked_task_ids,
            active_task_count=plan.active_task_count,
            available_slots=plan.available_slots,
        )
