"""Tests for standards-based MFA and strict JWT primitives."""

from datetime import UTC, datetime
from uuid import uuid4

import jwt
import pytest

from zentronic.infrastructure.security.mfa import (
    generate_recovery_codes,
    new_totp_secret,
    totp_code,
    recovery_code_digest,
    verify_recovery_code,
    verify_totp,
)
from zentronic.infrastructure.security.tokens import (
    TokenPolicy,
    issue_access_token,
    verify_access_token,
)


def test_totp_round_trip_and_replay_watermark() -> None:
    secret = new_totp_secret()
    timestamp = 1_700_000_000
    code = totp_code(secret, timestamp=timestamp)
    assert verify_totp(secret, code, timestamp=timestamp) == timestamp // 30
    assert verify_totp(secret, "000000", timestamp=timestamp, window=0) is None


def test_recovery_codes_are_one_way_verifiable() -> None:
    codes = generate_recovery_codes()
    assert len(codes) == 10
    digest = recovery_code_digest(codes[0])
    assert verify_recovery_code(codes[0], digest)
    assert not verify_recovery_code(codes[1], digest)


def test_jwt_policy_validates_issuer_audience_and_type() -> None:
    policy = TokenPolicy(
        issuer="https://zentronic.local",
        audience="zentronic-api",
        algorithm="HS256",
        signing_key="test-only-signing-key-with-sufficient-entropy",
        verification_key="test-only-signing-key-with-sufficient-entropy",
    )
    token = issue_access_token(
        policy,
        subject=f"service:{uuid4()}",
        scopes=("workflow:read",),
        now=datetime.now(UTC),
    )
    active = TokenPolicy(
        issuer=policy.issuer,
        audience=policy.audience,
        algorithm=policy.algorithm,
        signing_key=policy.signing_key,
        verification_key=policy.verification_key,
    )
    assert verify_access_token(active, token)["sub"].startswith("service:")
    wrong_audience = TokenPolicy(
        issuer=policy.issuer,
        audience="other-api",
        algorithm=policy.algorithm,
        signing_key=policy.signing_key,
        verification_key=policy.verification_key,
    )
    with pytest.raises(jwt.InvalidAudienceError):
        verify_access_token(wrong_audience, token)


def test_jwt_policy_rejects_unapproved_algorithms() -> None:
    """JWT policy cannot be configured to use unsigned or unreviewed algorithms."""
    with pytest.raises(ValueError):
        TokenPolicy(
            issuer="zentronic-test",
            audience="zentronic-api",
            algorithm="none",
            signing_key="x" * 64,
            verification_key="x" * 64,
        )
