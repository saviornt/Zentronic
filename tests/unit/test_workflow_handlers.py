"""Unit tests for explicit Workflow task handler registration."""

import asyncio
from uuid import uuid4

import pytest

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)
from zentronic.subsystems.workflows.handlers import (
    WorkflowTaskExecutionContext,
    WorkflowTaskHandlerRegistry,
    WorkflowTaskHandlerRegistration,
    WorkflowTaskHandlerUnavailable,
)


class _TransformHandler:
    async def execute(
        self,
        context: WorkflowTaskExecutionContext,
        parameters: dict[str, object],
    ) -> dict[str, object]:
        context.require_scope("workflow:execute")
        return {"value": parameters.get("value")}


def _context() -> WorkflowTaskExecutionContext:
    return WorkflowTaskExecutionContext(
        execution_id=uuid4(),
        task_execution_id=uuid4(),
        organization_id=uuid4(),
        workflow_id=uuid4(),
        workflow_version_id=uuid4(),
        task_id="transform",
        attempt_number=1,
        input_data={},
        workflow_context={},
        delegated_scopes=frozenset({"workflow:execute"}),
        cancellation_requested=asyncio.Event(),
    )


def test_registry_requires_explicit_handler_registration() -> None:
    registry = WorkflowTaskHandlerRegistry()
    with pytest.raises(WorkflowTaskHandlerUnavailable, match="No approved"):
        registry.resolve(WorkflowTaskType.TRANSFORM)

    registry.register(
        WorkflowTaskType.TRANSFORM,
        WorkflowTaskHandlerRegistration(
            handler=_TransformHandler(),
            required_scopes=("workflow:execute",),
        ),
    )
    registry.validate_definition(
        WorkflowDefinitionDocument(
            name="registered",
            tasks=[WorkflowTaskDefinition(id="transform", type=WorkflowTaskType.TRANSFORM)],
        )
    )
    assert registry.registered_types == ("transform",)


def test_registry_rejects_duplicates_invalid_scopes_and_runtime_mutation() -> None:
    registry = WorkflowTaskHandlerRegistry()
    registration = WorkflowTaskHandlerRegistration(handler=_TransformHandler())
    registry.register(WorkflowTaskType.TRANSFORM, registration)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(WorkflowTaskType.TRANSFORM, registration)
    with pytest.raises(ValueError, match="resource:action"):
        WorkflowTaskHandlerRegistration(
            handler=_TransformHandler(),
            required_scopes=("invalid-scope",),
        )

    registry.seal()
    with pytest.raises(RuntimeError, match="sealed"):
        registry.register(WorkflowTaskType.CONDITION, registration)


def test_context_rejects_undelegated_scope() -> None:
    context = _context()
    with pytest.raises(PermissionError, match="lacks the required"):
        context.require_scope("secret:read")
    context.cancellation_requested.set()
    with pytest.raises(asyncio.CancelledError):
        context.raise_if_cancelled()


def test_registry_rejects_definitions_with_unavailable_task_types() -> None:
    registry = WorkflowTaskHandlerRegistry()
    definition = WorkflowDefinitionDocument(
        name="unavailable",
        tasks=[WorkflowTaskDefinition(id="approval", type=WorkflowTaskType.APPROVAL)],
    )
    with pytest.raises(WorkflowTaskHandlerUnavailable, match="approval"):
        registry.validate_definition(definition)
