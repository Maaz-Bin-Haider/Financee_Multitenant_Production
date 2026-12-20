#!/usr/bin/env python3
"""Automatic serials for chosen items continuity: seed a fixture, capture a fingerprint, compare two.

    python tests/auto_serial_items_baseline.py seed
    python tests/auto_serial_items_baseline.py capture --out /tmp/before.json
    python tests/auto_serial_items_baseline.py compare before.json after.json

This is the automatic serials continuity tool (`auto_serials_baseline.py`) with three changes:

- the only new objects `compare` accepts are those of the option (`auto_serial_items...`), so a
  change to an automatic serials, landed cost or stock location object counts as a difference;
- `seed` adds what the earlier fixtures did not hold and this work must leave untouched: a company
  with automatic serials for every item, with opening stock, two bills, an edited bill, a sale, an
  edited sale and both returns;
- `capture` also records the item pages, the opening stock screen and the sale reads, which this
  work changes for a company with the option.

`seed` and `capture` run only inside a disposable regression review stack.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_serials_baseline as automatic  # noqa: E402
import landed_cost_baseline as base  # noqa: E402

base.NEW_OBJECT = re.compile(r"auto_serial_items")
AUTOMATIC_COMPANY = "ASI Baseline Automatic"
base.EXTRA_SAMPLES.update({
    "sales": "SELECT sales_invoice_id FROM salesinvoices ORDER BY 1 DESC LIMIT 15",
    "opening_loads": "SELECT purchase_invoice_id FROM purchaseinvoices WHERE is_opening ORDER BY 1 DESC LIMIT 5",
})


def chosen_item_screens(call, samples):
    """Every request of a screen that will look different for a company with the option."""
    for page in ("/items/add-new-item/", "/items/update-item/", "/opening-stock/"):
        call("GET", page)
    call("GET", "/opening-stock/api/list/")
    for load in samples["opening_loads"]:
        call("GET", "/opening-stock/api/details/", {"id": load})
    for action in ("current", "previous", "next"):
        for sale in samples["sales"]:
            call("GET", "/sale/get-sale/", {"action": action, "current_id": sale})
    for serial in samples["stock_serials"][:10] + samples["sold_serials"][:5]:
        call("GET", f"/sale/lookup/{serial}/")
    call("POST", "/sale/bulk-lookup/", {"serials": samples["stock_serials"][:10]})
    call("POST", "/purchase/serial-check/", {"serials": samples["serials"][:10]})
    call("POST", "/opening-stock/api/check-serials/", {"serials": samples["serials"][:10]})


base.EXTRA_HTTP.append(chosen_item_screens)


def seed_automatic_company(company, actor):
    """Opening stock, bills at two prices, a sale and both returns, each also edited, by quantity."""
    from tenancy.utils import reset_search_path, set_search_path

    def scalar(sql, *params):
        return base.rows(sql, params)[0][0]

    set_search_path(company.schema_name)
    try:
        if scalar("SELECT count(*) FROM purchaseinvoices"):
            return False
        scalar("SELECT set_auto_serial_settings('{\"enabled\": true}'::jsonb, 'chosen items baseline', "
               "'disposable fixture')")
        for name, kind in (("ASI BASE VENDOR", "Vendor"), ("ASI BASE CUSTOMER", "Customer")):
            scalar("SELECT add_party_from_json(%s::jsonb)", json.dumps({
                "party_name": name, "party_type": kind, "opening_balance": 0, "balance_type": "Debit",
                "created_by_id": str(actor.pk)}))
        for name, price in (("ASI BASE COVER", 90), ("ASI BASE CABLE", 40)):
            scalar("SELECT add_item_from_json(%s::jsonb)", json.dumps({
                "item_name": name, "sale_price": price, "brand": "ASI", "category": "ACCESSORIES",
                "created_by_id": str(actor.pk)}))
        vendor = scalar("SELECT party_id FROM parties WHERE party_name = 'ASI BASE VENDOR'")
        customer = scalar("SELECT party_id FROM parties WHERE party_name = 'ASI BASE CUSTOMER'")

        def lines(*groups):
            return json.dumps([{"item_name": item, "qty": qty, "unit_price": price} for item, qty, price in groups])

        scalar("SELECT auto_serial_create_opening_stock(%s::jsonb)", json.dumps({
            "as_of_date": "2026-11-01", "created_by": actor.pk,
            "items": [{"item_name": "ASI BASE COVER", "qty": 6, "unit_price": 40}]}))
        first = scalar("SELECT auto_serial_create_purchase(%s, %s, %s::jsonb, %s)", vendor, "2026-11-20",
                       lines(("ASI BASE COVER", 10, 50), ("ASI BASE CABLE", 8, 20)), actor.pk)
        scalar("SELECT auto_serial_create_purchase(%s, %s, %s::jsonb, %s)", vendor, "2026-11-22",
               lines(("ASI BASE COVER", 5, 55)), actor.pk)
        scalar("SELECT auto_serial_update_purchase(%s, %s::jsonb, %s, %s, %s)", first,
               lines(("ASI BASE COVER", 12, 50), ("ASI BASE CABLE", 7, 21)), "ASI BASE VENDOR", "2026-11-20", actor.pk)
        sale = scalar("SELECT auto_serial_create_sale(%s, %s, %s::jsonb, %s)", customer, "2026-11-24",
                      lines(("ASI BASE COVER", 9, 90), ("ASI BASE CABLE", 2, 40)), actor.pk)
        scalar("SELECT auto_serial_update_sale(%s, %s::jsonb, %s, %s, %s)", sale,
               lines(("ASI BASE COVER", 10, 92), ("ASI BASE CABLE", 2, 40)), "ASI BASE CUSTOMER", "2026-11-24", actor.pk)
        returned = scalar("SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)", "ASI BASE CUSTOMER",
                          json.dumps([{"invoice_id": sale, "item_name": "ASI BASE COVER", "qty": 1}]), actor.pk)
        scalar("SELECT auto_serial_update_sale_return(%s, %s::jsonb, %s)", returned,
               json.dumps([{"invoice_id": sale, "item_name": "ASI BASE COVER", "qty": 2}]), actor.pk)
        sent_back = scalar("SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)", "ASI BASE VENDOR",
                           json.dumps([{"bill_id": first, "item_name": "ASI BASE CABLE", "qty": 1}]), actor.pk)
        scalar("SELECT auto_serial_update_purchase_return(%s, %s::jsonb, %s)", sent_back,
               json.dumps([{"bill_id": first, "item_name": "ASI BASE CABLE", "qty": 2}]), actor.pk)

        assert scalar("SELECT COALESCE(sum(debit), 0) - COALESCE(sum(credit), 0) FROM journallines") == 0
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute("SET CONSTRAINTS ALL DEFERRED")
        return True
    finally:
        reset_search_path()


def run_seed(args):
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.core.management import call_command
    from django.db import transaction
    from tenancy.models import Company, Membership
    if Company.objects.filter(name=AUTOMATIC_COMPANY).exists():
        # The earlier fixtures enter typed serials into every active company: once, before this one exists.
        print("The fixture is already seeded.")
        return 0
    automatic.run_seed(args)
    owner, _ = get_user_model().objects.get_or_create(username="asi_automatic_owner")
    owner.set_unusable_password()
    owner.save()
    owner.user_permissions.set(Permission.objects.all())
    call_command("provision_tenant", AUTOMATIC_COMPANY, owner="asi_automatic_owner", all_features=True)
    company = Company.objects.get(name=AUTOMATIC_COMPANY)
    actor = Membership.objects.filter(company=company).order_by("user_id").first().user
    with transaction.atomic():
        seeded = seed_automatic_company(company, actor)
    print(f"The company with automatic serials for every item: {'seeded' if seeded else 'already there'}.")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["seed"]:
        base.require_disposable()
        return run_seed(None)
    return base.main(argv)


if __name__ == "__main__":
    sys.exit(main())
