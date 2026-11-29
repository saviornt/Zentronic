"""Security and filesystem adapter unit tests."""

import base64
from uuid import uuid4

import pytest

from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.infrastructure.security.passwords import hash_password, verify_password
from zentronic.infrastructure.storage.filesystem import FilesystemStorage


def test_password_hashing_and_verification() -> None:
    """Passwords are hashed and verified without retaining plaintext."""

    encoded = hash_password("correct horse battery staple")
    assert encoded != "correct horse battery staple"
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("incorrect", encoded)


def test_encryption_authenticates_context() -> None:
    """Ciphertext cannot be moved to another secret context."""

    key = base64.urlsafe_b64encode(b"x" * 32).decode("ascii")
    secrets = LocalEncryptedSecrets(key)
    ciphertext = secrets.encrypt(b"secret", context=b"org:1/secret:2")
    assert secrets.decrypt(ciphertext, context=b"org:1/secret:2") == b"secret"
    with pytest.raises(ValueError):
        secrets.decrypt(ciphertext, context=b"org:2/secret:2")


@pytest.mark.asyncio
async def test_filesystem_storage_round_trip_and_rejects_traversal(tmp_path) -> None:
    """Artifact keys cannot escape the storage root."""

    storage = FilesystemStorage(tmp_path)
    key = str(uuid4())
    assert await storage.put(key, b"payload")
    assert await storage.get(key) == b"payload"
    with pytest.raises(ValueError):
        await storage.get("../etc/passwd")
