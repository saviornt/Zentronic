"""Organization-scoped service identity administration."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/service-identities", tags=["service identities"])


class ServiceIdentityCreateRequest(BaseModel):
    """Create a machine principal with explicit delegated scopes."""

    name: str = Field(min_length=2, max_length=160)
    scopes: list[str] = Field(min_length=1, max_length=100)
    credential_lifetime_days: int = Field(default=90, ge=1, le=365)


class ServiceCredentialRotateRequest(BaseModel):
    """Rotate a service client's long-lived credential."""

    credential_lifetime_days: int = Field(default=90, ge=1, le=365)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_service_identity(
    payload: ServiceIdentityCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str | list[str]]:
    """Create a service principal and return its client secret once.

    Require browser authentication, CSRF, creation permission and requested scope
    permissions. Commit digest-only credential and audit.

    Args:
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Identity identifier, client identifier, one-time plaintext secret and normalized
        scopes.

    Raises:
        HTTPException: 401, 403, 422 or 503 for authentication, authorization, invalid input
            or unavailable signing.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    if container.token_policy is None:
        raise HTTPException(status_code=503, detail="Service token issuance is unavailable")
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            identity, client_id, client_secret = await container.service_identity.create(
                session,
                principal,
                name=payload.name,
                scopes=payload.scopes,
                credential_lifetime_days=payload.credential_lifetime_days,
            )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid service identity request") from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=503, detail="Service token issuance is unavailable"
            ) from exc
    return {
        "service_identity_id": str(identity.id),
        "client_id": client_id,
        "client_secret": client_secret,
        "scopes": sorted(set(payload.scopes)),
    }


@router.get("")
async def list_service_identities(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> list[dict[str, str | bool]]:
    """List service identities in the caller's organization without credentials.

    Require browser authentication and read permission; include revoked identities but no
    credentials.

    Args:
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Identity metadata and revocation status.

    Raises:
        HTTPException: 401 or 403 for authentication or authorization failure.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            identities = await container.service_identity.list_for_principal(session, principal)
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    return [
        {
            "service_identity_id": str(identity.service_identity_id),
            "name": identity.name,
            "is_active": identity.is_active,
            "created_at": identity.created_at.isoformat(),
            "revoked_at": identity.revoked_at.isoformat() if identity.revoked_at else "",
        }
        for identity in identities
    ]


@router.post("/{service_identity_id}/credentials/rotate")
async def rotate_service_credential(
    service_identity_id: UUID,
    payload: ServiceCredentialRotateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str]:
    """Revoke existing credentials and return the replacement secret once.

    Require browser authentication, CSRF and rotation permission. Commit replacement and old
    credential revocation; existing JWTs are not individually revoked.

    Args:
        service_identity_id: Organization service identity identifier.
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Replacement client identifier and plaintext secret.

    Raises:
        HTTPException: 401, 403, 404, 409 or 503 for authentication, authorization, missing
            identity, invalid rotation or unavailable signing.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    if container.token_policy is None:
        raise HTTPException(status_code=503, detail="Service token issuance is unavailable")
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            client_id, client_secret = await container.service_identity.rotate_credential(
                session,
                principal,
                service_identity_id=service_identity_id,
                credential_lifetime_days=payload.credential_lifetime_days,
            )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Service identity not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail="Credential could not be rotated") from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=503, detail="Service token issuance is unavailable"
            ) from exc
    return {"client_id": client_id, "client_secret": client_secret}


@router.delete("/{service_identity_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_service_identity(
    service_identity_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Revoke a service principal and all of its credentials.

    Require browser authentication, CSRF and revoke permission; commit identity and
    credential revocation.

    Args:
        service_identity_id: Organization service identity identifier.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Raises:
        HTTPException: 401, 403 or 404 for authentication, authorization or missing
            identity.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            await container.service_identity.revoke(
                session, principal, service_identity_id=service_identity_id
            )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Service identity not found") from exc
