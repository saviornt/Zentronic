"""Create the first local organization administrator exactly once."""

import asyncio
import getpass
import os

from sqlalchemy import func, select

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Membership, Organization, User
from zentronic.infrastructure.security.passwords import hash_password


async def main() -> None:
    """Bootstrap a local admin after migrations have been applied."""

    settings = get_settings()
    engine = create_database_engine(settings)
    try:
        from sqlalchemy.ext.asyncio import async_sessionmaker

        factory = async_sessionmaker(engine, expire_on_commit=False)
        email = os.environ.get("ZENTRONIC_INITIAL_ADMIN_EMAIL", "").strip().casefold()
        organization_name = os.environ.get("ZENTRONIC_INITIAL_ORGANIZATION", "Default")
        password = getpass.getpass("Initial administrator password: ")
        if len(password) < 12:
            raise SystemExit("Password must contain at least 12 characters.")
        async with factory() as session, session.begin():
            count = await session.scalar(select(func.count()).select_from(User))
            if count:
                raise SystemExit("An account already exists; bootstrap is disabled.")
            organization = Organization(name=organization_name)
            user = User(email=email, password_hash=hash_password(password))
            session.add_all([organization, user])
            await session.flush()
            session.add(
                Membership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role="admin",
                )
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
