"""Strict JWT helpers for explicitly scoped API and service credentials.

Browser sessions remain opaque and server-managed; these helpers do not replace them.
"""
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt


@dataclass(frozen=True, slots=True)
class TokenPolicy:
    """Pinned signing and validation policy for one token issuer."""

    issuer: str
    audience: str
    algorithm: str
    signing_key: str
    verification_key: str
    access_ttl: timedelta = timedelta(minutes=5)


def issue_access_token(
    policy: TokenPolicy,
    *,
    subject: str,
    scopes: tuple[str, ...],
    now: datetime | None = None,
) -> str:
    """Issue a short-lived access token with explicit identity and scope claims."""

    issued_at = now or datetime.now(UTC)
    if issued_at.tzinfo is None:
        raise ValueError("Token timestamps must be timezone-aware")
    claims: dict[str, Any] = {
        "iss": policy.issuer,
        "aud": policy.audience,
        "sub": subject,
        "iat": issued_at,
        "nbf": issued_at,
        "exp": issued_at + policy.access_ttl,
        "jti": str(uuid4()),
        "typ": "access",
        "scope": " ".join(sorted(set(scopes))),
    }
    return jwt.encode(claims, policy.signing_key, algorithm=policy.algorithm)


def verify_access_token(
    policy: TokenPolicy,
    token: str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Verify a token against a pinned algorithm, issuer, audience, and claim contract."""

    # The algorithm is configuration, never selected from an untrusted token header.
    claims = jwt.decode(
        token,
        policy.verification_key,
        algorithms=[policy.algorithm],
        issuer=policy.issuer,
        audience=policy.audience,
        options={
            "require": ["iss", "aud", "sub", "iat", "nbf", "exp", "jti", "typ"],
        },
        leeway=0,
    )
    if claims.get("typ") != "access" or not isinstance(claims.get("sub"), str):
        raise jwt.InvalidTokenError("Unexpected token type or subject")
    if not isinstance(claims.get("scope", ""), str):
        raise jwt.InvalidTokenError("Invalid token scope")
    return claims
