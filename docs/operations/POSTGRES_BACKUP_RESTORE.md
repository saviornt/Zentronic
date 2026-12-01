# PostgreSQL Backup and Restore Runbook

**Scope:** Phase 1 PostgreSQL backup and restore  
**Status:** Initial operational procedure  
**Scripts:** `scripts/backup_postgres.sh`, `scripts/verify_postgres_backup.sh`, and `scripts/restore_postgres.sh`

This procedure covers the PostgreSQL database only. Zentronic artifact bytes are stored separately by the configured filesystem storage adapter. A database dump alone is not a complete platform backup. Back up the configured storage root and preserve the encryption/signing key material through the operator's approved secret-management and recovery process. Coordinated database-plus-artifact recovery is a later-phase operational capability.

## 1. Preconditions

1. Identify the source database, PostgreSQL host/port, database role, and restore target.
2. Use a dedicated backup/restore role with only the required PostgreSQL privileges.
3. Create a protected password file. It must be owned by the operator account and have mode `0600`.
4. Ensure the backup directory is on protected storage with sufficient free space. The backup script creates it with mode `0700`.
5. For a consistent platform recovery, stop or quiesce application writes and coordinate a filesystem snapshot of the configured artifact storage root. Record the database dump and filesystem snapshot as one recovery set.
6. Keep backups, manifests, checksums, and key backups out of the source repository.

Example password-file shape (replace every placeholder locally; never commit this file):

```text
db-host.example:5432:zentronic:backup-user:REDACTED
db-host.example:5432:zentronic_restore:restore-user:REDACTED
```

## 2. Create a backup

Export the connection and destination settings in the protected operator shell:

```bash
export PGHOST="db-host.example"
export PGPORT="5432"
export PGUSER="backup-user"
export PGDATABASE="zentronic"
export PGPASSFILE="$HOME/.pgpass-zentronic"
export BACKUP_DIR="/var/backups/zentronic"

test "$(stat -c '%a' "$PGPASSFILE")" = "600"
./scripts/backup_postgres.sh
```

The script writes a PostgreSQL custom-format archive, SHA-256 checksum, and manifest containing the UTC timestamp, database name, pg_dump version, archive filename, and checksum. Files are created with restrictive permissions.

## 3. Verify the backup

Select the archive produced in the previous step and run:

```bash
export BACKUP_FILE="/var/backups/zentronic/zentronic-YYYYMMDDTHHMMSSZ.dump"
./scripts/verify_postgres_backup.sh
```

Verification checks the checksum, confirms that PostgreSQL can list the archive contents, and validates the matching manifest entry. Store the archive and its sidecar files together; do not treat a checksum as a substitute for a restore test.

## 4. Restore to a designated target

**The restore is destructive to the selected target database.** Prefer restoring to a newly created, isolated recovery database first. Confirm that the target name and credentials are correct before setting the explicit confirmation variable.

```bash
export PGHOST="db-host.example"
export PGPORT="5432"
export PGUSER="restore-user"
export PGDATABASE="zentronic_restore"
export PGPASSFILE="$HOME/.pgpass-zentronic"
export BACKUP_FILE="/var/backups/zentronic/zentronic-YYYYMMDDTHHMMSSZ.dump"
export CONFIRM_RESTORE="YES"

./scripts/verify_postgres_backup.sh
./scripts/restore_postgres.sh
```

The restore script rechecks the checksum and archive structure, then runs `pg_restore` with clean/if-exists and exit-on-error behavior. It does not create the target database; provision the target and grant the restore role appropriate access before running it.

## 5. Validate the restored system

1. Confirm the restore process exited successfully.
2. Connect to the restored database and verify the expected Alembic revision and critical tables.
3. Run application health/readiness checks against the restored database.
4. Verify representative organizations, users, memberships, service identities, audit records, and task/outbox state.
5. Restore the matching artifact-storage snapshot to the configured storage root and verify representative artifact versions can be read.
6. Confirm the active secret-encryption and JWT verification key material is available before enabling traffic. Do not generate replacement keys during recovery if existing encrypted values or tokens must remain readable.
7. Keep the restored environment isolated until integrity and access-control checks pass.

