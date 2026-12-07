#!/bin/bash
# HahaChain indexer — fresh-install database setup.
# Creates database `haha_chain_indexer` (NEVER touches `haha_indexer`)
# and loads schema.sql. Safe to re-run: CREATE DATABASE is skipped when
# the DB exists, schema.sql is all CREATE TABLE IF NOT EXISTS.
# This script never drops anything. If you need a rebuild, drop the
# database by hand and say so out loud first.
#
# Usage (on the server, as the postgres superuser or a role with
# CREATEDB):  ./setup_db.sh
# Env: PGHOST / PGUSER / PGPASSWORD as usual for psql.

set -euo pipefail
DB="${HAHA_CHAIN_DB:-haha_chain_indexer}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

if ! command -v psql >/dev/null 2>&1; then
  echo "psql not found" >&2
  exit 1
fi

if psql -lqt 2>/dev/null | cut -d'|' -f1 | grep -qw "$DB"; then
  echo "database $DB already exists — loading schema only"
else
  echo "creating database $DB"
  createdb "$DB"
fi

psql -d "$DB" -v ON_ERROR_STOP=1 -f "$SCRIPT_DIR/schema.sql"
echo "schema loaded into $DB"
psql -d "$DB" -t -c "SELECT 'tables: ' || count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name LIKE 'hc_%';"
