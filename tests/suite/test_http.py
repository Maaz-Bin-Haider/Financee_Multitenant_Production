#!/usr/bin/env python3
"""HTTP layer: drives the real Django views through the test client as a
logged-in tenant user. Verifies pages render, JSON APIs respond without server
errors (no 5xx), auth endpoints work, and a master-data write flow succeeds.
On builds with the restored dark mode it also checks that the theme toggle and
the theme scripts reach the page (the Phase 3B rehearsal runs this file inside
an older image, whose base.html only carries the retired toggle in a comment).

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \
        python tests/suite/test_http.py
"""
import inspect
import json
import os
import re
import sys
import time
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")

import django  # noqa: E402
django.setup()

from django.test import Client  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.models import Permission  # noqa: E402
from django.conf import settings  # noqa: E402
from django.db import connection, transaction  # noqa: E402
from django.urls import Resolver404, resolve  # noqa: E402
from tenancy.models import Company, Membership  # noqa: E402
from tenancy.utils import reset_search_path, set_search_path  # noqa: E402

TAG = f"{time.strftime('%H%M%S')}_{os.getpid()}"
RESULTS = []


def chk(name, ok, detail=""):
    RESULTS.append((name, bool(ok), "" if ok else str(detail)))


def build_has_dark_mode():
    """Whether the RUNNING build's base.html carries the restored theme toggle."""
    try:
        base = (settings.BASE_DIR / "templates" / "base" / "base.html").read_text(encoding="utf-8")
    except OSError:
        return False
    return "data-theme-toggle" in base


