#!/usr/bin/env python3
"""Automatic serials through the Django runtime: the rest of what the client company uses.

A company of its own, provisioned for this module and dropped at the end, gets the
client's switches (everything on but what the client has off, AUTO_SERIALS_PLAN.md) with
the option and linked expenses on. Its manager, a member with every permission, then uses
through the screens what the other automatic serials modules do not: items and parties,
opening cash, payments, receipts, contra entries, owner equity and month-end close, around
the acceptance example's bill, sale and returns. It checks that:

- each one is saved, and the books, the party balances and cash follow the vouchers;
- every screen and report the client has switched on opens;
- every feature the client has switched off stays refused;
- no response carries a serial number;
- another company reads the same afterwards.
"""

from decimal import Decimal
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
GROUP = "automatic serials company"
PATCH = ROOT / "tenancy/sql/add_auto_serials.sql"
GENERATED = re.compile(rb"AS-\d{10}")
R = "/accountsReports/"
SPAN = {"from_date": "2025-01-01", "to_date": "2026-12-31"}
XHR = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
# The client's switches as read from production on 2026-12-14: everything on but these.
CLIENT_OFF = [
    "stock_reports.serial_ledger_sold_flag", "stock_reports.serial_ledger_purchase_only",
    "stock_reports.serial_ledger_sale_only", "stock_reports.item_detail",
    "monthly_reports.monthly_position",
    "sales_reports.product_profitability", "sales_reports.customer_profitability",
    "sales_reports.sales_by_product", "sales_reports.sales_by_customer",
    "draft_invoices", "team_activity", "report_email", "attachments",
]
# Each switched-off feature's own address, as the side panel or its page would ask for it.
REFUSED = ("/draft/", "/activity/", "/report-email/", R + "item-detail/", R + "serial-ledger-sold-flag/",
           R + "serial-ledger-purchase-only/", R + "serial-ledger-sale-only/", R + "monthly-position/",
           "/sales-reports/api/product-profitability/", "/sales-reports/api/customer-profitability/",
           "/sales-reports/api/sales-by-product/", "/sales-reports/api/sales-by-customer/")
COUNTED = ("items", "parties", "payments", "receipts", "contra_entries", "purchaseinvoices", "salesinvoices",
           "journalentries", "journallines", "purchaseunits")


