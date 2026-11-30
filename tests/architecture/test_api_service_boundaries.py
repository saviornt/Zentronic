"""Static checks for API-to-subsystem application-service boundaries."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_MODULES = (
    ROOT / "src/zentronic/api/v1/tasks.py",
    ROOT / "src/zentronic/api/v1/harnesses.py",
    ROOT / "src/zentronic/api/v1/authorization.py",
    ROOT / "src/zentronic/api/v1/service_identities.py",
    ROOT / "src/zentronic/api/v1/auth.py",
    ROOT / "src/zentronic/api/v1/secrets.py",
    ROOT / "src/zentronic/api/service_auth.py",
)
FORBIDDEN_API_IMPORTS = (
    "zentronic.infrastructure.database.models",
    "zentronic.infrastructure.tasks.postgres",
)


def _module(path: Path) -> ast.Module:
    """Parse one source module for architecture-level inspection."""
    return ast.parse(path.read_text(encoding="utf-8"))


def _import_names(module: ast.Module) -> set[str]:
    """Return fully qualified import roots used by a module."""
    names: set[str] = set()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_task_and_harness_api_adapters_do_not_import_persistence_models() -> None:
    """Routers must not know task/harness table models or infrastructure repositories."""
    for path in API_MODULES:
        imports = _import_names(_module(path))
        assert not any(
            name.startswith(prefix) for name in imports for prefix in FORBIDDEN_API_IMPORTS
        ), f"{path.name} imports a private persistence implementation"


def test_core_modules_do_not_depend_on_api_bootstrap_or_infrastructure() -> None:
    """Core configuration and shared primitives remain below application adapters."""
    core = ROOT / "src/zentronic/core"
    forbidden = ("zentronic.api", "zentronic.bootstrap", "zentronic.infrastructure")
    for path in core.rglob("*.py"):
        imports = _import_names(_module(path))
        assert not any(
            name == prefix or name.startswith(f"{prefix}.")
            for name in imports
            for prefix in forbidden
        ), f"{path.relative_to(ROOT)} violates core dependency direction"


def test_subsystems_do_not_depend_on_api_or_bootstrap() -> None:
    """Subsystem application services must not import HTTP or process-bootstrap layers."""
    subsystems = ROOT / "src/zentronic/subsystems"
    forbidden = ("zentronic.api", "zentronic.bootstrap")
    for path in subsystems.rglob("*.py"):
        imports = _import_names(_module(path))
        assert not any(
            name == prefix or name.startswith(f"{prefix}.")
            for name in imports
            for prefix in forbidden
        ), f"{path.relative_to(ROOT)} violates subsystem dependency direction"


def test_subsystem_services_do_not_commit_or_rollback_caller_transactions() -> None:
    """The application boundary owns transaction scope; services only mutate its session."""
    services = (ROOT / "src/zentronic/subsystems").rglob("*service*.py")
    for path in services:
        module = _module(path)
        violations = [
            node
            for node in ast.walk(module)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"commit", "rollback"}
        ]
        assert not violations, f"{path.relative_to(ROOT)} manages caller-owned transactions"
