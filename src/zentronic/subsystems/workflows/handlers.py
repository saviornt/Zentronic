"""Explicit, subsystem-owned Workflow task handler contracts and registry."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)


@dataclass(frozen=True, slots=True)
class WorkflowTaskValidationContext:
    """Non-secret definition metadata supplied during handler validation."""

    workflow_input_schema: dict[str, object]
    workflow_output_schema: dict[str, object]
    task_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class WorkflowTaskExecutionContext:
    """Scoped execution data; never contains live database sessions."""

    execution_id: UUID
    task_execution_id: UUID
    organization_id: UUID
    workflow_id: UUID
    workflow_version_id: UUID
    input_data: dict[str, object]
    context_data: dict[str, object]
    task_outputs: dict[str, dict[str, object]]


@dataclass(frozen=True, slots=True)
class WorkflowTaskResult:
    """Structured output returned by a task handler."""

    output_data: dict[str, object]


class WorkflowTaskHandler(Protocol):
    """Contract implemented by a trusted handler for one declared task type."""

    async def validate(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskValidationContext,
    ) -> None:
        """Validate task-specific parameters without performing side effects."""

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Execute through the owning subsystem's supported contracts."""

    async def cancel(self, task_execution_id: UUID) -> None:
        """Request cooperative cancellation where supported."""

    async def recover(
        self,
        task_execution_id: UUID,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult | None:
        """Reconcile an interrupted attempt without blindly repeating side effects."""


class WorkflowTaskHandlerUnavailable(ValueError):
    """Raised when a workflow uses a task type without an installed handler."""


class WorkflowTaskHandlerRegistry:
    """Explicit allow-list of trusted handlers available to this platform process."""

    def __init__(
        self,
        handlers: Mapping[WorkflowTaskType, WorkflowTaskHandler] | None = None,
    ) -> None:
        self._handlers: dict[WorkflowTaskType, WorkflowTaskHandler] = {}
        for task_type, handler in (handlers or {}).items():
            self.register(task_type, handler)

    @property
    def supported_types(self) -> frozenset[WorkflowTaskType]:
        """Return task types backed by explicitly registered handlers."""
        return frozenset(self._handlers)

    def register(
        self,
        task_type: WorkflowTaskType,
        handler: WorkflowTaskHandler,
    ) -> None:
        """Register one trusted handler; duplicate registration fails closed."""
        task_type = WorkflowTaskType(task_type)
        if task_type in self._handlers:
            raise ValueError(f"A handler is already registered for {task_type.value}")
        required_methods = ("validate", "execute", "cancel", "recover")
        if any(not callable(getattr(handler, method, None)) for method in required_methods):
            raise TypeError(
                "Workflow task handlers must implement validate, execute, cancel, and recover"
            )
        self._handlers[task_type] = handler

    def get(self, task_type: WorkflowTaskType) -> WorkflowTaskHandler:
        """Resolve a registered handler or raise an explicit unavailable error."""
        task_type = WorkflowTaskType(task_type)
        handler = self._handlers.get(task_type)
        if handler is None:
            raise WorkflowTaskHandlerUnavailable(
                f"Workflow task type {task_type.value} has no registered handler"
            )
        return handler

    async def validate_definition(
        self,
        definition: WorkflowDefinitionDocument,
    ) -> None:
        """Reject unavailable task types and validate every task before publication."""
        context = WorkflowTaskValidationContext(
            workflow_input_schema=definition.input_schema,
            workflow_output_schema=definition.output_schema,
            task_ids=tuple(task.id for task in definition.tasks),
        )
        for task in definition.tasks:
            await self.get(task.type).validate(task, context)
