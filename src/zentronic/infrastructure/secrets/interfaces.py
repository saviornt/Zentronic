"""Provider-neutral authenticated encryption contract for secret-bearing data."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class SecretEncryption(Protocol):
    """Encrypt, decrypt, and rotate secret bytes without exposing provider details."""

    @property
    def active_key_id(self) -> str: ...

    def ciphertext_key_id(self, ciphertext: bytes) -> str | None: ...

    def encrypt(self, secret: bytes, *, context: bytes) -> bytes: ...

    def decrypt(self, ciphertext: bytes, *, context: bytes) -> bytes: ...

    def reencrypt(self, ciphertext: bytes, *, context: bytes) -> bytes: ...
