"""PostgreSQL HTTP acceptance coverage for shared authentication throttling."""

import os
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Authentication throttle acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_repeated_login_failures_lock_email_and_ip_identifiers(tmp_path) -> None:
    """Repeated invalid credentials return 401 then 429 and block a correct password."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        auth_failure_limit=3,
        auth_throttle_window_seconds=60,
        auth_throttle_lock_seconds=60,
        metrics_enabled=False,
    )
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            user = await container.identity.create_user(
                session,
                email=f"throttle-{uuid4()}@example.test",
                password="Correct-Password-2026!",
            )

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("192.0.2.77", 12345)),
            base_url="http://zentronic.test",
        ) as client:
            statuses = []
            for _ in range(3):
                response = await client.post(
                    "/api/v1/auth/login",
                    json={"email": user.email, "password": "incorrect-password"},
                )
                statuses.append(response.status_code)

            assert statuses == [401, 401, 429]
            locked_valid_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Password-2026!",
                },
            )
            assert locked_valid_login.status_code == 429
