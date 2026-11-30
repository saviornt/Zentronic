"""Short-lived service-token exchange endpoint."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.api.v1.auth import get_container, get_database_session
from fastapi import Request

router = APIRouter(prefix="/auth", tags=["service authentication"])


class ServiceTokenRequest(BaseModel):
    """Confidential client credentials; the secret is masked in model representations."""

    client_id: str = Field(min_length=1, max_length=80)
    client_secret: SecretStr = Field(min_length=32, max_length=128)


@router.post("/service-token")
async def exchange_service_credentials(
    payload: ServiceTokenRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_database_session),
) -> dict[str, str | int]:
    """Exchange a service client credential for a short-lived scoped bearer token."""
    container = get_container(request)
    if container.token_policy is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service token issuance is unavailable",
        )

    throttle_identifier = f"service:{payload.client_id}"
    issued: tuple[str, int] | None = None
    async with session.begin():
        if not await container.throttle.is_locked(
            session, identifier=throttle_identifier
        ):
            issued = await container.service_identity.issue_token(
                session,
                client_id=payload.client_id,
                client_secret=payload.client_secret.get_secret_value(),
            )
            if issued is None:
                await container.throttle.record_failure(
                    session, identifier=throttle_identifier
                )
            else:
                await container.throttle.clear(
                    session, identifier=throttle_identifier
                )

    if issued is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid service credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token, expires_in = issued
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": expires_in,
    }
