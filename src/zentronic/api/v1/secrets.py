"""Organization-scoped secret management API; secret values are never logged."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_security import SecretRecord

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/secrets", tags=["secrets"])


class SecretCreateRequest(BaseModel):
    """Create a named encrypted secret."""

    name: str = Field(min_length=1, max_length=160)
    value: SecretStr


class SecretUpdateRequest(BaseModel):
    """Replace the value of an existing encrypted secret."""

    value: SecretStr


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_secret(
    payload: SecretCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str | int]:
    """Create a secret after an explicit organization-scoped permission check."""
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    if container.secret_service is None:
        raise HTTPException(status_code=503, detail="Secret encryption is unavailable")
    principal = Principal(context.user.id, organization_id)
    denied = False
    record: SecretRecord | None = None
    async with session.begin():
        try:
            record = await container.secret_service.create(
                session,
                principal,
                name=payload.name,
                value=payload.value.get_secret_value().encode("utf-8"),
                request_id=getattr(request.state, "request_id", None),
            )
        except AuthorizationDenied:
            denied = True
        except ValueError as exc:
            raise HTTPException(status_code=409, detail="Secret could not be created") from exc
    if denied:
        raise HTTPException(status_code=403, detail="Operation not authorized")
    if record is None:
        raise HTTPException(status_code=500, detail="Secret creation did not complete")
    return {"secret_id": str(record.id), "name": record.name, "version": record.version}


@router.post("/{secret_id}/read")
async def read_secret(
    secret_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str | int]:
    """Return a secret value only after explicit authorization and CSRF validation."""
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    if container.secret_service is None:
        raise HTTPException(status_code=503, detail="Secret encryption is unavailable")
    principal = Principal(context.user.id, organization_id)
    denied = False
    not_found = False
    integrity_failed = False
    record: SecretRecord | None = None
    value: bytes | None = None
    async with session.begin():
        try:
            record, value = await container.secret_service.read(
                session,
                principal,
                secret_id=secret_id,
                request_id=getattr(request.state, "request_id", None),
            )
        except AuthorizationDenied:
            denied = True
        except KeyError:
            not_found = True
        except ValueError:
            integrity_failed = True
    if denied:
        raise HTTPException(status_code=403, detail="Operation not authorized")
    if not_found:
        raise HTTPException(status_code=404, detail="Secret not found")
    if integrity_failed:
        raise HTTPException(status_code=500, detail="Secret integrity check failed")
    if record is None or value is None:
        raise HTTPException(status_code=500, detail="Secret read did not complete")
    return {
        "secret_id": str(record.id),
        "name": record.name,
        "version": record.version,
        "value": value.decode("utf-8"),
    }


@router.put("/{secret_id}")
async def update_secret(
    secret_id: UUID,
    payload: SecretUpdateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str | int]:
    """Replace encrypted secret material after authorization."""
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    if container.secret_service is None:
        raise HTTPException(status_code=503, detail="Secret encryption is unavailable")
    principal = Principal(context.user.id, organization_id)
    denied = False
    not_found = False
    record: SecretRecord | None = None
    async with session.begin():
        try:
            record = await container.secret_service.update(
                session,
                principal,
                secret_id=secret_id,
                value=payload.value.get_secret_value().encode("utf-8"),
                request_id=getattr(request.state, "request_id", None),
            )
        except AuthorizationDenied:
            denied = True
        except KeyError:
            not_found = True
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid secret value") from exc
    if denied:
        raise HTTPException(status_code=403, detail="Operation not authorized")
    if not_found:
        raise HTTPException(status_code=404, detail="Secret not found")
    if record is None:
        raise HTTPException(status_code=500, detail="Secret update did not complete")
    return {"secret_id": str(record.id), "name": record.name, "version": record.version}


@router.delete("/{secret_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_secret(
    secret_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Soft-delete a secret after authorization."""
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    if container.secret_service is None:
        raise HTTPException(status_code=503, detail="Secret encryption is unavailable")
    principal = Principal(context.user.id, organization_id)
    denied = False
    not_found = False
    async with session.begin():
        try:
            await container.secret_service.delete(
                session,
                principal,
                secret_id=secret_id,
                request_id=getattr(request.state, "request_id", None),
            )
        except AuthorizationDenied:
            denied = True
        except KeyError:
            not_found = True
    if denied:
        raise HTTPException(status_code=403, detail="Operation not authorized")
    if not_found:
        raise HTTPException(status_code=404, detail="Secret not found")
