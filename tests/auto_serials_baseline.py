#!/usr/bin/env python3
"""Automatic serials continuity: seed a synthetic fixture, capture a fingerprint, compare two.

    python tests/auto_serials_baseline.py seed
    python tests/auto_serials_baseline.py capture --out /tmp/before.json
    python tests/auto_serials_baseline.py compare before.json after.json

This is the stock locations continuity tool (`stock_locations_baseline.py`, itself built on
`landed_cost_baseline.py`) with three changes:

- the only new objects `compare` accepts are automatic serial objects, so a change to a
  landed cost or stock location object counts as a difference like any other;
- `seed` adds what the automatic serials work must leave untouched and the earlier fixtures
  did not hold: one item bought on two bills at two prices, a bill and a sale with two lines,
  an edited bill, an edited sale, edited customer and vendor returns, and stock locations
  switched on, with a transfer, in the first active company only;
- `capture` also records the requests of every screen the work will change for a company
  with the option: both returns, opening stock, the linked expense attach screen, Spotlight,
  the item and party pickers and the stock location reads.

`seed` and `capture` run only inside a disposable regression review stack.
"""
import json
import re
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landed_cost_baseline as base  # noqa: E402
import stock_locations_baseline as locations  # noqa: E402

base.NEW_OBJECT = re.compile(r"auto_serial")
# Values made fresh for every request or sign-in: the linked expense page's request key and
# Spotlight's per-session scope. The earlier tools never read these screens.
PER_REQUEST = (re.compile(r'("request_key":\s*")[0-9a-f-]{36}'),
               re.compile(r'("scope":\s*")[0-9a-f]{40}'))
base.TOKENS = base.TOKENS + PER_REQUEST[:1]
_normalized_page = base.normalized


def normalized(response):
    if "json" not in response.headers.get("Content-Type", ""):
        return _normalized_page(response)
    text = response.content.decode("utf-8", "replace")
    for pattern in PER_REQUEST:
        text = pattern.sub(r"\1X", text)
    return [response.status_code, base.digest(text.encode()), "data"]


base.normalized = normalized
base.EXTRA_SAMPLES.update({
    "sale_returns": "SELECT sales_return_id FROM salesreturns ORDER BY 1 DESC LIMIT 15",
    "purchase_returns": "SELECT purchase_return_id FROM purchasereturns ORDER BY 1 DESC LIMIT 15",
    "linked_payments": "SELECT DISTINCT payment_id FROM landed_cost_links WHERE payment_id IS NOT NULL "
                       "ORDER BY 1 DESC LIMIT 5",
    "sold_serials": "SELECT serial_number FROM (SELECT pu.serial_number, row_number() OVER (ORDER BY pu.unit_id) n, "
                    "count(*) OVER () c FROM purchaseunits pu JOIN soldunits su ON su.unit_id = pu.unit_id) s "
                    "WHERE c <= 20 OR n %% GREATEST(c / 20, 1) = 0 ORDER BY n LIMIT 20",
})


