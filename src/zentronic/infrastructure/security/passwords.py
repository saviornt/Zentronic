"""Password hashing helpers using Argon2id."""

from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a password using the configured modern password-hashing algorithm."""

    if len(password) < 12 or len(password) > 1024:
        raise ValueError("Password must contain between 12 and 1024 characters")
    return _password_hash.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a password without exposing hash implementation details."""

    try:
        return _password_hash.verify(password, encoded_hash)
    except (ValueError, TypeError):
        return False
