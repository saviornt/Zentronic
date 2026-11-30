"""Application lifespan and dependency readiness acceptance tests."""

from contextlib import asynccontextmanager

import httpx
import pytest

from zentronic.bootstrap import lifespan as lifespan_module
from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings


class FakeConnection:
    """Minimal async connection used to exercise database readiness."""

    async def execute(self, statement: object) -> None:
        """Accept a readiness query without contacting a database."""

        return None


class FakeEngine:
    """Track database connectivity and deterministic disposal."""

    def __init__(self) -> None:
        """Initialize the fake engine in its healthy state."""

        self.fail_connect = False
        self.disposed = False

    @asynccontextmanager
    async def connect(self):
        """Yield the fake connection unless the test has disabled connectivity."""

        if self.fail_connect:
            raise RuntimeError("database unavailable")
        yield FakeConnection()

    async def dispose(self) -> None:
        """Record that shutdown disposed the fake engine."""

        self.disposed = True


@pytest.mark.asyncio
async def test_lifespan_readiness_tracks_database_and_disposes_resources(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """Readiness follows the mandatory database dependency and shutdown disposes it."""
    engine = FakeEngine()
    telemetry_shutdowns: list[bool] = []
    monkeypatch.setattr(lifespan_module, "create_database_engine", lambda settings: engine)
    monkeypatch.setattr(
        lifespan_module,
        "configure_tracing",
        lambda settings: lambda: telemetry_shutdowns.append(True),
    )
    app = create_app(
        Settings(
            environment="test",
            storage_root=str(tmp_path),
            metrics_enabled=False,
        )
    )

    async with app.router.lifespan_context(app):
        container = app.state.container
        assert container.ready is True
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            ready = await client.get("/api/v1/health/ready")
            assert ready.status_code == 200
            assert ready.json()["checks"]["database"] == "available"

            engine.fail_connect = True
            unavailable = await client.get("/api/v1/health/ready")
            assert unavailable.status_code == 503
            assert unavailable.json()["checks"]["database"] == "unavailable"
            engine.fail_connect = False

    assert container.ready is False
    assert engine.disposed is True
    assert telemetry_shutdowns == [True]


@pytest.mark.asyncio
async def test_lifespan_disposes_engine_when_database_startup_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """A mandatory database failure aborts startup and still disposes the engine."""
    engine = FakeEngine()
    engine.fail_connect = True
    tracing_calls: list[bool] = []
    monkeypatch.setattr(lifespan_module, "create_database_engine", lambda settings: engine)
    monkeypatch.setattr(
        lifespan_module,
        "configure_tracing",
        lambda settings: tracing_calls.append(True),
    )
    app = create_app(
        Settings(
            environment="test",
            storage_root=str(tmp_path),
            metrics_enabled=False,
        )
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        async with app.router.lifespan_context(app):
            pytest.fail("Application must not start without its database")

    assert engine.disposed is True
    assert tracing_calls == []


@pytest.mark.asyncio
async def test_lifespan_cleans_up_after_subsystem_initialization_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """A registry startup failure stops the registry and closes telemetry/database."""
    engine = FakeEngine()
    telemetry_shutdowns: list[bool] = []
    registry_stops: list[bool] = []

    class FailingRegistry:
        def __init__(self, modules=()) -> None:
            self.modules = tuple(modules)

        async def initialize_and_start(self, container: object) -> None:
            raise RuntimeError("subsystem startup failed")

        async def stop(self) -> None:
            registry_stops.append(True)

        async def health(self) -> dict[str, object]:
            return {}

    monkeypatch.setattr(lifespan_module, "create_database_engine", lambda settings: engine)
    monkeypatch.setattr(lifespan_module, "SubsystemRegistry", FailingRegistry)
    monkeypatch.setattr(
        lifespan_module,
        "configure_tracing",
        lambda settings: lambda: telemetry_shutdowns.append(True),
    )
    app = create_app(
        Settings(
            environment="test",
            storage_root=str(tmp_path),
            metrics_enabled=False,
        )
    )

    with pytest.raises(RuntimeError, match="subsystem startup failed"):
        async with app.router.lifespan_context(app):
            pytest.fail("Application must not start after subsystem failure")

    assert engine.disposed is True
    assert registry_stops == [True]
    assert telemetry_shutdowns == [True]


@pytest.mark.asyncio
async def test_lifespan_disposes_resources_when_subsystem_shutdown_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """A registry shutdown error cannot prevent telemetry or database cleanup."""
    engine = FakeEngine()
    telemetry_shutdowns: list[bool] = []
    registry_stops: list[bool] = []

    class FailingStopRegistry:
        def __init__(self, modules=()) -> None:
            self.modules = tuple(modules)

        async def initialize_and_start(self, container: object) -> None:
            return None

        async def stop(self) -> None:
            registry_stops.append(True)
            raise RuntimeError("subsystem shutdown failed")

        async def health(self) -> dict[str, object]:
            return {}

    monkeypatch.setattr(lifespan_module, "create_database_engine", lambda settings: engine)
    monkeypatch.setattr(lifespan_module, "SubsystemRegistry", FailingStopRegistry)
    monkeypatch.setattr(
        lifespan_module,
        "configure_tracing",
        lambda settings: lambda: telemetry_shutdowns.append(True),
    )
    app = create_app(
        Settings(
            environment="test",
            storage_root=str(tmp_path),
            metrics_enabled=False,
        )
    )

    with pytest.raises(RuntimeError, match="subsystem shutdown failed"):
        async with app.router.lifespan_context(app):
            assert app.state.container.ready is True

    assert app.state.container.ready is False
    assert registry_stops == [True]
    assert telemetry_shutdowns == [True]
    assert engine.disposed is True
