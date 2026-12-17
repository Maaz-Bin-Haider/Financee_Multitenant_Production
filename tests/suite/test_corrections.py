#!/usr/bin/env python3
"""Three corrections of December 2026: editing a purchase bill in a company without item number 1,
emptying the note of a saved receipt, payment or contra entry, and the dashboard's expense and
revenue figures.
"""

from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

GROUP = "corrections"
D = Decimal


def run(t):
    if not t.one("SELECT prosrc LIKE '%%CASE WHEN p_data ? %%' FROM pg_proc WHERE oid = 'update_payment(bigint,jsonb)'::regprocedure"):
        print(f"  [{GROUP}] not run on this build, which predates these corrections")
        return
    bill_edit_without_item_one(t)
    emptied_notes(t)
    dashboard_figures(t)


def bill_edit_without_item_one(t):
    """A bill is rewritten through a temporary line, which used to point at item number 1. A company
    whose very first save failed never gets that number, and could edit no bill."""
    from django.db import connection, transaction
    from tenancy.models import Company

    def line(*serials, price=100, item="FIRST ITEM"):
        return {"item_name": item, "qty": len(serials), "unit_price": price,
                "serials": [{"serial": serial, "comment": ""} for serial in serials]}

    with transaction.atomic():
        company = Company.objects.create(name=f"No item one {uuid4().hex[:10]}")
        with connection.cursor() as cursor:
            cursor.execute(f"SET LOCAL search_path TO {connection.ops.quote_name(company.schema_name)}, public")

            def one(sql, params=()):
                cursor.execute(sql, params)
                return cursor.fetchone()[0]

            one("SELECT add_party_from_json(%s::jsonb)", [json.dumps(
                {"party_name": "VENDOR", "party_type": "Vendor", "opening_balance": 0, "balance_type": "Debit"})])
            vendor = one("SELECT party_id FROM parties WHERE party_name = 'VENDOR'")
            cursor.execute("SELECT nextval(pg_get_serial_sequence('items', 'item_id'))")  # number 1 is used up
            create = "SELECT create_purchase(%s, DATE '2025-07-01', %s::jsonb, NULL::integer)"
            bill = one(create, [vendor, json.dumps([line("N1", "N2")])])
            other = one(create, [vendor, json.dumps([line("N9", item="OTHER ITEM")])])
            t.check(GROUP, "the company has no item number 1", one("SELECT min(item_id) FROM items") > 1)
            try:
                with transaction.atomic():
                    one("SELECT update_purchase_invoice(%s, %s::jsonb, 'VENDOR', DATE '2025-07-01', NULL::integer)",
                        [bill, json.dumps([line("N2", "N3", price=110), line("N4", price=50, item="NEW ITEM")])])
                refusal = None
            except Exception as exc:
                refusal = str(exc)
            t.check(GROUP, "its bill can be edited: a piece kept, one removed, two added", refusal is None, refusal)
            cursor.execute("SELECT i.item_name::text, pi.quantity, pi.unit_price, "
                           "(SELECT array_agg(u.serial_number::text ORDER BY u.serial_number) FROM purchaseunits u "
                           " WHERE u.purchase_item_id = pi.purchase_item_id) "
                           "FROM purchaseitems pi JOIN items i USING (item_id) WHERE pi.purchase_invoice_id = %s "
                           "ORDER BY pi.purchase_item_id", [bill])
            lines = cursor.fetchall()
            t.check(GROUP, "the edited bill holds just its own lines, with no temporary one left",
                    lines == [("FIRST ITEM", 2, D("110.00"), ["N2", "N3"]), ("NEW ITEM", 1, D("50.00"), ["N4"])], lines)
            t.check(GROUP, "its total and journal follow", one(
                "SELECT p.total_amount = 270 AND (SELECT sum(debit) FROM journallines l WHERE l.journal_id = p.journal_id) "
                "= 270 FROM purchaseinvoices p WHERE purchase_invoice_id = %s", [bill]))
            t.check(GROUP, "another bill is untouched", one(
                "SELECT count(*) FROM purchaseitems WHERE purchase_invoice_id = %s", [other]) == 1)
        transaction.set_rollback(True)


