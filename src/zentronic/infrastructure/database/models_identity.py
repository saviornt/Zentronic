"""Initial identity and security audit persistence models."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from zentronic.infrastructure.database.base import Base


class Organization(Base):
    """Logical ownership boundary for platform resources.

    Attributes:
        id: Organization identifier used for resource scoping.
        name: Organization display name.
        created_at: Record creation timestamp.

    """

    __tablename__ = "organizations"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class User(Base):
    """Local human identity; password hashes only, never plaintext credentials.

    Attributes:
        id: Human account identifier.
        email: Unique registered email address.
        password_hash: Encoded password hash; never expose in API projections.
        is_active: Whether the account is enabled.
        created_at: Account creation timestamp.

    """

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Membership(Base):
    """Organization membership with an explicit coarse-grained role.

    Membership alone does not confer all resource permissions. The authorization
    subsystem evaluates assigned roles and direct grants separately.

    Attributes:
        id: Membership identifier.
        organization_id: Organization joined by the account.
        user_id: Member account identifier.
        role: Coarse-grained membership role.

    """

    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_membership_org_user"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")


class AuthSession(Base):
    """Revocable, expiring opaque session-token digest.

    Attributes:
        id: Session record identifier.
        user_id: Account owning the session.
        token_digest: Digest of the opaque bearer token.
        expires_at: Absolute session expiration.
        idle_expires_at: Inactivity expiration, when recorded.
        last_seen_at: Latest recorded session use.
        csrf_digest: Digest of the session-bound CSRF secret.
        mfa_verified: Whether the session satisfies MFA assurance.
        revoked_at: Revocation timestamp, if revoked.
        created_at: Session creation timestamp.

    """

    __tablename__ = "authentication_sessions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idle_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    csrf_digest: Mapped[str | None] = mapped_column(String(64))
    mfa_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditEvent(Base):
    """Append-oriented security audit record with minimal sensitive context.

    The audit service maintains the hash chain. Optional organization and
    principal identifiers are retained as audit context, not foreign keys.

    Attributes:
        id: Audit event identifier.
        organization_id: Optional tenant context.
        principal_id: Optional acting principal identifier.
        action: Canonical audited operation.
        outcome: Recorded operation result.
        request_id: Optional request correlation identifier.
        detail: Optional sanitized audit detail.
        previous_hash: Previous event hash or genesis marker.
        event_hash: Unique digest of the canonical event.
        created_at: Event creation timestamp.

    """

    __tablename__ = "security_audit_events"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    principal_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(160), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[str | None] = mapped_column(Text)
    previous_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
