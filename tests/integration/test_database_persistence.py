"""PostgreSQL acceptance for persistence across engine recreation."""

import os
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Organization


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Database persistence acceptance requires PostgreSQL",
)


@pytest.mark.asyncio
async def test_committed_data_survives_database_engine_recreation() -> None:
    """A committed record remains available after the process-owned engine is replaced."""
    organization_name = f"engine-restart-{uuid4()}"
    first_engine = create_database_engine(get_settings())
    first_factory = async_sessionmaker(first_engine, expire_on_commit=False, autoflush=False)
    try:
        async with first_factory() as session, session.begin():
            organization = Organization(name=organization_name)
            session.add(organization)
            await session.flush()
            organization_id = organization.id
    finally:
        await first_engine.dispose()

    second_engine = create_database_engine(get_settings())
    second_factory = async_sessionmaker(second_engine, expire_on_commit=False, autoflush=False)
    try:
        async with second_factory() as session:
            persisted = await session.get(Organization, organization_id)
            assert persisted is not None
            assert persisted.name == organization_name
    finally:
        await second_engine.dispose()
