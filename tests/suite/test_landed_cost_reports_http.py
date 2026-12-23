#!/usr/bin/env python3
"""Where linked expenses are shown: Serial Ledger, Stock Worth, a purchase bill, the party ledger
and the Linked Expenses report (a tab of Invoices & Bills), with their permission checks, and the
selling-below-cost warning, against the Django runtime."""

from datetime import date
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "landed cost reports HTTP"
SETTINGS = "SELECT set_landed_cost_settings(%s::jsonb, 'landed cost reports test', 'disposable fixture')"
D = Decimal
PER_REQUEST = re.compile(rb'(csrfmiddlewaretoken" value="|"(?:scope|token)":\s*"|nonce=")[^"]+')
LISTED = b'<button class="report-btn" id="btn-linked-expenses" data-report="linked-expenses"'
PAGE_DATA = re.compile(rb'<script id="landed-cost-reports-data" type="application/json">(.*?)</script>', re.S)
WORTH_COLUMNS = ["item_id", "item_name", "quantity", "serial_number", "serial_comment", "purchase_price",
                 "market_price", "running_total_purchase", "running_total_market"]


# The side panel's entry for Invoices & Bills, which a company with a tab to open there has.
MENU = re.compile(rb'\s*<a href="/invoices-and-bills/"[^>]*>.*?</a>', re.S)
# The image before Invoices & Bills lists the report among the stock reports.
MOVED = (ROOT / "invoices" / "tabs.py").exists()


def without_block(page, first, last):
    """The page with what the landed cost tag rendered taken out, per-request tokens blanked."""
    start = page.find(first)
    if start >= 0:
        end = page.index(b"</script>\n", page.index(last, start)) + len(b"</script>\n")
        page = page[:start] + page[end:]
    return plain(page)


