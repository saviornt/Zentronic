"""Subsystem dependency graph and lifecycle tests."""

import pytest

from zentronic.bootstrap.registry import SubsystemRegistry


class Module:
    """Small fake subsystem for lifecycle tests."""

    def __init__(self, name: str, dependencies: tuple[str, ...] = ()) -> None:
        """Store the dependency declaration and start an empty lifecycle log."""

        self.name = name
        self.dependencies = dependencies
        self.events: list[str] = []

    async def initialize(self, container: object) -> None:
        """Record initialization in the lifecycle log."""

        self.events.append("initialize")

    async def start(self) -> None:
        """Record startup in the lifecycle log."""

        self.events.append("start")

    async def stop(self) -> None:
        """Record shutdown in the lifecycle log."""

        self.events.append("stop")

    async def health_check(self) -> dict[str, object]:
        """Report a healthy subsystem for the registry assertions."""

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


@pytest.mark.asyncio
async def test_registry_rolls_back_initialized_modules_after_start_failure() -> None:
    """A partial startup failure stops every acquired module in reverse order."""

    class FailingModule(Module):
        async def start(self) -> None:
            self.events.append("start")
            raise RuntimeError("startup failed")

    dependency = Module("dependency")
    failing = FailingModule("failing", ("dependency",))
    registry = SubsystemRegistry([dependency, failing])

    with pytest.raises(RuntimeError, match="startup failed"):
        await registry.initialize_and_start(object())

    assert dependency.events == ["initialize", "start", "stop"]
    assert failing.events == ["initialize", "start", "stop"]


@pytest.mark.asyncio
async def test_registry_stops_all_modules_when_one_shutdown_fails() -> None:
    """A failing subsystem cannot prevent dependent cleanup or leave stale states."""

    class FailingStopModule(Module):
        async def stop(self) -> None:
            self.events.append("stop")
            raise RuntimeError("shutdown failed")

    dependency = Module("dependency")
    failing = FailingStopModule("failing", ("dependency",))
    registry = SubsystemRegistry([dependency, failing])
    await registry.initialize_and_start(object())

    with pytest.raises(ExceptionGroup, match="shutdowns failed"):
        await registry.stop()

    assert failing.events == ["initialize", "start", "stop"]
    assert dependency.events == ["initialize", "start", "stop"]
    health = await registry.health()
    assert health == {
        "dependency": {"state": "registered", "healthy": False},
        "failing": {"state": "registered", "healthy": False},
    }


@pytest.mark.asyncio
async def test_registry_preserves_startup_and_shutdown_errors() -> None:
    """Rollback failures are reported without hiding the original startup error."""

    class FailingStartAndStopModule(Module):
        async def start(self) -> None:
            self.events.append("start")
            raise RuntimeError("startup failed")

        async def stop(self) -> None:
            self.events.append("stop")
            raise RuntimeError("shutdown failed")

    dependency = Module("dependency")
    failing = FailingStartAndStopModule("failing", ("dependency",))
    registry = SubsystemRegistry([dependency, failing])

    with pytest.raises(BaseExceptionGroup) as captured:
        await registry.initialize_and_start(object())

    startup_error, shutdown_group = captured.value.exceptions
    assert isinstance(startup_error, RuntimeError)
    assert "startup failed" in str(startup_error)
    assert isinstance(shutdown_group, BaseExceptionGroup)
    assert "shutdown failed" in str(shutdown_group.exceptions[0])
    assert dependency.events == ["initialize", "start", "stop"]
    assert failing.events == ["initialize", "start", "stop"]


@pytest.mark.asyncio
async def test_registry_health_reports_started_subsystem_health() -> None:
    """Readiness receives health details from every started registered subsystem."""
    module = Module("identity")
    registry = SubsystemRegistry([module])
    await registry.initialize_and_start(object())

    assert await registry.health() == {"identity": {"healthy": True}}

    await registry.stop()


@pytest.mark.asyncio
async def test_registry_continues_health_checks_after_one_subsystem_raises(caplog) -> None:
    """One failed probe is isolated and later subsystem checks still run."""

    class FailingHealthModule(Module):
        async def health_check(self) -> dict[str, object]:
            raise RuntimeError("sensitive diagnostic")

    healthy = Module("healthy")
    failing = FailingHealthModule("failing")
    registry = SubsystemRegistry([healthy, failing])
    await registry.initialize_and_start(object())

    result = await registry.health()

    assert result == {
        "failing": {"healthy": False, "state": "health_check_failed"},
        "healthy": {"healthy": True},
    }
    assert "sensitive diagnostic" not in caplog.text
    assert "Subsystem health check failed" in caplog.text


@pytest.mark.asyncio
async def test_registry_logs_shutdown_failure_without_exception_message(caplog) -> None:
    """Shutdown diagnostics identify the subsystem but redact exception details."""

    class FailingStopModule(Module):
        async def stop(self) -> None:
            raise RuntimeError("sensitive shutdown diagnostic")

    module = FailingStopModule("storage")
    registry = SubsystemRegistry([module])
    await registry.initialize_and_start(object())

    with pytest.raises(ExceptionGroup):
        await registry.stop()

    shutdown_records = [
        record for record in caplog.records if record.message == "Subsystem shutdown failed"
    ]
    assert len(shutdown_records) == 1
    assert shutdown_records[0].subsystem == "storage"
    assert shutdown_records[0].error_type == "RuntimeError"
    assert "sensitive shutdown diagnostic" not in caplog.text


@pytest.mark.asyncio
async def test_registry_rolls_back_module_when_initialize_fails() -> None:
    """A module that fails after acquiring resources still receives stop()."""

    class FailingInitializeModule(Module):
        async def initialize(self, container: object) -> None:
            self.events.append("initialize")
            self.events.append("resource_acquired")
            raise RuntimeError("initialization failed")

    dependency = Module("dependency")
    failing = FailingInitializeModule("failing", ("dependency",))
    registry = SubsystemRegistry([dependency, failing])

    with pytest.raises(RuntimeError, match="initialization failed"):
        await registry.initialize_and_start(object())

    assert dependency.events == ["initialize", "stop"]
    assert failing.events == ["initialize", "resource_acquired", "stop"]
    assert await registry.health() == {
        "dependency": {"state": "registered", "healthy": False},
        "failing": {"state": "registered", "healthy": False},
    }


def test_registry_rejects_duplicate_subsystem_names() -> None:
    """A duplicate registration cannot replace an existing module."""
    first = Module("identity")
    registry = SubsystemRegistry([first])

    with pytest.raises(ValueError, match="duplicate subsystem name"):
        registry.register(Module("identity"))

    assert registry.resolve_order() == ("identity",)
