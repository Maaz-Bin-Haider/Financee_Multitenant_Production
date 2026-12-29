#!/usr/bin/env python3
"""Items kept by quantity through the Django runtime: the rest of what such a company uses.

A company of its own, provisioned for this module and dropped at the end, has the option with
shipping on purchase bills, linked expenses, invoice allocation and walk-in payments, and keeps
its phones by serial number and its accessories by quantity. Its manager then uses through the
screens what the other modules of the option do not: items and parties, opening cash, payments,
receipts, a contra entry, owner equity and month-end close, around an opening stock load, a bill,
a sale and both returns that each hold both kinds of line. It checks that:

- each one is saved, and the books, the party balances, cash and the stock account follow them,
  with the cost of goods sold worked out by hand: a phone at its own price, an accessory oldest first;
- every piece is in one state, a piece of an item kept by quantity never has a typed serial, and
  the Stock Report counts the pieces;
- every screen and report of the company opens, and Draft Invoices and stock locations stay away;
- a refusal about a quantity has its words in the four other languages;
- no answer carries a generated serial number, and another company reads the same afterwards.
"""

from decimal import Decimal
import json
from uuid import uuid4

from _auto_serial_items import PURCHASE, SALE, Screens, counted, main, phones, sold

GROUP = "items kept by quantity: the whole company"
R = "/accountsReports/"
SPAN = {"from_date": "2025-01-01", "to_date": "2026-12-31"}
XHR = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
COUNTED = ("items", "parties", "payments", "receipts", "contra_entries", "purchaseinvoices", "salesinvoices",
           "journalentries", "journallines", "purchaseunits")
LEDGER = ("SELECT COALESCE(sum(jl.debit) - sum(jl.credit), 0) FROM journallines jl "
          "JOIN chartofaccounts a ON a.account_id = jl.account_id WHERE a.account_name = %s")


