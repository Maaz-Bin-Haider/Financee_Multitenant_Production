#!/usr/bin/env python3
"""The Sales Invoices and Purchase Bills tabs of Invoices & Bills, through the real pages: what the lists hold and
add up to, one document in full, who sees what, and the switches of the company.

How the page draws them is in tests/test_invoice_lists.js. Companies that enter items by quantity check their own
lists through _invoice_lists.py.
"""

from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "tenancy/sql/add_invoice_lists.sql"
GROUP = "invoice lists"
SALES, BILLS = "/invoices-and-bills/sales/", "/invoices-and-bills/purchases/"
APPLY = "SELECT apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)"
MONTH = {"from": "2025-07-01", "to": "2025-07-31"}


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    features, suspended = company.disabled_features, company.is_suspended
    allocating = t.one("SELECT invoice_allocations_enabled()")
    cutover = t.q("SELECT sale_cutover_id, purchase_cutover_id FROM invoice_allocation_settings")[0]
    linking = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, paid_from_party_id "
                  "FROM landed_cost_settings")
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users, carriage = [], None

    def switches(*off):
        Company.objects.filter(pk=company.pk).update(disabled_features=list(off), is_suspended=False)

    def member(*codenames, superuser=False, view_only=False, language=None):
        user = get_user_model().objects.create(username=f"lists_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        if language:
            session.cookies[settings.LANGUAGE_COOKIE_NAME] = language
        return session

    manager = member(superuser=True)
    seller, buyer = member("view_sale"), member("view_purchase")
    profit = member("view_sale", "can_view_sale_wise_profit")
    looking = member("view_sale", "update_sale", view_only=True)
    editor = member("view_sale", "update_sale")
    stranger = member("view_receipt")

    def listed(base, session=manager, **asked):
        return session.get(base + "list/", {**MONTH, **asked})

    def rows(base, session=manager, **asked):
        return {row["id"]: row for row in listed(base, session, **asked).json()["rows"]}

    def opened(base, number, session=manager):
        return session.get(f"{base}{number}/").json().get("document")

    def page_data(page):
        return json.loads(re.search(rb'<script id="invoice-list-data"[^>]*>(.*?)</script>', page.content, re.S)[1])

    def money(row, *keys):
        return tuple(None if row[key] is None else Decimal(str(row[key])) for key in keys)

    def allocations(on):
        t.exec("SELECT set_invoice_allocations_enabled(%s, 'invoice lists test', 'disposable fixture')", [on])

    def links(on):
        t.call_json("SELECT set_landed_cost_settings(%s::jsonb, 'invoice lists test', 'disposable fixture')",
                    [json.dumps({"attach_enabled": on})])

    def books():
        return t.q("SELECT (SELECT count(*) FROM journallines), (SELECT COALESCE(sum(debit), 0) FROM journallines), "
                   "(SELECT count(*) FROM stockmovements), (SELECT count(*) FROM purchaseunits WHERE in_stock)")

    try:
        switches()
        allocations(False)
        links(False)
        customer, vendor = t.add_party("Customer", name=t.name("LISTS <b>buyer")), t.add_party("Vendor")
        pieces = t.serials("LISTS", 6)
        first, item = t.purchase(vendor, pieces[:4], unit_price=100, date="2025-07-01")
        second, other = t.purchase(vendor, pieces[4:], unit_price=70, date="2025-07-05")
        sale = t.sale_multi(customer, [(item, pieces[:3], 150), (other, pieces[4:5], 90)], date="2025-07-06")
        t.sale_return(customer, pieces[:1])
        # The piece that came back is sold again: each invoice keeps its own part of its history.
        again = t.sale(customer, pieces[:1], unit_price=160, item_name=item, date="2025-07-07")
        t.purchase_return(vendor, pieces[3:4])
        sale_back = t.one("SELECT max(sales_return_id) FROM salesreturns")
        before = books()
        for path in (SALES, SALES + "list/", f"{SALES}{sale}/", BILLS, BILLS + "list/", f"{BILLS}{first}/"):
            manager.get(path)
        t.check(g, "reading the lists and a document changes nothing in the books", books() == before)

        # ── The lists ───────────────────────────────────────────────────────
        found = rows(SALES, q=customer)
        t.check(g, "the sales list has the party's invoices, newest first, with what came back",
                list(found) == [again, sale] and money(found[sale], "items", "pieces", "total", "returned", "net")
                == (2, 4, 540, 150, 390) and money(found[again], "pieces", "returned", "net") == (1, 0, 160), found)
        bills = rows(BILLS, q=vendor)
        t.check(g, "the purchase list has the vendor's bills with what went back",
                list(bills) == [second, first] and money(bills[first], "pieces", "total", "returned", "net")
                == (4, 400, 100, 300), bills)
        whole = listed(SALES).json()
        book = t.q("SELECT count(*), sum(total_amount) FROM salesinvoices WHERE invoice_date BETWEEN '2025-07-01' AND '2025-07-31'")[0]
        t.check(g, "a month's list counts and adds up every invoice of the month in the books",
                (whole["count"], Decimal(str(whole["totals"]["total"]))) == tuple(book), (whole["count"], whole["totals"], book))
        every = manager.get(BILLS + "list/").json()
        kept = t.one("SELECT count(*) FROM purchaseinvoices WHERE NOT COALESCE(is_opening, false)")
        t.check(g, "without dates every purchase bill is listed, and no opening stock load", every["count"] == kept,
                (every["count"], kept))
        t.check(g, "an invoice is found by its number, with or without the sign",
                list(rows(SALES, q=f"#{sale}")) == [sale] and sale in rows(SALES, q=str(sale)))
        t.check(g, "signs of a search pattern are ordinary characters", not rows(SALES, q="%_%"))
        t.check(g, "the dates bound the list", list(rows(SALES, q=customer, to="2025-07-06")) == [sale]
                and list(rows(SALES, q=customer, **{"from": "2025-07-07"})) == [again])
        t.check(g, "dates that cannot be are refused", all(answer.status_code == 400 and not answer.json()["success"] for answer in (
            listed(SALES, **{"from": "2025-07-31", "to": "2025-07-01"}), listed(SALES, to="31/07/2025"))))
        t.check(g, "nothing says paid or due, or linked costs, in a company that does not use them",
                whole["settled"] is False and every["linked"] is False
                and money(found[sale], "paid", "due", "status", "expenses") == (None,) * 4)

        # ── One document ────────────────────────────────────────────────────
        doc = opened(SALES, sale)
        t.check(g, "an invoice opens with its items and serials, and says which piece came back",
                [(line["item_name"], line["qty"], line["returned"], [(p["serial"], p["returned"]) for p in line["serials"]])
                 for line in doc["lines"]] == [
                    (item, 3, 1, [(pieces[0], True), (pieces[1], False), (pieces[2], False)]),
                    (other, 1, 0, [(pieces[4], False)])], doc["lines"])
        t.check(g, "its return is shown with it", [(r["id"], [(x["item_name"], x["serials"]) for x in r["lines"]])
                for r in doc["returns"]] == [(sale_back, [(item, [pieces[0]])])], doc["returns"])
        t.check(g, "and not with the later invoice of the same piece", opened(SALES, again)["returns"] == [])
        report = t.q("SELECT sum(su.sold_price - pi.unit_price), sum(pi.unit_price) FROM soldunits su "
                     "JOIN salesitems si USING (sales_item_id) JOIN purchaseunits pu ON pu.unit_id = su.unit_id "
                     "JOIN purchaseitems pi ON pi.purchase_item_id = pu.purchase_item_id "
                     "WHERE si.sales_invoice_id = %s AND su.status = 'Sold'", [sale])[0]
        t.check(g, "cost and profit are those of the pieces still sold", money(doc, "profit", "cost") == tuple(report) == (120, 270),
                (doc.get("profit"), doc.get("cost"), report))
        bill = opened(BILLS, first)
        t.check(g, "a bill opens with its pieces and what went back to the vendor",
                [p["serial"] for p in bill["lines"][0]["serials"]] == pieces[:4] and bill["lines"][0]["returned"] == 1
                and [x["serials"] for r in bill["returns"] for x in r["lines"]] == [[pieces[3]]] and "profit" not in bill, bill)
        gone = [manager.get(f"{SALES}{number}/") for number in (999999999, 10 ** 25)]
        t.check(g, "an invoice that is not there is refused in words", all(
            answer.status_code == 404 and "not found" in answer.json()["message"] for answer in gone))
        load = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE is_opening")
        if load:
            t.check(g, "an opening stock load does not open as a bill", manager.get(f"{BILLS}{load}/").status_code == 404)

        # ── Who sees what ───────────────────────────────────────────────────
        for who, session, base, may in (
                ("view_sale", seller, SALES, True), ("view_sale", seller, BILLS, False),
                ("view_purchase", buyer, BILLS, True), ("view_purchase", buyer, SALES, False),
                ("neither right", stranger, SALES, False), ("neither right", stranger, BILLS, False),
                ("a view-only user", looking, SALES, True)):
            number = sale if base == SALES else first
            answers = [session.get(base).status_code == 200, listed(base, session).status_code == 200,
                       session.get(f"{base}{number}/").status_code == 200]
            t.check(g, f"{who}: {base} {'opens' if may else 'is refused'}, with its list and documents",
                    answers == [may] * 3, answers)
        t.check(g, "a visitor who is not signed in is sent to sign in", Client(SERVER_NAME=host).get(SALES).status_code == 302)
        t.check(g, "the lists only read", manager.post(SALES + "list/").status_code == 405)
        t.check(g, "cost and profit need the right of the Sale-wise Profit report", "profit" not in opened(SALES, sale, seller)
                and "cost" not in opened(SALES, sale, seller)["lines"][0] and "profit" in opened(SALES, sale, profit))
        shows_edit = [page_data(session.get(SALES))["edit_url"] for session in (editor, seller, looking)]
        t.check(g, "Edit is offered to who may change an invoice", shows_edit == ["/sale/sales/", None, None], shows_edit)
        menu = [b'href="/invoices-and-bills/"' in session.get("/home/").content for session in (seller, stranger)]
        t.check(g, "the side panel has the page for who has a tab there", menu == [True, False], menu)
        t.check(g, "the page opens on this month, on the user's first tab",
                page_data(manager.get(SALES))["from"] == date.today().replace(day=1).isoformat()
                and buyer.get("/invoices-and-bills/")["Location"] == BILLS)

        # ── The company's switches ──────────────────────────────────────────
        switches("sales_reports.sale_wise")
        t.check(g, "with Sale-wise Profit off nobody sees cost and profit here", "profit" not in opened(SALES, sale))
        for off, buttons, prints in (("pdf_export.reports", (False, True), True), ("excel_export", (True, False), True),
                                     ("pdf_export.documents", (True, True), False), ("pdf_export", (False, True), False)):
            switches(off)
            page = manager.get(SALES)
            seen = (b'id="invoicePdf"' in page.content, b'id="invoiceCsv"' in page.content)
            t.check(g, f"{off} off: the buttons follow it", seen == buttons and page_data(page)["document_pdf"] is prints, seen)
        switches("sales")
        t.check(g, "with Sales off its tab is gone and the bills stay", manager.get(SALES).status_code != 200
                and listed(SALES).status_code == 403 and manager.get(BILLS).status_code == 200)
        switches()

        # ── How each was settled ────────────────────────────────────────────
        t.exec("UPDATE invoice_allocation_settings SET sale_cutover_id = %s, purchase_cutover_id = %s", [sale, second])
        allocations(True)
        receipt = t.receipt(customer, 100, date="2025-07-08", ref="LISTS-R")["receipt_id"]
        t.exec(APPLY, ["receipt", receipt, "sale", again, 100, t.user_id, "invoice lists test", str(uuid4())])
        found = rows(SALES, q=customer)
        t.check(g, "with allocations on an invoice shows what was paid, what is due and its status",
                money(found[again], "paid", "due") == (100, 60) and found[again]["status"] == "partial", found[again])
        t.check(g, "one from before allocations is unverified, without a paid or due amount",
                money(found[sale], "paid", "due") == (None, None) and found[sale]["status"] == "unverified", found[sale])
        paid = opened(SALES, again)["payments"]
        t.check(g, "the receipt applied to it is shown and opens its screen", [(p["kind"], p["id"], p["reference"], Decimal(str(p["amount"])))
                for p in paid] == [("receipt", receipt, "LISTS-R", 100)] and paid[0]["url"], paid)
        t.check(g, "a user who may not open receipts sees the amounts without them",
                opened(SALES, again, seller)["payments"] == [] and money(opened(SALES, again, seller), "paid") == (100,))
        till = t.one("SELECT party_name FROM parties WHERE party_id = get_cash_party_id('sale')")
        cash_sale = t.sale(till, pieces[5:6], unit_price=95, item_name=other, date="2025-07-09")
        row = rows(SALES, q=f"#{cash_sale}")[cash_sale]
        t.check(g, "a cash sale is paid in full", row["status"] == "cash" and money(row, "paid", "due") == (95, 0), row)
        allocations(False)
        t.check(g, "switched off again, nothing says paid", opened(SALES, again)["payments"] is None
                and rows(SALES, q=customer)[again]["paid"] is None)

        # ── Linked expenses ─────────────────────────────────────────────────
        links(True)
        carriage = t.payment(t.add_party("Expense"), 40, date="2025-07-08")["payment_id"]
        attached = manager.post(f"/landed-cost/payment/{carriage}/", json.dumps({"request_key": str(uuid4()), "reason": "", "links": [
            {"target": "bill", "id": second, "amount": "40.00", "share_method": "equal"}]}), content_type="application/json")
        row, bill = rows(BILLS, q=vendor)[second], opened(BILLS, second)
        t.check(g, "a bill shows its linked expenses and final cost", attached.status_code == 200
                and money(row, "expenses", "final_cost") == (40, 180) == money(bill, "expenses", "final_cost")
                and [x["voucher_id"] for x in bill["linked"]] == [carriage], (row, bill.get("linked")))
        t.check(g, "a sales invoice has no linked expenses", listed(SALES).json()["linked"] is False)

        urdu = member("view_sale", language="ur")
        t.check(g, "a refusal is said in the user's language",
                "not found" not in urdu.get(f"{SALES}999999999/").json()["message"])
        t.check(g, "a party's name reaches the page as text", rows(SALES, q=customer)[sale]["party"] == customer
                and b"LISTS <b>" not in manager.get(SALES).content)
        t.assert_tb(g, "after the lists")
    finally:
        allocations(allocating)
        t.exec("UPDATE invoice_allocation_settings SET sale_cutover_id = %s, purchase_cutover_id = %s", list(cutover))
        t.exec("DELETE FROM landed_cost_links WHERE payment_id = %s", [carriage])
        t.exec("DELETE FROM landed_cost_settings")
        if linking:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(linking[0]))
        Company.objects.filter(pk=company.pk).update(disabled_features=features, is_suspended=suspended)
        for user in users:
            user.delete()


if __name__ == "__main__":
    if not PATCH.is_file():
        print("Leaving out the lists of Invoices & Bills: this build does not have them.")
        sys.exit(0)
    import os
    import django
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
