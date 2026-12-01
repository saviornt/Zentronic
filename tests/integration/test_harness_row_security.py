"""PostgreSQL harness row policy coverage using a separate restricted login."""

import asyncio
import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.models_identity import Organization, User
from zentronic.infrastructure.database.models_security import HarnessIdentity
from zentronic.infrastructure.database.tenant_scope import bind_tenant_scope


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Restricted-role tests require a disposable PostgreSQL database",
)


@pytest.mark.asyncio
async def test_harness_row_security_isolated_across_role_connections() -> None:
    """Verify concurrent isolation, protected writes, and transaction-local cleanup."""
    admin_url = make_url(get_settings().database_url.get_secret_value())
    admin = create_async_engine(admin_url)
    role = f"zt_harness_test_{uuid4().hex}"
    role_password = uuid4().hex
    tenant_a, tenant_b, user_id = uuid4(), uuid4(), uuid4()
    row_a, row_b, inserted_id = uuid4(), uuid4(), uuid4()
    restricted_url = admin_url.set(username=role, password=role_password)
    restricted = create_async_engine(restricted_url, pool_size=1, max_overflow=0)
    second = create_async_engine(restricted_url, pool_size=1, max_overflow=0)
    first_factory = async_sessionmaker(restricted)
    second_factory = async_sessionmaker(second)

    initialized = False
    try:
        async with admin.begin() as connection:
            # Role and temporary password are generated hex strings.
            await connection.execute(
                text(
                    f"CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '{role_password}'"
                )
            )
            await connection.execute(
                text(f"GRANT SELECT, INSERT ON platform_harness_identities TO {role}")
            )
            await connection.execute(
                insert(Organization),
                [{"id": tenant_a, "name": str(tenant_a)}, {"id": tenant_b, "name": str(tenant_b)}],
            )
            await connection.execute(
                insert(User),
                {"id": user_id, "email": f"{user_id}@example.test", "password_hash": "fixture"},
            )
            await connection.execute(
                insert(HarnessIdentity),
                [
                    {
                        "id": row_id,
                        "name": str(row_id),
                        "organization_id": tenant,
                        "adapter_type": "test",
                        "created_by": user_id,
                    }
                    for row_id, tenant in ((row_a, tenant_a), (row_b, tenant_b))
                ],
            )

        initialized = True

        async def visible_rows(
            factory: async_sessionmaker[AsyncSession], tenant: UUID
        ) -> list[UUID]:
            async with factory.begin() as session:
                assert await session.scalar(text("SELECT current_user")) == role
                await bind_tenant_scope(session, tenant)
                return list(await session.scalars(select(HarnessIdentity.id)))

        assert await asyncio.gather(
            visible_rows(first_factory, tenant_a),
            visible_rows(second_factory, tenant_b),
        ) == [[row_a], [row_b]]

        async with first_factory.begin() as session:
            assert list(await session.scalars(select(HarnessIdentity.id))) == []
            await bind_tenant_scope(session, tenant_a)
            await bind_tenant_scope(session, tenant_a)
            with pytest.raises(RuntimeError, match="cannot change"):
                await bind_tenant_scope(session, tenant_b)
            await session.execute(
                insert(HarnessIdentity).values(
                    id=inserted_id,
                    organization_id=tenant_a,
                    name=str(inserted_id),
                    adapter_type="test",
                    created_by=user_id,
                )
            )

        async with first_factory() as session:
            async with session.begin():
                assert list(await session.scalars(select(HarnessIdentity.id))) == []
                await bind_tenant_scope(session, tenant_a)
                with pytest.raises(DBAPIError, match="row-level security"):
                    await session.execute(
                        insert(HarnessIdentity).values(
                            organization_id=tenant_b,
                            name=str(uuid4()),
                            adapter_type="test",
                            created_by=user_id,
                        )
                    )
                await session.rollback()

        async with first_factory.begin() as session:
            assert list(await session.scalars(select(HarnessIdentity.id))) == []
            with pytest.raises(DBAPIError, match="permission denied"):
                await session.execute(text("TRUNCATE platform_harness_identities"))
            await session.rollback()
    finally:
        await restricted.dispose()
        await second.dispose()
        try:
            if initialized:
                async with admin.begin() as connection:
                    await connection.execute(
                        delete(HarnessIdentity).where(
                            HarnessIdentity.organization_id.in_((tenant_a, tenant_b))
                        )
                    )
                    await connection.execute(
                        delete(Organization).where(Organization.id.in_((tenant_a, tenant_b)))
                    )
                    await connection.execute(delete(User).where(User.id == user_id))
                    await connection.execute(text(f"DROP OWNED BY {role}"))
                    await connection.execute(text(f"DROP ROLE {role}"))
        finally:
            await admin.dispose()
