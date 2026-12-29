#!/usr/bin/env python3
"""Rehearse the production baseline and strict audit across a tenant upgrade."""

import io
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
if os.environ.get("PHASE30_TEST_DISPOSABLE") != "1":
    raise SystemExit("Run this check only on the isolated staging or QA database.")

import django

django.setup()

from django.core.management import call_command, CommandError  # noqa: E402
from django.db import connection, transaction  # noqa: E402

from tenancy.models import Company  # noqa: E402
from tenancy.schema_verification import verify_company_schema  # noqa: E402
from tenancy.utils import reset_search_path, set_search_path  # noqa: E402


def audit(**options):
    stdout = io.StringIO()
    call_command("production_foundation_audit", serial_only=True, json=True, stdout=stdout, **options)
    return json.loads(stdout.getvalue())


def assert_fingerprint_failure(company, **options):
    try:
        audit(**options)
    except CommandError as error:
        assert f"{company.schema_name}: serial schema verification failed (fingerprint_tables)" in str(error)
    else:
        raise AssertionError("The audit accepted a missing required table")


LANDED_COST_TABLES = ("landed_cost_settings", "landed_cost_settings_history", "landed_cost_links",
                      "landed_cost_link_history", "landed_cost_requests", "landed_cost_charges",
                      "landed_cost_bill_shipping")


STOCK_LOCATION_TABLES = ("stock_locations", "stock_location_settings", "stock_location_settings_history",
                         "stock_location_bills", "stock_location_transfers", "stock_location_transfer_units",
                         "stock_location_history", "stock_location_requests")


AUTO_SERIAL_TABLES = ("auto_serial_settings", "auto_serial_settings_history", "auto_serial_sale_notes")


AUTO_SERIAL_ITEMS_TABLES = ("auto_serial_items_settings", "auto_serial_items_settings_history", "auto_serial_items")


INVOICE_PDF_TABLES = ("invoice_pdf_settings", "invoice_pdf_texts", "invoice_pdf_sale_notes")


def remove_entry_groups(cursor, schema_name):
    """Return a new schema to the shape it had before entries could be saved together."""
    schema = connection.ops.quote_name(schema_name)
    cursor.execute(f"DROP VIEW {schema}.entry_group_entries CASCADE")
    cursor.execute("""
        SELECT format('DROP FUNCTION IF EXISTS %%s', p.oid::regprocedure)
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE n.nspname = %s AND p.proname LIKE '%%entry_group%%'
    """, [schema_name])
    for (statement,) in cursor.fetchall():
        cursor.execute(statement)
    for table in ("receipts", "payments", "contra_entries"):
        cursor.execute(f"ALTER TABLE {schema}.{table} DROP COLUMN entry_group_id")
    cursor.execute(f"DROP SEQUENCE {schema}.entry_group_seq")
    cursor.execute("""
        SELECT (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE n.nspname = %(schema)s AND c.relname LIKE '%%entry_group%%')
             + (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                 WHERE n.nspname = %(schema)s AND p.proname LIKE '%%entry_group%%')
    """, {"schema": schema_name})
    assert cursor.fetchone() == (0,), "The historical fixture still holds entry group objects"


def remove_invoice_pdf(cursor, schema_name):
    """Return a new schema to the shape it had before the invoice PDF's own texts existed."""
    schema = connection.ops.quote_name(schema_name)
    for table in reversed(INVOICE_PDF_TABLES):
        cursor.execute(f"DROP TABLE {schema}.{table}")
    cursor.execute("""
        SELECT format('DROP FUNCTION %%s', p.oid::regprocedure)
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE n.nspname = %s AND p.proname LIKE '%%invoice_pdf%%'
    """, [schema_name])
    for (statement,) in cursor.fetchall():
        cursor.execute(statement)


