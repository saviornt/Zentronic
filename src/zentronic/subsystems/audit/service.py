"""Tamper-evident security audit writer."""

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_identity import AuditEvent

_GENESIS_HASH = "0" * 64
_AUDIT_ADVISORY_LOCK_KEY = 0x5A454E54524F4E49


def _event_digest(
    *,
    event_id: UUID,
    organization_id: UUID | None,
    principal_id: UUID | None,
    action: str,
    outcome: str,
    request_id: str | None,
    detail: str | None,
    created_at: datetime,
    previous_hash: str,
) -> str:
    """Hash the complete immutable event envelope using canonical JSON."""
    payload = {
        "id": str(event_id),
        "organization_id": str(organization_id) if organization_id else None,
        "principal_id": str(principal_id) if principal_id else None,
        "action": action,
        "outcome": outcome,
        "request_id": request_id,
        "detail": detail,
        "created_at": created_at.isoformat(),
        "previous_hash": previous_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class AuditService:
    """Persist audit events in a global, transactionally serialized hash chain.

    Organization identifiers annotate events; they do not partition the chain.
    Independent signed checkpoints are needed to detect replacement or truncation
    of an otherwise internally consistent history.
    """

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
        """Add a tamper-evident audit record to the caller's business transaction.

        The caller retains transaction ownership. The event is flushed in the same
        transaction as the business operation so audit and business state commit or
        roll back together. A transaction-scoped PostgreSQL advisory lock serializes
        audit writers until the caller commits or rolls back. The application
        needs INSERT and access to the head reader; full ledger reads are privileged.

        Args:
            session: Active database session owned by the caller.
            action: Canonical audit action identifier.
            outcome: One of success, failure, or denied.
            organization_id: Optional organization associated with the event.
            principal_id: Optional human or service principal associated with the event.
            request_id: Optional request/correlation identifier.
            detail: Optional allow-listed, non-sensitive metadata.

        Returns:
            The persisted audit event, including its chain hashes.

        Raises:
            ValueError: If the action, outcome, or detail is outside the accepted format.
        """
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

        # Serialize writers until the caller commits or rolls back. This makes the
        # selected chain head stable across concurrent API and worker transactions.
        await session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": _AUDIT_ADVISORY_LOCK_KEY},
        )
        head = await session.execute(
            text("SELECT event_hash, created_at FROM public.zentronic_audit_chain_head()")
        )
        latest = head.one_or_none()
        previous_hash = latest.event_hash if latest is not None else _GENESIS_HASH
        created_at = datetime.now(UTC)
        if latest is not None and created_at <= latest.created_at:
            created_at = latest.created_at + timedelta(microseconds=1)

        event_id = uuid4()
        event_hash = _event_digest(
            event_id=event_id,
            organization_id=organization_id,
            principal_id=principal_id,
            action=action,
            outcome=outcome,
            request_id=request_id,
            detail=detail,
            created_at=created_at,
            previous_hash=previous_hash,
        )
        event = AuditEvent(
            id=event_id,
            organization_id=organization_id,
            principal_id=principal_id,
            action=action,
            outcome=outcome,
            request_id=request_id,
            detail=detail[:1000] if detail else None,
            previous_hash=previous_hash,
            event_hash=event_hash,
            created_at=created_at,
        )
        session.add(event)
        await session.flush()
        return event

    async def verify_integrity(self, session: AsyncSession) -> bool:
        """Verify the complete persisted chain from its genesis marker.

        This checks internal consistency across organizations, not completeness
        against an independently trusted signed checkpoint.

        Args:
            session: Active database session used to read the audit history.

        Returns:
            True when every previous-hash link and event digest is valid.
        """
        events = (
            await session.scalars(
                select(AuditEvent).order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
            )
        ).all()
        previous_hash = _GENESIS_HASH
        for event in events:
            if event.previous_hash != previous_hash:
                return False
            expected_hash = _event_digest(
                event_id=event.id,
                organization_id=event.organization_id,
                principal_id=event.principal_id,
                action=event.action,
                outcome=event.outcome,
                request_id=event.request_id,
                detail=event.detail,
                created_at=event.created_at,
                previous_hash=event.previous_hash,
            )
            if event.event_hash != expected_hash:
                return False
            previous_hash = event.event_hash
        return True
