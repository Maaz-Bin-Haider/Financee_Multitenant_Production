#!/usr/bin/env python3
"""Automatic serials through the Django runtime: the sale screen.

A company of its own, provisioned for this module and dropped at the end, sells
by item, quantity and price with an optional serial for each piece. It follows the plan's
acceptance example up to its sale (the oldest pieces go first and cost of goods
sold is 214,000), then covers the below-cost questions against buying price and
final cost, every refusal, permissions, reopening, changes that keep the pieces
already sold, deletion, the serial lookups, two users selling the last pieces at
once, and a refusal in Urdu. No response to that company carries a serial
number. The sale screen of a company without the option still sells by serial.
"""

from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
import threading
from uuid import uuid4

from _invoice_notes import check_notes

ROOT = Path(__file__).resolve().parents[2]
GROUP = "automatic serials sale screen"
PATCH = ROOT / "tenancy/sql/add_auto_serials.sql"
GENERATED = re.compile(rb"AS-\d{10}")
SALE = "/sale/sales/"
REOPEN = "/sale/get-sale/"
PURCHASE = "/purchase/purchasing/"
OPENING = "/opening-stock/"
SALE_DATE = "2025-12-12"


def run(t, other_schema):
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.db import connection
    from django.test import Client
    from tenancy.models import Company, Membership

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

    def post(session, url, payload):
        return kept(session.post(url, json.dumps(payload), content_type="application/json"))

    def sale_body(customer, lines, sale=None, action="submit", date=SALE_DATE, kind="credit", description="",
                  force=False):
        payload = {"party_name": customer, "sale_date": date, "items": lines, "action": action,
                   "description": description, "sale_type": kind}
        if sale:
            payload["sale_id"] = sale
        if force:
            payload["force"] = True
        return payload

    def sell(session, payload):
        return post(session, SALE, payload).json()

    def reopen(session, sale, action="current"):
        return kept(session.get(REOPEN, {"action": action, "current_id": sale})).json()

    def last_sale():
        return t.one("SELECT max(sales_invoice_id) FROM salesinvoices")

    def sale_pieces(invoice_id):
        return [row[0] for row in t.q(
            "SELECT u.serial_number FROM soldunits su JOIN salesitems si ON si.sales_item_id = su.sales_item_id "
            "JOIN purchaseunits u ON u.unit_id = su.unit_id WHERE si.sales_invoice_id = %s AND su.status = 'Sold' "
            "ORDER BY su.sold_unit_id", [invoice_id])]

    def cost_of_sale(invoice_id):
        return float(t.one("SELECT COALESCE(sum(pi.unit_price), 0) FROM soldunits su "
                           "JOIN salesitems si ON si.sales_item_id = su.sales_item_id "
                           "JOIN purchaseunits u ON u.unit_id = su.unit_id "
                           "JOIN purchaseitems pi ON pi.purchase_item_id = u.purchase_item_id "
                           "WHERE si.sales_invoice_id = %s AND su.status = 'Sold'", [invoice_id]))

    def journal_cogs(invoice_id):
        return float(t.one("SELECT COALESCE(sum(l.debit - l.credit), 0) FROM salesinvoices s "
                           "JOIN journallines l ON l.journal_id = s.journal_id "
                           "JOIN chartofaccounts a ON a.account_id = l.account_id "
                           "WHERE s.sales_invoice_id = %s AND a.account_name = 'Cost of Goods Sold'", [invoice_id]))

    def in_stock(item):
        return t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                     "JOIN items i ON i.item_id = pi.item_id WHERE i.item_name = %s AND u.in_stock", [item])

    def tagged(page):
        found = re.search(rb'<script id="auto-serials-data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else None

    def refused(answer, words):
        return (answer.get("success") is False and not answer.get("confirm")
                and words.lower() in (answer.get("message") or "").lower())

    # The company: the option on, a vendor, a customer, three items.
    t.call_json("SELECT set_auto_serial_settings(%s::jsonb, 'sale screen test', 'disposable company')",
                [json.dumps({"enabled": True})])
    vendor = t.add_party("Vendor", name=t.name("AUTO SALE VENDOR"))
    buyer = t.add_party("Customer", name=t.name("AUTO SALE CUSTOMER"))
    phone = t.add_item(name=t.name("AUTO SALE A10"))
    cover = t.add_item(name=t.name("AUTO SALE COVER"))
    case = t.add_item(name=t.name("AUTO SALE CASE"))
    owner = member(superuser=True)

    # ── The acceptance example's stock, entered on its own screens ───────
    load = post(owner, OPENING + "api/create/", {"as_of_date": "2025-12-01",
                                                 "items": [{"item_name": phone, "qty": 5, "unit_price": 30000}]})
    bought = post(owner, PURCHASE, {"party_name": vendor, "purchase_date": "2025-12-10", "action": "submit",
                                    "purchase_type": "credit", "description": "",
                                    "items": [{"item_name": phone, "qty": 10, "unit_price": 32000},
                                              {"item_name": cover, "qty": 3, "unit_price": 500},
                                              {"item_name": case, "qty": 2, "unit_price": 100}]}).json()
    bill = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE NOT is_opening")
    t.check(g, "the stock is in: 5 opening pieces and a bill of 10, 3 and 2",
            load.status_code == 200 and bought.get("success") is True
            and (in_stock(phone), in_stock(cover), in_stock(case)) == (15, 3, 2), f"{load.content[:200]} {bought}")

    # ── The page ─────────────────────────────────────────────────────────
    page = kept(owner.get(SALE))
    data = tagged(page.content)
    t.check(g, "the sale screen loads the item lines with the items in stock",
            page.status_code == 200 and data and data["screen"] == "sale"
            and {(row["item_name"], row["in_stock"]) for row in data["stock"] if row["in_stock"]}
            == {(phone, 15), (cover, 3), (case, 2)}
            and data["labels"]["note"] == "Serial (optional)" and data["labels"]["in_stock"] == "%(count)s in stock"
            and data["labels"]["serial_twice"] == 'The serial "%(serial)s" is typed more than once on this sale.',
            str(data)[:400])
    # The image the cleanup gate tests first sends only the items in stock.
    if t.one("SELECT position('FROM items' IN prosrc) > 0 FROM pg_proc WHERE proname = 'auto_serial_stock_json' "
             "AND pronamespace = current_schema()::regnamespace"):
        empty = t.add_item(name=t.name("AUTO SALE EMPTY"))
        listed = {row["item_name"]: row["in_stock"] for row in tagged(kept(owner.get(SALE)).content)["stock"]}
        t.check(g, "an item with nothing in stock is sent to the sale screen with 0",
                listed == {phone: 15, cover: 3, case: 2, empty: 0}, str(listed))
        none = sell(owner, sale_body(buyer, [{"item_name": empty, "qty": 1, "unit_price": 100}]))
        t.check(g, "and is still refused on a sale, in quantities", refused(none, "Only 0 of"), str(none))

    # ── The acceptance example's sale ────────────────────────────────────
    sold = sell(owner, sale_body(buyer, [{"item_name": phone.lower(), "qty": 7, "unit_price": 40000,
                                          "notes": ["  IMEI 3567  ", "", "IMEI 3569", "", ""]}],
                                 description="acceptance"))
    first = sold.get("sale_id")
    opening_pieces = {row[0] for row in t.q("SELECT u.serial_number FROM purchaseunits u JOIN purchaseitems i "
                                            "USING (purchase_item_id) WHERE i.purchase_invoice_id = %s",
                                            [load.json().get("opening_stock_id")])}
    taken = sale_pieces(first) if first else []
    t.check(g, "the sale takes the 5 opening pieces and 2 of the bill's",
            sold.get("success") is True and len(taken) == 7 and opening_pieces <= set(taken), str(sold))
    t.check(g, "its cost of goods sold is 5 x 30,000 + 2 x 32,000 = 214,000",
            first and cost_of_sale(first) == 214000 and journal_cogs(first) == 214000,
            first and (cost_of_sale(first), journal_cogs(first)))
    t.check(g, "each typed serial is kept with its line and box, trimmed, and the item by its own name",
            t.q("SELECT i.item_name, n.piece, n.note FROM salesitems si JOIN items i USING (item_id) "
                "LEFT JOIN auto_serial_sale_notes n USING (sales_item_id) WHERE si.sales_invoice_id = %s "
                "ORDER BY n.piece", [first])
            == [(phone, 1, "IMEI 3567"), (phone, 3, "IMEI 3569")]
            and t.one("SELECT description FROM salesinvoices WHERE sales_invoice_id = %s", [first]) == "acceptance")

    # ── Selling at or below cost asks first ──────────────────────────────
    sales_before = last_sale()
    equal = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 2, "unit_price": 32000}]))
    less = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 1, "unit_price": 31999}]))
    t.check(g, "a line sold at the buying price of the pieces it would take asks before saving",
            equal.get("confirm") is True and f'"{phone}" is equal to the buying price' in equal.get("message", ""),
            str(equal))
    t.check(g, "a line sold below that buying price asks before saving",
            less.get("confirm") is True and f'"{phone}" is less than the buying price' in less.get("message", ""),
            str(less))
    t.check(g, "asking saves nothing", last_sale() == sales_before and in_stock(phone) == 8)

    # A linked expense raises the pieces' final cost above their buying price.
    t.exec("SELECT set_landed_cost_settings('{\"attach_enabled\": true}'::jsonb, 'sale screen test', 'final cost')")
    expense = t.add_party("Expense")
    voucher = t.payment(expense, 8000)["payment_id"]
    t.call_json("SELECT save_landed_cost_links(%s,%s,%s::jsonb,%s,%s,%s)",
                ["payment", voucher, json.dumps([{"target": "bill", "id": bill, "amount": 8000,
                                                  "share_method": "equal"}]),
                 t.user_id, "sale screen test", str(uuid4())])
    preview = t.call_json("SELECT auto_serial_sale_preview_json(%s::jsonb)",
                          [json.dumps([{"item_name": phone, "qty": 1, "unit_price": 1}])])
    final_cost = float(preview[0]["final_cost"])
    at_final = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 1, "unit_price": final_cost}]))
    under_final = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 1, "unit_price": 32001}]))
    t.check(g, "with linked expenses the question is asked against the final cost of the pieces",
            final_cost > 32001 and at_final.get("confirm") is True
            and "equal to the final cost" in at_final.get("message", "")
            and under_final.get("confirm") is True and "less than the final cost" in under_final.get("message", ""),
            f"{final_cost} {at_final} {under_final}")
    forced = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 1, "unit_price": 32001}], force=True))
    t.check(g, "answering yes saves the sale", forced.get("success") is True and in_stock(phone) == 7, str(forced))
    t.exec("SELECT set_landed_cost_settings('{\"attach_enabled\": false}'::jsonb, 'sale screen test', 'final cost')")

    # ── Refusals before anything is saved ───────────────────────────────
    sales_before = last_sale()
    for name, lines, words in (
        ("serials sent by a stale page", [{"item_name": phone, "qty": 1, "unit_price": 50000, "serials": ["X1"]}],
         "serial numbers are made by the system"),
        ("a quantity of zero", [{"item_name": phone, "qty": 0, "unit_price": 50000}], "Invalid Quantity"),
        ("a part quantity", [{"item_name": phone, "qty": 1.5, "unit_price": 50000}], "Invalid Quantity"),
        ("a price of zero", [{"item_name": phone, "qty": 1, "unit_price": 0}], "Invalid Price"),
        ("an unknown item", [{"item_name": "NO SUCH ITEM " + uuid4().hex[:6], "qty": 1, "unit_price": 9}], "Not exists"),
        ("a serial longer than 200 characters",
         [{"item_name": phone, "qty": 1, "unit_price": 50000, "notes": ["x" * 201]}], "at most 200 characters"),
        ("a serial that is not text", [{"item_name": phone, "qty": 1, "unit_price": 50000, "notes": [123]}],
         "Invalid request data"),
        ("serials not in a list", [{"item_name": phone, "qty": 1, "unit_price": 50000, "notes": "SN-1"}],
         "Invalid request data"),
        ("more serials than pieces", [{"item_name": phone, "qty": 1, "unit_price": 50000, "notes": ["A", "B"]}],
         "Invalid request data"),
        ("a serial typed twice", [{"item_name": phone, "qty": 1, "unit_price": 50000, "notes": ["SN-9"]},
                                  {"item_name": cover, "qty": 1, "unit_price": 900, "notes": ["sn-9"]}],
         'The serial "SN-9" is typed more than once on this sale.'),
        ("no lines", [], "Atlest one item"),
        ("more than is in stock", [{"item_name": phone, "qty": 50, "unit_price": 50000}],
         f'Only 7 of "{phone}" are in stock; this sale needs 50.'),
    ):
        answer = sell(owner, sale_body(buyer, lines))
        t.check(g, f"refused: {name}", refused(answer, words), str(answer))
    for name, payload, words in (
        ("a future date", sale_body(buyer, [{"item_name": phone, "qty": 1, "unit_price": 50000}], date="2999-01-01"),
         "future"),
        ("no customer", sale_body("", [{"item_name": phone, "qty": 1, "unit_price": 50000}]), "Party name is required"),
        ("an unknown customer", sale_body("NO SUCH CUSTOMER", [{"item_name": phone, "qty": 1, "unit_price": 50000}]),
         "Not exists"),
        ("the cash account on a credit sale",
         sale_body("Cash Sale", [{"item_name": phone, "qty": 1, "unit_price": 50000}]), "Cash accounts"),
        ("a bank payment on a cash sale",
         dict(sale_body("Cash Sale", [{"item_name": phone, "qty": 1, "unit_price": 50000}], kind="cash"),
              walk_in_payment={"method": "cash"}), "not available with automatic serials"),
    ):
        answer = sell(owner, payload)
        t.check(g, f"refused: {name}", refused(answer, words), str(answer))
    t.check(g, "no refused request saved a sale", last_sale() == sales_before and in_stock(phone) == 7)

    clerk = member("view_sale")
    viewer = member("view_sale", "create_sale", "update_sale", view_only=True)
    line = [{"item_name": case, "qty": 1, "unit_price": 1000}]
    t.check(g, "saving or changing a sale needs its right",
            refused(sell(clerk, sale_body(buyer, line)), "permission")
            and refused(sell(viewer, sale_body(buyer, line)), "permission")
            and refused(sell(clerk, sale_body(buyer, line, sale=first)), "permission")
            and last_sale() == sales_before and len(sale_pieces(first)) == 7)

    # ── A cash sale ─────────────────────────────────────────────────────
    # The linked expense is shared over all 15 pieces of the bill, so prices stay above each final cost.
    cash = sell(owner, sale_body("Cash Sale", [{"item_name": case, "qty": "1", "unit_price": "1000"}], kind="cash"))
    cash_sale = cash.get("sale_id")
    t.check(g, "a cash sale takes the cash account and a quantity sent as text",
            cash.get("success") is True and cash_sale
            and t.one("SELECT p.is_cash FROM salesinvoices s JOIN parties p ON p.party_id = s.customer_id "
                      "WHERE s.sales_invoice_id = %s", [cash_sale]) is True and in_stock(case) == 1, str(cash))

    # ── Reopening ───────────────────────────────────────────────────────
    shown = reopen(owner, first)
    t.check(g, "a reopened sale has item, quantity, price and the typed serials in their boxes, and no serial",
            shown.get("sales_invoice_id") == first and shown.get("description") == "acceptance"
            and shown.get("items") == [{"item_name": phone, "qty": 7, "unit_price": 40000.0,
                                        "notes": ["IMEI 3567", "", "IMEI 3569"]}]
            and shown.get("walk_in_payments") == [], str(shown)[:400])
    neighbours = [reopen(owner, first, "next"), reopen(owner, cash_sale, "previous"), reopen(owner, "", "previous")]
    t.check(g, "the previous, next and last sales come without serials too",
            all(isinstance(n, dict) and n.get("items") and all(sorted(row) == ["item_name", "notes", "qty", "unit_price"]
                                                               for row in n["items"]) for n in neighbours),
            str(neighbours)[:400])

    # ── Changing a sale ─────────────────────────────────────────────────
    before = sale_pieces(first)
    raised = sell(owner, sale_body(buyer.lower(), [{"item_name": phone, "qty": 8, "unit_price": 41000,
                                                    "notes": ["", "IMEI 3568"]}], sale=first, description="changed"))
    after = sale_pieces(first)
    t.check(g, "raising a quantity keeps the pieces already sold and adds the oldest in stock",
            raised.get("success") is True and len(after) == 8 and set(before) <= set(after)
            and cost_of_sale(first) == 214000 + 32000
            and t.one("SELECT party_name FROM salesinvoices s JOIN parties p ON p.party_id = s.customer_id "
                      "WHERE s.sales_invoice_id = %s", [first]) == buyer, f"{raised} {cost_of_sale(first)}")
    t.check(g, "the change keeps its typed serials as sent, and its description",
            t.q("SELECT n.piece, n.note FROM salesitems si JOIN auto_serial_sale_notes n USING (sales_item_id) "
                "WHERE si.sales_invoice_id = %s", [first]) == [(2, "IMEI 3568")]
            and t.one("SELECT description FROM salesinvoices WHERE sales_invoice_id = %s", [first]) == "changed")
    lowered = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 6, "unit_price": 41000}], sale=first,
                                    description="changed"))
    t.check(g, "lowering a quantity gives back the pieces picked last, and cleared serials are dropped",
            lowered.get("success") is True and sale_pieces(first) == after[:6]
            and cost_of_sale(first) == 5 * 30000 + 32000 and journal_cogs(first) == 5 * 30000 + 32000
            and t.one("SELECT count(*) FROM auto_serial_sale_notes n JOIN salesitems si USING (sales_item_id) "
                      "WHERE si.sales_invoice_id = %s", [first]) == 0, f"{lowered} {cost_of_sale(first)}")
    beyond = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 50, "unit_price": 41000}], sale=first))
    t.check(g, "a change beyond the stock is refused in quantities and leaves the sale as it was",
            refused(beyond, f'of "{phone}"') and "this sale needs 50" in beyond.get("message", "")
            and sale_pieces(first) == after[:6], str(beyond))
    cash_changed = sell(owner, sale_body("Cash Sale", [{"item_name": case, "qty": 1, "unit_price": 1200}],
                                         sale=cash_sale, kind="cash"))
    t.check(g, "a cash sale is changed with the cash account",
            cash_changed.get("success") is True
            and float(t.one("SELECT total_amount FROM salesinvoices WHERE sales_invoice_id = %s", [cash_sale])) == 1200,
            str(cash_changed))

    # ── Deleting ────────────────────────────────────────────────────────
    gone = sell(owner, sale_body("Cash Sale", [], sale=cash_sale, action="delete", kind="cash"))
    t.check(g, "a sale is deleted by its number and its pieces go back to stock",
            gone.get("success") is True and in_stock(case) == 2
            and t.one("SELECT count(*) FROM salesinvoices WHERE sales_invoice_id = %s", [cash_sale]) == 0, str(gone))
    check_notes(t, g, lambda price, sale, notes, action: sell(owner, {**sale_body(
        buyer, [{"item_name": case, "qty": 1, "unit_price": price}], sale=sale, action=action), "pdf_notes": notes}),
                lambda sale: reopen(owner, sale), 1200)
    returned = t.one("SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
                     [buyer, json.dumps([{"invoice_id": first, "item_name": phone, "qty": 1}]), t.user_id])
    blocked = sell(owner, sale_body(buyer, [], sale=first, action="delete"))
    changed_after_return = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 6, "unit_price": 42000}],
                                                 sale=first))
    t.check(g, "a sale with a customer return can be neither deleted nor changed, and says so without a serial",
            returned and refused(blocked, "has been through a customer return")
            and refused(changed_after_return, "has been through a customer return")
            and not GENERATED.search(json.dumps([blocked, changed_after_return]).encode())
            and t.one("SELECT count(*) FROM salesinvoices WHERE sales_invoice_id = %s", [first]) == 1,
            f"{blocked} {changed_after_return}")

    if t.has_function("sale_invoice_has_returns"):
        as_saved = [{"item_name": name, "qty": qty, "unit_price": float(price), "notes": notes or []}
                    for name, qty, price, notes in t.q(
                        "SELECT i.item_name, si.quantity, si.unit_price, (SELECT array_agg(n.note ORDER BY n.piece) "
                        "FROM auto_serial_sale_notes n WHERE n.sales_item_id = si.sales_item_id) FROM salesitems si "
                        "JOIN items i USING (item_id) WHERE si.sales_invoice_id = %s ORDER BY si.sales_item_id", [first])]
        saved_on = t.one("SELECT invoice_date::text FROM salesinvoices WHERE sales_invoice_id = %s", [first])
        noted = sell(owner, sale_body(buyer, as_saved, sale=first, date=saved_on, description="one came back"))
        t.check(g, "the note of that sale can still be changed", noted.get("success") is True
                and t.one("SELECT description FROM salesinvoices WHERE sales_invoice_id = %s", [first]) == "one came back",
                str(noted))
        # The returned piece leaves again on another sale, which is free to change.
        next_sale = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": in_stock(phone), "unit_price": 43000}]))
        next_number = last_sale()
        changed = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 1, "unit_price": 43500}], sale=next_number))
        t.check(g, "a sale of a piece returned before it can be changed and deleted",
                next_sale.get("success") is True and changed.get("success") is True
                and sell(owner, sale_body(buyer, [], sale=next_number, action="delete")).get("success") is True,
                f"{next_sale} {changed}")
        t.exec("SELECT delete_sale_return(%s)", [returned])
        freed = sell(owner, sale_body(buyer, as_saved, sale=first, date=saved_on))
        t.check(g, "once the return is undone, the sale can be changed again", freed.get("success") is True, str(freed))
        returned = t.one("SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
                         [buyer, json.dumps([{"invoice_id": first, "item_name": phone, "qty": 1}]), t.user_id])

    # ── The serial lookups are not offered ─────────────────────────────
    piece = before[0]
    lookup = kept(owner.get(f"/sale/lookup/{piece}/")).json()
    bulk = post(owner, "/sale/bulk-lookup/", {"raw": piece}).json()
    t.check(g, "the serial lookups answer that the company enters no serials",
            refused(lookup, "does not enter serial numbers") and refused(bulk, "does not enter serial numbers"),
            f"{lookup} {bulk}")

    # ── Two users selling the last pieces at once ───────────────────────
    racers = [member(superuser=True), member(superuser=True)]
    start = threading.Barrier(len(racers))
    answers = [None] * len(racers)

    def race(index):
        try:
            start.wait(timeout=30)
            answers[index] = racers[index].post(SALE, json.dumps(sale_body(buyer, [{"item_name": cover, "qty": 3,
                                                                                     "unit_price": 2000}])),
                                                content_type="application/json").json()
        finally:
            connection.close()

    threads = [threading.Thread(target=race, args=(index,)) for index in range(len(racers))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    wins = [a for a in answers if a and a.get("success") is True]
    losses = [a for a in answers if a and a.get("success") is False]
    t.check(g, "two users selling the last 3 pieces at once: one sale is saved, the other is refused in quantities",
            len(wins) == 1 and len(losses) == 1 and f'Only 0 of "{cover}" are in stock' in losses[0].get("message", "")
            and in_stock(cover) == 0 and not GENERATED.search(json.dumps(answers).encode()), str(answers))
    bodies.extend((SALE, json.dumps(a).encode()) for a in answers if a)

    # ── One press of Save ────────────────────────────────────────────────
    # Nothing about a line of item and quantity tells the second press from a second sale: its key does.
    if (ROOT / "financee/save_once.py").is_file():
        post(owner, PURCHASE, {"party_name": vendor, "purchase_date": "2025-12-10", "action": "submit",
                               "purchase_type": "credit", "description": "",
                               "items": [{"item_name": case, "qty": 6, "unit_price": 100}]})
        before, body = in_stock(case), json.dumps(
            sale_body(buyer, [{"item_name": case, "qty": 2, "unit_price": 150}], force=True))
        twice = [kept(owner.post(SALE, body, content_type="application/json", headers={"X-Save-Key": "a" * 32})).json()
                 for _ in range(2)]
        t.check(g, "a sale sent twice by one press is saved once and answered twice",
                twice[0].get("success") is True and twice[0] == twice[1] and in_stock(case) == before - 2, str(twice))
        kept(owner.post(SALE, body, content_type="application/json", headers={"X-Save-Key": "b" * 32}))
        t.check(g, "a second sale just like it is saved too", in_stock(case) == before - 4)

    # ── A refusal in the user's language ────────────────────────────────
    owner.cookies[django_settings.LANGUAGE_COOKIE_NAME] = "ur"
    urdu = sell(owner, sale_body(buyer, [{"item_name": phone, "qty": 50, "unit_price": 50000}]))
    owner.cookies[django_settings.LANGUAGE_COOKIE_NAME] = "en"
    t.check(g, "a refusal with values reaches an Urdu user in Urdu, with the item and the quantities",
            urdu.get("success") is False and phone in urdu.get("message", "") and "50" in urdu.get("message", "")
            and "in stock" not in urdu.get("message", ""), str(urdu))

    # ── No response to the company carries a serial ──────────────────────
    leaked = [path for path, body in bodies if GENERATED.search(body)]
    t.check(g, "no response to the company carries a generated serial", not leaked and len(bodies) > 40,
            f"{leaked} of {len(bodies)}")

    # ── A company without the option is as it was ────────────────────────
    other = Company.objects.get(schema_name=other_schema)
    saved_features = other.disabled_features
    Company.objects.filter(pk=other.pk).update(disabled_features=[])
    try:
        others = member(superuser=True, on=other)
        page = others.get(SALE)
        t.check(g, "the sale screen of a company without the option has its serial entry and no item lines",
                page.status_code == 200 and tagged(page.content) is None and b"auto_serial" not in page.content
                and b"auto-serial" not in page.content and b"Bulk Paste Serials" in page.content)
        serial = f"AUTOSALE-{uuid4().hex[:10].upper()}"
        other_item = t.one(f'SELECT item_name FROM "{other_schema}".items ORDER BY item_id LIMIT 1')
        other_vendor = t.one(f'SELECT party_name FROM "{other_schema}".parties '
                             "WHERE party_type = 'Vendor' AND NOT COALESCE(is_cash, false) ORDER BY party_id LIMIT 1")
        other_customer = t.one(f'SELECT party_name FROM "{other_schema}".parties '
                               "WHERE party_type = 'Customer' AND NOT COALESCE(is_cash, false) ORDER BY party_id LIMIT 1")
        others.post(PURCHASE, json.dumps({"party_name": other_vendor, "purchase_date": SALE_DATE, "action": "submit",
                                          "purchase_type": "credit", "description": "", "items": [{
                                              "item_name": other_item, "qty": 1, "unit_price": 10,
                                              "serials": [{"serial": serial, "comment": "All Ok"}]}]}),
                    content_type="application/json")
        other_bill = t.one(f'SELECT i.purchase_invoice_id FROM "{other_schema}".purchaseunits u '
                           f'JOIN "{other_schema}".purchaseitems i USING (purchase_item_id) WHERE u.serial_number = %s',
                           [serial])
        found = others.get(f"/sale/lookup/{serial}/").json()
        answer = others.post(SALE, json.dumps(sale_body(other_customer, [{
            "item_name": other_item, "qty": 1, "unit_price": 20, "serials": [serial]}])),
            content_type="application/json").json()
        other_sale = answer.get("sale_id")
        shown = others.get(REOPEN, {"action": "current", "current_id": other_sale}).json() if other_sale else {}
        t.check(g, "a company without the option still looks up, sells and reopens by serial",
                other_bill and found.get("success") is True and found.get("item_name") == other_item
                and answer.get("success") is True and shown["items"][0]["serials"] == [serial],
                f"{found} {answer} {str(shown)[:200]}")
        if other_sale:
            others.post(SALE, json.dumps(sale_body(other_customer, [], sale=other_sale, action="delete")),
                        content_type="application/json")
        if other_bill:
            others.post(PURCHASE, json.dumps({"action": "delete", "purchase_id": other_bill, "party_name": other_vendor,
                                              "purchase_date": SALE_DATE, "items": []}), content_type="application/json")
        t.check(g, "the other company's sale and bill are removed again",
                t.one(f'SELECT count(*) FROM "{other_schema}".purchaseunits WHERE serial_number = %s', [serial]) == 0)
    finally:
        Company.objects.filter(pk=other.pk).update(disabled_features=saved_features)

    t.assert_tb(g, "the automatic serials sale screen")
    t.no_empty_journals(g, "automatic serials sale screen")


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
    others = [schema for schema, _ in discover_tenants(conn)]
    name = f"Auto Serials Sale {RUN_TAG}"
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
        assert company.name.startswith("Auto Serials Sale ")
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