def remove_auto_serials(cursor, schema_name):
    """Return a new schema to the shape it had before automatic serials existed, for every item or for chosen ones."""
    cursor.execute("""
        SELECT format('DROP TABLE IF EXISTS %%s CASCADE', c.oid::regclass), 1
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'r' AND c.relname LIKE 'auto_serial%%'
        UNION ALL
        -- The generated numbers come from a sequence no column owns.
        SELECT format('DROP SEQUENCE IF EXISTS %%s', c.oid::regclass), 2
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'S' AND c.relname LIKE 'auto_serial%%'
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype IN ('a', 'i'))
        UNION ALL
        SELECT format('DROP FUNCTION IF EXISTS %%s', p.oid::regprocedure), 3
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE n.nspname = %(schema)s AND p.proname LIKE '%%auto_serial%%'
         ORDER BY 2
    """, {"schema": schema_name})
    for statement, _ in cursor.fetchall():
        cursor.execute(statement)
    cursor.execute("""
        SELECT (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE n.nspname = %(schema)s AND c.relname LIKE '%%auto_serial%%')
             + (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                 WHERE n.nspname = %(schema)s AND p.proname LIKE '%%auto_serial%%')
    """, {"schema": schema_name})
    assert cursor.fetchone() == (0,), "The historical fixture still holds automatic serial objects"


def remove_stock_locations(cursor, schema_name):
    """Return a new schema to the shape it had before stock locations existed."""
    cursor.execute("""
        -- One view reads another and one function returns a view's rows, so a drop may already be done.
        SELECT format('DROP VIEW IF EXISTS %%s CASCADE', c.oid::regclass), 1
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'v' AND c.relname LIKE 'stock_location%%'
        UNION ALL
        SELECT format('DROP TABLE IF EXISTS %%s CASCADE', c.oid::regclass), 2
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'r' AND c.relname LIKE 'stock_location%%'
        UNION ALL
        -- The transfer numbers come from a sequence no column owns.
        SELECT format('DROP SEQUENCE IF EXISTS %%s', c.oid::regclass), 3
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'S' AND c.relname LIKE 'stock_location%%'
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype IN ('a', 'i'))
        UNION ALL
        SELECT format('DROP FUNCTION IF EXISTS %%s', p.oid::regprocedure), 4
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE n.nspname = %(schema)s AND p.proname LIKE '%%stock_location%%'
         ORDER BY 2
    """, {"schema": schema_name})
    for statement, _ in cursor.fetchall():
        cursor.execute(statement)
    cursor.execute("""
        SELECT (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE n.nspname = %(schema)s AND c.relname LIKE '%%stock_location%%')
             + (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                 WHERE n.nspname = %(schema)s AND p.proname LIKE '%%stock_location%%')
    """, {"schema": schema_name})
    assert cursor.fetchone() == (0,), "The historical fixture still holds stock location objects"


def remove_landed_cost(cursor, schema_name):
    """Return a new schema to the shape it had before landed cost existed."""
    cursor.execute("""
        SELECT format('DROP TRIGGER %%I ON %%s', t.tgname, t.tgrelid::regclass), 1
          FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND t.tgname LIKE '%%landed_cost%%' AND NOT t.tgisinternal
        UNION ALL
        SELECT format('DROP VIEW %%s CASCADE', c.oid::regclass), 2
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'v' AND c.relname LIKE 'landed_cost%%'
        UNION ALL
        SELECT format('DROP TABLE %%s CASCADE', c.oid::regclass), 3
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'r' AND c.relname LIKE 'landed_cost%%'
        UNION ALL
        -- The shipping charge reference numbers come from a sequence no column owns.
        SELECT format('DROP SEQUENCE %%s', c.oid::regclass), 4
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %(schema)s AND c.relkind = 'S' AND c.relname LIKE 'landed_cost%%'
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype IN ('a', 'i'))
        UNION ALL
        SELECT format('DROP FUNCTION %%s', p.oid::regprocedure), 5
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE n.nspname = %(schema)s AND p.proname LIKE '%%landed_cost%%'
         ORDER BY 2
    """, {"schema": schema_name})
    for statement, _ in cursor.fetchall():
        cursor.execute(statement)
    cursor.execute("""
        SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %s AND c.relname LIKE '%%landed_cost%%'
    """, [schema_name])
    assert cursor.fetchone() == (0,), "The historical fixture still holds landed cost objects"


