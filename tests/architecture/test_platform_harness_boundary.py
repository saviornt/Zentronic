"""Static architecture guards for platform/harness execution ownership."""

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKER_PATH = ROOT / "src/zentronic/infrastructure/tasks/worker.py"
QUEUE_PATH = ROOT / "src/zentronic/infrastructure/tasks/postgres.py"
TASK_MODEL_PATH = ROOT / "src/zentronic/infrastructure/database/models.py"


def _module(path: Path) -> ast.Module:
    """Parse one source module for architecture-level inspection."""
    return ast.parse(path.read_text(encoding="utf-8"))


def _function(module: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    """Find a top-level function or method by name."""
    for node in ast.walk(module):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Expected function {name!r} was not found")


def test_platform_worker_does_not_import_harness_execution_runtime() -> None:
    """Harness runtime implementation must not become a platform-worker dependency."""
    module = _module(WORKER_PATH)
    imported = {
        alias.name
        for node in ast.walk(module)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported.update(
        node.module or "" for node in ast.walk(module) if isinstance(node, ast.ImportFrom)
    )
    assert not any(
        name.startswith("zentronic.subsystems.harnesses")
        or name.startswith("zentronic.infrastructure.runtime")
        for name in imported
    )


def test_platform_queue_claim_and_recovery_are_target_restricted() -> None:
    """Platform queue operations may never claim or recover harness-targeted work."""
    module = _module(QUEUE_PATH)
    for method_name in ("claim", "recover_expired"):
        method = _function(module, method_name)
        comparisons = [
            node
            for node in ast.walk(method)
            if isinstance(node, ast.Compare)
            and isinstance(node.left, ast.Attribute)
            and node.left.attr == "execution_target"
        ]
        assert any(
            any(
                isinstance(value, ast.Constant) and value.value == "platform"
                for value in node.comparators
            )
            for node in comparisons
        ), f"{method_name} must explicitly filter execution_target == 'platform'"


def test_worker_handler_registration_is_platform_only() -> None:
    """Phase 1 handler registrations cannot opt into in-process harness execution."""
    module = _module(WORKER_PATH)
    registration = next(
        node
        for node in module.body
        if isinstance(node, ast.ClassDef) and node.name == "TaskHandlerRegistration"
    )
    target_field = next(
        node
        for node in registration.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "allowed_execution_targets"
    )
    assert isinstance(target_field.value, ast.Tuple)
    assert [item.value for item in target_field.value.elts if isinstance(item, ast.Constant)] == [
        "platform"
    ]
    post_init = next(
        node
        for node in registration.body
        if isinstance(node, ast.FunctionDef) and node.name == "__post_init__"
    )
    assert any(
        isinstance(node, ast.Compare)
        and any(
            isinstance(value, ast.Constant) and value.value == "platform"
            for value in node.comparators
        )
        for node in ast.walk(post_init)
    )


def test_task_persistence_requires_explicit_harness_delegation() -> None:
    """The database invariant requires harness execution to carry delegated scope."""
    module = _module(TASK_MODEL_PATH)
    source = ast.get_source_segment(TASK_MODEL_PATH.read_text(encoding="utf-8"), module)
    assert source is not None
    assert "ck_platform_tasks_execution_target" in source
    assert "harness:execute" in source
    assert "execution_target = 'platform'" in source
