"""Bearer-token authentication for non-human service principals."""

from uuid import UUID

import jwt
from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import get_container
from zentronic.infrastructure.security.tokens import verify_access_token
from zentronic.subsystems.authorization.policy import ServicePrincipal


async def resolve_service_principal(
    request: Request,
    session: AsyncSession,
    *,
    required_scope: str,
) -> ServicePrincipal:
    """Verify a scoped JWT through the owning service-identity application service.

    Args:
        request: Incoming request containing the bearer credential.
        session: Caller-owned database session for active identity lookup.
        required_scope: Scope required for the protected operation.

    Returns:
        Active service principal resolved from persisted identity and token scopes.

    Raises:
        HTTPException: If token validation is unavailable, credentials are invalid,
            or the required scope is absent.

    """
    container = get_container(request)
    if container.token_policy is None:
        raise HTTPException(status_code=503, detail="Service token validation is unavailable")
    authorization = request.headers.get("authorization", "")
    scheme, separator, token = authorization.partition(" ")
    if scheme.casefold() != "bearer" or not separator or not token:
        raise HTTPException(status_code=401, detail="Service authentication required")
    try:
        claims = verify_access_token(container.token_policy, token)
        subject = claims["sub"]
        if not subject.startswith("service:"):
            raise jwt.InvalidTokenError("Invalid service subject")
        service_identity_id = UUID(subject.removeprefix("service:"))
        raw_credential_id = claims.get("credential_id")
        if not isinstance(raw_credential_id, str) or len(raw_credential_id) != 36:
            raise jwt.InvalidTokenError("Missing or invalid exchange credential")
        credential_id = UUID(raw_credential_id)
        scopes = frozenset(claims["scope"].split())
    except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid service credentials") from exc
    principal = await container.service_identity.resolve_active_principal(
        session,
        service_identity_id=service_identity_id,
        credential_id=credential_id,
        scopes=scopes,
    )
    if principal is None:
        raise HTTPException(status_code=401, detail="Invalid service credentials")
    if required_scope not in principal.scopes:
        raise HTTPException(status_code=403, detail="Service scope is insufficient")
    return principal
