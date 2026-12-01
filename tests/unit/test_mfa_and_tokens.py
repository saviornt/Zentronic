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
    """A valid TOTP returns its matching step; an incorrect code is rejected."""
    secret = new_totp_secret()
    timestamp = 1_700_000_000
    code = totp_code(secret, timestamp=timestamp)
    assert verify_totp(secret, code, timestamp=timestamp) == timestamp // 30
    assert verify_totp(secret, "000000", timestamp=timestamp, window=0) is None


def test_recovery_codes_are_one_way_verifiable() -> None:
    """Recovery code digests match their original codes but not other codes."""
    codes = generate_recovery_codes()
    assert len(codes) == 10
    digest = recovery_code_digest(codes[0])
    assert verify_recovery_code(codes[0], digest)
    assert not verify_recovery_code(codes[1], digest)


def test_jwt_policy_validates_issuer_audience_and_type() -> None:
    """A service token verifies under its policy but fails for another audience."""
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


def _jwt_test_policy(
    *,
    issuer: str = "https://zentronic.local",
    audience: str = "zentronic-api",
    key_id: str = "current",
    signing_key: str = "current-test-signing-key-with-sufficient-entropy",
    verification_keys: dict[str, str] | None = None,
) -> TokenPolicy:
    """Build a short-lived HMAC policy for negative JWT verification tests."""
    return TokenPolicy(
        issuer=issuer,
        audience=audience,
        algorithm="HS256",
        signing_key=signing_key,
        verification_key=signing_key,
        key_id=key_id,
        verification_keys=verification_keys,
    )


def _signed_claims_token(
    policy: TokenPolicy,
    *,
    claims: dict[str, object] | None = None,
    key_id: str | None = None,
) -> str:
    """Sign a complete access-token claim set, allowing one claim to be varied."""
    from datetime import timedelta

    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "iss": policy.issuer,
        "aud": policy.audience,
        "sub": f"service:{uuid4()}",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=5),
        "jti": str(uuid4()),
        "typ": "access",
        "principal_type": "service",
        "scope": "workflow:read",
    }
    if claims is not None:
        payload.update(claims)
    return jwt.encode(
        payload,
        policy.signing_key,
        algorithm=policy.algorithm,
        headers={"kid": key_id or policy.key_id, "typ": "JWT"},
    )


def test_jwt_verification_rejects_wrong_issuer() -> None:
    """Reject a signed token when its issuer differs from the configured issuer."""
    policy = _jwt_test_policy()
    token = _signed_claims_token(policy)
    wrong_issuer = _jwt_test_policy(issuer="https://attacker.invalid")

    with pytest.raises(jwt.InvalidIssuerError):
        verify_access_token(wrong_issuer, token)


def test_jwt_verification_rejects_wrong_token_type() -> None:
    """Reject a refresh token presented as an access token."""
    policy = _jwt_test_policy()
    token = _signed_claims_token(policy, claims={"typ": "refresh"})

    with pytest.raises(jwt.InvalidTokenError, match="Invalid access-token claims"):
        verify_access_token(policy, token)


def test_jwt_verification_rejects_expired_and_not_yet_valid_tokens() -> None:
    """Reject expired tokens and tokens with future issuance or validity times."""
    from datetime import timedelta

    policy = _jwt_test_policy()
    expired = issue_access_token(
        policy,
        subject=f"service:{uuid4()}",
        scopes=("workflow:read",),
        now=datetime.now(UTC) - timedelta(minutes=10),
    )
    future = issue_access_token(
        policy,
        subject=f"service:{uuid4()}",
        scopes=("workflow:read",),
        now=datetime.now(UTC) + timedelta(minutes=5),
    )
    future_not_before = _signed_claims_token(
        policy,
        claims={"nbf": datetime.now(UTC) + timedelta(minutes=5)},
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        verify_access_token(policy, expired)
    with pytest.raises(jwt.ImmatureSignatureError):
        verify_access_token(policy, future)
    with pytest.raises(jwt.ImmatureSignatureError):
        verify_access_token(policy, future_not_before)


def test_jwt_verification_rejects_unknown_key_ids_and_algorithm_mismatch() -> None:
    """Reject unknown signing keys and algorithms outside the configured policy."""
    policy = _jwt_test_policy()
    unknown_key = _signed_claims_token(policy, key_id="untrusted-key")
    mismatched_algorithm = jwt.encode(
        {
            "iss": policy.issuer,
            "aud": policy.audience,
            "sub": f"service:{uuid4()}",
            "iat": datetime.now(UTC),
            "nbf": datetime.now(UTC),
            "exp": datetime.now(UTC),
            "jti": str(uuid4()),
            "typ": "access",
            "principal_type": "service",
            "scope": "workflow:read",
        },
        policy.signing_key,
        algorithm="HS384",
        headers={"kid": policy.key_id, "typ": "JWT"},
    )

    with pytest.raises(jwt.InvalidTokenError, match="Unknown signing key identifier"):
        verify_access_token(policy, unknown_key)
    with pytest.raises(jwt.InvalidAlgorithmError, match="Unexpected signing algorithm"):
        verify_access_token(policy, mismatched_algorithm)


def test_jwt_verification_enforces_maximum_token_lifetime() -> None:
    """Reject signed tokens whose lifetime exceeds the configured maximum."""
    from datetime import timedelta

    policy = _jwt_test_policy()
    token = _signed_claims_token(
        policy,
        claims={"exp": datetime.now(UTC) + timedelta(hours=1)},
    )

    with pytest.raises(jwt.InvalidTokenError, match="lifetime exceeds policy"):
        verify_access_token(policy, token)


def test_jwt_verification_supports_a_controlled_key_rotation_window() -> None:
    """Verify a token signed with a retained historical verification key."""
    old_key = "previous-test-signing-key-with-sufficient-entropy"
    new_key = "current-test-signing-key-with-sufficient-entropy"
    old_policy = _jwt_test_policy(key_id="previous", signing_key=old_key)
    token = issue_access_token(
        old_policy,
        subject=f"service:{uuid4()}",
        scopes=("workflow:read",),
    )
    rotated_policy = _jwt_test_policy(
        key_id="current",
        signing_key=new_key,
        verification_keys={"previous": old_key, "current": new_key},
    )

    assert verify_access_token(rotated_policy, token)["scope"] == "workflow:read"