def run(t, other_schema):
    from django.conf import settings as django_settings
    from django.contrib.auth.models import Permission
    from django.utils import translation
    from auto_serial_items.state import worded

    g = GROUP
    s = Screens(t, g)
    # The manager: a member with every permission, not a superuser, as a company's own user is.
    owner = s.member(*Permission.objects.filter(content_type__app_label="auth").values_list("codename", flat=True))

    def form(url, data, **extra):
        return s.post_form(owner, url, data, **extra)

    def counts(schema):
        return {table: t.one(f'SELECT count(*) FROM "{schema}"."{table}"') for table in COUNTED}

    def balance(name):
        return Decimal(str(t.party_balance(name)))

    def ledger(account):
        return Decimal(str(t.one(LEDGER, [account])))

    other_before = counts(other_schema)
    t.exec("INSERT INTO walk_in_payment_settings (enabled) VALUES (true) "
           "ON CONFLICT (singleton) DO UPDATE SET enabled = true")

    # ── Items and parties ────────────────────────────────────────────────
    phone, cable, case = "CO PHONE", "CO CABLE", "CO CASE"
    for item, price, kept in ((phone, "41000", "serial"), (cable, "450", "quantity"), (case, "600", "quantity")):
        form("/items/add-new-item/", {"item_name": item, "sale_price": price, "storage": "SHOP", "stock_kept": kept})
    found = s.kept(owner.get("/items/update-item/", {"search_name": case}, **XHR)).json()
    edited = form("/items/update-item/", {"item_id": found.get("item", {}).get("item_id"), "item_name": case,
                                          "sale_price": "650", "storage": "SHOP", "item_code": "", "category": "",
                                          "brand": "", "stock_kept": "quantity"}, **XHR).json()
    kinds = dict(t.q("SELECT item_name, auto_serial_items_by_quantity(item_id) FROM items WHERE item_name LIKE 'CO %%'"))
    t.check(g, "items are added through the items screen, each with how its stock is kept, and edited",
            kinds == {phone: False, cable: True, case: True} and edited.get("status") == "success"
            and float(t.one("SELECT sale_price FROM items WHERE item_name = %s", [case])) == 650, f"{kinds} {edited}")
    names = {"vendor": "CO VENDOR", "customer": "CO CUSTOMER", "freight": "CO FREIGHT", "bank": "CO BANK",
             "safe": "CO SAFE"}
    added = []
    for key, primary, direction, label in (("vendor", "Vendor", "Credit", "vendor"),
                                           ("customer", "Customer", "Debit", "customer"),
                                           ("freight", "Expense", "Debit", None), ("bank", "Both", "Debit", "bank"),
                                           ("safe", "Both", "Debit", "bank")):
        data = {"party_name": names[key], "party_type": primary, "opening_balance": "0", "balance_type": direction,
                "contact_info": "", "address": ""}
        if label:
            data["secondary_account_type"] = label
        added.append(form("/parties/add-new-party/", data).json().get("status"))
    t.check(g, "parties are added through the parties screen", added == ["success"] * 5, added)

    # ── Opening cash ─────────────────────────────────────────────────────
    form("/set-opening/api/opening-cash/set/", {"amount": "500000"})
    opening_cash = s.get_json(owner, "/set-opening/api/opening-cash/")
    t.check(g, "opening cash is set", opening_cash.get("is_set") is True
            and Decimal(str(opening_cash.get("amount"))) == Decimal("500000"), opening_cash)

    # ── Documents that each hold both kinds of line ─────────────────────
    stock = s.post_json(owner, "/opening-stock/api/create/", {"as_of_date": "2025-12-01", "items": [
        phones(phone, 30000, ["OP-1", "OP-2"]), counted(cable, 10, 250)]})
    bought = s.post_json(owner, PURCHASE, s.bill_body(names["vendor"], [
        phones(phone, 32000, ["PH-1", "PH-2", "PH-3"]), counted(cable, 20, 300), counted(case, 5, 400)]))
    bill = s.last_bill()
    sale = s.post_json(owner, SALE, s.sale_body(names["customer"], [
        sold(phone, 40000, ["OP-1", "PH-1"]), counted(cable, 14, 450), counted(case, 2, 600)]))
    invoice = sale.get("sale_id")
    back = s.post_json(owner, "/saleReturn/create-sale-return/", {
        "action": "submit", "party_name": names["customer"], "return_date": "2025-12-13", "description": "",
        "return_id": "", "serials": ["PH-1"], "lines": [{"invoice_id": invoice, "item_name": cable, "qty": 3}]})
    away = s.post_json(owner, "/purchaseReturn/create-purchase-return/", {
        "action": "submit", "party_name": names["vendor"], "return_date": "2025-12-14", "description": "",
        "return_id": "", "serials": ["PH-3"], "lines": [{"bill_id": bill, "item_name": case, "qty": 1}]})
    t.check(g, "the opening stock, bill, sale and both returns are saved through their screens, each with both kinds",
            stock.get("status") == "success" and bought.get("success") is True and invoice
            and back.get("success") is True and away.get("success") is True,
            f"{stock} {bought} {sale} {back} {away}")

    # ── Payments, a receipt, a contra entry and owner equity ────────────
    before = counts(t.schema)
    for party, amount, day in (("freight", 1300, "2025-12-11"), ("vendor", 50000, "2025-12-15")):
        form("/payments/payment/", {"action": "submit", "search_name": names[party], "amount": str(amount),
                                    "payment_date": day, "description": f"{party} paid"})
    form("/receipts/receipt/", {"action": "submit", "search_name": names["customer"], "amount": "30000",
                                "receipt_date": "2025-12-16", "description": "received"})
    form("/contra/contra/", {"action": "submit", "contra_date": "2025-12-17", "from_search_name": names["bank"],
                             "to_search_name": names["safe"], "amount": "20000", "description": "moved"})
    after = counts(t.schema)
    t.check(g, "two payments, a receipt and a contra entry are saved through their screens",
            (after["payments"] - before["payments"], after["receipts"] - before["receipts"],
             after["contra_entries"] - before["contra_entries"]) == (2, 1, 1), f"{before} {after}")
    freight = t.one("SELECT payment_id FROM payments p JOIN parties x USING (party_id) WHERE x.party_name = %s",
                    [names["freight"]])
    attached = s.post_json(owner, f"/landed-cost/payment/{freight}/", {
        "request_key": str(uuid4()), "reason": "freight",
        "links": [{"target": "bill", "id": bill, "amount": "1300.00", "share_method": "equal"}]})
    t.check(g, "the freight payment is attached to the bill",
            attached.get("status") == "attached"
            and t.q("SELECT purchase_invoice_id, amount::float FROM landed_cost_links") == [(bill, 1300.0)], attached)
    accounts = s.get_json(owner, "/owner-equity/api/equity-accounts/").get("accounts") or []
    equity = [s.post_json(owner, "/owner-equity/api/add/", {
        "direction": direction, "amount": amount, "txn_date": day, "equity_account": accounts[0] if accounts else "",
        "description": direction}) for direction, amount, day in (("injection", 50000, "2025-12-18"),
                                                                 ("withdrawal", 5000, "2025-12-19"))]
    t.check(g, "owner equity takes an injection and a withdrawal",
            accounts and all(answer.get("status") == "success" for answer in equity), f"{accounts} {equity}")

    # ── The books, by hand ───────────────────────────────────────────────
    # Sale 80,000 + 6,300 + 1,200 = 87,500, less the return 40,000 + 1,350 and 30,000 received.
    # Bill 96,000 + 6,000 + 2,000 = 104,000, less the return 32,000 + 400 and 50,000 paid.
    # Cash 500,000 - 1,300 - 50,000 + 30,000 + 50,000 - 5,000.
    def rows(url):
        answer = s.post_json(owner, url, {})  # these reports send their rows as JSON text
        return {row["name"]: Decimal(str(row["balance"]))
                for row in (json.loads(answer) if isinstance(answer, str) else answer)}

    receivable, payable = rows(R + "accounts-receivable/"), rows(R + "accounts-payable/")
    t.check(g, "the customer owes 16,150 and the vendor is owed 21,600",
            receivable.get(names["customer"]) == Decimal("16150") and payable.get(names["vendor"]) == Decimal("21600"),
            f"{receivable.get(names['customer'])} {payable.get(names['vendor'])}")
    t.check(g, "cash is 523,700, the two bank parties moved 20,000 and the freight account holds 1,300",
            (ledger("Cash"), balance(names["bank"]) + balance(names["safe"]), abs(balance(names["bank"])),
             abs(balance(names["freight"]))) == (Decimal("523700"), Decimal("0"), Decimal("20000"), Decimal("1300")),
            f"{ledger('Cash')} {balance(names['bank'])} {balance(names['safe'])} {balance(names['freight'])}")
    # Phones at their own price: OP-1 30,000 and PH-1 32,000, and PH-1 came back. Cables oldest first:
    # 10 at 250 and 4 at 300, and the 3 that came back are the 300 ones. Cases: 2 at 400.
    t.check(g, "cost of goods sold is 33,600: each phone at its own price, the accessories oldest first",
            ledger("Cost of Goods Sold") == Decimal("33600"), ledger("Cost of Goods Sold"))
    worth = s.post_json(owner, R + "stock-worth-report/", {})
    worth = json.loads(worth) if isinstance(worth, str) else worth
    worth_rows = worth if isinstance(worth, list) else worth.get("rows", worth.get("data", []))
    value = sum(Decimal(str(row.get("purchase_value") or 0)) for row in worth_rows)
    account = t.one("SELECT COALESCE(sum(jl.debit) - sum(jl.credit), 0) FROM journallines jl "
                    "JOIN chartofaccounts a ON a.account_id = jl.account_id WHERE a.account_name ILIKE 'Inventory%%'")
    t.check(g, "Stock Worth is 100,500, what the stock account holds",
            value == Decimal("100500") and Decimal(str(account)) == Decimal("100500"), f"{value} {account}")
    # The freight is shared over the bill's 28 pieces, and 23 of them are in stock.
    linked = sum(Decimal(str(row.get("linked_expenses") or 0)) for row in worth_rows)
    t.check(g, "and it carries the freight of the bill's 23 pieces still in stock, 1,067.86",
            abs(linked - Decimal("1300") * 23 / 28) < Decimal("0.5"), linked)
    t.assert_tb(g, "the company's vouchers")

    # ── Stock: every piece in one state ──────────────────────────────────
    wrong_look = t.one(
        "SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
        "WHERE auto_serial_items_by_quantity(pi.item_id) <> (u.serial_number ~ '^AS-[0-9]{10}$')")
    two_states = t.one(
        "SELECT count(*) FROM purchaseunits u WHERE (u.in_stock::int "
        "+ (SELECT count(*) FROM soldunits su WHERE su.unit_id = u.unit_id AND su.status = 'Sold') "
        "+ (SELECT count(*) FROM purchasereturnitems ri WHERE ri.serial_number = u.serial_number)) <> 1")
    summary = s.post_json(owner, R + "stock-summary/", {})
    summary = json.loads(summary) if isinstance(summary, str) else summary
    shown = {row["item_name"]: int(row["quantity_in_stock"]) for row in summary if row["item_name"].startswith("CO ")}
    t.check(g, "every piece is in stock, sold or returned to the vendor, and never two of them", two_states == 0,
            two_states)
    t.check(g, "a piece kept by quantity never has a typed serial, and a phone never a generated one",
            wrong_look == 0, wrong_look)
    t.check(g, "the Stock Report counts 3 phones, 19 cables and 2 cases, the pieces in stock",
            shown == {phone: 3, cable: 19, case: 2}
            and shown == {item: s.in_stock(item) for item in (phone, cable, case)}, shown)

    # ── Month-end close ──────────────────────────────────────────────────
    preview = s.get(owner, "/month-close/api/preview/", {"year": 2025, "month": 12})
    closed = s.post_json(owner, "/month-close/api/close/", {"year": 2025, "month": 12})
    again = s.kept(owner.post("/month-close/api/close/", json.dumps({"year": 2025, "month": 12}),
                              content_type="application/json"))
    t.check(g, "December 2025 closes once, and a second close is refused",
            preview.status_code == 200 and closed.get("status") == "success" and again.status_code >= 400,
            f"{closed} {again.status_code}")
    t.assert_tb(g, "the month-end close")
    statement = s.post_json(owner, R + "monthly-income/", {"from_date": "2025-12-01", "to_date": "2025-12-31"})
    figures = t.q("SELECT sales_amount, cogs_amount, expenses_amount, profit_amount FROM period_closes "
                  "WHERE period_year = 2025 AND period_month = 12")
    t.check(g, "the closed December's Income Statement agrees with its close: sales 46,150, cost 33,600, profit 11,250",
            statement.get("cost_basis") == "sold" and figures
            and [Decimal(str(statement.get(k))) for k in ("total_sales", "total_cogs", "total_expenses", "profit_loss")]
            == [Decimal(str(v)) for v in figures[0]]
            == [Decimal("46150"), Decimal("33600"), Decimal("1300"), Decimal("11250")], f"{statement} {figures}")

    # ── Every screen and report of the company opens ─────────────────────
    pages = ("/home/", "/items/items-dash/", "/parties/parties-dash/", "/payments/payment/", "/receipts/receipt/",
             "/contra/contra/", "/set-opening/", "/owner-equity/", "/month-close/", "/daily-closing/", "/opening-stock/",
             PURCHASE, SALE, "/saleReturn/create-sale-return/", "/purchaseReturn/create-purchase-return/",
             "/sales-reports/", R + "stock-summary/", R + "stock-report/", R + "trial-balance/",
             R + "detailed-ledger/", R + "detailed-ledger2/", R + "cash-ledger/", R + "accounts-receivable/",
             R + "accounts-payable/", R + "bank-accounts/", R + "stock-worth-report/", R + "item-history/",
             R + "item-detail/", R + "serial-ledger/", R + "item-last-purchase/", R + "item-last-sale/",
             R + "monthly-income/", "/settings/", "/activity/", "/report-email/", f"/landed-cost/payment/{freight}/")
    opened = {page: s.get(owner, page).status_code for page in pages}
    # The report email is a setting of the installation too: where it is off, its page is refused to everyone.
    if not django_settings.REPORT_EMAIL_ENABLED and opened["/report-email/"] == 403:
        opened["/report-email/"] = 200
    reads = [s.kept(owner.post(R + url, "{}", content_type="application/json"))
             for url in ("stock-summary/", "stock-report/", "trial-balance/", "bank-accounts/", "stock-worth-report/",
                         "item-last-purchase/", "item-last-sale/")]
    reads += [s.kept(owner.post(R + url, json.dumps(body), content_type="application/json")) for url, body in (
        ("cash-ledger/", SPAN), ("monthly-income/", SPAN),
        ("detailed-ledger/", {"party_name": names["customer"], **SPAN}),
        ("detailed-ledger2/", {"party_name": names["vendor"], **SPAN}),
        ("item-history/", {"item_name": cable, **SPAN}), ("item-detail/", {"item_name": cable}),
        ("serial-ledger/", {"serial": "PH-2"}))]
    reads += [s.get(owner, f"/sales-reports/api/{api}/", {"from": "2025-01-01", "to": "2026-12-31"})
              for api in ("summary", "sale-wise", "trend", "invoice-register")]
    reads += [s.get(owner, f"/home/api/dash/{api}/") for api in ("sales/today", "sales/chart", "stock/kpi", "stock/low",
                                                                "stock/fast", "customers/top", "vendors/top",
                                                                "receivables/aging", "transactions/recent", "alerts")]
    reads += [s.get(owner, "/payments/get-old-payments/"), s.get(owner, "/receipts/get-old-receipts/"),
              s.get(owner, "/contra/get-old-contras/"), s.get(owner, "/spotlight/search/", {"q": "CO "}),
              s.get(owner, "/activity/api/team/", {"days": 30})]
    t.check(g, f"every screen opens ({len(pages)}) and every report answers ({len(reads)})",
            all(code == 200 for code in opened.values()) and all(r.status_code == 200 for r in reads),
            str({page: code for page, code in opened.items() if code != 200})
            + str([(r.request.get("PATH_INFO"), r.status_code) for r in reads if r.status_code != 200]))
    away_pages = {url: owner.get(url).status_code for url in ("/draft/", "/draft/pending/screen/", "/stock-locations/")}
    t.check(g, "Draft Invoices and stock locations are not offered to the company",
            all(code != 200 for code in away_pages.values()), away_pages)

    # ── A refusal about a quantity, in the four other languages ─────────
    refused = s.post_json(owner, SALE, s.sale_body(names["customer"], [counted(cable, 500, 450)], date="2025-12-20"))
    message = refused.get("message") or ""
    said = {}
    for language in ("ur", "ar", "hi", "fa"):
        with translation.override(language):
            said[language] = worded(message)
    t.check(g, "selling more than there is is refused in items and quantities, with its words in four more languages",
            refused.get("success") is False and cable in message and "19" in message
            and all(words != message and cable in words for words in said.values()), f"{message} {said}")

    t.check(g, "a generated serial was there to leak",
            t.one("SELECT count(*) FROM purchaseunits WHERE serial_number ~ '^AS-[0-9]{10}$'") == 35)
    s.nothing_generated(f"no answer to the company carried a generated serial number ({len(s.bodies)} read)")
    t.check(g, "another company reads the same afterwards", counts(other_schema) == other_before)
    t.no_empty_journals(g, "the company")


if __name__ == "__main__":
    main(run, GROUP, "Chosen Items Company", options=("shipping", "allocation"))
