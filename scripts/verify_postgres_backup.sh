#!/usr/bin/env bash
set -euo pipefail

: "${BACKUP_FILE:?Set BACKUP_FILE to the custom-format backup}"

if [[ ! -f "$BACKUP_FILE" || ! -f "$BACKUP_FILE.sha256" || ! -f "$BACKUP_FILE.manifest" ]]; then
  echo "Backup, checksum, or manifest is missing." >&2
  exit 1
fi

sha256sum --check "$BACKUP_FILE.sha256"
pg_restore --list "$BACKUP_FILE" >/dev/null
grep -F "archive=$(basename "$BACKUP_FILE")" "$BACKUP_FILE.manifest" >/dev/null
echo "Backup checksum, archive structure, and manifest verified."
