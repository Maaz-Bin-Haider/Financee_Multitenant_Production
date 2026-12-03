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
import json
import os
import sys
import time
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")

import django  # noqa: E402
django.setup()

from django.test import Client  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.conf import settings  # noqa: E402
from django.db import connection, transaction  # noqa: E402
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
    names = {key: f"{prefix} {key.upper()}" for key in ("bank", "customer", "vendor", "legacy", "credit", "expense")}
    cases = {
        "bank": ("Both", "125", "Debit", "bank"),
        "customer": ("Customer", "240", "Debit", "customer"),
        "vendor": ("Both", "60", "Debit", "vendor"),
        "legacy": ("Both", "90", "Debit", None),
        "credit": ("Both", "64", "Credit", "vendor"),
        "expense": ("Expense", "0", "Debit", None),
    }
    add_url = "/parties/add-new-party/"
    update_url = "/parties/update-party/"
    report_url = "/home/api/receivable/"
    xhr = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}

    def decoded(value):
        return json.loads(value) if isinstance(value, str) else value

    def report():
        return {row["name"]: row for row in decoded(client.get(report_url).json())}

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

            rows = report()
            expected = {"bank": "bank", "customer": "customer", "vendor": "vendor", "legacy": None}
            chk("secondary type: reporting labels and unclassified", all(
                rows.get(names[key], {}).get("secondary_account_type", "missing") == category
                for key, category in expected.items()
            ), rows)
            directory = {
                party["party_name"]: party for party in client.get("/parties/parties-list/").json()["parties"]
            }
            chk("secondary type: All Parties returns both the primary type and reporting category",
                all(directory.get(names[key], {}).get("party_type") == primary
                    and directory.get(names[key], {}).get("secondary_account_type", "missing") == category
                    for key, (primary, _amount, _direction, category) in cases.items()))
            chk("secondary type: credit and expense parties stay outside receivables",
                all(names[key] not in rows for key in ("credit", "expense")))
            original = decoded(tenant_query("SELECT get_accounts_receivable_json_excluding()")[0][0])
            chk("secondary type: dashboard rows reconcile to the legacy receivables report",
                {name: Decimal(str(row["balance"])) for name, row in rows.items()} ==
                {row["name"]: Decimal(str(row["balance"])) for row in original})
            dashboard = client.get("/home/").content
            chk("secondary type: dashboard renders distinct accounts, bank and payable cards",
                all(marker in dashboard for marker in (b'id="open-receivable"', b'id="open-bank-receivable"',
                                                        b'id="open-payable"'))
                and b'data-receivable-type=' not in dashboard)

            name = names["customer"]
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
                "party_id": party_id, "party_name": name, "party_type": "Customer",
                "opening_balance": "240", "balance_type": "Debit", "contact_info": "", "address": "",
            }
            response = client.post(update_url, data={**edit, "secondary_account_type": "bank"}, **xhr)
            chk("secondary type: edit reclassifies an existing party",
                response.json().get("status") == "success" and report()[name]["secondary_account_type"] == "bank")
            after = (tenant_query(party_fields, [party_id]), tenant_query(journal_fields, [party_id]))
            chk("secondary type: relabeling keeps primary type, posting accounts and journals", before == after)

            response = client.post(update_url, data={**edit, "secondary_account_type": "invalid"}, **xhr)
            chk("secondary type: rejects an invalid label without replacing the saved one",
                response.json().get("status") == "error" and report()[name]["secondary_account_type"] == "bank")
            response = client.post(update_url, data={**edit, "secondary_account_type": ""}, **xhr)
            current = report()[name]
            chk("secondary type: clearing a label keeps the party and its balance in the original total",
                response.json().get("status") == "success" and current["secondary_account_type"] is None
                and current["balance"] == rows[name]["balance"])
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
    "/accountsReports/accounts-receivable/", "/accountsReports/accounts-payable/",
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
        co = Company.objects.filter(is_active=True).first()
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
