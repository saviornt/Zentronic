"""End-to-end PostgreSQL acceptance tests for local authentication and MFA."""

import base64
import os
import time
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import AuditEvent, Membership, Organization
from zentronic.infrastructure.security.mfa import totp_code


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Authentication acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_admin_login_requires_mfa_and_recovery_codes_are_single_use(tmp_path) -> None:
    """Exercise login, privileged MFA enrollment, CSRF, logout, and recovery end to end."""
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
            organization = Organization(name=f"auth-acceptance-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=f"admin-{uuid4()}@example.test",
                password="Correct-Horse-Battery-Staple-2026!",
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

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://zentronic.test"
        ) as client:
            invalid = await client.post(
                "/api/v1/auth/login",
                json={"email": user.email, "password": "incorrect-password"},
            )
            assert invalid.status_code == 401
            assert invalid.json()["error"]["message"] == "Invalid credentials"
            invalid_request_id = invalid.headers.get("x-request-id")
            assert invalid_request_id is not None

            login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Horse-Battery-Staple-2026!",
                },
            )
            assert login.status_code == 200
            assert login.json()["mfa_setup_required"] is True
            session_cookie = settings.session_cookie_name
            cookie_headers = login.headers.get_list("set-cookie")
            session_header = next(
                value for value in cookie_headers if value.startswith(session_cookie)
            )
            csrf_header = next(
                value for value in cookie_headers if value.startswith("zentronic_csrf=")
            )
            assert "httponly" in session_header.casefold()
            assert "httponly" not in csrf_header.casefold()

            blocked = await client.get("/api/v1/auth/me")
            assert blocked.status_code == 403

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
            recovery_codes = confirmation.json()["recovery_codes"]
            assert len(recovery_codes) == 10
            admin_disable = await client.post(
                "/api/v1/auth/mfa/totp/disable",
                json={
                    "password": "Correct-Horse-Battery-Staple-2026!",
                    "code": totp_code(secret),
                },
                headers={"X-CSRF-Token": csrf},
            )
            assert admin_disable.status_code == 403
            async with container.session_factory() as session:
                denial_event = await session.scalar(
                    select(AuditEvent).where(
                        AuditEvent.action == "identity.mfa.disabled",
                        AuditEvent.outcome == "denied",
                        AuditEvent.principal_id == user.id,
                        AuditEvent.request_id == admin_disable.headers["X-Request-ID"],
                    )
                )
                assert denial_event is not None

            identity = await client.get("/api/v1/auth/me")
            assert identity.status_code == 200
            assert identity.json()["email"] == user.email

            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})

            missing_factor = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Horse-Battery-Staple-2026!",
                },
            )
            assert missing_factor.status_code == 401

            next_step_timestamp = ((int(time.time()) // 30) + 1) * 30
            challenge_code = totp_code(secret, timestamp=next_step_timestamp)
            challenged_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Horse-Battery-Staple-2026!",
                    "totp_code": challenge_code,
                },
            )
            assert challenged_login.status_code == 200
            rejected_logout = await client.post("/api/v1/auth/logout")
            assert rejected_logout.status_code == 403
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})

            replayed_factor = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Horse-Battery-Staple-2026!",
                    "totp_code": challenge_code,
                },
            )
            assert replayed_factor.status_code == 401

            recovery_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Horse-Battery-Staple-2026!",
                    "recovery_code": recovery_codes[0],
                },
            )
            assert recovery_login.status_code == 200

            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})

            reused_recovery_code = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Correct-Horse-Battery-Staple-2026!",
                    "recovery_code": recovery_codes[0],
                },
            )
            assert reused_recovery_code.status_code == 401

        async with container.session_factory() as session:
            events = list(
                (
                    await session.scalars(
                        select(AuditEvent).where(AuditEvent.principal_id == user.id)
                    )
                ).all()
            )
            assert any(
                event.action == "identity.login" and event.outcome == "success" for event in events
            )
            failed_login_event = await session.scalar(
                select(AuditEvent).where(AuditEvent.request_id == invalid_request_id)
            )
            assert failed_login_event is not None
            assert failed_login_event.action == "identity.login"
            assert failed_login_event.outcome == "failure"
            assert failed_login_event.principal_id is None
            assert any(
                event.action == "identity.mfa_challenge" and event.outcome == "failure"
                for event in events
            )
            sensitive_values = (
                "Correct-Horse-Battery-Staple-2026!",
                secret,
                recovery_codes[0],
            )
            for event in [*events, failed_login_event]:
                detail = event.detail or ""
                assert all(value not in detail for value in sensitive_values)
