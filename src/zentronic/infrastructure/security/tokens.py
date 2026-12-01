"""Strict, short-lived JWT helpers for API and service credentials.

Browser sessions remain opaque and server-managed; these helpers do not replace them.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from collections.abc import Mapping
from typing import Any
import re
from uuid import UUID, uuid4

import jwt

_SCOPE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,79}:[a-z][a-z0-9_-]{0,79}$")
_ALLOWED_ALGORITHMS = frozenset(
    {"HS256", "HS384", "HS512", "RS256", "RS384", "RS512", "ES256", "ES384", "ES512"}
)


@dataclass(frozen=True, slots=True)
class TokenPolicy:
    """Pinned signing policy and verification key ring for one token issuer.

    Attributes:
        issuer: Required issuer claim.
        audience: Required recipient claim.
        algorithm: Single permitted signing and verification algorithm.
        signing_key: Active signing material. Keep it private.
        verification_key: Default verification material for a single-key policy.
        access_ttl: Lifetime assigned to newly issued access tokens.
        key_id: Identifier of the active signing key.
        verification_keys: Optional key ring for verifying active and rotated keys.
        max_access_ttl: Upper bound on the lifetime accepted during verification.

    """

    issuer: str
    audience: str
    algorithm: str
    signing_key: str
    verification_key: str
    access_ttl: timedelta = timedelta(minutes=5)
    key_id: str = "default"
    verification_keys: Mapping[str, str] | None = None
    max_access_ttl: timedelta = timedelta(minutes=15)

    def __post_init__(self) -> None:
        """Reject unsafe or internally inconsistent token policy."""
        if not self.issuer or not self.audience:
            raise ValueError("Token issuer and audience are required")
        if self.algorithm not in _ALLOWED_ALGORITHMS:
            raise ValueError("JWT signing algorithm is not permitted")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", self.key_id):
            raise ValueError("A bounded signing key identifier is required")
        if self.max_access_ttl <= timedelta(0) or self.max_access_ttl > timedelta(minutes=15):
            raise ValueError("Maximum access-token lifetime cannot exceed 15 minutes")
        if self.access_ttl <= timedelta(0) or self.access_ttl > self.max_access_ttl:
            raise ValueError("Access token lifetime is outside the configured maximum")
        keys = self.verification_keys or {self.key_id: self.verification_key}
        if self.key_id not in keys:
            raise ValueError("The active signing key must exist in the verification key ring")
        if any(
            not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", kid) or not key for kid, key in keys.items()
        ):
            raise ValueError("Verification key ring contains an invalid entry")
        if self.algorithm.startswith("HS"):
            minimum_key_length = {"HS256": 32, "HS384": 48, "HS512": 64}[self.algorithm]
            if len(self.signing_key.encode("utf-8")) < minimum_key_length:
                raise ValueError("JWT HMAC signing key is too short")
            if keys[self.key_id] != self.signing_key:
                raise ValueError("Active HMAC verification key must match the signing key")
            if any(len(key.encode("utf-8")) < minimum_key_length for key in keys.values()):
                raise ValueError("JWT HMAC verification key is too short")
        else:
            from cryptography.hazmat.primitives import serialization

            try:
                serialization.load_pem_private_key(self.signing_key.encode("utf-8"), password=None)
                for public_key_pem in keys.values():
                    serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
            except (TypeError, ValueError) as exc:
                raise ValueError("JWT asymmetric keys must be valid PEM key material") from exc


def issue_access_token(
    policy: TokenPolicy,
    *,
    subject: str,
    scopes: tuple[str, ...],
    principal_type: str = "service",
    credential_id: UUID | None = None,
    now: datetime | None = None,
) -> str:
    """Issue a short-lived access token for an authorized service identity.

    The caller authorizes the subject and scopes before issuing the token.

    Args:
        policy: Signing configuration and claim constraints.
        subject: Service identifier in service-prefixed UUID form.
        scopes: Scopes to deduplicate and encode in the token.
        principal_type: Principal class, which must be service.
        credential_id: Persisted credential that authorized the token, if supplied.
        now: Optional timezone-aware issuance time for deterministic callers.

    Returns:
        A signed bearer token.

    Raises:
        ValueError: If the subject, principal class, scopes, or time are invalid.

    """
    if not subject or len(subject) > 255 or not subject.startswith("service:"):
        raise ValueError("Token subject must identify a service principal")
    try:
        UUID(subject.removeprefix("service:"))
    except ValueError as exc:
        raise ValueError("Service token subject must contain a UUID") from exc
    if principal_type != "service":
        raise ValueError("Only service identities may receive API access tokens")
    normalized_scopes = tuple(sorted(set(scopes)))
    if (
        not normalized_scopes
        or len(normalized_scopes) > 100
        or any(not _SCOPE_PATTERN.fullmatch(scope) for scope in normalized_scopes)
    ):
        raise ValueError("At least one valid resource:action scope is required")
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
        "principal_type": principal_type,
        "scope": " ".join(normalized_scopes),
    }
    if credential_id is not None:
        claims["credential_id"] = str(credential_id)
    return jwt.encode(
        claims,
        policy.signing_key,
        algorithm=policy.algorithm,
        headers={"kid": policy.key_id, "typ": "JWT"},
    )


def verify_access_token(policy: TokenPolicy, token: str) -> dict[str, Any]:
    """Verify the signature and required access-token claims.

    Callers still resolve the active service identity and enforce its authority.

    Args:
        policy: Verification keys, pinned algorithm, and claim constraints.
        token: Encoded bearer token to verify.

    Returns:
        The verified claim mapping.

    Raises:
        jwt.InvalidTokenError: If signature, key, timing, or claim validation fails.

    """
    header = jwt.get_unverified_header(token)
    key_id = header.get("kid")
    keys = policy.verification_keys or {policy.key_id: policy.verification_key}
    if not isinstance(key_id, str) or key_id not in keys:
        raise jwt.InvalidTokenError("Unknown signing key identifier")
    if header.get("alg") != policy.algorithm:
        raise jwt.InvalidAlgorithmError("Unexpected signing algorithm")
    claims = jwt.decode(
        token,
        keys[key_id],
        algorithms=[policy.algorithm],
        issuer=policy.issuer,
        audience=policy.audience,
        options={
            "require": ["iss", "aud", "sub", "iat", "nbf", "exp", "jti", "typ", "scope"],
        },
        leeway=0,
    )
    if (
        claims.get("typ") != "access"
        or not isinstance(claims.get("sub"), str)
        or not claims["sub"].startswith("service:")
        or not isinstance(claims.get("jti"), str)
        or not isinstance(claims.get("scope"), str)
        or claims.get("principal_type") != "service"
    ):
        raise jwt.InvalidTokenError("Invalid access-token claims")
    try:
        UUID(claims["sub"].removeprefix("service:"))
    except ValueError as exc:
        raise jwt.InvalidTokenError("Invalid service-token subject") from exc
    scopes = claims["scope"].split()
    if (
        not scopes
        or len(scopes) > 100
        or any(not _SCOPE_PATTERN.fullmatch(scope) for scope in scopes)
    ):
        raise jwt.InvalidTokenError("Invalid access-token scopes")
    issued_at = claims.get("iat")
    expires_at = claims.get("exp")
    if (
        not isinstance(issued_at, (int, float))
        or not isinstance(expires_at, (int, float))
        or expires_at <= issued_at
        or expires_at - issued_at > policy.max_access_ttl.total_seconds()
    ):
        raise jwt.InvalidTokenError("Access-token lifetime exceeds policy")
    return claims
