"""Security and filesystem adapter unit tests."""

import base64
import hashlib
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
    with pytest.raises(FileExistsError):
        await storage.put(key, b"replacement")
    assert await storage.get(key) == b"payload"
    with pytest.raises(ValueError):
        await storage.get("../etc/passwd")


def test_encryption_key_rotation_preserves_old_ciphertext_access() -> None:
    """The old key decrypts legacy data while new ciphertext uses the active key."""
    old_key = base64.urlsafe_b64encode(b"o" * 32).decode("ascii")
    new_key = base64.urlsafe_b64encode(b"n" * 32).decode("ascii")
    old_encryption = LocalEncryptedSecrets(old_key, key_id="v1")
    ciphertext = old_encryption.encrypt(b"rotatable", context=b"rotation:test")
    rotated_encryption = LocalEncryptedSecrets(
        new_key,
        key_id="v2",
        decryption_keys={"v1": old_key},
        legacy_key_id="v1",
    )
    rotated = rotated_encryption.reencrypt(ciphertext, context=b"rotation:test")
    assert rotated_encryption.ciphertext_key_id(rotated) == "v2"
    assert rotated_encryption.decrypt(rotated, context=b"rotation:test") == b"rotatable"


@pytest.mark.asyncio
async def test_streaming_storage_is_atomic_and_enforces_size_limit(tmp_path) -> None:
    """Oversized streams leave no partial object in the storage root."""
    storage = FilesystemStorage(tmp_path, max_artifact_bytes=4)
    key = str(uuid4())

    async def oversized_chunks():
        yield b"abc"
        yield b"de"

    with pytest.raises(ValueError):
        await storage.put_stream(key, oversized_chunks())
    assert not await storage.exists(key)

    async def valid_chunks():
        yield b"ab"
        yield b"cd"

    digest, size = await storage.put_stream(key, valid_chunks())
    assert size == 4
    assert digest == hashlib.sha256(b"abcd").hexdigest()
    assert await storage.get(key) == b"abcd"


def test_missing_historical_encryption_key_fails_closed_without_mutating_ciphertext() -> None:
    """A missing old key cannot silently decrypt, rotate, or alter persisted ciphertext."""
    old_key = base64.urlsafe_b64encode(b"o" * 32).decode("ascii")
    new_key = base64.urlsafe_b64encode(b"n" * 32).decode("ascii")
    original = LocalEncryptedSecrets(old_key, key_id="v1").encrypt(
        b"preserve-me",
        context=b"missing-key:test",
    )
    active_only = LocalEncryptedSecrets(new_key, key_id="v2")

    with pytest.raises(ValueError, match="restore the required key"):
        active_only.decrypt(original, context=b"missing-key:test")
    with pytest.raises(ValueError, match="restore the required key"):
        active_only.reencrypt(original, context=b"missing-key:test")

    assert (
        LocalEncryptedSecrets(old_key, key_id="v1").decrypt(original, context=b"missing-key:test")
        == b"preserve-me"
    )



@pytest.mark.asyncio
async def test_filesystem_storage_health_check_tracks_root_availability(tmp_path) -> None:
    """Storage readiness reflects the actual configured directory."""
    storage = FilesystemStorage(tmp_path)
    assert await storage.health_check() is True
    assert tmp_path.is_dir()
