"""Unit tests for the canonical Phase 2 workflow definition document."""

import pytest
from pydantic import ValidationError

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)


def test_workflow_definition_accepts_staged_core_task_types() -> None:
    """A portable definition accepts only the task types staged for Phase 2 core."""
    definition = WorkflowDefinitionDocument(
        name="approval-flow",
        tasks=[
            WorkflowTaskDefinition(id="prepare", type=WorkflowTaskType.TRANSFORM),
            WorkflowTaskDefinition(
                id="review",
                type=WorkflowTaskType.APPROVAL,
                depends_on=["prepare"],
                timeout_seconds=3600,
            ),
        ],
    )

    assert definition.schema_version == "1.0"
    assert definition.max_concurrency == 10
    assert [task.id for task in definition.tasks] == ["prepare", "review"]
    assert definition.model_dump(mode="json")["tasks"][1]["type"] == "approval"


def test_workflow_definition_rejects_unavailable_integration_task_types() -> None:
    """Schema acceptance must not imply an unimplemented subsystem integration."""
    with pytest.raises(ValidationError):
        WorkflowTaskDefinition(id="call-model", type="model.invoke")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        WorkflowTaskDefinition(id="call-harness", type="harness.invoke")  # type: ignore[arg-type]


def test_workflow_task_definition_rejects_invalid_identifiers_and_extra_fields() -> None:
    """Task identifiers are portable and the canonical schema rejects undeclared fields."""
    with pytest.raises(ValidationError):
        WorkflowTaskDefinition(id="Invalid Task ID", type=WorkflowTaskType.CONDITION)

    with pytest.raises(ValidationError):
        WorkflowTaskDefinition(
            id="safe-task",
            type=WorkflowTaskType.CONDITION,
            execute_python="print('unsafe')",  # type: ignore[call-arg]
        )


def test_workflow_definition_requires_bounded_tasks_and_concurrency() -> None:
    """Definitions cannot be empty or request unbounded concurrency."""
    with pytest.raises(ValidationError):
        WorkflowDefinitionDocument(name="empty", tasks=[])

    with pytest.raises(ValidationError):
        WorkflowDefinitionDocument(
            name="unbounded",
            tasks=[WorkflowTaskDefinition(id="start", type=WorkflowTaskType.CONDITION)],
            max_concurrency=1000,
        )
