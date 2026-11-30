"""Password hashing helpers using Argon2id."""

from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a password using the configured modern password-hashing algorithm.

    Args:
        password: Plaintext password, never persisted or logged by this helper.

    Returns:
        Encoded password hash including algorithm parameters and salt.

    Raises:
        ValueError: If password length is outside the supported range.

    """

    if len(password) < 12 or len(password) > 1024:
        raise ValueError("Password must contain between 12 and 1024 characters")
    return _password_hash.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a password without exposing hash implementation details.

    Args:
        password: Presented plaintext password.
        encoded_hash: Stored encoded password hash.

    Returns:
        Whether verification succeeds; invalid encodings return False.

    """

    try:
        return _password_hash.verify(password, encoded_hash)
    except ValueError, TypeError:
        return False
