#!/usr/bin/env bash

set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE TABLE IF NOT EXISTS schema_migrations (
    version text PRIMARY KEY,
    filename text NOT NULL,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now(),
    applied_by text NOT NULL DEFAULT current_user
);
SQL

for migration in /migrations/*.sql; do
    [ -e "$migration" ] || continue

    filename="${migration##*/}"
    version="${filename%.sql}"
    checksum="$(sha256sum "$migration" | cut -d ' ' -f 1)"
    applied_checksum="$(psql -At -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v version="$version" <<'SQL'
SELECT checksum FROM schema_migrations WHERE version = :'version';
SQL
)"

    if [ -n "$applied_checksum" ]; then
        if [ "$applied_checksum" != "$checksum" ]; then
            printf 'Migration checksum mismatch for %s\n' "$filename" >&2
            exit 1
        fi
        printf 'Skipping already-applied migration %s\n' "$filename"
        continue
    fi

    printf 'Applying migration %s\n' "$filename"
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        -v migration_file="$migration" -v version="$version" -v filename="$filename" -v checksum="$checksum" <<'SQL'
BEGIN;
\i :migration_file
INSERT INTO schema_migrations (version, filename, checksum)
VALUES (:'version', :'filename', :'checksum');
COMMIT;
SQL
done
