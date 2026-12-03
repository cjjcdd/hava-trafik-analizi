#!/usr/bin/env bash
# One-time setup so QGIS can open qgis/hava_trafik.qgz without a password stored in the project file:
#   * a READ-ONLY database role "hava_qgis" (QGIS cannot modify the data),
#   * a [hava_trafik] entry in ~/.pg_service.conf,
#   * the matching line in ~/.pgpass (mode 600).
# Existing entries are left untouched. Re-running resets only this role's password and its .pgpass line.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
ROLE=hava_qgis
PW=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
psql -X -q -v ON_ERROR_STOP=1 -v pw="$PW" <<SQL
SELECT 'CREATE ROLE $ROLE LOGIN' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '$ROLE') \gexec
ALTER ROLE $ROLE WITH LOGIN PASSWORD :'pw';
ALTER ROLE $ROLE SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE $PGDATABASE TO $ROLE;
GRANT USAGE ON SCHEMA public, r2, qgis TO $ROLE;
GRANT SELECT ON ALL TABLES IN SCHEMA public, r2, qgis TO $ROLE;
SQL
SERVICE="$HOME/.pg_service.conf"
if ! grep -qs '^\[hava_trafik\]' "$SERVICE"; then
  printf '[hava_trafik]\nhost=%s\nport=%s\ndbname=%s\nuser=%s\n\n' "$PGHOST" "$PGPORT" "$PGDATABASE" "$ROLE" >> "$SERVICE"
fi
PASS="$HOME/.pgpass"
touch "$PASS"; chmod 600 "$PASS"
KEY="$PGHOST:$PGPORT:$PGDATABASE:$ROLE:"
{ grep -v "^$KEY" "$PASS" || true; echo "$KEY$PW"; } > "$PASS.tmp"
mv "$PASS.tmp" "$PASS"; chmod 600 "$PASS"
env -u PGPASSWORD -u PGUSER -u PGHOST -u PGPORT -u PGDATABASE \
  psql -X -At "service=hava_trafik" -c "SELECT 'service OK as ' || current_user || ', qgis tables: ' || count(*) FROM pg_tables WHERE schemaname='qgis'"
