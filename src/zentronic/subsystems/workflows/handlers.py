"""Explicit, startup-registered contracts for executable Workflow task handlers."""

import asyncio
from dataclasses import dataclass
import re
from typing import Protocol
from uuid import UUID

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskType,
)


_SCOPE = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")


@dataclass(frozen=True, slots=True)
class WorkflowTaskExecutionContext:
    """Bound execution context and explicitly delegated authority for one task attempt."""

    execution_id: UUID
    task_execution_id: UUID
    organization_id: UUID
    workflow_id: UUID
    workflow_version_id: UUID
    task_id: str
    attempt_number: int
    input_data: dict[str, object]
    workflow_context: dict[str, object]
    delegated_scopes: frozenset[str]
    cancellation_requested: asyncio.Event

    def require_scope(self, scope: str) -> None:
        """Fail closed when a handler attempts an operation not explicitly delegated."""
        if scope not in self.delegated_scopes:
            raise PermissionError("Workflow task execution lacks the required delegated scope")

    def raise_if_cancelled(self) -> None:
        """Allow cooperative handlers to stop when execution cancellation is requested."""
        if self.cancellation_requested.is_set():
            raise asyncio.CancelledError


class WorkflowTaskHandler(Protocol):
    """Typed task handler contract; handlers return JSON-compatible result objects."""

    async def execute(
        self,
        context: WorkflowTaskExecutionContext,
        parameters: dict[str, object],
    ) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class WorkflowTaskHandlerRegistration:
    """Operator-approved handler plus the scopes it requires at execution time."""

    handler: WorkflowTaskHandler
    required_scopes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate the handler entrypoint and delegated-scope declarations."""
        if not callable(self.handler.execute):
            raise ValueError("Workflow task handler must expose an async execute method")
        if len(set(self.required_scopes)) != len(self.required_scopes):
            raise ValueError("Workflow task handler scopes must be unique")
        if any(not _SCOPE.fullmatch(scope) for scope in self.required_scopes):
            raise ValueError("Workflow task handler scopes must be resource:action keys")


class WorkflowTaskHandlerUnavailable(LookupError):
    """Raised when a definition references a task type without an approved handler."""


class WorkflowTaskHandlerRegistry:
    """Explicit registry with startup sealing and no dynamic import/evaluation behavior."""

    def __init__(self) -> None:
        self._handlers: dict[WorkflowTaskType, WorkflowTaskHandlerRegistration] = {}
        self._sealed = False

    def register(
        self,
        task_type: WorkflowTaskType,
        registration: WorkflowTaskHandlerRegistration,
    ) -> None:
        """Register one concrete handler before the registry is sealed."""
        if self._sealed:
            raise RuntimeError("Workflow task handler registry is sealed")
        if task_type in self._handlers:
            raise ValueError(f"Workflow task handler is already registered: {task_type.value}")
        self._handlers[task_type] = registration

    def seal(self) -> None:
        """Prevent runtime mutation after startup validation completes."""
        self._sealed = True

    def resolve(self, task_type: WorkflowTaskType) -> WorkflowTaskHandlerRegistration:
        """Return an approved handler or fail closed for an unavailable task type."""
        registration = self._handlers.get(task_type)
        if registration is None:
            raise WorkflowTaskHandlerUnavailable(
                f"No approved Workflow task handler is registered for {task_type.value}"
            )
        return registration

    def validate_definition(self, definition: WorkflowDefinitionDocument) -> None:
        """Reject definitions that require task handlers unavailable in this runtime."""
        unavailable = sorted(
            {task.type.value for task in definition.tasks if task.type not in self._handlers}
        )
        if unavailable:
            raise WorkflowTaskHandlerUnavailable(
                "Workflow definition requires unavailable task handlers: " + ", ".join(unavailable)
            )

    @property
    def registered_types(self) -> tuple[str, ...]:
        """Return registered task types in stable lexical order."""
        return tuple(sorted(task_type.value for task_type in self._handlers))
