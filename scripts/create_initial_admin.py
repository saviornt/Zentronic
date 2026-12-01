"""Bootstrap the first local organization administrator in an empty database."""

import asyncio
import getpass
import os

from sqlalchemy import func, select

from zentronic.core.config import get_settings
from zentronic.infrastructure.database.engine import create_database_engine
from zentronic.infrastructure.database.models_identity import Membership, Organization, User
from zentronic.infrastructure.database.models_security import (
    MembershipRole,
    SecurityPermission,
    SecurityRole,
    SecurityRolePermission,
)
from zentronic.infrastructure.security.passwords import hash_password


async def main() -> None:
    """Bootstrap a local admin after migrations have been applied.

    Run only as a single operator-controlled bootstrap operation. Read the
    email and organization from environment variables, prompt for the password,
    and commit the account, membership and role in one transaction.

    Raises:
        SystemExit: If bootstrap input is invalid or an account already exists.
        ValueError: If the password exceeds the supported hashing length.
    """

    settings = get_settings()
    engine = create_database_engine(settings)
    try:
        from sqlalchemy.ext.asyncio import async_sessionmaker

        factory = async_sessionmaker(engine, expire_on_commit=False)
        email = os.environ.get("ZENTRONIC_INITIAL_ADMIN_EMAIL", "").strip().casefold()
        organization_name = os.environ.get("ZENTRONIC_INITIAL_ORGANIZATION", "Default").strip()
        password = getpass.getpass("Initial administrator password: ")
        if (
            len(email) > 320
            or "@" not in email
            or email.startswith("@")
            or email.endswith("@")
            or any(char.isspace() for char in email)
        ):
            raise SystemExit("Set a valid ZENTRONIC_INITIAL_ADMIN_EMAIL.")
        if not organization_name or len(organization_name) > 160:
            raise SystemExit("Initial organization name must contain 1 to 160 characters.")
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
            membership = Membership(
                organization_id=organization.id,
                user_id=user.id,
                role="admin",
            )
            session.add(membership)
            await session.flush()
            role = SecurityRole(
                organization_id=organization.id,
                name="organization-admin",
                description="Default organization administrator role",
                is_system=True,
            )
            session.add(role)
            await session.flush()
            permission_keys = (
                "secret:create",
                "secret:read",
                "secret:update",
                "secret:delete",
                "artifact:create",
                "artifact:read",
                "artifact:update",
                "artifact:delete",
                "task:submit",
                "task:read",
                "task:cancel",
                "outbox:read",
                "service_identity:create",
                "service_identity:read",
                "service_identity:rotate",
                "service_identity:revoke",
                "harness:create",
                "harness:read",
                "harness:revoke",
                "harness:execute",
            )
            for permission_key in permission_keys:
                permission = await session.scalar(
                    select(SecurityPermission).where(
                        SecurityPermission.permission_key == permission_key
                    )
                )
                if permission is None:
                    permission = SecurityPermission(
                        permission_key=permission_key,
                        description=f"Default administrator permission: {permission_key}",
                    )
                    session.add(permission)
                    await session.flush()
                session.add(
                    SecurityRolePermission(
                        role_id=role.id,
                        permission_id=permission.id,
                    )
                )
            session.add(MembershipRole(membership_id=membership.id, role_id=role.id))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
