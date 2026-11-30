"""Explicit, subsystem-owned Workflow task handler contracts and registry."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
import re
from typing import Protocol
from uuid import UUID

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)


_SCOPE = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")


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
    task_id: str = ""
    attempt_number: int = 1
    delegated_scopes: frozenset[str] = frozenset()
    cancellation_requested: asyncio.Event = field(default_factory=asyncio.Event)

    def require_scope(self, scope: str) -> None:
        """Fail closed when a handler attempts an operation not explicitly delegated."""
        if scope not in self.delegated_scopes:
            raise PermissionError("Workflow task execution lacks the required delegated scope")

    def raise_if_cancelled(self) -> None:
        """Allow cooperative handlers to stop when execution cancellation is requested."""
        if self.cancellation_requested.is_set():
            raise asyncio.CancelledError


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


@dataclass(frozen=True, slots=True)
class WorkflowTaskHandlerRegistration:
    """Trusted handler plus the delegated scopes required to execute it."""

    handler: WorkflowTaskHandler
    required_scopes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate handler methods and its declared least-privilege requirements."""
        required_methods = ("validate", "execute", "cancel", "recover")
        if any(not callable(getattr(self.handler, method, None)) for method in required_methods):
            raise TypeError(
                "Workflow task handlers must implement validate, execute, cancel, and recover"
            )
        if len(set(self.required_scopes)) != len(self.required_scopes):
            raise ValueError("Workflow task handler scopes must be unique")
        if any(not _SCOPE.fullmatch(scope) for scope in self.required_scopes):
            raise ValueError("Workflow task handler scopes must be resource:action keys")


class WorkflowTaskHandlerUnavailable(ValueError):
    """Raised when a workflow uses a task type without an installed handler."""


class WorkflowTaskHandlerRegistry:
    """Explicit allow-list of trusted handlers available to this platform process."""

    def __init__(
        self,
        handlers: Mapping[
            WorkflowTaskType,
            WorkflowTaskHandler | WorkflowTaskHandlerRegistration,
        ]
        | None = None,
    ) -> None:
        self._handlers: dict[WorkflowTaskType, WorkflowTaskHandlerRegistration] = {}
        self._sealed = False
        for task_type, handler in (handlers or {}).items():
            self.register(task_type, handler)

    @property
    def supported_types(self) -> frozenset[WorkflowTaskType]:
        """Return task types backed by explicitly registered handlers."""
        return frozenset(self._handlers)

    def register(
        self,
        task_type: WorkflowTaskType,
        handler: WorkflowTaskHandler | WorkflowTaskHandlerRegistration,
        *,
        required_scopes: tuple[str, ...] = (),
    ) -> None:
        """Register one trusted handler before startup seals the registry."""
        if self._sealed:
            raise RuntimeError("Workflow task handler registry is sealed")
        task_type = WorkflowTaskType(task_type)
        if task_type in self._handlers:
            raise ValueError(f"A handler is already registered for {task_type.value}")
        registration = (
            handler
            if isinstance(handler, WorkflowTaskHandlerRegistration)
            else WorkflowTaskHandlerRegistration(handler, required_scopes)
        )
        if required_scopes and isinstance(handler, WorkflowTaskHandlerRegistration):
            raise ValueError("Declare required scopes on the registration, not both arguments")
        self._handlers[task_type] = registration

    def seal(self) -> None:
        """Prevent runtime handler changes after startup validation completes."""
        self._sealed = True

    def get(self, task_type: WorkflowTaskType) -> WorkflowTaskHandler:
        """Resolve a registered handler for side-effect-free definition validation."""
        task_type = WorkflowTaskType(task_type)
        registration = self._handlers.get(task_type)
        if registration is None:
            raise WorkflowTaskHandlerUnavailable(
                f"Workflow task type {task_type.value} has no registered handler"
            )
        return registration.handler

    def resolve(
        self,
        task_type: WorkflowTaskType,
        delegated_scopes: frozenset[str],
    ) -> WorkflowTaskHandler:
        """Resolve a handler only when its complete scope requirements are delegated."""
        task_type = WorkflowTaskType(task_type)
        registration = self._handlers.get(task_type)
        if registration is None:
            raise WorkflowTaskHandlerUnavailable(
                f"Workflow task type {task_type.value} has no registered handler"
            )
        missing_scopes = set(registration.required_scopes) - delegated_scopes
        if missing_scopes:
            raise PermissionError(
                "Workflow task handler requires scopes not delegated to this execution: "
                + ", ".join(sorted(missing_scopes))
            )
        return registration.handler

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