def run(t, other_schema):
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    bodies = []

    def kept(response):
        if response.get("Content-Type", "").startswith(("application/json", "text/html")):
            bodies.append((response.request.get("PATH_INFO"), response.content))
        return response

    def post(url, payload, **extra):
        return kept(session.post(url, json.dumps(payload), content_type="application/json", **extra))

    def form(url, data, **extra):
        return kept(session.post(url, data, **extra))

    def get(url, params=None, **extra):
        return kept(session.get(url, params or {}, **extra))

    def counts(schema):
        return {table: t.one(f'SELECT count(*) FROM "{schema}"."{table}"') for table in COUNTED}

    def balance(name):
        return Decimal(str(t.party_balance(name)))

    other_before = counts(other_schema)

    # ── The client's switches, the option and linked expenses ───────────
    t.call_json("SELECT set_auto_serial_settings(%s::jsonb, 'company test', 'disposable company')",
                [json.dumps({"enabled": True})])
    t.call_json("SELECT set_landed_cost_settings(%s::jsonb, 'company test', 'disposable company')",
                [json.dumps({"attach_enabled": True})])
    manager = get_user_model().objects.create(username=f"auto_{uuid4().hex[:16]}")
    manager.user_permissions.set(Permission.objects.filter(content_type__app_label="auth"))
    Membership.objects.create(user=manager, company=company)
    session = Client(SERVER_NAME=host)
    session.force_login(manager)
    company.refresh_from_db()
    t.check(g, "the company has the client's switches, the option and linked expenses",
            company.disabled_features == CLIENT_OFF
            and t.one("SELECT auto_serial_enabled()") is True
            and t.one("SELECT (landed_cost_settings_json()->>'attach_enabled')::boolean") is True)

    # ── Items and parties ────────────────────────────────────────────────
    a10, cover = t.name("CO A10"), t.name("CO COVER")
    for item, price in ((a10, "41000"), (cover, "800")):
        form("/items/add-new-item/", {"item_name": item, "sale_price": price, "storage": "SHOP"})
    found = get("/items/update-item/", {"search_name": cover}, **XHR).json()
    edited = form("/items/update-item/", {"item_id": found.get("item", {}).get("item_id"), "item_name": cover,
                                          "sale_price": "850", "storage": "SHOP", "item_code": "", "category": "",
                                          "brand": ""}, **XHR).json()
    t.check(g, "items are added and edited through the items screen",
            t.one("SELECT count(*) FROM items WHERE item_name IN (%s, %s)", [a10, cover]) == 2
            and edited.get("status") == "success"
            and float(t.one("SELECT sale_price FROM items WHERE item_name = %s", [cover])) == 850, edited)
    names = {"vendor": t.name("CO VENDOR"), "customer": t.name("CO CUSTOMER"), "freight": t.name("CO FREIGHT"),
             "bank": t.name("CO BANK"), "safe": t.name("CO SAFE")}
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
    customer_row = get("/parties/update-party/", {"search_name": names["customer"]}, **XHR).json().get("party", {})
    changed = form("/parties/update-party/", {
        "party_id": customer_row.get("party_id"), "party_name": names["customer"], "party_type": "Customer",
        "opening_balance": "0", "balance_type": "Debit", "contact_info": "0300 1234567", "address": "Shop 4",
        "secondary_account_type": "customer"}, **XHR).json()
    t.check(g, "parties are added and edited through the parties screen",
            added == ["success"] * 5 and changed.get("status") == "success"
            and t.one("SELECT contact_info FROM parties WHERE party_name = %s", [names["customer"]]) == "0300 1234567",
            f"{added} {changed}")

    # ── Opening cash ─────────────────────────────────────────────────────
    form("/set-opening/api/opening-cash/set/", {"amount": "500000"})
    opening_cash = get("/set-opening/api/opening-cash/").json()
    t.check(g, "opening cash is set", opening_cash.get("is_set") is True
            and Decimal(str(opening_cash.get("amount"))) == Decimal("500000"), opening_cash)

    # ── The acceptance example's documents ───────────────────────────────
    stock = post("/opening-stock/api/create/", {"as_of_date": "2025-12-01",
                                                "items": [{"item_name": a10, "qty": 5, "unit_price": 30000}]}).json()
    bought = post("/purchase/purchasing/", {
        "party_name": names["vendor"], "purchase_date": "2025-12-10", "action": "submit", "purchase_type": "credit",
        "description": "", "items": [{"item_name": a10, "qty": 10, "unit_price": 32000},
                                     {"item_name": cover, "qty": 3, "unit_price": 500}]}).json()
    bill = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE NOT is_opening")
    sold = post("/sale/sales/", {
        "party_name": names["customer"], "sale_date": "2025-12-12", "action": "submit", "description": "",
        "sale_type": "credit", "items": [{"item_name": a10, "qty": 7, "unit_price": 40000, "notes": ["IMEI 3567"]},
                                         {"item_name": cover, "qty": 1, "unit_price": 900}]}).json()
    back = post("/saleReturn/create-sale-return/", {
        "action": "submit", "party_name": names["customer"], "return_date": "2025-12-13", "description": "",
        "return_id": "", "lines": [{"invoice_id": sold.get("sale_id"), "item_name": a10, "qty": 2}]}).json()
    away = post("/purchaseReturn/create-purchase-return/", {
        "action": "submit", "party_name": names["vendor"], "return_date": "2025-12-14", "description": "",
        "return_id": "", "lines": [{"bill_id": bill, "item_name": a10, "qty": 3}]}).json()
    t.check(g, "the opening stock, bill, sale and both returns are saved through their screens",
            stock.get("status") == "success" and bought.get("success") is True and sold.get("sale_id")
            and back.get("success") is True and away.get("success") is True,
            f"{stock} {bought} {sold} {back} {away}")

    # ── Payments, receipts, contra and owner equity ─────────────────────
    before = counts(t.schema)
    for function, party, amount, day in (("payment", "freight", 1300, "2025-12-11"),
                                         ("payment", "vendor", 100000, "2025-12-15")):
        form("/payments/payment/", {"action": "submit", "search_name": names[party], "amount": str(amount),
                                    "payment_date": day, "description": f"{party} paid"})
    form("/receipts/receipt/", {"action": "submit", "search_name": names["customer"], "amount": "100000",
                                "receipt_date": "2025-12-16", "description": "received"})
    form("/contra/contra/", {"action": "submit", "contra_date": "2025-12-17", "from_search_name": names["bank"],
                             "to_search_name": names["safe"], "amount": "20000", "description": "moved"})
    after = counts(t.schema)
    t.check(g, "two payments, a receipt and a contra entry are saved through their screens",
            (after["payments"] - before["payments"], after["receipts"] - before["receipts"],
             after["contra_entries"] - before["contra_entries"]) == (2, 1, 1), f"{before} {after}")
    freight = t.one("SELECT min(payment_id) FROM payments")
    attached = post(f"/landed-cost/payment/{freight}/", {
        "request_key": str(uuid4()), "reason": "freight",
        "links": [{"target": "bill", "id": bill, "amount": "1300.00", "share_method": "equal"}]}).json()
    t.check(g, "the freight payment is attached to the bill", attached.get("status") == "attached", attached)
    accounts = get("/owner-equity/api/equity-accounts/").json().get("accounts") or []
    equity = [post("/owner-equity/api/add/", {"direction": direction, "amount": amount, "txn_date": day,
                                              "equity_account": accounts[0] if accounts else "",
                                              "description": direction}).json()
              for direction, amount, day in (("injection", 50000, "2025-12-18"), ("withdrawal", 5000, "2025-12-19"))]
    moves = get("/owner-equity/api/transactions/").json()
    t.check(g, "owner equity takes an injection and a withdrawal",
            accounts and all(answer.get("status") == "success" for answer in equity)
            and len(moves if isinstance(moves, list) else moves.get("transactions", moves.get("rows", []))) >= 2,
            f"{accounts} {equity} {str(moves)[:200]}")

    # ── The books ────────────────────────────────────────────────────────
    # Bill 321,500 less the vendor return 96,000 and 100,000 paid; sale 280,900 less the
    # return 80,000 and 100,000 received; cash 500,000 - 1,300 - 100,000 + 100,000 + 50,000
    # - 5,000; 20,000 moved from one bank party to the other.
    def rows(url):
        answer = post(url, {}).json()  # these reports send their rows as JSON text
        return {row["name"]: Decimal(str(row["balance"]))
                for row in (json.loads(answer) if isinstance(answer, str) else answer)}

    receivable, payable = rows(R + "accounts-receivable/"), rows(R + "accounts-payable/")
    t.check(g, "the customer owes 100,900 and the vendor is owed 125,500",
            receivable.get(names["customer"]) == Decimal("100900") and payable.get(names["vendor"]) == Decimal("125500"),
            f"{receivable.get(names['customer'])} {payable.get(names['vendor'])}")
    cash = Decimal(str(t.one("SELECT COALESCE(sum(jl.debit) - sum(jl.credit), 0) FROM journallines jl "
                             "JOIN chartofaccounts a ON a.account_id = jl.account_id WHERE a.account_name = 'Cash'")))
    t.check(g, "cash is 543,700, each bank party moved 20,000 and the freight account holds 1,300",
            (cash, balance(names["bank"]) + balance(names["safe"]), abs(balance(names["bank"])),
             abs(balance(names["freight"]))) == (Decimal("543700"), Decimal("0"), Decimal("20000"), Decimal("1300")),
            f"{cash} {balance(names['bank'])} {balance(names['safe'])} {balance(names['freight'])}")
    cogs = t.one("SELECT COALESCE(sum(jl.debit) - sum(jl.credit), 0) FROM journallines jl "
                 "JOIN chartofaccounts a ON a.account_id = jl.account_id WHERE a.account_name = 'Cost of Goods Sold'")
    t.check(g, "cost of goods sold is the oldest pieces less the returned ones: 150,500",
            Decimal(str(cogs)) == Decimal("150500"), cogs)
    t.assert_tb(g, "the company's vouchers")

    # ── Month-end close ──────────────────────────────────────────────────
    # December holds the example's sale, cost and freight, so its close has lines to post.
    preview = get("/month-close/api/preview/", {"year": 2025, "month": 12})
    closed = post("/month-close/api/close/", {"year": 2025, "month": 12}).json()
    again = post("/month-close/api/close/", {"year": 2025, "month": 12})
    overview = get("/month-close/api/overview/")
    t.check(g, "December 2025 closes once, and a second close is refused",
            preview.status_code == 200 and closed.get("status") == "success" and again.status_code >= 400
            and b"2025" in overview.content, f"{closed} {again.status_code}")
    t.assert_tb(g, "the month-end close")
    statement = post("/accountsReports/monthly-income/", {"from_date": "2025-12-01", "to_date": "2025-12-31"}).json()
    figures = t.q("SELECT sales_amount, cogs_amount, expenses_amount, profit_amount FROM period_closes "
                  "WHERE period_year = 2025 AND period_month = 12")
    t.check(g, "the closed December's Income Statement agrees with its close, the freight still in its expenses",
            statement.get("cost_basis") == "sold" and figures
            and [Decimal(str(statement.get(k))) for k in ("total_sales", "total_cogs", "total_expenses", "profit_loss")]
            == [Decimal(str(v)) for v in figures[0]]
            and Decimal(str(statement["total_expenses"])) == Decimal("1300"), f"{statement} {figures}")

    # ── Every switched-on screen and report opens ────────────────────────
    pages = ("/home/", "/items/items-dash/", "/parties/parties-dash/", "/payments/payment/", "/receipts/receipt/",
             "/contra/contra/", "/set-opening/", "/owner-equity/", "/month-close/", "/daily-closing/", "/opening-stock/",
             "/purchase/purchasing/", "/sale/sales/", "/sales-reports/", R + "stock-summary/", R + "trial-balance/",
             R + "detailed-ledger/", R + "detailed-ledger2/", R + "cash-ledger/", R + "accounts-receivable/",
             R + "accounts-payable/", R + "bank-accounts/", R + "stock-worth-report/", R + "item-history/",
             R + "item-last-purchase/", R + "item-last-sale/", R + "monthly-income/", "/settings/",
             f"/landed-cost/payment/{freight}/")
    opened = {page: get(page).status_code for page in pages}
    reads = [post(R + url, {}) for url in ("stock-summary/", "trial-balance/", "bank-accounts/", "stock-worth-report/",
                                           "item-last-purchase/", "item-last-sale/")]
    reads += [post(R + "cash-ledger/", SPAN), post(R + "monthly-income/", SPAN),
              post(R + "detailed-ledger/", {"party_name": names["customer"], **SPAN}),
              post(R + "detailed-ledger2/", {"party_name": names["vendor"], **SPAN}),
              post(R + "item-history/", {"item_name": a10, **SPAN})]
    reads += [get(f"/sales-reports/api/{api}/", {"from": "2025-01-01", "to": "2026-12-31"})
              for api in ("summary", "sale-wise", "trend", "invoice-register")]
    reads += [get(f"/home/api/dash/{api}/") for api in ("sales/today", "sales/chart", "stock/kpi", "stock/low",
                                                       "stock/fast", "customers/top", "vendors/top",
                                                       "receivables/aging", "transactions/recent", "alerts")]
    reads += [get("/payments/get-old-payments/"), get("/receipts/get-old-receipts/"), get("/contra/get-old-contras/"),
              get("/spotlight/search/", {"q": "CO "})]
    t.check(g, f"every switched-on screen opens ({len(pages)}) and every report answers ({len(reads)})",
            all(code == 200 for code in opened.values()) and all(r.status_code == 200 for r in reads),
            str({page: code for page, code in opened.items() if code != 200})
            + str([(r.request.get("PATH_INFO"), r.status_code) for r in reads if r.status_code != 200]))

    # ── Every switched-off feature stays refused ─────────────────────────
    # A refused module goes to the dashboard; a refused report goes to a report of its page that is on.
    elsewhere = {R + "monthly-position/": R + "monthly-income/"}
    refused = {}
    for url in REFUSED:
        answer = session.get(url)
        refused[url] = (answer.status_code, answer.get("Location", ""))
    expected = {url: elsewhere.get(url, R + "stock-summary/" if url.startswith(R) else "/home/") for url in REFUSED}
    t.check(g, f"every switched-off feature is refused ({len(REFUSED)})",
            all(code == 403 or (code == 302 and where.endswith(expected[url]))
                for url, (code, where) in refused.items()),
            str({url: value for url, value in refused.items()
                 if not (value[0] == 403 or value[1].endswith(expected[url]))}))

    leaks = sorted({path for path, content in bodies if GENERATED.search(content)})
    t.check(g, f"no response carries a serial number ({len(bodies)} read)", not leaks and len(bodies) > 60, str(leaks))
    t.check(g, "a generated serial was there to leak",
            t.one("SELECT count(*) FROM purchaseunits WHERE serial_number ~ '^AS-[0-9]{10}$'") == 18)
    t.check(g, "another company reads the same afterwards", counts(other_schema) == other_before)
    t.no_empty_journals(g, "the client company")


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
    name = f"Auto Serials Company {RUN_TAG}"
    call_command("provision_tenant", name, all_features=True, stdout=StringIO())
    company = Company.objects.get(name=name)
    Company.objects.filter(pk=company.pk).update(disabled_features=CLIENT_OFF)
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
        assert company.name.startswith("Auto Serials Company ")
        reset_search_path()
        # The schema goes first: its opening cash row refers to the member who set it.
        with connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA "{company.schema_name}" CASCADE')
        company.delete()
        get_user_model().objects.exclude(pk__in=existing_users).delete()
        reset_search_path()
    return _print_and_exit([(company.schema_name, r) for r in t.results])


if __name__ == "__main__":
    if not PATCH.exists():
        print("SKIP: the historical runtime predates automatic serials.")
        raise SystemExit(0)
    raise SystemExit(main())
