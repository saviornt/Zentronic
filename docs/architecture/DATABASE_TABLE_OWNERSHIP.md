# Platform Database Table Ownership

This register assigns every platform-owned database table to one subsystem or platform infrastructure owner. The model declarations currently share infrastructure modules for migration and metadata convenience; that file layout does not transfer ownership.

| Owner | Tables | Write authority |
|---|---|---|
| Identity | `organizations`, `users`, `organization_memberships`, `authentication_sessions`, `identity_mfa_factors`, `identity_mfa_recovery_codes`, `identity_authentication_throttles`, `identity_password_reset_tokens`, `platform_service_identities`, `platform_service_credentials` | Identity and service-identity lifecycle services |
| Authorization | `security_roles`, `security_permissions`, `security_role_permissions`, `security_membership_roles`, `security_subject_grants` | Authorization service |
| Audit | `security_audit_events` | Audit service only; append-only database protections remain authoritative |
| Secrets | `platform_secrets`, `platform_tenant_secret_keys` | Secrets service |
| Storage | `platform_artifacts`, `platform_artifact_versions`, `platform_artifact_shares` | Artifact/storage service |
| Tasks | `platform_tasks`, `platform_task_attempts` | Task queue and task application service |
| Harness registry | `platform_harness_identities` | Harness registry service; this is identity/registration only, not harness execution |
| Eventing infrastructure | `platform_outbox_events`, `platform_processed_events` | Outbox/inbox infrastructure adapters |

## Boundary rules

1. Only the owning subsystem may mutate its tables.
2. Other subsystems must use an explicit application-service contract for reads or state transitions; direct imports of another subsystem's ORM models are prohibited.
3. Shared infrastructure may define SQLAlchemy models and migrations, but it does not own business decisions or authorize cross-subsystem writes.
4. API routers must not query or mutate persistence models. The readiness endpoint's bounded `SELECT 1` is an infrastructure health probe, not repository access.
5. Application services participate in the transaction supplied by their caller. They must not independently commit or roll back that transaction.
6. Cross-subsystem operations must preserve one caller-owned transaction when atomicity is required; service contracts must not create hidden nested transaction ownership.

## Automated enforcement

- `src/zentronic/infrastructure/database/ownership.py` is the canonical table-to-owner map.
- `tests/architecture/test_database_table_ownership.py` verifies that every SQLAlchemy table is mapped exactly once and that subsystem service modules import only models owned by their subsystem.
- `tests/architecture/test_api_service_boundaries.py` enforces API persistence isolation and caller-owned transaction boundaries.

Any new table must add its owner here and its model class to the architecture ownership test before the migration is accepted.

## Harness registration row security

The registry authorizes requests in the application and binds the verified
organization for the lifetime of the database transaction. The harness table
also enforces the same tenant on reads and writes through PostgreSQL row-level
security. Missing context denies protected rows. Task dispatch derives its
tenant from the recorded claim or authorized principal. A restricted runtime
login must have only the DML grants needed to run these paths. It must never
have schema ownership, superuser privileges, or `BYPASSRLS`.

This policy applies to the harness registration table. Transaction-local
settings are a defense against omitted filters and stale pool state. They are
writable by SQL running as the application login. Dedicated tenant database
identities or databases are required when the database credential itself is
in the threat model. Use a separately controlled backup identity for full
logical backups that include policy-protected data.
