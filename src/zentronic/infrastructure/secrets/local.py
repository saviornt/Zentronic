"""Authenticated-encryption adapter for local development and self-hosted use."""

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class LocalEncryptedSecrets:
    """Encrypt secret values using AES-256-GCM and an externally supplied key.

    The master key is never generated implicitly or stored beside ciphertext.
    Operators must back it up securely and provide it again during recovery.
    """

    def __init__(self, encoded_key: str) -> None:
        try:
            key = base64.b64decode(encoded_key.encode("ascii"), altchars=b"-_", validate=True)
        except (ValueError, UnicodeError, binascii.Error) as exc:
            raise ValueError("Master key must be URL-safe base64") from exc
        if len(key) != 32:
            raise ValueError("Master key must decode to exactly 32 bytes")
        self._cipher = AESGCM(key)

    def encrypt(self, secret: bytes, *, context: bytes) -> bytes:
        """Return nonce-prefixed AES-GCM ciphertext bound to caller context."""

        nonce = os.urandom(12)
        return nonce + self._cipher.encrypt(nonce, secret, context)

    def decrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        """Authenticate and decrypt ciphertext; never ignore authentication failure."""

        if len(ciphertext) < 28:
            raise ValueError("Ciphertext is truncated")
        try:
            return self._cipher.decrypt(ciphertext[:12], ciphertext[12:], context)
        except InvalidTag as exc:
            raise ValueError("Secret authentication failed") from exc
