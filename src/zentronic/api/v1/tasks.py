"""Platform task submission API for human and service principals."""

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
    """Durable platform task and explicit execution delegation request."""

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
    """Submit a task as a human or service without inheriting harness authority."""
    container = get_container(request)
    authorization = request.headers.get("authorization")
    async with session.begin():
        try:
            if authorization:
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
                task = await container.task_submission.submit_for_human(
                    session,
                    Principal(context.user.id, organization_id),
                    task_type=payload.task_type,
                    payload=payload.payload,
                    execution_target=payload.execution_target,
                    delegated_scopes=payload.delegated_scopes,
                    idempotency_key=payload.idempotency_key,
                )
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="Operation not authorized") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Execution target not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid task submission") from exc
    return {"task_id": str(task.id), "status": task.status}@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def submit_task(
    payload: TaskSubmitRequest,
    request: Request,
    session: AsyncSession = Depends(get_database_session),
    organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
) -> dict[str, str]:
    """Submit a task as a human or service without inheriting harness authority."""
    container = get_container(request)
    authorization = request.headers.get("authorization")
    try:
        if authorization:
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
                )
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="Operation not authorized") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Execution target not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid task submission") from exc
    return {"task_id": str(task.id), "status": task.status}
