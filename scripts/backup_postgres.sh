#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${PGHOST:?Set PGHOST}"
: "${PGPORT:=5432}"
: "${PGUSER:?Set PGUSER}"
: "${PGDATABASE:?Set PGDATABASE}"
: "${PGPASSFILE:?Set PGPASSFILE to a protected .pgpass file}"
: "${BACKUP_DIR:?Set BACKUP_DIR to a protected backup directory}"

if [[ ! -f "$PGPASSFILE" ]]; then
  echo "PGPASSFILE does not exist." >&2
  exit 1
fi
if [[ "$(stat -c '%a' "$PGPASSFILE")" != "600" ]]; then
  echo "PGPASSFILE must have mode 0600." >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
archive="$BACKUP_DIR/zentronic-$timestamp.dump"
manifest="$archive.manifest"

export PGPASSFILE
pg_dump \
  --host="$PGHOST" \
  --port="$PGPORT" \
  --username="$PGUSER" \
  --dbname="$PGDATABASE" \
  --format=custom \
  --no-owner \
  --no-acl \
  --file="$archive"

sha256sum "$archive" > "$archive.sha256"
{
  printf 'created_at_utc=%s\n' "$timestamp"
  printf 'database=%s\n' "$PGDATABASE"
  printf 'pg_dump_version=%s\n' "$(pg_dump --version)"
  printf 'archive=%s\n' "$(basename "$archive")"
  printf 'sha256=%s\n' "$(cut -d ' ' -f 1 "$archive.sha256")"
} > "$manifest"
chmod 600 "$archive" "$archive.sha256" "$manifest"
echo "Backup created: $archive"
