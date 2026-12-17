#!/usr/bin/env python3
"""Automatic serials against a real PostgreSQL company schema.

A company with the option buys and sells by item, quantity and price; the
database gives every piece a serial number and the existing purchase, sale and
return functions run unchanged. This module provisions a company of its own
(the option is switched only while a company has no stock document), commits
its work so that two connections can race for the last pieces, and drops the
company at the end.

It checks the switch and the options that stay off with it, the line checks,
generated numbering, oldest-first sales, the serial note, edits that keep their
pieces, returns by invoice and by bill read back as lines, that a customer
return whose pieces were sold again stays as it is, that no refusal names a serial, that a
piece held on a draft is never sold, that two sales cannot take the same last
pieces, and that the books, cost of goods sold and stock agree afterwards.
"""

from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
GROUP = "automatic serials"
PATCH = ROOT / "tenancy/sql/add_auto_serials.sql"
SERIAL = re.compile(r"^AS-[0-9]{10}$")
NAMES_A_SERIAL = re.compile(r"AS-[0-9]{10}")
TABLES = ("auto_serial_settings", "auto_serial_settings_history", "auto_serial_sale_notes")


def run(t, setup_conn):
    g = GROUP
    refusals = []

    def settings(enabled, actor="auto serials test", reason="disposable company"):
        return t.call_json("SELECT set_auto_serial_settings(%s::jsonb, %s, %s)",
                           [json.dumps({"enabled": enabled}), actor, reason])

    def refused(name, sql, params, contains):
        """A refusal in the database's own words, which never name a serial."""
        c = t.cur()
        try:
            c.execute("BEGIN")
            c.execute(sql, params)
            c.execute("ROLLBACK")
            t.check(g, name, False, "expected a refusal, but the call succeeded")
            return None
        except Exception as exc:
            t._rollback()
            message = str(exc).splitlines()[0]
            refusals.append(message)
            t.check(g, name, contains.lower() in message.lower(), f"refused with: {message}")
            return message
        finally:
            c.close()

    def status():
        return t.call_json("SELECT auto_serial_status_json()")

    # ── a new company ────────────────────────────────────────────────
    state = status()
    t.check(g, "a new company starts with the option off and nothing recorded",
            state == {"enabled": False, "stock_documents": 0, "generated_pieces": 0, "other_pieces": 0,
                      "sale_notes": 0}, state)
    t.check(g, "a new company has empty automatic serial tables",
            all(t.one(f"SELECT count(*) FROM {table}") == 0 for table in TABLES))
    t.check(g, "the option adds no trigger",
            t.one("SELECT count(*) FROM pg_trigger tg JOIN pg_class c ON c.oid = tg.tgrelid "
                  "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = current_schema() "
                  "AND NOT tg.tgisinternal AND tg.tgname LIKE '%%auto_serial%%'") == 0)

    vendor, other_vendor = t.add_party("Vendor", name="AS VENDOR"), t.add_party("Vendor", name="AS OTHER VENDOR")
    customer, walk_in = t.add_party("Customer", name="AS CUSTOMER"), t.add_party("Customer", name="AS SECOND CUSTOMER")
    shipping = t.add_party("Expense", name="AS SHIPPING")
    phone, case, spare = t.add_item(name="AS PHONE"), t.add_item(name="AS CASE"), t.add_item(name="AS SPARE")
    vendor_id, other_vendor_id = t.party_id(vendor), t.party_id(other_vendor)
    customer_id, walk_in_id = t.party_id(customer), t.party_id(walk_in)

    def bill(lines, party_id=None, date="2025-07-01"):
        return t.exec("SELECT auto_serial_create_purchase(%s, %s, %s::jsonb, %s)",
                      [party_id or vendor_id, date, json.dumps(lines), t.user_id])

    def sale(lines, party_id=None, date="2025-07-05"):
        return t.exec("SELECT auto_serial_create_sale(%s, %s, %s::jsonb, %s)",
                      [party_id or customer_id, date, json.dumps(lines), t.user_id])

    one_phone = [{"item_name": phone, "qty": 1, "unit_price": 100}]
    refused("switched off, a bill is refused", "SELECT auto_serial_create_purchase(%s, '2025-07-01', %s::jsonb, %s)",
            [vendor_id, json.dumps(one_phone), t.user_id], "switched off")
    refused("switched off, a sale is refused", "SELECT auto_serial_create_sale(%s, '2025-07-05', %s::jsonb, %s)",
            [customer_id, json.dumps(one_phone), t.user_id], "switched off")
    refused("switched off, opening stock is refused", "SELECT auto_serial_create_opening_stock(%s::jsonb)",
            [json.dumps({"as_of_date": "2025-06-30", "items": one_phone})], "switched off")
    refused("switched off, a customer return is refused", "SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
            [customer, json.dumps([{"invoice_id": 1, "item_name": phone, "qty": 1}]), t.user_id], "switched off")
    refused("switched off, a vendor return is refused", "SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)",
            [vendor, json.dumps([{"bill_id": 1, "item_name": phone, "qty": 1}]), t.user_id], "switched off")

    # ── the switch and the options that stay off with it ─────────────
    refused("an operator and reason are required", "SELECT set_auto_serial_settings('{\"enabled\": true}', ' ', 'x')",
            [], "operator and reason")
    refused("only known settings are accepted", "SELECT set_auto_serial_settings('{\"enabled\": true, \"x\": 1}', 'a', 'b')",
            [], "known automatic serials settings")
    refused("the setting is a true or false", "SELECT set_auto_serial_settings('{\"enabled\": \"yes\"}', 'a', 'b')",
            [], "known automatic serials settings")
    t.exec("SELECT set_stock_location_settings(%s::jsonb, 'auto serials test', 'combination')",
           [json.dumps({"enabled": True, "starting_location": "AS MAIN"})])
    refused("stock locations on, the option is refused",
            "SELECT set_auto_serial_settings('{\"enabled\": true}', 'a', 'b')", [], "Switch stock locations off first")
    t.exec("SELECT set_stock_location_settings('{\"enabled\": false}'::jsonb, 'auto serials test', 'combination')")
    t.exec("SELECT set_invoice_allocations_enabled(true, 'auto serials test', 'combination')")
    refused("invoice allocation on, the option is refused",
            "SELECT set_auto_serial_settings('{\"enabled\": true}', 'a', 'b')", [], "Switch invoice allocation off first")
    t.exec("SELECT set_invoice_allocations_enabled(false, 'auto serials test', 'combination')")
    t.exec("SELECT set_landed_cost_settings(%s::jsonb, 'auto serials test', 'combination')",
           [json.dumps({"attach_enabled": True, "bill_shipping_enabled": True, "shipping_party": shipping,
                        "paid_from_kind": "cash"})])
    refused("shipping on purchase bills on, the option is refused",
            "SELECT set_auto_serial_settings('{\"enabled\": true}', 'a', 'b')", [], "shipping on purchase bills off first")
    t.exec("SELECT set_landed_cost_settings('{\"bill_shipping_enabled\": false}'::jsonb, 'auto serials test', 'combination')")
    t.check(g, "a refused switch changes nothing", status()["enabled"] is False
            and t.one("SELECT count(*) FROM auto_serial_settings_history") == 0)
    state = settings(True, actor=" operator ", reason=" for quantity entry ")
    t.check(g, "with linked expenses on, the option switches on and the change is recorded with its reason",
            state == {"enabled": True}
            and t.q("SELECT actor, reason, old_settings, new_settings FROM auto_serial_settings_history")
            == [("operator", "for quantity entry", {"enabled": False}, {"enabled": True})], state)
    t.check(g, "switching on what is on records nothing", settings(True) == {"enabled": True}
            and t.one("SELECT count(*) FROM auto_serial_settings_history") == 1)

    # ── the lines of a request ───────────────────────────────────────
    for name, lines, contains in (
        ("no line", [], "between 1 and 500 lines"),
        ("501 lines", [{"item_name": phone, "qty": 1, "unit_price": 1}] * 501, "between 1 and 500 lines"),
        ("a line that is not an object", ["AS PHONE"], "item and a quantity"),
        ("serials sent with a line", [{"item_name": phone, "qty": 1, "unit_price": 1, "serials": ["X1"]}],
         "serial numbers are made by the system"),
        ("an unknown key", [{"item_name": phone, "qty": 1, "unit_price": 1, "warehouse": "A"}], 'cannot carry "warehouse"'),
        ("serials typed on a bill", [{"item_name": phone, "qty": 1, "unit_price": 1, "notes": ["x"]}],
         'cannot carry "notes"'),
        ("no item", [{"item_name": " ", "qty": 1, "unit_price": 1}], "needs an item"),
        ("a quantity of zero", [{"item_name": phone, "qty": 0, "unit_price": 1}], "whole quantity from 1 to 10,000"),
        ("a part quantity", [{"item_name": phone, "qty": 1.5, "unit_price": 1}], "whole quantity"),
        ("a quantity as text", [{"item_name": phone, "qty": "2", "unit_price": 1}], "whole quantity"),
        ("a quantity over 10,000", [{"item_name": phone, "qty": 10001, "unit_price": 1}], "whole quantity"),
        ("more than 20,000 pieces", [{"item_name": phone, "qty": 10000, "unit_price": 1}] * 3, "at most 20,000 pieces"),
        ("a price below zero", [{"item_name": phone, "qty": 1, "unit_price": -1}], "price of zero or more"),
        ("no price", [{"item_name": phone, "qty": 1}], "price of zero or more"),
    ):
        refused(f"a bill with {name} is refused", "SELECT auto_serial_create_purchase(%s, '2025-07-01', %s::jsonb, %s)",
                [vendor_id, json.dumps(lines), t.user_id], contains)
    for name, lines, contains in (
        ("a typed serial over 200 characters",
         [{"item_name": phone, "qty": 2, "unit_price": 1, "notes": ["", "n" * 201]}], "at most 200 characters"),
        ("a typed serial that is not text", [{"item_name": phone, "qty": 1, "unit_price": 1, "notes": [7]}],
         "at most 200 characters"),
        ("serials not in a list", [{"item_name": phone, "qty": 1, "unit_price": 1, "notes": "SN-1"}],
         '"AS PHONE" has more serials than pieces.'),
        ("more serials than pieces", [{"item_name": phone, "qty": 2, "unit_price": 1, "notes": ["a", "b", "c"]}],
         '"AS PHONE" has more serials than pieces.'),
        ("the old single note", [{"item_name": phone, "qty": 1, "unit_price": 1, "note": "SN-1"}],
         'cannot carry "note"'),
        ("a serial typed twice on one line", [{"item_name": phone, "qty": 2, "unit_price": 1, "notes": ["SN-1", "sn-1 "]}],
         'The serial "SN-1" is typed more than once on this sale.'),
        ("a serial typed twice across lines", [{"item_name": phone, "qty": 1, "unit_price": 1, "notes": ["B 2"]},
                                               {"item_name": case, "qty": 2, "unit_price": 1, "notes": ["", "b 2"]}],
         'The serial "B 2" is typed more than once on this sale.'),
    ):
        refused(f"a sale with {name} is refused", "SELECT auto_serial_create_sale(%s, '2025-07-05', %s::jsonb, %s)",
                [customer_id, json.dumps(lines), t.user_id], contains)
    refused("a sale of an unknown item is refused", "SELECT auto_serial_create_sale(%s, '2025-07-05', %s::jsonb, %s)",
            [customer_id, json.dumps([{"item_name": "AS NO SUCH ITEM", "qty": 1, "unit_price": 1}]), t.user_id],
            'Item "AS NO SUCH ITEM" was not found')
    refused("a return line without its invoice is refused",
            "SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
            [customer, json.dumps([{"item_name": phone, "qty": 1}]), t.user_id], "Choose the sale invoice")
    refused("a vendor return line without its bill is refused",
            "SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)",
            [vendor, json.dumps([{"bill_id": 0, "item_name": phone, "qty": 1}]), t.user_id], "Choose the purchase bill")
    t.check(g, "refused requests left nothing behind", status()["stock_documents"] == 0)

    # ── opening stock and bills ──────────────────────────────────────
    opening = t.call_json("SELECT auto_serial_create_opening_stock(%s::jsonb)", [json.dumps({
        "as_of_date": "2025-06-30", "created_by_id": str(t.user_id),
        "items": [{"item_name": phone, "qty": 2, "unit_price": 100, "comment": "counted"}]})])
    first = bill([{"item_name": phone, "qty": 3, "unit_price": 110}, {"item_name": case, "qty": 5, "unit_price": 10}])
    later = bill([{"item_name": phone, "qty": 4, "unit_price": 120}], date="2025-07-03")
    earlier = bill([{"item_name": phone, "qty": 1, "unit_price": 105}], party_id=other_vendor_id, date="2025-07-02")
    pieces = t.q("SELECT u.serial_number, pi.purchase_invoice_id, pi.unit_price FROM purchaseunits u "
                 "JOIN purchaseitems pi ON pi.purchase_item_id = u.purchase_item_id ORDER BY u.unit_id")
    serials = [row[0] for row in pieces]
    t.check(g, "opening stock is saved by the existing function", opening and opening.get("status") == "success"
            and opening.get("units") == 2, opening)
    t.check(g, "every piece gets its own generated number",
            len(serials) == 15 and len(set(serials)) == 15 and all(SERIAL.match(s) for s in serials), serials)
    t.check(g, "a bill's pieces and prices follow its lines",
            sorted((row[1], float(row[2])) for row in pieces if row[1] == first)
            == sorted([(first, 110.0)] * 3 + [(first, 10.0)] * 5))
    t.check(g, "every bill piece has its stock movement, as a typed bill has",
            t.one("SELECT count(*) FROM stockmovements WHERE reference_type = 'PurchaseInvoice'") == 13)

    def cost_of_sale(invoice_id, with_returned=False):
        """The purchase cost of a sale's pieces; its journal counts the returned ones too, as a return
        posts its own reversal."""
        return float(t.one("SELECT COALESCE(sum(pi.unit_price), 0) FROM soldunits su "
                           "JOIN salesitems si ON si.sales_item_id = su.sales_item_id "
                           "JOIN purchaseunits u ON u.unit_id = su.unit_id "
                           "JOIN purchaseitems pi ON pi.purchase_item_id = u.purchase_item_id "
                           "WHERE si.sales_invoice_id = %s AND (%s OR su.status = 'Sold')",
                           [invoice_id, with_returned]))

    def sale_pieces(invoice_id):
        return [row[0] for row in t.q(
            "SELECT u.serial_number FROM soldunits su JOIN salesitems si ON si.sales_item_id = su.sales_item_id "
            "JOIN purchaseunits u ON u.unit_id = su.unit_id WHERE si.sales_invoice_id = %s AND su.status = 'Sold' "
            "ORDER BY su.sold_unit_id", [invoice_id])]

    def journal_cogs(invoice_id):
        return float(t.one("SELECT COALESCE(sum(l.debit - l.credit), 0) FROM salesinvoices s "
                           "JOIN journallines l ON l.journal_id = s.journal_id "
                           "JOIN chartofaccounts a ON a.account_id = l.account_id "
                           "WHERE s.sales_invoice_id = %s AND a.account_name = 'Cost of Goods Sold'", [invoice_id]))

    def in_stock(item):
        return t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                     "JOIN items i ON i.item_id = pi.item_id WHERE i.item_name = %s AND u.in_stock", [item])

    # ── sales take the oldest pieces ─────────────────────────────────
    preview = t.call_json("SELECT auto_serial_sale_preview_json(%s::jsonb)",
                          [json.dumps([{"item_name": phone, "qty": 4, "unit_price": 200}])])
    t.check(g, "the preview costs the oldest pieces and takes nothing",
            preview and preview[0]["pieces"] == 4 and float(preview[0]["cost"]) == 420
            and float(preview[0]["final_cost"]) == 420 and in_stock(phone) == 10, preview)
    first_sale = sale([{"item_name": phone, "qty": 4, "unit_price": 200, "notes": ["  box 7  ", "", "box 9"]},
                       {"item_name": case, "qty": 2, "unit_price": 25, "notes": [" ", ""]}])
    t.check(g, "a sale takes opening stock first, then bills by date", cost_of_sale(first_sale) == 440,
            cost_of_sale(first_sale))
    t.check(g, "the sale's journal carries that cost", journal_cogs(first_sale) == 440, journal_cogs(first_sale))
    t.check(g, "each typed serial is kept trimmed with its line and box, and an empty box keeps nothing",
            t.q("SELECT n.piece, n.note FROM auto_serial_sale_notes n JOIN salesitems si USING (sales_item_id) "
                "WHERE si.sales_invoice_id = %s ORDER BY n.piece", [first_sale]) == [(1, "box 7"), (3, "box 9")])
    refused("a sale beyond the stock is refused in items", "SELECT auto_serial_create_sale(%s, '2025-07-06', %s::jsonb, %s)",
            [walk_in_id, json.dumps([{"item_name": phone, "qty": 7, "unit_price": 1}]), t.user_id],
            'Only 6 of "AS PHONE" are in stock; this sale needs 7.')
    refused("two lines of one item count together", "SELECT auto_serial_create_sale(%s, '2025-07-06', %s::jsonb, %s)",
            [walk_in_id, json.dumps([{"item_name": phone, "qty": 4, "unit_price": 1},
                                     {"item_name": phone, "qty": 3, "unit_price": 1}]), t.user_id],
            'Only 6 of "AS PHONE" are in stock')
    second_sale = sale([{"item_name": phone, "qty": 2, "unit_price": 210}], party_id=walk_in_id, date="2025-07-06")
    t.check(g, "the next sale continues with the next oldest, by bill date and not by entry",
            cost_of_sale(second_sale) == 215, cost_of_sale(second_sale))
    kept = sale_pieces(second_sale)
    t.exec("SELECT auto_serial_update_sale(%s, %s::jsonb, NULL, NULL, %s)",
           [second_sale, json.dumps([{"item_name": phone, "qty": 3, "unit_price": 210, "notes": ["added"]}]), t.user_id])
    t.check(g, "a sale edited up keeps its pieces and adds the next oldest",
            sale_pieces(second_sale)[:2] == kept and cost_of_sale(second_sale) == 335
            and journal_cogs(second_sale) == 335, cost_of_sale(second_sale))
    t.exec("SELECT auto_serial_update_sale(%s, %s::jsonb, NULL, NULL, %s)",
           [second_sale, json.dumps([{"item_name": phone, "qty": 1, "unit_price": 210}]), t.user_id])
    t.check(g, "a sale edited down keeps its first pieces and drops its typed serials",
            sale_pieces(second_sale) == kept[:1] and in_stock(phone) == 5
            and t.one("SELECT count(*) FROM auto_serial_sale_notes n JOIN salesitems si USING (sales_item_id) "
                      "WHERE si.sales_invoice_id = %s", [second_sale]) == 0)

    # ── returns from customers ───────────────────────────────────────
    returnable = t.call_json("SELECT auto_serial_sale_returnable_json(%s)", [customer])
    t.check(g, "a customer's returnable lines are by invoice and item",
            {(r["invoice_id"], r["item_name"], r["sold"], r["returnable"]) for r in returnable}
            == {(first_sale, phone, 4, 4), (first_sale, case, 2, 2)}, returnable)
    latest = sale_pieces(first_sale)[3]
    back = t.exec("SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
                  [customer, json.dumps([{"invoice_id": first_sale, "item_name": phone, "qty": 1}]), t.user_id])
    t.check(g, "a return takes the invoice's last piece back at its sale price and cost",
            t.q("SELECT serial_number, sold_price::float, cost_price::float FROM salesreturnitems "
                "WHERE sales_return_id = %s", [back]) == [(latest, 200.0, 110.0)])
    refused("returning more than is left is refused", "SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
            [customer, json.dumps([{"invoice_id": first_sale, "item_name": phone, "qty": 4}]), t.user_id],
            f'Invoice #{first_sale} has only 3 of "AS PHONE" left to return.')
    refused("two return lines of one invoice and item count together",
            "SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
            [customer, json.dumps([{"invoice_id": first_sale, "item_name": phone, "qty": 2},
                                   {"invoice_id": first_sale, "item_name": phone, "qty": 2}]), t.user_id],
            f'Invoice #{first_sale} has only 3 of "AS PHONE" left to return.')
    refused("another customer's invoice is refused", "SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
            [walk_in, json.dumps([{"invoice_id": first_sale, "item_name": phone, "qty": 1}]), t.user_id],
            f"Invoice #{first_sale} is not a sale to this customer.")
    refused("a sale with a returned piece cannot be edited", "SELECT auto_serial_update_sale(%s, %s::jsonb, NULL, NULL, %s)",
            [first_sale, json.dumps([{"item_name": phone, "qty": 4, "unit_price": 1}]), t.user_id],
            "has been through a customer return")
    t.exec("SELECT auto_serial_update_sale_return(%s, %s::jsonb, %s)",
           [back, json.dumps([{"invoice_id": first_sale, "item_name": phone, "qty": 2},
                              {"invoice_id": first_sale, "item_name": case, "qty": 1}]), t.user_id])
    returned = [row[0] for row in t.q("SELECT serial_number FROM salesreturnitems WHERE sales_return_id = %s "
                                      "ORDER BY return_item_id", [back])]
    t.check(g, "a return edited up keeps its piece and adds the next", len(returned) == 3 and latest in returned
            and in_stock(phone) == 7 and in_stock(case) == 4, returned)
    t.exec("SELECT auto_serial_update_sale_return(%s, %s::jsonb, %s)",
           [back, json.dumps([{"invoice_id": first_sale, "item_name": phone, "qty": 1}]), t.user_id])
    t.check(g, "a return edited down keeps its first piece",
            [row[0] for row in t.q("SELECT serial_number FROM salesreturnitems WHERE sales_return_id = %s", [back])]
            == [latest] and in_stock(phone) == 6 and in_stock(case) == 3)
    t.check(g, "a saved customer return reads back as its invoice, item, quantity and price",
            t.call_json("SELECT auto_serial_sale_return_lines_json(%s)", [back])
            == [{"invoice_id": first_sale, "item_name": phone, "qty": 1, "unit_price": 200, "amount": 200}],
            t.call_json("SELECT auto_serial_sale_return_lines_json(%s)", [back]))
    open_lines = {(r["invoice_id"], r["item_name"]): (r["returnable"], r["unit_price"])
                  for r in t.call_json("SELECT auto_serial_sale_returnable_json(%s)", [customer])}
    editing = {(r["invoice_id"], r["item_name"]): r["returnable"]
               for r in t.call_json("SELECT auto_serial_sale_returnable_json(%s, %s)", [customer, back])}
    t.check(g, "what a customer can return carries its price, and a return being changed counts its own pieces",
            open_lines == {(first_sale, phone): (3, 200), (first_sale, case): (2, 25)}
            and editing == {(first_sale, phone): 4, (first_sale, case): 2}, (open_lines, editing))

    # ── returns to vendors ───────────────────────────────────────────
    bill_lines = t.call_json("SELECT auto_serial_bill_returnable_json(%s)", [vendor])
    t.check(g, "a vendor's returnable lines are by bill and item, with what is still in stock and its price",
            {(r["bill_id"], r["item_name"], r["bought"], r["returnable"], r["unit_price"]) for r in bill_lines}
            == {(first, phone, 3, 1, 110), (first, case, 5, 3, 10), (later, phone, 4, 4, 120)}, bill_lines)
    refused("returning more than the bill has in stock is refused",
            "SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)",
            [vendor, json.dumps([{"bill_id": later, "item_name": phone, "qty": 5}]), t.user_id],
            f'Bill #{later} has only 4 of "AS PHONE" in stock to return.')
    refused("two vendor return lines of one bill and item count together",
            "SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)",
            [vendor, json.dumps([{"bill_id": later, "item_name": phone, "qty": 3},
                                 {"bill_id": later, "item_name": phone, "qty": 2}]), t.user_id],
            f'Bill #{later} has only 4 of "AS PHONE" in stock to return.')
    refused("another vendor's bill is refused", "SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)",
            [other_vendor, json.dumps([{"bill_id": later, "item_name": phone, "qty": 1}]), t.user_id],
            f"Bill #{later} is not a purchase from this vendor.")
    to_vendor = t.exec("SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)",
                       [vendor, json.dumps([{"bill_id": later, "item_name": phone, "qty": 2}]), t.user_id])
    t.check(g, "a vendor return goes back at the bill's price",
            t.q("SELECT count(*), sum(unit_price)::float FROM purchasereturnitems WHERE purchase_return_id = %s",
                [to_vendor]) == [(2, 240.0)] and in_stock(phone) == 4)
    first_back = t.q("SELECT serial_number FROM purchasereturnitems WHERE purchase_return_id = %s "
                     "ORDER BY return_item_id LIMIT 1", [to_vendor])[0][0]
    t.exec("SELECT auto_serial_update_purchase_return(%s, %s::jsonb, %s)",
           [to_vendor, json.dumps([{"bill_id": later, "item_name": phone, "qty": 1}]), t.user_id])
    t.check(g, "a vendor return edited down keeps its first piece",
            t.q("SELECT serial_number FROM purchasereturnitems WHERE purchase_return_id = %s", [to_vendor])
            == [(first_back,)] and in_stock(phone) == 5)
    t.check(g, "a saved vendor return reads back as its bill, item, quantity and price",
            t.call_json("SELECT auto_serial_purchase_return_lines_json(%s)", [to_vendor])
            == [{"bill_id": later, "item_name": phone, "qty": 1, "unit_price": 120, "amount": 120}],
            t.call_json("SELECT auto_serial_purchase_return_lines_json(%s)", [to_vendor]))
    left = {(r["bill_id"], r["item_name"]): r["returnable"]
            for r in t.call_json("SELECT auto_serial_bill_returnable_json(%s)", [vendor])}
    left_editing = {(r["bill_id"], r["item_name"]): r["returnable"]
                    for r in t.call_json("SELECT auto_serial_bill_returnable_json(%s, %s)", [vendor, to_vendor])}
    t.check(g, "a vendor return being changed counts its own pieces",
            left[(later, phone)] == 3 and left_editing[(later, phone)] == 4, (left, left_editing))

    # ── bill edits ───────────────────────────────────────────────────
    refused("a bill cannot go below what has left it", "SELECT auto_serial_update_purchase(%s, %s::jsonb, NULL, NULL, %s)",
            [first, json.dumps([{"item_name": phone, "qty": 2, "unit_price": 110},
                                {"item_name": case, "qty": 5, "unit_price": 10}]), t.user_id],
            'of "AS PHONE" on this bill are already sold, returned or held on a draft, so its quantity cannot go below 3')
    sold_case = cost_of_sale(first_sale)
    t.exec("SELECT auto_serial_update_purchase(%s, %s::jsonb, NULL, NULL, %s)",
           [first, json.dumps([{"item_name": phone, "qty": 3, "unit_price": 110},
                               {"item_name": case, "qty": 7, "unit_price": 12}]), t.user_id])
    t.check(g, "a bill edited up keeps its pieces, adds new ones, and the new price reaches the sale's cost",
            in_stock(case) == 5 and cost_of_sale(first_sale) == sold_case - 20 + 24
            and journal_cogs(first_sale) == cost_of_sale(first_sale, with_returned=True) == 444,
            (in_stock(case), cost_of_sale(first_sale), journal_cogs(first_sale)))
    t.exec("SELECT auto_serial_update_purchase(%s, %s::jsonb, NULL, NULL, %s)",
           [first, json.dumps([{"item_name": phone, "qty": 3, "unit_price": 110},
                               {"item_name": case, "qty": 3, "unit_price": 12}]), t.user_id])
    t.check(g, "a bill edited down removes pieces still in stock", in_stock(case) == 1)
    refused("an opening stock load is not edited as a bill",
            "SELECT auto_serial_update_purchase(%s, %s::jsonb, NULL, NULL, %s)",
            [t.one("SELECT purchase_invoice_id FROM purchaseinvoices ORDER BY purchase_invoice_id LIMIT 1"),
             json.dumps(one_phone), t.user_id], "An opening stock load is not changed here")

    # ── one item on two lines at two prices ──────────────────────────
    if t.has_function("auto_serial_bill_places"):
        priced = t.add_item(name="AS PRICED")

        def priced_bill(number, *lines):
            lines = json.dumps([{"item_name": priced, "qty": qty, "unit_price": price} for qty, price in lines])
            if number is None:
                return bill(json.loads(lines), date="2025-07-06")
            t.exec("SELECT auto_serial_update_purchase(%s, %s::jsonb, NULL, NULL, %s)", [number, lines, t.user_id])
            return pieces(number)

        def pieces(number):
            """The pieces of each price, oldest first."""
            return {float(price): list(serials) for price, serials in t.q(
                "SELECT pi.unit_price, array_agg(u.serial_number::text ORDER BY u.unit_id) FROM purchaseunits u "
                "JOIN purchaseitems pi USING (purchase_item_id) WHERE pi.purchase_invoice_id = %s GROUP BY 1", [number])}

        double = priced_bill(None, (3, 100), (3, 200))
        bought = pieces(double)
        # The newest piece goes back, and it was bought at 200; the oldest is sold, and it was bought at 100.
        went_back = t.exec("SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)", [
            t.q("SELECT party_name FROM parties WHERE party_id = %s", [vendor_id])[0][0],
            json.dumps([{"bill_id": double, "item_name": priced, "qty": 1}]), t.user_id])
        its_sale = sale([{"item_name": priced, "qty": 1, "unit_price": 300}], date="2025-07-07")

        def credited():
            return float(t.one("SELECT total_amount FROM purchasereturns WHERE purchase_return_id = %s", [went_back]))

        t.check(g, "a vendor return is worth what its piece was bought at", credited() == 200
                and sale_pieces(its_sale) == [bought[100][0]] and journal_cogs(its_sale) == 100, (credited(), bought))
        for name, lines in (("saved again unchanged", ((3, 100), (3, 200))),
                            ("with its lines the other way round", ((3, 200), (3, 100))),
                            ("with a line split in two", ((1, 200), (3, 100), (2, 200)))):
            t.check(g, f"a bill {name} leaves every piece at its own price", priced_bill(double, *lines) == bought
                    and credited() == 200 and journal_cogs(its_sale) == 100, (pieces(double), credited()))
        t.check(g, "one corrected price reaches only its own pieces",
                priced_bill(double, (3, 100), (3, 210)) == {100: bought[100], 210: bought[200]}
                and credited() == 210 and journal_cogs(its_sale) == 100, (pieces(double), credited()))
        t.check(g, "a lowered line lets its newest piece in stock go, and the other line keeps its own",
                priced_bill(double, (2, 100), (3, 210)) == {100: bought[100][:2], 210: bought[200]}, pieces(double))
        t.check(g, "a raised line gets a new piece",
                (lambda now: now[210][:3] == bought[200] and len(now[210]) == 4 and now[100] == bought[100][:2])(
                    priced_bill(double, (2, 100), (4, 210))), pieces(double))
        t.check(g, "pieces that left the bill find room on the line that stays, whatever its price",
                priced_bill(double, (2, 150)) == {150: [bought[100][0], bought[200][2]]}
                and credited() == 150 and journal_cogs(its_sale) == 150, (pieces(double), credited()))
        both = priced_bill(None, (3, 400), (3, 500))
        bought = pieces(both)
        t.exec("SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)", [
            t.q("SELECT party_name FROM parties WHERE party_id = %s", [vendor_id])[0][0],
            json.dumps([{"bill_id": both, "item_name": priced, "qty": 1}]), t.user_id])
        t.check(g, "two prices corrected together keep their pieces apart",
                priced_bill(both, (3, 410), (3, 510)) == {410: bought[400], 510: bought[500]}, pieces(both))
        refused("a bill with two prices cannot go below what has left it either",
                "SELECT auto_serial_update_purchase(%s, %s::jsonb, NULL, NULL, %s)",
                [double, json.dumps([{"item_name": priced, "qty": 1, "unit_price": 150}]), t.user_id],
                'its quantity cannot go below 2')

    # ── a piece held on a draft ──────────────────────────────────────
    held = t.one("SELECT u.serial_number FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                 "WHERE pi.item_id = %s AND u.in_stock ORDER BY u.unit_id DESC LIMIT 1", [t.item_id(phone)])
    t.exec("SELECT create_draft(%s, '2025-07-07', %s::jsonb, %s)",
           [walk_in_id, json.dumps([{"item_name": phone, "qty": 1, "unit_price": None, "serials": [held]}]), t.user_id])
    refused("a piece held on a draft is not offered", "SELECT auto_serial_create_sale(%s, '2025-07-08', %s::jsonb, %s)",
            [walk_in_id, json.dumps([{"item_name": phone, "qty": 5, "unit_price": 1}]), t.user_id],
            'Only 4 of "AS PHONE" are in stock')
    t.check(g, "switching off is refused once there are documents", refused(
        "switching off with documents is refused", "SELECT set_auto_serial_settings('{\"enabled\": false}', 'a', 'b')",
        [], "only while the company has no purchase") is not None)

    # ── two sales race for the last pieces ───────────────────────────
    import psycopg2
    from _harness import DSN
    bill([{"item_name": spare, "qty": 3, "unit_price": 50}], date="2025-07-09")
    rival_conn = psycopg2.connect(**DSN)
    try:
        own = t.conn.cursor()
        rival = rival_conn.cursor()
        own.execute("BEGIN")
        own.execute(f'SET LOCAL search_path TO "{t.schema}", public')
        own.execute("SELECT auto_serial_create_sale(%s, '2025-07-10', %s::jsonb, %s)",
                    [customer_id, json.dumps([{"item_name": spare, "qty": 3, "unit_price": 60}]), t.user_id])
        winner = own.fetchone()[0]

        def rival_sale():
            rival.execute(f'SET search_path TO "{t.schema}", public')
            try:
                rival.execute("SELECT auto_serial_create_sale(%s, '2025-07-10', %s::jsonb, %s)",
                              [walk_in_id, json.dumps([{"item_name": spare, "qty": 3, "unit_price": 60}]), t.user_id])
                rival_conn.commit()
                return "sold"
            except Exception as exc:
                rival_conn.rollback()
                return str(exc).splitlines()[0]

        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(rival_sale)
            time.sleep(1.0)
            t.check(g, "a second sale waits while the first holds the last pieces", not waiting.done())
            own.execute("COMMIT")
            answer = waiting.result(timeout=30)
        refusals.append(answer)
        t.check(g, "the second sale is refused in items once the first is saved",
                answer == 'Only 0 of "AS SPARE" are in stock; this sale needs 3.', answer)
        t.check(g, "the first sale has the three pieces", len(sale_pieces(winner)) == 3 and in_stock(spare) == 0)

        # ── two returns to the vendor race for the last piece ────────
        last = bill([{"item_name": spare, "qty": 1, "unit_price": 50}], date="2025-07-09")
        give_back = [t.q("SELECT party_name FROM parties WHERE party_id = %s", [vendor_id])[0][0],
                     json.dumps([{"bill_id": last, "item_name": spare, "qty": 1}]), t.user_id]
        own.execute("BEGIN")
        own.execute(f'SET LOCAL search_path TO "{t.schema}", public')
        own.execute("SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)", give_back)

        def rival_return():
            try:
                rival.execute("SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)", give_back)
                rival_conn.commit()
                return "returned"
            except Exception as exc:
                rival_conn.rollback()
                return str(exc).splitlines()[0]

        rival.execute(f'SET search_path TO "{t.schema}", public')
        rival_conn.commit()
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(rival_return)
            time.sleep(1.0)
            t.check(g, "a second vendor return waits for the first", not waiting.done())
            own.execute("COMMIT")
            answer = waiting.result(timeout=30)
        refusals.append(answer)
        t.check(g, "and is refused in items once the first is saved", '"AS SPARE"' in answer and t.one(
            "SELECT count(*) FROM purchasereturnitems r JOIN purchaseunits u ON u.serial_number = r.serial_number "
            "JOIN purchaseitems pi USING (purchase_item_id) WHERE pi.purchase_invoice_id = %s", [last]) == 1, answer)
        own.close()
        rival.close()
    finally:
        rival_conn.close()

    # ── the books and the stock agree ────────────────────────────────
    t.check(g, "every journal balances",
            t.one("SELECT count(*) FROM (SELECT journal_id FROM journallines GROUP BY journal_id "
                  "HAVING sum(debit) <> sum(credit)) j") == 0)
    t.check(g, "the stock report counts the pieces in stock",
            t.q("SELECT item_name::text, quantity_in_stock::bigint FROM stock_summary() "
                "WHERE quantity_in_stock > 0 ORDER BY 1")
            == t.q("SELECT i.item_name::text, count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                   "JOIN items i ON i.item_id = pi.item_id WHERE u.in_stock GROUP BY 1 ORDER BY 1"))
    t.check(g, "cost of goods sold in the books matches the pieces sold, less those returned",
            float(t.one("SELECT COALESCE(sum(l.debit - l.credit), 0) FROM journallines l "
                        "JOIN chartofaccounts a ON a.account_id = l.account_id "
                        "WHERE a.account_name = 'Cost of Goods Sold'"))
            == sum(cost_of_sale(i, with_returned=True) for i, in t.q("SELECT sales_invoice_id FROM salesinvoices"))
            - float(t.one("SELECT COALESCE(sum(cost_price), 0) FROM salesreturnitems")))
    state = status()
    t.check(g, "every piece is generated and the status counts them",
            state["other_pieces"] == 0 and state["generated_pieces"] == t.one("SELECT count(*) FROM purchaseunits")
            and state["sale_notes"] == t.one("SELECT count(*) FROM auto_serial_sale_notes") == 2, state)
    t.check(g, "no refusal names a serial", not any(NAMES_A_SERIAL.search(m or "") for m in refusals),
            [m for m in refusals if NAMES_A_SERIAL.search(m or "")])

    # ── the plan's acceptance example, through SQL alone ─────────────
    a10 = t.add_item(name="A10", sale_price=40000)
    t.call_json("SELECT auto_serial_create_opening_stock(%s::jsonb)", [json.dumps({
        "as_of_date": "2025-12-01", "created_by_id": str(t.user_id),
        "items": [{"item_name": a10, "qty": 5, "unit_price": 30000}]})])
    december = bill([{"item_name": a10, "qty": 10, "unit_price": 32000}], date="2025-12-10")
    example = sale([{"item_name": a10, "qty": 7, "unit_price": 40000,
                     "notes": ["IMEI 356789012345678", "", "IMEI 356789012345679"]}], date="2025-12-12")
    t.check(g, "example: the sale of 7 costs 5 x 30,000 + 2 x 32,000 = 214,000",
            cost_of_sale(example) == 214000 and journal_cogs(example) == 214000, cost_of_sale(example))
    t.exec("SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
           [customer, json.dumps([{"invoice_id": example, "item_name": a10, "qty": 2}]), t.user_id])
    t.check(g, "example: the customer return brings back the 2 pieces taken last, at 32,000 each",
            t.q("SELECT r.sold_price::float, r.cost_price::float, pi.purchase_invoice_id FROM salesreturnitems r "
                "JOIN purchaseunits u ON u.serial_number = r.serial_number "
                "JOIN purchaseitems pi ON pi.purchase_item_id = u.purchase_item_id "
                "WHERE r.item_id = %s ORDER BY r.return_item_id", [t.item_id(a10)])
            == [(40000.0, 32000.0, december)] * 2)
    t.exec("SELECT auto_serial_create_purchase_return(%s, %s::jsonb, %s)",
           [vendor, json.dumps([{"bill_id": december, "item_name": a10, "qty": 3}]), t.user_id])
    t.check(g, "example: the Stock Report shows 7 (5 + 10 - 7 + 2 - 3)",
            t.one("SELECT quantity_in_stock FROM stock_summary() WHERE item_name = %s", [a10]) == 7)
    # Stock Worth names the item and its quantity on the item's first row only, so its rows are found by piece.
    worth = t.q("SELECT count(*), min(w.purchase_price)::float, max(w.purchase_price)::float, "
                "max(NULLIF(w.quantity, '')) FROM stock_worth_report w "
                "JOIN purchaseunits u ON u.serial_number = w.serial_number "
                "JOIN purchaseitems pi ON pi.purchase_item_id = u.purchase_item_id WHERE pi.item_id = %s",
                [t.item_id(a10)])
    t.check(g, "example: Stock Worth shows them at 32,000 each", worth == [(7, 32000.0, 32000.0, "7")], worth)

    # ── a customer return whose piece was sold again ─────────────────
    guard = t.add_item(name="AS GUARD")
    bill([{"item_name": guard, "qty": 1, "unit_price": 10}], date="2025-12-13")
    first_out = sale([{"item_name": guard, "qty": 1, "unit_price": 15}], party_id=walk_in_id, date="2025-12-13")
    came_back = t.exec("SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
                       [walk_in, json.dumps([{"invoice_id": first_out, "item_name": guard, "qty": 1}]), t.user_id])
    again = sale([{"item_name": guard, "qty": 1, "unit_price": 18}], party_id=walk_in_id, date="2025-12-14")
    sold_again = "1 of this return's pieces has been sold again, so the return cannot be changed or deleted."
    guarded = [
        refused("a return whose piece was sold again cannot be changed",
                "SELECT auto_serial_update_sale_return(%s, %s::jsonb, %s)",
                [came_back, json.dumps([{"invoice_id": first_out, "item_name": guard, "qty": 1}]), t.user_id],
                sold_again),
        refused("a return whose piece was sold again cannot be deleted",
                "SELECT auto_serial_assert_sale_return_changeable(%s)", [came_back], sold_again)]
    came_back_again = t.exec("SELECT auto_serial_create_sale_return(%s, %s::jsonb, %s)",
                             [walk_in, json.dumps([{"invoice_id": again, "item_name": guard, "qty": 1}]), t.user_id])
    guarded.append(refused("a return whose piece came back again on a later return still cannot be changed",
                           "SELECT auto_serial_assert_sale_return_changeable(%s)", [came_back], sold_again))
    t.exec("SELECT auto_serial_assert_sale_return_changeable(%s)", [came_back_again])
    t.exec("SELECT auto_serial_update_sale_return(%s, %s::jsonb, %s)",
           [came_back_again, json.dumps([{"invoice_id": again, "item_name": guard, "qty": 1}]), t.user_id])
    t.check(g, "the latest return of a piece returned twice can still be changed", in_stock(guard) == 1)
    t.check(g, "a piece returned twice reads back on each return with the sale it came from",
            [line["invoice_id"] for line in t.call_json("SELECT auto_serial_sale_return_lines_json(%s)", [came_back])]
            == [first_out]
            and [(line["invoice_id"], line["unit_price"]) for line in
                 t.call_json("SELECT auto_serial_sale_return_lines_json(%s)", [came_back_again])] == [(again, 18)])
    t.check(g, "the guard's refusals name no serial", not any(NAMES_A_SERIAL.search(m or "") for m in guarded))

    # ── the reports by item and line ─────────────────────────────────
    # Each reader is checked against the report it stands in for, over everything this company holds.
    freight = t.payment(shipping, 1300, date="2025-12-11", ref="AS-FREIGHT")
    freight_id = t.one("SELECT max(payment_id) FROM payments")
    t.exec("SELECT auto_serial_save_landed_cost_links('payment', %s, %s::jsonb, %s, 'reports', %s)",
           [freight_id, json.dumps([{"target": "bill", "id": december, "amount": "1000.00", "share_method": "equal"}]),
            t.user_id, "00000000-0000-4000-8000-000000000601"])
    serial = t.one("SELECT u.serial_number FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                   "WHERE pi.purchase_invoice_id = %s ORDER BY u.unit_id LIMIT 1", [december])
    refused("a linked expense cannot go on one piece",
            "SELECT auto_serial_save_landed_cost_links('payment', %s, %s::jsonb, %s, 'reports', %s)",
            [freight_id, json.dumps([{"target": "serial", "serial": serial, "amount": "100.00"}]), t.user_id,
             "00000000-0000-4000-8000-000000000602"], "attached to a purchase bill or an opening stock load")
    shown = []

    def reader(sql, params=()):
        rows = t.q(sql, list(params))
        shown.append(json.dumps(rows, default=str))
        return rows

    worth = reader("SELECT item_id, item_name, quantity, bill_id, pieces, purchase_price::float, market_price::float, "
                   "purchase_value::float, running_total_purchase::float, running_total_market::float, "
                   "linked_expenses::float, final_cost::float, running_total_final::float FROM auto_serial_stock_worth()")
    original = t.q("SELECT count(*), COALESCE(sum(purchase_price), 0)::float, COALESCE(sum(market_price), 0)::float "
                   "FROM stock_worth_report")[0]
    linked = t.q("SELECT COALESCE(sum(linked_expenses), 0)::float, COALESCE(sum(final_cost), 0)::float "
                 "FROM landed_cost_stock_worth()")[0]
    t.check(g, "Stock Worth by bill line holds the same pieces, purchase value and market value",
            (sum(r[4] for r in worth), round(sum(r[7] for r in worth), 2), worth[-1][8], worth[-1][9])
            == (original[0], original[1], original[1], original[2]), (worth[-1], original))
    t.check(g, "Stock Worth by bill line carries the same linked expenses and final cost",
            (round(sum(r[10] for r in worth), 2), round(sum(r[11] for r in worth), 2)) == linked
            and worth[-1][12] == linked[1] and linked[0] > 0, (linked, worth[-1]))
    a10_rows = [r for r in worth if r[3] == december]
    t.check(g, "Stock Worth: the 7 A10 in stock are one row of the 10 December bill, at 32,000 with 700 linked",
            [(r[1], r[2], r[4], r[5], r[7], r[10]) for r in a10_rows] == [(a10, "7", 7, 32000.0, 224000.0, 700.0)],
            a10_rows)
    names = {}
    for row in t.q("SELECT item_id, quantity FROM stock_worth_report WHERE item_id <> ''"):
        names[row[0]] = row[1]
    t.check(g, "Stock Worth names each item and its quantity once, as the report does",
            {r[0]: r[2] for r in worth if r[0]} == names, names)

    history = reader("SELECT transaction_type, quantity, price::float, serial_note, document_id, counterparty "
                     "FROM auto_serial_item_history('', NULL, NULL)")
    before = t.q("SELECT transaction_type, count(*), COALESCE(sum(price), 0)::float "
                 "FROM item_transaction_history('', NULL, NULL) GROUP BY 1 ORDER BY 1")
    after = sorted({kind: (sum(r[1] for r in history if r[0] == kind),
                           round(sum(r[1] * r[2] for r in history if r[0] == kind), 2))
                    for kind in {r[0] for r in history}}.items())
    t.check(g, "Item History by line counts the same pieces at the same prices",
            [(kind, count, value) for kind, (count, value) in after] == before, (after, before))
    t.check(g, "Item History shows the serials typed on the example's sale line, in box order",
            ("SALE", 7, 40000.0, "IMEI 356789012345678, IMEI 356789012345679", example, customer) in history)
    t.check(g, "Item History for one item keeps its period",
            [r[1] for r in t.q("SELECT transaction_type, quantity FROM auto_serial_item_history(%s, '2025-12-10', "
                               "'2025-12-11')", [a10])] == [10])

    wise = t.call_json("SELECT auto_serial_sale_wise_json('2000-01-01', '2100-12-31')")
    shown.append(json.dumps(wise))
    plain = t.call_json("SELECT sale_wise_profit_json('2000-01-01', '2100-12-31')")
    t.check(g, "Sale-wise Profit by line has the report's own totals",
            wise["totals"] == plain["totals"] and wise["by_line"] is True, (wise["totals"], plain["totals"]))
    t.check(g, "Sale-wise Profit's lines add up to its totals",
            sum(r["quantity"] for r in wise["rows"]) == plain["totals"]["units"]
            and round(sum(float(r["profit_loss"]) for r in wise["rows"]), 2) == float(plain["totals"]["profit"]))
    line = [r for r in wise["rows"] if r["invoice_id"] == example]
    t.check(g, "Sale-wise Profit: the example's line keeps 5 pieces after the return, costing 150,000",
            [(r["quantity"], float(r["sale_price"]), float(r["purchase_price"]), r["serial_note"]) for r in line]
            == [(5, 200000.0, 150000.0, "IMEI 356789012345678, IMEI 356789012345679")], line)

    # Income Statement: the cost of the goods sold in place of purchases.
    whole = t.call_json("SELECT auto_serial_income_statement('2000-01-01', '2100-12-31')")
    own = t.call_json("SELECT monthly_income_statement('2000-01-01', '2100-12-31')")
    books_cogs = float(t.one("SELECT COALESCE(sum(l.debit) - sum(l.credit), 0) FROM journallines l "
                             "JOIN chartofaccounts a ON a.account_id = l.account_id "
                             "WHERE a.account_name = 'Cost of Goods Sold'"))
    t.check(g, "Income Statement: cost of goods sold in place of purchases, as the books carry it",
            whole["cost_basis"] == "sold" and "total_purchases" not in whole
            and float(whole["total_cogs"]) == books_cogs
            == round(float(whole["cogs_gross"]) - float(whole["cogs_returns"]), 2)
            and float(whole["cogs_returns"]) == float(t.one("SELECT COALESCE(sum(cost_price), 0) FROM salesreturnitems")),
            (whole, books_cogs))
    t.check(g, "Income Statement: sales and expenses as the report's own, and profit from them",
            [whole[k] for k in ("sales_gross", "sales_returns", "total_sales", "expenses", "total_expenses")]
            == [own[k] for k in ("sales_gross", "sales_returns", "total_sales", "expenses", "total_expenses")]
            and float(whole["gross_profit"]) == round(float(whole["total_sales"]) - float(whole["total_cogs"]), 2)
            and float(whole["profit_loss"])
            == round(float(whole["total_sales"]) - float(whole["total_cogs"]) - float(whole["total_expenses"]), 2),
            (whole, own))
    month = t.call_json("SELECT auto_serial_income_statement('2025-12-01', '2025-12-31')")
    # December 2025: the example's sale (7 at 40,000, costing 214,000) and the guard's two sales (15 and 18,
    # costing 10 each); the bills of 320,000 and 10 stay out, and the returns are dated today.
    t.check(g, "Income Statement: December has the cost of the pieces sold, not of the bills",
            [float(month[k]) for k in ("total_sales", "cogs_gross", "cogs_returns", "total_cogs", "gross_profit")]
            == [280033.0, 214020.0, 0.0, 214020.0, 66013.0]
            and float(t.call_json("SELECT monthly_income_statement('2025-12-01', '2025-12-31')")["total_purchases"])
            == 320010.0, month)

    span = ("2000-01-01", "2100-12-31")
    documents = ("Purchase Invoice", "Sale Invoice", "Purchase Return", "Sale Return")

    def same_document(new, old):
        """A document's panel by item: the same pieces and amount as the ledger's own; anything else unchanged."""
        if (old or {}).get("type") not in documents:
            return new == old
        items = old.get("items") or []
        pieces = sum(int(item["qty"]) if "qty" in item else 1 for item in items)
        amount = sum(float(item["line_total"]) if "line_total" in item
                     else float(item.get("unit_price") or item.get("sold_price") or 0) for item in items)
        return (new.get("by_item") is True and sum(item["qty"] for item in new["items"]) == pieces
                and round(sum(float(item["line_total"]) for item in new["items"]), 2) == round(amount, 2)
                and {k: v for k, v in new.items() if k != "items" and k != "by_item"}
                == {k: v for k, v in old.items() if k != "items"})

    for party in (vendor, customer, walk_in, shipping):
        for linked_on, own in ((False, "detailed_ledger2"), (True, "landed_cost_detailed_ledger2")):
            reshaped = reader(f"SELECT entry_date, journal_id, description, debit, credit, running_balance, "
                              f"invoice_details FROM auto_serial_detailed_ledger2(%s, %s, %s, {linked_on})",
                              [party, *span])
            ledger = t.q(f"SELECT entry_date, journal_id, description, debit, credit, running_balance, "
                         f"invoice_details FROM {own}(%s, %s, %s)", [party, *span])
            t.check(g, f"Detailed Ledger of {party} ({own}): the same rows, each document by item and quantity",
                    len(ledger) > 0 and [r[:6] for r in reshaped] == [r[:6] for r in ledger]
                    and all(same_document(new[6], old[6]) for new, old in zip(reshaped, ledger)), len(ledger))
    sold = [r[8] for r in t.q("SELECT * FROM auto_serial_detailed_ledger2(%s, %s, %s, false)", [customer, *span])
            if (r[8] or {}).get("sales_invoice_id") == example]
    t.check(g, "Detailed Ledger: the example's sale shows 7 A10 with the serials typed on the line",
            sold and sold[0]["items"] == [{"item_name": a10, "qty": 7, "unit_price": 40000, "line_total": 280000,
                                           "serials": [{"serial": "IMEI 356789012345678"},
                                                       {"serial": "IMEI 356789012345679"}]}], sold)

    preview = t.call_json("SELECT auto_serial_preview_json(%s, 100.01, 'equal')", [december])
    own_preview = t.call_json("SELECT landed_cost_preview_json(%s, 100.01, 'equal')", [december])
    shown.append(json.dumps(preview))
    t.check(g, "the attach preview by line shares the whole amount over the bill's pieces",
            "shares" not in preview and preview["bill"] == own_preview["bill"]
            and round(sum(float(l["share"]) for l in preview["lines"]), 2) == 100.01
            and sum(l["qty"] for l in preview["lines"]) == len(own_preview["shares"])
            and round(sum(float(l["purchase_cost"]) for l in preview["lines"]), 2)
            == round(sum(float(share["purchase_cost"]) for share in own_preview["shares"]), 2), preview)
    t.check(g, "the attach preview of a missing bill is empty",
            t.one("SELECT auto_serial_preview_json(987654321, 1, 'equal')") is None)
    cost = t.call_json("SELECT auto_serial_bill_cost_json(%s)", [december])
    own_cost = t.call_json("SELECT landed_cost_bill_cost_json(%s)", [december])
    shown.append(json.dumps(cost))
    t.check(g, "a bill's linked expenses by line add up to the bill's own figures",
            "serials" not in cost and cost["expenses"] == own_cost["expenses"]
            and round(sum(float(l["purchase_cost"]) for l in cost["lines"]), 2) == float(own_cost["purchase_total"])
            and round(sum(float(l["expenses"]) for l in cost["lines"]), 2) == float(own_cost["expense_total"])
            and round(sum(float(l["final_cost"]) for l in cost["lines"]), 2) == float(own_cost["final_total"]), cost)
    t.check(g, "a bill line says how many of its pieces are in stock, sold and returned",
            [(l["qty"], l["in_stock"], l["sold"], l["returned"]) for l in cost["lines"]] == [(10, 7, 0, 3)], cost["lines"])
    if t.has_function("auto_serial_piece_cost"):   # the image the cleanup gate tests first has no such figure
        t.check(g, "one piece's final cost is the same on the bill, in Item History and in Stock Worth",
                [float(l["final_cost_per_piece"]) for l in cost["lines"]] == [32100.0]
                and [float(r[0]) for r in reader("SELECT final_cost_per_piece FROM auto_serial_item_history_costs(%s, NULL, "
                                                 "NULL) WHERE document_id = %s AND transaction_type = 'PURCHASE'",
                                                 [a10, december])] == [32100.0]
                and [float(r[0]) for r in reader("SELECT final_cost_per_piece FROM auto_serial_stock_worth_costs() "
                                                 "WHERE bill_id = %s", [december])] == [32100.0], cost["lines"])
        own = ("item_name, transaction_date, transaction_type, document_id, counterparty, quantity, price, serial_note",
               "item_id, item_name, quantity, bill_id, bill_date, pieces, purchase_price, market_price, purchase_value, "
               "running_total_purchase, running_total_market, linked_expenses, final_cost, running_total_final")
        t.check(g, "with that figure, Item History and Stock Worth keep every row and its order",
                t.q(f"SELECT {own[0]} FROM auto_serial_item_history_costs('', NULL, NULL)")
                == t.q("SELECT * FROM auto_serial_item_history('', NULL, NULL)")
                and t.q(f"SELECT {own[1]} FROM auto_serial_stock_worth_costs()") == t.q("SELECT * FROM auto_serial_stock_worth()"))
        t.check(g, "only a purchase line has a final cost of a piece, and without expenses it is its price",
                all(row[2] is None if row[0] != "PURCHASE" else row[2] >= row[1] for row in reader(
                    "SELECT transaction_type, price, final_cost_per_piece FROM auto_serial_item_history_costs('', NULL, NULL)"))
                and [float(r[0]) for r in reader("SELECT final_cost_per_piece FROM auto_serial_item_history_costs(%s, NULL, "
                                                 "NULL) WHERE transaction_type = 'PURCHASE'", [guard])] == [10.0])
        t.check(g, "an expense that does not divide evenly is rounded to the paisa; no pieces, no figure",
                t.q("SELECT auto_serial_piece_cost(400, 3)::text, auto_serial_piece_cost(200.01, 2)::text, "
                    "auto_serial_piece_cost(5, 0)") == [("133.33", "100.01", None)])
    t.check(g, "a bill is found by its vendor, never by a serial on it",
            december in [b["id"] for b in t.call_json("SELECT auto_serial_find_bills_json(%s)", [vendor[:6]])]
            and t.call_json("SELECT auto_serial_find_bills_json(%s)", [serial]) == []
            and december in [b["id"] for b in t.call_json("SELECT landed_cost_find_bills_json(%s)", [serial])])
    t.check(g, "a sale is found by the serial typed on its line",
            [r[0] for r in t.q("SELECT * FROM auto_serial_noted_sales('3567890123')")] == [example]
            and t.q("SELECT * FROM auto_serial_noted_sales('3')") == []
            and t.q("SELECT * FROM auto_serial_noted_sales(%s)", [serial]) == [])
    t.check(g, "no report reader shows a generated serial", not any(NAMES_A_SERIAL.search(text) for text in shown))

    # ── a reinstall keeps everything ─────────────────────────────────
    before = status()
    last = t.one("SELECT max(serial_number) FROM purchaseunits")
    with setup_conn.cursor() as cur:
        cur.execute(f'SET search_path TO "{t.schema}", public')
        cur.execute(PATCH.read_text())
        cur.execute("RESET search_path")
    setup_conn.commit()
    bill([{"item_name": spare, "qty": 1, "unit_price": 50}], date="2025-07-11")
    t.check(g, "reinstalling keeps the setting, the history and the numbering",
            status()["enabled"] is True and before["enabled"] is True
            and t.one("SELECT count(*) FROM auto_serial_settings_history") == 1
            and t.one("SELECT max(serial_number) FROM purchaseunits") > last)

    # ── a number a piece already has is passed over ──────────────────
    # The screens never let a typed serial in; the existing function is called directly here to
    # plant two pieces on the next numbers, on an item of their own, after every other check.
    drawn, called = t.q("SELECT last_value, is_called FROM auto_serial_number_seq")[0]
    upcoming = drawn + 1 if called else drawn
    number = "AS-{:010d}".format
    planted = t.add_item(sale_price=1, name=t.name("AS PLANTED"))
    t.exec("SELECT create_purchase(%s, '2025-07-12', %s::jsonb, %s)", [vendor_id, json.dumps([{
        "item_name": planted, "qty": 2, "unit_price": 1,
        "serials": [{"serial": number(upcoming), "comment": ""}, {"serial": number(upcoming + 2), "comment": ""}]}]),
        t.user_id])
    made = bill([{"item_name": planted, "qty": 3, "unit_price": 1}], date="2025-07-12")
    given = [row[0] for row in t.q("SELECT u.serial_number FROM purchaseunits u JOIN purchaseitems pi "
                                   "ON pi.purchase_item_id = u.purchase_item_id WHERE pi.purchase_invoice_id = %s "
                                   "ORDER BY u.unit_id", [made])]
    t.check(g, "a number a piece already has is passed over, in number order",
            given == [number(upcoming + 1), number(upcoming + 3), number(upcoming + 4)], given)
    t.check(g, "the generator gives what it is asked for, and nothing for zero",
            t.one("SELECT cardinality(auto_serial_new_serials(0))") == 0
            and len(set(t.one("SELECT auto_serial_new_serials(5)"))) == 5)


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
    from _harness import DSN, RUN_TAG, Tester, _print_and_exit

    name = f"Auto Serials Suite {RUN_TAG}"
    call_command("provision_tenant", name, stdout=StringIO())
    company = Company.objects.get(name=name)
    user = get_user_model().objects.order_by("pk").first()
    conn = psycopg2.connect(**DSN)
    conn.autocommit = True
    setup_conn = psycopg2.connect(**DSN)
    t = Tester(conn, company.schema_name, user.pk, RUN_TAG)
    try:
        run(t, setup_conn)
    except Exception as exc:  # a crashing module is itself a failure
        import traceback
        t.check(GROUP, "module crashed", False,
                f"{type(exc).__name__}: {exc} | {traceback.format_exc().splitlines()[-3:]}")
    finally:
        conn.close()
        setup_conn.close()
        assert company.name.startswith("Auto Serials Suite ")
        reset_search_path()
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
