"""Security audit writer."""

import re
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_identity import AuditEvent


class AuditService:
    """Persist minimal security-relevant audit events in the caller transaction."""

    async def record(
        self,
        session: AsyncSession,
        *,
        action: str,
        outcome: str,
        organization_id: UUID | None = None,
        principal_id: UUID | None = None,
        request_id: str | None = None,
        detail: str | None = None,
    ) -> AuditEvent:
        """Add audit record to the same transaction as the protected operation."""

        if re.fullmatch(r"[a-z][a-z0-9_.-]{0,159}", action) is None or outcome not in {
            "success",
            "failure",
            "denied",
        }:
            raise ValueError("Invalid audit action or outcome")
        if (
            detail is not None
            and re.fullmatch(
                r"(?:rotated_records|revoked_sessions)=[0-9]{1,10}",
                detail,
            )
            is None
        ):
            raise ValueError("Audit detail must use approved non-sensitive metadata")
        event = AuditEvent(
            action=action,
            outcome=outcome,
            organization_id=organization_id,
            principal_id=principal_id,
            request_id=request_id,
            detail=detail[:1000] if detail else None,
        )
        session.add(event)
        await session.flush()
        return event
