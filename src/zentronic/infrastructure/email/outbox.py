"""SMTP transport for encrypted account-recovery outbox events."""

import base64
import binascii
from uuid import UUID

from zentronic.core.config import get_settings
from zentronic.infrastructure.email.smtp import SMTPEmailSender
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets

PASSWORD_RESET_EVENT = "identity.password_reset.email"  # noqa: S105 - event discriminator, not a credential


class SMTPOutboxTransport:
    """Decrypt one-time tokens only in the delivery process, never in the outbox row."""

    def __init__(self, sender: SMTPEmailSender, encryption: LocalEncryptedSecrets) -> None:
        """Bind the SMTP sender and encryption provider used to deliver reset messages.

        Args:
            sender: TLS-protected sender used to deliver the decrypted message.
            encryption: Provider with the keys needed to decrypt queued credentials.

        """

        self._sender = sender
        self._encryption = encryption

    async def publish(self, *, event_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        """Deliver supported event types; unsupported types fail closed.

        Decrypt the credential in memory using the event identity as context. Return
        after SMTP acknowledgement. With at-least-once delivery, recovery may send
        the same one-time credential again.

        Args:
            event_id: Stable identifier used as the ciphertext context.
            event_type: Password-reset delivery event discriminator.
            payload: Recipient, endpoint, and encrypted reset credential.

        Raises:
            ValueError: If the event type, payload, or encrypted credential is invalid.

        """
        if event_type != PASSWORD_RESET_EVENT:
            raise ValueError("No SMTP handler is registered for this event type")
        recipient = payload.get("recipient")
        encrypted_token = payload.get("encrypted_token")
        endpoint = payload.get("endpoint")
        if (
            not isinstance(recipient, str)
            or not recipient
            or not isinstance(encrypted_token, str)
            or not encrypted_token
            or not isinstance(endpoint, str)
            or not endpoint
        ):
            raise ValueError("Password reset event payload is malformed")
        try:
            ciphertext = base64.b64decode(
                encrypted_token.encode("ascii"), altchars=b"-_", validate=True
            )
        except (ValueError, UnicodeError, binascii.Error) as exc:
            raise ValueError("Password reset event ciphertext is malformed") from exc
        token = self._encryption.decrypt(
            ciphertext,
            context=f"zentronic:outbox:{event_id}".encode("ascii"),
        ).decode("ascii")
        body = (
            "A password reset was requested for your Zentronic account.\n\n"
            f"One-time token: {token}\n\n"
            "Submit this token and your new password to the following API endpoint:\n"
            f"POST {endpoint}\n"
            "The token expires in 30 minutes and can be used only once. "
            "If you did not request this change, ignore this message."
        )
        await self._sender.send(
            recipient=recipient,
            subject="Zentronic account password reset",
            body=body,
        )


def build_transport() -> SMTPOutboxTransport:
    """Build the configured SMTP transport for the standalone outbox process.

    Returns:
        The SMTP adapter configured with the active and historical encryption keys.

    Raises:
        RuntimeError: If required SMTP or secrets configuration is unavailable.
        ValueError: If SMTP options or encryption keys are invalid.

    """
    settings = get_settings()
    if settings.smtp_host is None or settings.smtp_sender is None:
        raise RuntimeError("SMTP delivery is not configured")
    if settings.secrets_master_key is None:
        raise RuntimeError("Secrets master key is required for encrypted outbox delivery")
    sender = SMTPEmailSender(
        host=settings.smtp_host,
        port=settings.smtp_port,
        sender=settings.smtp_sender,
        username=settings.smtp_username,
        password=settings.smtp_password,
        starttls=settings.smtp_starttls,
        implicit_tls=settings.smtp_implicit_tls,
    )
    encryption = LocalEncryptedSecrets(
        settings.secrets_master_key.get_secret_value(),
        key_id=settings.secrets_master_key_id,
        legacy_key_id=settings.secrets_legacy_key_id,
        decryption_keys={
            key_id: key.get_secret_value()
            for key_id, key in settings.secrets_decryption_keys.items()
        },
    )
    return SMTPOutboxTransport(sender, encryption)
