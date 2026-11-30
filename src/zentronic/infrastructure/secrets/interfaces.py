"""Provider-neutral authenticated encryption contract for secret-bearing data."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class SecretEncryption(Protocol):
    """Encrypt, decrypt, and rotate secret bytes without exposing provider details."""

    @property
    def active_key_id(self) -> str:
        """Return the key identifier used for new ciphertext."""

    def ciphertext_key_id(self, ciphertext: bytes) -> str | None:
        """Read the key identifier from a versioned envelope when present."""

    def encrypt(self, secret: bytes, *, context: bytes) -> bytes:
        """Encrypt secret bytes and authenticate the supplied context."""

    def decrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        """Decrypt and authenticate ciphertext using the same context used for encryption."""

    def reencrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        """Decrypt with the original key and encrypt with the active key under the same context."""