def main():
    with transaction.atomic(), TemporaryDirectory() as directory:
        company = Company.objects.create(name=f"Phase 30 upgrade {uuid4().hex}")
        schema = connection.ops.quote_name(company.schema_name)
        with connection.cursor() as cursor:
            # The historical fixture predates the allocation views that join this table.
            cursor.execute(f"DROP VIEW {schema}.invoice_allocation_documents, {schema}.invoice_allocation_vouchers")
            cursor.execute(f"DROP TABLE {schema}.invoice_allocation_settings")
            # The view of those days did not read the classifications: it counted the receivables account only.
            cursor.execute(f"""
                CREATE OR REPLACE VIEW {schema}.vw_dash_party_ar_balance AS
                SELECT p.party_id, p.party_name, p.party_type, p.contact_info,
                       COALESCE(sum(l.debit) - sum(l.credit), 0::numeric) AS ar_balance, max(e.entry_date) AS last_transaction_date
                FROM {schema}.parties p JOIN {schema}.journallines l USING (party_id) JOIN {schema}.journalentries e USING (journal_id)
                WHERE l.account_id = p.ar_account_id GROUP BY p.party_id HAVING sum(l.debit) - sum(l.credit) > 0""")
            cursor.execute(f"DROP TABLE {schema}.party_reporting_classifications")
            cursor.execute(f"DROP TABLE {schema}.mobile_requests")
            cursor.execute(f"DROP TABLE {schema}.daily_closings CASCADE")
            remove_invoice_pdf(cursor, company.schema_name)
            remove_entry_groups(cursor, company.schema_name)
            remove_auto_serials(cursor, company.schema_name)
            remove_stock_locations(cursor, company.schema_name)
            remove_landed_cost(cursor, company.schema_name)
        set_search_path(company.schema_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT add_party_from_json(%s::jsonb)", [json.dumps({
                    "party_name": "PHASE30 UPGRADE CUSTOMER",
                    "party_type": "Both",
                    "opening_balance": 1250,
                    "balance_type": "Debit",
                })])
                for amount in (40, 60):  # two old entries alike: an upgrade must not put them together
                    cursor.execute("SELECT make_payment(%s::jsonb)", [json.dumps({
                        "party_name": "PHASE30 UPGRADE CUSTOMER", "amount": amount, "payment_date": "2025-07-03"})])
                cursor.execute("SELECT to_jsonb(p) FROM payments p ORDER BY payment_id")
                old_payments = cursor.fetchall()
                assert len(old_payments) == 2
        finally:
            reset_search_path()

        assert_fingerprint_failure(company)
        baseline = audit(before_upgrade=True)
        assert baseline["ok"]
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass(%s), to_regclass(%s), to_regclass(%s), to_regclass(%s), "
                           "to_regclass(%s)", [
                f"{company.schema_name}.party_reporting_classifications",
                f"{company.schema_name}.invoice_allocation_settings",
                f"{company.schema_name}.landed_cost_links",
                f"{company.schema_name}.stock_location_transfers",
                f"{company.schema_name}.auto_serial_settings",
            ])
            assert cursor.fetchone() == (None, None, None, None, None)
            cursor.execute("SELECT to_regclass(%s), to_regclass(%s), to_regclass(%s), to_regclass(%s)", [
                f"{company.schema_name}.auto_serial_items", f"{company.schema_name}.invoice_pdf_texts",
                f"{company.schema_name}.mobile_requests", f"{company.schema_name}.daily_closings"])
            assert cursor.fetchone() == (None, None, None, None)
        assert not verify_company_schema(company).ok, "The baseline must not cache a relaxed runtime check"

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"ALTER TABLE {schema}.items RENAME TO phase30_hidden_items")
            assert_fingerprint_failure(company, before_upgrade=True)
            transaction.set_rollback(True)

        baseline_path = Path(directory) / "continuity-before.json"
        baseline_path.write_text(json.dumps(baseline))
        with io.StringIO() as stdout:
            for patch in ("production_hardening.sql", "add_invoice_allocations.sql", "add_landed_cost.sql",
                          "add_stock_locations.sql", "add_auto_serials.sql", "add_entry_groups.sql",
                          "add_auto_serial_items.sql", "add_invoice_pdf.sql", "add_invoice_lists.sql",
                          "add_mobile_requests.sql", "add_daily_closing.sql"):
                call_command(
                    "apply_sql_all_tenants", str(ROOT / "tenancy/sql" / patch),
                    family="serial", only=company.schema_name, stdout=stdout,
                )
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT enabled, sale_cutover_id, purchase_cutover_id FROM {schema}.invoice_allocation_settings")
            assert cursor.fetchone() == (False, None, None)
            cursor.execute(f"SELECT count(*) FROM {schema}.invoice_allocation_documents")
            assert cursor.fetchone() == (0,)
            cursor.execute(f"SELECT count(*) FROM {schema}.invoice_allocation_vouchers")
            assert cursor.fetchone() == (len(old_payments),)
            # Landed cost installs empty and off: no seeded row, both options off, safeguards in place.
            for table in LANDED_COST_TABLES:
                cursor.execute(f"SELECT count(*) FROM {schema}.{table}")
                assert cursor.fetchone() == (0,), f"{table} is not empty after the upgrade"
            cursor.execute(f"SET LOCAL search_path TO {schema}, public")
            cursor.execute("SELECT landed_cost_status_json()")
            landed = cursor.fetchone()[0]
            landed = json.loads(landed) if isinstance(landed, str) else landed
            cursor.execute("SET LOCAL search_path TO public")
            assert landed["attach_enabled"] is False and landed["bill_shipping_enabled"] is False, landed
            assert landed["safeguards_installed"] is True and landed["links"] == 0, landed
            # Stock locations install empty and off: no seeded row, no location, nothing tracked.
            for table in STOCK_LOCATION_TABLES:
                cursor.execute(f"SELECT count(*) FROM {schema}.{table}")
                assert cursor.fetchone() == (0,), f"{table} is not empty after the upgrade"
            cursor.execute(f"SET LOCAL search_path TO {schema}, public")
            cursor.execute("SELECT stock_location_status_json()")
            located = cursor.fetchone()[0]
            located = json.loads(located) if isinstance(located, str) else located
            cursor.execute("SET LOCAL search_path TO public")
            assert located["enabled"] is False and located["starting_location"] is None, located
            assert located["locations"] == 0 and located["transfers"] == 0, located
            # Automatic serials install empty and off: no seeded row, no generated piece.
            for table in AUTO_SERIAL_TABLES:
                cursor.execute(f"SELECT count(*) FROM {schema}.{table}")
                assert cursor.fetchone() == (0,), f"{table} is not empty after the upgrade"
            cursor.execute(f"SET LOCAL search_path TO {schema}, public")
            cursor.execute("SELECT auto_serial_status_json()")
            numbered = cursor.fetchone()[0]
            numbered = json.loads(numbered) if isinstance(numbered, str) else numbered
            cursor.execute("SET LOCAL search_path TO public")
            assert numbered["enabled"] is False and numbered["generated_pieces"] == 0, numbered
            # Items kept by quantity install empty and off: no seeded row, every item still kept by serial number.
            for table in AUTO_SERIAL_ITEMS_TABLES:
                cursor.execute(f"SELECT count(*) FROM {schema}.{table}")
                assert cursor.fetchone() == (0,), f"{table} is not empty after the upgrade"
            cursor.execute(f"SET LOCAL search_path TO {schema}, public")
            cursor.execute("SELECT auto_serial_items_status_json()")
            chosen = cursor.fetchone()[0]
            chosen = json.loads(chosen) if isinstance(chosen, str) else chosen
            cursor.execute("SET LOCAL search_path TO public")
            assert chosen["enabled"] is False and chosen["items_by_quantity"] == 0, chosen
            # The invoice PDF installs empty: no details, no ready text and no note on any invoice.
            for table in INVOICE_PDF_TABLES:
                cursor.execute(f"SELECT count(*) FROM {schema}.{table}")
                assert cursor.fetchone() == (0,), f"{table} is not empty after the upgrade"
            # What the phone app has saved: nothing yet.
            cursor.execute(f"SELECT count(*) FROM {schema}.mobile_requests")
            assert cursor.fetchone() == (0,)
            # No day of the past is closed by an upgrade.
            cursor.execute(f"SELECT count(*) FROM {schema}.daily_closings")
            assert cursor.fetchone() == (0,)
            # Entries saved before they could be saved together stay as they were, each on its own.
            cursor.execute(f"SELECT to_jsonb(p) - 'entry_group_id' FROM {schema}.payments p ORDER BY payment_id")
            assert cursor.fetchall() == old_payments
            cursor.execute(f"SELECT count(*) FROM {schema}.payments WHERE entry_group_id IS NOT NULL")
            assert cursor.fetchone() == (0,)
        assert verify_company_schema(company, use_cache=False).ok
        after = audit(compare=baseline_path)
        assert after["ok"] and after["comparison"]["continuity_unchanged"]

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"UPDATE {schema}.invoice_allocation_settings SET enabled=true")
            try:
                audit(compare=baseline_path)
            except CommandError as error:
                assert str(error) == "Phase 30 production foundation audit failed"
            else:
                raise AssertionError("The audit accepted a change from default-off to enabled")
            transaction.set_rollback(True)

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"SET LOCAL search_path TO {schema}, public")
                cursor.execute("SELECT set_landed_cost_settings('{\"attach_enabled\": true}', 'phase 30', 'continuity check')")
                cursor.execute("SET LOCAL search_path TO public")
            try:
                audit(compare=baseline_path)
            except CommandError as error:
                assert str(error) == "Phase 30 production foundation audit failed"
            else:
                raise AssertionError("The audit accepted landed cost being switched on")
            transaction.set_rollback(True)

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"SET LOCAL search_path TO {schema}, public")
                cursor.execute("SELECT set_stock_location_settings("
                               "'{\"enabled\": true, \"starting_location\": \"Main\"}', 'phase 30', 'continuity check')")
                cursor.execute("SET LOCAL search_path TO public")
            try:
                audit(compare=baseline_path)
            except CommandError as error:
                assert str(error) == "Phase 30 production foundation audit failed"
            else:
                raise AssertionError("The audit accepted stock locations being switched on")
            transaction.set_rollback(True)

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"SET LOCAL search_path TO {schema}, public")
                # The fixture company has no stock document, so the option can be switched on.
                cursor.execute("SELECT set_auto_serial_settings('{\"enabled\": true}', 'phase 30', 'continuity check')")
                cursor.execute("SET LOCAL search_path TO public")
            try:
                audit(compare=baseline_path)
            except CommandError as error:
                assert str(error) == "Phase 30 production foundation audit failed"
            else:
                raise AssertionError("The audit accepted automatic serials being switched on")
            transaction.set_rollback(True)

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"SET LOCAL search_path TO {schema}, public")
                cursor.execute("SELECT set_auto_serial_items_settings('{\"enabled\": true}', 'phase 30', 'continuity check')")
                cursor.execute("SET LOCAL search_path TO public")
            try:
                audit(compare=baseline_path)
            except CommandError as error:
                assert str(error) == "Phase 30 production foundation audit failed"
            else:
                raise AssertionError("The audit accepted items kept by quantity being switched on")
            transaction.set_rollback(True)
        transaction.set_rollback(True)
    print("Phase 30 baseline, required-table enforcement and accounting continuity passed.")


if __name__ == "__main__":
    main()
