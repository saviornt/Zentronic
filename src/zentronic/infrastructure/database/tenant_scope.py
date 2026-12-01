"""Bind an authorized tenant to a PostgreSQL unit of work."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def bind_tenant_scope(session: AsyncSession, organization_id: UUID) -> None:
    """Set the tenant context for the caller's active top-level transaction.

    The caller must establish authority over the tenant before calling this
    function. PostgreSQL clears the transaction-local setting at the transaction
    boundary. A bound transaction may never switch to a different tenant.

    Args:
        session: Session with an active caller-owned transaction.
        organization_id: Tenant obtained from verified platform state.

    Raises:
        RuntimeError: If the transaction is absent, nested, or already bound
            to a different tenant.

    """
    if not session.in_transaction() or session.in_nested_transaction():
        raise RuntimeError("Tenant scope requires an active top-level transaction")
    tenant = str(organization_id)
    current = await session.scalar(
        text("SELECT nullif(pg_catalog.current_setting('zentronic.tenant_id', true), '')")
    )
    if current == tenant:
        return
    if current is not None:
        raise RuntimeError("Tenant scope cannot change during a transaction")
    await session.execute(
        text("SELECT pg_catalog.set_config('zentronic.tenant_id', :tenant_id, true)"),
        {"tenant_id": tenant},
    )
