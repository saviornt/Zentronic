"""Provider-neutral authenticated encryption contract for secret-bearing data."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class SecretEncryption(Protocol):
    """Encrypt, decrypt, and rotate secret bytes without exposing provider details."""

    @property
    def active_key_id(self) -> str:
        """Return the key identifier used for new ciphertext."""

    def ciphertext_key_id(self, ciphertext: bytes) -> str | None:
        """Read the key identifier from a versioned envelope when present.

        This metadata is not proof that the ciphertext is authentic.

        Args:
            ciphertext: Encoded secret envelope.

        Returns:
            The key identifier, or None when no versioned identifier is present.

        """

    def encrypt(self, secret: bytes, *, context: bytes) -> bytes:
        """Encrypt secret bytes and authenticate the supplied context.

        Args:
            secret: Plaintext bytes to protect.
            context: Associated data supplied by the owning service.

        Returns:
            An authenticated ciphertext envelope.

        """

    def decrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        """Decrypt and authenticate ciphertext using the original context.

        Args:
            ciphertext: Previously encrypted secret.
            context: The associated data used during encryption.

        Returns:
            Authenticated plaintext bytes.

        """

    def reencrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        """Reencrypt authenticated plaintext with the active key.

        Args:
            ciphertext: Existing ciphertext under an available key.
            context: Original associated data, preserved during rotation.

        Returns:
            Replacement ciphertext using the active key.

        """
