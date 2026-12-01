"""HTTP acceptance coverage for encrypted password recovery and session revocation."""

import base64
import hashlib
import os
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models import OutboxEvent
from zentronic.infrastructure.database.models_security import PasswordResetToken


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Password recovery acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_password_reset_delivery_is_encrypted_one_time_and_revokes_sessions(tmp_path) -> None:
    """Exercise generic request responses, encrypted outbox delivery, and one-time reset."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        # Isolate persisted throttle identifiers from other test applications.
        auth_throttle_key=SecretStr(f"test-throttle-{uuid4().hex}"),
        metrics_enabled=False,
    )
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            user = await container.identity.create_user(
                session,
                email=f"recovery-{uuid4()}@example.test",
                password="Original-Password-2026!",
            )

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": user.email, "password": "Original-Password-2026!"},
            )
            assert login.status_code == 200

            unknown = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": f"missing-{uuid4()}@example.test"},
            )
            requested = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": user.email},
            )
            assert unknown.status_code == requested.status_code == 202
            assert unknown.json() == requested.json()

            async with container.session_factory() as session:
                event = await session.scalar(
                    select(OutboxEvent)
                    .where(OutboxEvent.event_type == "identity.password_reset.email")
                    .order_by(OutboxEvent.created_at.desc())
                    .limit(1)
                )
                assert event is not None
                encrypted_token = event.payload["encrypted_token"]
                assert isinstance(encrypted_token, str)
                ciphertext = base64.b64decode(
                    encrypted_token.encode("ascii"), altchars=b"-_", validate=True
                )
                assert container.secrets is not None
                raw_token = container.secrets.decrypt(
                    ciphertext,
                    context=f"zentronic:outbox:{event.id}".encode("ascii"),
                ).decode("ascii")
                reset_record = await session.scalar(
                    select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
                )
                assert reset_record is not None
                assert (
                    reset_record.token_digest
                    == hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
                )
                assert raw_token not in str(event.payload)
                assert raw_token not in reset_record.token_digest

            completed = await client.post(
                "/api/v1/auth/password-reset/complete",
                json={
                    "token": raw_token,
                    "new_password": "Replacement-Password-2026!",
                },
            )
            assert completed.status_code == 200
            assert completed.json() == {"password_reset": True}

            stale_session = await client.get("/api/v1/auth/me")
            assert stale_session.status_code == 401

            reused = await client.post(
                "/api/v1/auth/password-reset/complete",
                json={
                    "token": raw_token,
                    "new_password": "Another-Replacement-2026!",
                },
            )
            assert reused.status_code == 400

            new_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": user.email,
                    "password": "Replacement-Password-2026!",
                },
            )
            assert new_login.status_code == 200