def check_secondary_account_types(client, schema_name):
    def tenant_query(sql, params=()):
        set_search_path(schema_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchall()
        finally:
            reset_search_path()

    # Some recovery rehearsals run this HTTP harness against an older image.
    if not tenant_query("SELECT to_regclass('party_reporting_classifications')")[0][0]:
        return

    prefix = f"HTTP CLASSIFICATION {TAG}"
    cases = {
        "bank_debit": ("Both", "125", "Debit", "bank"),
        "bank_credit": ("Both", "75", "Credit", "bank"),
        "bank_settled": ("Both", "0", "Debit", "bank"),
        "customer": ("Customer", "240", "Debit", "customer"),
        "vendor": ("Both", "60", "Debit", "vendor"),
        "legacy": ("Both", "90", "Debit", None),
        "credit": ("Both", "64", "Credit", "vendor"),
        "expense": ("Expense", "0", "Debit", None),
    }
    names = {key: f"{prefix} {key.upper()}" for key in cases}
    add_url = "/parties/add-new-party/"
    update_url = "/parties/update-party/"
    xhr = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}

    def decoded(value):
        return json.loads(value) if isinstance(value, str) else value

    def dashboard_trade(report):
        return {row["name"]: row for row in decoded(client.get(f"/home/api/{report}/").json())}

    def report_amounts(rows):
        return {row["name"]: Decimal(str(row["balance"])) for row in rows}

    def dashboard_banks():
        return client.get("/home/api/bank-accounts/").json()["data"]

    def bank_rows(report):
        return {row["account"]: (Decimal(row["debit_balance"]), Decimal(row["credit_balance"]))
                for row in report["accounts"]}

    with transaction.atomic():
        try:
            for key, (primary, amount, direction, category) in cases.items():
                data = {
                    "party_name": names[key], "party_type": primary, "opening_balance": amount,
                    "balance_type": direction, "contact_info": "", "address": "",
                }
                if category is not None:
                    data["secondary_account_type"] = category
                response = client.post(add_url, data=data)
                chk(f"secondary type: create {key}", response.json().get("status") == "success", response.content[:200])

            trial_url = "/accountsReports/trial-balance/"
            trial = client.post(trial_url + "?include_totals=1").json()
            trial_rows = trial["rows"]
            chk("trial balance: footer totals preserve the original report rows",
                trial_rows == client.post(trial_url).json())
            chk("trial balance: fixture includes party detail and its control summaries", {
                names["customer"], names["credit"], "Accounts Receivable", "Accounts Payable",
            }.issubset({row["name"] for row in trial_rows}))
            ledger_debit, ledger_credit = tenant_query(
                "SELECT SUM(debit), SUM(credit) FROM journallines"
            )[0]
            totals = trial["totals"]
            chk("trial balance: footer counts each journal line once", (
                Decimal(totals["total_debit"]), Decimal(totals["total_credit"]), Decimal(totals["balance"]),
            ) == (ledger_debit, ledger_credit, ledger_debit - ledger_credit), totals)

            receivables = dashboard_trade("receivable")
            payables = dashboard_trade("payable")
            banks = dashboard_banks()
            balances = bank_rows(banks)
            expected = {"customer": "customer", "vendor": "vendor", "legacy": None}
            chk("secondary type: reporting labels and unclassified", all(
                receivables.get(names[key], {}).get("secondary_account_type", "missing") == category
                for key, category in expected.items()
            ), receivables)
            directory = {
                party["party_name"]: party for party in client.get("/parties/parties-list/").json()["parties"]
            }
            chk("secondary type: All Parties returns both the primary type and reporting category",
                all(directory.get(names[key], {}).get("party_type") == primary
                    and directory.get(names[key], {}).get("secondary_account_type", "missing") == category
                    for key, (primary, _amount, _direction, category) in cases.items()))
            chk("secondary type: credit and expense parties stay outside receivables",
                all(names[key] not in receivables for key in ("credit", "expense")))
            chk("bank accounts: bank parties appear only in the bank report",
                not balances.keys() & (receivables.keys() | payables.keys()))
            chk("bank accounts: current debit, credit and settled balances",
                balances.get(names["bank_debit"]) == (125, 0)
                and balances.get(names["bank_credit"]) == (0, 75)
                and balances.get(names["bank_settled"]) == (0, 0))
            chk("bank accounts: both totals reconcile to the rows", (
                Decimal(banks["debit_total"]), Decimal(banks["credit_total"])
            ) == tuple(map(sum, zip(*balances.values()))))

            for report, dashboard_rows in (("receivable", receivables), ("payable", payables)):
                response = client.post(f"/accountsReports/accounts-{report}/")
                chk(f"bank accounts: dashboard and Accounts Reports share {report} balances",
                    report_amounts(dashboard_rows.values()) == report_amounts(decoded(response.json())))
            chk("bank accounts: dashboard and Accounts Reports share bank balances",
                client.post("/accountsReports/bank-accounts/").json() == banks)
            dashboard = client.get("/home/").content
            chk("bank accounts: dashboard shows separate debit and credit totals",
                all(marker in dashboard for marker in (b'id="open-bank-accounts"', b'id="bank-debit-total"',
                                                       b'id="bank-credit-total"'))
                and b"Bank Receivables" not in dashboard)
            report_page = client.get("/accountsReports/bank-accounts/").content
            chk("bank accounts: Accounts Reports has a direct page and selector",
                b'data-initial-report="bank-accounts"' in report_page and b'id="btn-bank-accounts"' in report_page)

            viewer = get_user_model().objects.create_user(username=f"bank_ar_only_{TAG}")
            viewer.user_permissions.set(Permission.objects.filter(
                content_type__app_label="auth", codename__in=("view_accounts_reports_page", "view_receivable"),
            ))
            Membership.objects.create(user=viewer, company=Company.objects.get(schema_name=schema_name))
            restricted = Client(SERVER_NAME=client.defaults["SERVER_NAME"])
            restricted.force_login(viewer)
            chk("bank accounts: receivables-only permissions do not disclose bank credit balances",
                b'id="btn-bank-accounts"' not in restricted.get("/accountsReports/accounts-receivable/").content
                and restricted.post("/accountsReports/bank-accounts/").status_code == 302
                and restricted.get("/home/api/bank-accounts/").status_code == 403)

            original = decoded(tenant_query("SELECT get_accounts_receivable_json_excluding()")[0][0])
            chk("bank accounts: legacy receivables still contain the bank debit balance",
                report_amounts(original).get(names["bank_debit"]) == 125)

            for key, report, side in (("customer", "receivable", (240, 0)), ("credit", "payable", (0, 64))):
                name = names[key]
                primary, amount, direction, _ = cases[key]
                party = client.get(update_url, {"search_name": name}, **xhr).json()["party"]
                party_id = party["party_id"]
                party_fields = """
                    SELECT party_type, ar_account_id, ap_account_id, opening_balance, created_by
                    FROM parties WHERE party_id = %s
                """
                journal_fields = """
                    SELECT journal_id, account_id, debit, credit
                    FROM journallines WHERE party_id = %s ORDER BY journal_id, account_id
                """
                before = (tenant_query(party_fields, [party_id]), tenant_query(journal_fields, [party_id]))
                edit = {
                    "party_id": party_id, "party_name": name, "party_type": primary,
                    "opening_balance": amount, "balance_type": direction, "contact_info": "", "address": "",
                }
                response = client.post(update_url, data={**edit, "secondary_account_type": "bank"}, **xhr)
                trade = decoded(client.post(f"/accountsReports/accounts-{report}/").json())
                chk(f"bank accounts: reclassifying removes the party from both {report} reports",
                    response.json().get("status") == "success" and name not in dashboard_trade(report)
                    and name not in report_amounts(trade)
                    and bank_rows(dashboard_banks()).get(name) == side)
                after = (tenant_query(party_fields, [party_id]), tenant_query(journal_fields, [party_id]))
                chk(f"bank accounts: relabeling a {report} keeps primary type, accounts and journals", before == after)

                response = client.post(update_url, data={**edit, "secondary_account_type": "invalid"}, **xhr)
                chk(f"bank accounts: an invalid label leaves the bank {report} classification intact",
                    response.json().get("status") == "error" and bank_rows(dashboard_banks()).get(name) == side)
                response = client.post(update_url, data={**edit, "secondary_account_type": ""}, **xhr)
                current = dashboard_trade(report).get(name)
                chk(f"bank accounts: clearing the label restores the party to {report}",
                    response.json().get("status") == "success" and current is not None
                    and Decimal(str(current["balance"])) == Decimal(amount)
                    and name not in bank_rows(dashboard_banks()))
            if tenant_query("SELECT to_regprocedure('party_control_account(text)')")[0][0]:
                party = client.get(update_url, {"search_name": names["expense"]}, **xhr).json()["party"]
                response = client.post(update_url, data={
                    "party_id": party["party_id"], "party_name": names["expense"], "party_type": "Expense",
                    "opening_balance": "50", "balance_type": "Credit",
                }, **xhr)
                chk("party edit: invalid expense opening direction returns a safe message",
                    response.json() == {"status": "error", "message": "Choose a valid opening balance direction for this party type."},
                    response.content[:250])

                item = f"{prefix} AP CHECK"
                tenant_query("SELECT add_item_from_json(%s::jsonb)",
                             [json.dumps({"item_name": item, "sale_price": 100})])
                tenant_query("UPDATE parties SET ap_account_id=NULL WHERE party_name=%s RETURNING party_id",
                             [names["credit"]])
                response = client.post("/purchase/purchasing/", data={
                    "action": "submit", "purchase_type": "credit", "party_name": names["credit"],
                    "purchase_date": "2025-07-01", "items": [{
                        "item_name": item, "qty": 1, "unit_price": 80,
                        "serials": [{"serial": f"AP-{TAG}"}],
                    }],
                }, content_type="application/json")
                chk("credit purchase: an invalid payable link returns a safe message",
                    response.json() == {"success": False, "message": "This supplier has no valid Accounts Payable account. Contact your administrator."},
                    response.content[:250])
        finally:
            transaction.set_rollback(True)


