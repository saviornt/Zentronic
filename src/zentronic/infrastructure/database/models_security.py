"""Persisted authorization, MFA, and shared authentication-abuse state."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from zentronic.infrastructure.database.base import Base


class SecurityRole(Base):
    """Organization-scoped role; null organization denotes a platform role.

    Attributes:
        id: Role identifier.
        organization_id: Owning tenant, or None for a platform role.
        name: Role name.
        description: Human-readable role purpose.
        is_system: Whether this is a system-managed role.

    """

    __tablename__ = "security_roles"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_security_roles_organization_id_name"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SecurityPermission(Base):
    """Canonical permission key, such as workflow:execute.

    Attributes:
        id: Permission identifier.
        permission_key: Unique resource:action permission key.
        description: Human-readable permission purpose.

    """

    __tablename__ = "security_permissions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    permission_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")


class SecurityRolePermission(Base):
    """Many-to-many role permission assignment.

    Attributes:
        id: Assignment identifier.
        role_id: Assigned role.
        permission_id: Permission granted by the role.

    """

    __tablename__ = "security_role_permissions"
    __table_args__ = (
        UniqueConstraint(
            "role_id",
            "permission_id",
            name="uq_security_role_permissions_role_id_permission_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    role_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("security_roles.id", ondelete="CASCADE"), nullable=False
    )
    permission_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("security_permissions.id", ondelete="CASCADE"),
        nullable=False,
    )


class MembershipRole(Base):
    """Role assignment to a membership, scoped through its organization.

    Attributes:
        id: Assignment identifier.
        membership_id: Organization membership receiving the role.
        role_id: Assigned role identifier.

    """

    __tablename__ = "security_membership_roles"
    __table_args__ = (
        UniqueConstraint(
            "membership_id",
            "role_id",
            name="uq_security_membership_roles_membership_id_role_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    membership_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organization_memberships.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("security_roles.id", ondelete="CASCADE"), nullable=False
    )


class SubjectGrant(Base):
    """Explicit resource/action grant; application services evaluate contextual attributes.

    Attributes:
        id: Direct grant identifier.
        organization_id: Tenant in which the grant applies.
        subject_id: Human account receiving the grant.
        action: Permitted action.
        resource_type: Permitted resource category.
        resource_id: Optional restriction to one resource.
        expires_at: Optional expiry timestamp.
        revoked_at: Revocation timestamp, if revoked.
        created_at: Grant creation timestamp.

    """

    __tablename__ = "security_subject_grants"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(160), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(160))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MFAFactor(Base):
    """Encrypted TOTP material and replay-prevention watermark for a human user.

    Attributes:
        id: Factor identifier.
        user_id: Account owning the factor.
        factor_type: Factor type, normally totp.
        secret_ciphertext: Encrypted authenticator seed.
        confirmed_at: Confirmation timestamp, if confirmed.
        last_accepted_step: Latest accepted TOTP step for replay prevention.
        created_at: Factor creation timestamp.

    """

    __tablename__ = "identity_mfa_factors"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "factor_type", name="uq_identity_mfa_factors_user_id_factor_type"
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    factor_type: Mapped[str] = mapped_column(String(32), nullable=False, default="totp")
    secret_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_accepted_step: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MFARecoveryCode(Base):
    """Single-use recovery-code digest.

    Attributes:
        id: Recovery-code record identifier.
        user_id: Account owning the code.
        code_digest: Unique digest, not the plaintext recovery code.
        used_at: Consumption timestamp, if used.
        created_at: Record creation timestamp.

    """

    __tablename__ = "identity_mfa_recovery_codes"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    code_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuthenticationThrottle(Base):
    """Shared per-identifier throttle state; identifier is a keyed digest, never raw email.

    Attributes:
        identifier_digest: Keyed digest of the normalized throttle identifier.
        failures: Recorded failure count in the current window.
        window_started_at: Counting window start.
        locked_until: Lock expiration, if set.
        updated_at: Most recent recorded update.

    """

    __tablename__ = "identity_authentication_throttles"

    identifier_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PasswordResetToken(Base):
    """Single-use, expiring password-reset credential stored only as a digest.

    Attributes:
        id: Reset record identifier.
        user_id: Account owning the reset credential.
        token_digest: Unique digest of the reset token.
        expires_at: Reset token expiration.
        used_at: Consumption or invalidation timestamp.
        created_at: Record creation timestamp.

    """

    __tablename__ = "identity_password_reset_tokens"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TenantSecretKey(Base):
    """Wrapped tenant data-encryption key with retained historical identity."""

    __tablename__ = "platform_tenant_secret_keys"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_tenant_secret_key_id"),
        Index(
            "uq_tenant_secret_active_key",
            "organization_id",
            unique=True,
            postgresql_where=text("retired_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SecretRecord(Base):
    """Account-private encrypted secret metadata; plaintext is never persisted.

    Attributes:
        id: Secret identifier.
        organization_id: Owning tenant.
        name: Name unique within the owning account and organization.
        ciphertext: Encrypted secret material.
        tenant_key_id: Tenant data key ID, absent on historical legacy ciphertext.
        version: Record version advanced by updates or rotation.
        created_by: Creating account and current owner.
        created_at: Creation timestamp.
        updated_at: Most recent update timestamp.
        deleted_at: Soft-deletion timestamp, if deleted.

    """

    __tablename__ = "platform_secrets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "tenant_key_id"],
            ["platform_tenant_secret_keys.organization_id", "platform_tenant_secret_keys.id"],
            name="fk_secret_tenant_key",
        ),
        UniqueConstraint(
            "organization_id", "created_by", "name", name="uq_platform_secrets_account_name"
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    tenant_key_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ArtifactRecord(Base):
    """Organization-owned artifact identity and lifecycle metadata.

    Attributes:
        id: Artifact identifier.
        organization_id: Owning tenant.
        owner_id: Owning account.
        name: Artifact display name.
        created_at: Creation timestamp.
        deleted_at: Soft-deletion timestamp, if deleted.

    """

    __tablename__ = "platform_artifacts"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_platform_artifact_tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    owner_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ArtifactVersion(Base):
    """Immutable content metadata for one stored artifact version.

    Attributes:
        id: Version record identifier.
        artifact_id: Owning artifact.
        version_number: Sequence number unique within the artifact.
        storage_key: Unique physical storage identifier.
        sha256: Content digest.
        size_bytes: Stored content length in bytes.
        media_type: Recorded content type.
        created_at: Version creation timestamp.

    """

    __tablename__ = "platform_artifact_versions"
    __table_args__ = (
        UniqueConstraint(
            "artifact_id",
            "version_number",
            name="uq_platform_artifact_versions_artifact_version",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    artifact_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("platform_artifacts.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), unique=True, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    media_type: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ArtifactShare(Base):
    """Owner-approved, expiring access to a private artifact."""

    __tablename__ = "platform_artifact_shares"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "artifact_id"],
            ["platform_artifacts.organization_id", "platform_artifacts.id"],
            name="fk_artifact_share_tenant_artifact",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_artifact_share_tenant_member",
            ondelete="CASCADE",
        ),
        CheckConstraint("action IN ('read', 'update')", name="ck_artifact_share_action"),
        Index("ix_artifact_share_lookup", "organization_id", "artifact_id", "recipient_id"),
        Index("ix_artifact_share_recipient", "organization_id", "recipient_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    artifact_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    recipient_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    action: Mapped[str] = mapped_column(String(6), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ServiceIdentity(Base):
    """Organization-owned non-human principal with an independent lifecycle.

    Attributes:
        id: Service identity identifier.
        organization_id: Owning tenant.
        name: Name unique within the organization.
        created_by: Creating account.
        is_active: Whether the identity is enabled.
        created_at: Creation timestamp.
        revoked_at: Revocation timestamp, if revoked.

    """

    __tablename__ = "platform_service_identities"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_platform_service_org_name"),
        UniqueConstraint("organization_id", "id", name="uq_platform_service_org_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ServiceCredential(Base):
    """Digest-only client credential with an explicit scope set and expiry.

    Attributes:
        id: Credential record identifier.
        service_identity_id: Owning service identity.
        client_id: Unique client identifier.
        secret_digest: Digest of the confidential client secret.
        scopes: Delegated permission keys.
        expires_at: Credential expiration.
        revoked_at: Revocation timestamp, if revoked.
        last_used_at: Most recent successful exchange timestamp.
        created_at: Creation timestamp.

    """

    __tablename__ = "platform_service_credentials"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    service_identity_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("platform_service_identities.id", ondelete="CASCADE"),
        nullable=False,
    )
    client_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    secret_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HarnessIdentity(Base):
    """Registered harness boundary; internal harness orchestration remains external.

    Attributes:
        id: Harness registration identifier.
        organization_id: Owning tenant.
        name: Name unique within the organization.
        adapter_type: Registered adapter type identifier.
        created_by: Creating account.
        is_active: Whether the registration is enabled.
        created_at: Creation timestamp.
        revoked_at: Revocation timestamp, if revoked.

    """

    __tablename__ = "platform_harness_identities"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_platform_harness_organization_name"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    adapter_type: Mapped[str] = mapped_column(String(120), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
