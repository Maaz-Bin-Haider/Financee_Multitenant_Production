#!/usr/bin/env python3
"""Stock locations continuity: seed a synthetic fixture, capture a fingerprint, compare two.

    python tests/stock_locations_baseline.py seed
    python tests/stock_locations_baseline.py capture --out /tmp/before.json
    python tests/stock_locations_baseline.py compare before.json after.json

This is the landed cost continuity tool (`landed_cost_baseline.py`) with three changes:

- the only new objects `compare` accepts are stock location objects, so a change to
  a landed cost object counts as a difference like any other;
- `seed` adds what the stock locations work must leave untouched and the landed cost
  fixture did not hold: expenses linked to a bill and to a serial, a bill with
  shipping, a draft reservation and a second opening stock load;
- `capture` also records the opening stock, sale, draft and landed cost requests,
  which are the screens that will show a location.

`seed` and `capture` run only inside a disposable regression review stack.
"""
import json
import re
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landed_cost_baseline as base  # noqa: E402

base.NEW_OBJECT = re.compile(r"stock_location")
base.EXTRA_SAMPLES.update({
    "stock_serials": "SELECT serial_number FROM (SELECT pu.serial_number, row_number() OVER (ORDER BY pu.unit_id) n, "
                     "count(*) OVER () c FROM purchaseunits pu WHERE pu.in_stock) s "
                     "WHERE c <= 40 OR n %% GREATEST(c / 40, 1) = 0 ORDER BY n LIMIT 40",
    "sales": "SELECT sales_invoice_id FROM salesinvoices ORDER BY 1 DESC LIMIT 25",
    "opening_loads": "SELECT purchase_invoice_id FROM purchaseinvoices WHERE is_opening ORDER BY 1 DESC LIMIT 10",
    "drafts": "SELECT draft_invoice_id FROM draftinvoices ORDER BY 1 DESC LIMIT 15",
})


def location_screens(call, samples):
    """Every request of a screen that will show, choose or depend on a location."""
    for page in ("/opening-stock/", "/draft/", "/draft/convert/screen/", "/draft/pending/screen/",
                 "/accountsReports/stock-summary/?report=stock", "/accountsReports/stock-summary/?report=item-detail"):
        call("GET", page)
    for path in ("/opening-stock/api/list/", "/draft/summary/", "/draft/pending/", "/sale/get-sale-summary/"):
        call("GET", path)
    for load in samples["opening_loads"]:
        call("GET", "/opening-stock/api/details/", {"id": load})
    for sale in samples["sales"]:
        call("GET", "/sale/get-sale/", {"action": "current", "current_id": sale})
    for draft in samples["drafts"]:
        call("GET", "/draft/get/", {"action": "current", "current_id": draft})
    serials = samples["stock_serials"] + samples["serials"][:10]
    for serial in serials:
        call("GET", f"/sale/lookup/{serial}/")
        call("GET", "/draft/serial/lookup/", {"serial": serial})
        call("GET", "/landed-cost/lookup/serial-cost/", {"report": "serial", "serial": serial})
    call("POST", "/sale/bulk-lookup/", {"serials": serials})
    call("POST", "/purchase/check-serials/", {"serials": serials[:20]})
    call("POST", "/opening-stock/api/check-serials/", {"serials": serials[:20]})
    call("GET", "/landed-cost/lookup/report/", {"from": base.RANGE["from_date"], "to": base.RANGE["to_date"]})
    for purchase in samples["purchases"][:15]:
        call("GET", f"/landed-cost/lookup/bill-cost/{purchase}/")
        call("GET", f"/landed-cost/lookup/bill-shipping/{purchase}/")


base.EXTRA_HTTP.append(location_screens)


