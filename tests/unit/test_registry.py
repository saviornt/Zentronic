"""Subsystem dependency graph and lifecycle tests."""

import pytest

from zentronic.bootstrap.registry import SubsystemRegistry


class Module:
    """Small fake subsystem for lifecycle tests."""

    def __init__(self, name: str, dependencies: tuple[str, ...] = ()) -> None:
        self.name = name
        self.dependencies = dependencies
        self.events: list[str] = []

    async def initialize(self, container: object) -> None:
        self.events.append("initialize")

    async def start(self) -> None:
        self.events.append("start")

    async def stop(self) -> None:
        self.events.append("stop")

    async def health_check(self) -> dict[str, object]:
        return {"healthy": True}


def test_registry_orders_dependencies() -> None:
    """Dependencies are initialized before dependents."""

    registry = SubsystemRegistry([Module("api", ("identity",)), Module("identity")])
    assert registry.resolve_order() == ("identity", "api")


def test_registry_rejects_cycles_and_missing_dependencies() -> None:
    """Invalid graphs fail before subsystem startup."""

    with pytest.raises(ValueError, match="cycle"):
        SubsystemRegistry([Module("a", ("b",)), Module("b", ("a",))]).resolve_order()
    with pytest.raises(ValueError, match="Unknown"):
        SubsystemRegistry([Module("a", ("missing",))]).resolve_order()
