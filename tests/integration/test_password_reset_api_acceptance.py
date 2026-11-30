"""HTTP acceptance for encrypted password-reset delivery and one-time consumption."""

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
from zentronic.infrastructure.database.models_identity import AuthSession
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
        """Capture the message without contacting an SMTP server."""

        self.messages.append({"recipient": recipient, "subject": subject, "body": body})


@pytest.mark.asyncio
async def test_password_reset_http_delivery_consumption_and_session_revocation(tmp_path) -> None:
    """The HTTP flow delivers an encrypted outbox token and consumes it exactly once."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        auth_failure_limit=8,
        metrics_enabled=False,
    )
    app = create_app(settings)
    email = f"password-reset-{uuid4()}@example.test"
    old_password = "Old-Correct-Horse-Battery-2026!"  # noqa: S105 - deterministic test credential
    new_password = "New-Correct-Horse-Battery-2026!"  # noqa: S105 - deterministic test credential

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            await container.identity.create_user(
                session,
                email=email,
                password=old_password,
            )

        client_ip = f"198.51.100.{(uuid4().int % 254) + 1}"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=(client_ip, 12345)),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": old_password},
            )
            assert login.status_code == 200

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://zentronic.test",
            ) as expired_client:
                expired_login = await expired_client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": old_password},
                )
                assert expired_login.status_code == 200
                expired_token = expired_client.cookies.get(settings.session_cookie_name)
                assert expired_token is not None
                token_digest = hashlib.sha256(expired_token.encode("utf-8")).hexdigest()
                async with container.session_factory() as session, session.begin():
                    expired_session = await session.scalar(
                        select(AuthSession).where(AuthSession.token_digest == token_digest)
                    )
                    assert expired_session is not None
                    expired_session.idle_expires_at = datetime.now(UTC) - timedelta(seconds=1)
                    await session.flush()
                expired_response = await expired_client.get("/api/v1/auth/me")
                assert expired_response.status_code == 401

            requested = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": email},
            )
            assert requested.status_code == 202
            assert requested.json() == {
                "message": "If the account exists, recovery instructions will be sent."
            }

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
            encoded = event.payload["encrypted_token"]
            assert isinstance(encoded, str)
            sender = CaptureEmailSender()
            assert container.secrets is not None
            transport = SMTPOutboxTransport(sender, container.secrets)
            await transport.publish(
                event_id=event.id,
                event_type=event.event_type,
                payload=dict(event.payload),
            )
            assert len(sender.messages) == 1
            message = sender.messages[0]
            assert message["recipient"] == email
            assert message["subject"] == "Zentronic account password reset"
            raw_token = message["body"].split("One-time token: ", 1)[1].splitlines()[0]
            assert raw_token
            assert raw_token not in str(event.payload)
            assert (
                f"POST {settings.public_base_url}/api/v1/auth/password-reset/complete"
                in message["body"]
            )

            completed = await client.post(
                "/api/v1/auth/password-reset/complete",
                json={"token": raw_token, "new_password": new_password},
            )
            assert completed.status_code == 200
            assert completed.json() == {"password_reset": True}

            old_session = await client.get("/api/v1/auth/me")
            assert old_session.status_code == 401

            replay = await client.post(
                "/api/v1/auth/password-reset/complete",
                json={"token": raw_token, "new_password": "Another-Valid-Password-2026!"},
            )
            assert replay.status_code == 400

            old_login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": old_password},
            )
            assert old_login.status_code == 401

            new_login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": new_password},
            )
            assert new_login.status_code == 200

            unknown = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": f"missing-{uuid4()}@example.test"},
            )
            assert unknown.status_code == requested.status_code
            assert unknown.json() == requested.json()
