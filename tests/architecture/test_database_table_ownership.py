"""Database table ownership and cross-subsystem ORM import checks."""

import ast
import importlib
from pathlib import Path

from zentronic.infrastructure.database.base import Base
from zentronic.infrastructure.database.ownership import TABLE_OWNERSHIP

ROOT = Path(__file__).resolve().parents[2]
MODEL_MODULES = (
    "zentronic.infrastructure.database.models",
    "zentronic.infrastructure.database.models_identity",
    "zentronic.infrastructure.database.models_security",
    "zentronic.infrastructure.database.models_workflows",
)
ALLOWED_OWNERS = {
    "identity",
    "authorization",
    "audit",
    "secrets",
    "storage",
    "tasks",
    "harnesses",
    "eventing",
    "workflows",
}


def _model_class_owners() -> dict[str, str]:
    """Derive class ownership from each model's declared table and canonical map."""
    owners: dict[str, str] = {}
    for module_name in MODEL_MODULES:
        module_path = (ROOT / "src" / Path(*module_name.split("."))).with_suffix(".py")
        tree = ast.parse(module_path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            table_name = next(
                (
                    assignment.value.value
                    for assignment in node.body
                    if isinstance(assignment, ast.Assign)
                    and any(
                        isinstance(target, ast.Name) and target.id == "__tablename__"
                        for target in assignment.targets
                    )
                    and isinstance(assignment.value, ast.Constant)
                    and isinstance(assignment.value.value, str)
                ),
                None,
            )
            if table_name is not None:
                assert table_name in TABLE_OWNERSHIP, (
                    f"Table {table_name} has no declared subsystem owner"
                )
                owners[node.name] = TABLE_OWNERSHIP[table_name]
    return owners


def test_ownership_map_covers_every_registered_sqlalchemy_table() -> None:
    """Every model table has exactly one canonical subsystem owner."""
    for module_name in MODEL_MODULES:
        importlib.import_module(module_name)
    registered = set(Base.metadata.tables)
    assert registered == set(TABLE_OWNERSHIP)
    assert set(TABLE_OWNERSHIP.values()) <= ALLOWED_OWNERS
    assert all(owner for owner in TABLE_OWNERSHIP.values())


def test_subsystem_services_import_only_models_they_own() -> None:
    """Cross-subsystem persistence access must go through explicit service contracts."""
    model_owners = _model_class_owners()
    subsystems = ROOT / "src/zentronic/subsystems"
    for path in subsystems.rglob("*.py"):
        owner = path.relative_to(subsystems).parts[0]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.module not in MODEL_MODULES:
                continue
            for alias in node.names:
                model_owner = model_owners.get(alias.name)
                if model_owner is not None:
                    assert model_owner == owner, (
                        f"{path.relative_to(ROOT)} imports {alias.name}, owned by "
                        f"{model_owner}; use that subsystem's service contract"
                    )
