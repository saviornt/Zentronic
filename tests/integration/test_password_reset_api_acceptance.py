"""HTTP acceptance for encrypted password-reset delivery and one-time consumption."""

import asyncio
import base64
import hashlib
import os
import ssl
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models import OutboxEvent
from zentronic.infrastructure.database.models_identity import AuthSession
from zentronic.infrastructure.email.outbox import PASSWORD_RESET_EVENT, SMTPOutboxTransport
from zentronic.infrastructure.email.smtp import SMTPEmailSender


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Password recovery acceptance tests require PostgreSQL",
)


@pytest.fixture
async def reference_smtp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[SMTPEmailSender, list[EmailMessage]]]:
    """Provide an isolated TLS SMTP receiver that stores messages only in memory."""
    cert = tmp_path / "smtp-cert.pem"
    key = tmp_path / "smtp-key.pem"
    private_key = Ed25519PrivateKey.generate()
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(minutes=5))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(private_key, algorithm=None)
    )
    cert.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key.chmod(0o600)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    messages: list[EmailMessage] = []
    parser = BytesParser(policy=policy.default)

    async def receive(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            writer.write(b"220 reference-smtp ESMTP\r\n")
            await writer.drain()
            while command := await reader.readline():
                verb = command.split(maxsplit=1)[0].upper()
                if verb == b"DATA":
                    writer.write(b"354 End with a single dot\r\n")
                    await writer.drain()
                    lines = []
                    while (line := await reader.readline()) not in (b".\r\n", b""):
                        lines.append(line[1:] if line.startswith(b"..") else line)
                    if not line:
                        return
                    messages.append(parser.parsebytes(b"".join(lines)))
                    writer.write(b"250 Accepted\r\n")
                elif verb == b"QUIT":
                    writer.write(b"221 Closing\r\n")
                    await writer.drain()
                    return
                elif verb in {b"EHLO", b"MAIL", b"RCPT"}:
                    writer.write(b"250 reference-smtp\r\n")
                else:
                    writer.write(b"502 Unsupported command\r\n")
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async with await asyncio.start_server(receive, "127.0.0.1", 0, ssl=tls) as server:
        smtp = SMTPEmailSender(
            host="localhost",
            port=server.sockets[0].getsockname()[1],
            sender="reset@example.test",
            starttls=False,
            implicit_tls=True,
        )
        yield smtp, messages


@pytest.mark.asyncio
async def test_password_reset_http_delivery_consumption_and_session_revocation(
    tmp_path: Path,
    reference_smtp: tuple[SMTPEmailSender, list[EmailMessage]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The HTTP flow delivers an encrypted outbox token and consumes it exactly once."""
    caplog.set_level("INFO")
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        # Isolate persisted throttle identifiers from other test applications.
        auth_throttle_key=SecretStr(f"test-throttle-{uuid4().hex}"),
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

        client_ip = "198.51.100.42"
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
            sender, messages = reference_smtp
            assert container.secrets is not None
            transport = SMTPOutboxTransport(sender, container.secrets)
            await transport.publish(
                event_id=event.id,
                event_type=event.event_type,
                payload=dict(event.payload),
            )
            assert len(messages) == 1
            message = messages[0]
            assert message["To"] == email
            assert message["From"] == "reset@example.test"
            assert message["Subject"] == "Zentronic account password reset"
            body = message.get_content()
            assert isinstance(body, str)
            raw_token = body.split("One-time token: ", 1)[1].splitlines()[0]
            assert raw_token
            assert raw_token not in str(event.payload)
            assert f"POST {settings.public_base_url}/api/v1/auth/password-reset/complete" in body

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
            assert raw_token not in caplog.text
