#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${PGHOST:?Set PGHOST}"
: "${PGPORT:=5432}"
: "${PGUSER:?Set PGUSER}"
: "${PGDATABASE:?Set PGDATABASE to the explicit restore target}"
: "${PGPASSFILE:?Set PGPASSFILE to a protected .pgpass file}"
: "${BACKUP_FILE:?Set BACKUP_FILE to the verified custom-format backup}"
: "${CONFIRM_RESTORE:?Set CONFIRM_RESTORE=YES to authorize destructive restore}"

if [[ "$CONFIRM_RESTORE" != "YES" ]]; then
  echo "Restore aborted: set CONFIRM_RESTORE=YES after verifying the target." >&2
  exit 1
fi
if [[ ! -f "$PGPASSFILE" || "$(stat -c '%a' "$PGPASSFILE")" != "600" ]]; then
  echo "PGPASSFILE must exist and have mode 0600." >&2
  exit 1
fi
if [[ ! -f "$BACKUP_FILE" || ! -f "$BACKUP_FILE.sha256" ]]; then
  echo "Backup archive or checksum file is missing." >&2
  exit 1
fi

sha256sum --check "$BACKUP_FILE.sha256"
pg_restore --list "$BACKUP_FILE" >/dev/null
export PGPASSFILE
pg_restore \
  --host="$PGHOST" \
  --port="$PGPORT" \
  --username="$PGUSER" \
  --dbname="$PGDATABASE" \
  --clean \
  --if-exists \
  --no-owner \
  --no-acl \
  --exit-on-error \
  "$BACKUP_FILE"

echo "Restore completed to database: $PGDATABASE"
