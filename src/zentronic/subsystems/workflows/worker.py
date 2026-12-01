"""Durable queue adapter for Workflow-owned task execution."""

import asyncio
import json
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zentronic.infrastructure.database.models_workflows import (
    WorkflowExecutionRecord,
    WorkflowTaskExecutionRecord,
    WorkflowVersionRecord,
)
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.infrastructure.tasks.worker import TaskExecutionContext, TaskHandlerRegistration
from zentronic.subsystems.audit.service import AuditService
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.tasks.service import TaskSubmissionService
from zentronic.subsystems.workflows.coordinator import (
    WorkflowExecutionCoordinator,
    WorkflowTaskCancellationNotRequested,
    WorkflowTaskWorkerClaim,
)
from zentronic.subsystems.workflows.definitions import WorkflowDefinitionDocument
from zentronic.subsystems.workflows.handlers import (
    WorkflowTaskExecutionContext,
    WorkflowTaskHandlerRegistry,
    WorkflowTaskValidationContext,
)
from zentronic.subsystems.workflows.scheduler import WorkflowTaskScheduler


class WorkflowTaskQueueHandler:
    """Execute one claimed Workflow task and persist its outcome through the coordinator."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Initialize the Workflow queue handler with its persistence session factory.

        Args:
            session_factory: Async session factory used for coordinator-owned transactions.

        """
        self._session_factory = session_factory
        self._registry = WorkflowTaskHandlerRegistry()
        self._authorization = PersistentAuthorizationService()
        audit = AuditService()
        queue = PostgresTaskQueue()
        task_submission = TaskSubmissionService(queue, self._authorization, audit)
        self._coordinator = WorkflowExecutionCoordinator(
            self._authorization,
            audit,
            handler_registry=self._registry,
            task_submission_service=task_submission,
        )
        self._scheduler = WorkflowTaskScheduler(
            task_submission,
            self._coordinator,
            self._registry,
        )

    @staticmethod
    def _parse_payload(payload: dict[str, Any]) -> tuple[UUID, UUID, int]:
        """Validate the exact internal queue payload before using its identifiers.

        Args:
            payload: Internal queue payload containing execution, task, and attempt IDs.

        Returns:
            Workflow execution ID, task execution ID, and positive attempt number.

        Raises:
            ValueError: If the payload shape, UUID values, or attempt number is invalid.

        """
        if set(payload) != {"execution_id", "task_execution_id", "attempt_number"}:
            raise ValueError("Workflow queue payload has an invalid shape")
        try:
            execution_id = UUID(payload["execution_id"])
            task_execution_id = UUID(payload["task_execution_id"])
        except (TypeError, ValueError) as exc:
            raise ValueError("Workflow queue payload identifiers must be UUIDs") from exc
        attempt_number = payload["attempt_number"]
        if (
            isinstance(attempt_number, bool)
            or not isinstance(attempt_number, int)
            or attempt_number < 1
        ):
            raise ValueError("Workflow queue attempt number must be a positive integer")
        return execution_id, task_execution_id, attempt_number

    async def __call__(self, worker_context: TaskExecutionContext, payload: dict[str, Any]) -> None:
        """Run or recover one logical task; queue delivery is not task completion.

        The coordinator owns durable Workflow state. This handler validates the queue
        claim, executes outside database transactions, and records outcomes through the
        coordinator rather than treating queue acknowledgement as workflow completion.
        Coroutine cancellation is propagated. A claimed attempt acknowledges
        Workflow cancellation only with both durable requests and a valid lease;
        lease loss or a queue-only signal cannot settle Workflow state.

        Args:
            worker_context: Queue-verified platform worker identity and delegated scopes.
            payload: Internal queue payload for one workflow task attempt.

        Raises:
            PermissionError: If the worker lacks workflow delegation or initiating identity.
            ValueError: If the payload or persisted workflow/task contract is inconsistent.
            AuthorizationDenied: If the initiating principal is no longer authorized.

        """
        worker_context.require_scope("workflow:execute")
        if worker_context.submitted_by_user_id is None:
            raise PermissionError("Workflow task has no initiating user")
        execution_id, task_execution_id, attempt_number = self._parse_payload(payload)
        claim = WorkflowTaskWorkerClaim(
            queue_task_id=worker_context.task_id,
            worker_id=worker_context.worker_id,
            organization_id=worker_context.organization_id,
            submitted_by_user_id=worker_context.submitted_by_user_id,
            delegated_scopes=worker_context.delegated_scopes,
            attempt_number=attempt_number,
        )
        attempt_claimed = False
        try:
            async with self._session_factory() as session, session.begin():
                start = await self._coordinator.start_task_attempt(
                    session,
                    claim,
                    execution_id=execution_id,
                    task_execution_id=task_execution_id,
                )
                attempt_claimed = True
                if start.already_terminal:
                    return
                execution = await session.scalar(
                    select(WorkflowExecutionRecord).where(
                        WorkflowExecutionRecord.id == execution_id,
                        WorkflowExecutionRecord.organization_id == worker_context.organization_id,
                    )
                )
                task_row = await session.scalar(
                    select(WorkflowTaskExecutionRecord).where(
                        WorkflowTaskExecutionRecord.id == task_execution_id,
                        WorkflowTaskExecutionRecord.execution_id == execution_id,
                    )
                )
                if execution is None or task_row is None:
                    raise ValueError("Workflow execution or task execution no longer exists")
                version = await session.get(WorkflowVersionRecord, execution.workflow_version_id)
                if version is None or version.published_at is None:
                    raise ValueError("Published Workflow execution version no longer exists")
                definition = WorkflowDefinitionDocument.model_validate(version.definition)
                definition_tasks = {task.id: task for task in definition.tasks}
                task_definition = definition_tasks.get(task_row.task_id)
                if task_definition is None or task_definition.type.value != task_row.task_type:
                    raise ValueError(
                        "Persisted task does not match its immutable Workflow definition"
                    )
                dependency_rows = list(
                    (
                        await session.scalars(
                            select(WorkflowTaskExecutionRecord).where(
                                WorkflowTaskExecutionRecord.execution_id == execution_id,
                                WorkflowTaskExecutionRecord.task_id.in_(task_definition.depends_on),
                            )
                        )
                    ).all()
                )
                if {row.task_id for row in dependency_rows} != set(task_definition.depends_on):
                    raise ValueError("Workflow task dependency records are incomplete")
                task_outputs: dict[str, dict[str, object]] = {}
                for dependency in dependency_rows:
                    if dependency.status not in {"succeeded", "skipped"}:
                        raise ValueError("Workflow task dependency has not completed successfully")
                    task_outputs[dependency.task_id] = dependency.output_data or {}
                handler = self._registry.resolve(
                    task_definition.type, frozenset(worker_context.delegated_scopes)
                )
                principal = Principal(
                    worker_context.submitted_by_user_id,
                    worker_context.organization_id,
                )
                for scope in self._registry.required_scopes_for(task_definition.type):
                    if scope == "workflow:execute":
                        continue
                    resource_type, action = scope.split(":", 1)
                    await self._authorization.authorize(
                        session,
                        principal,
                        action=action,
                        resource_type=resource_type,
                    )
                workflow_execution_context = WorkflowTaskExecutionContext(
                    execution_id=execution_id,
                    task_execution_id=task_execution_id,
                    organization_id=worker_context.organization_id,
                    workflow_id=execution.workflow_id,
                    workflow_version_id=execution.workflow_version_id,
                    input_data=dict(execution.input_data),
                    context_data=dict(execution.context_data),
                    task_outputs=task_outputs,
                    task_id=task_definition.id,
                    attempt_number=attempt_number,
                    delegated_scopes=frozenset(worker_context.delegated_scopes),
                    cancellation_requested=worker_context.cancellation_requested,
                )

            worker_context.raise_if_cancelled()
            await handler.validate(
                task_definition,
                WorkflowTaskValidationContext(
                    workflow_input_schema=definition.input_schema,
                    workflow_output_schema=definition.output_schema,
                    task_ids=tuple(task.id for task in definition.tasks),
                ),
            )
            result = (
                await handler.recover(
                    task_execution_id, task_definition, workflow_execution_context
                )
                if start.recovery_required
                else await handler.execute(task_definition, workflow_execution_context)
            )
            if result is None:
                raise RuntimeError(
                    "Workflow task recovery did not reconcile the interrupted attempt"
                )
            worker_context.raise_if_cancelled()
            try:
                serialized_output = json.dumps(result.output_data, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ValueError("Workflow task output must be finite JSON data") from exc
            if len(serialized_output.encode("utf-8")) > 1_048_576:
                raise ValueError("Workflow task output exceeds the 1 MiB limit")
        except asyncio.CancelledError:
            if attempt_claimed and worker_context.cancellation_requested.is_set():
                try:
                    async with self._session_factory() as session, session.begin():
                        await self._coordinator.fail_task_attempt(
                            session,
                            claim,
                            execution_id=execution_id,
                            task_execution_id=task_execution_id,
                            error_code="TASK_CANCELLED",
                            cancelled=True,
                        )
                except AuthorizationDenied, WorkflowTaskCancellationNotRequested:
                    # A lost lease or a queue-only signal cannot settle Workflow state.
                    pass
            raise
        except Exception as exc:
            if not attempt_claimed:
                raise
            async with self._session_factory() as session, session.begin():
                await self._coordinator.fail_task_attempt(
                    session,
                    claim,
                    execution_id=execution_id,
                    task_execution_id=task_execution_id,
                    error_code=type(exc).__name__[:100],
                )
            return

        async with self._session_factory() as session, session.begin():
            completed = await self._coordinator.complete_task_attempt(
                session,
                claim,
                execution_id=execution_id,
                task_execution_id=task_execution_id,
                output_data=result.output_data,
            )
            if not completed:
                await self._scheduler.schedule_ready_tasks(
                    session,
                    Principal(
                        worker_context.submitted_by_user_id,
                        worker_context.organization_id,
                    ),
                    execution_id=execution_id,
                )


def build_workflow_task_handlers(
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, TaskHandlerRegistration]:
    """Build Workflow handlers on the worker process's existing engine and pool.

    Args:
        session_factory: Worker-owned asynchronous session factory; its engine
            and connection pool remain owned by the worker process.

    Returns:
        Mapping of queue task types to registrations requiring workflow:execute.
    """
    return {
        "workflow.task.execute": TaskHandlerRegistration(
            WorkflowTaskQueueHandler(session_factory),
            required_scopes=("workflow:execute",),
        )
    }
