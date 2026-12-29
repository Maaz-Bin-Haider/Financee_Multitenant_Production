#!/usr/bin/env bash
# =============================================================================
# entrypoint.sh
# -----------------------------------------------------------------------------
# Runs every time the web container starts:
#   1. Wait for PostgreSQL to accept connections.
#   2. Apply Django migrations to the SHARED public schema (auth, sessions,
#      tenancy_company, tenancy_membership). Business tables live in tenant
#      schemas and are NOT managed by Django migrate — see apply_sql_all_tenants.
#   3. Hand off (exec) to the CMD (Gunicorn).
#
# NOTE: collectstatic is intentionally NOT here — it already ran at image build
# so the hashed static tree + manifest are baked into the image.
# =============================================================================
set -euo pipefail

echo "[entrypoint] waiting for database ${DB_HOST}:${DB_PORT} ..."
until python - <<'PY' 2>/dev/null
import os, sys, psycopg2
try:
    psycopg2.connect(
        dbname=os.environ["DB_NAME"], user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"], host=os.environ["DB_HOST"],
        port=os.environ["DB_PORT"], connect_timeout=3,
    ).close()
except Exception:
    sys.exit(1)
PY
do
    echo "[entrypoint] database not ready, retrying in 2s ..."
    sleep 2
done
echo "[entrypoint] database is up."

# Refresh the shared static volume with THIS image's freshly hashed files.
# (A named volume persists across deploys and would otherwise keep serving the
# previous build's hashes — the very staleness we are eliminating.)
if [ -d /app/static_build ]; then
    echo "[entrypoint] syncing baked static into the shared volume ..."
    cp -a /app/static_build/. /app/staticfiles/ 2>/dev/null || true
fi

echo "[entrypoint] applying public-schema migrations ..."
python manage.py migrate --no-input

# First boot only: build_multitenant_db.sql builds the example
# tenant_company_1 business schema but no longer creates the public
# tenancy registry (doing so left the serial-only squashed migration
# partially applied, so Django replayed the original chain and recreated
# the retired inventory_mode column). This registers that pre-built schema
# once. It refuses to act on any database that already contains a company,
# so it is a no-op on every existing deployment.
echo "[entrypoint] registering bootstrap tenant if this is a fresh database ..."
python manage.py register_bootstrap_tenant

echo "[entrypoint] applying required tenant hardening SQL ..."
python manage.py apply_sql_all_tenants tenancy/sql/production_hardening.sql --family serial

echo "[entrypoint] applying party account safeguards ..."
python manage.py apply_sql_all_tenants tenancy/sql/fix_party_account_links.sql --family serial

echo "[entrypoint] applying walk-in sale payment schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_walk_in_sale_payments.sql --family serial

echo "[entrypoint] applying invoice allocation schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_invoice_allocations.sql --family serial

echo "[entrypoint] applying landed cost schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_landed_cost.sql --family serial

echo "[entrypoint] applying stock location schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_stock_locations.sql --family serial

echo "[entrypoint] applying automatic serials schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_auto_serials.sql --family serial

echo "[entrypoint] applying entry group schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_entry_groups.sql --family serial

echo "[entrypoint] applying items kept by quantity schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_auto_serial_items.sql --family serial

echo "[entrypoint] applying invoice PDF schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_invoice_pdf.sql --family serial

echo "[entrypoint] applying invoice list schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_invoice_lists.sql --family serial

echo "[entrypoint] applying the phone app's record of saves ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_mobile_requests.sql --family serial

echo "[entrypoint] applying daily closing schema ..."
python manage.py apply_sql_all_tenants tenancy/sql/add_daily_closing.sql --family serial

echo "[entrypoint] applying required tenant indexes ..."
python manage.py apply_sql_all_tenants tenancy/sql/tenant_indexes.sql --family serial

echo "[entrypoint] starting: $*"
exec "$@"
