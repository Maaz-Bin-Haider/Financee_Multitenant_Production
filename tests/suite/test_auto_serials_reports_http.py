#!/usr/bin/env python3
"""Automatic serials through the Django runtime: reports, dashboard, Spotlight and linked expenses.

A company of its own, provisioned for this module and dropped at the end, loads
the plan's acceptance example through its screens, with a serial typed on the
sale line and a freight payment attached to the bill. It then reads every
report, dashboard widget, picker, Spotlight search and linked-expense screen
that company can open, and checks that:

- Stock Serial Wise, the four Serial Ledgers and Item Detail are hidden and
  their requests refused, whatever their switches say;
- Stock Worth, Item History and Sale-wise Profit come by bill line, document
  line and sale line, with the reports' own totals;
- the Detailed Ledger shows each document by item and quantity;
- Spotlight has no serial results, and finds a sale by the serial typed on it;
- linked expenses are attached to a bill only, and shown by bill line;
- no response to that company carries a serial number.

A company without the option keeps every one of these as it was.
"""

from datetime import date
from decimal import Decimal
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from _invoice_lists import check_quantity_lists

ROOT = Path(__file__).resolve().parents[2]
GROUP = "automatic serials reports"
PATCH = ROOT / "tenancy/sql/add_auto_serials.sql"
GENERATED = re.compile(rb"AS-\d{10}")
R = "/accountsReports/"
NOTE = "IMEI 356789012345678"
SPAN = {"from_date": "2025-01-01", "to_date": "2026-12-31"}
HIDDEN = {"stock-report/": "btn-stock", "serial-ledger/": "btn-serial",
          "serial-ledger-sold-flag/": "seril-ledger-with-sold-flag",
          "serial-ledger-purchase-only/": "btn-serial-purchase-only",
          "serial-ledger-sale-only/": "btn-serial-sale-only", "item-detail/": "btn-item-detail"}