## 6. Recovery and security notes

- Protect backup archives as sensitive production data; they contain identity, authorization, audit, and operational records.
- Encrypt backup storage and transfers using the deployment's approved controls.
- Restrict access, record restore activity, and define retention according to the operator's policy.
- Preserve key identifiers and the corresponding decryption/verification keys. A database restore without compatible key material may make encrypted secrets, MFA factors, or queued password-reset payloads unreadable.
- Do not restore a production dump over a live database without an approved maintenance window and verified recovery plan.
- Record the archive name, checksum, manifest, database target, artifact snapshot identifier, operator, and validation outcome in the deployment's change/recovery record.

## 7. Validation boundary

CI demonstrates a PostgreSQL custom-format dump, restore into a separate database, and verification of a restored marker record. That validates the script path and database round trip in CI; it is not evidence of a production recovery-time objective, full-scale restore performance, coordinated artifact recovery, or a tested key-management disaster-recovery process. Operators must rehearse those procedures in an environment representative of their deployment.


### Task service initiator migration

Revision `0025_task_service_tenant` validates the existing service-initiated
tasks before replacing the foreign key. If a task references a service
identity in a different organization, PostgreSQL aborts the migration and
preserves the prior revision and data. Review any such records with the Tasks
and Identity owners before retrying. Preserve the original history in the
backup and record the authorized disposition of affected tasks. The migration
does not infer tenant ownership from a mismatched reference. Allow a migration
window for the constraint validation scan and DDL locks on both tables.

### Account-private secret names

Revision `0029_secret_account_names` preserves existing secret IDs, creators,
versions and ciphertext. Names are unique per account within the tenant.
If accounts subsequently choose the same name, downgrading the revision
fails without removing or reassigning any secret. Resolve naming collisions
through an authorized data-preserving migration or restore the prior
matched database and application snapshot. Keep both backups if records
changed after the upgrade.

### Separate operation credentials

Use `ZENTRONIC_DATABASE_URL` for the ordinary application login. Grant this
login only required application DML and function access. It must have no
schema ownership, superuser, role-administration or `BYPASSRLS` privileges.

Set `ZENTRONIC_MIGRATION_DATABASE_URL` only in the Alembic operator
process. Use a separate login with ownership of the managed schemas and
objects, or the documented equivalent DDL authority. Keep this credential
outside API, worker and outbox processes. Alembic requires the separate
setting in staging and production. A development or test database may
continue to use its single disposable credential. Configure both URLs for
the same application database and verify the selected role and database
before executing migrations.

Runtime connections in development, staging and production reject a database
login with superuser or `BYPASSRLS` status, role/database administration
privileges, broad PostgreSQL data roles, application schema CREATE privileges,
or ownership of the database or its tables. Use a dedicated login with
explicit grants before starting the API or workers. The disposable test
environment permits the fixture administrator to seed and clean up data.

For a new reference deployment, have the PostgreSQL administrator create
restricted login roles for API, workers and maintenance and a separate
schema migration login. Give the migration identity the application schema
and tables. Give process logins only the needed table and function grants,
without inheritance from the schema owner. Apply the vault maintenance
and audit reader grants only to their dedicated operational identities.
Keep the PostgreSQL initialization identity outside the application.

For the reference API, create the restricted login through the administrator
and apply the explicit grants after upgrading the schema:

```sh
psql "$ZENTRONIC_MIGRATION_PSQL_DSN" -v runtime_role=zentronic_runtime \
  -f deployment/postgres/grant_api_runtime.sql
```

`ZENTRONIC_MIGRATION_PSQL_DSN` is the operator's libpq connection string for
the migration identity. Store it only in the operator environment. The API
grant file covers HTTP services. Provision workers, dispatchers, full audit
export and backup/restore under separately reviewed identities. Runtime and
migration connections point to the same application database.
