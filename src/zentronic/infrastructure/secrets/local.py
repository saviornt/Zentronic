"""Versioned AES-256-GCM encryption adapter for local/self-hosted secret storage."""

import base64
import binascii
import os
import re
from collections.abc import Mapping

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_ENVELOPE = b"ZSEC1"
_KEY_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


class LocalEncryptedSecrets:
    """Encrypt secret values with versioned key IDs and authenticated context.

    The active key is supplied externally. Old keys may be supplied for decryption
    during rotation; encryption always uses the active key. Never store keys beside
    ciphertext or generate production keys implicitly.
    """

    def __init__(
        self,
        encoded_key: str,
        *,
        key_id: str = "v1",
        decryption_keys: Mapping[str, str] | None = None,
        legacy_key_id: str | None = None,
    ) -> None:
        """Load the active AES-GCM key and optional historical keys from encoded values.

        Args:
            encoded_key: URL-safe base64 encoding of the active 32-byte key.
            key_id: Identifier stored in new ciphertext envelopes.
            decryption_keys: Historical keys indexed by their envelope identifiers.
            legacy_key_id: Configured key to use for ciphertext without a versioned envelope.

        Raises:
            ValueError: If a key identifier, encoding, length, or legacy reference is invalid.

        """

        if not _KEY_ID_PATTERN.fullmatch(key_id):
            raise ValueError("Invalid encryption key identifier")
        encoded_keys = dict(decryption_keys or {})
        encoded_keys[key_id] = encoded_key
        ciphers: dict[str, AESGCM] = {}
        for candidate_id, candidate_key in encoded_keys.items():
            if not _KEY_ID_PATTERN.fullmatch(candidate_id):
                raise ValueError("Invalid encryption key identifier")
            try:
                decoded = base64.b64decode(
                    candidate_key.encode("ascii"), altchars=b"-_", validate=True
                )
            except (ValueError, UnicodeError, binascii.Error) as exc:
                raise ValueError("Master keys must be URL-safe base64") from exc
            if len(decoded) != 32:
                raise ValueError("Master keys must decode to exactly 32 bytes")
            ciphers[candidate_id] = AESGCM(decoded)
        if legacy_key_id is not None and legacy_key_id not in ciphers:
            raise ValueError("Legacy encryption key is not present in the decryption keyring")
        self._key_id = key_id
        self._legacy_key_id = legacy_key_id
        self._ciphers = ciphers

    @property
    def active_key_id(self) -> str:
        """Return the key identifier used for all new ciphertext."""
        return self._key_id

    @staticmethod
    def ciphertext_key_id(ciphertext: bytes) -> str | None:
        """Read the non-secret key identifier from a versioned envelope.

        This operation parses metadata; it does not authenticate the ciphertext.

        Args:
            ciphertext: Encoded secret envelope.

        Returns:
            The key identifier, or None if no versioned identifier is detected.

        Raises:
            ValueError: If a detected identifier is malformed.

        """
        if not ciphertext.startswith(_ENVELOPE) or len(ciphertext) < len(_ENVELOPE) + 1:
            return None
        key_length = ciphertext[len(_ENVELOPE)]
        end = len(_ENVELOPE) + 1 + key_length
        if key_length == 0 or len(ciphertext) < end:
            raise ValueError("Encrypted secret envelope is malformed")
        try:
            key_id = ciphertext[len(_ENVELOPE) + 1 : end].decode("ascii")
        except UnicodeError as exc:
            raise ValueError("Invalid encryption key identifier") from exc
        if not _KEY_ID_PATTERN.fullmatch(key_id):
            raise ValueError("Invalid encryption key identifier")
        return key_id

    def encrypt(self, secret: bytes, *, context: bytes) -> bytes:
        """Return a versioned nonce-prefixed AES-GCM envelope.

        Args:
            secret: Plaintext bytes to protect with the active key.
            context: Associated data authenticated but not encrypted by AES-GCM.

        Returns:
            A versioned envelope containing key ID, nonce and authenticated ciphertext.

        """
        nonce = os.urandom(12)
        key_id = self._key_id.encode("ascii")
        ciphertext = self._ciphers[self._key_id].encrypt(nonce, secret, context)
        return _ENVELOPE + bytes([len(key_id)]) + key_id + nonce + ciphertext

    def decrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        """Authenticate and decrypt the supplied ciphertext.

        Versioned envelopes select the configured key by ID. Legacy ciphertext
        uses the configured legacy key, or the active key if none is specified.

        Args:
            ciphertext: Versioned or legacy encrypted bytes.
            context: Associated data that must match the encryption context.

        Returns:
            Authenticated plaintext bytes.

        Raises:
            ValueError: If the envelope is malformed, the key is unavailable,
                or authentication fails.

        """
        if ciphertext.startswith(_ENVELOPE):
            if len(ciphertext) < len(_ENVELOPE) + 1:
                raise ValueError("Encrypted secret envelope is truncated")
            key_length = ciphertext[len(_ENVELOPE)]
            header_length = len(_ENVELOPE) + 1 + key_length
            if key_length == 0 or len(ciphertext) < header_length + 12 + 16:
                raise ValueError("Encrypted secret envelope is truncated")
            try:
                key_id = ciphertext[len(_ENVELOPE) + 1 : header_length].decode("ascii")
            except UnicodeError as exc:
                raise ValueError("Invalid encryption key identifier") from exc
            cipher = self._ciphers.get(key_id)
            if cipher is None:
                raise ValueError("Encryption key is unavailable; restore the required key")
            nonce = ciphertext[header_length : header_length + 12]
            encrypted = ciphertext[header_length + 12 :]
        else:
            # Backward compatibility for the original nonce || ciphertext format.
            legacy_id = self._legacy_key_id or self._key_id
            cipher = self._ciphers.get(legacy_id)
            if cipher is None:
                raise ValueError("Legacy encryption key is unavailable")
            if len(ciphertext) < 28:
                raise ValueError("Ciphertext is truncated")
            nonce, encrypted = ciphertext[:12], ciphertext[12:]
        try:
            return cipher.decrypt(nonce, encrypted, context)
        except InvalidTag as exc:
            raise ValueError("Secret authentication failed") from exc

    def reencrypt(self, ciphertext: bytes, *, context: bytes) -> bytes:
        """Reencrypt a value with the active key after authenticating its old envelope.

        Args:
            ciphertext: Existing encrypted bytes under an available key.
            context: Original associated data, unchanged during rotation.

        Returns:
            A new authenticated envelope encrypted with the active key.

        Raises:
            ValueError: If the existing ciphertext cannot be authenticated or decrypted.

        """
        return self.encrypt(self.decrypt(ciphertext, context=context), context=context)
