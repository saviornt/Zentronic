"""Platform task API using the task subsystem's application-service boundary."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.service_auth import resolve_service_principal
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
    """Submit a task under a human or service principal's explicit authority.

    Select bearer authentication when Authorization is present, otherwise require browser
    authentication, organization selection and CSRF. Commit submission and audit.

    Args:
        payload: Validated request body.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Human organization header; bearer requests use persisted identity
            scope.

    Returns:
        Stable task identifier and queue status.

    Raises:
        HTTPException: 400, 401, 403, 404 or 422 for missing scope, authentication,
            authorization, unavailable target or invalid input.

    """
    container = get_container(request)
    try:
        if request.headers.get("authorization"):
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
    return {"task_id": str(task.task_id), "status": task.status}


@router.get("/{task_id}")
async def get_task(
    task_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
) -> dict[str, object]:
    """Read task state through the owning subsystem application service.

    Authorize bearer or browser access within the principal's organization; omit payload and
    credentials.

    Args:
        task_id: Task identifier within the authenticated organization.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Human organization header; bearer requests use persisted identity
            scope.

    Returns:
        Task state, attempts, target, delegation, cancellation flag and timestamps.

    Raises:
        HTTPException: 400, 401, 403 or 404 for missing scope, authentication, authorization
            or unavailable task.

    """
    container = get_container(request)
    try:
        if request.headers.get("authorization"):
            async with session.begin():
                principal = await resolve_service_principal(
                    request, session, required_scope="task:read"
                )
                task = await container.task_submission.get_for_service(
                    session, principal, task_id=task_id
                )
        else:
            if organization_id is None:
                raise HTTPException(status_code=400, detail="Organization scope is required")
            context = await resolve_session(request, session)
            async with session.begin():
                task = await container.task_submission.get_for_human(
                    session,
                    Principal(context.user.id, organization_id),
                    task_id=task_id,
                )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {
        "task_id": str(task.task_id),
        "task_type": task.task_type,
        "status": task.status,
        "attempts": task.attempts,
        "max_attempts": task.max_attempts,
        "execution_target": task.execution_target,
        "delegated_scopes": list(task.delegated_scopes),
        "cancel_requested": task.cancel_requested,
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
    """Cancel work through the task subsystem's authorized application service.

    Authorize bearer or browser access with CSRF for browser requests; commit cancellation
    and audit.

    Args:
        task_id: Task identifier within the authenticated organization.
        request: Incoming request carrying authentication and correlation context.
        session: Request-scoped database session; the route owns transaction boundaries.
        organization_id: Human organization header; bearer requests use persisted identity
            scope.

    Returns:
        Task identifier and cancellation result.

    Raises:
        HTTPException: 400, 401, 403 or 404 for missing scope, authentication, authorization
            or unavailable cancellation.

    """
    container = get_container(request)
    try:
        if request.headers.get("authorization"):
            async with session.begin():
                principal = await resolve_service_principal(
                    request, session, required_scope="task:cancel"
                )
                result = await container.task_submission.cancel_for_service(
                    session, principal, task_id=task_id
                )
        else:
            if organization_id is None:
                raise HTTPException(status_code=400, detail="Organization scope is required")
            context = await resolve_session(request, session)
            require_csrf(request, context)
            async with session.begin():
                result = await container.task_submission.cancel_for_human(
                    session,
                    Principal(context.user.id, organization_id),
                    task_id=task_id,
                )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task_id": str(task_id), "status": result}
