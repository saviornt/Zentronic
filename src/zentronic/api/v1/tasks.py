"""Platform task submission API for human and service principals."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.service_auth import resolve_service_principal
from zentronic.infrastructure.database.models import TaskRecord
from zentronic.infrastructure.tasks.postgres import PostgresTaskQueue
from zentronic.api.v1.auth import (
    get_container,
    get_database_session,
    require_csrf,
    resolve_session,
)
from zentronic.subsystems.authorization.policy import AuthorizationDenied, Principal

router = APIRouter(prefix="/tasks", tags=["platform tasks"])


class TaskSubmitRequest(BaseModel):
    """Durable task and explicit execution delegation request."""

    task_type: str = Field(min_length=1, max_length=160)
    payload: dict[str, object]
    execution_target: str = Field(default="platform", min_length=1, max_length=200)
    delegated_scopes: list[str] = Field(default_factory=list, max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=255)
    max_attempts: int = Field(default=5, ge=1, le=20)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def submit_task(
    payload: TaskSubmitRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
) -> dict[str, str]:
    """Submit a task under a human or service principal's explicit authority."""
    container = get_container(request)
    authorization_header = request.headers.get("authorization")
    try:
        if authorization_header:
            async with session.begin():
                service_principal = await resolve_service_principal(
                    request, session, required_scope="task:submit"
                )
                task = await container.task_submission.submit_for_service(
                    session,
                    service_principal,
                    task_type=payload.task_type,
                    payload=payload.payload,
                    execution_target=payload.execution_target,
                    delegated_scopes=payload.delegated_scopes,
                    idempotency_key=payload.idempotency_key,
                    max_attempts=payload.max_attempts,
                )
        else:
            if organization_id is None:
                raise HTTPException(status_code=400, detail="Organization scope is required")
            context = await resolve_session(request, session)
            require_csrf(request, context)
            async with session.begin():
                task = await container.task_submission.submit_for_human(
                    session,
                    Principal(context.user.id, organization_id),
                    task_type=payload.task_type,
                    payload=payload.payload,
                    execution_target=payload.execution_target,
                    delegated_scopes=payload.delegated_scopes,
                    idempotency_key=payload.idempotency_key,
                    max_attempts=payload.max_attempts,
                )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Execution target not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid task submission") from exc
    return {"task_id": str(task.id), "status": task.status}


@router.get("/{task_id}")
async def get_task(
    task_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
) -> dict[str, object]:
    """Read task state only within the authenticated principal's organization."""
    container = get_container(request)
    if request.headers.get("authorization"):
        async with session.begin():
            principal = await resolve_service_principal(
                request, session, required_scope="task:read"
            )
            scoped_organization_id = principal.organization_id
            task = await session.scalar(
                select(TaskRecord).where(
                    TaskRecord.id == task_id,
                    TaskRecord.organization_id == scoped_organization_id,
                )
            )
    else:
        if organization_id is None:
            raise HTTPException(status_code=400, detail="Organization scope is required")
        context = await resolve_session(request, session)
        async with session.begin():
            try:
                await container.authorization.authorize(
                    session,
                    Principal(context.user.id, organization_id),
                    action="read",
                    resource_type="task",
                    resource_id=str(task_id),
                )
            except AuthorizationDenied as exc:
                raise HTTPException(status_code=403, detail="Operation not authorized") from exc
            task = await session.scalar(
                select(TaskRecord).where(
                    TaskRecord.id == task_id,
                    TaskRecord.organization_id == organization_id,
                )
            )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {
        "task_id": str(task.id),
        "task_type": task.task_type,
        "status": task.status,
        "attempts": task.attempts,
        "max_attempts": task.max_attempts,
        "execution_target": task.execution_target,
        "delegated_scopes": list(task.delegated_scopes),
        "cancel_requested": task.cancel_requested_at is not None,
        "created_at": task.created_at.isoformat(),
        "available_at": task.available_at.isoformat(),
    }


@router.post("/{task_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
async def cancel_task(
    task_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
) -> dict[str, str]:
    """Cancel pending work or request cooperative cancellation of a leased task."""
    container = get_container(request)
    if request.headers.get("authorization"):
        async with session.begin():
            service_principal = await resolve_service_principal(
                request, session, required_scope="task:cancel"
            )
            task_org_id = service_principal.organization_id
            result = await PostgresTaskQueue().request_cancel(
                session, task_id=task_id, organization_id=task_org_id
            )
            if result is not None:
                await container.audit.record(
                    session,
                    action="task.cancel_requested",
                    outcome="success",
                    organization_id=task_org_id,
                    principal_id=service_principal.service_identity_id,
                )
    else:
        if organization_id is None:
            raise HTTPException(status_code=400, detail="Organization scope is required")
        context = await resolve_session(request, session)
        require_csrf(request, context)
        async with session.begin():
            human_principal = Principal(context.user.id, organization_id)
            try:
                await container.authorization.authorize(
                    session,
                    human_principal,
                    action="cancel",
                    resource_type="task",
                    resource_id=str(task_id),
                )
            except AuthorizationDenied as exc:
                raise HTTPException(status_code=403, detail="Operation not authorized") from exc
            result = await PostgresTaskQueue().request_cancel(
                session, task_id=task_id, organization_id=organization_id
            )
            if result is not None:
                await container.audit.record(
                    session,
                    action="task.cancel_requested",
                    outcome="success",
                    organization_id=organization_id,
                    principal_id=context.user.id,
                )
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task_id": str(task_id), "status": result}