def emptied_notes(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features = []
    company.is_suspended = False
    company.save(update_fields=["disabled_features", "is_suspended"])
    user = get_user_model().objects.create(username=f"notes_{uuid4().hex[:16]}")
    user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=[
        f"{action}_{noun}" for action in ("view", "update") for noun in ("receipt", "payment", "contra_entry")]))
    Membership.objects.create(user=user, company=company)
    session = Client(SERVER_NAME=next((value.lstrip(".") for value in settings.ALLOWED_HOSTS
                                       if value not in ("*", "")), "localhost"))
    session.force_login(user)
    other = t.add_party("Both")
    try:
        for kind, page, table, key, day in (
                ("receipt", "/receipts/receipt/", "receipts", "receipt_id", "receipt_date"),
                ("payment", "/payments/payment/", "payments", "payment_id", "payment_date"),
                ("contra", "/contra/contra/", "contra_entries", "contra_id", "contra_date")):
            party = t.add_party("Both")
            names = ({"from_party_name": party, "to_party_name": other} if kind == "contra" else {"party_name": party})
            make = lambda note: t.call_json(f"SELECT make_{kind}(%s::jsonb)", [json.dumps(
                {**names, "amount": 70, "method": "Cash", day: "2025-07-03", "description": note})])[key]
            entry, plain = make("written by mistake"), make("")

            def row(number):
                return t.q(f"SELECT e.amount, e.description, e.{day}::text, j.description, "
                           f"(SELECT sum(debit) FROM journallines l WHERE l.journal_id = j.journal_id) "
                           f"FROM {table} e JOIN journalentries j USING (journal_id) WHERE e.{key} = %s", [number])[0]

            t.exec(f"SELECT update_{kind}(%s, %s::jsonb)", [entry, json.dumps({"amount": 80})])
            t.check(GROUP, f"{kind}: a correction that says nothing about the note keeps it",
                    row(entry)[:2] == (80, "written by mistake"), row(entry))
            form = {"action": "submit", "current_id": entry, "amount": "80", day: "2025-07-03", "description": ""}
            form.update({"from_search_name": party, "to_search_name": other} if kind == "contra"
                        else {"search_name": party})
            response = session.post(page, form)
            t.check(GROUP, f"{kind}: emptying the note on the screen clears it, in the ledger too",
                    response.status_code == 302 and row(entry) == (80, *row(plain)[1:4], 80),
                    f"{response.status_code} {row(entry)} {row(plain)}")
            session.post(page, {**form, "description": "a new note"})
            t.check(GROUP, f"{kind}: and a new note is saved", row(entry)[1] == row(entry)[3] == "a new note", row(entry))
        t.assert_tb(GROUP, "after the emptied notes")
    finally:
        company.disabled_features, company.is_suspended = disabled_features, suspended
        company.save(update_fields=["disabled_features", "is_suspended"])
        user.is_active = False
        user.save(update_fields=["is_active"])


def dashboard_figures(t):
    today = date.today()
    vendor, customer, expense = t.add_party("Vendor"), t.add_party("Customer"), t.add_party("Expense")
    one, two = t.add_item(), t.add_item()
    pieces = t.serials("DF", 7)
    t.purchase(vendor, pieces[:5], unit_price=100, item_name=one, date=(today - timedelta(days=3)).isoformat())
    t.purchase(vendor, pieces[5:], unit_price=40, item_name=two, date=(today - timedelta(days=3)).isoformat())

    def expenses():
        return {key: D(str(value)) for key, value in t.call_json("SELECT fn_dash_expense_kpi()").items()}

    def chart(sql="SELECT fn_dash_sales_last7days()", params=None):
        return {row["date"]: (D(str(row["revenue"])), D(str(row["profit"]))) for row in t.call_json(sql, params)}

    spent, sold = expenses(), chart()[today.isoformat()]
    t.sale_multi(customer, [(one, pieces[:4], 150), (two, pieces[5:], 60)], date=today.isoformat())
    t.check(GROUP, "selling goods adds nothing to the expense figures", expenses() == spent, f"{spent} {expenses()}")
    after = chart()[today.isoformat()]
    t.check(GROUP, "an invoice of six pieces adds its total once to the revenue chart, and its profit",
            (after[0] - sold[0], after[1] - sold[1]) == (D(720), D(240)), f"{sold} {after}")
    t.payment(expense, 75, date=today.isoformat(), desc="DASHBOARD EXPENSE")
    t.check(GROUP, "an expense that is paid is counted", all(
        expenses()[key] - spent[key] == D(75) for key in ("today", "this_month", "this_year")), f"{expenses()}")
    t.check(GROUP, "no expense list names the cost of goods sold",
            "cost of goods" not in json.dumps(t.call_json("SELECT fn_dash_top_expense_categories(1000)")
                                              + t.call_json("SELECT fn_dash_top_expense_descriptions(1000)")).lower()
            and not t.one("SELECT count(*) FROM vw_dash_expenses WHERE expense_category ILIKE '%%cost of goods%%'"))

    # The image the cleanup gate tests first still counts the pieces that came back.
    kept = "su.status = 'Sold'" if t.has_function("ledger_opening_balance") else "true"
    real = {row[0]: (row[1], row[2]) for row in t.q(
        f"SELECT s.invoice_date::text, COALESCE(sum(su.sold_price) FILTER (WHERE {kept}), 0), "
        f"COALESCE(sum(su.sold_price - pi.unit_price) FILTER (WHERE {kept}), 0) "
        "FROM salesinvoices s JOIN salesitems si USING (sales_invoice_id) JOIN soldunits su USING (sales_item_id) "
        "JOIN purchaseunits u USING (unit_id) JOIN purchaseitems pi USING (purchase_item_id) GROUP BY s.invoice_date")}
    week = {(today - timedelta(days=ago)).isoformat() for ago in range(7)}
    t.check(GROUP, "the 7-day chart is the total and profit of the pieces each day's invoices kept",
            chart() == {day: real.get(day, (D(0), D(0))) for day in week}, f"{chart()}")
    everything = chart("SELECT fn_dash_sales_range(DATE '2000-01-01', CURRENT_DATE)")
    t.check(GROUP, "so is the chart of any other dates", everything == {
        day: figures for day, figures in real.items() if day <= today.isoformat()},
        f"{[(day, everything.get(day), real[day]) for day in real if everything.get(day) != real[day]][:3]}")


if __name__ == "__main__":
    import os
    import django
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
