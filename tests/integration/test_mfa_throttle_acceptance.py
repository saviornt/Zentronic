"""HTTP acceptance for MFA authentication throttling and window expiry."""

import base64
import os
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import Membership, Organization
from zentronic.infrastructure.database.models_security import AuthenticationThrottle
from zentronic.infrastructure.security.mfa import totp_code


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="MFA throttle acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_mfa_throttle_locks_and_resets_after_window_expiry(tmp_path) -> None:
    """Repeated invalid MFA challenges lock the identity and expire by policy window."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        auth_failure_limit=3,
        metrics_enabled=False,
    )
    app = create_app(settings)
    email = f"mfa-throttle-{uuid4()}@example.test"
    password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - deterministic test credential
    client_ip = f"198.51.100.{(uuid4().int % 254) + 1}"

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"mfa-throttle-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=email,
                password=password,
            )
            session.add(organization)
            await session.flush()
            session.add(
                Membership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role="admin",
                )
            )

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=(client_ip, 12345)),
            base_url="http://zentronic.test",
        ) as client:
            initial_login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            assert initial_login.status_code == 200
            assert initial_login.json()["mfa_setup_required"] is True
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
            logout = await client.post(
                "/api/v1/auth/logout",
                headers={"X-CSRF-Token": csrf},
            )
            assert logout.status_code == 204

            valid_code = totp_code(secret, timestamp=int(time.time()) + 30)
            invalid_code = "000000" if valid_code != "000000" else "000001"
            failures = []
            for _ in range(3):
                response = await client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": password, "totp_code": invalid_code},
                )
                failures.append(response.status_code)
            assert failures == [401, 401, 429]

            email_digest = container.throttle._digest(f"email:{email}")
            ip_digest = container.throttle._digest(f"ip:{client_ip}")
            async with container.session_factory() as session, session.begin():
                throttles = list(
                    (
                        await session.scalars(
                            select(AuthenticationThrottle).where(
                                AuthenticationThrottle.identifier_digest.in_(
                                    (email_digest, ip_digest)
                                )
                            )
                        )
                    ).all()
                )
                assert len(throttles) == 2
                assert all(record.failures == 3 for record in throttles)
                assert all(
                    record.locked_until is not None and record.locked_until > datetime.now(UTC)
                    for record in throttles
                )
                for record in throttles:
                    record.locked_until = datetime.now(UTC) - timedelta(seconds=1)
                    record.window_started_at = datetime.now(UTC) - timedelta(days=1)

            expired_window_retry = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password, "totp_code": invalid_code},
            )
            assert expired_window_retry.status_code == 401

            recovered_login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password, "totp_code": valid_code},
            )
            assert recovered_login.status_code == 200

            async with container.session_factory() as session:
                remaining = await session.scalar(
                    select(AuthenticationThrottle.identifier_digest).where(
                        AuthenticationThrottle.identifier_digest.in_(
                            (email_digest, ip_digest)
                        )
                    )
                )
                assert remaining is None