def automatic_serial_screens(call, samples):
    """Every request of a screen that will look different for a company with automatic serials."""
    span = {"from": base.RANGE["from_date"], "to": base.RANGE["to_date"]}
    for page in ("/items/items-dash/", "/parties/parties-dash/", "/stock-locations/"):
        call("GET", page)
    for path in ("/saleReturn/get-sale-return-summary/", "/purchaseReturn/get-purchase-return-summary/",
                 "/sale/get-sale-summary/"):
        call("GET", path, span)
    for path in ("/items/items-list/", "/parties/parties-list/"):
        call("GET", path)
    for term in ["", *samples["items"][:5]]:
        call("GET", "/items/autocomplete-item/", {"term": term})
    for term in ["", *samples["parties"][:5]]:
        call("GET", "/parties/autocomplete-party", {"term": term})
    for action in ("current", "previous", "next"):
        for returned in samples["sale_returns"]:
            call("GET", "/saleReturn/get-sale-return/", {"action": action, "current_id": returned})
        for returned in samples["purchase_returns"]:
            call("GET", "/purchaseReturn/get-purchase-return/", {"action": action, "current_id": returned})
    for serial in samples["sold_serials"] + samples["stock_serials"][:10]:
        call("GET", f"/saleReturn/lookup/{serial}/")
        call("GET", f"/purchaseReturn/lookup/{serial}/")
    for text in [*samples["serials"][:8], *samples["items"][:5], *samples["parties"][:5], "AS BASE"]:
        call("GET", "/spotlight/search/", {"q": text})
    for payment in samples["linked_payments"]:
        entry = f"/landed-cost/payment/{payment}/"
        call("GET", entry)
        for text in ["", *samples["items"][:3], *samples["serials"][:3]]:
            call("GET", entry + "lookup/bills/", {"q": text})
        for bill in samples["purchases"][:5]:
            for method in ("equal", "value"):
                call("GET", entry + "lookup/preview/", {"bill": bill, "amount": "100", "method": method})
        call("POST", entry + "lookup/serials/", {"serials": samples["stock_serials"][:10]})
    call("GET", "/stock-locations/lookup/locations/")
    call("GET", "/stock-locations/lookup/transfers/")
    call("GET", "/stock-locations/reports/transfers/", span)
    for report in ("stock-summary", "stock-report"):
        call("GET", "/stock-locations/reports/stock/", {"report": report})
    for item in samples["items"][:5]:
        call("GET", "/stock-locations/reports/stock/", {"report": "item-detail", "item": item})
    for serial in samples["serials"][:10]:
        call("GET", "/stock-locations/reports/serial/", {"report": "serial-ledger", "serial": serial})
    call("POST", "/stock-locations/lookup/sale-serials/sale/", {"serials": samples["stock_serials"][:10]})
    for purchase in samples["purchases"][:10]:
        call("GET", f"/stock-locations/lookup/bill/purchase/{purchase}/")


base.EXTRA_HTTP.append(automatic_serial_screens)