def run(t, other_schema):
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    other = Company.objects.get(schema_name=other_schema)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    bodies = []

    def member(*codenames, superuser=False, on=company):
        user = get_user_model().objects.create(username=f"auto_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        Membership.objects.create(user=user, company=on)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    def kept(response):
        if response.get("Content-Type", "").startswith(("application/json", "text/html")):
            bodies.append((response.request.get("PATH_INFO"), response.content))
        return response

    def post(session, url, payload):
        return kept(session.post(url, json.dumps(payload), content_type="application/json"))

    def get(session, url, params=None):
        return kept(session.get(url, params or {}))

    def features(page):
        found = re.search(rb'<script id="financee-features" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else {}

    def details(row):
        """A ledger row's document panel: the view sends it as JSON text, as the page expects."""
        value = row.get("invoice_details")
        return (json.loads(value) if isinstance(value, str) else value) or {}

    def reports_data(page):
        found = re.search(rb'<script id="auto-serials-reports-data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else None

    # The company: the option and linked expenses on, a vendor, a customer, a freight account, two items.
    t.call_json("SELECT set_auto_serial_settings(%s::jsonb, 'reports test', 'disposable company')",
                [json.dumps({"enabled": True})])
    t.call_json("SELECT set_landed_cost_settings(%s::jsonb, 'reports test', 'disposable company')",
                [json.dumps({"attach_enabled": True})])
    vendor = t.add_party("Vendor", name=t.name("AUTO REPORT VENDOR"))
    buyer = t.add_party("Customer", name=t.name("AUTO REPORT CUSTOMER"))
    freight = t.add_party("Expense", name=t.name("AUTO REPORT FREIGHT"))
    a10 = t.add_item(name=t.name("AUTO REPORT A10"), sale_price=41000)
    cover = t.add_item(name=t.name("AUTO REPORT COVER"), sale_price=800)
    owner = member(superuser=True)

    # ── The acceptance example, through the screens ─────────────────────
    post(owner, "/opening-stock/api/create/", {"as_of_date": "2025-12-01",
                                               "items": [{"item_name": a10, "qty": 5, "unit_price": 30000}]})
    bought = post(owner, "/purchase/purchasing/", {
        "party_name": vendor, "purchase_date": "2025-12-10", "action": "submit", "purchase_type": "credit",
        "description": "", "items": [{"item_name": a10, "qty": 10, "unit_price": 32000},
                                     {"item_name": cover, "qty": 3, "unit_price": 500}]}).json()
    bill = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE NOT is_opening")
    opening = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE is_opening")
    sold = post(owner, "/sale/sales/", {
        "party_name": buyer, "sale_date": "2025-12-12", "action": "submit", "description": "", "sale_type": "credit",
        "items": [{"item_name": a10, "qty": 7, "unit_price": 40000, "notes": [NOTE]},
                  {"item_name": cover, "qty": 1, "unit_price": 900}]}).json()
    sale = sold.get("sale_id")
    back = post(owner, "/saleReturn/create-sale-return/", {
        "action": "submit", "party_name": buyer, "return_date": "2025-12-13", "description": "", "return_id": "",
        "lines": [{"invoice_id": sale, "item_name": a10, "qty": 2}]}).json()
    away = post(owner, "/purchaseReturn/create-purchase-return/", {
        "action": "submit", "party_name": vendor, "return_date": "2025-12-14", "description": "", "return_id": "",
        "lines": [{"bill_id": bill, "item_name": a10, "qty": 3}]}).json()
    t.payment(freight, 1300, date="2025-12-11", ref="FRT-1")
    payment = t.one("SELECT max(payment_id) FROM payments")
    attached = post(owner, f"/landed-cost/payment/{payment}/", {
        "request_key": str(uuid4()), "reason": "freight",
        "links": [{"target": "bill", "id": bill, "amount": "1300.00", "share_method": "equal"}]}).json()
    t.check(g, "the example is in through the screens, with 1,300 of freight attached to the bill",
            bought.get("success") is True and sale and back.get("success") is True and away.get("success") is True
            and attached.get("ok") is True and attached.get("status") == "attached",
            f"{bought} {sold} {back} {away} {attached}")

    # ── The lists of Invoices & Bills ───────────────────────────────────
    read = lambda path, params: get(owner, path, params)
    check_quantity_lists(t, g, read, "sale", sale, [(a10, 7), (cover, 1)])
    check_quantity_lists(t, g, read, "purchase", bill, [(a10, 10), (cover, 3)])

    # ── Reports that list serials are hidden ────────────────────────────
    page = get(owner, R + "stock-summary/")
    shown = features(page.content).get("stock_reports", {}).get("subs", {})
    t.check(g, "the stock reports page lists no serial report, whatever their switches say",
            page.status_code == 200 and b'data-report="summary"' in page.content
            and b'data-report="worth"' in page.content and b'data-report="history"' in page.content
            and not any(f'data-report="{name}"'.encode() in page.content
                        for name in ("stock", "serial", "seril-ledger-with-sold-flag", "serial-purchase-only",
                                     "serial-sale-only", "item-detail"))
            and shown.get("stock_summary") is True and shown.get("stock_worth") is True
            and not any(shown.get(sub) for sub in ("stock_report", "serial_ledger", "serial_ledger_sold_flag",
                                                    "serial_ledger_purchase_only", "serial_ledger_sale_only",
                                                    "item_detail")), str(shown))
    serial = t.one("SELECT serial_number FROM purchaseunits ORDER BY unit_id LIMIT 1")
    refused = []
    for route in HIDDEN:
        answer = post(owner, R + route, {"serial": serial, "item_name": a10})
        refused.append((route, answer.status_code))
    t.check(g, "a hidden report's requests are refused", all(status == 403 for _, status in refused), str(refused))
    opened = owner.get(R + "serial-ledger/")
    t.check(g, "opening a hidden report goes to the Stock Report", opened.status_code == 302
            and opened["Location"] == R + "stock-summary/", opened.get("Location"))
    t.check(g, "the stock reports page's subtitle names no serial report",
            b"Item history, stock worth" in page.content and b"Item history, serial ledger" not in page.content)
    data = reports_data(page.content)
    t.check(g, "the stock reports page names the new columns in the page's language",
            data and data["page"] == "stock" and data["labels"]["bill_id"] == "Bill"
            and b"js/auto_serial_reports" in page.content, str(data)[:200])

    # ── Stock Worth by bill line ────────────────────────────────────────
    worth = post(owner, R + "stock-worth-report/", {}).json()
    t.check(g, "Stock Worth: one row for each bill line in stock, with linked expenses and final cost",
            [(r["item_name"], r["quantity"], r["bill_id"], r["pieces"], float(r["purchase_price"]),
              float(r["purchase_value"]), float(r["linked_expenses"]), float(r["final_cost"])) for r in worth]
            == [(a10, "7", bill, 7, 32000.0, 224000.0, 700.0, 224700.0),
                (cover, "2", bill, 2, 500.0, 1000.0, 200.0, 1200.0)]
            and "serial_number" not in worth[0], str(worth)[:400])
    per_piece = t.has_function("auto_serial_piece_cost")   # the image the cleanup gate tests first has no such figure
    # A build before 2026-12-18 still sends the item number, market price and running totals.
    trimmed = t.has_function("auto_serial_item_history_expenses")
    if trimmed:
        t.check(g, "Stock Worth: no item number, market price or running total; the page adds the totals",
                [list(r) for r in worth] == [["item_name", "quantity", "bill_id", "bill_date", "pieces", "purchase_price",
                                              "final_cost_per_piece", "purchase_value", "linked_expenses",
                                              "final_cost"]] * 2
                and sum(r["pieces"] for r in worth) == 9
                and sum(Decimal(r["purchase_value"]) for r in worth) == Decimal("225000")
                and sum(Decimal(r["final_cost"]) for r in worth) == Decimal("225900"), str(worth)[:400])
        summary = post(owner, R + "stock-summary/", {}).json()
        t.check(g, "Stock Summary: no item number and no drafts, which the company cannot keep",
                summary and all(list(r) == ["item_name", "category", "brand", "quantity_in_stock"] for r in summary)
                and {r["item_name"]: r["quantity_in_stock"] for r in summary}.get(a10) == 7, str(summary)[:300])
    else:
        t.check(g, "Stock Worth's running totals end at the stock's value: 225,000 bought, 225,900 final",
                float(worth[-1]["running_total_purchase"]) == 225000.0
                and float(worth[-1]["running_total_final"]) == 225900.0
                and float(worth[-1]["running_total_market"]) == 7 * 41000 + 2 * 800)
    if per_piece:
        t.check(g, "Stock Worth: what one piece of each line costs in the end, next to its purchase price",
                [(r["item_name"], float(r["purchase_price"]), float(r["final_cost_per_piece"])) for r in worth]
                == [(a10, 32000.0, 32100.0), (cover, 500.0, 600.0)]
                and (list(worth[0])[5:7] if trimmed else list(worth[0])[6:8]) == ["purchase_price", "final_cost_per_piece"]
                and data["labels"]["final_cost_per_piece"] == "Final cost per piece", str(worth)[:400])

    # ── Item History by document line ───────────────────────────────────
    history = post(owner, R + "item-history/", {"item_name": a10.lower(), **SPAN}).json()
    # The image the cleanup gate tests first lists no returns.
    returns = [("SALE RETURN", t.one("SELECT max(sales_return_id) FROM salesreturns"), 2, 40000.0, None),
               ("PURCHASE RETURN", t.one("SELECT max(purchase_return_id) FROM purchasereturns"), 3, 32000.0, None)
               ] if t.has_function("ledger_opening_balance") else []
    t.check(g, "Item History: the opening load, the bill, the sale and the returns, each as one line with its quantity",
            [(r["transaction_type"], r["document_id"], r["quantity"], float(r["price"]), r["serial_note"])
             for r in history] == [("PURCHASE", opening, 5, 30000.0, None), ("PURCHASE", bill, 10, 32000.0, None),
                                   ("SALE", sale, 7, 40000.0, NOTE), *returns]
            and "serial_number" not in history[0], str(history)[:400])
    if per_piece:
        t.check(g, "Item History: what one piece of each purchase costs in the end; no other line has such a figure",
                [(r["transaction_type"], r["final_cost_per_piece"] and float(r["final_cost_per_piece"])) for r in history]
                == [("PURCHASE", 30000.0), ("PURCHASE", 32100.0), ("SALE", None), *((row[0], None) for row in returns)]
                and [k for k in history[0] if k in ("price", "final_cost_per_piece")] == ["price", "final_cost_per_piece"],
                str(history)[:400])
    if trimmed:
        t.check(g, "Item History: a purchase names each linked expense with its voucher and the amount the line "
                   "carries (1,000 of the 1,300 freight for 10 of the bill's 13 pieces); no other line names one",
                [(r["transaction_type"], r["linked_expenses"]) for r in history]
                == [("PURCHASE", None), ("PURCHASE", f"{freight} (FRT-1) 1000.00"), ("SALE", None),
                    *((row[0], None) for row in returns)]
                and list(history[0])[6:9] == ["price", "linked_expenses", "final_cost_per_piece"], str(history)[:400])

    # ── Sale-wise Profit by sale line ───────────────────────────────────
    wise = get(owner, "/sales-reports/api/sale-wise/", {"from": "2025-01-01", "to": "2026-12-31"}).json()
    t.check(g, "Sale-wise Profit: one row for each sale line, the returned pieces left out",
            [(r["invoice_id"], r["item_name"], r["quantity"], float(r["sale_price"]), float(r["purchase_price"]),
              r["serial_note"]) for r in wise.get("rows", [])]
            == [(sale, a10, 5, 200000.0, 150000.0, NOTE), (sale, cover, 1, 900.0, 500.0, None)]
            and wise["totals"] == {"units": 6, "revenue": 200900.0, "cost": 150500.0, "profit": 50400.0,
                                   "margin_pct": 25.09}, str(wise)[:500])
    sales_page = get(owner, "/sales-reports/")
    data = reports_data(sales_page.content)
    t.check(g, "the sales reports page gives Sale-wise Profit its columns by line",
            sales_page.status_code == 200 and data and data["page"] == "sales"
            and data["labels"]["serial_note"] == "Serial", str(data)[:200])

    # ── Income Statement: the cost of the goods sold, not of the bills ──
    # Over everything: sales of 280,900 less the 80,000 returned; the pieces sold cost 214,500 (5 x 30,000,
    # 2 x 32,000 and a cover at 500) less the 64,000 of the 2 returned, so 150,500, as Sale-wise Profit has it.
    income = post(owner, R + "monthly-income/", {"from_date": "2025-01-01", "to_date": "2100-12-31"}).json()
    t.check(g, "Income Statement: cost of goods sold in place of purchases, matching Sale-wise Profit",
            income.get("cost_basis") == "sold" and "total_purchases" not in income
            and [float(income[k]) for k in ("sales_gross", "sales_returns", "total_sales", "cogs_gross",
                                            "cogs_returns", "total_cogs", "gross_profit")]
            == [280900.0, 80000.0, 200900.0, 214500.0, 64000.0, 150500.0, 50400.0]
            and float(income["profit_loss"]) == round(50400.0 - float(income["total_expenses"]), 2),
            str(income)[:400])
    monthly_page = get(owner, R + "monthly-income/")
    data = reports_data(monthly_page.content)
    t.check(g, "the monthly reports page shows the Income Statement with the cost of goods sold",
            monthly_page.status_code == 200 and data and data["page"] == "monthly"
            and data["labels"]["cogs"] == "Cost of Goods Sold"
            and data["labels"]["profit_formula"] == "(Sales − Cost of Goods Sold − Expenses)", str(data)[:200])

    # ── The ledgers ─────────────────────────────────────────────────────
    ledger = post(owner, R + "detailed-ledger2/", {"party_name": buyer, **SPAN}).json()
    if not isinstance(ledger, list):
        raise AssertionError(f"Detailed Ledger answered {ledger}")
    panels = {details(row)["type"]: details(row) for row in ledger
              if details(row).get("type") in ("Sale Invoice", "Sale Return")}
    t.check(g, "Detailed Ledger: the sale by item and quantity, with the serial typed on its line",
            panels.get("Sale Invoice", {}).get("by_item") is True
            and panels["Sale Invoice"]["items"] == [
                {"item_name": a10, "qty": 7, "unit_price": 40000, "line_total": 280000,
                 "serials": [{"serial": NOTE}]},
                {"item_name": cover, "qty": 1, "unit_price": 900, "line_total": 900}], str(panels)[:400])
    t.check(g, "Detailed Ledger: the customer return by item and quantity",
            panels.get("Sale Return", {}).get("items") == [{"item_name": a10, "qty": 2, "unit_price": 40000,
                                                            "line_total": 80000}])
    vendor_ledger = post(owner, R + "detailed-ledger2/", {"party_name": vendor, **SPAN}).json()
    kinds = {details(row)["type"]: details(row)["items"] for row in vendor_ledger if details(row).get("by_item")}
    t.check(g, "Detailed Ledger: the bill and the return to the vendor by item and quantity",
            kinds.get("Purchase Invoice") == [
                {"item_name": a10, "qty": 10, "unit_price": 32000, "line_total": 320000},
                {"item_name": cover, "qty": 3, "unit_price": 500, "line_total": 1500}]
            and kinds.get("Purchase Return") == [{"item_name": a10, "qty": 3, "unit_price": 32000,
                                                  "line_total": 96000}], str(kinds)[:400])
    party_ledger = post(owner, R + "detailed-ledger/", {"party_name": freight, **SPAN})
    t.check(g, "Party Ledger of the freight account reads as before", party_ledger.status_code == 200
            and len(party_ledger.json()) > 0, party_ledger.content[:300])

    # ── Spotlight ───────────────────────────────────────────────────────
    def spotlight(q, kind=""):
        return get(owner, "/spotlight/search/", {"q": q, **({"kind": kind} if kind else {})}).json()

    groups = {group["key"]: group for group in spotlight("serial")["groups"]}
    t.check(g, "Spotlight lists no serial report among its pages",
            not any(row["id"] in ("stock_serial", "serial", "serial_purchase", "serial_sale", "serial_flag", "detail")
                    for row in groups.get("pages", {}).get("results", [])), str(groups.get("pages"))[:300])
    t.check(g, "Spotlight has no serial results, even for a generated number",
            "serial" not in {group["key"] for group in spotlight(serial)["groups"]}
            and spotlight(serial[:6], "serial")["groups"] == []
            and get(owner, "/spotlight/resolve/", {"kind": "serial", "id": 1}).status_code == 403)
    for typed in ("356789012345678", "imei 3567", "#" + str(sale)):
        found = {group["key"]: group for group in spotlight(typed)["groups"]}
        t.check(g, f"Spotlight finds the sale by {typed!r}",
                [str(row["id"]) for row in found.get("sale", {}).get("results", [])] == [str(sale)], str(found)[:300])

    # ── Linked expenses ─────────────────────────────────────────────────
    done = get(owner, f"/landed-cost/payment/{payment}/")
    t.check(g, "an attached expense lists its bill, shared between pieces",
            done.status_code == 200 and b"Share between pieces" in done.content
            and b"Share between serials" not in done.content and b"data-serial=" not in done.content)
    t.payment(freight, 200, date="2025-12-13", ref="FRT-2")
    second = t.one("SELECT max(payment_id) FROM payments")
    entry = get(owner, f"/landed-cost/payment/{second}/")
    t.check(g, "the attach screen offers a bill or an opening stock load only, found without serials",
            entry.status_code == 200 and b"data-landed-cost-serials" not in entry.content
            and b"Bill number, vendor or date" in entry.content and b"every piece on the bill" in entry.content
            and b"Share between pieces" in entry.content and b"Share between serials" not in entry.content)
    bills = get(owner, f"/landed-cost/payment/{second}/lookup/bills/", {"q": vendor[:8]}).json()
    by_serial = get(owner, f"/landed-cost/payment/{second}/lookup/bills/", {"q": serial}).json()
    t.check(g, "a bill is found by its vendor, never by a serial on it",
            bill in [found["id"] for found in bills.get("bills", [])] and by_serial.get("bills") == [])
    preview = get(owner, f"/landed-cost/payment/{second}/lookup/preview/", {"bill": bill, "amount": "130.00"}).json()
    t.check(g, "the preview shares the amount by bill line",
            "shares" not in preview and [(line["item_name"], line["qty"], float(line["purchase_cost"]),
                                          float(line["share"])) for line in preview.get("lines", [])]
            == [(a10, 10, 320000.0, 100.0), (cover, 3, 1500.0, 30.0)], str(preview)[:300])
    pieces = post(owner, f"/landed-cost/payment/{second}/lookup/serials/", {"serials": [serial]})
    one_piece = post(owner, f"/landed-cost/payment/{second}/", {
        "request_key": str(uuid4()), "reason": "",
        "links": [{"target": "serial", "serial": serial, "amount": "50.00"}]})
    bills_only = "With automatic serials, an expense is attached to a purchase bill or an opening stock load."
    t.check(g, "attaching to particular pieces is refused, in words about bills",
            pieces.status_code == 403 and pieces.json().get("message") == bills_only
            and one_piece.status_code == 409 and one_piece.json().get("message") == bills_only
            and t.one("SELECT count(*) FROM landed_cost_links WHERE unit_id IS NOT NULL") == 0,
            f"{pieces.content[:200]} {one_piece.content[:200]}")
    owner.cookies[django_settings.LANGUAGE_COOKIE_NAME] = "ur"
    in_urdu = post(owner, f"/landed-cost/payment/{second}/lookup/serials/", {"serials": [serial]}).json()
    owner.cookies[django_settings.LANGUAGE_COOKIE_NAME] = "en"
    t.check(g, "that refusal reaches an Urdu user in Urdu",
            in_urdu.get("message") and in_urdu["message"] != bills_only, str(in_urdu))
    if t.has_function("party_opening_account"):  # an older build removes nothing while the option is off
        def attach(amount, reason=""):
            return post(owner, f"/landed-cost/payment/{second}/", {"request_key": str(uuid4()), "reason": reason,
                                                                   "links": [{"target": "bill", "id": bill, "amount": amount}]})

        def option(enabled):
            t.call_json("SELECT set_landed_cost_settings(%s::jsonb, 'reports test', 'disposable company')",
                        [json.dumps({"attach_enabled": enabled})])

        attach("130.00")
        option(False)
        held = t.one("SELECT sum(amount) FROM landed_cost_links WHERE payment_id = %s", [second])
        smaller = attach("100.00", "less").status_code
        shown = get(owner, f"/landed-cost/payment/{second}/")
        gone = attach("0", "switched off").json()
        option(True)
        t.check(g, "with linked expenses switched off, what is attached can only be removed",
                held == 130 and smaller == 409 and b"can only be removed" in shown.content
                and gone.get("ok") is True and "next" in gone
                and not t.q("SELECT 1 FROM landed_cost_links WHERE payment_id = %s", [second]), str((held, smaller, gone)))
    cost = get(owner, f"/landed-cost/lookup/bill-cost/{bill}/").json()
    t.check(g, "the bill's linked expenses by line: quantity, cost, expenses, final cost and where the pieces are",
            "serials" not in cost and [(l["item_name"], l["qty"], float(l["purchase_cost"]), float(l["expenses"]),
                                        float(l["final_cost"]), l["in_stock"], l["sold"], l["returned"])
                                       for l in cost.get("lines", [])]
            == [(a10, 10, 320000.0, 1000.0, 321000.0, 7, 0, 3), (cover, 3, 1500.0, 300.0, 1800.0, 2, 1, 0)],
            str(cost)[:400])
    if per_piece:
        t.check(g, "the bill's panel: what one piece of each line costs in the end, as in the two reports",
                [float(l["final_cost_per_piece"]) for l in cost["lines"]] == [32100.0, 600.0], str(cost["lines"])[:400])
    breakdown = get(owner, "/landed-cost/lookup/serial-cost/", {"report": "serial-ledger", "serial": serial})
    t.check(g, "a serial's cost breakdown is refused", breakdown.status_code == 403)
    listed = get(owner, "/landed-cost/lookup/report/", {"from": "2025-01-01", "to": "2026-12-31"}).json()
    filtered = get(owner, "/landed-cost/lookup/report/", {"from": "2025-01-01", "to": "2026-12-31",
                                                         "serial": "NO SUCH PIECE"}).json()
    t.check(g, "the Linked Expenses report has no serial filter",
            listed.get("ok") is True and filtered.get("rows") == listed.get("rows") and len(listed["rows"]) == 2,
            str(filtered)[:300])
    # The report is a tab of Invoices & Bills since 2026-12-23; the image before it has it on the stock reports page.
    tab = get(owner, "/invoices-and-bills/linked-expenses/")
    linked_page = (tab if tab.status_code == 200 else page).content
    t.check(g, "the Linked Expenses report is sent without its serial filter", b'"no_serials": true' in linked_page)
    if t.has_function("auto_serial_linked_expense_bills_json"):
        # Since 2026-12-18 the report opens each voucher's bills, with their vendor and the items it reached,
        # and a voucher with something left to attach opens its attach screen, for a user who may attach.
        opens = f"/purchase/purchasing/?landed_cost_bill={bill}"
        paid = next((row for row in listed["rows"] if row["kind"] == "payment" and row["id"] == payment), {})
        left = next((row for row in listed["rows"] if row["kind"] == "payment" and row["id"] == second), {})
        t.check(g, "Linked Expenses: the freight opens its bill, with the vendor and each line's pieces and costs",
                [(each["bill_id"], each["vendor"], each["url"],
                  [(line["item_name"], line["pieces"], float(line["amount"]), float(line["per_piece"]),
                    float(line["final_cost_per_piece"])) for line in each["lines"]])
                 for each in paid.get("bills", [])]
                == [(bill, vendor, opens, [(a10, 10, 1000.0, 100.0, 32100.0), (cover, 3, 300.0, 100.0, 600.0)])]
                and [target.get("bill_url") for target in paid.get("shown", [])] == [opens]
                and paid.get("attach_url") is None, str(paid)[:600])
        t.check(g, "Linked Expenses: an expense not attached yet opens its attach screen",
                left.get("bills") == [] and left.get("attach_url") == f"/landed-cost/payment/{second}/", str(left)[:300])
        looker = member("view_stock_reports_page", "view_payment", "view_purchase")
        seen = get(looker, "/landed-cost/lookup/report/", {"from": "2025-01-01", "to": "2026-12-31"}).json()
        theirs = {(row["kind"], row["id"]): row for row in seen.get("rows", [])}
        t.check(g, "Linked Expenses: a user who may not attach is offered no attach screen",
                (("payment", payment) in theirs and theirs[("payment", payment)]["bills"]
                 and all(row["attach_url"] is None for row in theirs.values())), str(seen)[:300])
        t.check(g, "the report's page sends the seven columns' labels",
                b'"where_now": "Where it is now"' in linked_page and b'"attach_rest": "Attach the rest"' in linked_page)
    purchase_page = get(owner, "/purchase/purchasing/")
    from landed_cost.reports import AUTO_LABELS
    if "expense_per_piece" in AUTO_LABELS:
        # Since 2026-12-18 the panel reads as a sum: the bill's figures first, the expenses with their total,
        # then each line's purchase price + expense per piece = final cost per piece, and a short note.
        wanted = {"each_line": "Each line", "expense_per_piece": "Expense per piece", "shared": "Shared",
                  "total_expenses": "Total expenses", "final_cost_per_piece": "Final cost per piece",
                  "auto_note": "Final cost is for your information. The books keep the purchase cost."}
        t.check(g, "the purchase screen's bill panel knows the labels of its sums",
                all(f'"{key}": "{text}"'.encode() in purchase_page.content for key, text in wanted.items())
                and b'"line_costs"' not in purchase_page.content, str(sorted(AUTO_LABELS)))
    else:
        print("  (this build's bill panel has no sums yet: checking its line labels)")
        t.check(g, "the purchase screen's bill panel knows the line labels",
                b'"line_costs": "Final cost of each line"' in purchase_page.content
                and (not per_piece or b'"final_cost_per_piece": "Final cost per piece"' in purchase_page.content))

    # ── Every other read the company can make ───────────────────────────
    for url in ("stock-summary/", "item-last-purchase/", "item-last-sale/", "trial-balance/", "accounts-receivable/",
                "accounts-payable/", "bank-accounts/"):
        post(owner, R + url, {})
    post(owner, R + "cash-ledger/", SPAN)
    post(owner, R + "monthly-income/", SPAN)
    post(owner, R + "monthly-position/", {"as_of_date": "2025-12-31"})
    for api in ("summary", "product-profitability", "customer-profitability", "sales-by-product",
                "sales-by-customer", "trend", "invoice-register"):
        get(owner, f"/sales-reports/api/{api}/", {"from": "2025-01-01", "to": "2026-12-31"})
    for api in ("sales/today", "sales/chart", "stock/kpi", "stock/low", "stock/fast", "stock/stale", "customers/top",
                "vendors/top", "receivables/aging", "transactions/recent", "expenses/kpi", "expenses/categories",
                "expenses/descriptions", "alerts"):
        get(owner, f"/home/api/dash/{api}/")
    for api in ("cash", "parties", "items", "party-balances", "receivable", "payable", "bank-accounts",
                "expense-party-balances"):
        get(owner, f"/home/api/{api}/")
    for url in ("/home/", "/items/items-dash/", "/items/items-list/", "/parties/parties-list/", R + "item-history/",
                R + "stock-worth-report/", R + "detailed-ledger2/", R + "detailed-ledger/", R + "monthly-income/",
                f"/purchase/purchasing/?landed_cost_bill={bill}", "/sale/sales/", "/opening-stock/"):
        get(owner, url)
    get(owner, "/items/autocomplete-item/", {"term": a10[:6]})
    get(owner, "/purchase/get-purchase/", {"action": "current", "current_id": bill})
    get(owner, "/sale/get-sale/", {"action": "current", "current_id": sale})
    broken = [path for path, _ in bodies if path is None]
    leaks = sorted({path for path, content in bodies if GENERATED.search(content)})
    t.check(g, f"no response to the company carries a serial number ({len(bodies)} read)",
            not leaks and len(bodies) > 90 and not broken, str(leaks))
    t.check(g, "a generated serial was there to leak", GENERATED.fullmatch(serial.encode()) is not None, serial)

    # ── A company without the option keeps its reports ──────────────────
    saved_features = list(other.disabled_features or [])
    Company.objects.filter(pk=other.pk).update(disabled_features=[])
    try:
        elsewhere = member(superuser=True, on=other)
        page = elsewhere.get(R + "stock-summary/")
        own = features(page.content).get("stock_reports", {}).get("subs", {})
        t.check(g, "a company without the option still lists its serial reports",
                page.status_code == 200 and b'data-report="stock"' in page.content
                and b'data-report="serial"' in page.content and own.get("stock_report") is True
                and own.get("serial_ledger") is True and b"auto-serials-reports-data" not in page.content
                and b"auto-serials-reports-data" not in elsewhere.get("/sales-reports/").content
                and b"Item history, serial ledger, stock worth" in page.content, str(own))
        piece = t.one(f'SELECT serial_number FROM "{other_schema}".purchaseunits ORDER BY unit_id LIMIT 1')
        theirs = elsewhere.post(R + "serial-ledger/", json.dumps({"serial": piece}), content_type="application/json")
        worth = elsewhere.post(R + "stock-worth-report/", "{}", content_type="application/json").json()
        their_summary = elsewhere.post(R + "stock-summary/", "{}", content_type="application/json").json()
        t.check(g, "a company without the option keeps the whole Stock Summary and Stock Worth",
                (not their_summary or {"item_id", "reserved_on_drafts"} <= set(their_summary[0]))
                and (not worth or {"item_id", "market_price", "running_total_purchase"} <= set(worth[0])),
                f"{str(their_summary)[:150]} {str(worth)[:150]}")
        wise = elsewhere.get("/sales-reports/api/sale-wise/", {"from": "2000-01-01", "to": "2100-12-31"}).json()
        t.check(g, "a company without the option still reads its serial reports by serial",
                theirs.status_code == 200 and (not worth or "serial_number" in worth[0])
                and (not wise["rows"] or "serial_number" in wise["rows"][0]) and "by_line" not in wise,
                f"{theirs.status_code} {str(worth)[:100]}")
        t.check(g, "a company without the option keeps its bill panel's labels",
                b'"expense_per_piece"' not in elsewhere.get("/purchase/purchasing/").content)
        t.check(g, "a company without the option keeps its Linked Expenses columns",
                b'"where_now"' not in elsewhere.get(R + "stock-summary/").content)
        found = elsewhere.get("/spotlight/search/", {"q": piece}).json()
        t.check(g, "a company without the option still finds a serial in Spotlight",
                "serial" in {group["key"] for group in found["groups"]}, str(found)[:300])
        span = {"from_date": "2000-01-01", "to_date": "2100-12-31"}
        their_income = elsewhere.post(R + "monthly-income/", json.dumps(span), content_type="application/json").json()
        t.check(g, "a company without the option keeps its Income Statement, purchases and all",
                sorted(their_income) == ["expenses", "from_date", "profit_loss", "purchase_returns", "purchases_gross",
                                         "sales_gross", "sales_returns", "to_date", "total_expenses",
                                         "total_purchases", "total_sales"]
                and b"auto-serials-reports-data" not in elsewhere.get(R + "monthly-income/").content,
                str(their_income)[:300])
    finally:
        Company.objects.filter(pk=other.pk).update(disabled_features=saved_features)

    t.assert_tb(g, "the automatic serials reports")
    t.no_empty_journals(g, "automatic serials reports")


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    import psycopg2
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connection
    from tenancy.models import Company
    from tenancy.utils import reset_search_path
    from _harness import DSN, RUN_TAG, Tester, _print_and_exit, discover_tenants

    conn = psycopg2.connect(**DSN)
    conn.autocommit = True
    # Every other company, automatic serials or not, must read the same after the run.
    others = [schema for schema, _ in discover_tenants(conn, serial_only=False)]
    name = f"Auto Serials Reports {RUN_TAG}"
    call_command("provision_tenant", name, all_features=True, stdout=StringIO())
    company = Company.objects.get(name=name)
    # Draft Invoices works on particular serials, so it stays off with the option.
    Company.objects.filter(pk=company.pk).update(disabled_features=["draft_invoices.drafts"])
    user = get_user_model().objects.order_by("pk").first()
    t = Tester(conn, company.schema_name, user.pk, RUN_TAG)
    existing_users = set(get_user_model().objects.values_list("pk", flat=True))
    try:
        if not others:
            t.check(GROUP, "another company exists to compare with", False, "no other ready company")
        else:
            run(t, others[0])
    except Exception as exc:  # a crashing module is itself a failure
        import traceback
        t.check(GROUP, "module crashed", False,
                f"{type(exc).__name__}: {exc} | {traceback.format_exc().splitlines()[-3:]}")
    finally:
        conn.close()
        assert company.name.startswith("Auto Serials Reports ")
        reset_search_path()
        get_user_model().objects.exclude(pk__in=existing_users).delete()
        with connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA "{company.schema_name}" CASCADE')
        company.delete()
        reset_search_path()
    return _print_and_exit([(company.schema_name, r) for r in t.results])


if __name__ == "__main__":
    if not PATCH.exists():
        print("SKIP: the historical runtime predates automatic serials.")
        raise SystemExit(0)
    raise SystemExit(main())
