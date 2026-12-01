"""Bind authorized tenancy and account to a PostgreSQL unit of work."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class DatabaseScopeMismatch(RuntimeError):
    """A caller tried to replace an already bound transaction scope."""


async def _bind_local_scope(
    session: AsyncSession, *, organization_id: UUID, account_id: UUID | None = None
) -> None:
    if not session.in_transaction() or session.in_nested_transaction():
        raise RuntimeError("Tenant scope requires an active top-level transaction")
    current = (
        await session.execute(
            text(
                "SELECT nullif(pg_catalog.current_setting('zentronic.tenant_id', true), ''), "
                "nullif(pg_catalog.current_setting('zentronic.account_id', true), '')"
            )
        )
    ).one()
    tenant = str(organization_id)
    account = str(account_id) if account_id is not None else None
    if current[0] not in (None, tenant) or (
        account is not None and current[1] not in (None, account)
    ):
        raise DatabaseScopeMismatch("Tenant or account scope cannot change during a transaction")
    if current[0] is None:
        await session.execute(
            text("SELECT pg_catalog.set_config('zentronic.tenant_id', :tenant_id, true)"),
            {"tenant_id": tenant},
        )
    if account is not None and current[1] is None:
        await session.execute(
            text("SELECT pg_catalog.set_config('zentronic.account_id', :account_id, true)"),
            {"account_id": account},
        )


async def bind_tenant_scope(session: AsyncSession, organization_id: UUID) -> None:
    """Set the authorized tenant for the caller's active top-level transaction.

    PostgreSQL clears the transaction-local context when the transaction ends.

    Args:
        session: Session with an active caller-owned transaction.
        organization_id: Tenant obtained from verified platform state.

    Raises:
        DatabaseScopeMismatch: If a different tenant is already bound.
        RuntimeError: If the transaction is absent or nested.

    """
    await _bind_local_scope(session, organization_id=organization_id)


async def bind_account_scope(
    session: AsyncSession, *, organization_id: UUID, account_id: UUID
) -> None:
    """Bind an authenticated account and authorized tenant for private access.

    Args:
        session: Session with an active caller-owned transaction.
        organization_id: Tenant selected through an authorized membership.
        account_id: Authenticated account belonging to that membership.

    Raises:
        DatabaseScopeMismatch: If a different tenant or account is already bound.
        RuntimeError: If the transaction is absent or nested.

    """
    await _bind_local_scope(session, organization_id=organization_id, account_id=account_id)
