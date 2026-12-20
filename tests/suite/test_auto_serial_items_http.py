#!/usr/bin/env python3
"""Items kept by quantity through the Django runtime: the item pages, purchase bills and opening stock.

A company of its own, provisioned for this module and dropped at the end, keeps its phones by serial
number and its accessories by quantity. The choice is made on the item pages and stays once the item
is bought. One bill and one opening stock load carry both kinds of line: the lines with serials are
saved as typed, the lines by quantity get a serial number for every piece, and no answer to the
company carries one of those numbers. Shipping per piece reaches both kinds. The pages and answers of
a company without the option are what they always were.
"""

import json
import re

from _auto_serial_items import (GENERATED, OPENING, PURCHASE, REOPEN_BILL, Screens, counted, main, phones)

GROUP = "items kept by quantity: items, purchases, opening stock"
ADD_ITEM = "/items/add-new-item/"
UPDATE_ITEM = "/items/update-item/"
ITEMS_PAGE = "/items/items-dash/"
ITEMS_LIST = "/items/items-list/"
STOCK_KEPT = "/items/stock-kept/"
AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
# Every name of the option, as a file, a tag, a class or a script object.
MARK = re.compile(rb"auto[-_ ]?serial[-_ ]?item", re.IGNORECASE)


def run(t, other_schema):
    from django.contrib.auth import get_user_model
    from django.utils import translation
    from tenancy.models import Company
    from auto_serial_items.state import worded

    g = GROUP
    s = Screens(t, g)
    owner = s.member(superuser=True)
    vendor = t.add_party("Vendor", name="ASI HTTP VENDOR")
    customer = t.add_party("Customer", name="ASI HTTP CUSTOMER")

    def tagged(page):
        found = re.search(rb'<script id="auto-serial-items-data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else None

    def kind(item):
        return t.one("SELECT auto_serial_items_by_quantity(%s)", [t.item_id(item)])

    def add(session, name, **fields):
        return s.post_form(session, ADD_ITEM, dict({"item_name": name, "sale_price": "100", "storage": "",
                                                    "item_code": "", "category": "", "brand": ""}, **fields)).json()

    def update(session, name, **fields):
        body = {"item_id": str(t.item_id(name)), "item_name": name, "sale_price": "100", "storage": "",
                "item_code": "", "category": "", "brand": ""}
        body.update(fields)
        return s.post_form(session, UPDATE_ITEM, body, **AJAX).json()

    def send(session, payload):
        return s.post_json(session, PURCHASE, payload)

    def reopen(session, bill, action="current"):
        return s.get_json(session, REOPEN_BILL, {"action": action, "current_id": bill})

    def line_of(shown, item):
        return next((line for line in shown.get("items") or [] if line.get("item_name") == item), None)

    # ── The item pages ──────────────────────────────────────────────────
    page = s.get(owner, ITEMS_PAGE)
    t.check(g, "the items page offers the choice in both of its forms",
            page.status_code == 200 and page.content.count(b'name="stock_kept"') == 4
            and b'data-auto-serial-items-choice="add"' in page.content
            and b'data-auto-serial-items-choice="update"' in page.content
            and b"By serial number" in page.content and b"By quantity" in page.content
            and re.search(rb"js/auto_serial_items_choice(\.[0-9a-f]+)?\.js", page.content),
            page.content.count(b'name="stock_kept"'))
    for path in (ADD_ITEM, UPDATE_ITEM):
        page = s.get(owner, path)
        t.check(g, f"the page {path} offers the choice, by serial number first",
                page.status_code == 200 and page.content.count(b'name="stock_kept"') == 2
                and re.search(rb'value="serial" checked', page.content)
                and not re.search(rb'value="quantity" checked', page.content), page.status_code)

    made = [add(owner, "ASI PHONE", stock_kept="serial"), add(owner, "ASI CABLE", stock_kept="quantity"),
            add(owner, "ASI CASE", stock_kept="quantity"), add(owner, "ASI TABLET")]
    t.check(g, "a new item is kept the way its form says, and by serial number when the form says nothing",
            all(answer.get("status") == "success" for answer in made)
            and [kind(name) for name in ("ASI PHONE", "ASI CABLE", "ASI CASE", "ASI TABLET")] == [False, True, True, False],
            str(made))
    t.check(g, "a choice that is neither is left out, not guessed",
            add(owner, "ASI ODD", stock_kept="both").get("status") == "success" and kind("ASI ODD") is False)

    changed = [update(owner, "ASI CASE", stock_kept="serial"), kind("ASI CASE"),
               update(owner, "ASI CASE", stock_kept="quantity"), kind("ASI CASE"),
               update(owner, "ASI CASE", brand="ACME"), kind("ASI CASE")]
    t.check(g, "the choice is changed on the update form, and a form without it leaves it alone",
            changed[0].get("status") == "success" and changed[1] is False and changed[3] is True
            and changed[4].get("status") == "success" and changed[5] is True
            and t.one("SELECT brand FROM items WHERE item_name = 'ASI CASE'") == "ACME", str(changed))

    state = s.get_json(owner, STOCK_KEPT, {"id": t.item_id("ASI CABLE")})
    t.check(g, "the update form reads an item's choice",
            state == {"enabled": True, "by_quantity": True, "bought": False}, str(state))
    t.check(g, "an unknown item has no choice to read",
            s.get(owner, STOCK_KEPT, {"id": "999999"}).status_code == 404
            and s.get(owner, STOCK_KEPT, {"id": "x"}).status_code == 404)
    listed = {item["item_name"]: item.get("stock_kept") for item in s.get_json(owner, ITEMS_LIST)["items"]}
    t.check(g, "the list of items says how each one's stock is kept",
            listed.get("ASI PHONE") == "serial" and listed.get("ASI CABLE") == "quantity"
            and listed.get("ASI CASE") == "quantity", str(listed))

    reader = s.member("view_item")
    viewer = s.member("view_item", "update_item", "create_item", view_only=True)
    t.check(g, "changing the choice needs the right to update items",
            update(reader, "ASI CASE", stock_kept="serial").get("status") == "error"
            and update(viewer, "ASI CASE", stock_kept="serial").get("status") == "error" and kind("ASI CASE") is True)
    stranger = s.member()
    t.check(g, "reading the choice needs the right to see items",
            s.get(stranger, STOCK_KEPT, {"id": t.item_id("ASI CABLE")}).status_code in (302, 403, 404))

    # ── The purchase screen ─────────────────────────────────────────────
    page = s.get(owner, PURCHASE)
    data = tagged(page.content)
    t.check(g, "the purchase screen loads the lines by quantity for the company",
            page.status_code == 200 and data and data["screen"] == "purchase"
            and re.search(rb"js/auto_serial_items(\.[0-9a-f]+)?\.js", page.content)
            and re.search(rb"css/auto_serial_items(\.[0-9a-f]+)?\.css", page.content)
            and {item["item_name"]: item["in_stock"] for item in data["items"]} == {"ASI CABLE": 0, "ASI CASE": 0}
            and b"auto-serials-data" not in page.content, str(data)[:300])

    # ── A bill with both kinds of line ──────────────────────────────────
    sent = send(owner, s.bill_body(vendor, [phones("ASI PHONE", 30000, ["PH-1", "PH-2", "PH-3"]),
                                            counted("asi cable", 50, 300), counted("ASI CASE", "20", "50.5")],
                                   description="both kinds"))
    first = s.last_bill()
    cable = s.bill_pieces(first, "ASI CABLE")
    t.check(g, "one bill takes phones with their serials and accessories by quantity",
            sent.get("success") is True and s.bill_pieces(first, "ASI PHONE") == ["PH-1", "PH-2", "PH-3"]
            and len(cable) == 50 and len(s.bill_pieces(first, "ASI CASE")) == 20
            and all(re.fullmatch(r"AS-\d{10}", piece) for piece in cable + s.bill_pieces(first, "ASI CASE"))
            and len(set(cable)) == 50, f"{sent} {len(cable)}")
    posted = t.one("SELECT sum(l.debit) FROM purchaseinvoices b JOIN journallines l ON l.journal_id = b.journal_id "
                   "WHERE b.purchase_invoice_id = %s", [first])
    t.check(g, "the bill posts its total, 3 x 30,000 + 50 x 300 + 20 x 50.50",
            float(posted or 0) == 106010.0 and float(t.one(
                "SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [first])) == 106010.0,
            str(posted))
    t.check(g, "an item typed in other letters is the existing item, not a new one",
            t.one("SELECT count(*) FROM items WHERE upper(item_name) = 'ASI CABLE'") == 1)

    shown = reopen(owner, first)
    t.check(g, "the reopened bill shows the phones with their serials and the accessories as a quantity",
            shown.get("purchase_invoice_id") == first
            and [serial["serial"] for serial in line_of(shown, "ASI PHONE")["serials"]] == ["PH-1", "PH-2", "PH-3"]
            and "by_quantity" not in line_of(shown, "ASI PHONE")
            and line_of(shown, "ASI CABLE") == {"item_name": "ASI CABLE", "qty": 50, "unit_price": line_of(
                shown, "ASI CABLE")["unit_price"], "serials": [], "by_quantity": True}
            and float(line_of(shown, "ASI CABLE")["unit_price"]) == 300.0
            and line_of(shown, "ASI CASE")["qty"] == 20, str(shown)[:500])
    state = s.get_json(owner, STOCK_KEPT, {"id": t.item_id("ASI CABLE")})
    locked = update(owner, "ASI CABLE", stock_kept="serial", brand="CHANGED")
    with translation.override("ur"):
        other_words = worded('"ASI CABLE" has already been bought, so how its stock is kept can no longer be changed.')
    t.check(g, "once an item is bought its choice stays, and the refused form saves nothing",
            state.get("bought") is True and locked.get("status") == "error"
            and locked.get("message") == '"ASI CABLE" has already been bought, so how its stock is kept can no longer be changed.'
            and kind("ASI CABLE") is True and t.one("SELECT brand FROM items WHERE item_name = 'ASI CABLE'") != "CHANGED"
            and update(owner, "ASI PHONE", stock_kept="quantity").get("status") == "error" and kind("ASI PHONE") is False,
            f"{state} {locked}")
    t.check(g, "the refusal has its words in the catalogues", "ASI CABLE" in (other_words or ""), str(other_words))
    t.check(g, "a bought item is still updated by a form that leaves its choice alone",
            update(owner, "ASI CABLE", brand="GOOD").get("status") == "success"
            and update(owner, "ASI CABLE", brand="GOOD", stock_kept="quantity").get("status") == "success"
            and t.one("SELECT brand FROM items WHERE item_name = 'ASI CABLE'") == "GOOD")
    page = s.get(owner, UPDATE_ITEM, {"search_name": "ASI CABLE"})
    t.check(g, "the update page of a bought item shows its choice, locked",
            page.status_code == 200 and re.search(rb'value="quantity" checked disabled', page.content)
            and b"can no longer be changed" in page.content, page.status_code)

    # ── Changing the bill ───────────────────────────────────────────────
    same = send(owner, s.bill_body(vendor, [phones("ASI PHONE", 30000, ["PH-1", "PH-2", "PH-3"]),
                                            counted("ASI CABLE", 50, 300), counted("ASI CASE", 20, 50.5)],
                                   bill=first, description="both kinds"))
    t.check(g, "saving the bill again as it is changes none of its pieces",
            same.get("success") is True and s.bill_pieces(first, "ASI CABLE") == cable, str(same))
    more = send(owner, s.bill_body(vendor, [phones("ASI PHONE", 30000, ["PH-1", "PH-2", "PH-3", "PH-4"]),
                                            counted("ASI CABLE", 60, 310), counted("ASI CASE", 20, 50.5)],
                                   bill=first, description="both kinds"))
    after = s.bill_pieces(first, "ASI CABLE")
    t.check(g, "raising a quantity keeps the bill's pieces and adds new ones, beside a new phone",
            more.get("success") is True and len(after) == 60 and set(cable) <= set(after)
            and s.bill_pieces(first, "ASI PHONE") == ["PH-1", "PH-2", "PH-3", "PH-4"]
            and float(t.one("SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [first]))
            == 4 * 30000 + 60 * 310 + 20 * 50.5, f"{more} {len(after)}")
    fewer = send(owner, s.bill_body(vendor, [phones("ASI PHONE", 30000, ["PH-1", "PH-2", "PH-3", "PH-4"]),
                                             counted("ASI CABLE", 40, 310), counted("ASI CASE", 20, 50.5)],
                                    bill=first, description="both kinds"))
    kept = s.bill_pieces(first, "ASI CABLE")
    t.check(g, "lowering a quantity lets go of pieces and keeps the rest",
            fewer.get("success") is True and len(kept) == 40 and set(kept) <= set(after), f"{fewer} {len(kept)}")

    # ── Refusals before anything is saved ───────────────────────────────
    bills_before = s.last_bill()
    pieces_before = t.one("SELECT count(*) FROM purchaseunits")
    for name, lines, words in (
        ("serials sent on a line by quantity",
         [dict(counted("ASI CABLE", 1, 10), serials=[{"serial": "X-1", "comment": ""}])], "is kept by quantity"),
        ("a quantity of zero", [counted("ASI CABLE", 0, 10)], "whole quantity from 1 to 10,000"),
        ("a part quantity", [counted("ASI CABLE", 2.5, 10)], "whole quantity from 1 to 10,000"),
        ("a quantity that is not a number", [counted("ASI CABLE", "two", 10)], "whole quantity from 1 to 10,000"),
        ("a quantity of true", [counted("ASI CABLE", True, 10)], "whole quantity from 1 to 10,000"),
        ("more than 10,000 of one item", [counted("ASI CABLE", 10001, 10)], "whole quantity from 1 to 10,000"),
        ("a price of zero", [counted("ASI CABLE", 1, 0)], "Invalid Price"),
        ("a price below zero", [counted("ASI CABLE", 1, -5)], "price of zero or more"),
        ("a price that is not a number", [counted("ASI CABLE", 1, "NaN")], "price"),
        ("a phone without its serials", [{"item_name": "ASI PHONE", "qty": 2, "unit_price": 10, "serials": []}],
         '"ASI PHONE" is kept by serial number: enter its serial numbers.'),
        ("a phone sent as a quantity alone", [{"item_name": "asi phone", "qty": 2, "unit_price": 10}],
         '"ASI PHONE" is kept by serial number: enter its serial numbers.'),
        ("a phone with a serial of the system's look", [phones("ASI PHONE", 10, ["as-0000000001"])],
         "cannot be AS- and ten digits"),
        ("a phone with a piece of an accessory", [phones("ASI PHONE", 10, [kept[0]])], "cannot be AS- and ten digits"),
    ):
        answer = send(owner, s.bill_body(vendor, lines))
        t.check(g, f"refused: {name}", answer.get("success") is False and words in (answer.get("message") or ""),
                str(answer))
    t.check(g, "no refused request saved a bill or a piece",
            s.last_bill() == bills_before and t.one("SELECT count(*) FROM purchaseunits") == pieces_before)
    checked = s.post_json(owner, "/purchase/check-serials/", {"serials": ["AS-0000000001", "PH-NEW", "PH-1"]})
    t.check(g, "the serial check looks up no number of the system's look, and answers for the others",
            set(checked.get("results") or {}) == {"PH-NEW", "PH-1"} and checked["results"]["PH-NEW"]["status"] == "ok"
            and checked["results"]["PH-1"]["status"] == "in_stock", str(checked))

    clerk = s.member("view_purchase")
    t.check(g, "saving a bill by quantity needs the purchase right",
            "permission" in (send(clerk, s.bill_body(vendor, [counted("ASI CABLE", 1, 10)])).get("message") or "")
            and s.last_bill() == bills_before)

    # ── Pieces that are sold hold the bill ──────────────────────────────
    customer_id = t.party_id(customer)
    t.exec("SELECT create_sale(%s, '2025-12-12', auto_serial_items_sale_lines(%s::jsonb), %s)",
           [customer_id, json.dumps([{"item_name": "ASI CABLE", "qty": 5, "unit_price": 500}]), t.user_id])
    gone = send(owner, s.bill_body(vendor, [], bill=first, action="delete"))
    t.check(g, "a bill whose accessories are sold is not deleted, and the refusal counts them",
            gone.get("success") is False and gone.get("message") == "This bill cannot be deleted: 5 of its pieces "
            "are already sold, returned or held on a draft."
            and not GENERATED.search(json.dumps(gone).encode()), str(gone))
    low = send(owner, s.bill_body(vendor, [phones("ASI PHONE", 30000, ["PH-1", "PH-2", "PH-3", "PH-4"]),
                                           counted("ASI CABLE", 4, 310), counted("ASI CASE", 20, 50.5)], bill=first))
    t.check(g, "its quantity cannot go below what is sold",
            low.get("success") is False
            and low.get("message") == '5 of "ASI CABLE" on this bill are already sold, returned or held on a draft, '
                                      'so its quantity cannot go below 5.' and len(s.bill_pieces(first, "ASI CABLE")) == 40,
            str(low))
    t.exec("SELECT create_sale(%s, '2025-12-12', %s::jsonb, %s)",
           [customer_id, json.dumps([{"item_name": "ASI PHONE", "qty": 1, "unit_price": 40000, "serials": ["PH-2"]}]),
            t.user_id])
    gone = send(owner, s.bill_body(vendor, [], bill=first, action="delete"))
    t.check(g, "with a phone sold too, the refusal names the phone and counts the accessories",
            gone.get("success") is False and "PH-2" in gone.get("message", "")
            and "Pieces kept by quantity already sold, returned or held on a draft: 5." in gone.get("message", "")
            and not GENERATED.search(json.dumps(gone).encode()), str(gone))
    down = send(owner, s.bill_body(vendor, [phones("ASI PHONE", 30000, ["PH-1", "PH-2", "PH-3", "PH-4"]),
                                            counted("ASI CABLE", 5, 310), counted("ASI CASE", 20, 50.5)], bill=first))
    sold_now = set(s.sale_pieces(t.one("SELECT min(sales_invoice_id) FROM salesinvoices"), "ASI CABLE"))
    t.check(g, "the quantity can come down to what is sold, and the sold pieces stay on the bill",
            down.get("success") is True and set(s.bill_pieces(first, "ASI CABLE")) == sold_now and len(sold_now) == 5,
            f"{down} {len(sold_now)}")

    second = send(owner, s.bill_body(vendor, [counted("ASI CASE", 3, 60)]))
    second_id = s.last_bill()
    removed = send(owner, s.bill_body(vendor, [], bill=second_id, action="delete"))
    t.check(g, "a bill by quantity alone is saved, and deleted while nothing of it is sold",
            second.get("success") is True and second_id != first and removed.get("success") is True
            and t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = %s", [second_id]) == 0,
            f"{second} {removed}")
    cash = send(owner, s.bill_body("Cash Purchase", [counted("ASI CASE", 2, 45)], kind="cash"))
    t.check(g, "a cash bill takes a line by quantity", cash.get("success") is True and s.in_stock("ASI CASE") == 22,
            str(cash))
    neighbours = [reopen(owner, first, "next"), reopen(owner, s.last_bill(), "previous")]
    t.check(g, "the previous and next bills come shaped the same way",
            all(isinstance(n, dict) and all(line.get("by_quantity") or line["item_name"] == "ASI PHONE"
                                             for line in n.get("items") or []) for n in neighbours), str(neighbours)[:300])
    page = s.get(owner, PURCHASE)
    t.check(g, "the purchase screen now knows what is in stock",
            {item["item_name"]: item["in_stock"] for item in tagged(page.content)["items"]}
            == {"ASI CABLE": 0, "ASI CASE": 22}, str(tagged(page.content))[:200])

    # ── Shipping per piece on both kinds of line ────────────────────────
    shipped = send(owner, s.bill_body(vendor, [phones("ASI TABLET", 20000, ["TB-1", "TB-2"], shipping="100"),
                                               counted("ASI CABLE", 10, 300, shipping="2.5")],
                                      shipping={"paid_from": {"kind": "cash"}}))
    ship_bill = s.last_bill()
    amounts = t.q("SELECT u.serial_number::text, l.amount::float FROM landed_cost_links l "
                  "JOIN purchaseunits u ON u.unit_id = l.unit_id JOIN purchaseitems pi USING (purchase_item_id) "
                  "WHERE l.source = 'bill' AND pi.purchase_invoice_id = %s", [ship_bill]) if shipped.get("success") else []
    t.check(g, "shipping per piece is saved for the phones' serials and for every piece of a quantity",
            shipped.get("success") is True and len(amounts) == 12
            and sorted(amount for serial, amount in amounts if serial.startswith("TB-")) == [100.0, 100.0]
            and {amount for serial, amount in amounts if serial.startswith("AS-")} == {2.5}
            and not GENERATED.search(json.dumps(shipped).encode()), f"{shipped} {amounts[:3]}")
    saved = s.get_json(owner, f"/landed-cost/lookup/bill-shipping/{ship_bill}/").get("saved") or {}
    t.check(g, "the saved shipping comes back by serial for the phones and by line for the quantity",
            saved.get("rates") == {"TB-1": saved.get("rates", {}).get("TB-1"), "TB-2": saved.get("rates", {}).get("TB-2")}
            and float(saved["rates"]["TB-1"]) == 100.0
            and [rate and (rate["item_name"], float(rate["rate"])) for rate in saved.get("line_rates") or []]
            == [None, ("ASI CABLE", 2.5)] and float(saved.get("total") or 0) == 225.0, str(saved)[:400])
    panel = s.get_json(owner, f"/landed-cost/lookup/bill-cost/{ship_bill}/")
    rows = panel.get("serials") or []
    t.check(g, "the bill's linked expenses show each phone and the quantity as one row",
            panel.get("ok") is True and [row.get("serial") for row in rows] == ["TB-1", "TB-2", "Each of 10"]
            and rows[2].get("item_name") == "ASI CABLE" and float(rows[2]["purchase_cost"]) == 300.0
            and float(rows[2]["expenses"]) == 2.5 and float(rows[2]["final_cost"]) == 302.5
            and rows[2].get("state") == "10 in stock" and float(panel.get("expense_total") or 0) == 225.0
            and float(panel.get("final_total") or 0) == 2 * 20000 + 10 * 300 + 225, str(panel)[:600])
    reshipped = send(owner, s.bill_body(vendor, [phones("ASI TABLET", 20000, ["TB-1", "TB-2"], shipping="100"),
                                                 counted("ASI CABLE", 12, 300, shipping="3")],
                                        bill=ship_bill, shipping={"paid_from": {"kind": "cash"}}))
    saved = s.get_json(owner, f"/landed-cost/lookup/bill-shipping/{ship_bill}/").get("saved") or {}
    t.check(g, "a changed quantity and rate carry the shipping to every piece of the line",
            reshipped.get("success") is True and float(saved.get("total") or 0) == 236.0
            and len(s.bill_pieces(ship_bill, "ASI CABLE")) == 12, f"{reshipped} {str(saved)[:200]}")

    # ── Opening stock ───────────────────────────────────────────────────
    page = s.get(owner, OPENING)
    data = tagged(page.content)
    t.check(g, "the opening stock screen loads the lines by quantity for the company",
            page.status_code == 200 and data and data["screen"] == "opening"
            and b"auto-serials-data" not in page.content, str(data)[:200])
    load = s.post_json(owner, "/opening-stock/api/create/", {
        "as_of_date": "2025-11-30", "vendor_name": "", "notes": "both kinds",
        "items": [{"item_name": "ASI PHONE", "unit_price": 25000, "serials": [{"serial": "OP-1", "comment": ""},
                                                                              {"serial": "OP-2", "comment": ""}]},
                  {"item_name": "ASI CASE", "unit_price": 0, "qty": 30}]})
    load_id = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE is_opening")
    t.check(g, "an opening stock load takes both kinds of line, a quantity at a cost of zero too",
            load.get("status") == "success" and s.bill_pieces(load_id, "ASI PHONE") == ["OP-1", "OP-2"]
            and len(s.bill_pieces(load_id, "ASI CASE")) == 30 and s.in_stock("ASI CASE") == 52
            and not GENERATED.search(json.dumps(load).encode()), str(load)[:300])
    details = s.get_json(owner, "/opening-stock/api/details/", {"id": load_id})
    case_line = line_of(details, "ASI CASE") or {}
    t.check(g, "the load's details show the quantity and what is still in stock, without a serial",
            case_line.get("by_quantity") is True and case_line.get("serials") == [] and case_line.get("in_stock") == 30
            and int(case_line.get("qty") or 0) == 30
            and [serial["serial"] for serial in line_of(details, "ASI PHONE")["serials"]] == ["OP-1", "OP-2"],
            str(details)[:500])
    loads_before = t.one("SELECT count(*) FROM purchaseinvoices WHERE is_opening")
    for name, items, words in (
        ("a quantity line with serials", [{"item_name": "ASI CASE", "unit_price": 5, "qty": 1,
                                           "serials": [{"serial": "X-9", "comment": ""}]}], "is kept by quantity"),
        ("a quantity of zero", [{"item_name": "ASI CASE", "unit_price": 5, "qty": 0}], "whole quantity from 1 to 10,000"),
        ("a cost below zero", [{"item_name": "ASI CASE", "unit_price": -1, "qty": 1}], "price of zero or more"),
        ("a phone without its serials", [{"item_name": "ASI PHONE", "unit_price": 5, "qty": 2}],
         "is kept by serial number: enter its serial numbers"),
        ("a phone with the system's look", [{"item_name": "ASI PHONE", "unit_price": 5,
                                             "serials": [{"serial": "AS-1234567890", "comment": ""}]}],
         "cannot be AS- and ten digits"),
    ):
        answer = s.post_json(owner, "/opening-stock/api/create/", {"as_of_date": "2025-11-30", "vendor_name": "",
                                                               "notes": "", "items": items})
        t.check(g, f"opening stock refused: {name}",
                answer.get("status") == "error" and words in (answer.get("message") or ""), str(answer))
    t.check(g, "no refused load was saved", t.one("SELECT count(*) FROM purchaseinvoices WHERE is_opening") == loads_before)
    checked = s.post_json(owner, "/opening-stock/api/check-serials/", {"serials": ["as-0000000009", "OP-NEW"]})
    t.check(g, "the opening stock serial check looks up no number of the system's look",
            set(checked.get("results") or {}) == {"OP-NEW"} and checked["results"]["OP-NEW"]["status"] == "ok",
            str(checked))
    t.exec("SELECT create_sale(%s, '2025-12-13', auto_serial_items_sale_lines(%s::jsonb), %s)",
           [customer_id, json.dumps([{"item_name": "ASI CASE", "qty": 25, "unit_price": 90}]), t.user_id])
    details = s.get_json(owner, "/opening-stock/api/details/", {"id": load_id})
    held = s.post_json(owner, "/opening-stock/api/delete/", {"id": load_id})
    # The load is the oldest stock, so the sale took its pieces first: 5 of its 30 are left.
    t.check(g, "a load whose pieces are sold counts what is left and is not deleted",
            (line_of(details, "ASI CASE") or {}).get("in_stock") == 5 and held.get("status") == "error"
            and not GENERATED.search(json.dumps(held).encode()), f"{line_of(details, 'ASI CASE')} {held}")
    listing = s.get(owner, "/opening-stock/api/list/")
    t.check(g, "the list of loads answers", listing.status_code == 200, listing.status_code)

    # ── Nothing generated ever left ─────────────────────────────────────
    s.nothing_generated()

    # ── A company without the option ────────────────────────────────────
    other = Company.objects.get(schema_name=other_schema)
    plain = s.member(superuser=True, on=other)
    pages = [plain.get(path) for path in (PURCHASE, OPENING, ITEMS_PAGE, ADD_ITEM, UPDATE_ITEM)]
    t.check(g, "the pages of a company without the option carry nothing of it",
            all(page.status_code == 200 and not MARK.search(page.content) and b"stock_kept" not in page.content
                for page in pages), [page.status_code for page in pages])
    t.check(g, "its items have no choice to read, and its list of items no such key",
            plain.get(STOCK_KEPT, {"id": "1"}).status_code == 404
            and all("stock_kept" not in item for item in plain.get(ITEMS_LIST).json()["items"]))
    get_user_model().objects.filter(pk=plain.user.pk).delete()


if __name__ == "__main__":
    main(run, GROUP, "Chosen Items Screens", options=("shipping",))
