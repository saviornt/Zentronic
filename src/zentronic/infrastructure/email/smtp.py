"""TLS-protected SMTP delivery for account recovery messages."""

import asyncio
import ssl
import smtplib
from email.message import EmailMessage

from pydantic import SecretStr


class SMTPEmailSender:
    """Send minimal transactional email using STARTTLS or implicit TLS."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        sender: str,
        username: str | None = None,
        password: SecretStr | None = None,
        starttls: bool = True,
        implicit_tls: bool = False,
        timeout_seconds: float = 10.0,
    ) -> None:
        """Configure SMTP delivery with one TLS mode and an optional paired login.

        Args:
            host: SMTP server hostname.
            port: SMTP server port in the range 1 through 65535.
            sender: Address to use as the sender.
            username: Optional login paired with password.
            password: Secret login value paired with username.
            starttls: Upgrade the connection with STARTTLS.
            implicit_tls: Establish TLS before sending SMTP commands.
            timeout_seconds: Timeout for blocking SMTP socket operations.

        Raises:
            ValueError: If the host, sender, port, login pair, or TLS mode is invalid.

        """

        if not host or not sender or not 1 <= port <= 65535:
            raise ValueError("SMTP host, sender, and valid port are required")
        if starttls == implicit_tls:
            raise ValueError("Exactly one SMTP TLS mode must be enabled")
        if (username is None) != (password is None):
            raise ValueError("SMTP username and password must be configured together")
        self._host = host
        self._port = port
        self._sender = sender
        self._username = username
        self._password = password
        self._starttls = starttls
        self._implicit_tls = implicit_tls
        self._timeout = timeout_seconds

    async def send(self, *, recipient: str, subject: str, body: str) -> None:
        """Deliver a text-only message without blocking the API event loop.

        Args:
            recipient: Destination email address.
            subject: Message subject.
            body: Plaintext message body; may contain a one-time credential.

        Raises:
            OSError: If connection or socket operations fail.
            smtplib.SMTPException: If SMTP delivery fails.

        """
        await asyncio.to_thread(self._send_sync, recipient=recipient, subject=subject, body=body)

    def _send_sync(self, *, recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)
        context = ssl.create_default_context()
        client: smtplib.SMTP | smtplib.SMTP_SSL
        if self._implicit_tls:
            client = smtplib.SMTP_SSL(
                self._host, self._port, timeout=self._timeout, context=context
            )
        else:
            client = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
        with client:
            client.ehlo()
            if self._starttls:
                client.starttls(context=context)
                client.ehlo()
            if self._username is not None and self._password is not None:
                client.login(self._username, self._password.get_secret_value())
            client.send_message(message)
