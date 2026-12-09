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


def main():
    with transaction.atomic(), TemporaryDirectory() as directory:
        company = Company.objects.create(name=f"Phase 30 upgrade {uuid4().hex}")
        schema = connection.ops.quote_name(company.schema_name)
        with connection.cursor() as cursor:
            # The historical fixture predates the allocation views that join this table.
            cursor.execute(f"DROP VIEW {schema}.invoice_allocation_documents, {schema}.invoice_allocation_vouchers")
            cursor.execute(f"DROP TABLE {schema}.invoice_allocation_settings")
            cursor.execute(f"DROP TABLE {schema}.party_reporting_classifications")
        set_search_path(company.schema_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT add_party_from_json(%s::jsonb)", [json.dumps({
                    "party_name": "PHASE30 UPGRADE CUSTOMER",
                    "party_type": "Both",
                    "opening_balance": 1250,
                    "balance_type": "Debit",
                })])
        finally:
            reset_search_path()

        assert_fingerprint_failure(company)
        baseline = audit(before_upgrade=True)
        assert baseline["ok"]
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass(%s), to_regclass(%s)", [
                f"{company.schema_name}.party_reporting_classifications",
                f"{company.schema_name}.invoice_allocation_settings",
            ])
            assert cursor.fetchone() == (None, None)
        assert not verify_company_schema(company).ok, "The baseline must not cache a relaxed runtime check"

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"ALTER TABLE {schema}.items RENAME TO phase30_hidden_items")
            assert_fingerprint_failure(company, before_upgrade=True)
            transaction.set_rollback(True)

        baseline_path = Path(directory) / "continuity-before.json"
        baseline_path.write_text(json.dumps(baseline))
        with io.StringIO() as stdout:
            for patch in ("production_hardening.sql", "add_invoice_allocations.sql"):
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
        transaction.set_rollback(True)
    print("Phase 30 baseline, required-table enforcement and accounting continuity passed.")


if __name__ == "__main__":
    main()
