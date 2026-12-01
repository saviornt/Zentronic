"""PostgreSQL acceptance tests for tenant-scoped secrets and artifact storage."""

import base64
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.infrastructure.database.models_identity import AuditEvent, Membership, Organization
from zentronic.infrastructure.database.models_security import SecretRecord, SubjectGrant
from zentronic.infrastructure.secrets.local import LocalEncryptedSecrets
from zentronic.subsystems.secrets.service import SecretService
from zentronic.subsystems.secrets.tenant_keys import TenantSecretKeys
from zentronic.subsystems.authorization.policy import Principal


pytestmark = pytest.mark.skipif(
    not os.environ.get("ZENTRONIC_DATABASE_URL"),
    reason="Secrets and artifact acceptance tests require PostgreSQL",
)


async def _chunks(*values: bytes):
    for value in values:
        yield value


@pytest.mark.asyncio
async def test_secret_and_artifact_lifecycle_is_encrypted_and_tenant_scoped(tmp_path) -> None:
    """Exercise authorization, ciphertext persistence, versioning, and cross-tenant denial."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        container = app.state.container
        assert container.secret_service is not None
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"storage-acceptance-{uuid4()}")
            other_organization = Organization(name=f"storage-other-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=f"storage-user-{uuid4()}@example.test",
                password="Correct-Horse-Battery-Staple-2026!",
            )
            session.add_all([organization, other_organization])
            await session.flush()
            membership = Membership(organization_id=organization.id, user_id=user.id, role="member")
            other_membership = Membership(
                organization_id=other_organization.id,
                user_id=user.id,
                role="member",
            )
            session.add_all([membership, other_membership])
            for resource_type, actions in {
                "secret": ("create", "read", "update", "delete"),
                "artifact": ("create", "read", "update", "delete"),
            }.items():
                session.add_all(
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=user.id,
                        action=action,
                        resource_type=resource_type,
                    )
                    for action in actions
                )
            await session.flush()

            principal = Principal(user.id, organization.id)
            other_principal = Principal(user.id, other_organization.id)

            secret = await container.secret_service.create(
                session,
                principal,
                name="provider-api-key",
                value=b"secret-value-not-stored-in-plaintext",
            )
            persisted_secret = await session.scalar(
                select(SecretRecord).where(SecretRecord.id == secret.id)
            )
            assert persisted_secret is not None
            assert b"secret-value-not-stored-in-plaintext" not in persisted_secret.ciphertext

            secret_record, secret_value = await container.secret_service.read(
                session, principal, secret_id=secret.id
            )
            assert secret_record.version == 1
            assert secret_value == b"secret-value-not-stored-in-plaintext"
            with pytest.raises(KeyError):
                await container.secret_service.read(session, other_principal, secret_id=secret.id)
            denied_secret_audit = await session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.action == "secret.read",
                    AuditEvent.outcome == "denied",
                    AuditEvent.organization_id == other_organization.id,
                    AuditEvent.principal_id == user.id,
                )
            )
            assert denied_secret_audit is not None

            updated_secret = await container.secret_service.update(
                session,
                principal,
                secret_id=secret.id,
                value=b"rotated-secret-value",
            )
            assert updated_secret.version == 2

            old_key = settings.secrets_master_key.get_secret_value()
            new_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
            rotated_encryption = LocalEncryptedSecrets(
                new_key,
                key_id="v2",
                decryption_keys={settings.secrets_master_key_id: old_key},
            )
            rotated_service = SecretService(
                rotated_encryption,
                container.authorization,
                container.audit,
            )
            rotated_count, _ = await rotated_service.rotate_encryption_batch(
                session, organization_id=organization.id, limit=100
            )
            assert rotated_count >= 1
            persisted_updated_secret = await session.scalar(
                select(SecretRecord).where(SecretRecord.id == updated_secret.id)
            )
            assert persisted_updated_secret is not None
            assert persisted_updated_secret.tenant_key_id is not None
            keys = TenantSecretKeys(rotated_encryption)
            tenant_key = await keys.get(
                session, organization.id, persisted_updated_secret.tenant_key_id
            )
            assert rotated_encryption.ciphertext_key_id(tenant_key.wrapped_key) == "v2"
            assert (
                keys.cipher(tenant_key).ciphertext_key_id(persisted_updated_secret.ciphertext)
                == tenant_key.id.hex
            )
            with pytest.raises(ValueError, match="Tenant key is unavailable"):
                await keys.get(session, other_organization.id, tenant_key.id)
            _, rotated_value = await rotated_service.read(session, principal, secret_id=secret.id)
            assert rotated_value == b"rotated-secret-value"
            replacement_id = await rotated_service.activate_tenant_secret_key(
                session, organization_id=organization.id
            )
            assert replacement_id != tenant_key.id
            _, historical_value = await rotated_service.read(
                session, principal, secret_id=secret.id
            )
            assert historical_value == rotated_value
            migrated_count, _ = await rotated_service.rotate_encryption_batch(
                session, organization_id=organization.id, limit=100
            )
            assert migrated_count == 1
            assert persisted_updated_secret.tenant_key_id == replacement_id
            _, migrated_value = await rotated_service.read(session, principal, secret_id=secret.id)
            assert migrated_value == historical_value
            rotation_audit = await session.scalar(
                select(AuditEvent.id).where(AuditEvent.action == "secret.encryption_key_rotated")
            )
            assert rotation_audit is not None

            await container.secret_service.delete(session, principal, secret_id=secret.id)
            deleted_secret = await session.scalar(
                select(SecretRecord).where(SecretRecord.id == secret.id)
            )
            assert deleted_secret is not None
            assert deleted_secret.deleted_at is not None
            assert deleted_secret.ciphertext == b""

            secret_audit_actions = set(
                (
                    await session.scalars(
                        select(AuditEvent.action).where(
                            AuditEvent.organization_id == organization.id,
                            AuditEvent.principal_id == user.id,
                            AuditEvent.action.in_(
                                (
                                    "secret.created",
                                    "secret.read",
                                    "secret.updated",
                                    "secret.deleted",
                                )
                            ),
                        )
                    )
                ).all()
            )
            assert secret_audit_actions == {
                "secret.created",
                "secret.read",
                "secret.updated",
                "secret.deleted",
            }

            artifact, first_version = await container.artifact_service.create(
                session,
                principal,
                name="acceptance-artifact.bin",
                chunks=_chunks(b"first-", b"version"),
                media_type="application/octet-stream",
            )
            assert first_version.version_number == 1
            assert first_version.size_bytes == len(b"first-version")
            first_content = b"".join(
                [
                    chunk
                    async for chunk in container.storage.get_stream(str(first_version.storage_key))
                ]
            )
            assert first_content == b"first-version"

            second_version = await container.artifact_service.add_version(
                session,
                principal,
                artifact_id=artifact.id,
                chunks=_chunks(b"second-version"),
                media_type="application/octet-stream",
            )
            assert second_version.version_number == 2
            latest_artifact, latest_version = await container.artifact_service.latest_version(
                session, principal, artifact_id=artifact.id
            )
            assert latest_artifact.id == artifact.id
            assert latest_version.id == second_version.id
            second_content = b"".join(
                [
                    chunk
                    async for chunk in container.storage.get_stream(str(second_version.storage_key))
                ]
            )
            assert second_content == b"second-version"

            with pytest.raises(KeyError):
                await container.artifact_service.latest_version(
                    session, other_principal, artifact_id=artifact.id
                )

            await container.artifact_service.delete(session, principal, artifact_id=artifact.id)
            assert await container.storage.exists(str(first_version.storage_key))
            assert await container.storage.exists(str(second_version.storage_key))
            purged = await container.artifact_service.purge_deleted(
                session,
                deleted_before=datetime.now(UTC) + timedelta(seconds=1),
                limit=100,
            )
            assert purged >= 1
            assert not await container.storage.exists(str(first_version.storage_key))
            assert not await container.storage.exists(str(second_version.storage_key))
            with pytest.raises(KeyError):
                await container.artifact_service.latest_version(
                    session, principal, artifact_id=artifact.id
                )

            artifact_audit_actions = set(
                (
                    await session.scalars(
                        select(AuditEvent.action).where(
                            AuditEvent.organization_id == organization.id,
                            AuditEvent.principal_id == user.id,
                            AuditEvent.action.in_(
                                (
                                    "artifact.created",
                                    "artifact.version_created",
                                    "artifact.read",
                                    "artifact.deleted",
                                )
                            ),
                        )
                    )
                ).all()
            )
            assert artifact_audit_actions == {
                "artifact.created",
                "artifact.version_created",
                "artifact.read",
                "artifact.deleted",
            }
            purge_audit = await session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.action == "artifact.purged",
                    AuditEvent.organization_id == organization.id,
                    AuditEvent.principal_id.is_(None),
                )
            )
            assert purge_audit is not None
            audit_events = list(
                (
                    await session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.organization_id == organization.id,
                            AuditEvent.principal_id == user.id,
                        )
                    )
                ).all()
            )
            for event in audit_events:
                detail = event.detail or ""
                assert "secret-value-not-stored-in-plaintext" not in detail
                assert "rotated-secret-value" not in detail
                assert "first-version" not in detail
                assert "second-version" not in detail


@pytest.mark.asyncio
async def test_cross_tenant_secret_api_denial_is_audited_after_http_response(tmp_path) -> None:
    """A hidden cross-tenant secret remains unavailable and its denial is committed."""
    settings = Settings(
        environment="test",
        database_url=SecretStr(os.environ["ZENTRONIC_DATABASE_URL"]),
        storage_root=str(tmp_path),
        secrets_master_key=SecretStr(
            base64.urlsafe_b64encode(b"zentronic-test-encryption-key!!!").decode("ascii")
        ),
        auth_throttle_key=SecretStr("test-throttle-key-with-more-than-32-bytes"),
        metrics_enabled=False,
    )
    app = create_app(settings)
    password = "Correct-Horse-Battery-Staple-2026!"  # noqa: S105 - deterministic test credential

    async with app.router.lifespan_context(app):
        container = app.state.container
        assert container.secret_service is not None
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"secret-api-owner-{uuid4()}")
            other_organization = Organization(name=f"secret-api-foreign-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=f"secret-api-user-{uuid4()}@example.test",
                password=password,
            )
            session.add_all((organization, other_organization))
            await session.flush()
            session.add_all(
                (
                    Membership(
                        organization_id=organization.id,
                        user_id=user.id,
                        role="member",
                    ),
                    Membership(
                        organization_id=other_organization.id,
                        user_id=user.id,
                        role="member",
                    ),
                    SubjectGrant(
                        organization_id=organization.id,
                        subject_id=user.id,
                        action="create",
                        resource_type="secret",
                    ),
                )
            )
            await session.flush()
            secret = await container.secret_service.create(
                session,
                Principal(user.id, organization.id),
                name="tenant-owned-secret",
                value=b"tenant-secret-value",
            )
            secret_id = secret.id
            user_email = user.email
            foreign_organization_id = other_organization.id
            principal_id = user.id

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://zentronic.test",
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": user_email, "password": password},
            )
            assert login.status_code == 200
            csrf = client.cookies.get("zentronic_csrf")
            assert csrf is not None
            denied = await client.post(
                f"/api/v1/secrets/{secret_id}/read",
                headers={
                    "X-Organization-ID": str(foreign_organization_id),
                    "X-CSRF-Token": csrf,
                },
            )
            assert denied.status_code == 404

        async with container.session_factory() as session:
            event = await session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.action == "secret.read",
                    AuditEvent.outcome == "denied",
                    AuditEvent.organization_id == foreign_organization_id,
                    AuditEvent.principal_id == principal_id,
                    AuditEvent.request_id == denied.headers["X-Request-ID"],
                )
            )
            assert event is not None


@pytest.mark.asyncio
async def test_historical_secret_key_restore_and_reencrypt(tmp_path) -> None:
    """A restored historical key recovers persisted data before safe v2 re-encryption."""
    database_url = SecretStr(os.environ["ZENTRONIC_DATABASE_URL"])
    old_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    new_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    throttle_key = SecretStr("test-throttle-key-with-more-than-32-bytes")

    def settings(
        master_key: str,
        key_id: str,
        decryption_keys: dict[str, SecretStr] | None = None,
    ) -> Settings:
        return Settings(
            environment="test",
            database_url=database_url,
            storage_root=str(tmp_path),
            secrets_master_key=SecretStr(master_key),
            secrets_master_key_id=key_id,
            secrets_decryption_keys=decryption_keys or {},
            auth_throttle_key=throttle_key,
            metrics_enabled=False,
        )

    original_value = b"recoverable-secret-value"
    secret_id = None
    principal = None
    original_ciphertext = None

    original_app = create_app(settings(old_key, "v1"))
    async with original_app.router.lifespan_context(original_app):
        container = original_app.state.container
        assert container.secret_service is not None
        async with container.session_factory() as session, session.begin():
            organization = Organization(name=f"key-recovery-{uuid4()}")
            user = await container.identity.create_user(
                session,
                email=f"key-recovery-{uuid4()}@example.test",
                password="Correct-Horse-Battery-Staple-2026!",
            )
            session.add(organization)
            await session.flush()
            session.add(
                Membership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role="member",
                )
            )
            session.add_all(
                SubjectGrant(
                    organization_id=organization.id,
                    subject_id=user.id,
                    action=action,
                    resource_type="secret",
                )
                for action in ("create", "read", "update")
            )
            await session.flush()
            principal = Principal(user.id, organization.id)
            secret = await container.secret_service.create(
                session,
                principal,
                name="recovery-test-secret",
                value=original_value,
            )
            secret_id = secret.id
            persisted = await session.scalar(
                select(SecretRecord).where(SecretRecord.id == secret_id)
            )
            assert persisted is not None
            original_ciphertext = persisted.ciphertext
            assert original_value not in original_ciphertext

    assert secret_id is not None
    assert principal is not None
    assert original_ciphertext is not None

    missing_key_app = create_app(settings(new_key, "v2"))
    async with missing_key_app.router.lifespan_context(missing_key_app):
        container = missing_key_app.state.container
        assert container.secret_service is not None
        async with container.session_factory() as session, session.begin():
            with pytest.raises(ValueError, match="restore the required key"):
                await container.secret_service.read(
                    session,
                    principal,
                    secret_id=secret_id,
                )
            unchanged_ciphertext = await session.scalar(
                select(SecretRecord.ciphertext).where(SecretRecord.id == secret_id)
            )
            assert unchanged_ciphertext == original_ciphertext

    restored_key_app = create_app(settings(new_key, "v2", {"v1": SecretStr(old_key)}))
    async with restored_key_app.router.lifespan_context(restored_key_app):
        container = restored_key_app.state.container
        assert container.secret_service is not None
        assert container.secrets is not None
        async with container.session_factory() as session, session.begin():
            _, recovered_value = await container.secret_service.read(
                session,
                principal,
                secret_id=secret_id,
            )
            assert recovered_value == original_value
            rotated_secret = await container.secret_service.update(
                session,
                principal,
                secret_id=secret_id,
                value=original_value,
            )
            assert rotated_secret.version == 2
            rotated_record = await session.get(SecretRecord, secret_id)
            assert rotated_record is not None and rotated_record.tenant_key_id is not None
            keys = TenantSecretKeys(container.secrets)
            key = await keys.get(session, principal.organization_id, rotated_record.tenant_key_id)
            assert container.secrets.ciphertext_key_id(key.wrapped_key) == "v2"
            assert keys.cipher(key).ciphertext_key_id(rotated_record.ciphertext) == key.id.hex

    new_key_only_app = create_app(settings(new_key, "v2"))
    async with new_key_only_app.router.lifespan_context(new_key_only_app):
        container = new_key_only_app.state.container
        assert container.secret_service is not None
        async with container.session_factory() as session, session.begin():
            _, recovered_value = await container.secret_service.read(
                session, principal, secret_id=secret_id
            )
            assert recovered_value == original_value
