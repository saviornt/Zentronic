"""HTTP acceptance coverage for safe TOTP disablement and session revocation."""

import base64
import os
import time
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.security.mfa import totp_code


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="MFA disable acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_member_can_disable_totp_only_with_fresh_credentials(tmp_path) -> None:
    """A member must re-authenticate, then all existing sessions are revoked."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            user = await container.identity.create_user(
                session,
                email=f"mfa-disable-{uuid4()}@example.test",
                password="MFA-Disable-Password-2026!",
            )

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "MFA-Disable-Password-2026!",
                },
            )
            assert login.status_code == 200
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            enrollment = await client.post(
                "/api/v1/auth/mfa/totp/enroll",
                headers={"X-CSRF-Token": csrf},
            )
            assert enrollment.status_code == 200
            secret = enrollment.json()["secret"]
            confirmation = await client.post(
                "/api/v1/auth/mfa/totp/confirm",
                json={"code": totp_code(secret)},
                headers={"X-CSRF-Token": csrf},
            )
            assert confirmation.status_code == 200
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None

            next_step_timestamp = ((int(time.time()) // 30) + 1) * 30
            disable_code = totp_code(secret, timestamp=next_step_timestamp)
            disabled = await client.post(
                "/api/v1/auth/mfa/totp/disable",
                json={
                    "password": "MFA-Disable-Password-2026!",
                    "code": disable_code,
                },
                headers={"X-CSRF-Token": csrf},
            )
            assert disabled.status_code == 200, disabled.text
            assert disabled.json() == {"enabled": False}

            revoked_session = await client.get("/api/v1/auth/me")
            assert revoked_session.status_code == 401

            password_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "MFA-Disable-Password-2026!",
                },
            )
            assert password_login.status_code == 200
