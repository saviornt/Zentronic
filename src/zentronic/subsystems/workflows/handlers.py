"""Explicit, subsystem-owned Workflow task handler contracts and registry."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
import json
import math
import re
from typing import Protocol
from uuid import UUID

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)


_FIELD = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")
_TASK_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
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
        """Require a scope to be explicitly delegated to this task execution.

        Args:
            scope: Canonical resource:action scope required by the operation.

        Raises:
            PermissionError: If the requested scope was not delegated.

        """
        if scope not in self.delegated_scopes:
            raise PermissionError("Workflow task execution lacks the required delegated scope")

    def raise_if_cancelled(self) -> None:
        """Raise cancellation when the execution has requested that the handler stop.

        Raises:
            asyncio.CancelledError: If cancellation has been requested.

        """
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
        """Validate task-specific parameters without performing side effects.

        Args:
            task_definition: Immutable task node being validated.
            context: Non-secret metadata and workflow schema context.

        Raises:
            ValueError: If task parameters or referenced contracts are invalid.

        """

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Execute a task through the owning subsystem's supported contracts.

        Args:
            task_definition: Immutable task node being executed.
            context: Scoped execution identity, inputs, outputs, and delegated authority.

        Returns:
            Structured task output produced by the registered handler.

        """

    async def cancel(self, task_execution_id: UUID) -> None:
        """Request cooperative cancellation where supported.

        Args:
            task_execution_id: Logical Workflow task execution being cancelled.

        """

    async def recover(
        self,
        task_execution_id: UUID,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult | None:
        """Reconcile an interrupted attempt without blindly repeating side effects.

        Args:
            task_execution_id: Logical Workflow task execution being recovered.
            task_definition: Immutable task node associated with the attempt.
            context: Scoped execution identity and previously persisted task outputs.

        Returns:
            Recovered task output when the operation can be reconciled; otherwise None.

        """


def _is_field_reference(source: str, definition: WorkflowTaskDefinition) -> bool:
    """Check whether a bounded field path refers to an allowed data source.

    Args:
        source: Candidate dotted path of at most 512 characters.
        definition: Task definition declaring the permitted direct dependencies.

    Returns:
        True if the path references input or a declared dependency output and
        every required field segment matches the allowed syntax.

    """
    if len(source) > 512:
        return False
    segments = source.split(".")
    is_input = len(segments) >= 2 and segments[0] == "input"
    is_dependency = (
        len(segments) >= 4
        and segments[0] == "tasks"
        and segments[2] == "output"
        and _TASK_ID.fullmatch(segments[1]) is not None
        and segments[1] in definition.depends_on
    )
    return (is_input or is_dependency) and all(
        _FIELD.fullmatch(segment) is not None for segment in segments[1:]
    )


def _require_json_scalar(value: object) -> None:
    """Require a finite JSON scalar without coercing its type.

    Args:
        value: Candidate null, boolean, string, integer, or floating-point value.

    Raises:
        ValueError: If the value is not a supported scalar or is a non-finite float.

    """
    if type(value) not in (type(None), bool, str, int, float) or (
        isinstance(value, float) and not math.isfinite(value)
    ):
        raise ValueError("Condition comparison requires finite JSON scalar values")


def _resolve_field_reference(source: str, context: WorkflowTaskExecutionContext) -> object:
    """Resolve a validated input or direct-dependency output field path.

    Args:
        source: Validated dotted path beginning with input or tasks.
        context: Scoped input and completed dependency output data.

    Returns:
        Value at the requested path.

    Raises:
        ValueError: If a referenced field is absent or is not a mapping.

    """
    segments = source.split(".")
    if segments[0] == "input":
        value: object = context.input_data
        path = segments[1:]
    else:
        value = context.task_outputs.get(segments[1], {})
        path = segments[3:]
    for segment in path:
        if not isinstance(value, dict) or segment not in value:
            raise ValueError(f"Workflow source path does not exist: {source}")
        value = value[segment]
    return value


class WorkflowTransformTaskHandler:
    """Perform bounded, deterministic field projection without executing supplied code."""

    _MAX_ASSIGNMENTS = 128
    _MAX_OUTPUT_BYTES = 1_048_576

    @classmethod
    def _assignments(cls, task_definition: WorkflowTaskDefinition) -> dict[str, str]:
        """Validate and return the target-to-source mapping.

        Args:
            task_definition: Transform task whose assignment mapping is checked.

        Returns:
            Mapping from output field names to validated input/dependency paths.

        Raises:
            ValueError: If the assignment object, target names, or source paths are invalid.

        """
        parameters = task_definition.parameters
        if set(parameters) != {"assign"} or not isinstance(parameters.get("assign"), dict):
            raise ValueError("Transform parameters must contain only an assign object")
        assignments = parameters["assign"]
        if not 1 <= len(assignments) <= cls._MAX_ASSIGNMENTS:
            raise ValueError("Transform assign must contain 1-128 output fields")

        normalized: dict[str, str] = {}
        for target, source in assignments.items():
            if not isinstance(target, str) or not _FIELD.fullmatch(target):
                raise ValueError("Transform output field names are invalid")
            if not isinstance(source, str) or len(source) > 512:
                raise ValueError("Transform sources must be bounded field-reference strings")
            if not _is_field_reference(source, task_definition):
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
        """Reject arbitrary expressions and references outside declared dependencies.

        Args:
            task_definition: Transform task definition to validate.
            context: Workflow schemas and task identifiers available to the definition.

        Raises:
            ValueError: If the task type or any transform parameter is unsupported.

        """
        if task_definition.type != WorkflowTaskType.TRANSFORM:
            raise ValueError("Transform handler only supports transform tasks")
        self._assignments(task_definition)

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Copy selected fields into a bounded JSON object without coercion or side effects.

        Args:
            task_definition: Validated transform task and its source mappings.
            context: Scoped execution inputs and completed dependency outputs.

        Returns:
            JSON-compatible output containing only the selected fields.

        Raises:
            asyncio.CancelledError: If execution cancellation has been requested.
            ValueError: If a source path is missing, output is not finite JSON, or the
                serialized output exceeds the configured size limit.

        """
        context.raise_if_cancelled()
        assignments = self._assignments(task_definition)
        output = {
            target: _resolve_field_reference(source, context)
            for target, source in assignments.items()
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
        """Return immediately because this pure transform handler has no external work.

        Args:
            task_execution_id: Logical task execution identifier; no external resource is held.

        """

    async def recover(
        self,
        task_execution_id: UUID,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Re-evaluate the deterministic mapping; it has no external side effects.

        Args:
            task_execution_id: Logical task execution being recovered.
            task_definition: Immutable transform task definition.
            context: Scoped execution inputs and dependency outputs.

        Returns:
            Deterministic output produced by re-evaluating the transform.

        """
        return await self.execute(task_definition, context)


class WorkflowConditionTaskHandler:
    """Evaluate a strict, side-effect-free comparison against a JSON scalar."""

    @staticmethod
    def _comparison(task_definition: WorkflowTaskDefinition) -> tuple[str, object]:
        """Validate and extract a condition task's exact comparison parameters.

        Args:
            task_definition: Condition task declaring its source and equals values.

        Returns:
            Validated field reference and expected JSON scalar.

        Raises:
            ValueError: If the task type, parameter keys, source, or scalar is invalid.

        """
        parameters = task_definition.parameters
        if task_definition.type != WorkflowTaskType.CONDITION:
            raise ValueError("Condition handler only supports condition tasks")
        if parameters.keys() != {"source", "equals"}:
            raise ValueError("Condition parameters must contain only source and equals")
        source = parameters["source"]
        if not isinstance(source, str) or not _is_field_reference(source, task_definition):
            raise ValueError("Condition source must reference input or a direct dependency output")
        expected: object = parameters["equals"]
        _require_json_scalar(expected)
        return source, expected

    async def validate(
        self, task_definition: WorkflowTaskDefinition, context: WorkflowTaskValidationContext
    ) -> None:
        """Validate the comparison and restrict its scope to the declared task graph.

        Args:
            task_definition: Condition task with its comparison parameters.
            context: Definition validation metadata.

        Raises:
            ValueError: If the comparison or its source reference is invalid.

        """
        self._comparison(task_definition)

    async def execute(
        self, task_definition: WorkflowTaskDefinition, context: WorkflowTaskExecutionContext
    ) -> WorkflowTaskResult:
        """Compare the referenced scalar using type-strict equality.

        Args:
            task_definition: Immutable condition task and comparison parameters.
            context: Scoped input and direct dependency output data.

        Returns:
            A result with a boolean matched field.

        Raises:
            asyncio.CancelledError: If cooperative cancellation has been requested.
            ValueError: If the comparison, reference, or resolved value is invalid.

        """
        context.raise_if_cancelled()
        source, expected = self._comparison(task_definition)
        actual = _resolve_field_reference(source, context)
        _require_json_scalar(actual)
        return WorkflowTaskResult(
            output_data={"matched": type(actual) is type(expected) and actual == expected}
        )

    async def cancel(self, task_execution_id: UUID) -> None:
        """Acknowledge cancellation because the comparison holds no external resources.

        Args:
            task_execution_id: Identifier of the logical task being cancelled.

        """

    async def recover(
        self,
        task_execution_id: UUID,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Repeat the comparison without external side effects.

        Args:
            task_execution_id: Identifier of the logical task being recovered.
            task_definition: Immutable condition task and comparison parameters.
            context: Scoped input and direct dependency output data.

        Returns:
            The deterministic match result.

        """
        return await self.execute(task_definition, context)


@dataclass(frozen=True, slots=True)
class WorkflowTaskHandlerRegistration:
    """Trusted handler plus the delegated scopes required to execute it."""

    handler: WorkflowTaskHandler
    required_scopes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate handler methods and its declared least-privilege requirements.

        Raises:
            TypeError: If the handler does not implement the required methods.
            ValueError: If delegated scopes are duplicated or malformed.

        """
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
        """Initialize the explicit allow-list of trusted Workflow task handlers.

        Args:
            handlers: Optional mapping of task types to handlers or registrations.
                The default registry installs built-in transform and condition handlers.

        """
        self._handlers: dict[WorkflowTaskType, WorkflowTaskHandlerRegistration] = {}
        self._sealed = False
        if handlers is None:
            self.register(WorkflowTaskType.TRANSFORM, WorkflowTransformTaskHandler())
            self.register(WorkflowTaskType.CONDITION, WorkflowConditionTaskHandler())
        for task_type, handler in (handlers or {}).items():
            self.register(task_type, handler)

    @property
    def supported_types(self) -> frozenset[WorkflowTaskType]:
        """Return task types backed by explicitly registered handlers.

        Returns:
            Immutable set of task types with registered implementations.

        """
        return frozenset(self._handlers)

    def register(
        self,
        task_type: WorkflowTaskType,
        handler: WorkflowTaskHandler | WorkflowTaskHandlerRegistration,
        *,
        required_scopes: tuple[str, ...] = (),
    ) -> None:
        """Register one trusted handler before startup seals the registry.

        Args:
            task_type: Canonical workflow task type implemented by the handler.
            handler: Trusted handler or registration with explicit scope requirements.
            required_scopes: Optional least-privilege scopes required by the handler.

        Raises:
            RuntimeError: If registration is attempted after the registry is sealed.
            ValueError: If a handler already exists or scope configuration is invalid.

        """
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
        """Resolve a registered handler for side-effect-free definition validation.

        Args:
            task_type: Task type whose registered implementation is required.

        Returns:
            Trusted handler registered for the requested task type.

        Raises:
            WorkflowTaskHandlerUnavailable: If no handler is registered for the type.

        """
        task_type = WorkflowTaskType(task_type)
        registration = self._handlers.get(task_type)
        if registration is None:
            raise WorkflowTaskHandlerUnavailable(
                f"Workflow task type {task_type.value} has no registered handler"
            )
        return registration.handler

    def required_scopes_for(self, task_type: WorkflowTaskType) -> tuple[str, ...]:
        """Return the immutable least-privilege scope requirements for a handler.

        Args:
            task_type: Task type whose scope requirements are requested.

        Returns:
            Tuple of canonical resource:action scopes required by the handler.

        Raises:
            WorkflowTaskHandlerUnavailable: If no handler is registered for the type.

        """
        task_type = WorkflowTaskType(task_type)
        registration = self._handlers.get(task_type)
        if registration is None:
            raise WorkflowTaskHandlerUnavailable(
                f"Workflow task type {task_type.value} has no registered handler"
            )
        return registration.required_scopes

    def resolve(
        self,
        task_type: WorkflowTaskType,
        delegated_scopes: frozenset[str],
    ) -> WorkflowTaskHandler:
        """Resolve a handler only when its complete scope requirements are delegated.

        Args:
            task_type: Task type whose registered implementation is required.
            delegated_scopes: Immutable set of scopes granted to this execution.

        Returns:
            Trusted handler whose required scopes are all delegated.

        Raises:
            WorkflowTaskHandlerUnavailable: If no handler is registered for the type.
            PermissionError: If one or more required scopes are missing.

        """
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
        """Reject unavailable task types and validate every task before publication.

        Args:
            definition: Immutable workflow definition to validate before publication.

        Raises:
            WorkflowTaskHandlerUnavailable: If any task type lacks a registered handler.
            ValueError: If any task handler rejects its task-specific configuration.

        """
        context = WorkflowTaskValidationContext(
            workflow_input_schema=definition.input_schema,
            workflow_output_schema=definition.output_schema,
            task_ids=tuple(task.id for task in definition.tasks),
        )
        for task in definition.tasks:
            await self.get(task.type).validate(task, context)
