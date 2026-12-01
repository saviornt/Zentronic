"""Account-private streaming artifact API within an organization."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime, BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


class ArtifactShareRequest(BaseModel):
    """One expiring action the artifact owner grants to another tenant member."""

    recipient_id: UUID
    action: Literal["read", "update"]
    expires_at: AwareDatetime


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_artifact(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
    artifact_name: str = Header(alias="X-Artifact-Name"),
) -> dict[str, str | int]:
    """Stream an artifact body into private storage and persist its version metadata.

    Require browser authentication, CSRF and creation permission. Stream the body and
    attempt storage compensation if metadata commit fails.

    Args:
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.
        artifact_name: Display name from X-Artifact-Name.

    Returns:
        Artifact identifier, version, SHA-256 digest and byte count.

    Raises:
        HTTPException: 401, 403 or 413 for authentication, authorization or invalid input.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    storage_key: UUID | None = None
    try:
        async with session.begin():
            artifact, version = await container.artifact_service.create(
                session,
                principal,
                name=artifact_name,
                chunks=request.stream(),
                media_type=request.headers.get("content-type", "application/octet-stream").split(
                    ";"
                )[0],
            )
            storage_key = version.storage_key
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except ValueError as exc:
        if storage_key is not None:
            await container.storage.delete(str(storage_key))
        raise HTTPException(status_code=413, detail="Artifact could not be stored") from exc
    except BaseException:
        if storage_key is not None:
            await container.storage.delete(str(storage_key))
        raise
    return {
        "artifact_id": str(artifact.id),
        "version": version.version_number,
        "sha256": version.sha256,
        "size_bytes": version.size_bytes,
    }


@router.post("/{artifact_id}/versions", status_code=status.HTTP_201_CREATED)
async def add_artifact_version(
    artifact_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str | int]:
    """Append a new immutable artifact version from the streamed request body.

    Require browser authentication, CSRF and update permission. Append immutable content and
    compensate for metadata commit failure.

    Args:
        artifact_id: Artifact identifier within the organization.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Artifact identifier, new version, digest and byte count.

    Raises:
        HTTPException: 401, 403, 404 or 413 for authentication, authorization, missing
            artifact or invalid input.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    storage_key: UUID | None = None
    try:
        async with session.begin():
            version = await container.artifact_service.add_version(
                session,
                principal,
                artifact_id=artifact_id,
                chunks=request.stream(),
                media_type=request.headers.get("content-type", "application/octet-stream").split(
                    ";"
                )[0],
            )
            storage_key = version.storage_key
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Artifact not found") from exc
    except ValueError as exc:
        if storage_key is not None:
            await container.storage.delete(str(storage_key))
        raise HTTPException(status_code=413, detail="Artifact version could not be stored") from exc
    except BaseException:
        if storage_key is not None:
            await container.storage.delete(str(storage_key))
        raise
    return {
        "artifact_id": str(artifact_id),
        "version": version.version_number,
        "sha256": version.sha256,
        "size_bytes": version.size_bytes,
    }


@router.get("/{artifact_id}")
async def download_artifact(
    artifact_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> Response:
    """Stream the latest artifact version after tenant and permission checks.

    Commit authorized metadata lookup and audit before streaming bytes.

    Args:
        artifact_id: Artifact identifier within the organization.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Returns:
        Streaming attachment with length, digest ETag and private no-store headers.

    Raises:
        HTTPException: 401, 403 or 404 for authentication, authorization or missing
            artifact.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            artifact, version = await container.artifact_service.latest_version(
                session, principal, artifact_id=artifact_id
            )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Artifact not found") from exc
    return StreamingResponse(
        container.storage.get_stream(str(version.storage_key)),
        media_type="application/octet-stream",
        headers={
            "Content-Length": str(version.size_bytes),
            "Content-Disposition": f'attachment; filename="{artifact.id}"',
            "ETag": f'"{version.sha256}"',
            "X-Artifact-Version": str(version.version_number),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{artifact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_artifact(
    artifact_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Soft-delete an artifact after explicit authorization.

    Require browser authentication, CSRF and delete permission. Commit soft deletion without
    removing bytes.

    Args:
        artifact_id: Artifact identifier within the organization.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Organization selected by the X-Organization-ID header.

    Raises:
        HTTPException: 401, 403 or 404 for authentication, authorization or missing
            artifact.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            await container.artifact_service.delete(session, principal, artifact_id=artifact_id)
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Artifact not found") from exc


@router.post("/{artifact_id}/shares", status_code=status.HTTP_201_CREATED)
async def share_artifact(
    artifact_id: UUID,
    body: ArtifactShareRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, UUID]:
    """Grant expiring read or update access as the artifact owner.

    Args:
        artifact_id: Active artifact to share.
        body: Tenant member, specific action, and expiration.
        request: Authenticated browser request with CSRF proof.
        session: Database session for the share and its audit record.
        organization_id: Selected tenant.

    Returns:
        Identifier for revoking the share.

    Raises:
        HTTPException: If authorization or validation fails, or a target is unavailable.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    try:
        async with session.begin():
            share_id = await container.artifact_service.share(
                session,
                principal,
                artifact_id=artifact_id,
                recipient_id=body.recipient_id,
                action=body.action,
                expires_at=body.expires_at,
            )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Artifact or recipient not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"share_id": share_id}


@router.delete("/{artifact_id}/shares/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_artifact_share(
    artifact_id: UUID,
    share_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Revoke an artifact share as the artifact owner.

    Args:
        artifact_id: Active artifact owning the share.
        share_id: Share issued by the owner.
        request: Authenticated browser request with CSRF proof.
        session: Database session for revocation and its audit record.
        organization_id: Selected tenant.

    Raises:
        HTTPException: If authentication fails or the share is unavailable.

    """
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    try:
        async with session.begin():
            await container.artifact_service.revoke_share(
                session, principal, artifact_id=artifact_id, share_id=share_id
            )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Artifact share not found") from exc
