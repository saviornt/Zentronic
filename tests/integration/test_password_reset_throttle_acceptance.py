"""HTTP acceptance for password-reset expiry and abuse-throttle boundaries."""

import base64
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
from zentronic.infrastructure.database.models import OutboxEvent
from zentronic.infrastructure.database.models_identity import AuditEvent
from zentronic.infrastructure.database.models_security import (
    AuthenticationThrottle,
    PasswordResetToken,
)
from zentronic.infrastructure.email.outbox import PASSWORD_RESET_EVENT, SMTPOutboxTransport


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Password recovery acceptance tests require PostgreSQL",
)


class CaptureEmailSender:
    """Capture the rendered recovery email without contacting an SMTP server."""

    def __init__(self) -> None:
        """Start with an empty captured-email list."""

        self.messages: list[dict[str, str]] = []

    async def send(self, *, recipient: str, subject: str, body: str) -> None:
        """Capture the message for the reset throttling assertions."""

        self.messages.append({"recipient": recipient, "subject": subject, "body": body})


@pytest.mark.asyncio
async def test_password_reset_expiry_and_request_throttle_boundary(tmp_path) -> None:
    """Expired credentials fail and the request endpoint enforces its shared limit."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        # Isolate persisted throttle identifiers from other test applications.
        auth_throttle_key=SecretStr(f"test-throttle-{uuid4().hex}"),
        auth_failure_limit=3,
        metrics_enabled=False,
    )
    app = create_app(settings)
    email = f"password-reset-throttle-{uuid4()}@example.test"
    old_password = "Old-Correct-Horse-Battery-2026!"  # noqa: S105 - deterministic test credential
    new_password = "New-Correct-Horse-Battery-2026!"  # noqa: S105 - deterministic test credential
    client_ip = "198.51.100.42"

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            user = await container.identity.create_user(
                session,
                email=email,
                password=old_password,
            )
            user_id = user.id

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=(client_ip, 12345)),
            base_url="http://zentronic.test",
        ) as client:
            first = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": email},
            )
            assert first.status_code == 202

            async with container.session_factory() as session:
                events = list(
                    (
                        await session.scalars(
                            select(OutboxEvent).where(
                                OutboxEvent.event_type == PASSWORD_RESET_EVENT
                            )
                        )
                    ).all()
                )
                event = next(
                    candidate
                    for candidate in reversed(events)
                    if candidate.payload.get("recipient") == email
                )
            sender = CaptureEmailSender()
            assert container.secrets is not None
            await SMTPOutboxTransport(sender, container.secrets).publish(
                event_id=event.id,
                event_type=event.event_type,
                payload=dict(event.payload),
            )
            raw_token = sender.messages[0]["body"].split("One-time token: ", 1)[1].splitlines()[0]

            async with container.session_factory() as session, session.begin():
                reset_token = await session.scalar(
                    select(PasswordResetToken).where(
                        PasswordResetToken.user_id == user_id,
                        PasswordResetToken.used_at.is_(None),
                    )
                )
                assert reset_token is not None
                reset_token.expires_at = datetime.now(UTC) - timedelta(seconds=1)

            expired = await client.post(
                "/api/v1/auth/password-reset/complete",
                json={"token": raw_token, "new_password": new_password},
            )
            assert expired.status_code == 400

            second = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": email},
            )
            third = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": email},
            )
            fourth = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": email},
            )
            assert [second.status_code, third.status_code, fourth.status_code] == [202, 202, 202]

            async with container.session_factory() as session:
                events = list(
                    (
                        await session.scalars(
                            select(OutboxEvent).where(
                                OutboxEvent.event_type == PASSWORD_RESET_EVENT
                            )
                        )
                    ).all()
                )
            deliveries = [
                candidate for candidate in events if candidate.payload.get("recipient") == email
            ]
            assert len(deliveries) == 3
            async with container.session_factory() as session:
                audit_events = list(
                    (
                        await session.scalars(
                            select(AuditEvent)
                            .where(
                                AuditEvent.action == "identity.password_reset.requested",
                                AuditEvent.request_id.in_(
                                    [
                                        first.headers["X-Request-ID"],
                                        second.headers["X-Request-ID"],
                                        third.headers["X-Request-ID"],
                                        fourth.headers["X-Request-ID"],
                                    ]
                                ),
                            )
                            .order_by(AuditEvent.created_at)
                        )
                    ).all()
                )
                completion_event = await session.scalar(
                    select(AuditEvent).where(
                        AuditEvent.action == "identity.password_reset.completed",
                        AuditEvent.request_id == expired.headers["X-Request-ID"],
                    )
                )
            assert [event.outcome for event in audit_events] == [
                "success",
                "success",
                "success",
                "denied",
            ]
            assert completion_event is not None
            assert completion_event.outcome == "failure"


@pytest.mark.asyncio
async def test_password_reset_completion_throttle_and_window_expiry(tmp_path) -> None:
    """Invalid reset tokens lock by token and IP, then recover after the throttle window."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr(f"test-throttle-{uuid4().hex}"),
        auth_failure_limit=3,
        metrics_enabled=False,
    )
    app = create_app(settings)
    client_ip = f"198.51.100.{(uuid4().int % 254) + 1}"
    invalid_token = "x" * 64
    token_identifier = (
        "password-reset-token:" + hashlib.sha256(invalid_token.encode("utf-8")).hexdigest()
    )
    ip_identifier = f"password-reset-complete-ip:{client_ip}"

    async with app.router.lifespan_context(app):
        container = app.state.container
        audit_started_at = datetime.now(UTC)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=(client_ip, 12345)),
            base_url="http://zentronic.test",
        ) as client:
            failures = []
            for _ in range(3):
                response = await client.post(
                    "/api/v1/auth/password-reset/complete",
                    json={
                        "token": invalid_token,
                        "new_password": "New-Correct-Horse-Battery-2026!",
                    },
                )
                failures.append(response.status_code)
            locked = await client.post(
                "/api/v1/auth/password-reset/complete",
                json={"token": invalid_token, "new_password": "New-Correct-Horse-Battery-2026!"},
            )
            assert failures == [400, 400, 400]
            assert locked.status_code == 429

            token_digest = container.throttle._digest(token_identifier)
            ip_digest = container.throttle._digest(ip_identifier)
            async with container.session_factory() as session, session.begin():
                throttles = list(
                    (
                        await session.scalars(
                            select(AuthenticationThrottle).where(
                                AuthenticationThrottle.identifier_digest.in_(
                                    (token_digest, ip_digest)
                                )
                            )
                        )
                    ).all()
                )
                assert len(throttles) == 2
                assert all(record.failures == 3 for record in throttles)
                for record in throttles:
                    record.locked_until = datetime.now(UTC) - timedelta(seconds=1)
                    record.window_started_at = datetime.now(UTC) - timedelta(days=1)

            after_window = await client.post(
                "/api/v1/auth/password-reset/complete",
                json={"token": invalid_token, "new_password": "New-Correct-Horse-Battery-2026!"},
            )
            assert after_window.status_code == 400

            async with container.session_factory() as session:
                throttles = list(
                    (
                        await session.scalars(
                            select(AuthenticationThrottle).where(
                                AuthenticationThrottle.identifier_digest.in_(
                                    (token_digest, ip_digest)
                                )
                            )
                        )
                    ).all()
                )
                assert len(throttles) == 2
                assert all(record.failures == 1 for record in throttles)
                outcomes = list(
                    (
                        await session.scalars(
                            select(AuditEvent.outcome)
                            .where(
                                AuditEvent.action == "identity.password_reset.completed",
                                AuditEvent.created_at >= audit_started_at,
                            )
                            .order_by(AuditEvent.created_at)
                        )
                    ).all()
                )
                assert outcomes.count("failure") == 4
                assert outcomes.count("denied") == 1
                assert len(outcomes) == 5
