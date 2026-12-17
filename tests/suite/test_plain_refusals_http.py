#!/usr/bin/env python3
"""Refusals in plain words, refunds in both directions, and who may look and who may change.

A save the database refuses gives its reason in a sentence and changes nothing; no answer shows the
database's own text. A customer is refunded with a payment and a vendor's money is received with a
receipt, on the one account the party has. An opening balance stands in either direction, with
decimals. No entry is dated before 2000, a bill not after its own return, and a month is closed from
its last day. Someone in the view-only group changes nothing, and a list shows its older entries.
"""

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "plain refusals HTTP"
D = Decimal
# What only a database or a program says.
INTERNAL = ("context:", "pl/pgsql", "violates", "relation ", "detail:", "constraint", "sqlstate", "syntax",
            "traceback", "character varying", "out of range", "overflow", "%(", "psycopg", "null value")
RIGHTS = [f"{action}_{noun}" for action in ("view", "create", "update", "delete") for noun in (
    "party", "item", "sale", "purchase", "sale_return", "purchase_return", "payment", "receipt", "contra_entry", "opening_stock")]
RIGHTS += ["can_manage_owner_equity", "can_close_period", "can_set_or_update_opening", "reclassify_opening_balance",
           "view_sale_history", "view_purchase_history", "view_dash_recent_transactions"]


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.contrib.messages import get_messages
    from django.core.cache import cache
    from django.test import Client
    from tenancy.models import Company, Membership

    if not t.has_function("party_opening_account"):
        print("Leaving out the plain refusals: this build has the older rules.")
        return
    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features, company.is_suspended = [], False
    company.save(update_fields=["disabled_features", "is_suspended"])
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(rights=None, view_only=False):
        user = get_user_model().objects.create(username=f"refused_{uuid4().hex[:16]}")
        allowed = Permission.objects.filter(content_type__app_label="auth")
        user.user_permissions.add(*(allowed if rights is None else allowed.filter(codename__in=rights)))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    clerk, onlooker, stranger = member(), member(view_only=True), member(rights=[])
    cache.clear()

    def said(response, session=clerk):
        """Every sentence an answer says to the person: its message, or the messages of a page."""
        if response.headers.get("Content-Type", "").startswith("application/json"):
            answer = response.json()
            return [str(answer[key]) for key in ("message", "error") if isinstance(answer, dict) and answer.get(key)]
        told = [str(message) for message in get_messages(response.wsgi_request)]
        session.cookies.pop("messages", None)
        return told

    def send(url, data, session=clerk):
        return session.post(url, data=json.dumps(data), content_type="application/json")

    everything = ("SELECT array[(SELECT count(*) FROM journalentries), (SELECT count(*) FROM journallines), "
                  "(SELECT count(*) FROM purchaseunits WHERE in_stock), (SELECT count(*) FROM stockmovements), "
                  "(SELECT count(*) FROM parties), (SELECT count(*) FROM items), (SELECT sum(debit) FROM journallines), "
                  "(SELECT count(*) FROM purchaseinvoices), (SELECT count(*) FROM salesinvoices)]::text")

    def refused(name, answer, *words, session=clerk):
        """One sentence, in plain words, holding these words."""
        told = said(answer, session)
        t.check(g, f"{name}: refused in plain words",
                answer.status_code in (200, 400, 403, 404, 409) and len(told) >= 1 and len(told[0]) < 300
                and not any(text in told[0].lower() for text in INTERNAL) and all(word in told[0] for word in words),
                (answer.status_code, told or answer.content[:200]))

    def unchanged(name, save, *words, session=clerk):
        before = t.one(everything)
        refused(name, save(), *words, session=session)
        t.check(g, f"{name}: nothing is saved", t.one(everything) == before)

    def lines(party):
        """The accounts a party stands on, with what is left on each."""
        return dict(t.q("SELECT c.account_code, round(sum(COALESCE(l.debit, 0) - COALESCE(l.credit, 0)), 2) "
                        "FROM journallines l JOIN chartofaccounts c USING (account_id) WHERE l.party_id = %s GROUP BY 1",
                        [t.party_id(party)]))

    t.one("SELECT get_opening_stock_vendor_id()")   # the party the first opening load makes for itself
    today, tomorrow = date.today().isoformat(), (date.today() + timedelta(days=2)).isoformat()

    # ── A refund to a customer, money back from a vendor ─────────────────────
    vendor, customer = t.add_party("Vendor"), t.add_party("Customer")
    stock = t.serials("PR", 8)
    _, item = t.purchase(vendor, stock, unit_price=100)
    t.sale(customer, stock[:1], unit_price=500, item_name=item)
    pay = lambda name, amount, entry="", when="2025-07-03", action="submit": clerk.post("/payments/payment/", {
        "action": action, "current_id": entry, "payment_date": when, "search_name": name, "amount": amount, "description": "Refund"})
    receive = lambda name, amount, entry="", when="2025-07-03", action="submit": clerk.post("/receipts/receipt/", {
        "action": action, "current_id": entry, "receipt_date": when, "search_name": name, "amount": amount, "description": "Refund"})
    move = lambda source, target, amount, entry="", when="2025-07-03", action="submit": clerk.post("/contra/contra/", {
        "action": action, "current_id": entry, "contra_date": when, "from_search_name": source, "to_search_name": target,
        "amount": amount, "description": "Refund"})
    last = lambda table, key: t.one(f"SELECT max({key}) FROM {table}")
    said(receive(customer, "800"))
    paid = pay(customer, "300")
    t.check(g, "a customer who paid too much is refunded with a payment",
            paid.status_code == 302 and lines(customer) == {"1200": D(0)}, (said(paid), lines(customer)))
    entry = last("payments", "payment_id")
    said(pay(customer, "250", entry))
    t.check(g, "and the refund can be corrected", lines(customer) == {"1200": D(-50)}, lines(customer))
    said(pay(customer, "250", entry, action="delete"))
    t.check(g, "and deleted", lines(customer) == {"1200": D(-300)}, lines(customer))
    owed = lines(vendor)
    said(pay(vendor, "1000"))
    back = receive(vendor, "200")
    t.check(g, "money back from a vendor is received with a receipt",
            back.status_code == 302 and owed == {"2000": D(-800)} and lines(vendor) == {"2000": D(0)},
            (said(back), owed, lines(vendor)))
    entry = last("receipts", "receipt_id")
    said(receive(customer, "200", entry))
    t.check(g, "and corrected to a customer, it leaves the vendor", lines(vendor) == {"2000": D(200)}
            and lines(customer) == {"1200": D(-500)}, (lines(vendor), lines(customer)))
    moved = move(vendor, customer, "200")
    t.check(g, "a vendor's credit can be moved to a customer who is owed",
            moved.status_code == 302 and lines(vendor) == {"2000": D(0)} and lines(customer) == {"1200": D(-300)},
            (said(moved), lines(vendor), lines(customer)))
    said(move(customer, vendor, "200"))
    t.check(g, "and the other way, as before", lines(vendor) == {"2000": D(200)} and lines(customer) == {"1200": D(-500)},
            (lines(vendor), lines(customer)))
    both = t.add_party("Both")
    said(pay(both, "90"))
    said(receive(both, "40"))
    t.check(g, "a party that is both keeps its two accounts", lines(both) == {"2000": D(90), "1200": D(-40)}, lines(both))
    t.assert_tb(g, "refunds")

    # ── Opening balances in either direction, with decimals ──────────────────
    def party_form(name, kind="Customer", amount="0", direction="Debit", **more):
        return {"party_name": name, "party_type": kind, "opening_balance": amount, "balance_type": direction,
                "contact_info": "", "address": "", "secondary_account_type": "", **more}

    ajax = {"headers": {"X-Requested-With": "XMLHttpRequest"}}
    for kind, direction, expected in (
            ("Customer", "Debit", {"1200": D("750.50")}), ("Customer", "Credit", {"1200": D("-750.50")}),
            ("Vendor", "Debit", {"2000": D("750.50")}), ("Vendor", "Credit", {"2000": D("-750.50")}),
            ("Both", "Debit", {"1200": D("750.50")}), ("Both", "Credit", {"2000": D("-750.50")})):
        name = t.name("OPEN")
        saved = clerk.post("/parties/add-new-party/", party_form(name, kind, "750.50", direction))
        t.check(g, f"a {kind} opens with 750.50 {direction}", saved.json()["status"] == "success" and lines(name) == expected,
                (saved.content[:200], lines(name)))
        other = "Credit" if direction == "Debit" else "Debit"
        clerk.post("/parties/update-party/", {**party_form(name, kind, "20.25", other), "party_id": t.party_id(name)}, **ajax)
        t.check(g, f"and corrected, a {kind} opens with 20.25 {other}",
                {code: left for code, left in lines(name).items() if left} ==
                {("1200" if kind == "Customer" or (kind == "Both" and other == "Debit") else "2000"):
                 D("20.25") if other == "Debit" else D("-20.25")}, lines(name))
    name = t.name("OPENEXP")
    unchanged("an expense that opens in credit", lambda: clerk.post(
        "/parties/add-new-party/", party_form(name, "Expense", "10", "Credit")), "opening balance")
    unchanged("an opening balance with three decimals", lambda: clerk.post(
        "/parties/add-new-party/", party_form(name, amount="10.555")), "two decimals")
    unchanged("an opening balance that is not a number", lambda: clerk.post(
        "/parties/add-new-party/", party_form(name, amount="10,5")), "must be a number")
    unchanged("an opening balance below zero", lambda: clerk.post(
        "/parties/add-new-party/", party_form(name, amount="-1")), "below zero")
    unchanged("an opening balance that does not fit", lambda: clerk.post(
        "/parties/add-new-party/", party_form(name, amount="1000000000000")), "too large")
    t.assert_tb(g, "opening balances")

    # ── Names, codes and prices that do not fit, and a code used twice ───────
    def item_form(name, **more):
        return {"item_name": name, "sale_price": "10", "storage": "", "item_code": "", "category": "", "brand": "", **more}

    one, two, code = t.name("ITEM"), t.name("ITEM"), f"C-{t.tag}"
    made = [clerk.post("/items/add-new-item/", item_form(name, **more)).json()["status"]
            for name, more in ((one, {"item_code": code, "brand": "Acme", "category": "Phones", "sale_price": "99.50"}), (two, {}))]
    t.check(g, "two items are added", made == ["success", "success"], made)
    unchanged("a party name that is too long", lambda: clerk.post(
        "/parties/add-new-party/", party_form("N" * 151)), "Party Name", "150")
    unchanged("a contact that is too long", lambda: clerk.post(
        "/parties/add-new-party/", party_form(t.name("LONG"), contact_info="0" * 51)), "Contact Info", "50")
    unchanged("an item name that is too long", lambda: clerk.post(
        "/items/add-new-item/", item_form("N" * 151)), "Item Name", "150")
    unchanged("an item code that is too long", lambda: clerk.post(
        "/items/add-new-item/", item_form(t.name("LONG"), item_code="9" * 51)), "Item Code", "50")
    unchanged("a price that does not fit", lambda: clerk.post(
        "/items/add-new-item/", item_form(t.name("DEAR"), sale_price="99999999999")), "Sale Price", "too large")
    unchanged("a code another item has", lambda: clerk.post(
        "/items/add-new-item/", item_form(t.name("TWICE"), item_code=code)), code, one)
    unchanged("a code another item has, on a saved item", lambda: clerk.post(
        "/items/update-item/", {**item_form(two, item_code=code), "item_id": t.item_id(two)}, **ajax), code, one)
    unchanged("the name of another item, on a saved item", lambda: clerk.post(
        "/items/update-item/", {**item_form(one), "item_id": t.item_id(two)}, **ajax), "name", "already exists")

    # ── An emptied box is empty ──────────────────────────────────────────────
    boxes = lambda name: t.q("SELECT item_code, category, brand, sale_price FROM items WHERE item_name = %s", [name])[0]
    kept = clerk.post("/items/update-item/", {
        **item_form(one, item_code=code, brand="Acme", category="Phones", sale_price="80"), "item_id": t.item_id(one)}, **ajax)
    t.check(g, "a correction keeps what is still typed", kept.json()["status"] == "success"
            and boxes(one) == (code, "Phones", "Acme", D(80)), boxes(one))
    clerk.post("/items/update-item/", {**item_form(one, sale_price="80"), "item_id": t.item_id(one)}, **ajax)
    t.check(g, "an emptied code, category and brand are empty", boxes(one) == (None, None, None, D(80)), boxes(one))
    t.exec("SELECT update_item_from_json(%s::jsonb)", [json.dumps({"item_id": t.item_id(one), "brand": "Acme"})])
    t.check(g, "and a box a request does not name stays as it is", boxes(one) == (None, None, "Acme", D(80)), boxes(one))

    # ── The permission of a correction, on every way to send it ──────────────
    viewer = member(rights=["view_item", "view_party"])
    before = boxes(one)
    for session, who in ((viewer, "someone who may only view items"), (onlooker, "the view-only group")):
        for how in ({}, ajax):
            session.post("/items/update-item/", {**item_form(one, sale_price="1"), "item_id": t.item_id(one)}, **how)
            session.cookies.pop("messages", None)
        t.check(g, f"{who} corrects no item, also without the screen", boxes(one) == before, boxes(one))
    count = t.one("SELECT count(*) FROM items")
    viewer.post("/items/update-item/", item_form(t.name("SNEAK")))
    t.check(g, "and adds none", t.one("SELECT count(*) FROM items") == count)

    # ── The full lists need the right to view them ───────────────────────────
    for url, right in (("/home/api/parties/", "view_party"), ("/home/api/parties/parties-dash/", "view_party"),
                       ("/home/api/items/", "view_item"), (f"/parties/update-party/?search_name={customer}", "view_party"),
                       (f"/items/update-item/?search_name={one}", "view_item")):
        allowed = member(rights=[right])
        t.check(g, f"{url.split('?')[0]} is for who may view",
                stranger.get(url, **ajax).status_code == 403 and allowed.get(url, **ajax).status_code == 200)
        plain = stranger.get(url)
        t.check(g, f"{url.split('?')[0]}: no name without the right", plain.status_code in (302, 403)
                and customer.encode() not in plain.content and one.encode() not in plain.content)
    seller = member(rights=["create_sale", "view_party", "view_item"])
    for url, name in ((f"/parties/autocomplete-party?term={customer}", customer), (f"/items/autocomplete-item/?term={one}", one)):
        t.check(g, f"{url.split('?')[0]} still fills the box of a form", seller.get(url).json() == [name])

    # ── A saved return keeps its party ───────────────────────────────────────
    second = t.add_party("Customer")
    t.sale(second, stock[1:2], unit_price=500, item_name=item)
    came_back = t.sale_return(second, stock[1:2])
    went_back = t.purchase_return(vendor, stock[2:3])
    other_vendor = t.add_party("Vendor")
    unchanged("another customer on a saved return", lambda: send("/saleReturn/create-sale-return/", {
        "action": "submit", "return_id": came_back, "party_name": customer, "return_date": today, "serials": stock[1:2]}),
        "customer of a saved return")
    unchanged("another vendor on a saved return", lambda: send("/purchaseReturn/create-purchase-return/", {
        "action": "submit", "return_id": went_back, "party_name": other_vendor, "return_date": today, "serials": stock[2:3]}),
        "vendor of a saved return")
    for url, number, party, serials in (("/saleReturn/create-sale-return/", came_back, second, stock[1:2]),
                                        ("/purchaseReturn/create-purchase-return/", went_back, vendor, stock[2:3])):
        same = send(url, {"action": "submit", "return_id": number, "party_name": party, "return_date": today,
                          "serials": serials, "description": "Noted"})
        t.check(g, f"{url.split('/')[1]}: with its own party it is corrected", same.json().get("success") is True, same.content[:200])
    t.err(g, "a vendor return takes no piece of another vendor", "SELECT update_purchase_return(%s, %s::jsonb, %s)",
          [t.purchase_return(*(lambda v, s: (t.purchase(v, s, unit_price=70, item_name=item), (v, s))[1])(
              other_vendor, t.serials("PRO", 1))), json.dumps(stock[3:4]), t.user_id], contains="not found for this vendor")

    # ── Dates ────────────────────────────────────────────────────────────────
    bill = t.one("SELECT pi.purchase_invoice_id FROM purchaseitems pi JOIN purchaseunits u USING (purchase_item_id) "
                 "WHERE u.serial_number = %s", [stock[0]])
    rows = [{"item_name": item, "qty": 1, "unit_price": 500, "serials": [stock[4]]}]
    bought = lambda serials: [{"item_name": item, "qty": len(serials), "unit_price": 100,
                               "serials": [{"serial": serial, "comment": "All Ok"} for serial in serials]}]
    new = t.serials("PRN", 1)
    opened = {"items": [{"item_name": item, "unit_price": 80, "serials": [{"serial": new[0], "comment": "All Ok"}]}]}
    owner = {"direction": "withdrawal", "amount": 5, "equity_account": "", "description": "Home"}
    for name, save in (
            ("sale", lambda day: send("/sale/sales/", {"action": "submit", "party_name": customer, "sale_date": day,
                                                       "sale_type": "credit", "items": rows})),
            ("purchase bill", lambda day: send("/purchase/purchasing/", {
                "action": "submit", "party_name": vendor, "purchase_date": day, "purchase_type": "credit", "items": bought(new)})),
            ("sale return", lambda day: send("/saleReturn/create-sale-return/", {
                "action": "submit", "party_name": customer, "return_date": day, "serials": stock[:1]})),
            ("purchase return", lambda day: send("/purchaseReturn/create-purchase-return/", {
                "action": "submit", "party_name": vendor, "return_date": day, "serials": stock[4:5]})),
            ("payment", lambda day: pay(vendor, "5", when=day)), ("receipt", lambda day: receive(customer, "5", when=day)),
            ("contra entry", lambda day: move(customer, vendor, "5", when=day)),
            ("several amounts", lambda day: clerk.post("/payments/payment/", {
                "action": "submit", "payment_date": day, "search_name": vendor, "line_id": ["", ""],
                "line_amount": ["5", "6"], "line_note": ["a", "b"]})),
            ("draft invoice", lambda day: send("/draft/save/", {
                "party_name": customer, "draft_date": day, "items": rows})),
            ("opening stock", lambda day: send("/opening-stock/api/create/", {**opened, "as_of_date": day})),
            ("owner equity", lambda day: send("/owner-equity/api/add/", {**owner, "txn_date": day}))):
        for day in ("1999-12-31", "0202-07-01"):
            unchanged(f"{name} dated {day}", lambda: save(day), "before the year 2000")
        unchanged(f"{name} dated 2025-02-30", lambda: save("2025-02-30"), "date")
        if name in ("opening stock", "owner equity"):
            unchanged(f"{name} ahead of time", lambda: save(tomorrow), "future")
    returned = t.one("SELECT return_date::text FROM purchasereturns WHERE purchase_return_id = %s", [went_back])
    t.exec("SELECT set_return_date('purchase', %s, '2025-07-10')", [went_back])
    held = t.q("SELECT i.item_name, pi.unit_price, u.serial_number FROM purchaseitems pi JOIN items i USING (item_id) "
               "JOIN purchaseunits u USING (purchase_item_id) WHERE pi.purchase_invoice_id = %s", [bill])
    corrected = lambda day: send("/purchase/purchasing/", {
        "action": "submit", "purchase_id": bill, "current_id": bill, "party_name": vendor, "purchase_date": day,
        "purchase_type": "credit", "items": bought([serial for *_, serial in held])})
    t.exec("UPDATE salesinvoices SET invoice_date = '2025-07-20' WHERE sales_invoice_id IN "
           "(SELECT si.sales_invoice_id FROM salesitems si JOIN soldunits s USING (sales_item_id) JOIN purchaseunits u "
           "USING (unit_id) WHERE u.serial_number = ANY(%s))", [stock[:2]])
    unchanged("a bill dated after its own return", lambda: corrected("2025-07-11"), stock[2], "went back to the vendor", "2025-07-10")
    moved = corrected("2025-07-10")
    t.check(g, "and on the day of the return it is saved", moved.json().get("success") is True, moved.content[:200])
    corrected("2025-07-01")
    t.exec("SELECT set_return_date('purchase', %s, %s)", [went_back, returned])

    # ── Months ───────────────────────────────────────────────────────────────
    close = lambda year, month, session=clerk: send("/month-close/api/close/", {"year": year, "month": month}, session)
    now = date.today()
    if now.day < monthrange(now.year, now.month)[1]:
        unchanged("this month, before its last day", lambda: close(now.year, now.month), "last day")
    unchanged("a month of next year", lambda: close(now.year + 1, 1), "last day")
    unchanged("a month of 1999", lambda: close(1999, 5), "before the year 2000")
    unchanged("month 13", lambda: close(2025, 13), "month")
    t.check(g, "a month that does not exist is not opened", clerk.get(
        "/month-close/api/preview/?year=2025&month=13").status_code == 400)

    # ── Reasons from the tables and the functions ────────────────────────────
    unchanged("a payment that does not fit", lambda: pay(vendor, "1000000000000000"))
    unchanged("a payment without an amount", lambda: pay(vendor, "0"))
    unchanged("a sale of a piece already sold", lambda: send("/sale/sales/", {
        "action": "submit", "party_name": customer, "sale_date": today, "sale_type": "credit",
        "items": [{"item_name": item, "qty": 1, "unit_price": 500, "serials": stock[:1]}]}), stock[0])
    unchanged("a purchase of a serial already in the system", lambda: send("/purchase/purchasing/", {
        "action": "submit", "party_name": vendor, "purchase_date": today, "purchase_type": "credit", "items": bought(stock[:1])}))
    unchanged("an opening load of a serial already in the system", lambda: send("/opening-stock/api/create/", {
        "as_of_date": "2025-06-30", "items": [{"item_name": item, "unit_price": 80, "serials": [{"serial": stock[0]}]}]}), stock[0])
    unchanged("an opening load with a price that does not fit", lambda: send("/opening-stock/api/create/", {
        "as_of_date": "2025-06-30", "items": [{"item_name": item, "unit_price": 1e13, "serials": [{"serial": new[0]}]}]}))
    unchanged("an opening load with a serial that is too long", lambda: send("/opening-stock/api/create/", {
        "as_of_date": "2025-06-30", "items": [{"item_name": item, "unit_price": 80, "serials": [{"serial": "9" * 300}]}]}))
    unchanged("owner's money that does not fit", lambda: send("/owner-equity/api/add/", {**owner, "amount": 1e15, "txn_date": today}))
    unchanged("owner's money of nothing", lambda: send("/owner-equity/api/add/", {**owner, "amount": 0, "txn_date": today}), "greater than 0")
    unchanged("opening cash that does not fit", lambda: clerk.post("/set-opening/api/opening-cash/set/", {"amount": "1e15"}))
    unchanged("opening cash that is not a number", lambda: clerk.post("/set-opening/api/opening-cash/set/", {"amount": "nan"}))

    # ── The view-only group looks and changes nothing ────────────────────────
    loaded = send("/opening-stock/api/create/", {**opened, "as_of_date": "2025-06-30"})
    noted = send("/owner-equity/api/add/", {**owner, "txn_date": "2025-06-30"})
    t.check(g, "a clerk loads opening stock and records owner's money",
            loaded.json()["status"] == noted.json()["status"] == "success", (loaded.content[:200], noted.content[:200]))
    load = last("purchaseinvoices", "purchase_invoice_id")
    owned = last("owner_equity_transactions", "txn_id")
    for name, save in (
            ("adding owner's money", lambda: send("/owner-equity/api/add/", {**owner, "txn_date": today}, onlooker)),
            ("deleting owner's money", lambda: send("/owner-equity/api/delete/", {"txn_id": owned}, onlooker)),
            ("the opening cash", lambda: onlooker.post("/set-opening/api/opening-cash/set/", {"amount": "7"})),
            ("closing a month", lambda: close(2025, 5, onlooker)),
            ("reopening a month", lambda: send("/month-close/api/reverse/", {"year": 2025, "month": 5}, onlooker)),
            ("opening stock", lambda: send("/opening-stock/api/create/", {
                "as_of_date": "2025-06-30", "items": [{"item_name": item, "unit_price": 80,
                                                       "serials": [{"serial": t.serials("PRV", 1)[0]}]}]}, onlooker)),
            ("deleting opening stock", lambda: send("/opening-stock/api/delete/", {"id": load}, onlooker)),
            ("sweeping the opening balance", lambda: send("/opening-stock/api/reclassify/", {}, onlooker))):
        unchanged(f"view-only: {name}", save, "ermission", session=onlooker)
    for url, form in (("/owner-equity/", b'id="oe-amount"'), ("/set-opening/", b'id="opening_cash_amount"'),
                      ("/opening-stock/", b'id="items"'), ("/month-close/", None)):
        seen, full = onlooker.get(url), clerk.get(url)
        t.check(g, f"view-only: {url} still opens", seen.status_code == full.status_code == 200)
        if form and form in full.content:
            t.check(g, f"view-only: {url} has no form", form not in seen.content)
    t.check(g, "a clerk deletes what they recorded",
            send("/owner-equity/api/delete/", {"txn_id": owned}).json()["status"] == "success"
            and send("/opening-stock/api/delete/", {"id": load}).json()["status"] == "success")

    # ── Older entries ────────────────────────────────────────────────────────
    while t.one("SELECT count(*) FROM salesinvoices") < 43:
        serial = t.serials("OLD", 1)
        t.purchase(vendor, serial, unit_price=10, item_name=item)
        t.sale(customer, serial, unit_price=20, item_name=item)
        t.sale_return(customer, serial)
        t.purchase_return(vendor, serial)
    for url, table, key in (("/sale/get-sale-summary/", "salesinvoices", "sales_invoice_id"),
                            ("/purchase/get-purchase-summary/", "purchaseinvoices", "purchase_invoice_id"),
                            ("/saleReturn/get-sale-return-summary/", "salesreturns", "sales_return_id"),
                            ("/purchaseReturn/get-purchase-return-summary/", "purchasereturns", "purchase_return_id")):
        numbers, skip = [], 0
        while True:
            page = clerk.get(url, {"skip": skip} if skip else {}).json()
            page = json.loads(page) if isinstance(page, str) else page
            numbers += [row[key] for row in page]
            skip += 20
            if len(page) < 20 or skip > 2000:
                break
        listed = t.one(f"SELECT count(*) FROM {table}" + {
            "purchaseinvoices": " WHERE NOT COALESCE(is_opening, false)", "salesreturns": " WHERE draft_return_id IS NULL"}.get(table, ""))
        t.check(g, f"{url}: twenty at a time, every document once", len(numbers) == len(set(numbers)) == listed,
                (len(numbers), len(set(numbers)), listed))
        t.check(g, f"{url}: a place that is not a number gets a message", len(said(clerk.get(url, {"skip": "abc"}))) == 1)
    for _ in range(max(0, 103 - t.one("SELECT count(*) FROM owner_equity_transactions"))):
        t.exec("SELECT add_owner_equity_txn(%s::jsonb)", [json.dumps({
            "direction": "injection", "amount": 1, "txn_date": "2025-06-30", "equity_account": "", "description": "", "created_by_id": t.user_id})])
    short, full = (clerk.get("/owner-equity/api/transactions/", {"limit": limit} if limit else {}).json() for limit in (None, 200))
    t.check(g, "owner's money: the latest hundred, and the rest when asked", len(short["transactions"]) == 100
            and len(full["transactions"]) == t.one("SELECT count(*) FROM owner_equity_transactions")
            and full["transactions"][:100] == short["transactions"], (len(short["transactions"]), len(full["transactions"])))
    recent = lambda kind=None: clerk.get("/home/api/dash/transactions/recent/", {"limit": 20, **({"type": kind} if kind else {})}).json()["data"]
    mixed = recent()
    for kind, table, key in (("Sale", "salesinvoices", "sales_invoice_id"), ("Purchase", "purchaseinvoices", "purchase_invoice_id"),
                             ("Receipt", "receipts", "receipt_id"), ("Payment", "payments", "payment_id")):
        shown = recent(kind)
        t.check(g, f"recent transactions: the latest of {kind.lower()} only",
                len(shown) == min(20, t.one(f"SELECT count(*) FROM {table}")) and {row["type"] for row in shown} == {kind},
                (len(shown), shown[:1]))
        t.check(g, f"recent transactions: every {kind.lower()} of the mixed list is in its own",
                all(row in shown for row in mixed if row["type"] == kind))

    # ── A badly written link ─────────────────────────────────────────────────
    for url in ("/home/api/dash/sales/chart/?from=2025-02-30", "/home/api/dash/sales/chart/?to=yesterday",
                "/home/api/dash/stock/low/?threshold=abc", "/home/api/dash/stock/fast/?days=x", "/home/api/dash/stock/fast/?limit=-1",
                "/home/api/dash/stock/stale/?days=9999999999999", "/home/api/dash/customers/top/?limit=abc",
                "/home/api/dash/customers/top/?from=1", "/home/api/dash/vendors/top/?to=1", "/home/api/dash/transactions/recent/?limit=x",
                "/home/api/dash/transactions/recent/?type=Everything", "/home/api/dash/expenses/categories/?limit=x",
                "/home/api/dash/expenses/descriptions/?from=x", "/owner-equity/api/transactions/?limit=x",
                "/payments/payment/get/?action=previous&current_id=99999999999999999999999",
                "/receipts/receipt/get/?action=next&current_id=99999999999999999999999",
                "/contra/contra/get/?action=next&current_id=99999999999999999999999",
                "/payments/get-payments-date-wise/?from=2025-02-30&to=2025-03-01",
                "/receipts/get-receipts-date-wise/?from=x&to=y", "/contra/get-contras-date-wise/?from=x&to=y"):
        answer = clerk.get(url)
        t.check(g, f"{url}: a message and no error page", answer.status_code == 400 and len(said(answer)) == 1
                and not any(text in said(answer)[0].lower() for text in INTERNAL), (answer.status_code, answer.content[:160]))

    for url in ("/invoice-allocations/sale/999999999/", "/invoice-allocations/nothing/1/", "/no-such-page/"):
        t.check(g, f"{url}: a page that does not exist is not an error", clerk.get(url).status_code == 404)

    t.assert_tb(g, "plain refusals")
    company.disabled_features, company.is_suspended = disabled_features, suspended
    company.save(update_fields=["disabled_features", "is_suspended"])
    for user in users:
        user.is_active = False
        user.save(update_fields=["is_active"])


if __name__ == "__main__":
    import os
    import django
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
