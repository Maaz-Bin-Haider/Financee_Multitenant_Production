#!/usr/bin/env python3
"""Landed cost continuity: seed a synthetic fixture, capture a fingerprint, compare two.

    python tests/landed_cost_baseline.py seed
    python tests/landed_cost_baseline.py capture --out /tmp/before.json
    python tests/landed_cost_baseline.py compare before.json after.json

`seed` and `capture` run only inside a disposable regression review stack (or a
staging database marked LANDED_COST_DISPOSABLE=1). `compare` reads two files and
needs no database.

A capture holds, for every company schema: a row fingerprint of every table, the
definition of every function, view, trigger, index, constraint and column, the
rows of every view, the serial ledgers, and the responses of the report, purchase,
payment and contra endpoints. `compare` fails when anything that existed before
differs afterwards, or when a new object is not part of the landed cost feature.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

NEW_OBJECT = re.compile(r"landed_cost")
RANGE = {"from_date": "2000-01-01", "to_date": "2099-12-31"}
# Outputs that legitimately move with the calendar; compared only between same-day captures.
# Every rendered page is treated the same way.
DATED_HTTP = ("/home/", "/accountsReports/stock-report/", "/accountsReports/monthly-")
# The capture's own sign-ins and page views are recorded as Team Activity.
SELF_WRITTEN = {"activity_events"}
# A later feature reuses this tool: it names its own new objects, adds samples (name -> SQL returning one
# column) and adds requests (functions taking the capture's `call` and the samples).
EXTRA_SAMPLES = {}
EXTRA_HTTP = []
# Every container start re-stamps the schema version row; the version itself is what must not move.
RESTAMPED = {"tenant_schema_version": "(SELECT id, version FROM {table})"}
PUBLIC_TABLES = ("tenancy_company", "tenancy_membership", "django_migrations",
                 "auth_permission", "django_content_type", "tenancy_currency")
STATIC_HASH = re.compile(r"\.[0-9a-f]{12}\.(js|css|png|svg|jpg|ico|woff2?)")
TOKENS = (re.compile(r'(csrfmiddlewaretoken["\'] value=["\'])[^"\']+'),
          re.compile(r'(csrf[-_]?token["\']?\s*[:=]\s*["\'])[A-Za-z0-9]{20,}', re.I),
          re.compile(r'(nonce=["\'])[^"\']+'),
          re.compile(r'("(?:scope|token)":\s*")[^"]+'))


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else str(value).encode()).hexdigest()[:24]


# ───────────────────────── compare (no database) ─────────────────────────

def compare(before, after, volatile=(), allow_rows=False):
    problems, notes = [], []
    same_day = before["meta"]["date"] == after["meta"]["date"]

    def section(label, old, new, dated=lambda key, value: False, is_table=False):
        for key, value in old.items():
            if key in volatile:
                continue
            if key not in new:
                problems.append(f"{label}: {key} disappeared")
            elif new[key] != value:
                if dated(key, value) and not same_day:
                    notes.append(f"{label}: {key} is date-dependent; captures are from different days")
                else:
                    problems.append(f"{label}: {key} changed")
        for key in new.keys() - old.keys():
            if not NEW_OBJECT.search(key):
                problems.append(f"{label}: unexpected new {key}")
            elif is_table and new[key][0] and not allow_rows:
                problems.append(f"{label}: new table {key} is not empty ({new[key][0]} rows)")

    section("public", before["public"], after["public"])
    for schema, old in before["companies"].items():
        new = after["companies"].get(schema)
        if new is None:
            problems.append(f"{schema}: company schema disappeared")
            continue
        section(f"{schema} table", old["tables"], new["tables"], is_table=True)
        for kind, objects in old["definitions"].items():
            section(f"{schema} {kind}", objects, new["definitions"].get(kind, {}))
        section(f"{schema} view rows", old["views"], new["views"], dated=lambda k, v: v[1])
        section(f"{schema} sql", old["sql"], new["sql"])
        section(f"{schema} http", old["http"], new["http"],
                dated=lambda key, value: value[2] == "html" or key.split(" ", 1)[1].startswith(DATED_HTTP))
    for schema in after["companies"].keys() - before["companies"].keys():
        notes.append(f"{schema}: company exists only in the second capture")
    return problems, notes


def run_compare(args):
    before, after = (json.loads(Path(p).read_text()) for p in (args.before, args.after))
    problems, notes = compare(before, after, SELF_WRITTEN | set(filter(None, args.volatile.split(","))),
                              args.allow_rows)
    for note in sorted(set(notes)):
        print("note:", note)
    for problem in problems:
        print("DIFF:", problem)
    print(f"{len(problems)} difference(s) across {len(before['companies'])} company schema(s).")
    return 1 if problems else 0


# ───────────────────────── database side ─────────────────────────

def require_disposable():
    review = re.fullmatch(r"financee_review_regression(_[a-z0-9]{1,16})?",
                          os.environ.get("FINANCEE_REVIEW_PROJECT", ""))
    isolated = (os.environ.get("DB_NAME"), os.environ.get("DB_USER"), os.environ.get("DB_HOST")) == (
        "financee_review", "review", "db")
    if not (review and isolated) and os.environ.get("LANDED_COST_DISPOSABLE") != "1":
        raise SystemExit("Not a disposable regression database; refusing to run.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()


def rows(sql, params=()):
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def quoted(name):
    from django.db import connection
    return connection.ops.quote_name(name)


def row_fingerprint(relation):
    try:
        return list(rows(f"SELECT count(*), md5(COALESCE(string_agg(h, '' ORDER BY h), '')) "
                         f"FROM (SELECT md5(t::text) AS h FROM {relation} t) s")[0])
    except Exception as exc:  # a view that cannot be read is itself a comparable fact
        from django.db import connection
        connection.rollback()
        return ["error", digest(type(exc).__name__ + str(exc).splitlines()[0])]


DEFINITIONS = {
    "function": """SELECT p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')',
                          md5(pg_get_functiondef(p.oid))
                   FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = %s AND p.prokind IN ('f', 'p')""",
    "view": """SELECT c.relname, md5(pg_get_viewdef(c.oid, true))
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = %s AND c.relkind IN ('v', 'm')""",
    "trigger": """SELECT c.relname || '.' || t.tgname, md5(pg_get_triggerdef(t.oid))
                  FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
                  JOIN pg_namespace n ON n.oid = c.relnamespace
                  WHERE n.nspname = %s AND NOT t.tgisinternal""",
    "index": "SELECT indexname, md5(indexdef) FROM pg_indexes WHERE schemaname = %s",
    "constraint": """SELECT c.relname || '.' || k.conname, md5(pg_get_constraintdef(k.oid))
                     FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid
                     JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = %s""",
    "column": """SELECT table_name || '.' || column_name,
                        md5(concat_ws('|', data_type, is_nullable, column_default,
                                      character_maximum_length, numeric_precision, numeric_scale))
                 FROM information_schema.columns WHERE table_schema = %s""",
}
SERIAL_SQL = {
    "get_serial_ledger": "get_serial_ledger(pu.serial_number::text)",
    "get_serial_ledger_purchase": "get_serial_ledger_purchase(pu.serial_number::text)",
    "get_serial_ledger_sales": "get_serial_ledger_sales(pu.serial_number::text)",
    "get_serial_number_details": "get_serial_number_details(pu.serial_number::text)",
}
OTHER_SQL = {
    "stock_summary": "SELECT md5(COALESCE(string_agg(md5(r::text), '' ORDER BY r::text), '')) FROM stock_summary() r",
    "sale_wise_profit_json": "SELECT md5(sale_wise_profit_json('2000-01-01', '2099-12-31')::text)",
    "journal_totals": "SELECT COALESCE(sum(debit), 0)::text || '/' || COALESCE(sum(credit), 0)::text FROM journallines",
}


def capture_schema(schema):
    from tenancy.utils import reset_search_path, set_search_path
    prefix = quoted(schema) + "."
    set_search_path(schema)
    try:
        tables = {name: row_fingerprint(RESTAMPED.get(name, "{table}").format(table=prefix + quoted(name)))
                  for (name,) in rows(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = %s AND c.relkind = 'r' ORDER BY 1", [schema])}
        definitions = {kind: dict(rows(sql, [schema])) for kind, sql in DEFINITIONS.items()}
        views = {}
        for name, body in rows(
                "SELECT c.relname, pg_get_viewdef(c.oid, true) FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = %s AND c.relkind = 'v' ORDER BY 1", [schema]):
            dated = name.startswith("vw_dash") or bool(re.search(r"current_date|now\(\)|current_timestamp", body, re.I))
            views[name] = [row_fingerprint(prefix + quoted(name)), dated]
        sql = {}
        for name, call in SERIAL_SQL.items():
            sql[name] = row_fingerprint(f"(SELECT pu.serial_number AS s, r.* FROM purchaseunits pu "
                                        f"CROSS JOIN LATERAL {call} r)")
        for name, statement in OTHER_SQL.items():
            try:
                sql[name] = rows(statement)[0][0]
            except Exception as exc:
                from django.db import connection
                connection.rollback()
                set_search_path(schema)
                sql[name] = "error " + digest(str(exc).splitlines()[0])
        samples = {
            "parties": [r[0] for r in rows("SELECT party_name FROM parties ORDER BY party_id LIMIT 30")],
            "items": [r[0] for r in rows("SELECT item_name FROM items ORDER BY item_id LIMIT 15")],
            "serials": [r[0] for r in rows(
                "SELECT serial_number FROM (SELECT serial_number, row_number() OVER (ORDER BY unit_id) n, "
                "count(*) OVER () c FROM purchaseunits) s WHERE c <= 60 OR n %% GREATEST(c / 60, 1) = 0 "
                "ORDER BY n LIMIT 60")],
            "purchases": [r[0] for r in rows(
                "SELECT purchase_invoice_id FROM purchaseinvoices ORDER BY 1 DESC LIMIT 40")],
            "payments": [r[0] for r in rows("SELECT payment_id FROM payments ORDER BY 1 DESC LIMIT 40")],
            "contras": [r[0] for r in rows("SELECT contra_id FROM contra_entries ORDER BY 1 DESC LIMIT 40")],
            **{name: [r[0] for r in rows(statement)] for name, statement in EXTRA_SAMPLES.items()},
        }
    finally:
        reset_search_path()
    return {"tables": tables, "definitions": definitions, "views": views, "sql": sql}, samples


def normalized(response):
    body, kind = response.content, "data"
    if "html" in response.headers.get("Content-Type", ""):
        # Pages carry per-request tokens, hashed static names and day counters.
        text, kind = STATIC_HASH.sub(r".HASH.\1", body.decode("utf-8", "replace")), "html"
        for pattern in TOKENS:
            text = pattern.sub(r"\1X", text)
        body = text.encode()
    return [response.status_code, digest(body), kind]


def capture_http(company, samples):
    from django.core.cache import cache
    from django.test import Client
    from tenancy.models import Membership
    members = [m.user for m in Membership.objects.filter(company=company).select_related("user")]
    if not members:
        return {}
    # The member with the widest permissions sees the most of every screen.
    user = max(members, key=lambda member: (member.user_permissions.count(), -member.pk))
    client = Client(HTTP_HOST="localhost")
    client.force_login(user)
    out = {}

    def call(method, path, payload=None):
        cache.clear()  # rate limits are cache-backed; a capture must never read a 429
        if method == "GET":
            response = client.get(path, payload or {})
        else:
            response = client.post(path, json.dumps(payload or {}), content_type="application/json")
        key = f"{method} {path}"
        if payload:
            key += " " + json.dumps(payload, sort_keys=True)
        out[key] = normalized(response)

    reports = "/accountsReports/"
    for page in ("/home/", "/purchase/purchasing/", "/payments/payment/", "/contra/contra/", "/sales-reports/",
                 "/sale/sales/", "/purchaseReturn/create-purchase-return/", "/saleReturn/create-sale-return/"):
        call("GET", page)
    for name in ("detailed-ledger", "detailed-ledger2", "trial-balance", "cash-ledger", "accounts-receivable",
                 "accounts-payable", "bank-accounts", "stock-report", "stock-worth-report", "stock-summary",
                 "item-history", "item-detail", "item-last-purchase", "item-last-sale", "serial-ledger",
                 "serial-ledger-sold-flag", "serial-ledger-purchase-only", "serial-ledger-sale-only",
                 "monthly-position", "monthly-income"):
        call("GET", f"{reports}{name}/")
    for name in ("trial-balance", "stock-report", "stock-worth-report", "stock-summary",
                 "item-last-purchase", "item-last-sale"):
        call("POST", f"{reports}{name}/")
    call("POST", f"{reports}cash-ledger/", RANGE)
    for name in ("monthly-position", "monthly-income"):
        call("POST", f"{reports}{name}/", {"as_of_date": "2099-12-31", **RANGE})
    for party in samples["parties"]:
        for name in ("detailed-ledger", "detailed-ledger2"):
            call("POST", f"{reports}{name}/", {"party_name": party, **RANGE})
    for item in samples["items"]:
        call("POST", f"{reports}item-history/", {"item_name": item, **RANGE})
        call("POST", f"{reports}item-detail/", {"item_name": item})
    for serial in samples["serials"]:
        for name in ("serial-ledger", "serial-ledger-sold-flag", "serial-ledger-purchase-only",
                     "serial-ledger-sale-only"):
            call("POST", f"{reports}{name}/", {"serial": serial})
    span = {"from": RANGE["from_date"], "to": RANGE["to_date"]}
    for name in ("summary", "product-profitability", "customer-profitability", "sales-by-product",
                 "sales-by-customer", "sale-wise", "trend", "invoice-register"):
        call("GET", f"/sales-reports/api/{name}/", span)
    for name in ("dash/sales/today", "dash/sales/chart", "dash/stock/kpi", "dash/stock/low", "dash/stock/fast",
                 "dash/stock/stale", "dash/customers/top", "dash/vendors/top", "dash/receivables/aging",
                 "dash/transactions/recent", "dash/expenses/kpi", "dash/expenses/categories",
                 "dash/expenses/descriptions", "dash/alerts", "dash/drafts", "cash", "parties", "items",
                 "party-balances", "receivable", "payable", "bank-accounts", "expense-party-balances"):
        call("GET", f"/home/api/{name}/")
    call("GET", "/purchase/get-purchase-summary/", span)
    for purchase in samples["purchases"]:
        call("GET", "/purchase/get-purchase/", {"action": "current", "current_id": purchase})
    for payment in samples["payments"]:
        call("GET", "/payments/payment/get/", {"action": "current", "current_id": payment})
    for contra in samples["contras"]:
        call("GET", "/contra/contra/get/", {"action": "current", "current_id": contra})
    for path in ("/payments/get-old-payments/", "/contra/get-old-contras/"):
        call("GET", path)
    for extra in EXTRA_HTTP:
        extra(call, samples)
    return out


def run_capture(args):
    from tenancy.models import Company
    public = {name: row_fingerprint("public." + quoted(name)) for name in PUBLIC_TABLES}
    companies, pending = {}, []
    for company in Company.objects.order_by("id"):
        if not rows("SELECT to_regclass(%s)", [f"{company.schema_name}.parties"])[0][0]:
            continue
        companies[company.schema_name], samples = capture_schema(company.schema_name)
        pending.append((company, samples))
    # Requests come last: a page view must never colour the table fingerprints above.
    for company, samples in pending:
        companies[company.schema_name]["http"] = {} if args.skip_http else capture_http(company, samples)
    result = {"meta": {"date": str(date.today()), "label": args.label}, "public": public, "companies": companies}
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True))
    for schema, data in companies.items():
        print(f"{schema}: {len(data['tables'])} tables, {sum(len(v) for v in data['definitions'].values())} "
              f"definitions, {len(data['views'])} views, {len(data['http'])} responses")
    return 0


# ───────────────────────── synthetic fixture ─────────────────────────

def seed_company(company, actor):
    """Expense, bank, vendor, return and resale cases the landed cost work must leave untouched."""
    from tenancy.utils import reset_search_path, set_search_path

    def scalar(sql, *params):
        return rows(sql, params)[0][0]

    def party(name, kind):
        scalar("SELECT add_party_from_json(%s::jsonb)", json.dumps({
            "party_name": name, "party_type": kind, "opening_balance": 0,
            "balance_type": "Debit", "created_by_id": str(actor.pk)}))
        return scalar("SELECT party_id FROM parties WHERE party_name = %s", name)

    def lines(*groups):
        return json.dumps([{"item_name": "LC BASE PHONE", "qty": len(serials), "unit_price": price,
                            "serials": [{"serial": s, "comment": ""} for s in serials]}
                           for price, serials in groups])

    set_search_path(company.schema_name)
    try:
        if scalar("SELECT count(*) FROM parties WHERE party_name = 'LC BASE SHIPPING'"):
            return False
        tag = f"LCB{company.pk}"
        for name in ("LC BASE SHIPPING", "LC BASE REPAIR"):
            party(name, "Expense")
        bank = party("LC BASE BANK", "Both")
        rows_inserted = scalar(
            "WITH done AS (INSERT INTO party_reporting_classifications (party_id, secondary_account_type) "
            "VALUES (%s, 'bank') RETURNING 1) SELECT count(*) FROM done", bank)
        assert rows_inserted == 1
        vendor_only, vendor_both = party("LC BASE VENDOR ONLY", "Vendor"), party("LC BASE VENDOR BOTH", "Both")
        customer = party("LC BASE CUSTOMER", "Customer")
        scalar("SELECT add_item_from_json(%s::jsonb)", json.dumps({
            "item_name": "LC BASE PHONE", "sale_price": 1500, "brand": "LCB", "category": "PHONES",
            "created_by_id": str(actor.pk)}))
        a = [f"{tag}-A-{n:03d}" for n in range(1, 6)]
        b = [f"{tag}-B-{n:03d}" for n in range(1, 6)]
        c = [f"{tag}-C-{n:03d}" for n in range(1, 3)]
        scalar("SELECT create_purchase(%s, %s, %s::jsonb, %s)", vendor_only, "2026-10-05", lines((1000, a)), actor.pk)
        scalar("SELECT create_purchase(%s, %s, %s::jsonb, %s)", vendor_both, "2026-10-06",
               lines((2000, b[:3]), (500, b[3:])), actor.pk)
        cash_vendor = scalar("SELECT get_cash_party_id('purchase')")
        scalar("SELECT create_purchase(%s, %s, %s::jsonb, %s)", cash_vendor, "2026-10-07", lines((800, c)), actor.pk)
        scalar("SELECT create_opening_stock(%s::jsonb)", json.dumps({
            "as_of_date": "2026-09-30", "created_by_id": str(actor.pk),
            "items": [{"item_name": "LC BASE PHONE", "qty": 2, "unit_price": 900,
                       "serials": [{"serial": f"{tag}-O-{n:03d}", "comment": ""} for n in (1, 2)]}]}))
        for name, amount in (("LC BASE SHIPPING", 500), ("LC BASE REPAIR", 300)):
            scalar("SELECT make_payment(%s::jsonb)", json.dumps({
                "party_name": name, "amount": amount, "method": "Cash", "payment_date": "2026-10-08",
                "description": f"Baseline {name.split()[-1].lower()} paid in cash", "created_by_id": str(actor.pk)}))
        scalar("SELECT make_contra(%s::jsonb)", json.dumps({
            "from_party_name": "LC BASE BANK", "to_party_name": "LC BASE SHIPPING", "amount": 250,
            "contra_date": "2026-10-09", "description": "Baseline shipping paid by bank",
            "created_by_id": str(actor.pk)}))

        def sale(serials, price, day):
            return scalar("SELECT create_sale(%s, %s, %s::jsonb, %s)", customer, day, json.dumps([{
                "item_name": "LC BASE PHONE", "qty": len(serials), "unit_price": price, "serials": serials}]), actor.pk)

        sale(a[:2], 1500, "2026-10-10")
        scalar("SELECT create_sale_return(%s, %s::jsonb, %s)", "LC BASE CUSTOMER", json.dumps([a[0]]), actor.pk)
        sale([a[0]], 1450, "2026-10-12")
        scalar("SELECT create_purchase_return(%s, %s::jsonb, %s)", "LC BASE VENDOR ONLY", json.dumps([a[4]]), actor.pk)
        if scalar("SELECT to_regprocedure('close_period_from_json(jsonb)') IS NOT NULL"):
            scalar("SELECT close_period_from_json(%s::jsonb)", json.dumps({
                "year": 2026, "month": 10, "created_by_id": str(actor.pk)}))
        assert scalar("SELECT COALESCE(sum(debit), 0) - COALESCE(sum(credit), 0) FROM journallines") == 0
        # Commit-time checks read company tables by name; settle them inside the schema.
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute("SET CONSTRAINTS ALL DEFERRED")
        return True
    finally:
        reset_search_path()


def run_seed(args):
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import transaction
    from tenancy.models import Company, Membership
    seeded = 0
    for company in Company.objects.filter(is_active=True, is_suspended=False).order_by("id"):
        membership = Membership.objects.filter(company=company).order_by("user_id").first()
        if membership is None or company.name == "LC Baseline Fresh":
            continue
        with transaction.atomic():
            seeded += bool(seed_company(company, membership.user))
    if not Company.objects.filter(name="LC Baseline Fresh").exists():
        owner, _ = get_user_model().objects.get_or_create(username="lc_fresh_owner")
        owner.set_unusable_password()
        owner.save()
        call_command("provision_tenant", "LC Baseline Fresh", owner="lc_fresh_owner")
    print(f"Seeded {seeded} company schema(s); fresh company present.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed")
    capture = commands.add_parser("capture")
    capture.add_argument("--out", required=True)
    capture.add_argument("--label", default="")
    capture.add_argument("--skip-http", action="store_true")
    diff = commands.add_parser("compare")
    diff.add_argument("before")
    diff.add_argument("after")
    diff.add_argument("--volatile", default="", help="Comma-separated table names allowed to differ.")
    diff.add_argument("--allow-rows", action="store_true", help="New landed cost tables may hold rows.")
    args = parser.parse_args(argv)
    if args.command == "compare":
        return run_compare(args)
    require_disposable()
    return run_seed(args) if args.command == "seed" else run_capture(args)


if __name__ == "__main__":
    sys.exit(main())
