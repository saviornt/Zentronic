"""PostgreSQL acceptance tests for application lifecycle and persistence across restart."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import User


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Application lifecycle acceptance tests require PostgreSQL",
)


def _settings(storage_root: str) -> Settings:
    return Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=storage_root,
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )


@pytest.mark.asyncio
async def test_application_startup_shutdown_and_database_persistence(tmp_path, monkeypatch) -> None:
    """A clean application lifecycle persists identity records across process restarts."""
    email = f"lifecycle-{uuid4()}@example.test"
    settings = _settings(str(tmp_path))

    first_app = create_app(settings)
    async with first_app.router.lifespan_context(first_app):
        first_container = first_app.state.container
        assert first_container.ready is True
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=first_app),
            base_url="http://zentronic.test",
        ) as client:
            live = await client.get("/api/v1/health/live")
            ready = await client.get("/api/v1/health/ready")
            assert live.status_code == 200
            assert live.json() == {"status": "alive"}
            assert ready.status_code == 200
            assert ready.json()["checks"]["database"] == "available"
            assert ready.json()["checks"]["subsystems"] == "healthy"
            assert ready.json()["subsystems"]["artifact_storage"]["healthy"] is True

            async def unhealthy_subsystems():
                return {"identity": {"state": "degraded", "healthy": False}}

            monkeypatch.setattr(first_container.registry, "health", unhealthy_subsystems)
            unhealthy = await client.get("/api/v1/health/ready")
            assert unhealthy.status_code == 503
            assert unhealthy.json()["status"] == "not_ready"
            assert unhealthy.json()["checks"]["subsystems"] == "unhealthy"

            async def failed_subsystem_health():
                raise RuntimeError("sensitive internal diagnostic")

            monkeypatch.setattr(first_container.registry, "health", failed_subsystem_health)
            failed_health = await client.get("/api/v1/health/ready")
            assert failed_health.status_code == 503
            assert "sensitive internal diagnostic" not in failed_health.text
        async with first_container.session_factory() as session, session.begin():
            await first_container.identity.create_user(
                session,
                email=email,
                password="Lifecycle-Password-2026!",
            )
    assert first_container.ready is False

    second_app = create_app(settings)
    async with second_app.router.lifespan_context(second_app):
        second_container = second_app.state.container
        assert second_container.ready is True
        async with second_container.session_factory() as session:
            persisted = await session.scalar(select(User).where(User.email == email))
            assert persisted is not None
            assert persisted.email == email
    assert second_container.ready is False


@pytest.mark.asyncio
async def test_database_startup_failure_disposes_engine(monkeypatch, tmp_path) -> None:
    """A mandatory database connection failure aborts startup and releases the engine."""

    class FailingEngine:
        def __init__(self) -> None:
            self.disposed = False

        @asynccontextmanager
        async def connect(self) -> AsyncIterator[object]:
            raise RuntimeError("database unavailable")
            yield object()

        async def dispose(self) -> None:
            self.disposed = True

    engine = FailingEngine()
    monkeypatch.setattr(
        "zentronic.bootstrap.lifespan.create_database_engine",
        lambda settings: engine,
    )
    app = create_app(_settings(str(tmp_path)))

    with pytest.raises(RuntimeError, match="database unavailable"):
        async with app.router.lifespan_context(app):
            pytest.fail("Application must not enter lifespan when PostgreSQL is unavailable")

    assert engine.disposed is True