def seed_company(company, actor, with_locations):
    """Two bills of one item at two prices, edits of every document and, once, stock locations."""
    from tenancy.utils import reset_search_path, set_search_path

    def scalar(sql, *params):
        return base.rows(sql, params)[0][0]

    def party(name):
        return scalar("SELECT party_id FROM parties WHERE party_name = %s", name)

    def bill_lines(*groups):
        return json.dumps([{"item_name": item, "qty": len(serials), "unit_price": price,
                            "serials": [{"serial": s, "comment": ""} for s in serials]}
                           for item, price, serials in groups])

    def sale_lines(*groups):
        return json.dumps([{"item_name": item, "qty": len(serials), "unit_price": price, "serials": serials}
                           for item, price, serials in groups])

    set_search_path(company.schema_name)
    try:
        if not scalar("SELECT count(*) FROM purchaseunits WHERE serial_number LIKE %s", f"SLB{company.pk}-%"):
            raise SystemExit(f"{company.schema_name}: run the stock locations seed first.")
        tag = f"ASB{company.pk}"
        if scalar("SELECT count(*) FROM purchaseunits WHERE serial_number = %s", f"{tag}-T-001"):
            return False
        vendor, customer = party("LC BASE VENDOR ONLY"), party("LC BASE CUSTOMER")
        scalar("SELECT add_item_from_json(%s::jsonb)", json.dumps({
            "item_name": "AS BASE TABLET", "sale_price": 900, "brand": "ASB", "category": "TABLETS",
            "created_by_id": str(actor.pk)}))
        t = [f"{tag}-T-{n:03d}" for n in range(1, 13)]
        p = [f"{tag}-P-{n:03d}" for n in range(1, 4)]
        first = scalar("SELECT create_purchase(%s, %s, %s::jsonb, %s)", vendor, "2026-11-20",
                       bill_lines(("AS BASE TABLET", 700, t[:5])), actor.pk)
        second = scalar("SELECT create_purchase(%s, %s, %s::jsonb, %s)", vendor, "2026-11-22",
                        bill_lines(("AS BASE TABLET", 750, t[5:10]), ("LC BASE PHONE", 1100, p)), actor.pk)
        # A bill edit: a new price, one piece added and one unsold piece removed.
        scalar("SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s)", first,
               bill_lines(("AS BASE TABLET", 710, t[:4] + [t[10]])), "LC BASE VENDOR ONLY", "2026-11-20", actor.pk)

        sale = scalar("SELECT create_sale(%s, %s, %s::jsonb, %s)", customer, "2026-11-24", sale_lines(
            ("AS BASE TABLET", 950, [t[0], t[1], t[5]]), ("LC BASE PHONE", 1700, p[:1])), actor.pk)
        # A sale edit: one tablet swapped for another and a new phone price.
        scalar("SELECT update_sale_invoice(%s, %s::jsonb, %s, %s, %s)", sale, sale_lines(
            ("AS BASE TABLET", 950, [t[0], t[1], t[6]]), ("LC BASE PHONE", 1650, p[:1])),
            "LC BASE CUSTOMER", "2026-11-24", actor.pk)

        scalar("SELECT create_sale_return(%s, %s::jsonb, %s)", "LC BASE CUSTOMER", json.dumps([t[1]]), actor.pk)
        returned = scalar("SELECT max(sales_return_id) FROM salesreturns")
        scalar("SELECT update_sale_return(%s, %s::jsonb, %s)", returned, json.dumps([t[1], t[6]]), actor.pk)
        scalar("SELECT create_purchase_return(%s, %s::jsonb, %s)", "LC BASE VENDOR ONLY",
               json.dumps([t[7]]), actor.pk)
        sent_back = scalar("SELECT max(purchase_return_id) FROM purchasereturns")
        scalar("SELECT update_purchase_return(%s, %s::jsonb, %s)", sent_back, json.dumps([t[7], t[8]]), actor.pk)

        if with_locations:
            scalar("SELECT set_stock_location_settings(%s::jsonb, 'automatic serials baseline', "
                   "'disposable fixture')", json.dumps({"enabled": True, "starting_location": "AS BASE MAIN"}))
            scalar("SELECT save_stock_location(%s::jsonb, %s)", json.dumps({"name": "AS BASE SHOP"}), actor.pk)
            main_id = scalar("SELECT location_id FROM stock_locations WHERE location_name = 'AS BASE MAIN'")
            shop_id = scalar("SELECT location_id FROM stock_locations WHERE location_name = 'AS BASE SHOP'")
            transfer = scalar("SELECT create_stock_location_transfer(%s, %s, %s, %s, %s, %s, %s)",
                              main_id, shop_id, "2026-11-25", "baseline", [t[2], t[3]], actor.pk, str(uuid4()))
            transfer_id = (transfer if isinstance(transfer, dict) else json.loads(transfer))["id"]
            scalar("SELECT receive_stock_location_transfer(%s, %s, %s, %s, %s)",
                   transfer_id, [t[2]], "2026-11-26", actor.pk, str(uuid4()))

        assert scalar("SELECT COALESCE(sum(debit), 0) - COALESCE(sum(credit), 0) FROM journallines") == 0
        assert second
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute("SET CONSTRAINTS ALL DEFERRED")
        return True
    finally:
        reset_search_path()


def run_seed(args):
    from django.db import transaction
    from tenancy.models import Company, Membership
    locations.run_seed(args)
    seeded = 0
    for company in Company.objects.filter(is_active=True, is_suspended=False).order_by("id"):
        membership = Membership.objects.filter(company=company).order_by("user_id").first()
        if membership is None or company.name == "LC Baseline Fresh":
            continue
        with transaction.atomic():
            seeded += bool(seed_company(company, membership.user, with_locations=seeded == 0))
    print(f"Added the automatic serials cases to {seeded} company schema(s).")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["seed"]:
        base.require_disposable()
        return run_seed(None)
    return base.main(argv)


if __name__ == "__main__":
    sys.exit(main())
