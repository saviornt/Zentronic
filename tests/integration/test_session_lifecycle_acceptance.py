"""HTTP acceptance for session rotation, revocation, and absolute expiry."""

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
from zentronic.infrastructure.database.models_identity import AuditEvent, AuthSession


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Session acceptance tests require PostgreSQL",
)


@pytest.mark.asyncio
async def test_session_rotation_preserves_absolute_expiry_and_revokes_other_sessions(
    tmp_path,
) -> None:
    """Session rotation preserves its absolute deadline and revokes stale credentials."""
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
    email = f"session-acceptance-{uuid4()}@example.test"
    password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - deterministic test credential
    client_ip = f"198.51.100.{(uuid4().int % 254) + 1}"

    async with app.router.lifespan_context(app):
        container = app.state.container
        async with container.session_factory() as session, session.begin():
            user = await container.identity.create_user(
                session,
                email=email,
                password=password,
            )
            user_id = user.id

        transport_a = httpx.ASGITransport(app=app, client=(client_ip, 12345))
        transport_b = httpx.ASGITransport(app=app, client=(client_ip, 12346))
        async with (
            httpx.AsyncClient(transport=transport_a, base_url="http://zentronic.test") as client_a,
            httpx.AsyncClient(transport=transport_b, base_url="http://zentronic.test") as client_b,
        ):
            login_a = await client_a.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            login_b = await client_b.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            assert login_a.status_code == 200
            assert login_b.status_code == 200

            token_a = client_a.cookies.get(settings.session_cookie_name)
            token_b = client_b.cookies.get(settings.session_cookie_name)
            csrf_a = client_a.cookies.get("zentronic_csrf")
            assert token_a is not None
            assert token_b is not None
            assert csrf_a is not None
            digest_a = hashlib.sha256(token_a.encode("utf-8")).hexdigest()
            digest_b = hashlib.sha256(token_b.encode("utf-8")).hexdigest()

            async with container.session_factory() as session:
                original_session = await session.scalar(
                    select(AuthSession).where(AuthSession.token_digest == digest_a)
                )
                other_session = await session.scalar(
                    select(AuthSession).where(AuthSession.token_digest == digest_b)
                )
                assert original_session is not None
                assert other_session is not None
                original_expiry = original_session.expires_at
                other_session_id = other_session.id

            revoked = await client_a.post(
                "/api/v1/auth/sessions/revoke-others",
                headers={"X-CSRF-Token": csrf_a},
            )
            assert revoked.status_code == 200
            assert revoked.json() == {"revoked": 1}
            denied_other = await client_b.get("/api/v1/auth/me")
            assert denied_other.status_code == 401

            async with container.session_factory() as session:
                other_session = await session.get(AuthSession, other_session_id)
                revocation_event = await session.scalar(
                    select(AuditEvent).where(
                        AuditEvent.action == "identity.sessions.revoked_others",
                        AuditEvent.detail == "revoked_sessions=1",
                    )
                )
                assert other_session is not None
                assert other_session.revoked_at is not None
                assert revocation_event is not None

            rotated = await client_a.post(
                "/api/v1/auth/session/rotate",
                headers={"X-CSRF-Token": csrf_a},
            )
            assert rotated.status_code == 200
            new_token = client_a.cookies.get(settings.session_cookie_name)
            new_csrf = client_a.cookies.get("zentronic_csrf")
            assert new_token is not None
            assert new_csrf is not None
            assert new_token != token_a
            assert new_csrf != csrf_a

            new_digest = hashlib.sha256(new_token.encode("utf-8")).hexdigest()
            async with container.session_factory() as session, session.begin():
                old_session = await session.scalar(
                    select(AuthSession).where(AuthSession.token_digest == digest_a)
                )
                replacement = await session.scalar(
                    select(AuthSession).where(AuthSession.token_digest == new_digest)
                )
                assert old_session is not None
                assert old_session.revoked_at is not None
                assert replacement is not None
                assert replacement.expires_at == original_expiry
                assert replacement.idle_expires_at is not None
                assert replacement.idle_expires_at <= original_expiry
                replacement.expires_at = datetime.now(UTC) - timedelta(seconds=1)

            absolute_expired = await client_a.get("/api/v1/auth/me")
            assert absolute_expired.status_code == 401
