"""Exercise private-account vault row policies under a restricted database login."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.models_identity import Organization, User
from zentronic.infrastructure.database.models_security import SecretRecord
from zentronic.infrastructure.database.tenant_scope import bind_account_scope, bind_tenant_scope

pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Vault row-level security requires disposable PostgreSQL",
)


@pytest.mark.asyncio
async def test_vault_rows_require_matching_tenant_and_account() -> None:
    """A runtime login cannot enumerate or write another account's vault rows."""
    url = make_url(get_settings().database_url.get_secret_value())
    admin = create_async_engine(url)
    role = f"zt_vault_test_{uuid4().hex}"
    password = uuid4().hex
    restricted = create_async_engine(url.set(username=role, password=password), pool_size=1)
    fixture_ready = False
    tenant_a, tenant_b = uuid4(), uuid4()
    owner, peer = uuid4(), uuid4()
    try:
        async with admin.begin() as conn:
            await conn.execute(
                text(
                    f"CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"NOINHERIT PASSWORD '{password}'"
                )
            )
            await conn.execute(text(f"GRANT SELECT, INSERT ON platform_secrets TO {role}"))
            await conn.execute(
                insert(Organization),
                [{"id": i, "name": str(i)} for i in (tenant_a, tenant_b)],
            )
            await conn.execute(
                insert(User),
                [
                    {"id": i, "email": f"{i}@example.test", "password_hash": "fixture"}
                    for i in (owner, peer)
                ],
            )
            await conn.execute(
                insert(SecretRecord),
                [
                    {
                        "organization_id": tenant,
                        "created_by": account,
                        "name": name,
                        "ciphertext": b"fixture",
                    }
                    for tenant, account, name in (
                        (tenant_a, owner, "owner"),
                        (tenant_a, peer, "peer"),
                        (tenant_b, owner, "foreign-tenant"),
                    )
                ],
            )
        fixture_ready = True
        factory = async_sessionmaker(restricted)
        async with factory.begin() as session:
            assert await session.scalar(text("SELECT current_user")) == role
            assert list(await session.scalars(select(SecretRecord.name))) == []
            await bind_tenant_scope(session, tenant_a)
            assert list(await session.scalars(select(SecretRecord.name))) == []
            await bind_account_scope(session, organization_id=tenant_a, account_id=owner)
            assert list(await session.scalars(select(SecretRecord.name))) == ["owner"]

        async with factory.begin() as session:
            assert list(await session.scalars(select(SecretRecord.name))) == []
            await bind_account_scope(session, organization_id=tenant_a, account_id=peer)
            assert list(await session.scalars(select(SecretRecord.name))) == ["peer"]
            with pytest.raises(DBAPIError, match="row-level security"):
                await session.execute(
                    insert(SecretRecord).values(
                        organization_id=tenant_a,
                        created_by=owner,
                        name="wrong-owner",
                        ciphertext=b"fixture",
                    )
                )
            await session.rollback()

        async with factory.begin() as session:
            assert list(await session.scalars(select(SecretRecord.name))) == []
            await bind_account_scope(session, organization_id=tenant_b, account_id=owner)
            assert list(await session.scalars(select(SecretRecord.name))) == ["foreign-tenant"]
    finally:
        await restricted.dispose()
        try:
            if fixture_ready:
                async with admin.begin() as conn:
                    await conn.execute(
                        delete(Organization).where(Organization.id.in_((tenant_a, tenant_b)))
                    )
                    await conn.execute(delete(User).where(User.id.in_((owner, peer))))
                    await conn.execute(text(f"DROP OWNED BY {role}"))
                    await conn.execute(text(f"DROP ROLE {role}"))
        finally:
            await admin.dispose()
