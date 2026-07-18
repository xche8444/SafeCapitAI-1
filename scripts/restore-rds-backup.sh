#!/usr/bin/env bash
set -euo pipefail

DUMP_PATH="${RDS_DUMP_PATH:-/workspace/rds_backup.dump}"

if [[ ! -f "$DUMP_PATH" ]]; then
  echo "Required RDS dump not found: $DUMP_PATH" >&2
  exit 1
fi

dump_sha256="$(sha256sum "$DUMP_PATH" | awk '{print $1}')"

psql -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -c '
  CREATE TABLE IF NOT EXISTS public.safecapitai_restore_metadata (
    dump_name text PRIMARY KEY,
    sha256 text NOT NULL,
    restored_at timestamptz NOT NULL DEFAULT NOW()
  )
'

restored_sha256="$(
  psql -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc \
    "SELECT sha256 FROM public.safecapitai_restore_metadata WHERE dump_name = 'rds_backup.dump'"
)"

if [[ "$restored_sha256" == "$dump_sha256" ]]; then
  echo "rds_backup.dump is already restored (SHA-256: $dump_sha256)."
  exit 0
fi

echo "Restoring rds_backup.dump (SHA-256: $dump_sha256)..."
pg_restore \
  --host=db \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --clean \
  --if-exists \
  --single-transaction \
  --exit-on-error \
  --no-owner \
  --no-acl \
  "$DUMP_PATH"

psql -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -c "
  CREATE TABLE IF NOT EXISTS public.safecapitai_restore_metadata (
    dump_name text PRIMARY KEY,
    sha256 text NOT NULL,
    restored_at timestamptz NOT NULL DEFAULT NOW()
  );

  INSERT INTO public.safecapitai_restore_metadata (dump_name, sha256, restored_at)
  VALUES ('rds_backup.dump', '$dump_sha256', NOW())
  ON CONFLICT (dump_name) DO UPDATE
  SET sha256 = EXCLUDED.sha256,
      restored_at = EXCLUDED.restored_at
"

echo "RDS dump restore completed."