def check_report_rows(client, company):
    """The balance brought forward, the cash figure and the View Items popup, as the screens ask for them."""
    def tenant_one(sql, params=()):
        set_search_path(company.schema_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchone()[0]
        finally:
            reset_search_path()

    if not tenant_one("SELECT to_regprocedure('ledger_opening_balance(text,date)')::text"):
        return   # an older image, which counts these the old way

    name, item = f"HTTP BROUGHT FORWARD {TAG}", f"HTTP VIEW ITEM {TAG}"
    with transaction.atomic():
        try:
            for party in (name, "Cash"):
                client.post("/parties/add-new-party/", data={"party_name": party, "party_type": "Customer", "contact_info": "",
                                                             "address": "", "opening_balance": "750", "balance_type": "Debit"})
            tomorrow = tenant_one("SELECT (max(entry_date) + 1)::text FROM journalentries JOIN journallines USING (journal_id)"
                                  " JOIN parties USING (party_id) WHERE party_name = upper(%s)", [name])
            for path in ("detailed-ledger", "detailed-ledger2"):
                rows = client.post(f"/accountsReports/{path}/", content_type="application/json",
                                   data={"party_name": name, "from_date": tomorrow, "to_date": tomorrow}).json()
                chk(f"{path}: a quiet period answers with the balance brought forward",
                    [(r["journal_id"], r["description"], Decimal(str(r["debit"])), Decimal(str(r["running_balance"]))) for r in rows]
                    == [(None, "Opening Balance", 750, 750)], rows)
            cash = tenant_one("SELECT balance FROM vw_trial_balance WHERE code IS NOT NULL AND name = 'Cash'")
            shown = client.get("/home/api/cash/").json()
            chk("dashboard cash is the Cash account, also with a party called Cash", Decimal(str(shown["cash_balance"])) == cash,
                (shown, cash))

            tenant_one("SELECT add_item_from_json(%s::jsonb)", [json.dumps({"item_name": item, "sale_price": 321, "category": "HTTP"})])

            def popup(who):
                rows = who.get("/home/api/items/").json()
                return next(r for r in (json.loads(rows) if isinstance(rows, str) else rows) if r["item_name"] == item.upper())

            chk("View Items: units, price and category", [popup(client).get(k) for k in ("units_in_stock", "sale_price", "category")]
                == [0, 321, "HTTP"], popup(client))
            member = get_user_model().objects.create_user(f"http_items_{TAG}")
            Membership.objects.create(user=member, company=company)
            other = Client(SERVER_NAME=client.defaults["SERVER_NAME"])
            for codes, sees in (((), False), (("view_stock_summary",), False), (("view_stock_reports_page", "view_stock_summary"), True),
                                (("view_dash_stock_overview",), True)):
                member.user_permissions.set(Permission.objects.filter(
                    content_type__app_label="auth", codename__in=(*codes, "view_item")))
                other.force_login(member)
                row = popup(other)
                chk(f"View Items: the units of stock for a member with {', '.join(codes) or 'no permission'}",
                    ("units_in_stock" in row) is sees and row["sale_price"] == 321, row)
        finally:
            transaction.set_rollback(True)


def build_names_own_currency():
    """Whether the RUNNING build has the fixes of 2026-12-21 (an older image wrote PKR for every company)."""
    from tenancy.context_processors import company_features
    return "company_currency" in inspect.getsource(company_features)


def check_company_currency(client, company):
    """Every total on a screen names the company's own currency, and so do the scripts and the PDFs."""
    totals = {"/sale/sales/": "totalAmount", "/purchase/purchasing/": "totalAmount",
              "/saleReturn/create-sale-return/": "totalReturnAmount",
              "/purchaseReturn/create-purchase-return/": "totalReturnAmount", "/opening-stock/": "totalAmount"}
    before = company.base_currency_id
    try:
        for code, other in (("PKR", "AED"), ("AED", "PKR")):
            Company.objects.filter(pk=company.pk).update(base_currency_id=code)
            for path, total in totals.items():
                response = client.get(path)
                html = response.content.decode("utf-8", "ignore")
                chk(f"currency: {path} of a company in {code}",
                    response.status_code == 200 and f'{code} <span id="{total}">' in html
                    and f'window.FINANCEE_CURRENCY = "{code}";' in html and f"{other} <span" not in html,
                    (response.status_code, re.findall(r'\w+ <span id="total\w*Amount"', html)))
    finally:
        Company.objects.filter(pk=company.pk).update(base_currency_id=before)


def check_update_party_message(client):
    """The Update Party page says what was saved, once, whatever signs are in the name."""
    name = f"""HTTP O'HARA "SONS" </SCRIPT> {TAG}"""
    data = {"party_name": name, "party_type": "Customer", "opening_balance": "0", "balance_type": "Debit",
            "contact_info": "", "address": ""}
    with transaction.atomic():
        try:
            schema = Membership.objects.get(user_id=client.session["_auth_user_id"]).company.schema_name
            client.post("/parties/add-new-party/", data=data)
            set_search_path(schema)
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT party_id FROM parties WHERE party_name = upper(%s)", [name])
                    party_id = cursor.fetchone()[0]
            finally:
                reset_search_path()

            def said(changes):
                html = client.post("/parties/update-party/", {**data, "party_id": party_id, **changes}).content.decode("utf-8")
                return re.findall(r'window\.showDjangoMessage\(\s*"([^"]*)",\s*"([^"]*)"\s*\);', html), html

            saved, html = said({"contact_info": "0300"})
            chk("update party: the page says that it was saved",
                [kind for kind, _ in saved] == ["success"] and "Updated" in saved[0][1]
                and "O\\u0027HARA \\u0022SONS\\u0022 \\u003C/SCRIPT\\u003E" in saved[0][1], (saved, html[-900:]))
            refused, html = said({"secondary_account_type": "no such type"})
            chk("update party: a refusal is said once, by the page every screen stands on",
                refused == [] and html.count("Alerts.error(") >= 1 and "showDjangoMessage(" not in html, refused)
        finally:
            transaction.set_rollback(True)


def check_expense_report(client, company):
    """Accounts Reports: Expenses. Its page, its figures, the dates it refuses, who may open it and its switch."""
    url = "/accountsReports/expenses/"
    try:
        resolve(url)
    except Resolver404:
        return   # an older image, without the report

    def post(who=client, **body):
        return who.post(url, data=json.dumps(body), content_type="application/json")

    def stored(start=None, end=None):
        set_search_path(company.schema_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT expense_balances_json(%s, %s)", [start, end])
                return cursor.fetchone()[0]
        finally:
            reset_search_path()

    with transaction.atomic():
        try:
            name = f"HTTP RENT <b>{TAG}</b>"
            client.post("/parties/add-new-party/", data={
                "party_name": name, "party_type": "Expense", "contact_info": "", "address": "",
                "opening_balance": "0", "balance_type": "Debit"})
            page = client.get(url).content.decode()
            chk("expense report: opens in Accounts Reports with its own button",
                'data-initial-report="expenses"' in page and 'id="btn-expenses"' in page
                and page.index('id="btn-payable"') < page.index('id="btn-expenses"') < page.index('id="btn-bank-accounts"'))
            now = post()
            chk("expense report: opens on the current balances", now.status_code == 200 and now.json() == stored()
                and any(row["name"].startswith("HTTP RENT") and set(row) == {"name", "balance"} for row in now.json()), now.content[:200])
            day = post(from_date="2026-01-05", to_date="2026-01-05")
            chk("expense report: a day in the past shows what was spent and the balance at its end",
                day.status_code == 200 and day.json() == stored("2026-01-05", "2026-01-05")
                and all(set(row) == {"name", "spent", "closing_balance"} for row in day.json()), day.content[:200])
            refused = {
                "one date only": post(from_date="2026-01-05"),
                "a date that does not exist": post(from_date="2026-02-30", to_date="2026-03-01"),
                "a date that is no text": post(from_date=5, to_date=6),
                "a body that is no list of dates": client.post(url, data="[1]", content_type="application/json"),
                "a body that is no JSON": client.post(url, data="{", content_type="application/json"),
                "a first day after the last": post(from_date="2026-03-02", to_date="2026-03-01"),
            }
            for what, response in refused.items():
                chk(f"expense report: {what} is refused in plain words",
                    response.status_code == 400 and response.json().get("error"), (response.status_code, response.content[:160]))

            def viewer(*rights):
                user = get_user_model().objects.create_user(username=f"expense_{len(rights)}_{rights[-1]}_{TAG}"[:150])
                user.user_permissions.set(Permission.objects.filter(content_type__app_label="auth", codename__in=rights))
                Membership.objects.create(user=user, company=company)
                browser = Client(SERVER_NAME=client.defaults["SERVER_NAME"])
                browser.force_login(user)
                return browser

            may = viewer("view_accounts_reports_page", "view_trial_balance")
            may_not = viewer("view_accounts_reports_page", "view_payable")
            chk("expense report: who may see the Trial Balance may see it",
                post(may).status_code == 200 and b'id="btn-expenses"' in may.get(url).content)
            chk("expense report: nobody else",
                post(may_not).status_code == 302 and may_not.get(url).status_code == 302
                and b'id="btn-expenses"' not in may_not.get("/accountsReports/accounts-payable/").content)
            Company.objects.filter(pk=company.pk).update(disabled_features=["accounts_reports.expenses"])
            chk("expense report: switched off for the company, its button and its figures are gone and the others stay",
                b'id="btn-expenses"' not in client.get("/accountsReports/trial-balance/").content
                and post().status_code == 403 and client.get(url).status_code == 302
                and client.post("/accountsReports/trial-balance/").status_code == 200)
        finally:
            transaction.set_rollback(True)


def check_dashboard_pages(client, company):
    """A company has the earlier Dashboard or the new one; the new one's two pages and stock worth."""
    from tenancy import features as registry
    if not hasattr(registry, "CLASSIC_LOOK"):
        return   # an older image, with the one-page Dashboard only
    before = list(Company.objects.get(pk=company.pk).disabled_features or [])
    try:
        Company.objects.filter(pk=company.pk).update(disabled_features=registry.with_look(before, False))
        html = client.get("/home/").content.decode("utf-8", "ignore")
        chk("dashboard: a company with the earlier look keeps the one-page Dashboard and the earlier side panel",
            "js/home_script" in html and "css/base_styling" in html and 'class="settings-link' in html
            and not any(marker in html for marker in ('id="fd-root"', "js/home_dashboard", "css/base_new_look",
                                                      "css/financee_icons", 'data-nav-group="more"', 'class="new-look')))
        Company.objects.filter(pk=company.pk).update(disabled_features=registry.with_look(before, True))
        _check_new_dashboard(client, company)
    finally:
        Company.objects.filter(pk=company.pk).update(disabled_features=before)


def _check_new_dashboard(client, company):
    """The new look: Overview and Insights, and the stock worth shown on the first of them."""
    def tenant_row(sql):
        set_search_path(company.schema_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql)
                return cursor.fetchone()
        finally:
            reset_search_path()

    html = client.get("/home/").content.decode("utf-8", "ignore")
    is_new = bool(all(marker in html for marker in ('id="fd-root"', "css/base_new_look", "css/financee_icons",
                                                     'data-nav-group="more"', 'class="new-look'))
                  and "js/home_script" not in html and "css/base_styling" not in html
                  and tenant_row("SELECT to_regprocedure('fn_dash_stock_worth()')::text")[0])
    chk("dashboard: a company with the new look has the new Dashboard and side panel", is_new)
    if not is_new:
        return

    chk("dashboard: Overview and Insights are two pages on one address",
        all(marker in html for marker in ('id="fd-overview"', 'id="fd-insights"', 'data-fd-tab="overview"',
                                          'data-fd-tab="insights"', 'js/home_dashboard')))
    chk("dashboard: Overview carries today, the month so far, the stock and the four balances",
        all(f'id="{marker}"' in html for marker in (
            "kpi-sales-today", "kpi-profit-today", "open-today-expenses", "fd-net-month", "kpi-total-units",
            "cash-kpi-card", "open-bank-accounts", "open-receivable", "open-payable")))
    # The lists that open from Overview are one frame, filled for the list that was asked.
    chk("dashboard: the lists of Overview open in the design's own pop-up",
        'id="fd-pop"' in html and all(f'data-fd-dlg="{kind}"' in html for kind in (
            "expenses", "stock", "bank", "collect", "pay", "alerts", "activity", "actions")), html.count("data-fd-dlg="))
    chk("dashboard: the pieces in stock, View stock and the items running out open the stock list",
        all(re.search(rf'id="{marker}"[^>]*data-fd-dlg="stock"', html) or re.search(rf'data-fd-dlg="stock"[^>]*id="{marker}"', html)
            for marker in ("fd-stock-open", "fd-stock-view", "fd-stock-low")))
    board = html[html.index('id="fd-root"'):html.index('id="fd-pop"')]
    chk("dashboard: the bars of sale and profit are drawn by the page, with Financee's own icons",
        "<canvas" not in board and "chart.js" not in html.lower() and "chart.umd" not in html.lower()
        and 'class="fi fi-' in board and "fa-solid" not in board and "fa-regular" not in board)
    chk("dashboard: the old windows are gone",
        not any(f'id="{marker}"' in html for marker in (
            "today-expenses-body", "alerts-modal-body", "items-body", "ledger-modal-overlay", "low-stock-table")))
    listed = client.get("/home/api/dash/stock/low/", {"threshold": 100000})
    rows = listed.json()["data"] if listed.status_code == 200 else []
    kpi = client.get("/home/api/dash/stock/kpi/")
    counted = kpi.json()["data"] if kpi.status_code == 200 else {}
    items, pieces = tenant_row("SELECT count(*), COALESCE(sum(units_in_stock), 0) FROM vw_dash_stock_overview")
    chk("dashboard: the stock list holds every item, and its pieces are the Stock card's",
        listed.status_code == 200 and len(rows) == items
        and sum(int(row["units_in_stock"]) for row in rows) == pieces == int(counted.get("total_units", -1)),
        (listed.status_code, len(rows), items, pieces, counted.get("total_units")))
    chk("dashboard: the stock list counts running out and finished as the Stock card does",
        sum(1 for row in rows if 0 < int(row["units_in_stock"]) < 5) == int(counted.get("low_stock_count", -1))
        and sum(1 for row in rows if int(row["units_in_stock"]) == 0) == int(counted.get("out_of_stock", -1)),
        counted)
    chk("dashboard: a day is never called a loss", "Loss" not in html and "Net profit this month" in html)
    chk("side panel: Settings stays in More, and the Dashboard has its own Settings button",
        'data-nav-group="more"' in html and html.count('href="/settings/"') >= 2)

    worth = client.get("/home/api/dash/stock/worth/")
    pieces, value = tenant_row("SELECT count(*), COALESCE(sum(purchase_price), 0) FROM stock_worth_report")
    data = worth.json()["data"] if worth.status_code == 200 else {}
    chk("dashboard: stock worth is the Stock Worth report's total",
        worth.status_code == 200 and data.get("pieces") == pieces and Decimal(str(data.get("purchase_value"))) == value,
        (worth.status_code, data, pieces, value))

    with transaction.atomic():
        try:
            member = get_user_model().objects.create_user(f"http_dash_{TAG}")
            Membership.objects.create(user=member, company=company)
            other = Client(SERVER_NAME=client.defaults["SERVER_NAME"])
            report = ("view_stock_reports_page", "view_stock_worth_report")
            for codes, sees in ((("view_dash_stock_overview",), False), (report, False),
                                (("view_dash_stock_overview", *report), True)):
                member.user_permissions.set(Permission.objects.filter(content_type__app_label="auth", codename__in=codes))
                other.force_login(member)
                chk(f"dashboard: stock worth for a member with {', '.join(codes)}",
                    (other.get("/home/api/dash/stock/worth/").status_code == 200) is sees)
            page = other.get("/home/").content.decode("utf-8", "ignore")
            chk("dashboard: a member sees only the boxes they may open",
                'id="kpi-total-units"' in page and 'id="fd-stock-worth"' in page
                and not any(f'id="{marker}"' in page for marker in ("open-today-expenses", "cash-kpi-card", "sales-chart"))
                and 'data-fd-dlg="stock"' in page
                and not any(f'data-fd-dlg="{kind}"' in page for kind in ("expenses", "bank", "collect", "pay", "alerts")))

            disabled = list(Company.objects.get(pk=company.pk).disabled_features or [])
            Company.objects.filter(pk=company.pk).update(disabled_features=[*disabled, "stock_reports.stock_worth"])
            off = client.get("/home/")
            chk("dashboard: stock worth follows the company's Stock Worth switch",
                client.get("/home/api/dash/stock/worth/").status_code == 403
                and 'id="fd-stock-worth"' not in off.content.decode("utf-8", "ignore"))
        finally:
            transaction.set_rollback(True)


THEME_SCRIPT = "localStorage.getItem('theme') !== 'light'"


# GET routes that must not raise a server error (5xx). Pages should also be 200;
# parameterised APIs may legitimately return 400, which is still not a crash.
PAGES = [
    "/home/", "/parties/parties-dash/", "/items/items-dash/",
    "/set-opening/", "/owner-equity/", "/month-close/", "/opening-stock/",
    "/sales-reports/",
]
if "daily_closing" in settings.INSTALLED_APPS:
    PAGES += ["/daily-closing/", "/daily-closing/api/day/", "/daily-closing/api/days/"]
JSON_APIS = [
    "/home/api/dash/sales/today/", "/home/api/dash/sales/chart/", "/home/api/dash/stock/kpi/",
    "/home/api/dash/stock/low/", "/home/api/dash/stock/fast/", "/home/api/dash/stock/stale/",
    "/home/api/dash/customers/top/", "/home/api/dash/vendors/top/", "/home/api/dash/receivables/aging/",
    "/home/api/dash/transactions/recent/", "/home/api/dash/expenses/kpi/",
    "/home/api/dash/expenses/categories/", "/home/api/dash/expenses/descriptions/",
    "/home/api/dash/alerts/", "/home/api/cash/", "/home/api/parties/", "/home/api/items/",
    "/home/api/party-balances/", "/home/api/receivable/", "/home/api/payable/",
    "/home/api/expense-party-balances/",
    "/parties/parties-list/", "/items/items-list/",
    "/parties/autocomplete-party?term=A", "/items/autocomplete-item/?term=A",
    "/set-opening/api/opening-cash/", "/owner-equity/api/transactions/",
    "/owner-equity/api/equity-accounts/", "/month-close/api/overview/",
    "/opening-stock/api/list/", "/opening-stock/api/obe-status/",
    "/payments/get-old-payments/", "/receipts/get-old-receipts/",
    "/contra/get-old-contras/",
]
# Report pages (accountsReports + sales-reports APIs) — assert no 5xx.
REPORTS = [
    "/accountsReports/trial-balance/", "/accountsReports/cash-ledger/",
    "/accountsReports/accounts-receivable/", "/accountsReports/accounts-payable/", "/accountsReports/expenses/",
    "/accountsReports/stock-report/", "/accountsReports/stock-worth-report/",
    "/accountsReports/stock-summary/", "/accountsReports/detailed-ledger/",
    "/accountsReports/detailed-ledger2/", "/accountsReports/item-history/",
    "/accountsReports/item-detail/", "/accountsReports/item-last-purchase/",
    "/accountsReports/item-last-sale/", "/accountsReports/serial-ledger/",
    "/accountsReports/monthly-position/", "/accountsReports/monthly-income/",
    "/sales-reports/api/summary/", "/sales-reports/api/product-profitability/",
    "/sales-reports/api/customer-profitability/", "/sales-reports/api/sales-by-product/",
    "/sales-reports/api/sales-by-customer/", "/sales-reports/api/sale-wise/",
    "/sales-reports/api/trend/", "/sales-reports/api/invoice-register/",
]


def main():
    User = get_user_model()
    user = User.objects.filter(is_superuser=True).first()
    if user is None:
        chk("a superuser exists", False, "no superuser to drive the client")
        return _report()

    # Ensure the superuser has a tenant membership; clean up if we create one.
    created_membership = False
    try:
        user.membership
    except Membership.DoesNotExist:
        # The checks below enter stock by serial: a company with automatic serials has its own suites.
        from _harness import uses_automatic_serials
        co = next((company for company in Company.objects.filter(is_active=True)
                   if not uses_automatic_serials(connection, company.schema_name)), None)
        if co is None:
            chk("an active company exists", False, "no active company")
            return _report()
        Membership.objects.create(user=user, company=co)
        created_membership = True

    # Every page below must be reachable, but the company may have been
    # created with the new-company default plan (some features off). Switch
    # everything on for the run and restore its own switches afterwards.
    company_pk = Membership.objects.get(user=user).company_id
    features_snapshot = list(Company.objects.get(pk=company_pk).disabled_features or [])
    Company.objects.filter(pk=company_pk).update(disabled_features=[])

    allowed = [h for h in (settings.ALLOWED_HOSTS or []) if h not in ("*", "")]
    server = allowed[0].lstrip(".") if allowed else "localhost"
    c = Client(SERVER_NAME=server)
    c.force_login(user)

    try:
        # auth
        r = c.get("/authentication/current/user/")
        chk("current_user returns 200", r.status_code == 200, r.status_code)
        # login page redirects an already-authenticated user away.
        r = c.get("/authentication/login/")
        chk("login page reachable (200 or redirect)", r.status_code in (200, 302), r.status_code)

        for path in PAGES:
            r = c.get(path)
            chk(f"page 200: {path}", r.status_code == 200, r.status_code)

        for path in JSON_APIS + REPORTS:
            r = c.get(path)
            chk(f"no server error: {path}", r.status_code < 500, f"status {r.status_code}")

        if build_has_dark_mode():
            from django.contrib.staticfiles.storage import staticfiles_storage

            html = c.get("/home/").content.decode("utf-8", "ignore")
            chk("dark mode: theme script applies the stored choice before paint", THEME_SCRIPT in html)
            chk("dark mode: sidebar toggle is rendered", "data-theme-toggle" in html and 'id="themeToggle"' in html)
            chk("dark mode: dark_mode.js is loaded", "js/dark_mode" in html)
            try:
                chk("dark mode: dark_mode.js is in the static manifest",
                    bool(staticfiles_storage.url("js/dark_mode.js")))
            except ValueError as exc:
                chk("dark mode: dark_mode.js is in the static manifest", False, exc)
            login_html = Client(SERVER_NAME=server).get("/authentication/login/").content.decode("utf-8", "ignore")
            chk("dark mode: login page applies the stored choice before paint", THEME_SCRIPT in login_html)

        # write flow: create a party via the real endpoint (form-encoded)
        pname = f"HTTP PARTY {TAG}"
        r = c.post("/parties/add-new-party/", data={
            "party_name": pname, "party_type": "Customer", "contact_info": "", "address": "",
            "opening_balance": "0", "balance_type": "Debit"})
        ok = r.status_code == 200 and (r.json().get("status") == "success")
        chk("create party via HTTP succeeds", ok, r.content[:160])
        check_secondary_account_types(c, Membership.objects.get(user=user).company.schema_name)
        check_report_rows(c, Membership.objects.get(user=user).company)
        check_expense_report(c, Membership.objects.get(user=user).company)
        check_dashboard_pages(c, Membership.objects.get(user=user).company)
        if build_names_own_currency():
            check_company_currency(c, Membership.objects.get(user=user).company)
            check_update_party_message(c)

        # logout
        r = c.get("/authentication/logout/")
        chk("logout responds", r.status_code in (200, 302), r.status_code)
    finally:
        Company.objects.filter(pk=company_pk).update(disabled_features=features_snapshot)
        if created_membership:
            Membership.objects.filter(user=user).delete()

    return _report()


def _report():
    print("\n" + "=" * 78)
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    for name, ok, detail in RESULTS:
        if not ok:
            print(f"  [FAIL] {name} - {detail}")
    print("=" * 78)
    print(f"{passed}/{len(RESULTS)} HTTP checks passed")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
