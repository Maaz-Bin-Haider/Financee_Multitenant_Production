#!/usr/bin/env python3
"""Tenant-local default-off and independent operator switches."""

from io import StringIO
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]


def run():
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.db import transaction
    from tenancy.models import Company, PROVISIONING_READY

    def switch(action, *ids):
        output = StringIO()
        command_args = []
        for company_id in ids:
            command_args.extend(["--company-id", str(company_id)])
        if action != "status":
            command_args.extend(["--actor", "switch test", "--reason", "synthetic isolation check"])
        call_command("invoice_allocations", action, *command_args, stdout=output)
        return {row["company_id"]: row for row in json.loads(output.getvalue())}

    with transaction.atomic():
        existing = list(Company.objects.filter(is_active=True, provisioning_state=PROVISIONING_READY)
                        .exclude(schema_name__isnull=True).order_by("id").values_list("id", flat=True)[:2])
        assert len(existing) == 2, "The synthetic switch test needs two existing active companies."
        first, second = existing
        name = f"Allocation Switch Fixture {uuid4().hex[:8]}"
        call_command("provision_tenant", name, all_features=True, stdout=StringIO())
        fresh = Company.objects.get(name=name)
        fresh_state = switch("status", fresh.pk)[fresh.pk]
        assert not fresh_state["enabled"]
        assert fresh_state["sale_cutover_id"] is None

        switch("disable", first, second)
        switch("enable", first, fresh.pk)
        states = switch("status", first, second, fresh.pk)
        assert states[first]["enabled"] and states[fresh.pk]["enabled"] and not states[second]["enabled"]
        switch("disable", first)
        assert not switch("status", first, second, fresh.pk)[first]["enabled"]
        assert switch("status", fresh.pk)[fresh.pk]["enabled"]
        try:
            switch("enable", second, 2147483647)
        except CommandError:
            pass
        else:
            raise AssertionError("An invalid company ID should reject the requested group.")
        assert not switch("status", second)[second]["enabled"]
        call_command("apply_sql_all_tenants", str(ROOT / "tenancy/sql/add_invoice_allocations.sql"),
                     family="serial", only=fresh.schema_name, stdout=StringIO())
        assert switch("status", fresh.pk)[fresh.pk] == states[fresh.pk]
        transaction.set_rollback(True)

    print("PASS: fresh broad-preset company starts off, selected tenants toggle independently, "
          "invalid targets change nothing, and reinstalling preserves the explicit opt-in.")


if __name__ == "__main__":
    if not (ROOT / "tenancy/management/commands/invoice_allocations.py").is_file():
        print("SKIP: the historical runtime predates invoice allocation.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    run()
