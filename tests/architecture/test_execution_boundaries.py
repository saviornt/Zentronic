"""Static architecture guardrails for platform and harness execution ownership."""

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKER = ROOT / "src/zentronic/infrastructure/tasks/worker.py"
LIFESPAN = ROOT / "src/zentronic/bootstrap/lifespan.py"


def _imported_modules(path: Path) -> set[str]:
    """Return absolute module names referenced by import statements."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def test_platform_worker_does_not_depend_on_harness_runtime() -> None:
    """Harness execution remains behind its own runtime boundary, not platform worker."""
    imports = _imported_modules(WORKER)
    assert not any(
        module.startswith(
            (
                "zentronic.subsystems.harnesses",
                "zentronic.infrastructure.runtime",
            )
        )
        for module in imports
    )


def test_api_lifespan_does_not_start_background_execution_processes() -> None:
    """Task workers and outbox dispatchers remain separately supervised processes."""
    imports = _imported_modules(LIFESPAN)
    assert "zentronic.infrastructure.tasks.worker" not in imports
    assert "zentronic.infrastructure.events.outbox" not in imports
