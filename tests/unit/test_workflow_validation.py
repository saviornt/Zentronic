"""Unit tests for workflow dependency graph validation."""

import pytest

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)
from zentronic.subsystems.workflows.validation import (
    WorkflowDefinitionValidationError,
    WorkflowDefinitionValidator,
)


def _task(task_id: str, *dependencies: str) -> WorkflowTaskDefinition:
    """Build a minimal graph node for validator tests."""
    return WorkflowTaskDefinition(
        id=task_id,
        type=WorkflowTaskType.TRANSFORM,
        depends_on=list(dependencies),
    )


def _definition(*tasks: WorkflowTaskDefinition) -> WorkflowDefinitionDocument:
    """Build a canonical workflow document for graph validation."""
    return WorkflowDefinitionDocument(name="graph-test", tasks=list(tasks))


def test_validator_returns_stable_topological_order() -> None:
    """Dependencies precede dependents and independent nodes retain declaration order."""
    definition = _definition(
        _task("finish", "middle"),
        _task("independent"),
        _task("middle", "start"),
        _task("start"),
    )

    assert WorkflowDefinitionValidator().validate(definition) == (
        "independent",
        "start",
        "middle",
        "finish",
    )


def test_validator_rejects_duplicate_task_identifiers() -> None:
    """Reject duplicate identifiers within a workflow definition."""
    definition = _definition(_task("duplicate"), _task("duplicate"))

    with pytest.raises(WorkflowDefinitionValidationError, match="Duplicate"):
        WorkflowDefinitionValidator().validate(definition)


def test_validator_rejects_unknown_dependencies() -> None:
    """Reject references to task identifiers absent from the definition."""
    definition = _definition(_task("task-a", "missing"))

    with pytest.raises(WorkflowDefinitionValidationError, match="unknown dependency"):
        WorkflowDefinitionValidator().validate(definition)


def test_validator_rejects_self_dependencies_and_duplicate_edges() -> None:
    """Reject self-dependencies and repeated edges to the same predecessor."""
    validator = WorkflowDefinitionValidator()

    with pytest.raises(WorkflowDefinitionValidationError, match="cannot depend on itself"):
        validator.validate(_definition(_task("task-a", "task-a")))

    with pytest.raises(WorkflowDefinitionValidationError, match="more than once"):
        validator.validate(_definition(_task("task-a"), _task("task-b", "task-a", "task-a")))


def test_validator_rejects_dependency_cycles() -> None:
    """Reject a graph containing a dependency cycle."""
    definition = _definition(
        _task("task-a", "task-c"),
        _task("task-b", "task-a"),
        _task("task-c", "task-b"),
    )

    with pytest.raises(WorkflowDefinitionValidationError, match="contains a cycle"):
        WorkflowDefinitionValidator().validate(definition)
