"""Local identity and opaque session-token service primitives."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from zentronic.infrastructure.database.models_identity import AuthSession, User
from zentronic.infrastructure.security.passwords import hash_password, verify_password


class IdentityService:
    """Provide local account authentication without external identity services."""

    async def create_user(
        self, session: AsyncSession, *, email: str, password: str
    ) -> User:
        """Create a normalized local account; unique constraint prevents duplicates."""

        normalized = email.strip().casefold()
        if "@" not in normalized or len(normalized) > 320:
            raise ValueError("A valid email address is required")
        user = User(email=normalized, password_hash=hash_password(password))
        session.add(user)
        await session.flush()
        return user

    async def authenticate(
        self, session: AsyncSession, *, email: str, password: str
    ) -> tuple[User, str] | None:
        """Verify credentials and issue a high-entropy, digest-only session token."""

        user = await session.scalar(
            select(User).where(
                User.email == email.strip().casefold(),
                User.is_active.is_(True),
            )
        )
        if user is None or not verify_password(password, user.password_hash):
            return None
        raw_token = secrets.token_urlsafe(48)
        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        session.add(
            AuthSession(
                user_id=user.id,
                token_digest=digest,
                expires_at=datetime.now(UTC) + timedelta(hours=8),
            )
        )
        await session.flush()
        return user, raw_token

    async def revoke_session(self, session: AsyncSession, *, token: str) -> bool:
        """Revoke a session by token digest without persisting raw bearer tokens."""

        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        result = await session.execute(
            update(AuthSession)
            .where(
                AuthSession.token_digest == digest,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        return result.rowcount == 1

    async def resolve_session(
        self, session: AsyncSession, *, token: str
    ) -> User | None:
        """Resolve a live session and active user using a constant-size digest."""

        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        record = await session.scalar(
            select(AuthSession).where(
                AuthSession.token_digest == digest,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(UTC),
            )
        )
        if record is None:
            return None
        user = await session.get(User, record.user_id)
        return user if user is not None and user.is_active else None
