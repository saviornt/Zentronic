"""Durable queue adapter for Workflow-owned task execution."""

import asyncio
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
from zentronic.subsystems.authorization.policy import Principal
from zentronic.subsystems.authorization.service import PersistentAuthorizationService
from zentronic.subsystems.tasks.service import TaskSubmissionService
from zentronic.subsystems.workflows.coordinator import (
    WorkflowExecutionCoordinator,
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
        self._session_factory = session_factory
        self._registry = WorkflowTaskHandlerRegistry()
        authorization = PersistentAuthorizationService()
        audit = AuditService()
        queue = PostgresTaskQueue()
        self._coordinator = WorkflowExecutionCoordinator(
            authorization, audit, handler_registry=self._registry
        )
        self._scheduler = WorkflowTaskScheduler(
            TaskSubmissionService(queue, authorization, audit),
            self._coordinator,
            self._registry,
        )

    @staticmethod
    def _parse_payload(payload: dict[str, Any]) -> tuple[UUID, UUID, int]:
        """Validate the exact internal queue payload before using its identifiers."""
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

    async def __call__(
        self,
        worker_context: TaskExecutionContext,
        payload: dict[str, Any],
    ) -> None:
        """Run or recover one task; queue delivery is not workflow task completion."""
        worker_context.require_scope("workflow:execute")
        execution_id, task_execution_id, attempt_number = self._parse_payload(payload)
        claim = WorkflowTaskWorkerClaim(
            queue_task_id=worker_context.task_id,
            worker_id=worker_context.worker_id,
            organization_id=worker_context.organization_id,
            submitted_by_user_id=worker_context.submitted_by_user_id,
            delegated_scopes=worker_context.delegated_scopes,
            attempt_number=attempt_number,
        )
        async with self._session_factory() as session, session.begin():
            start = await self._coordinator.start_task_attempt(
                session, claim, execution_id=execution_id, task_execution_id=task_execution_id
            )
            if start.already_succeeded:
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
            if version is None:
                raise ValueError("Workflow execution version no longer exists")
            definition = WorkflowDefinitionDocument.model_validate(version.definition)
            definition_tasks = {task.id: task for task in definition.tasks}
            task_definition = definition_tasks.get(task_row.task_id)
            if task_definition is None or task_definition.type.value != task_row.task_type:
                raise ValueError("Persisted task does not match its immutable Workflow definition")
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
            task_outputs: dict[str, dict[str, object]] = {}
            for dependency in dependency_rows:
                if dependency.status != "succeeded" or dependency.output_data is None:
                    raise ValueError("Workflow task dependency has not completed successfully")
                task_outputs[dependency.task_id] = dependency.output_data
            workflow_input = dict(execution.input_data)
            workflow_context = dict(execution.context_data)
            workflow_id = execution.workflow_id
            workflow_version_id = execution.workflow_version_id

        handler = self._registry.resolve(
            task_definition.type, frozenset(worker_context.delegated_scopes)
        )
        execution_context = WorkflowTaskExecutionContext(
            execution_id=execution_id,
            task_execution_id=task_execution_id,
            organization_id=worker_context.organization_id,
            workflow_id=workflow_id,
            workflow_version_id=workflow_version_id,
            input_data=workflow_input,
            context_data=workflow_context,
            task_outputs=task_outputs,
            task_id=task_definition.id,
            attempt_number=attempt_number,
            delegated_scopes=frozenset(worker_context.delegated_scopes),
            cancellation_requested=worker_context.cancellation_requested,
        )
        try:
            await handler.validate(
                task_definition,
                WorkflowTaskValidationContext(
                    workflow_input_schema=definition.input_schema,
                    workflow_output_schema=definition.output_schema,
                    task_ids=tuple(task.id for task in definition.tasks),
                ),
            )
            result = (
                await handler.recover(task_execution_id, task_definition, execution_context)
                if start.recovery_required
                else await handler.execute(task_definition, execution_context)
            )
            worker_context.raise_if_cancelled()
            if result is None:
                raise RuntimeError(
                    "Workflow task recovery did not reconcile the interrupted attempt"
                )
        except asyncio.CancelledError:
            if worker_context.cancellation_requested.is_set():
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
                except PermissionError:
                    # A lost lease is not cancellation authority; its next owner recovers.
                    pass
            raise
        except Exception as exc:
            async with self._session_factory() as session, session.begin():
                await self._coordinator.fail_task_attempt(
                    session,
                    claim,
                    execution_id=execution_id,
                    task_execution_id=task_execution_id,
                    error_code=type(exc).__name__[:100],
                )
            return

        if worker_context.submitted_by_user_id is None:
            raise PermissionError("Workflow task has no initiating user")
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
                    Principal(worker_context.submitted_by_user_id, worker_context.organization_id),
                    execution_id=execution_id,
                )


def build_workflow_task_handlers(
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, TaskHandlerRegistration]:
    """Build Workflow handlers on the worker process's existing engine and pool."""
    return {
        "workflow.task.execute": TaskHandlerRegistration(
            WorkflowTaskQueueHandler(session_factory),
            required_scopes=("workflow:execute",),
        )
    }
