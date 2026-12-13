#!/usr/bin/env python3
"""Landed cost options: off by default, switched per company, kept across a reinstall."""

from io import StringIO
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
TABLES = ("landed_cost_settings", "landed_cost_settings_history", "landed_cost_links",
          "landed_cost_link_history", "landed_cost_requests")


def run():
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.db import connection, transaction
    from tenancy.models import Company, PROVISIONING_READY
    from tenancy.utils import search_path_for

    def command(action, *ids, **options):
        output = StringIO()
        arguments = []
        for company_id in ids:
            arguments.extend(["--company-id", str(company_id)])
        if action != "status":
            options = {"actor": "switch test", "reason": "synthetic isolation check", **options}
        call_command("landed_cost", action, *arguments, stdout=output, **options)
        return {row["company_id"]: row for row in json.loads(output.getvalue())}

    def refused(action, *ids, **options):
        try:
            command(action, *ids, **options)
        except CommandError as exc:
            return str(exc)
        raise AssertionError(f"{action} {ids} {options} should have been refused.")

    def in_schema(company, sql, params=None):
        with connection.cursor() as cursor:
            cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
            cursor.execute(sql, params or [])
            return cursor.fetchall() if cursor.description else None

    with transaction.atomic():
        existing = list(Company.objects.filter(is_active=True, provisioning_state=PROVISIONING_READY)
                        .exclude(schema_name__isnull=True).order_by("id")[:2])
        assert len(existing) == 2, "The synthetic switch test needs two existing active companies."
        first, second = existing
        for company in existing:  # start from a known state; rolled back with everything else
            in_schema(company, "DELETE FROM landed_cost_settings")
        name = f"Landed Cost Switch Fixture {uuid4().hex[:8]}"
        call_command("provision_tenant", name, all_features=True, stdout=StringIO())
        fresh = Company.objects.get(name=name)

        state = command("status", fresh.pk)[fresh.pk]
        assert state["attach_enabled"] is False and state["bill_shipping_enabled"] is False, state
        assert state["safeguards_installed"] is True and state["links"] == 0, state
        for table in TABLES:
            assert in_schema(fresh, f"SELECT count(*) FROM {table}") == [(0,)], f"{table} is seeded in a new company"

        command("disable", first.pk, second.pk, option="attach")
        assert in_schema(first, "SELECT count(*) FROM landed_cost_settings") == [(0,)], "Disabling what is off stored a row."
        command("enable", first.pk, fresh.pk, option="attach")
        states = command("status", first.pk, second.pk, fresh.pk)
        assert states[first.pk]["attach_enabled"] and states[fresh.pk]["attach_enabled"]
        assert not states[second.pk]["attach_enabled"], "Enabling two companies switched on a third."
        command("disable", first.pk, option="attach")
        states = command("status", first.pk, fresh.pk)
        assert not states[first.pk]["attach_enabled"] and states[fresh.pk]["attach_enabled"]

        assert "ready schema" in refused("enable", second.pk, 2147483647, option="attach")
        assert not command("status", second.pk)[second.pk]["attach_enabled"], "A refused group changed a company."
        assert "--option" in refused("enable", second.pk)
        assert "--actor" in refused("enable", second.pk, option="attach", actor=" ")
        assert "status reads only" in refused("status", second.pk, paid_from="cash")
        assert "Name a default" in refused("configure", second.pk)

        in_schema(fresh, "SELECT add_party_from_json(%s::jsonb)", [json.dumps({
            "party_name": "SWITCH SHIPPING", "party_type": "Expense", "opening_balance": 0, "balance_type": "Debit"})])
        assert "needs attaching" in refused("enable", fresh.pk, option="bill-shipping")
        assert "expense account" in refused("configure", fresh.pk, shipping_account="NO SUCH ACCOUNT")
        configured = command("configure", fresh.pk, shipping_account="SWITCH SHIPPING", paid_from="cash")[fresh.pk]
        assert configured["shipping_party"] == "SWITCH SHIPPING" and configured["paid_from_kind"] == "cash", configured
        assert not configured["bill_shipping_enabled"], "Setting the defaults switched bill shipping on."
        assert command("enable", fresh.pk, option="bill-shipping")[fresh.pk]["bill_shipping_enabled"]
        # A group is all or nothing: the second company has no defaults, so the first is not changed either.
        assert "needs attaching" in refused("enable", fresh.pk, second.pk, option="bill-shipping")
        assert "needs attaching" in refused("disable", fresh.pk, option="attach")

        before = command("status", fresh.pk)[fresh.pk]
        history = in_schema(fresh, "SELECT count(*) FROM landed_cost_settings_history")
        call_command("apply_sql_all_tenants", str(ROOT / "tenancy/sql/add_landed_cost.sql"),
                     family="serial", only=fresh.schema_name, stdout=StringIO())
        assert command("status", fresh.pk)[fresh.pk] == before, "Reinstalling changed a company's settings."
        assert in_schema(fresh, "SELECT count(*) FROM landed_cost_settings_history") == history
        assert not command("status", second.pk)[second.pk]["attach_enabled"]

        command("disable", fresh.pk, option="bill-shipping")
        off = command("disable", fresh.pk, option="attach")[fresh.pk]
        assert not off["attach_enabled"] and off["shipping_party"] == "SWITCH SHIPPING", off
        transaction.set_rollback(True)

    print("PASS: a new company starts with both options off and empty tables, selected companies switch "
          "independently, a refused group changes nothing, bill shipping needs its defaults, and reinstalling "
          "keeps every setting.")


if __name__ == "__main__":
    if not (ROOT / "tenancy/management/commands/landed_cost.py").is_file():
        print("SKIP: the historical runtime predates landed cost.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    run()
