"""Organization-scoped streaming artifact API."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_artifact(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
    artifact_name: str = Header(alias="X-Artifact-Name"),
) -> dict[str, str | int]:
    """Stream an artifact body into private storage and persist its version metadata."""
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
    """Append a new immutable artifact version from the streamed request body."""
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
    """Stream the latest artifact version after tenant and permission checks."""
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
    """Soft-delete an artifact after explicit authorization."""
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
