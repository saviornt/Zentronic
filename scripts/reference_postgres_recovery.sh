#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077
export POSTGRES_PASSWORD
POSTGRES_PASSWORD="$(openssl rand -hex 32)"
container=$(docker run -d --rm \
  --env POSTGRES_PASSWORD --env POSTGRES_USER=zentronic --env POSTGRES_DB=zentronic \
  --publish 127.0.0.1::5432 postgres:18)
trap 'docker stop "$container" >/dev/null' EXIT
drill_dir=$(mktemp -d)
trap 'docker stop "$container" >/dev/null; rm -rf -- "$drill_dir"' EXIT

port=$(docker port "$container" 5432/tcp)
port=${port##*:}
export ZENTRONIC_ENVIRONMENT=test
export ZENTRONIC_DATABASE_URL="postgresql+asyncpg://zentronic:${POSTGRES_PASSWORD}@127.0.0.1:${port}/zentronic"
for ((attempt = 0; attempt < 30; attempt++)); do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U zentronic -d zentronic >/dev/null; then
    break
  fi
  sleep 1
done
docker exec "$container" pg_isready -h 127.0.0.1 -U zentronic -d zentronic
uv run --locked alembic upgrade head
openssl rand -base64 32 | tr '+/' '-_' > "$drill_dir/source.key"
uv run --locked python scripts/reference_recovery_fixture.py \
  seed "$drill_dir/source-artifacts" "$drill_dir/source.key" reference "$drill_dir/authenticator"
tar -C "$drill_dir/source-artifacts" -cf "$drill_dir/artifacts.tar" .
cp -- "$drill_dir/source.key" "$drill_dir/key.backup"
openssl genpkey -algorithm Ed25519 -out "$drill_dir/source-signing.pem"
openssl pkey -in "$drill_dir/source-signing.pem" -pubout -out "$drill_dir/trusted.backup.pem"
cp -- "$drill_dir/source-signing.pem" "$drill_dir/signing.backup.pem"
uv run --locked zentronic-audit export \
  --private-key "$drill_dir/source-signing.pem" --output "$drill_dir/before.json"
test "$(stat -c '%a' "$drill_dir/before.json")" = 600
rm -- "$drill_dir/source.key" "$drill_dir/source-signing.pem"


for script in backup_postgres.sh verify_postgres_backup.sh restore_postgres.sh; do
  docker cp "scripts/$script" "$container:/tmp/$script"
done

restore_started_ms=$(date +%s%3N)
docker exec -i "$container" bash -s <<'DRILL'
set -euo pipefail
umask 077
export PGHOST=127.0.0.1 PGUSER=zentronic PGDATABASE=zentronic
export PGPASSFILE=/tmp/zentronic.pgpass BACKUP_DIR=/tmp/zentronic-backup
printf '%s:5432:*:%s:%s\n' "$PGHOST" "$PGUSER" "$POSTGRES_PASSWORD" > "$PGPASSFILE"

psql -X -v ON_ERROR_STOP=1 -c "
  INSERT INTO organizations (id, name)
  VALUES ('8505d497-bb67-4f2a-ba0f-a9cf957ec512', 'reference recovery marker');
"
expected_revision=$(psql -XAt -v ON_ERROR_STOP=1 -c 'SELECT version_num FROM alembic_version')
bash /tmp/backup_postgres.sh
archives=("$BACKUP_DIR"/*.dump)
test "${#archives[@]}" -eq 1
export BACKUP_FILE="${archives[0]}"
bash /tmp/verify_postgres_backup.sh

SECONDS=0
createdb zentronic_restore
export PGDATABASE=zentronic_restore CONFIRM_RESTORE=YES
bash /tmp/restore_postgres.sh
restored_revision=$(psql -XAt -v ON_ERROR_STOP=1 -c 'SELECT version_num FROM alembic_version')
restored_marker=$(psql -XAt -v ON_ERROR_STOP=1 -c "
  SELECT name FROM organizations WHERE id = '8505d497-bb67-4f2a-ba0f-a9cf957ec512'
")
test -n "$expected_revision"
test "$restored_revision" = "$expected_revision"
test "$restored_marker" = 'reference recovery marker'
printf 'Reference PostgreSQL recovery passed. Revision %s. Restore and verification: %s seconds.\n' \
  "$restored_revision" "$SECONDS"
DRILL

SECONDS=0
mkdir "$drill_dir/restored-artifacts"
tar -C "$drill_dir/restored-artifacts" -xf "$drill_dir/artifacts.tar"
cp -- "$drill_dir/key.backup" "$drill_dir/restored.key"
export ZENTRONIC_DATABASE_URL="${ZENTRONIC_DATABASE_URL%/*}/zentronic_restore"
uv run --locked python scripts/reference_recovery_fixture.py \
  verify "$drill_dir/restored-artifacts" "$drill_dir/restored.key" reference "$drill_dir/authenticator"
printf 'Combined recovery verification passed. Artifact and key restore plus verification: %s seconds.\n' \
  "$SECONDS"

cp -- "$drill_dir/signing.backup.pem" "$drill_dir/restored-signing.pem"
cp -- "$drill_dir/trusted.backup.pem" "$drill_dir/restored-public.pem"
test "$(stat -c '%a' "$drill_dir/restored-signing.pem")" = 600
uv run --locked zentronic-audit export \
  --private-key "$drill_dir/restored-signing.pem" --output "$drill_dir/after.json"
(
  unset ZENTRONIC_DATABASE_URL
  for export in before after; do
    uv run --locked zentronic-audit verify \
      --input "$drill_dir/$export.json" --public-key "$drill_dir/restored-public.pem"
  done
)
uv run --locked python - "$drill_dir" <<'PYTHON'
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
before = json.loads((root / "before.json").read_text())
after = json.loads((root / "after.json").read_text())
if not before["events"] or before["events"] != after["events"]:
    raise SystemExit("Recovered audit history differs from the original nonempty export")
PYTHON
printf 'Combined restore and offline verification: %s ms (includes backup and archive verification).\n' \
  "$(( $(date +%s%3N) - restore_started_ms ))"

openssl rand -base64 32 | tr '+/' '-_' > "$drill_dir/active.key"
(
  export ZENTRONIC_SECRETS_MASTER_KEY_ID=rotated
  export ZENTRONIC_SECRETS_MASTER_KEY="$(cat "$drill_dir/active.key")"
  export ZENTRONIC_SECRETS_DECRYPTION_KEYS
  ZENTRONIC_SECRETS_DECRYPTION_KEYS=$(printf '{"reference":"%s"}' "$(cat "$drill_dir/restored.key")")
  uv run --locked zentronic-rotate-secrets | tee "$drill_dir/rotation.log"
  grep -Fq 'Re-encrypted 1 secret(s), 1 MFA factor(s)' "$drill_dir/rotation.log"
  uv run --locked zentronic-rotate-secrets | tee "$drill_dir/recheck.log"
  grep -Fq 'Re-encrypted 0 secret(s), 0 MFA factor(s)' "$drill_dir/recheck.log"
)
uv run --locked python scripts/reference_recovery_fixture.py \
  verify "$drill_dir/restored-artifacts" "$drill_dir/active.key" rotated "$drill_dir/authenticator"
printf 'Historical-key rotation and MFA verification passed.\n'
