#!/usr/bin/env python3
"""Automatic serials through the Django runtime: the purchase and opening stock screens.

A company of its own, provisioned for this module and dropped at the end, buys
by item, quantity and price: a new bill, its reopening, changes that keep its
pieces, a reduction refused in quantities, deletion, opening stock loads and
their details. No response to that company carries a serial number. The pages
of a company without the option keep their serial controls and requests, and
its purchase screen still takes serials.
"""

from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
GROUP = "automatic serials screens"
PATCH = ROOT / "tenancy/sql/add_auto_serials.sql"
GENERATED = re.compile(rb"AS-\d{10}")
PURCHASE = "/purchase/purchasing/"
REOPEN = "/purchase/get-purchase/"
OPENING = "/opening-stock/"
DATE = "2025-07-01"


def run(t, other_schema):
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.test import Client
    from django.utils import translation
    from tenancy.models import Company, Membership
    from auto_serials.state import worded

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    bodies = []

    def member(*codenames, superuser=False, view_only=False, on=company):
        user = get_user_model().objects.create(username=f"auto_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=on)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    def kept(response):
        bodies.append((response.request.get("PATH_INFO"), response.content))
        return response

    def send(session, payload):
        return kept(session.post(PURCHASE, json.dumps(payload), content_type="application/json")).json()

    def bill_body(vendor, lines, bill=None, action="submit", date=DATE, kind="credit", description=""):
        payload = {"party_name": vendor, "purchase_date": date, "items": lines, "action": action,
                   "description": description, "purchase_type": kind}
        if bill:
            payload["purchase_id"] = bill
        return payload

    def reopen(session, bill, action="current"):
        return kept(session.get(REOPEN, {"action": action, "current_id": bill})).json()

    def last_bill():
        return t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE NOT is_opening")

    def pieces(bill):
        return t.q("SELECT i.item_id, u.serial_number, u.in_stock, i.unit_price FROM purchaseitems i "
                   "JOIN purchaseunits u USING (purchase_item_id) WHERE i.purchase_invoice_id = %s "
                   "ORDER BY i.purchase_item_id, u.unit_id", [bill])

    def counts(bill):
        return t.q("SELECT it.item_name, count(*)::int, i.unit_price::float FROM purchaseitems i "
                   "JOIN items it USING (item_id) JOIN purchaseunits u USING (purchase_item_id) "
                   "WHERE i.purchase_invoice_id = %s GROUP BY it.item_name, i.purchase_item_id, i.unit_price "
                   "ORDER BY i.purchase_item_id", [bill])

    def tagged(page):
        found = re.search(rb'<script id="auto-serials-data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else None

    # The company: the option on, a vendor, a cash account, two items.
    t.call_json("SELECT set_auto_serial_settings(%s::jsonb, 'screens test', 'disposable company')",
                [json.dumps({"enabled": True})])
    vendor = t.add_party("Vendor", name=t.name("AUTO HTTP VENDOR"))
    buyer = t.add_party("Customer", name=t.name("AUTO HTTP CUSTOMER"))
    phone = t.add_item(name=t.name("AUTO HTTP PHONE"))
    cover = t.add_item(name=t.name("AUTO HTTP COVER"))
    items_before = t.one("SELECT count(*) FROM items")
    owner = member(superuser=True)

    # ── The pages ────────────────────────────────────────────────────────
    page = kept(owner.get(PURCHASE))
    data = tagged(page.content)
    t.check(g, "the purchase screen loads the item lines for the company",
            page.status_code == 200 and data and data["screen"] == "purchase"
            and re.search(rb"js/auto_serial_lines(\.[0-9a-f]+)?\.js", page.content)
            and re.search(rb"css/auto_serials(\.[0-9a-f]+)?\.css", page.content)
            and data["labels"]["stock"] == "%(in_stock)s in stock, %(sold)s sold", str(data)[:300])
    page = kept(owner.get(OPENING))
    data = tagged(page.content)
    t.check(g, "the opening stock screen loads the item lines for the company",
            page.status_code == 200 and data and data["screen"] == "opening", str(data)[:300])

    # ── A new bill ───────────────────────────────────────────────────────
    sent = send(owner, bill_body(vendor, [{"item_name": phone, "qty": 5, "unit_price": 30000},
                                          {"item_name": cover.lower(), "qty": 3, "unit_price": 500}],
                                 description="first bill"))
    first = last_bill()
    t.check(g, "a bill is saved from item, quantity and price",
            sent.get("success") is True and counts(first) == [(phone, 5, 30000.0), (cover, 3, 500.0)]
            and t.one("SELECT description FROM purchaseinvoices WHERE purchase_invoice_id = %s", [first]) == "first bill",
            f"{sent} {counts(first)}")
    t.check(g, "an item typed in other letters is the existing item, not a new one",
            t.one("SELECT count(*) FROM items") == items_before)
    t.check(g, "every piece of the bill has a generated serial and is in stock",
            all(re.fullmatch(r"AS-\d{10}", row[1]) and row[2] for row in pieces(first)) and len(pieces(first)) == 8)
    journal = t.one("SELECT sum(l.debit) FROM purchaseinvoices b JOIN journallines l ON l.journal_id = b.journal_id "
                    "WHERE b.purchase_invoice_id = %s", [first])
    t.check(g, "the bill posts its total", float(journal or 0) == 151500.0, str(journal))

    cash_sent = send(owner, bill_body("Cash Purchase", [{"item_name": cover, "qty": "2", "unit_price": "450.5"}],
                                      kind="cash"))
    cash_bill = last_bill()
    t.check(g, "a cash bill takes the cash account and a quantity sent as text",
            cash_sent.get("success") is True and counts(cash_bill) == [(cover, 2, 450.5)]
            and t.one("SELECT p.is_cash FROM purchaseinvoices b JOIN parties p ON p.party_id = b.vendor_id "
                      "WHERE b.purchase_invoice_id = %s", [cash_bill]) is True, str(cash_sent))

    # ── Refusals before anything is saved ───────────────────────────────
    bills_before = last_bill()
    for name, lines, words in (
        ("serials sent by a stale page", [{"item_name": phone, "qty": 1, "unit_price": 10, "serials": [{"serial": "X1"}]}],
         "serial numbers are made by the system"),
        ("a quantity of zero", [{"item_name": phone, "qty": 0, "unit_price": 10}], "Invalid Quantity"),
        ("a part quantity", [{"item_name": phone, "qty": 2.5, "unit_price": 10}], "Invalid Quantity"),
        ("a quantity that is not a number", [{"item_name": phone, "qty": "two", "unit_price": 10}], "Invalid Quantity"),
        ("a quantity of true", [{"item_name": phone, "qty": True, "unit_price": 10}], "Invalid Quantity"),
        ("a price of zero", [{"item_name": phone, "qty": 1, "unit_price": 0}], "Invalid Price"),
        ("a price that is not a number", [{"item_name": phone, "qty": 1, "unit_price": "NaN"}], "Invalid Price"),
        ("an unknown item", [{"item_name": "NO SUCH ITEM " + uuid4().hex[:6], "qty": 1, "unit_price": 10}], "Not exists"),
        ("more than 10,000 of one item", [{"item_name": phone, "qty": 10001, "unit_price": 10}], "1 to 10,000"),
        ("no lines", [], "Atlest one item"),
    ):
        answer = send(owner, bill_body(vendor, lines))
        t.check(g, f"refused: {name}", answer.get("success") is False and words in (answer.get("message") or ""),
                str(answer))
    for name, payload, words in (
        ("a future date", bill_body(vendor, [{"item_name": phone, "qty": 1, "unit_price": 10}], date="2999-01-01"),
         "future"),
        ("no vendor", bill_body("", [{"item_name": phone, "qty": 1, "unit_price": 10}]), "Party name is required"),
        ("an unknown vendor", bill_body("NO SUCH VENDOR", [{"item_name": phone, "qty": 1, "unit_price": 10}]),
         "Not exists"),
        ("the cash account on a credit bill",
         bill_body("Cash Purchase", [{"item_name": phone, "qty": 1, "unit_price": 10}]), "Cash accounts"),
    ):
        answer = send(owner, payload)
        t.check(g, f"refused: {name}", answer.get("success") is False and words in (answer.get("message") or ""),
                str(answer))
    t.check(g, "no refused request saved a bill", last_bill() == bills_before)

    clerk = member("view_purchase")
    viewer = member("view_purchase", "create_purchase", "update_purchase", view_only=True)
    t.check(g, "saving a bill needs the purchase right",
            "permission" in send(clerk, bill_body(vendor, [{"item_name": phone, "qty": 1, "unit_price": 10}]))["message"]
            and "permission" in send(viewer, bill_body(vendor, [{"item_name": phone, "qty": 1, "unit_price": 10}]))["message"]
            and "permission" in send(clerk, bill_body(vendor, [{"item_name": phone, "qty": 9, "unit_price": 10}],
                                                      bill=first))["message"]
            and last_bill() == bills_before and len(pieces(first)) == 8)

    # ── Reopening ───────────────────────────────────────────────────────
    shown = reopen(owner, first)
    t.check(g, "a reopened bill has item, quantity and price per line, and no serial",
            shown.get("purchase_invoice_id") == first and shown.get("description") == "first bill"
            and [sorted(line) for line in shown["items"]] == [["item_name", "qty", "unit_price"]] * 2
            and [(line["item_name"], line["qty"], float(line["unit_price"])) for line in shown["items"]]
            == [(phone, 5, 30000.0), (cover, 3, 500.0)], str(shown)[:400])
    neighbours = [reopen(owner, cash_bill, "previous"), reopen(owner, first, "next")]
    t.check(g, "the previous and next bills come without serials too",
            all(isinstance(n, dict) and "items" in n and all("serials" not in line for line in n["items"])
                for n in neighbours), str(neighbours)[:300])

    # ── Changing a bill ─────────────────────────────────────────────────
    before = pieces(first)
    changed = send(owner, bill_body(vendor, [{"item_name": phone, "qty": 7, "unit_price": 31000},
                                             {"item_name": cover, "qty": 3, "unit_price": 500}],
                                    bill=first, description="changed"))
    after = pieces(first)
    t.check(g, "raising a quantity keeps the bill's pieces and adds new ones at the new price",
            changed.get("success") is True and counts(first) == [(phone, 7, 31000.0), (cover, 3, 500.0)]
            and {row[1] for row in before} <= {row[1] for row in after}
            and t.one("SELECT description FROM purchaseinvoices WHERE purchase_invoice_id = %s", [first]) == "changed",
            f"{changed} {counts(first)}")

    # Two of the phones are sold (the sale screen comes later; the database request is the same).
    customer = t.party_id(buyer)
    t.exec("SELECT auto_serial_create_sale(%s, %s, %s::jsonb, %s)",
           [customer, "2025-07-02", json.dumps([{"item_name": phone, "qty": 2, "unit_price": 40000}]), t.user_id])
    reduced = send(owner, bill_body(vendor, [{"item_name": phone, "qty": 1, "unit_price": 31000},
                                             {"item_name": cover, "qty": 3, "unit_price": 500}], bill=first))
    t.check(g, "a bill cannot go below the pieces already sold, and says so in quantities",
            reduced.get("success") is False and "cannot go below 2" in reduced.get("message", "")
            and not GENERATED.search(reduced.get("message", "").encode()) and counts(first)[0] == (phone, 7, 31000.0),
            str(reduced))
    lowered = send(owner, bill_body(vendor, [{"item_name": phone, "qty": 2, "unit_price": 31000},
                                             {"item_name": cover, "qty": 1, "unit_price": 500}], bill=first))
    sold_kept = t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems i USING (purchase_item_id) "
                      "WHERE i.purchase_invoice_id = %s AND NOT u.in_stock", [first])
    t.check(g, "lowering a quantity to the pieces sold removes only pieces in stock",
            lowered.get("success") is True and counts(first) == [(phone, 2, 31000.0), (cover, 1, 500.0)]
            and sold_kept == 2, f"{lowered} {counts(first)}")
    recased = send(owner, bill_body(vendor.lower(), [{"item_name": phone, "qty": 2, "unit_price": 31000},
                                                     {"item_name": cover, "qty": 1, "unit_price": 500}],
                                    bill=first, description="vendor in other letters"))
    t.check(g, "a bill changed with its vendor typed in other letters keeps that vendor",
            recased.get("success") is True
            and t.one("SELECT p.party_name FROM purchaseinvoices b JOIN parties p ON p.party_id = b.vendor_id "
                      "WHERE b.purchase_invoice_id = %s", [first]) == vendor, str(recased))
    deleted = send(owner, {"action": "delete", "purchase_id": first, "party_name": vendor, "purchase_date": DATE,
                           "items": []})
    t.check(g, "a bill with sold pieces cannot be deleted, and the refusal counts its pieces",
            deleted.get("success") is False and "2 of its pieces" in deleted.get("message", "")
            and not GENERATED.search(json.dumps(deleted).encode())
            and len(pieces(first)) == 3, str(deleted))
    deleted = send(owner, {"action": "delete", "purchase_id": cash_bill, "party_name": "Cash Purchase",
                           "purchase_date": DATE, "items": []})
    t.check(g, "a bill with every piece in stock is deleted by its number",
            deleted.get("success") is True
            and t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = %s", [cash_bill]) == 0,
            str(deleted))

    # ── The live serial check is not offered ─────────────────────────────
    check = kept(owner.post("/purchase/check-serials/", json.dumps({"serials": [before[0][1]]}),
                            content_type="application/json")).json()
    load_check = kept(owner.post(OPENING + "api/check-serials/", json.dumps({"serials": [before[0][1]]}),
                                 content_type="application/json")).json()
    t.check(g, "the live serial checks answer that the company enters no serials",
            check.get("success") is False and load_check.get("success") is False
            and "does not enter serial numbers" in check.get("message", ""), f"{check} {load_check}")

    # ── Opening stock ───────────────────────────────────────────────────
    def opening(lines, session=owner):
        return kept(session.post(OPENING + "api/create/", json.dumps({"as_of_date": "2025-06-01", "items": lines}),
                                 content_type="application/json"))

    made = opening([{"item_name": phone, "qty": 4, "unit_price": 29000}, {"item_name": cover, "qty": 2, "unit_price": 0}])
    load = made.json().get("opening_stock_id")
    t.check(g, "an opening stock load is saved from item, quantity and cost, a cost of zero included",
            made.status_code == 200 and made.json().get("units") == 4 + 2
            and t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems i USING (purchase_item_id) "
                      "WHERE i.purchase_invoice_id = %s AND u.serial_number ~ '^AS-[0-9]{10}$'", [load]) == 6,
            made.content[:300])
    for name, lines, words in (
        ("serials", [{"item_name": phone, "qty": 1, "unit_price": 1, "serials": []}], "made by the system"),
        ("a quantity of zero", [{"item_name": phone, "qty": 0, "unit_price": 1}], "1 to 10,000"),
        ("a negative cost", [{"item_name": phone, "qty": 1, "unit_price": -1}], "cost of zero or more"),
        ("an unknown item", [{"item_name": "NO SUCH ITEM", "qty": 1, "unit_price": 1}], "not found"),
        ("no lines", [], "at least one item"),
    ):
        answer = opening(lines)
        t.check(g, f"opening stock refused: {name}",
                answer.status_code == 400 and words.lower() in answer.json().get("message", "").lower(),
                answer.content[:300])
    t.check(g, "opening stock needs its right",
            opening([{"item_name": phone, "qty": 1, "unit_price": 1}], member("view_opening_stock")).status_code == 403)
    t.exec("SELECT auto_serial_create_sale(%s, %s, %s::jsonb, %s)",
           [customer, "2025-07-03", json.dumps([{"item_name": cover, "qty": 1, "unit_price": 900}]), t.user_id])
    details = kept(owner.get(OPENING + "api/details/", {"id": load})).json()
    t.check(g, "a load's details give quantity, cost and how many are still in stock, and no serial",
            [(line["item_name"], line["qty"], float(line["unit_price"]), line["in_stock"]) for line in details["items"]]
            == [(phone, 4, 29000.0, 4), (cover, 2, 0.0, 1)]
            and all(sorted(line) == ["in_stock", "item_name", "qty", "unit_price"] for line in details["items"]),
            str(details)[:400])
    listed = kept(owner.get(OPENING + "api/list/")).json()
    t.check(g, "the list of loads is unchanged", any(row["opening_stock_id"] == load and row["unit_count"] == 6
                                                     and row["in_stock_count"] == 5 for row in listed), str(listed)[:300])
    second = opening([{"item_name": phone, "qty": 1, "unit_price": 100}]).json()["opening_stock_id"]
    gone = kept(owner.post(OPENING + "api/delete/", json.dumps({"id": second}), content_type="application/json"))
    t.check(g, "a load is deleted by its number", gone.status_code == 200
            and t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = %s", [second]) == 0,
            gone.content[:200])
    edit = send(owner, bill_body(vendor, [{"item_name": phone, "qty": 1, "unit_price": 1}], bill=load))
    t.check(g, "an opening stock load is not changed from the purchase screen",
            edit.get("success") is False and "opening stock load" in edit.get("message", ""), str(edit))

    # ── Refusals in the user's language ──────────────────────────────────
    english = '2 of "A10" on this bill are already sold, returned or held on a draft, so its quantity cannot go below 2.'
    with translation.override("ur"):
        urdu = worded(english)
    with translation.override("en"):
        kept_english = worded(english)
    t.check(g, "a refusal with values is translated, and English keeps the database's sentence",
            urdu != english and "A10" in urdu and urdu.count("2") >= 2 and kept_english == english, urdu)

    # ── No response to the company carries a serial ──────────────────────
    leaked = [path for path, body in bodies if GENERATED.search(body)]
    t.check(g, "no response to the company carries a generated serial", not leaked and len(bodies) > 30,
            f"{leaked} of {len(bodies)}")

    # ── A company without the option is as it was ────────────────────────
    other = Company.objects.get(schema_name=other_schema)
    saved_features = other.disabled_features
    Company.objects.filter(pk=other.pk).update(disabled_features=[])
    try:
        others = member(superuser=True, on=other)
        for url in (PURCHASE, OPENING):
            page = others.get(url)
            t.check(g, f"{url} of a company without the option has its serial controls and no item lines",
                    page.status_code == 200 and tagged(page.content) is None and b"auto_serial" not in page.content
                    and b"auto-serial" not in page.content, url)
        serial = f"AUTOHTTP-{uuid4().hex[:10].upper()}"
        other_item = t.one(f'SELECT item_name FROM "{other_schema}".items ORDER BY item_id LIMIT 1')
        other_vendor = t.one(f'SELECT party_name FROM "{other_schema}".parties '
                             "WHERE party_type = 'Vendor' AND NOT COALESCE(is_cash, false) ORDER BY party_id LIMIT 1")
        answer = others.post(PURCHASE, json.dumps(bill_body(other_vendor, [{
            "item_name": other_item, "qty": 1, "unit_price": 10,
            "serials": [{"serial": serial, "comment": "All Ok"}]}])), content_type="application/json").json()
        other_bill = t.one(f'SELECT i.purchase_invoice_id FROM "{other_schema}".purchaseunits u '
                           f'JOIN "{other_schema}".purchaseitems i USING (purchase_item_id) WHERE u.serial_number = %s',
                           [serial])
        shown = others.get(REOPEN, {"action": "current", "current_id": other_bill}).json() if other_bill else {}
        t.check(g, "a company without the option still buys by serial and reopens its serials",
                answer.get("success") is True and other_bill
                and shown["items"][0]["serials"][0]["serial"] == serial, f"{answer} {str(shown)[:200]}")
        if other_bill:
            others.post(PURCHASE, json.dumps({"action": "delete", "purchase_id": other_bill, "party_name": other_vendor,
                                              "purchase_date": DATE, "items": []}), content_type="application/json")
    finally:
        Company.objects.filter(pk=other.pk).update(disabled_features=saved_features)

    t.assert_tb(g, "the automatic serials screens")
    t.no_empty_journals(g, "automatic serials screens")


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
    name = f"Auto Serials Screens {RUN_TAG}"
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
        assert company.name.startswith("Auto Serials Screens ")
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
