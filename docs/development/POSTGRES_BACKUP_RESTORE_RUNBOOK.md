# PostgreSQL Backup and Restore Runbook

**Scope:** Self-hosted Zentronic PostgreSQL database  
**Tools:** `scripts/backup_postgres.sh`, `scripts/verify_postgres_backup.sh`, and `scripts/restore_postgres.sh`

This runbook describes the repository's custom-format PostgreSQL backup and restore scripts. It does not define an organization-wide recovery-point objective (RPO), recovery-time objective (RTO), backup retention policy, or off-site storage provider. Operators must set and test those values for their deployment.

## 1. Recovery prerequisites

For detailed encryption-key generation, custody, backup, restoration, and rotation procedures, see [`docs/operations/SECRETS_KEY_MANAGEMENT.md`](../operations/SECRETS_KEY_MANAGEMENT.md).

Before a production incident, ensure that the following are available and independently protected:

- A recent backup archive, its `.sha256` checksum, and its `.manifest`.
- PostgreSQL client utilities compatible with the deployed PostgreSQL major version.
- Network access and credentials for the source/restore PostgreSQL servers.
- A protected `.pgpass` file with mode `0600`.
- The active secrets master key and every still-required legacy/decryption key.
- JWT signing/verification key material and other deployment secrets required by the environment.
- The deployment's migration history and the exact application release intended for recovery.

**Critical:** A PostgreSQL backup does not contain the external encryption keys. Restoring the database without the matching secrets keyring can make encrypted secret values, MFA factors, and encrypted password-reset outbox payloads unreadable. Never store key material beside an unencrypted database backup. Maintain a separately encrypted and access-controlled key backup, and verify key recovery periodically.

## 2. Create a backup

Run from a host with PostgreSQL client tools installed. Supply connection values through the environment; do not put passwords in command-line arguments.

Create a protected password file:

```bash
install -m 600 /dev/null "$HOME/.zentronic.pgpass"
# Add a line in libpq format:
# hostname:port:database:username:password
chmod 600 "$HOME/.zentronic.pgpass"
```

Set the connection and backup variables:

```bash
export PGHOST="db.example.internal"
export PGPORT="5432"
export PGUSER="zentronic_backup"
export PGDATABASE="zentronic"
export PGPASSFILE="$HOME/.zentronic.pgpass"
export BACKUP_DIR="/var/backups/zentronic"
bash scripts/backup_postgres.sh
```

The script creates a timestamped custom-format `.dump` archive, a SHA-256 checksum, and a manifest. It applies restrictive file permissions and requires the password file to have mode `0600`.

After creation:

1. Copy the archive, checksum, and manifest to the approved encrypted backup destination.
2. Verify the copied files' integrity.
3. Apply the deployment's retention policy.
4. Record the backup timestamp, source release, PostgreSQL version, and destination.
5. Ensure at least one recovery copy is isolated from the production database credentials and failure domain.

## 3. Verify a backup before restore

On a host with PostgreSQL client tools installed:

```bash
export BACKUP_FILE="/var/backups/zentronic/zentronic-YYYYMMDDTHHMMSSZ.dump"
bash scripts/verify_postgres_backup.sh
```

Verification checks the SHA-256 checksum, confirms that PostgreSQL can list the custom-format archive, and checks that the manifest names the expected archive.

A successful archive check is not a full restore test. Perform scheduled restore drills into a separate database or isolated recovery environment.

## 4. Restore into a separate recovery database

1. Identify the exact backup and verify its checksum and manifest.
2. Provision a recovery PostgreSQL instance or a new, empty recovery database. Do not point the script at the live production database as an exploratory step.
3. Provision the expected PostgreSQL roles and required extensions separately. The backup is created with `--no-owner --no-acl`; it does not recreate production role grants.
4. Disable application writes and isolate the recovery target from production traffic.
5. Confirm the matching encryption keyring and application configuration are available.
6. Create a protected password file containing an entry for the recovery database.
7. Run the restore with the explicit destructive confirmation.

Example:

```bash
export PGHOST="recovery-db.example.internal"
export PGPORT="5432"
export PGUSER="zentronic_restore"
export PGDATABASE="zentronic_recovery"
export PGPASSFILE="$HOME/.zentronic.pgpass"
export BACKUP_FILE="/var/backups/zentronic/zentronic-YYYYMMDDTHHMMSSZ.dump"
export CONFIRM_RESTORE="YES"
bash scripts/restore_postgres.sh
```

The restore script validates the checksum and archive structure before invoking `pg_restore --clean --if-exists --exit-on-error`. The target database is destructive: existing objects in that database may be dropped and recreated. Review `PGHOST`, `PGPORT`, `PGUSER`, and especially `PGDATABASE` before setting `CONFIRM_RESTORE=YES`.

## 5. Validate the recovered deployment

Do not reconnect application traffic until all applicable checks pass:

- Confirm the restored database is the intended recovery point.
- Confirm the Alembic revision and schema are compatible with the selected application release.
- Confirm expected organizations, users, memberships, and representative business records exist.
- Confirm encrypted secrets and MFA factors can be decrypted using the recovered keyring.
- Confirm JWT signing/verification configuration is consistent with the deployed release.
- Confirm pending password-reset outbox events can be decrypted and safely delivered, or deliberately invalidated according to the incident procedure.
- Confirm task and outbox states are consistent with the recovery point; account for at-least-once event delivery and possible reprocessing.
- Run application health/readiness checks and the relevant integration/acceptance suite against the recovery environment.
- Verify API authentication, authorization, and tenant isolation before restoring external access.
- Record validation results, restore duration, data-loss window, and any manual reconciliation.

A restored database may contain queued tasks or events that were not processed before the backup. Treat task handlers and event consumers as at-least-once: they must be idempotent or otherwise safe to replay.

## 6. Return to service

1. Obtain incident-owner approval after the validation checklist is complete.
2. Point the application at the recovered database and matching key configuration.
3. Re-enable workers and event dispatchers in a controlled order.
4. Monitor error rates, queue depth, outbox delivery, authentication failures, and database health.
5. Preserve the original backup and recovery logs for incident review.
6. Document the final recovery point and actual recovery time.

## 7. Restore-drill cadence and ownership

The deployment owner must define and record:

- RPO and RTO targets.
- Backup frequency and retention.
- Encryption-at-rest and off-site replication requirements.
- Who can access backups, password files, and encryption key backups.
- Restore-drill cadence and evidence location.
- Approval authority for destructive production recovery.

CI verifies the repository backup/restore scripts against a disposable PostgreSQL database and validates a restored marker row. That automated check is necessary but does not replace periodic full-environment restore drills, key-recovery tests, or operator approval procedures.
