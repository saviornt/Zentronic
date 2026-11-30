"""Unit tests for Workflow task handler scope and lifecycle contracts."""

import asyncio
from uuid import UUID, uuid4

import pytest

from zentronic.subsystems.workflows.definitions import WorkflowTaskDefinition, WorkflowTaskType
from zentronic.subsystems.workflows.handlers import (
    WorkflowTaskExecutionContext,
    WorkflowTaskHandlerRegistry,
    WorkflowTaskHandlerRegistration,
    WorkflowTaskResult,
    WorkflowTaskValidationContext,
)


class _Handler:
    async def validate(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskValidationContext,
    ) -> None:
        return None

    async def execute(
        self,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult:
        return WorkflowTaskResult(output_data={})

    async def cancel(self, task_execution_id: UUID) -> None:
        return None

    async def recover(
        self,
        task_execution_id: UUID,
        task_definition: WorkflowTaskDefinition,
        context: WorkflowTaskExecutionContext,
    ) -> WorkflowTaskResult | None:
        return None


def _context() -> WorkflowTaskExecutionContext:
    return WorkflowTaskExecutionContext(
        execution_id=uuid4(),
        task_execution_id=uuid4(),
        organization_id=uuid4(),
        workflow_id=uuid4(),
        workflow_version_id=uuid4(),
        input_data={},
        context_data={},
        task_outputs={},
        task_id="transform",
        attempt_number=1,
        delegated_scopes=frozenset({"workflow:execute"}),
        cancellation_requested=asyncio.Event(),
    )


def test_task_context_enforces_delegated_scopes_and_cooperative_cancellation() -> None:
    context = _context()
    context.require_scope("workflow:execute")
    with pytest.raises(PermissionError, match="lacks the required"):
        context.require_scope("secret:read")

    context.cancellation_requested.set()
    with pytest.raises(asyncio.CancelledError):
        context.raise_if_cancelled()


def test_handler_registry_resolves_only_with_required_delegated_scopes() -> None:
    registry = WorkflowTaskHandlerRegistry(handlers={})
    handler = _Handler()
    registry.register(
        WorkflowTaskType.TRANSFORM,
        WorkflowTaskHandlerRegistration(
            handler=handler,
            required_scopes=("workflow:execute",),
        ),
    )

    assert registry.get(WorkflowTaskType.TRANSFORM) is handler
    assert (
        registry.resolve(
            WorkflowTaskType.TRANSFORM,
            frozenset({"workflow:execute"}),
        )
        is handler
    )
    with pytest.raises(PermissionError, match="not delegated"):
        registry.resolve(WorkflowTaskType.TRANSFORM, frozenset())


def test_handler_registry_rejects_invalid_scopes_duplicates_and_post_seal_changes() -> None:
    registry = WorkflowTaskHandlerRegistry(handlers={})
    with pytest.raises(ValueError, match="resource:action"):
        WorkflowTaskHandlerRegistration(
            handler=_Handler(),
            required_scopes=("invalid",),
        )

    registration = WorkflowTaskHandlerRegistration(handler=_Handler())
    registry.register(WorkflowTaskType.TRANSFORM, registration)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(WorkflowTaskType.TRANSFORM, registration)

    registry.seal()
    with pytest.raises(RuntimeError, match="sealed"):
        registry.register(WorkflowTaskType.CONDITION, _Handler())
