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
  seed "$drill_dir/source-artifacts" "$drill_dir/source.key"
tar -C "$drill_dir/source-artifacts" -cf "$drill_dir/artifacts.tar" .
cp -- "$drill_dir/source.key" "$drill_dir/key.backup"

for script in backup_postgres.sh verify_postgres_backup.sh restore_postgres.sh; do
  docker cp "scripts/$script" "$container:/tmp/$script"
done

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
  verify "$drill_dir/restored-artifacts" "$drill_dir/restored.key"
printf 'Combined recovery verification passed. Artifact and key restore plus verification: %s seconds.\n' \
  "$SECONDS"
