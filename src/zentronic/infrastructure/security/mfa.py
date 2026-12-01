"""TOTP and recovery-code primitives; persistence and encryption belong to Identity."""

import base64
import hashlib
import hmac
import secrets
import struct
import time


def new_totp_secret() -> str:
    """Create a 160-bit Base32 TOTP secret for encrypted persistence.

    Returns:
        Unpadded Base32 seed. The caller must protect it from disclosure.

    """

    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret: str, *, timestamp: int | None = None, period: int = 30) -> str:
    """Return an RFC 6238 six-digit code using HMAC-SHA1.

    Args:
        secret: Base32 authenticator seed.
        timestamp: Unix timestamp in seconds, or None to use the current time.
            The resulting counter must fit in an unsigned 64-bit integer.
        period: Positive time-step duration in seconds, defaulting to 30.

    Returns:
        Six-digit code with leading zeros preserved.

    Raises:
        ValueError: If the period is not positive or the Base32 seed is invalid.
        struct.error: If the time-step counter is outside the unsigned 64-bit range.

    """

    if period < 1:
        raise ValueError("TOTP period must be positive")
    normalized = secret.strip().upper()
    padded = normalized + "=" * ((8 - len(normalized) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    counter = (int(time.time()) if timestamp is None else timestamp) // period
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def verify_totp(
    secret: str,
    code: str,
    *,
    timestamp: int | None = None,
    period: int = 30,
    window: int = 1,
) -> int | None:
    """Return the matching time-step; callers must persist it to prevent replay.

    Compare codes in the configured bounded window using constant-time comparison.

    Args:
        secret: Base32 authenticator seed.
        code: Presented six-digit authenticator code.
        timestamp: Unix timestamp in seconds, or None for the current time.
            All counters in the verification window must fit in unsigned 64-bit integers.
        period: Positive duration of each time step in seconds.
        window: Number of neighboring steps to accept on either side, zero or one.

    Returns:
        Matching step index, or None when no code matches.

    Raises:
        ValueError: If the period, window, or Base32 seed is invalid.
        struct.error: If an evaluated counter is outside the unsigned 64-bit range.

    """

    if period < 1 or window not in {0, 1}:
        raise ValueError("TOTP verification window must be zero or one valid time-step")
    if not code.isdigit() or len(code) != 6:
        return None
    current = (int(time.time()) if timestamp is None else timestamp) // period
    for step in range(current - window, current + window + 1):
        expected = totp_code(secret, timestamp=step * period, period=period)
        if hmac.compare_digest(expected, code):
            return step
    return None


def generate_recovery_codes(count: int = 10) -> tuple[str, ...]:
    """Generate one-time high-entropy recovery codes; display them only once.

    Args:
        count: Number of codes to generate, between 1 and 20.

    Returns:
        Tuple of plaintext URL-safe codes for one-time display. Persist only digests.

    Raises:
        ValueError: If the count is outside the supported range.

    """

    if not 1 <= count <= 20:
        raise ValueError("Recovery code count must be between 1 and 20")
    return tuple(secrets.token_urlsafe(12) for _ in range(count))


def recovery_code_digest(code: str) -> str:
    """Return a one-way digest suitable for unique database storage.

    Args:
        code: Plaintext recovery code.

    Returns:
        Lowercase hexadecimal SHA-256 digest.

    """

    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def verify_recovery_code(code: str, digest: str) -> bool:
    """Compare a presented recovery code against its stored digest.

    Args:
        code: Plaintext recovery code supplied for verification.
        digest: Stored SHA-256 digest.

    Returns:
        True on a constant-time digest match. Consumption is the caller's responsibility.

    """

    return hmac.compare_digest(recovery_code_digest(code), digest)