def seed_company(company, actor):
    """Linked expenses, a bill with shipping, a draft reservation and one more opening stock load."""
    from tenancy.utils import reset_search_path, set_search_path

    def scalar(sql, *params):
        return base.rows(sql, params)[0][0]

    def party(name):
        return scalar("SELECT party_id FROM parties WHERE party_name = %s", name)

    def lines(*groups, shipping=None):
        return json.dumps([{"item_name": "LC BASE PHONE", "qty": len(serials), "unit_price": price,
                            "serials": [{"serial": s, "comment": ""} for s in serials],
                            **({} if shipping is None else {"shipping": shipping})}
                           for price, serials in groups])

    set_search_path(company.schema_name)
    try:
        if not scalar("SELECT count(*) FROM parties WHERE party_name = 'LC BASE SHIPPING'"):
            raise SystemExit(f"{company.schema_name}: run the landed cost seed first.")
        tag = f"SLB{company.pk}"
        if scalar("SELECT count(*) FROM purchaseunits WHERE serial_number = %s", f"{tag}-A-001"):
            return False
        vendor, customer = party("LC BASE VENDOR ONLY"), party("LC BASE CUSTOMER")
        a = [f"{tag}-A-{n:03d}" for n in range(1, 7)]
        b = [f"{tag}-B-{n:03d}" for n in range(1, 5)]
        day = "2026-11-10"  # after the month the landed cost seed closed
        bill_a = scalar("SELECT create_purchase(%s, %s, %s::jsonb, %s)", vendor, day, lines((1000, a)), actor.pk)
        bill_b = scalar("SELECT create_purchase(%s, %s, %s::jsonb, %s)", vendor, day, lines((1200, b)), actor.pk)
        scalar("SELECT create_opening_stock(%s::jsonb)", json.dumps({
            "as_of_date": "2026-11-01", "created_by_id": str(actor.pk),
            "items": [{"item_name": "LC BASE PHONE", "qty": 2, "unit_price": 950,
                       "serials": [{"serial": f"{tag}-O-{n:03d}", "comment": ""} for n in (1, 2)]}]}))

        # Linked expenses and shipping on a bill, with the switches left on for this company.
        scalar("SELECT set_landed_cost_settings(%s::jsonb, 'stock locations baseline', 'disposable fixture')",
               json.dumps({"attach_enabled": True}))
        scalar("SELECT set_landed_cost_settings(%s::jsonb, 'stock locations baseline', 'disposable fixture')",
               json.dumps({"shipping_party": "LC BASE SHIPPING", "paid_from_kind": "cash",
                           "bill_shipping_enabled": True}))
        for name, amount, entries in (
                ("LC BASE SHIPPING", 600, [{"target": "bill", "id": bill_a, "amount": 600, "share_method": "equal"}]),
                ("LC BASE REPAIR", 90, [{"target": "serial", "serial": a[1], "amount": 40}])):
            scalar("SELECT make_payment(%s::jsonb)", json.dumps({
                "party_name": name, "amount": amount, "method": "Cash", "payment_date": day,
                "description": f"Stock locations baseline {name.split()[-1].lower()}", "created_by_id": str(actor.pk)}))
            payment = scalar("SELECT max(payment_id) FROM payments")
            scalar("SELECT save_landed_cost_links(%s, %s, %s::jsonb, %s, %s, %s)", "payment", payment,
                   json.dumps(entries), actor.pk, "", str(uuid4()))
        scalar("SELECT save_landed_cost_bill_shipping(%s, %s::jsonb, %s::jsonb, %s)", bill_b,
               lines((1200, b), shipping=50), json.dumps({"kind": "cash"}), actor.pk)

        # One sale, one customer return and one piece back to the vendor, on stock with linked expenses.
        scalar("SELECT create_sale(%s, %s, %s::jsonb, %s)", customer, "2026-11-12", json.dumps([{
            "item_name": "LC BASE PHONE", "qty": 2, "unit_price": 1600, "serials": a[:2]}]), actor.pk)
        scalar("SELECT create_sale_return(%s, %s::jsonb, %s)", "LC BASE CUSTOMER", json.dumps([a[0]]), actor.pk)
        scalar("SELECT create_purchase_return(%s, %s::jsonb, %s)", "LC BASE VENDOR ONLY", json.dumps([a[5]]), actor.pk)
        if scalar("SELECT to_regprocedure('create_draft(bigint,date,jsonb,integer)') IS NOT NULL"):
            scalar("SELECT create_draft(%s, %s, %s::jsonb, %s)", customer, "2026-11-13", json.dumps([{
                "item_name": "LC BASE PHONE", "qty": 1, "unit_price": 1700, "serials": [b[0]]}]), actor.pk)
        assert scalar("SELECT COALESCE(sum(debit), 0) - COALESCE(sum(credit), 0) FROM journallines") == 0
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
    base.run_seed(args)
    seeded = 0
    for company in Company.objects.filter(is_active=True, is_suspended=False).order_by("id"):
        membership = Membership.objects.filter(company=company).order_by("user_id").first()
        if membership is None or company.name == "LC Baseline Fresh":
            continue
        with transaction.atomic():
            seeded += bool(seed_company(company, membership.user))
    print(f"Added the stock locations cases to {seeded} company schema(s).")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["seed"]:
        base.require_disposable()
        return run_seed(None)
    return base.main(argv)


if __name__ == "__main__":
    sys.exit(main())