def plain(page):
    """The page without per-request tokens, and without the side panel's entry for Invoices & Bills."""
    return re.sub(rb"\n\s*(?=\n)", b"", MENU.sub(b"", PER_REQUEST.sub(rb"\1", page)))


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features = []
    company.is_suspended = False
    company.save(update_fields=["disabled_features", "is_suspended"])
    saved = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, "
                "paid_from_party_id FROM landed_cost_settings")
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(*codenames, superuser=False):
        user = get_user_model().objects.create(username=f"landed_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    manager = member(superuser=True)
    stock_user = member("view_stock_reports_page", "view_serial_ledger", "view_stock_worth_report")
    sold_flag_user = member("view_stock_reports_page", "view_last_purchasing")
    purchase_user = member("view_purchase")
    payment_user = member("view_payment", "view_purchase")
    listing_user = member("view_stock_reports_page", "view_stock_worth_report", "view_payment", "view_purchase")
    ledger_user = member("view_accounts_reports_page", "view_detailed_ledger")

    def features(*disabled):
        Company.objects.filter(pk=company.pk).update(disabled_features=list(disabled))

    def switch(enabled):
        t.call_json(SETTINGS, [json.dumps({"attach_enabled": enabled})])

    def post_json(session, path, body):
        return session.post(path, json.dumps(body), content_type="application/json")

    def attach(kind, voucher, links):
        response = post_json(manager, f"/landed-cost/{kind}/{voucher}/",
                             {"request_key": str(uuid4()), "reason": "", "links": links})
        assert response.status_code == 200, response.content
        return response

    def worth(session=None):
        return (session or manager).post("/accountsReports/stock-worth-report/", "{}",
                                         content_type="application/json").json()

    def ledger(party, name="detailed-ledger", session=None):
        return post_json(session or manager, f"/accountsReports/{name}/",
                         {"party_name": party, "from_date": "2025-01-01", "to_date": "2025-12-31"}).json()

    def serial_cost(session, serial, report="serial-ledger"):
        return session.get("/landed-cost/lookup/serial-cost/", {"serial": serial, "report": report})

    def bill_cost(session, bill_id):
        return session.get(f"/landed-cost/lookup/bill-cost/{bill_id}/")

    def listed(session=None, **filters):
        query = {"from": "2025-07-01", "to": "2025-07-31", **filters}
        return (session or manager).get("/landed-cost/lookup/report/", query)

    def books():
        return t.q("SELECT (SELECT count(*) FROM journalentries), (SELECT count(*) FROM journallines), "
                   "(SELECT COALESCE(sum(debit), 0) FROM journallines), "
                   "(SELECT COALESCE(sum(credit), 0) FROM journallines), "
                   "(SELECT count(*) FROM purchaseunits WHERE in_stock), (SELECT count(*) FROM landed_cost_links), "
                   "(SELECT count(*) FROM landed_cost_link_history)")

    def money(row, *keys):
        return tuple(D(str(row[key])) for key in keys)

    stock_page, purchase_page = "/accountsReports/stock-worth-report/", "/purchase/purchasing/"
    report_page = "/invoices-and-bills/linked-expenses/" if MOVED else stock_page

    def has_report(session):
        """Whether this user is offered the report, where the build keeps it."""
        if not MOVED:
            return LISTED in session.get(stock_page).content
        shown = session.get(report_page)
        menu = MENU.search(session.get("/home/").content) is not None
        return shown.status_code == 200 and b'data-single-report="linked-expenses"' in shown.content and menu

    link_columns = ("id, payment_id, contra_id, charge_id, purchase_invoice_id, unit_id, amount, share_method, "
                    "source, created_by, created_at")
    earlier_links = t.q(f"SELECT {link_columns} FROM landed_cost_links ORDER BY id")
    try:
        # A company that never attached anything; what earlier modules left is put back at the end.
        t.exec("DELETE FROM landed_cost_links")
        t.exec("DELETE FROM landed_cost_settings")
        shipping, repair = t.add_party("Expense"), t.add_party("Expense")
        vendor, bank, customer = t.add_party("Vendor"), t.add_party("Both"), t.add_party("Customer")
        t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
        phones = t.serials("LCR", 4)
        bill, item = t.purchase(vendor, phones, unit_price=100000)
        cash_expense = t.payment(shipping, 4000)["payment_id"]
        bank_expense = t.contra(bank, repair, 3000)["contra_id"]
        plain_expense = t.payment(repair, 250)["payment_id"]
        spare = t.serials("LCS", 2)  # bought at the same price, never given an expense
        t.purchase(vendor, spare, unit_price=100000, item_name=item)

        def sell(serials, price, force=False):
            return post_json(manager, "/sale/sales/", {
                "action": "submit", "sale_id": "", "party_name": customer, "sale_date": "2025-07-05",
                "sale_type": "credit", "force": force,
                "items": [{"item_name": item, "qty": len(serials), "unit_price": price, "serials": serials}],
            }).json()

        def in_stock(serial):
            return t.one("SELECT in_stock FROM purchaseunits WHERE serial_number = %s", [serial])

        def draft_details(draft_id):
            loaded = manager.get("/draft/get/", {"nav": "current", "draft_invoice_id": draft_id}).json()["draft"]
            return {detail["serial"]: detail for line in loaded["items"] for detail in line["reserved_details"]}

        t.check(g, "with attaching off the warning compares the selling price with the buying price",
                "equal to the buying price" in sell(spare[:1], 100000).get("message", "")
                and "less than the buying price" in sell(spare[:1], 99999).get("message", "")
                and sell(spare[:1], 100000)["confirm"] is True and in_stock(spare[0]) is True)

        # ── switched off and nothing attached: every report is the one served before ──
        off_worth, off_ledger, off_ledger2 = worth(), ledger(shipping), ledger(shipping, "detailed-ledger2")
        off_stock_page, off_purchase_page = manager.get(stock_page).content, manager.get(purchase_page).content
        t.check(g, "with attaching off Stock Worth is the existing report, column for column",
                len(off_worth) > 0 and all(list(row) == WORTH_COLUMNS for row in off_worth)
                and [row["serial_number"] for row in off_worth]
                == [row[0] for row in t.q("SELECT serial_number FROM stock_worth_report")])
        t.check(g, "with attaching off the stock reports and purchase pages carry nothing of linked expenses",
                b"landed" not in off_stock_page.lower() and b"landed" not in off_purchase_page.lower()
                and manager.get(stock_page).status_code == 200)
        t.check(g, "with attaching off the Linked Expenses report is not listed and its lookups are refused",
                b"linked-expenses" not in off_stock_page
                and listed().status_code == 403
                and serial_cost(manager, phones[0]).status_code == 403
                and bill_cost(manager, bill).status_code == 403)
        t.check(g, "with attaching off the party ledger carries no attached line",
                len(off_ledger) >= 1 and len(off_ledger2) >= 1
                and not any("Attached to stock" in (row["description"] or "") for row in off_ledger + off_ledger2))

        # ── switched on, nothing attached yet ────────────────────────────────
        switch(True)
        on_worth = worth()
        on_stock_page, on_purchase_page = manager.get(stock_page).content, manager.get(purchase_page).content
        t.check(g, "switched on, Stock Worth keeps its nine columns and rows and adds three",
                [list(row) for row in on_worth] == [WORTH_COLUMNS + ["linked_expenses", "final_cost",
                                                                     "running_total_final"]] * len(off_worth)
                and [{key: row[key] for key in WORTH_COLUMNS} for row in on_worth] == off_worth
                and all(D(str(row["linked_expenses"])) == 0 and row["final_cost"] == row["purchase_price"]
                        and D(str(row["running_total_final"])) == D(str(row["running_total_purchase"]))
                        for row in on_worth))
        t.check(g, "switched on, the Linked Expenses report is offered",
                has_report(manager) and b'"data_url": "/landed-cost/lookup/report/"' in manager.get(report_page).content
                and b'<a class="report-btn' not in on_stock_page and b"js/landed_cost_reports" in on_stock_page
                and b'"serial_url": "/landed-cost/lookup/serial-cost/"' in on_stock_page)
        if MOVED:
            tab = manager.get(report_page).content
            moved_link = b'location.replace("/invoices-and-bills/linked-expenses/")'
            t.check(g, "Linked Expenses is a tab of Invoices & Bills and no longer one of the stock reports",
                    LISTED not in on_stock_page and b'"data_url"' not in on_stock_page
                    and re.search(rb'href="/invoices-and-bills/linked-expenses/" aria-current="page"', tab) is not None
                    and b'data-report="summary"' not in tab)
            t.check(g, "a saved link to the report among the stock reports opens it where it is now",
                    moved_link in manager.get(stock_page, {"report": "linked-expenses"}).content
                    and moved_link not in manager.get(stock_page, {"report": "worth"}).content
                    and moved_link not in on_stock_page)
        t.check(g, "apart from that, the stock reports page is the one served with attaching off",
                without_block(on_stock_page, b'<script id="landed-cost-reports-data"' if MOVED else LISTED,
                              b"landed_cost_reports")
                == plain(off_stock_page))
        t.check(g, "switched on, the purchase page carries the bill panel and is otherwise unchanged",
                b'data-landed-cost-bill-panel' in on_purchase_page
                and b'data-lookup="/landed-cost/lookup/bill-cost/0/"' in on_purchase_page
                and without_block(on_purchase_page, b'<section class="landed-cost-bill-panel"', b"landed_cost_reports")
                == plain(off_purchase_page))
        t.check(g, "switched on with nothing attached, the party ledgers read exactly as before",
                ledger(shipping) == off_ledger and ledger(shipping, "detailed-ledger2") == off_ledger2)
        empty = serial_cost(manager, phones[0]).json()["cost"]
        t.check(g, "a serial with nothing attached shows purchase cost as its final cost",
                money(empty, "purchase_cost", "expense_total", "final_cost") == (D("100000"), D("0"), D("100000"))
                and empty["expenses"] == [] and empty["sale"] is None)
        t.check(g, "a bill with nothing attached has no expenses to list",
                bill_cost(manager, bill).json()["expenses"] == []
                and money(bill_cost(manager, bill).json(), "expense_total", "final_total") == (D("0"), D("400000")))

        # ── attached ────────────────────────────────────────────────────────�
        attach("payment", cash_expense, [{"target": "bill", "id": bill, "amount": "4000.00", "expected": "0.00"}])
        attach("contra", bank_expense, [{"target": "serial", "serial": phones[0], "amount": "1000.00",
                                         "expected": "0.00"}])
        t.sale(customer, phones[:1], unit_price=110000, item_name=item)
        before = books()

        cost = serial_cost(manager, phones[0]).json()["cost"]
        t.check(g, "the Serial Ledger breakdown lists purchase cost, each expense and the final cost",
                money(cost, "purchase_cost", "expense_total", "final_cost") == (D("100000"), D("2000"), D("102000"))
                and sorted((e["expense_party"], e["target"], D(str(e["amount"])), e["url"]) for e in cost["expenses"])
                == sorted([(shipping, "bill", D("1000"), f"/payments/payment/?landed_cost_entry={cash_expense}"),
                           (repair, "serial", D("1000"), f"/contra/contra/?landed_cost_entry={bank_expense}")])
                and cost["bill_url"] == f"/purchase/purchasing/?landed_cost_bill={bill}", cost)
        t.check(g, "the Serial Ledger shows the margin after linked expenses for the sale in force",
                money(cost["sale"], "sold_price", "margin", "margin_after") == (D("110000"), D("10000"), D("8000")))
        t.check(g, "the variants that hide sale prices get the cost without the sale",
                all(serial_cost(manager, phones[0], name).json()["cost"]["sale"] is None
                    and D(str(serial_cost(manager, phones[0], name).json()["cost"]["final_cost"])) == D("102000")
                    for name in ("serial-ledger-sold-flag", "serial-ledger-purchase-only")))
        t.check(g, "the sale-only ledger, which shows no cost, gets no breakdown",
                serial_cost(manager, phones[0], "serial-ledger-sale-only").status_code == 403
                and serial_cost(manager, phones[0], "").status_code == 403
                and serial_cost(manager, phones[0], "anything").status_code == 403)
        t.check(g, "an unknown serial has no breakdown, and a missing one is refused",
                serial_cost(manager, "NO-SUCH-" + phones[0]).json() == {"ok": True, "cost": None}
                and serial_cost(manager, "").status_code == 400
                and serial_cost(manager, "x" * 101).status_code == 400)
        limited = serial_cost(stock_user, phones[0])
        t.check(g, "a stock-report user sees the breakdown without links to screens they cannot open",
                limited.status_code == 200 and limited.json()["cost"]["bill_url"] is None
                and [e["url"] for e in limited.json()["cost"]["expenses"]] == [None, None]
                and D(str(limited.json()["cost"]["final_cost"])) == D("102000"))
        t.check(g, "each Serial Ledger variant needs its own permission",
                serial_cost(stock_user, phones[0], "serial-ledger-sold-flag").status_code == 403
                and serial_cost(stock_user, phones[0], "serial-ledger-purchase-only").status_code == 403
                and serial_cost(sold_flag_user, phones[0], "serial-ledger-sold-flag").status_code == 200
                and serial_cost(sold_flag_user, phones[0], "serial-ledger-sold-flag").json()["cost"]["sale"] is None
                and serial_cost(sold_flag_user, phones[0]).status_code == 403
                and serial_cost(purchase_user, phones[0]).status_code == 403)
        features("stock_reports.serial_ledger")
        t.check(g, "a company without the Serial Ledger report gets no breakdown for it",
                serial_cost(manager, phones[0]).status_code == 403
                and serial_cost(manager, phones[0], "serial-ledger-purchase-only").status_code == 200)
        features()
        t.check(g, "a signed-out visitor is sent to sign in",
                serial_cost(Client(SERVER_NAME=host), phones[0]).status_code == 302
                and listed(Client(SERVER_NAME=host)).status_code == 302)

        panel = bill_cost(manager, bill).json()
        t.check(g, "the purchase bill panel lists the bill's expenses and each serial's final cost",
                money(panel, "purchase_total", "expense_total", "final_total")
                == (D("400000"), D("5000"), D("405000"))
                and [(row["serial"], D(str(row["final_cost"])), row["state"]) for row in panel["serials"]]
                == [(phones[0], D("102000"), "sold")] + [(s, D("101000"), "in_stock") for s in phones[1:]]
                and sorted((e["target"], e["serial"], D(str(e["amount"])), e["url"]) for e in panel["expenses"])
                == sorted([("bill", None, D("4000"), f"/payments/payment/?landed_cost_entry={cash_expense}"),
                           ("serial", phones[0], D("1000"), f"/contra/contra/?landed_cost_entry={bank_expense}")],
                          key=str), panel)
        t.check(g, "a purchase user sees the panel without links to vouchers they cannot open",
                bill_cost(purchase_user, bill).status_code == 200
                and [e["url"] for e in bill_cost(purchase_user, bill).json()["expenses"]] == [None, None]
                and [e["url"] is None for e in sorted(bill_cost(payment_user, bill).json()["expenses"],
                                                      key=lambda e: e["voucher_kind"])] == [True, False])
        features("purchases")
        t.check(g, "the panel needs the purchase screen: its permission and the company's switch",
                bill_cost(manager, bill).status_code == 403 and bill_cost(stock_user, bill).status_code == 403)
        features()
        t.check(g, "a bill that does not exist has no panel",
                bill_cost(manager, 987654321).status_code == 404
                and manager.get("/landed-cost/lookup/bill-cost/0/").status_code == 404)

        with_links = worth()
        by_serial = {row["serial_number"]: row for row in with_links}
        t.check(g, "Stock Worth shows linked expenses and final cost for each serial in stock",
                all(money(by_serial[s], "purchase_price", "linked_expenses", "final_cost")
                    == (D("100000"), D("1000"), D("101000")) for s in phones[1:])
                and phones[0] not in by_serial
                and [{key: row[key] for key in WORTH_COLUMNS} for row in with_links]
                == [dict(zip(WORTH_COLUMNS, [str(v) if isinstance(v, D) else v for v in row]))
                    for row in t.q("SELECT * FROM stock_worth_report")])
        t.check(g, "Stock Worth's running total at final cost is purchase worth plus linked expenses",
                D(str(with_links[-1]["running_total_final"]))
                == D(str(with_links[-1]["running_total_purchase"]))
                + sum(D(str(row["linked_expenses"])) for row in with_links)
                and worth(stock_user) == with_links)

        for name, earlier in (("detailed-ledger", off_ledger), ("detailed-ledger2", off_ledger2)):
            now = ledger(shipping, name)
            changed = [(a, b) for a, b in zip(earlier, now) if a != b]
            t.check(g, f"{name}: the expense account's ledger says what the payment was attached to",
                    len(now) == len(earlier) and len(changed) == 1
                    and changed[0][1]["description"].endswith(f"Attached to stock: bill #{bill} 4,000.00")
                    and {k: v for k, v in changed[0][0].items() if k != "description"}
                    == {k: v for k, v in changed[0][1].items() if k != "description"}, changed)
        t.check(g, "a ledger user without stock permissions reads the same ledger",
                ledger(shipping, session=ledger_user) == ledger(shipping))

        # ── the Linked Expenses report ──────────────────────────────────────�
        filters = json.loads(PAGE_DATA.search(manager.get(report_page).content).group(1))
        t.check(g, "the report's page carries the report's filters: expense accounts, statuses and this month",
                {shipping, repair} <= set(filters["report"]["parties"])
                and not {vendor, bank, customer} & set(filters["report"]["parties"])
                and filters["report"]["statuses"] == ["unattached", "partial", "attached"]
                and filters["report"]["start"] == date.today().replace(day=1).isoformat()
                and filters["report"]["end"] == date.today().isoformat()
                and all(filters["labels"].get(key) for key in (
                    "title", "all", "expense_party", "status", "bill", "serial", "status_partial", "vouchers",
                    "total", "management", "bad_dates", "lookup_failed")), filters["report"])
        found = listed().json()
        rows = {(row["kind"], row["id"]): row for row in found["rows"]}
        t.check(g, "the report lists each expense voucher with what is attached and where it sits",
                money(rows[("payment", cash_expense)], "amount", "attached", "remaining", "in_hand", "on_sold",
                      "on_returned") == (D("4000"), D("4000"), D("0"), D("3000"), D("1000"), D("0"))
                and money(rows[("contra", bank_expense)], "amount", "attached", "remaining", "on_sold")
                == (D("3000"), D("1000"), D("2000"), D("1000"))
                and rows[("contra", bank_expense)]["status"] == "partial"
                and rows[("payment", plain_expense)]["status"] == "unattached"
                and rows[("payment", cash_expense)]["url"] == f"/payments/payment/?landed_cost_entry={cash_expense}"
                and rows[("payment", cash_expense)]["shown"][0]["bill_url"]
                == f"/purchase/purchasing/?landed_cost_bill={bill}"
                and found["from"] == "2025-07-01" and found["totals"]["vouchers"] == len(found["rows"]), found)
        t.check(g, "the report filters by status, expense account, bill and serial",
                {(r["kind"], r["id"]) for r in listed(status="partial").json()["rows"]} == {("contra", bank_expense)}
                and {r["expense_party"] for r in listed(party=repair).json()["rows"]} == {repair}
                and {(r["kind"], r["id"]) for r in listed(bill=bill).json()["rows"]}
                == {("payment", cash_expense), ("contra", bank_expense)}
                and {(r["kind"], r["id"]) for r in listed(serial=phones[1].lower()).json()["rows"]}
                == {("payment", cash_expense)}
                and listed(**{"from": "2024-01-01", "to": "2024-01-31"}).json()["rows"] == [])
        t.check(g, "unreadable filters are refused",
                listed(**{"from": "2025-08-01", "to": "2025-07-01"}).status_code == 400
                and listed(**{"from": "soon"}).status_code == 400 and listed(status="everything").status_code == 400
                and listed(bill="x").status_code == 400 and listed(bill="0").status_code == 400)
        t.check(g, "a user sees only the voucher types they may open",
                {r["kind"] for r in listed(listing_user).json()["rows"]} == {"payment"}
                and has_report(listing_user))
        t.check(g, "without a voucher screen there is no Linked Expenses report, on the page or by its address",
                listed(stock_user).status_code == 403 and listed(purchase_user).status_code == 403
                and not has_report(stock_user) and b"linked-expenses" not in stock_user.get(stock_page).content
                and b'"report"' not in PAGE_DATA.search(stock_user.get(stock_page).content).group(1)
                and b"landed_cost_reports" in stock_user.get(stock_page).content)
        t.check(g, "without the stock reports page there is no Linked Expenses report either",
                listed(payment_user).status_code == 403 and listed(ledger_user).status_code == 403
                and not has_report(payment_user) and not has_report(ledger_user))
        features("pdf_export.reports", "excel_export")
        hidden = manager.get(report_page).content
        t.check(g, "a company without report PDFs or CSV export gets the report without the page's export buttons",
                b'id="download_pdf"' not in hidden and b'id="download_csv"' not in hidden and has_report(manager)
                and listed().status_code == 200)
        features("stock_reports")
        t.check(g, "a company without stock reports has no Linked Expenses report",
                listed().status_code == 403 and not has_report(manager))
        features("payments")
        t.check(g, "a company without the Payments screen lists bank-paid expenses only",
                {r["kind"] for r in listed().json()["rows"]} == {"contra"})
        features()
        t.check(g, "reading the reports posted and stored nothing", books() == before and t.tb_diff() == 0)

        # ── the selling-below-cost warning ───────────────────────────────────
        equal, less, above_purchase = sell(phones[1:2], 101000), sell(phones[1:2], 100999.99), sell(phones[1:2], 100500)
        t.check(g, "a piece with linked expenses is warned against its final cost, not its buying price",
                "equal to the final cost" in equal.get("message", "") and equal.get("confirm") is True
                and "less than the final cost" in less.get("message", "") and less.get("confirm") is True
                and "less than the final cost" in above_purchase.get("message", "")
                and above_purchase.get("success") is False and in_stock(phones[1]) is True, [equal, less])
        t.check(g, "a piece without linked expenses is warned against its buying price as before",
                "equal to the buying price" in sell(spare[:1], 100000).get("message", "")
                and "less than the buying price" in sell(spare[:1], 99999).get("message", "")
                and in_stock(spare[0]) is True)
        mixed = sell([phones[1], spare[0]], 100500)
        t.check(g, "one line with both kinds of piece is warned for the one that falls below its final cost",
                "less than the final cost" in mixed.get("message", "") and in_stock(spare[0]) is True, mixed)
        draft = t.exec("SELECT create_draft(%s,%s,%s::jsonb,%s)", [
            t.party_id(customer), "2025-07-04",
            json.dumps([{"item_name": item, "qty": 2, "unit_price": None, "serials": [phones[2], spare[1]]}]),
            t.user_id])
        details = draft_details(draft)
        t.check(g, "Confirm Draft is given the final cost of a reserved piece that carries linked expenses",
                details[phones[2]].get("final_cost") == 101000.0 and D(str(details[phones[2]]["unit_cost"])) == 100000
                and "final_cost" not in details[spare[1]] and D(str(details[spare[1]]["unit_cost"])) == 100000,
                details)
        t.check(g, "the warning read and stored nothing", books() == before and t.tb_diff() == 0)

        # ── switched off again, with links: what is attached keeps showing ───
        switch(False)
        t.check(g, "switched off with links, the reports keep showing what is attached",
                D(str(serial_cost(manager, phones[1]).json()["cost"]["final_cost"])) == D("101000")
                and worth() == with_links and listed().status_code == 200
                and has_report(manager)
                and bill_cost(manager, bill).status_code == 200)
        confirmed = sell(phones[3:4], 100500, force=True)
        t.check(g, "the warning is confirmed, never blocked, and the sale posts at purchase cost",
                confirmed.get("success") is True and in_stock(phones[3]) is False
                and t.one("SELECT sum(jl.debit) FROM journallines jl JOIN salesinvoices s USING (journal_id) "
                          "JOIN chartofaccounts a USING (account_id) "
                          "WHERE s.sales_invoice_id = %s AND a.account_name = 'Cost of Goods Sold'",
                          [confirmed.get("sale_id")]) == D("100000"), confirmed)
        with_links = worth()
        t.exec("DELETE FROM landed_cost_links")
        details = draft_details(draft)
        t.check(g, "with nothing attached the warning and Confirm Draft go back to the buying price",
                "final_cost" not in details[phones[2]]
                and "equal to the buying price" in sell(phones[1:2], 100000).get("message", "")
                and sell(phones[1:2], 100500).get("success") is True and in_stock(phones[1]) is False)
        t.exec("SELECT cancel_draft(%s,%s)", [draft, t.user_id])
        t.check(g, "switched off with nothing attached, every report is the existing one again",
                [list(row) for row in worth()] == [WORTH_COLUMNS] * (len(with_links) - 1)
                and ledger(shipping) == off_ledger and ledger(shipping, "detailed-ledger2") == off_ledger2
                and plain(manager.get(stock_page).content) == plain(off_stock_page)
                and listed().status_code == 403
                and serial_cost(manager, phones[1]).status_code == 403)
    finally:
        t.exec("DELETE FROM landed_cost_links")
        for row in earlier_links:
            t.exec(f"INSERT INTO landed_cost_links ({link_columns}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", list(row))
        t.exec("DELETE FROM landed_cost_settings")
        if saved:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(saved[0]))
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        for user in users:
            user.delete()
    t.assert_tb(g, "the linked expense reports")


if __name__ == "__main__":
    if not (ROOT / "landed_cost/reports.py").is_file():
        print("SKIP: the historical runtime predates the linked expense reports.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
