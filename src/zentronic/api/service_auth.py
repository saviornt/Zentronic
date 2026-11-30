"""Bearer-token authentication for non-human service principals."""

from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import get_container
from zentronic.infrastructure.database.models_security import ServiceIdentity
from zentronic.infrastructure.security.tokens import verify_access_token


@dataclass(frozen=True, slots=True)
class ServicePrincipal:
    """Validated service identity and its short-lived delegated scopes."""

    service_identity_id: UUID
    organization_id: UUID
    scopes: frozenset[str]


async def resolve_service_principal(
    request: Request,
    session: AsyncSession,
    *,
    required_scope: str,
) -> ServicePrincipal:
    """Verify a scoped JWT and confirm its service principal remains active."""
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
        scopes = frozenset(claims["scope"].split())
    except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid service credentials") from exc
    if required_scope not in scopes:
        raise HTTPException(status_code=403, detail="Service scope is insufficient")
    identity = await session.scalar(
        select(ServiceIdentity).where(
            ServiceIdentity.id == service_identity_id,
            ServiceIdentity.is_active.is_(True),
            ServiceIdentity.revoked_at.is_(None),
        )
    )
    if identity is None:
        raise HTTPException(status_code=401, detail="Invalid service credentials")
    return ServicePrincipal(
        service_identity_id=identity.id,
        organization_id=identity.organization_id,
        scopes=scopes,
    )
