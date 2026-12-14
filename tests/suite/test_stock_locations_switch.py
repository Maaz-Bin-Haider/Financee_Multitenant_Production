#!/usr/bin/env python3
"""Stock locations: off by default, switched per company, kept across a reinstall."""

from io import StringIO
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
TABLES = ("stock_locations", "stock_location_settings", "stock_location_settings_history",
          "stock_location_bills", "stock_location_transfers", "stock_location_transfer_units",
          "stock_location_history", "stock_location_requests")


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
        call_command("stock_locations", action, *arguments, stdout=output, **options)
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

    def schema_refusal(company, sql, params):
        """The database's own words for a refusal in one company's schema; nothing of it is kept."""
        try:
            with transaction.atomic():
                in_schema(company, sql, params)
        except Exception as exc:
            return str(exc).splitlines()[0]
        raise AssertionError(f"{sql} {params} should have been refused in {company.schema_name}.")

    with transaction.atomic():
        existing = list(Company.objects.filter(is_active=True, provisioning_state=PROVISIONING_READY)
                        .exclude(schema_name__isnull=True).order_by("id")[:2])
        assert len(existing) == 2, "The synthetic switch test needs two existing active companies."
        first, second = existing
        for company in existing:  # start from a known state; rolled back with everything else
            for table in reversed(TABLES):
                in_schema(company, f"DELETE FROM {table}")
        name = f"Stock Locations Switch Fixture {uuid4().hex[:8]}"
        call_command("provision_tenant", name, all_features=True, stdout=StringIO())
        fresh = Company.objects.get(name=name)

        state = command("status", fresh.pk)[fresh.pk]
        assert state["enabled"] is False and state["starting_location"] is None, state
        assert state["locations"] == 0 and state["transfers"] == 0 and state["bills_with_location"] == 0, state
        for table in TABLES:
            assert in_schema(fresh, f"SELECT count(*) FROM {table}") == [(0,)], f"{table} is seeded in a new company"
        assert in_schema(fresh, "SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
                                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                                "WHERE n.nspname = current_schema() AND NOT t.tgisinternal "
                                "AND t.tgname LIKE '%%stock_location%%'") == [(0,)], "The option added a trigger."

        command("disable", first.pk, second.pk)
        assert in_schema(first, "SELECT count(*) FROM stock_location_settings") == [(0,)], \
            "Disabling what is off stored a row."
        assert "Name the starting location" in refused("enable", first.pk)
        assert "--starting-location belongs to enable" in refused("disable", first.pk, starting_location="Main")
        assert "--starting-location belongs to enable" in refused("status", first.pk, starting_location="Main")
        assert "--actor" in refused("enable", first.pk, starting_location="Main", actor=" ")
        assert "--actor" in refused("enable", first.pk, starting_location="Main", reason="")
        assert "ready schema" in refused("enable", second.pk, 2147483647, starting_location="Main")
        assert not command("status", second.pk)[second.pk]["enabled"], "A refused group changed a company."

        states = command("enable", first.pk, fresh.pk, starting_location="Main warehouse")
        assert all(states[pk]["enabled"] and states[pk]["starting_location"] == "Main warehouse"
                   and states[pk]["locations"] == 1 for pk in (first.pk, fresh.pk)), states
        assert not command("status", second.pk)[second.pk]["enabled"], "Enabling two companies switched on a third."
        for table in TABLES:
            assert in_schema(second, f"SELECT count(*) FROM {table}") == [(0,)], f"{table} gained rows in another company"
        assert in_schema(first, "SELECT location_name, is_active, is_default FROM stock_locations") \
            == [("Main warehouse", True, True)]
        # Everything the company holds is at the starting location; nothing is in shipping or unplaced.
        placed = command("status", first.pk)[first.pk]
        assert placed["pieces_in_shipping"] == 0 and placed["stock_without_location"] == 0, placed
        assert in_schema(first, "SELECT count(*) FROM stock_location_units u WHERE u.stock_state = 'in_stock'") \
            == in_schema(first, "SELECT COALESCE(sum(quantity_in_stock), 0)::bigint FROM stock_summary()")

        # An id belongs to one company. What another company keeps under it cannot be reached from here:
        # a location that exists only in the first company is unknown to the new one.
        in_schema(first, "SELECT save_stock_location(%s::jsonb, 1)", ['{"name": "Their shop"}'])
        own = in_schema(fresh, "SELECT location_id FROM stock_locations")[0][0]
        theirs = in_schema(first, "SELECT location_id FROM stock_locations WHERE location_name = 'Their shop'")[0][0]
        assert in_schema(fresh, "SELECT location_id, location_name FROM stock_locations") == [(own, "Main warehouse")] \
            and theirs != own, "A location added in one company is listed in another."
        assert "was not found" in schema_refusal(
            fresh, "SELECT save_stock_location(%s::jsonb, 1)", [json.dumps({"id": theirs, "name": "Mine now"})])
        assert "two different active locations" in schema_refusal(
            fresh, "SELECT create_stock_location_transfer(%s,%s,%s,%s,%s,%s,%s)",
            [own, theirs, "2025-07-05", "", ["ANY-SERIAL"], 1, str(uuid4())])
        assert in_schema(fresh, "SELECT stock_location_transfer_json(2147483600)") == [(None,)]
        assert in_schema(first, "SELECT location_name FROM stock_locations ORDER BY location_id") \
            == [("Main warehouse",), ("Their shop",)], "A refused request from one company changed another's locations."

        assert "cannot be changed" in refused("enable", first.pk, starting_location="Shop")
        # A group is all or nothing: the first company refuses a new starting location, so the second stays off.
        assert "cannot be changed" in refused("enable", second.pk, first.pk, starting_location="Shop")
        assert not command("status", second.pk)[second.pk]["enabled"]
        assert in_schema(second, "SELECT count(*) FROM stock_locations") == [(0,)]

        command("disable", first.pk)
        states = command("status", first.pk, fresh.pk)
        assert not states[first.pk]["enabled"] and states[fresh.pk]["enabled"]
        assert states[first.pk]["starting_location"] == "Main warehouse" and states[first.pk]["locations"] == 2, \
            "Switching off removed the company's locations."
        again = command("enable", first.pk)[first.pk]
        assert again["enabled"] and again["starting_location"] == "Main warehouse", again
        assert in_schema(first, "SELECT count(*) FROM stock_location_settings_history") == [(3,)]

        before = command("status", fresh.pk)[fresh.pk]
        history = in_schema(fresh, "SELECT count(*) FROM stock_location_settings_history")
        call_command("apply_sql_all_tenants", str(ROOT / "tenancy/sql/add_stock_locations.sql"),
                     family="serial", only=fresh.schema_name, stdout=StringIO())
        assert command("status", fresh.pk)[fresh.pk] == before, "Reinstalling changed a company's settings."
        assert in_schema(fresh, "SELECT count(*) FROM stock_location_settings_history") == history
        assert not command("status", second.pk)[second.pk]["enabled"]
        transaction.set_rollback(True)

    print("PASS: a new company starts with the option off, empty tables and no new trigger, selected companies "
          "switch independently, a refused group changes nothing, the starting location is named once, "
          "a location of one company cannot be reached from another, switching off keeps every record, "
          "and reinstalling keeps every setting.")


if __name__ == "__main__":
    if not (ROOT / "tenancy/management/commands/stock_locations.py").is_file():
        print("SKIP: the historical runtime predates stock locations.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    run()
