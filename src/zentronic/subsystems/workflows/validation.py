"""Deterministic structural validation for canonical workflow definitions."""

from collections import deque

from zentronic.subsystems.workflows.definitions import (
    WorkflowDefinitionDocument,
    WorkflowTaskDefinition,
)


class WorkflowDefinitionValidationError(ValueError):
    """Raised when a workflow definition is structurally invalid."""


class WorkflowDefinitionValidator:
    """Validate task identifiers and return a stable topological execution order."""

    def validate(self, definition: WorkflowDefinitionDocument) -> tuple[str, ...]:
        """Validate the dependency graph and return a deterministic topological order.

        Independent tasks retain declaration order, and newly ready dependents are
        considered in their declaration order.

        Args:
            definition: Canonical immutable workflow definition to validate.

        Returns:
            Task identifiers in deterministic topological execution order.

        Raises:
            WorkflowDefinitionValidationError: If identifiers, dependencies, or graph
                structure are invalid or contain a cycle.

        """
        tasks_by_id: dict[str, WorkflowTaskDefinition] = {}
        declaration_order: list[str] = []

        for task in definition.tasks:
            if task.id in tasks_by_id:
                raise WorkflowDefinitionValidationError(
                    f"Duplicate workflow task identifier: {task.id}"
                )
            tasks_by_id[task.id] = task
            declaration_order.append(task.id)

        for task in definition.tasks:
            if task.id in task.depends_on:
                raise WorkflowDefinitionValidationError(
                    f"Workflow task {task.id} cannot depend on itself"
                )
            if len(task.depends_on) != len(set(task.depends_on)):
                raise WorkflowDefinitionValidationError(
                    f"Workflow task {task.id} declares a dependency more than once"
                )
            for dependency_id in task.depends_on:
                if dependency_id not in tasks_by_id:
                    raise WorkflowDefinitionValidationError(
                        f"Workflow task {task.id} references unknown dependency {dependency_id}"
                    )

        indegree: dict[str, int] = {task_id: 0 for task_id in declaration_order}
        dependents: dict[str, list[str]] = {task_id: [] for task_id in declaration_order}
        for task in definition.tasks:
            indegree[task.id] = len(task.depends_on)
            for dependency_id in task.depends_on:
                dependents[dependency_id].append(task.id)

        ready = deque(task_id for task_id in declaration_order if indegree[task_id] == 0)
        ordered: list[str] = []
        while ready:
            task_id = ready.popleft()
            ordered.append(task_id)
            for dependent_id in dependents[task_id]:
                indegree[dependent_id] -= 1
                if indegree[dependent_id] == 0:
                    ready.append(dependent_id)

        if len(ordered) != len(declaration_order):
            cyclic_or_blocked = [task_id for task_id in declaration_order if indegree[task_id] > 0]
            raise WorkflowDefinitionValidationError(
                "Workflow dependency graph contains a cycle involving: "
                + ", ".join(cyclic_or_blocked)
            )

        return tuple(ordered)
