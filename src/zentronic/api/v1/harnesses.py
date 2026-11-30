"""Platform registry for external harness boundaries."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
)
from zentronic.infrastructure.database.models_security import HarnessIdentity
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/harnesses", tags=["harness registry"])


class HarnessCreateRequest(BaseModel):
    """Register a harness adapter without moving its internal orchestration to Zentronic."""

    name: str = Field(min_length=2, max_length=160)
    adapter_type: str = Field(min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9._-]+$")


@router.post("", status_code=status.HTTP_201_CREATED)
async def register_harness(
    payload: HarnessCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> dict[str, str]:
    """Register an external harness boundary within the current organization."""
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            await container.authorization.authorize(
                session, principal, action="create", resource_type="harness"
            )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        duplicate = await session.scalar(
            select(HarnessIdentity.id).where(
                HarnessIdentity.organization_id == organization_id,
                HarnessIdentity.name == payload.name,
                HarnessIdentity.revoked_at.is_(None),
            )
        )
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="Harness name already exists")
        harness = HarnessIdentity(
            organization_id=organization_id,
            name=payload.name,
            adapter_type=payload.adapter_type,
            created_by=context.user.id,
        )
        session.add(harness)
        await session.flush()
        await container.audit.record(
            session,
            action="harness.registered",
            outcome="success",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
    return {"harness_id": str(harness.id), "name": harness.name}


@router.get("")
async def list_harnesses(
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> list[dict[str, str]]:
    """List only harness registrations in the caller's organization."""
    container = get_container(request)
    context = await resolve_session(request, session)
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        try:
            await container.authorization.authorize(
                session, principal, action="read", resource_type="harness"
            )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        harnesses = list(
            (
                await session.scalars(
                    select(HarnessIdentity)
                    .where(
                        HarnessIdentity.organization_id == organization_id,
                        HarnessIdentity.revoked_at.is_(None),
                    )
                    .order_by(HarnessIdentity.name)
                )
            ).all()
        )
    return [
        {
            "harness_id": str(harness.id),
            "name": harness.name,
            "adapter_type": harness.adapter_type,
            "is_active": str(harness.is_active).lower(),
        }
        for harness in harnesses
    ]


@router.delete("/{harness_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_harness(
    harness_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID = Header(alias="X-Organization-ID"),
) -> None:
    """Revoke a harness registration and prevent new tasks targeting it."""
    container = get_container(request)
    context = await resolve_session(request, session)
    require_csrf(request, context)
    principal = Principal(context.user.id, organization_id)
    async with session.begin():
        harness = await session.scalar(
            select(HarnessIdentity)
            .where(
                HarnessIdentity.id == harness_id,
                HarnessIdentity.organization_id == organization_id,
                HarnessIdentity.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if harness is None:
            raise HTTPException(status_code=404, detail="Harness not found")
        try:
            await container.authorization.authorize(
                session,
                principal,
                action="revoke",
                resource_type="harness",
                resource_id=str(harness_id),
            )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        from datetime import UTC, datetime

        harness.is_active = False
        harness.revoked_at = datetime.now(UTC)
        await container.audit.record(
            session,
            action="harness.revoked",
            outcome="success",
            organization_id=organization_id,
            principal_id=context.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
