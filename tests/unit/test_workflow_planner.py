"""Unit tests for deterministic dependency and concurrency planning."""

import pytest

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
    WorkflowTaskType,
)
from zentronic.subsystems.workflows.planner import WorkflowExecutionPlanner


def _definition() -> WorkflowDefinitionDocument:
    """Build a dependency graph with a two-task concurrency limit."""
    return WorkflowDefinitionDocument(
        name="planner",
        max_concurrency=2,
        tasks=[
            WorkflowTaskDefinition(
                id="finish",
                type=WorkflowTaskType.TRANSFORM,
                depends_on=["middle"],
            ),
            WorkflowTaskDefinition(
                id="middle",
                type=WorkflowTaskType.TRANSFORM,
                depends_on=["start"],
            ),
            WorkflowTaskDefinition(id="independent", type=WorkflowTaskType.TRANSFORM),
            WorkflowTaskDefinition(id="start", type=WorkflowTaskType.TRANSFORM),
        ],
    )


def test_planner_returns_stable_dependency_ready_tasks() -> None:
    """Return stable eligible, blocked and dispatchable task identifiers."""
    plan = WorkflowExecutionPlanner().plan(
        _definition(),
        {
            "finish": "pending",
            "middle": "pending",
            "independent": "ready",
            "start": "succeeded",
        },
    )

    assert plan.eligible_task_ids == ("independent", "middle")
    assert plan.newly_ready_task_ids == ("middle",)
    assert plan.blocked_task_ids == ("finish",)
    assert plan.dispatch_task_ids == ("independent", "middle")
    assert plan.available_slots == 2


def test_planner_respects_active_task_concurrency() -> None:
    """Count running tasks against the available dispatch slots."""
    plan = WorkflowExecutionPlanner().plan(
        _definition(),
        {
            "finish": "pending",
            "middle": "pending",
            "independent": "running",
            "start": "succeeded",
        },
    )

    assert plan.active_task_count == 1
    assert plan.available_slots == 1
    assert plan.dispatch_task_ids == ("middle",)


def test_planner_rejects_incomplete_or_unknown_task_state_sets() -> None:
    """Reject incomplete task state mappings and unknown state values."""
    planner = WorkflowExecutionPlanner()
    with pytest.raises(ValueError, match="does not match definition"):
        planner.plan(_definition(), {"start": "succeeded"})
    with pytest.raises(ValueError, match="Unknown workflow task states"):
        planner.plan(
            _definition(),
            {
                "finish": "pending",
                "middle": "pending",
                "independent": "ready",
                "start": "unknown",
            },
        )


def test_planner_never_dispatches_a_task_with_incomplete_dependencies() -> None:
    """Keep dependents blocked when their predecessor has failed."""
    plan = WorkflowExecutionPlanner().plan(
        _definition(),
        {
            "finish": "pending",
            "middle": "pending",
            "independent": "ready",
            "start": "failed",
        },
    )

    assert plan.dispatch_task_ids == ("independent",)
    assert plan.blocked_task_ids == ("middle", "finish")
