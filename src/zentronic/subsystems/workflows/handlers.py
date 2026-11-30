"""Explicit, subsystem-owned Workflow task handler contracts and registry."""

from collections.abc import Mapping
from dataclasses import dataclass
import json
import re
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
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult | None:
        """Reconcile an interrupted attempt without blindly repeating side effects."""


class WorkflowTaskHandlerUnavailable(ValueError):
    """Raised when a workflow uses a task type without an installed handler."""


class WorkflowTransformTaskHandler:
    """Perform bounded, deterministic field projection without executing supplied code."""

    _FIELD = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")
    _TASK_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
    _MAX_ASSIGNMENTS = 128
    _MAX_OUTPUT_BYTES = 1_048_576

    @classmethod
    def _assignments(cls, task_definition: WorkflowTaskDefinition) -> dict[str, str]:
        """Validate and return the target-to-source mapping."""
        parameters = task_definition.parameters
        if set(parameters) != {"assign"} or not isinstance(parameters.get("assign"), dict):
            raise ValueError("Transform parameters must contain only an assign object")
        assignments = parameters["assign"]
        if not 1 <= len(assignments) <= cls._MAX_ASSIGNMENTS:
            raise ValueError("Transform assign must contain 1-128 output fields")

        normalized: dict[str, str] = {}
        for target, source in assignments.items():
            if not isinstance(target, str) or not cls._FIELD.fullmatch(target):
                raise ValueError("Transform output field names are invalid")
            if not isinstance(source, str) or len(source) > 512:
                raise ValueError("Transform sources must be bounded field-reference strings")
            segments = source.split(".")
            if (
                len(segments) < 2
                or segments[0] != "input"
                and not (
                    len(segments) >= 4
                    and segments[0] == "tasks"
                    and segments[2] == "output"
                    and cls._TASK_ID.fullmatch(segments[1])
                    and segments[1] in task_definition.depends_on
                )
                or any(not cls._FIELD.fullmatch(segment) for segment in segments[1:])
            ):
                raise ValueError(
                    "Transform sources must use input.<path> or "
                    "tasks.<direct-dependency>.output.<path>"
                )
            normalized[target] = source
        return normalized

    async def validate(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskValidationContext,
    ) -> None:
        """Reject arbitrary expressions and references outside declared dependencies."""
        if task_definition.type != WorkflowTaskType.TRANSFORM:
            raise ValueError("Transform handler only supports transform tasks")
        self._assignments(task_definition)

    @staticmethod
    def _resolve(source: str, context: WorkflowTaskExecutionContext) -> object:
        """Resolve a validated input or direct-dependency output field path."""
        segments = source.split(".")
        if segments[0] == "input":
            value: object = context.input_data
            path = segments[1:]
        else:
            value = context.task_outputs.get(segments[1], {})
            path = segments[3:]
        for segment in path:
            if not isinstance(value, dict) or segment not in value:
                raise ValueError(f"Transform source path does not exist: {source}")
            value = value[segment]
        return value

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Copy selected fields into a bounded JSON object without coercion or side effects."""
        assignments = self._assignments(task_definition)
        output = {
            target: self._resolve(source, context) for target, source in assignments.items()
        }
        try:
            serialized = json.dumps(
                output,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("Transform output must contain finite JSON values") from exc
        if len(serialized.encode("utf-8")) > self._MAX_OUTPUT_BYTES:
            raise ValueError("Transform output exceeds the 1 MiB limit")
        return WorkflowTaskResult(output_data=json.loads(serialized))

    async def cancel(self, task_execution_id: UUID) -> None:
        """Return immediately because this pure synchronous handler has no external work."""

    async def recover(
        self,
        task_execution_id: UUID,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Re-evaluate the deterministic mapping; it has no external side effects."""
        return await self.execute(task_definition, context)


class WorkflowTaskHandlerRegistry:
    """Explicit allow-list of trusted handlers available to this platform process."""

    def __init__(
        self,
        handlers: Mapping[WorkflowTaskType, WorkflowTaskHandler] | None = None,
    ) -> None:
        self._handlers: dict[WorkflowTaskType, WorkflowTaskHandler] = {}
        if handlers is None:
            self.register(WorkflowTaskType.TRANSFORM, WorkflowTransformTaskHandler())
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
