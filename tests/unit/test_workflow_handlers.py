"""Unit coverage for explicit Workflow task-handler registration and validation."""

from uuid import UUID

import pytest

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)
from zentronic.subsystems.workflows.handlers import (
    WorkflowTaskExecutionContext,
    WorkflowTaskHandlerRegistry,
    WorkflowTaskHandlerUnavailable,
    WorkflowTaskResult,
    WorkflowTaskValidationContext,
)


class _Handler:
    """Small test handler used to exercise the registration contract."""

    def __init__(self) -> None:
        self.validated: list[str] = []

    async def validate(
        self, task_definition: WorkflowTaskDefinition, context: WorkflowTaskValidationContext
    ) -> None:
        self.validated.append(task_definition.id)

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        return WorkflowTaskResult(output_data={"ok": True})

    async def cancel(self, task_execution_id: UUID) -> None:
        return None

    async def recover(
        self, task_execution_id: UUID, context: WorkflowTaskExecutionContext
    ) -> WorkflowTaskResult | None:
        return None


def _definition(*types: WorkflowTaskType) -> WorkflowDefinitionDocument:
    return WorkflowDefinitionDocument(
        name="Handler test",
        tasks=[
            WorkflowTaskDefinition(id=f"task-{index}", type=task_type)
            for index, task_type in enumerate(types)
        ],
    )


@pytest.mark.asyncio
async def test_registry_rejects_unregistered_task_types() -> None:
    """Schema recognition alone must not make a task type executable."""
    registry = WorkflowTaskHandlerRegistry()

    with pytest.raises(WorkflowTaskHandlerUnavailable, match="no registered handler"):
        registry.get(WorkflowTaskType.TRANSFORM)

    with pytest.raises(WorkflowTaskHandlerUnavailable, match="no registered handler"):
        await registry.validate_definition(_definition(WorkflowTaskType.TRANSFORM))


@pytest.mark.asyncio
async def test_registry_validates_every_task_in_definition() -> None:
    """Every task is checked against its registered handler before publication."""
    handler = _Handler()
    registry = WorkflowTaskHandlerRegistry({WorkflowTaskType.TRANSFORM: handler})

    await registry.validate_definition(
        _definition(WorkflowTaskType.TRANSFORM, WorkflowTaskType.TRANSFORM)
    )

    assert handler.validated == ["task-0", "task-1"]
    assert registry.supported_types == frozenset({WorkflowTaskType.TRANSFORM})


def test_registry_rejects_duplicate_registration() -> None:
    """A task type cannot be silently replaced by later registration."""
    registry = WorkflowTaskHandlerRegistry({WorkflowTaskType.TRANSFORM: _Handler()})

    with pytest.raises(ValueError, match="already registered"):
        registry.register(WorkflowTaskType.TRANSFORM, _Handler())


def test_registry_rejects_incomplete_handler_contract() -> None:
    """Handlers must implement validation, execution, cancellation, and recovery."""

    class IncompleteHandler:
        async def validate(
            self,
            task_definition: WorkflowTaskDefinition,
            context: WorkflowTaskValidationContext,
        ) -> None:
            return None

    with pytest.raises(TypeError, match="must implement"):
        WorkflowTaskHandlerRegistry(
            {WorkflowTaskType.TRANSFORM: IncompleteHandler()}  # type: ignore[arg-type]
        )
