"""HTTP acceptance coverage for expired opaque authentication sessions."""

import hashlib
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import AuthSession


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Session expiry acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_expired_session_cookie_is_rejected_and_new_login_succeeds(tmp_path) -> None:
    """An expired server-side session is rejected even while its cookie is still present."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            user = await container.identity.create_user(
                session,
                email=f"session-expiry-{uuid4()}@example.test",
                password="Session-Expiry-Password-2026!",
            )

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Session-Expiry-Password-2026!",
                },
            )
            assert login.status_code == 200
            session_token = client.cookies.get(settings.session_cookie_name)
            assert session_token is not None
            digest = hashlib.sha256(session_token.encode("utf-8")).hexdigest()

            async with container.session_factory() as session, session.begin():
                record = await session.scalar(
                    select(AuthSession).where(AuthSession.token_digest == digest)
                )
                assert record is not None
                record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
                record.idle_expires_at = datetime.now(UTC) - timedelta(seconds=1)

            rejected = await client.get("/api/v1/auth/me")
            assert rejected.status_code == 401

            new_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Session-Expiry-Password-2026!",
                },
            )
            assert new_login.status_code == 200
