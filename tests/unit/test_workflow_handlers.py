"""Unit coverage for explicit Workflow task-handler registration and validation."""

import asyncio
from uuid import UUID, uuid4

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
    WorkflowTransformTaskHandler,
    WorkflowTaskValidationContext,
)


class _Handler:
    """Small test handler used to exercise the registration contract."""

    def __init__(self) -> None:
        """Initialize an empty record of validated task identifiers."""
        self.validated: list[str] = []

    async def validate(
        self, task_definition: WorkflowTaskDefinition, context: WorkflowTaskValidationContext
    ) -> None:
        """Record the validated task identifier for later assertions."""
        self.validated.append(task_definition.id)

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        """Return a fixed successful result without external effects."""
        return WorkflowTaskResult(output_data={"ok": True})

    async def cancel(self, task_execution_id: UUID) -> None:
        """Accept cancellation without performing external work."""
        return None

    async def recover(
        self,
        task_execution_id: UUID,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult | None:
        """Return no recovered result for the test attempt."""
        return None


def _definition(*types: WorkflowTaskType) -> WorkflowDefinitionDocument:
    """Build a workflow with sequential identifiers for the supplied task types."""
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
        registry.get(WorkflowTaskType.LOOP)

    with pytest.raises(WorkflowTaskHandlerUnavailable, match="no registered handler"):
        await registry.validate_definition(_definition(WorkflowTaskType.LOOP))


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
        """Represent a deliberately incomplete handler contract."""

        async def validate(
            self,
            task_definition: WorkflowTaskDefinition,
            context: WorkflowTaskValidationContext,
        ) -> None:
            """Accept validation while leaving other required handler methods absent."""
            return None

    with pytest.raises(TypeError, match="must implement"):
        WorkflowTaskHandlerRegistry(
            {WorkflowTaskType.TRANSFORM: IncompleteHandler()}  # type: ignore[arg-type]
        )


@pytest.mark.asyncio
async def test_default_registry_exposes_implemented_core_handlers() -> None:
    """The default registry exposes executable handlers for transform and condition."""
    registry = WorkflowTaskHandlerRegistry()

    assert registry.supported_types == frozenset(
        {WorkflowTaskType.TRANSFORM, WorkflowTaskType.CONDITION}
    )
    assert isinstance(registry.get(WorkflowTaskType.TRANSFORM), WorkflowTransformTaskHandler)


@pytest.mark.asyncio
async def test_transform_handler_projects_inputs_and_direct_dependency_outputs() -> None:
    """Transform performs bounded field projection without evaluating expressions."""
    from zentronic.subsystems.workflows.handlers import WorkflowTaskExecutionContext

    handler = WorkflowTransformTaskHandler()
    task = WorkflowTaskDefinition(
        id="copy",
        type=WorkflowTaskType.TRANSFORM,
        depends_on=["previous"],
        parameters={
            "assign": {
                "customer_name": "input.customer.name",
                "previous_id": "tasks.previous.output.id",
            }
        },
    )
    validation_context = WorkflowTaskValidationContext({}, {}, ("previous", "copy"))
    await handler.validate(task, validation_context)
    execution_context = WorkflowTaskExecutionContext(
        execution_id=uuid4(),
        task_execution_id=uuid4(),
        organization_id=uuid4(),
        workflow_id=uuid4(),
        workflow_version_id=uuid4(),
        input_data={"customer": {"name": "Ada"}},
        context_data={},
        task_outputs={"previous": {"id": "record-17"}},
    )

    result = await handler.execute(task, execution_context)

    assert result.output_data == {"customer_name": "Ada", "previous_id": "record-17"}
    assert (
        await handler.recover(uuid4(), task, execution_context)
    ).output_data == result.output_data


@pytest.mark.asyncio
async def test_transform_handler_rejects_undeclared_dependency_and_missing_path() -> None:
    """Transform cannot read undeclared task outputs or silently coerce missing values."""
    from zentronic.subsystems.workflows.handlers import WorkflowTaskExecutionContext

    handler = WorkflowTransformTaskHandler()
    undeclared = WorkflowTaskDefinition(
        id="copy",
        type=WorkflowTaskType.TRANSFORM,
        parameters={"assign": {"value": "tasks.other.output.value"}},
    )
    with pytest.raises(ValueError, match="direct-dependency"):
        await handler.validate(undeclared, WorkflowTaskValidationContext({}, {}, ("copy",)))

    missing = WorkflowTaskDefinition(
        id="copy",
        type=WorkflowTaskType.TRANSFORM,
        parameters={"assign": {"value": "input.missing"}},
    )
    context = WorkflowTaskExecutionContext(
        execution_id=uuid4(),
        task_execution_id=uuid4(),
        organization_id=uuid4(),
        workflow_id=uuid4(),
        workflow_version_id=uuid4(),
        input_data={},
        context_data={},
        task_outputs={},
    )
    with pytest.raises(ValueError, match="does not exist"):
        await handler.execute(missing, context)


@pytest.mark.asyncio
async def test_transform_handler_honors_cooperative_cancellation() -> None:
    """A cancelled pure transform stops before reading or returning data."""
    from zentronic.subsystems.workflows.handlers import WorkflowTaskExecutionContext

    handler = WorkflowTransformTaskHandler()
    task = WorkflowTaskDefinition(
        id="copy",
        type=WorkflowTaskType.TRANSFORM,
        parameters={"assign": {"value": "input.value"}},
    )
    context = WorkflowTaskExecutionContext(
        execution_id=uuid4(),
        task_execution_id=uuid4(),
        organization_id=uuid4(),
        workflow_id=uuid4(),
        workflow_version_id=uuid4(),
        input_data={"value": 1},
        context_data={},
        task_outputs={},
        cancellation_requested=asyncio.Event(),
    )
    context.cancellation_requested.set()

    with pytest.raises(asyncio.CancelledError):
        await handler.execute(task, context)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("source", "equals", "expected"),
    [
        ("input.enabled", True, True),
        ("input.enabled", 1, False),
        ("tasks.previous.output.label", "ready", True),
        ("tasks.previous.output.label", "waiting", False),
    ],
)
async def test_condition_evaluates_and_recovers_with_type_strict_equality(
    source: str, equals: object, expected: bool
) -> None:
    """The registered condition reads declared fields with deterministic replay."""
    handler = WorkflowTaskHandlerRegistry().get(WorkflowTaskType.CONDITION)
    task = WorkflowTaskDefinition(
        id="compare",
        type=WorkflowTaskType.CONDITION,
        depends_on=["previous"],
        parameters={"source": source, "equals": equals},
    )
    context = WorkflowTaskExecutionContext(
        execution_id=uuid4(),
        task_execution_id=uuid4(),
        organization_id=uuid4(),
        workflow_id=uuid4(),
        workflow_version_id=uuid4(),
        input_data={"enabled": True},
        context_data={},
        task_outputs={"previous": {"label": "ready"}},
    )
    await handler.validate(task, WorkflowTaskValidationContext({}, {}, ("previous", "compare")))
    assert (await handler.execute(task, context)).output_data == {"matched": expected}
    assert await handler.recover(context.task_execution_id, task, context) == (
        await handler.execute(task, context)
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "parameters",
    [
        {"source": "input.fn()", "equals": True},
        {"source": "tasks.undeclared.output.value", "equals": True},
        {"source": "input.enabled", "equals": [True]},
        {"source": "input.number", "equals": float("inf")},
    ],
)
async def test_condition_rejects_invalid_sources_and_comparison_values(
    parameters: dict[str, object],
) -> None:
    """Validation rejects expressions, undeclared dependencies and non-scalar values."""
    task = WorkflowTaskDefinition(
        id="compare", type=WorkflowTaskType.CONDITION, parameters=parameters
    )
    with pytest.raises(ValueError, match="Condition"):
        await WorkflowTaskHandlerRegistry().validate_definition(
            WorkflowDefinitionDocument(name="Invalid condition", tasks=[task])
        )
