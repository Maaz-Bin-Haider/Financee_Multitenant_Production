#!/usr/bin/env python3
"""Items kept by quantity beside items kept by serial number, against a real PostgreSQL company schema.

A company with the option enters an item kept by serial number with its typed serials, as always, and
an item kept by quantity by item, quantity and price. The functions of add_auto_serial_items.sql turn
the lines by quantity of a bill, an opening stock load, a sale or a return into serial lines, and the
existing purchase, sale and return functions then save the whole document unchanged. This module
provisions a company of its own (the option is switched only while a company has no stock document),
commits its work so that two connections can race for the last pieces, and drops the company at the end.

It checks the switch and what it is refused with, the choice on an item and its lock, the line checks,
the plan's acceptance example with its exact figures, documents with both kinds of line through edits,
returns by invoice and by bill, an invoice and a return that keep their pieces, that no refusal about
a line by quantity names a serial, that a typed serial never looks like a generated one, that two
sales cannot take the same last pieces, and that the books and the stock agree afterwards.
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
GROUP = "items kept by quantity"
PATCH = ROOT / "tenancy/sql/add_auto_serial_items.sql"
GENERATED = re.compile(r"^AS-[0-9]{10}$")
NAMES_A_SERIAL = re.compile(r"AS-[0-9]{10}")
TABLES = ("auto_serial_items_settings", "auto_serial_items_settings_history", "auto_serial_items")
OFF = "Items kept by quantity are switched off for this company."
LOOK = "A serial number cannot be AS- and ten digits: those numbers are kept for the system."


def run(t, setup_conn):
    g = GROUP
    refusals = []

    def settings(enabled, actor="chosen items test", reason="disposable company"):
        return t.call_json("SELECT set_auto_serial_items_settings(%s::jsonb, %s, %s)",
                           [json.dumps({"enabled": enabled}), actor, reason])

    def refused(name, sql, params, contains):
        """A refusal in the database's own words."""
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
        return t.call_json("SELECT auto_serial_items_status_json()")

    def serials_of(sql, params):
        return [row[0] for row in t.q(sql, params)]

    def bill_pieces(invoice, item):
        return serials_of("SELECT u.serial_number::text FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                          "JOIN items i ON i.item_id = pi.item_id WHERE pi.purchase_invoice_id = %s AND i.item_name = %s "
                          "ORDER BY u.unit_id", [invoice, item])

    def sale_pieces(invoice, item, sold_only=True):
        return serials_of("SELECT u.serial_number::text FROM soldunits su JOIN salesitems si USING (sales_item_id) "
                          "JOIN purchaseunits u ON u.unit_id = su.unit_id JOIN items i ON i.item_id = si.item_id "
                          "WHERE si.sales_invoice_id = %s AND i.item_name = %s AND (su.status = 'Sold' OR NOT %s) "
                          "ORDER BY su.sold_unit_id", [invoice, item, sold_only])

    def in_stock(item):
        return t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                     "JOIN items i ON i.item_id = pi.item_id WHERE i.item_name = %s AND u.in_stock", [item])

    # ── a new company ────────────────────────────────────────────────
    state = status()
    t.check(g, "a new company starts with the option off and nothing recorded",
            state == {"enabled": False, "stock_documents": 0, "items_by_quantity": 0, "generated_pieces": 0,
                      "other_pieces": 0}, state)
    t.check(g, "a new company has empty tables of the option",
            all(t.one(f"SELECT count(*) FROM {table}") == 0 for table in TABLES))
    t.check(g, "the option adds no trigger",
            t.one("SELECT count(*) FROM pg_trigger tg JOIN pg_class c ON c.oid = tg.tgrelid "
                  "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = current_schema() "
                  "AND NOT tg.tgisinternal AND tg.tgname LIKE '%%auto_serial%%'") == 0)

    vendor, other_vendor = t.add_party("Vendor", name="ASI VENDOR"), t.add_party("Vendor", name="ASI OTHER VENDOR")
    customer, second = t.add_party("Customer", name="ASI CUSTOMER"), t.add_party("Customer", name="ASI SECOND CUSTOMER")
    shipping = t.add_party("Expense", name="ASI SHIPPING")
    a10, cover, cable = t.add_item(name="A10", sale_price=40000), t.add_item(name="COVER"), t.add_item(name="CABLE")
    tab = t.add_item(name="TAB")
    vendor_id, customer_id, second_id = t.party_id(vendor), t.party_id(customer), t.party_id(second)

    def phones(item, price, numbers):
        return {"item_name": item, "qty": len(numbers), "unit_price": price,
                "serials": [{"serial": number, "comment": ""} for number in numbers]}

    def counted(item, qty, price):
        return {"item_name": item, "qty": qty, "unit_price": price}

    def sold(item, price, numbers):
        return {"item_name": item, "qty": len(numbers), "unit_price": price, "serials": numbers}

    def buy(lines, date="2025-12-10", party_id=None):
        return t.exec("SELECT create_purchase(%s, %s, auto_serial_items_bill_lines(%s::jsonb), %s)",
                      [party_id or vendor_id, date, json.dumps(lines), t.user_id])

    def change_bill(invoice, lines, date="2025-12-10", party=None):
        return t.exec("SELECT update_purchase_invoice(%s, auto_serial_items_bill_lines(%s::jsonb, %s), %s, %s, %s)",
                      [invoice, json.dumps(lines), invoice, party or vendor, date, t.user_id])

    def sell(lines, date="2025-12-12", party_id=None):
        return t.exec("SELECT create_sale(%s, %s, auto_serial_items_sale_lines(%s::jsonb), %s)",
                      [party_id or customer_id, date, json.dumps(lines), t.user_id])

    def change_sale(invoice, lines, date="2025-12-12", party=None):
        return t.exec("SELECT update_sale_invoice(%s, auto_serial_items_sale_lines(%s::jsonb, %s), %s, %s, %s)",
                      [invoice, json.dumps(lines), invoice, party or customer, date, t.user_id])

    def come_back(typed, lines, party=None):
        return t.exec("SELECT create_sale_return(%s, auto_serial_items_sale_return_serials(%s, %s::jsonb, %s::jsonb), %s)",
                      [party or customer, party or customer, json.dumps(typed), json.dumps(lines), t.user_id])

    def go_back(typed, lines, party=None):
        return t.exec("SELECT create_purchase_return(%s, auto_serial_items_purchase_return_serials(%s, %s::jsonb, "
                      "%s::jsonb), %s)", [party or vendor, party or vendor, json.dumps(typed), json.dumps(lines), t.user_id])

    one_cover = [counted(cover, 1, 100)]
    for name, sql, params in (
        ("a bill", "SELECT auto_serial_items_bill_lines(%s::jsonb)", [json.dumps(one_cover)]),
        ("opening stock", "SELECT auto_serial_items_opening_data(%s::jsonb)", [json.dumps({"items": one_cover})]),
        ("a sale", "SELECT auto_serial_items_sale_lines(%s::jsonb)", [json.dumps(one_cover)]),
        ("a customer return", "SELECT auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb)",
         [customer, json.dumps([{"invoice_id": 1, "item_name": cover, "qty": 1}])]),
        ("a vendor return", "SELECT auto_serial_items_purchase_return_serials(%s, '[]', %s::jsonb)",
         [vendor, json.dumps([{"bill_id": 1, "item_name": cover, "qty": 1}])]),
        ("an item's choice", "SELECT set_auto_serial_items_kind(%s, true, %s)", [t.item_id(cover), t.user_id]),
    ):
        refused(f"switched off, {name} is refused", sql, params, "switched off")

    # ── the switch and what it is refused with ───────────────────────
    refused("an operator and reason are required",
            "SELECT set_auto_serial_items_settings('{\"enabled\": true}', ' ', 'x')", [], "operator and reason")
    refused("only known settings are accepted",
            "SELECT set_auto_serial_items_settings('{\"enabled\": true, \"x\": 1}', 'a', 'b')", [], "only known")
    refused("the setting is a true or false",
            "SELECT set_auto_serial_items_settings('{\"enabled\": \"yes\"}', 'a', 'b')", [], "only known")
    t.exec("SELECT set_auto_serial_settings('{\"enabled\": true}', 'chosen items test', 'combination')")
    refused("automatic serials for every item on, the option is refused",
            "SELECT set_auto_serial_items_settings('{\"enabled\": true}', 'a', 'b')", [], "Switch automatic serials off first")
    t.exec("SELECT set_auto_serial_settings('{\"enabled\": false}', 'chosen items test', 'combination')")
    t.exec("SELECT set_stock_location_settings(%s::jsonb, 'chosen items test', 'combination')",
           [json.dumps({"enabled": True, "starting_location": "ASI MAIN"})])
    refused("stock locations on, the option is refused",
            "SELECT set_auto_serial_items_settings('{\"enabled\": true}', 'a', 'b')", [], "Switch stock locations off first")
    t.exec("SELECT set_stock_location_settings('{\"enabled\": false}'::jsonb, 'chosen items test', 'combination')")
    t.check(g, "a refused switch changes nothing", status()["enabled"] is False
            and t.one("SELECT count(*) FROM auto_serial_items_settings_history") == 0)
    # The options the owner chose stay on beside it: shipping on purchase bills, linked expenses, invoice allocation.
    t.exec("SELECT set_invoice_allocations_enabled(true, 'chosen items test', 'combination')")
    t.exec("SELECT set_landed_cost_settings(%s::jsonb, 'chosen items test', 'combination')",
           [json.dumps({"attach_enabled": True, "bill_shipping_enabled": True, "shipping_party": shipping,
                        "paid_from_kind": "cash"})])
    state = settings(True, actor=" operator ", reason=" phones and accessories ")
    t.check(g, "with shipping on bills, linked expenses and invoice allocation on, the option switches on and the "
               "change is recorded with its reason",
            state == {"enabled": True}
            and t.q("SELECT actor, reason, old_settings, new_settings FROM auto_serial_items_settings_history")
            == [("operator", "phones and accessories", {"enabled": False}, {"enabled": True})], state)
    t.check(g, "switching on what is on records nothing", settings(True) == {"enabled": True}
            and t.one("SELECT count(*) FROM auto_serial_items_settings_history") == 1)
    t.check(g, "with the option on, every item is still kept by serial number",
            t.call_json("SELECT auto_serial_items_list_json()") == []
            and t.call_json("SELECT auto_serial_items_item_json(%s)", [t.item_id(a10)])
            == {"enabled": True, "by_quantity": False, "bought": False})

    # ── the choice on an item ────────────────────────────────────────
    refused("an unknown item has no choice", "SELECT set_auto_serial_items_kind(-1, true, %s)", [t.user_id],
            "Choose an item")
    for item in (cover, cable):
        t.exec("SELECT set_auto_serial_items_kind(%s, true, %s)", [t.item_id(item), t.user_id])
    t.check(g, "an item is set to be kept by quantity, with who chose it",
            t.call_json("SELECT auto_serial_items_item_json(%s)", [t.item_id(cover)])
            == {"enabled": True, "by_quantity": True, "bought": False}
            and t.q("SELECT chosen_by FROM auto_serial_items WHERE item_id = %s", [t.item_id(cover)]) == [(t.user_id,)])
    t.exec("SELECT set_auto_serial_items_kind(%s, true, %s)", [t.item_id(tab), t.user_id])
    t.exec("SELECT set_auto_serial_items_kind(%s, false, %s)", [t.item_id(tab), t.user_id])
    t.check(g, "and back to by serial number while it has not been bought",
            t.call_json("SELECT auto_serial_items_item_json(%s)", [t.item_id(tab)])["by_quantity"] is False
            and t.call_json("SELECT auto_serial_items_list_json()")
            == [{"item_name": "CABLE", "in_stock": 0}, {"item_name": "COVER", "in_stock": 0}])

    # ── the lines of a request ───────────────────────────────────────
    for name, lines, contains in (
        ("serials on a line by quantity", [dict(counted(cover, 1, 5), serials=["X1"])], '"COVER" is kept by quantity'),
        ("a quantity of zero", [counted(cover, 0, 5)], 'whole quantity from 1 to 10,000 for "COVER"'),
        ("a quantity with a fraction", [counted(cover, 1.5, 5)], "whole quantity from 1 to 10,000"),
        ("a quantity in words", [counted(cover, "two", 5)], "whole quantity from 1 to 10,000"),
        ("no quantity", [{"item_name": cover, "unit_price": 5}], "whole quantity from 1 to 10,000"),
        ("a quantity above 10,000", [counted(cover, 10001, 5)], "whole quantity from 1 to 10,000"),
        ("a negative price", [counted(cover, 1, -1)], 'price of zero or more for "COVER"'),
        ("a price in words", [counted(cover, 1, "cheap")], "price of zero or more"),
        ("more than 20,000 pieces", [counted(cover, 10000, 1), counted(cable, 10000, 1), counted(cover, 1, 1)],
         "at most 20,000 pieces"),
        ("a typed serial that looks generated", [phones(a10, 5, ["AS-0000000001"])], LOOK),
        ("the same in small letters and spaces", [sold(a10, 5, [" as-0000000001 "])], LOOK),
        # A quantity typed for an item kept by serial number never becomes stock without pieces.
        ("an item kept by serial number without a serial", [phones(a10, 5, [])],
         f'"{a10}" is kept by serial number: enter its serial numbers.'),
        ("an item kept by serial number sent as a quantity", [counted(a10.lower(), 2, 5)],
         f'"{a10}" is kept by serial number: enter its serial numbers.'),
        ("its serials sent as something else than a list", [dict(counted(a10, 2, 5), serials="IM-1")],
         "is kept by serial number: enter its serial numbers"),
    ):
        refused(f"a bill is refused for {name}", "SELECT auto_serial_items_bill_lines(%s::jsonb)", [json.dumps(lines)],
                contains)
    refused("and so is an opening stock load", "SELECT auto_serial_items_opening_data(%s::jsonb)",
            [json.dumps({"items": [{"item_name": a10, "unit_price": 5, "qty": 2}]})],
            "is kept by serial number: enter its serial numbers")
    refused("a line by quantity whose serials are not a list is refused too",
            "SELECT auto_serial_items_bill_lines(%s::jsonb)", [json.dumps([dict(counted(cover, 2, 5), serials="X1")])],
            '"COVER" is kept by quantity')
    for name, sql, params in (
        ("an opening stock load", "SELECT auto_serial_items_opening_data(%s::jsonb)",
         [json.dumps({"items": [phones(a10, 5, ["AS-0000000001"])]})]),
        ("a sale", "SELECT auto_serial_items_sale_lines(%s::jsonb)", [json.dumps([sold(a10, 5, ["AS-0000000001"])])]),
        ("a customer return", "SELECT auto_serial_items_sale_return_serials(%s, %s::jsonb, '[]')",
         [customer, json.dumps(["AS-0000000001"])]),
        ("a vendor return", "SELECT auto_serial_items_purchase_return_serials(%s, %s::jsonb, NULL)",
         [vendor, json.dumps(["AS-0000000001"])]),
    ):
        refused(f"{name} is refused for a typed serial that looks generated", sql, params, LOOK)
    typed_lines = [phones(a10, 30000, ["IM-90", "IM-91"]), {"item_name": "NOT AN ITEM", "qty": 1, "unit_price": 1},
                   "not a line"]
    t.check(g, "lines of items kept by serial number, and lines the screen will refuse itself, come back as sent",
            t.call_json("SELECT auto_serial_items_bill_lines(%s::jsonb)", [json.dumps(typed_lines)]) == typed_lines
            and t.call_json("SELECT auto_serial_items_sale_lines(%s::jsonb)", [json.dumps(typed_lines)]) == typed_lines
            and t.call_json("SELECT auto_serial_items_bill_lines('{\"a\": 1}'::jsonb)") == {"a": 1}
            and t.call_json("SELECT auto_serial_items_sale_return_serials(%s, %s::jsonb, '[]')",
                            [customer, json.dumps(["IM-90"])]) == ["IM-90"])
    filled = t.call_json("SELECT auto_serial_items_bill_lines(%s::jsonb)", [json.dumps(
        [dict(counted("cover", "3", "7.5"), shipping=2), phones(a10, 30000, ["IM-90"])])])
    t.check(g, "a line by quantity gets one generated serial a piece, the item's own name and keeps what else it carried",
            filled[0]["item_name"] == "COVER" and filled[0]["qty"] == 3 and filled[0]["shipping"] == 2
            and filled[0]["unit_price"] == "7.5" and len(filled[0]["serials"]) == 3
            and all(GENERATED.match(s["serial"]) and s["comment"] == "" for s in filled[0]["serials"])
            and filled[1] == phones(a10, 30000, ["IM-90"]), filled)

    checked = t.call_json("SELECT auto_serial_items_checked_lines(%s::jsonb)", [json.dumps(
        [dict(counted("cover", "3", "7.5"), shipping=2), phones(a10, 30000, ["IM-90"]), "not a line"])])
    t.check(g, "before the screen's own checks a line by quantity is checked and comes back without serials",
            checked == [{"item_name": "COVER", "qty": 3, "unit_price": "7.5", "shipping": 2, "serials": []},
                        phones(a10, 30000, ["IM-90"]), "not a line"], checked)
    refused("and a wrong one is refused there already", "SELECT auto_serial_items_checked_lines(%s::jsonb)",
            [json.dumps([dict(counted(cover, 2, 5), serials=[{"serial": "X1", "comment": ""}])])],
            '"COVER" is kept by quantity')
    t.check(g, "a load's lines by quantity may come without a price until the load's own check",
            t.call_json("SELECT auto_serial_items_checked_lines(%s::jsonb, false)",
                        [json.dumps([{"item_name": cover, "qty": 2}])])
            == [{"item_name": "COVER", "qty": 2, "serials": []}])

    # ── the plan's acceptance example, through SQL alone ─────────────
    opening = t.call_json("SELECT create_opening_stock(auto_serial_items_opening_data(%s::jsonb))", [json.dumps({
        "as_of_date": "2025-12-01", "created_by_id": str(t.user_id),
        "items": [{"item_name": a10, "unit_price": 30000, "comment": "",
                   "serials": [{"serial": "IM-1", "comment": ""}, {"serial": "IM-2", "comment": ""}]},
                  {"item_name": cover, "qty": 10, "unit_price": 400}]})])
    t.check(g, "example 1: opening stock of 2 A10 by serial and 10 COVER by quantity is saved",
            opening.get("status") == "success" and in_stock(a10) == 2 and in_stock(cover) == 10, opening)
    opening_id = opening.get("opening_stock_id")
    bill = buy([phones(a10, 32000, ["IM-3", "IM-4", "IM-5"]), counted(cover, 20, 500)])
    t.check(g, "example 2: one bill holds 3 A10 with their typed serials and 20 COVER with generated ones, 106,000",
            float(t.one("SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [bill])) == 106000
            and bill_pieces(bill, a10) == ["IM-3", "IM-4", "IM-5"]
            and len(bill_pieces(bill, cover)) == 20 and all(GENERATED.match(s) for s in bill_pieces(bill, cover)))
    sale = sell([sold(a10, 40000, ["IM-4"]), counted(cover, 15, 900)])
    cogs = "SELECT COALESCE(sum(jl.debit - jl.credit), 0)::float FROM journallines jl JOIN chartofaccounts c " \
           "USING (account_id) WHERE c.account_name ILIKE '%%cost of goods%%'"
    taken = sale_pieces(sale, cover)
    t.check(g, "example 3: the sale takes IM-4 and the 15 oldest covers, the 10 of opening stock and 5 of the bill",
            float(t.one("SELECT total_amount FROM salesinvoices WHERE sales_invoice_id = %s", [sale])) == 53500
            and sale_pieces(sale, a10) == ["IM-4"] and len(taken) == 15
            and taken[:10] == bill_pieces(opening_id, cover) and taken[10:] == bill_pieces(bill, cover)[:5], taken)
    t.check(g, "example 3: cost of goods sold is 32,000 + 10 x 400 + 5 x 500 = 38,500", t.one(cogs) == 38500, t.one(cogs))
    returned = come_back(["IM-4"], [{"invoice_id": sale, "item_name": cover, "qty": 3}])
    t.exec("SELECT set_return_date('sale', %s, '2025-12-14')", [returned])
    back = t.q("SELECT r.serial_number::text, r.sold_price::float, r.cost_price::float FROM salesreturnitems r "
               "WHERE r.sales_return_id = %s ORDER BY r.return_item_id", [returned])
    t.check(g, "example 4: the customer return brings back IM-4 and the 3 covers taken last, at 500 each: 42,700",
            back == [("IM-4", 40000.0, 32000.0)] + [(s, 900.0, 500.0) for s in reversed(taken[-3:])]
            and float(t.one("SELECT total_amount FROM salesreturns WHERE sales_return_id = %s", [returned])) == 42700
            and t.one(cogs) == 5000, back)
    sent = go_back(["IM-5"], [{"bill_id": bill, "item_name": cover, "qty": 4}])
    t.exec("SELECT set_return_date('purchase', %s, '2025-12-15')", [sent])
    t.check(g, "example 5: the return to the vendor sends back IM-5 and 4 covers of that bill: 34,000",
            float(t.one("SELECT total_amount FROM purchasereturns WHERE purchase_return_id = %s", [sent])) == 34000
            and t.one("SELECT count(*) FROM purchasereturnitems r JOIN purchaseunits u ON u.serial_number = r.serial_number "
                      "JOIN purchaseitems pi USING (purchase_item_id) WHERE r.purchase_return_id = %s "
                      "AND pi.purchase_invoice_id = %s", [sent, bill]) == 5)
    worth = float(t.one("SELECT COALESCE(sum(purchase_price), 0) FROM stock_worth_report"))
    stock_account = float(t.one("SELECT COALESCE(sum(jl.debit - jl.credit), 0) FROM journallines jl "
                                "JOIN chartofaccounts c USING (account_id) WHERE c.account_name = 'Inventory'"))
    t.check(g, "example 6: stock is 4 A10 and 14 COVER, all covers from the bill, worth 131,000 as the stock account says",
            in_stock(a10) == 4 and in_stock(cover) == 14 and worth == 131000 and stock_account == 131000
            and t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                      "WHERE u.in_stock AND pi.purchase_invoice_id = %s AND pi.item_id = %s", [bill, t.item_id(cover)]) == 14,
            (in_stock(a10), in_stock(cover), worth, stock_account))
    month = t.call_json("SELECT auto_serial_income_statement('2025-12-01', '2025-12-31')")
    t.check(g, "example 7: December's Income Statement shows sales 10,800, cost of goods sold 5,000, gross profit 5,800",
            (float(month["total_sales"]), float(month["total_cogs"]), float(month["gross_profit"]))
            == (10800.0, 5000.0, 5800.0), month)
    t.check(g, "the items kept by quantity are listed with their stock",
            t.call_json("SELECT auto_serial_items_list_json()")
            == [{"item_name": "CABLE", "in_stock": 0}, {"item_name": "COVER", "in_stock": 14}])

    # ── the choice is locked once the item is bought ─────────────────
    refused("a bought item kept by quantity cannot go back to serial numbers",
            "SELECT set_auto_serial_items_kind(%s, false, %s)", [t.item_id(cover), t.user_id],
            '"COVER" has already been bought')
    refused("a bought item kept by serial number cannot become one kept by quantity",
            "SELECT set_auto_serial_items_kind(%s, true, %s)", [t.item_id(a10), t.user_id], '"A10" has already been bought')
    t.check(g, "choosing again what the item already is changes nothing and is not refused",
            t.call_json("SELECT set_auto_serial_items_kind(%s, true, %s)", [t.item_id(cover), t.user_id])
            == {"enabled": True, "by_quantity": True, "bought": True})
    refused("the option cannot be switched off once the company has documents",
            "SELECT set_auto_serial_items_settings('{\"enabled\": false}', 'a', 'b')", [], "only while the company has no")

    # ── a bill with both kinds of line, edited ───────────────────────
    second_bill = buy([phones(tab, 700, ["TB-1", "TB-2"]), counted(cable, 10, 20), counted(cable, 4, 25)],
                      date="2025-12-11")
    first_cables = bill_pieces(second_bill, cable)
    t.check(g, "one item by quantity on two lines at two prices keeps a line for each",
            t.q("SELECT quantity, unit_price::float FROM purchaseitems WHERE purchase_invoice_id = %s AND item_id = %s "
                "ORDER BY purchase_item_id", [second_bill, t.item_id(cable)]) == [(10, 20.0), (4, 25.0)])
    change_bill(second_bill, [phones(tab, 710, ["TB-1", "TB-3"]), counted(cable, 12, 20), counted(cable, 3, 25)],
                date="2025-12-11")
    now = bill_pieces(second_bill, cable)
    t.check(g, "an edited bill keeps every piece of its lines by quantity and adds a new one for the extra piece",
            sorted(bill_pieces(second_bill, tab)) == ["TB-1", "TB-3"] and len(now) == 15
            and set(first_cables) <= set(now) and all(GENERATED.match(s) for s in now)
            and t.q("SELECT quantity, unit_price::float FROM purchaseitems WHERE purchase_invoice_id = %s AND item_id = %s "
                    "ORDER BY purchase_item_id", [second_bill, t.item_id(cable)]) == [(12, 20.0), (3, 25.0)], now)
    cable_sale = sell([counted(cable, 4, 60), sold(tab, 900, ["TB-1"])], date="2025-12-13")
    t.check(g, "a sale of an item by quantity takes its oldest pieces, at the first line's price first",
            sale_pieces(cable_sale, cable) == first_cables[:4])
    refused("a quantity below what is sold is refused in quantities",
            "SELECT auto_serial_items_bill_lines(%s::jsonb, %s)",
            [json.dumps([phones(tab, 710, ["TB-1", "TB-3"]), counted(cable, 3, 20)]), second_bill],
            '4 of "CABLE" on this bill are already sold, returned or held on a draft, so its quantity cannot go below 4.')
    refused("dropping an item by quantity some of whose pieces are sold is refused in quantities",
            "SELECT auto_serial_items_bill_lines(%s::jsonb, %s)",
            [json.dumps([phones(tab, 710, ["TB-1", "TB-3"])]), second_bill], 'so its quantity cannot go below 4.')
    change_bill(second_bill, [phones(tab, 710, ["TB-1", "TB-3"]), counted(cable, 6, 21)], date="2025-12-11")
    t.check(g, "lowering a quantity keeps the sold pieces and the oldest of the rest",
            len(bill_pieces(second_bill, cable)) == 6 and set(first_cables[:4]) <= set(bill_pieces(second_bill, cable))
            and in_stock(cable) == 2)

    # ── a sale with both kinds of line, edited ───────────────────────
    refused("a sale of more than is in stock is refused in quantities",
            "SELECT auto_serial_items_sale_lines(%s::jsonb)", [json.dumps([counted(cable, 3, 60)])],
            'Only 2 of "CABLE" are in stock; this sale needs 3.')
    refused("and over two lines of the same item",
            "SELECT auto_serial_items_sale_lines(%s::jsonb)",
            [json.dumps([counted(cable, 2, 60), sold(tab, 900, ["TB-3"]), counted(cable, 1, 55)])],
            'Only 2 of "CABLE" are in stock; this sale needs 3.')
    refused("a sale's line by quantity needs a price above zero",
            "SELECT auto_serial_items_sale_lines(%s::jsonb)", [json.dumps([counted(cable, 1, 0)])],
            'Enter a price above zero for "CABLE".')
    refused("and the question before a sale refuses it the same way",
            "SELECT auto_serial_items_sale_preview_json(%s::jsonb)", [json.dumps([counted(cable, 1, 0)])],
            'Enter a price above zero for "CABLE".')
    preview = t.call_json("SELECT auto_serial_items_sale_preview_json(%s::jsonb)",
                          [json.dumps([sold(tab, 900, ["TB-3"]), counted(cable, 2, 60), counted(cable, 5, 55)])])
    t.check(g, "before a sale, each line by quantity reads what it would take and what that costs; a short line "
               "says how few there are",
            [(line["item_name"], line["qty"], float(line["unit_price"]), line["pieces"]) for line in preview]
            == [("CABLE", 2, 60.0, 2), ("CABLE", 5, 55.0, 0)]
            and float(preview[0]["cost"]) == float(t.one(
                "SELECT sum(pi.unit_price) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                "WHERE pi.item_id = %s AND u.in_stock", [t.item_id(cable)]))
            and float(preview[0]["final_cost"]) >= float(preview[0]["cost"])
            and "AS-" not in json.dumps(preview), str(preview))
    t.check(g, "and a sale with typed serials alone has nothing to read",
            t.call_json("SELECT auto_serial_items_sale_preview_json(%s::jsonb)",
                        [json.dumps([sold(tab, 900, ["TB-3"])])]) == [])
    change_sale(cable_sale, [counted(cable, 6, 60), sold(tab, 900, ["TB-3"])], date="2025-12-13")
    t.check(g, "an edited sale keeps the pieces it has, takes the next oldest and swaps the typed serial",
            sale_pieces(cable_sale, cable)[:4] == first_cables[:4] and len(sale_pieces(cable_sale, cable)) == 6
            and sale_pieces(cable_sale, tab) == ["TB-3"] and in_stock(cable) == 0)
    change_sale(cable_sale, [counted(cable, 3, 60), sold(tab, 900, ["TB-3"])], date="2025-12-13")
    t.check(g, "lowering a sale's quantity gives back the pieces taken last",
            sale_pieces(cable_sale, cable) == first_cables[:3] and in_stock(cable) == 3)

    # ── returns with both kinds of line ──────────────────────────────
    for name, sql, params, contains in (
        ("more than the invoice has left", "SELECT auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb)",
         [customer, json.dumps([{"invoice_id": cable_sale, "item_name": cable, "qty": 4}])],
         f'Invoice #{cable_sale} has only 3 of "CABLE" left to return.'),
        ("an invoice of another customer", "SELECT auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb)",
         [second, json.dumps([{"invoice_id": cable_sale, "item_name": cable, "qty": 1}])],
         f"Invoice #{cable_sale} is not a sale to this customer."),
        ("an item kept by serial number on a line by quantity",
         "SELECT auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb)",
         [customer, json.dumps([{"invoice_id": cable_sale, "item_name": tab, "qty": 1}])],
         '"TAB" is kept by serial number'),
        ("an unknown item", "SELECT auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb)",
         [customer, json.dumps([{"invoice_id": cable_sale, "item_name": "NOT AN ITEM", "qty": 1}])],
         'Item "NOT AN ITEM" was not found.'),
        ("an unknown customer", "SELECT auto_serial_items_sale_return_serials('NOBODY', '[]', %s::jsonb)",
         [json.dumps([{"invoice_id": cable_sale, "item_name": cable, "qty": 1}])], 'Customer "NOBODY" was not found.'),
    ):
        refused(f"a customer return is refused for {name}", sql, params, contains)
    for name, params, contains in (
        ("more than the bill has in stock", [vendor, json.dumps([{"bill_id": second_bill, "item_name": cable, "qty": 4}])],
         f'Bill #{second_bill} has only 3 of "CABLE" in stock to return.'),
        ("a bill of another vendor", [other_vendor, json.dumps([{"bill_id": second_bill, "item_name": cable, "qty": 1}])],
         f"Bill #{second_bill} is not a purchase from this vendor."),
        ("an item kept by serial number on a line by quantity",
         [vendor, json.dumps([{"bill_id": second_bill, "item_name": tab, "qty": 1}])], '"TAB" is kept by serial number'),
    ):
        refused(f"a vendor return is refused for {name}",
                "SELECT auto_serial_items_purchase_return_serials(%s, '[]', %s::jsonb)", params, contains)

    cable_return = come_back(["TB-3"], [{"invoice_id": cable_sale, "item_name": cable, "qty": 1}])
    t.check(g, "a customer return with a typed serial and a line by quantity brings both back",
            serials_of("SELECT serial_number::text FROM salesreturnitems WHERE sales_return_id = %s ORDER BY return_item_id",
                       [cable_return]) == ["TB-3", first_cables[2]]
            and t.call_json("SELECT auto_serial_items_sale_return_lines_json(%s)", [cable_return])
            == [{"invoice_id": cable_sale, "item_name": "CABLE", "qty": 1, "unit_price": 60.0, "amount": 60.0}])
    t.exec("SELECT update_sale_return(%s, auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb, %s), %s)",
           [cable_return, customer, json.dumps([{"invoice_id": cable_sale, "item_name": cable, "qty": 2}]), cable_return,
            t.user_id])
    t.check(g, "an edited return keeps its piece, takes one more of the invoice and lets the typed serial go",
            serials_of("SELECT serial_number::text FROM salesreturnitems WHERE sales_return_id = %s ORDER BY return_item_id",
                       [cable_return]) == [first_cables[2], first_cables[1]]
            and sale_pieces(cable_sale, tab) == ["TB-3"] and sale_pieces(cable_sale, cable) == first_cables[:1])
    t.check(g, "what the customer can still return of items by quantity is counted by invoice, the open return included",
            [(r["invoice_id"], r["item_name"], r["returnable"])
             for r in t.call_json("SELECT auto_serial_items_sale_returnable_json(%s, %s)", [customer, cable_return])]
            == [(cable_sale, "CABLE", 3), (sale, "COVER", 12)])

    # An invoice one of whose pieces came back keeps its lines; its note can change.
    same = [counted(cable, 3, 60), sold(tab, 900, ["TB-3"])]
    kept = t.call_json("SELECT auto_serial_items_sale_lines(%s::jsonb, %s)", [json.dumps(same), cable_sale])
    current = t.call_json("SELECT get_current_sale(%s)", [cable_sale])["items"]
    t.check(g, "an invoice with a returned piece gets back exactly the pieces its lines by quantity hold",
            [(line["item_name"], line["qty"], sorted(line["serials"])) for line in kept]
            == [(line["item_name"], line["qty"], sorted(line["serials"])) for line in current], (kept, current))
    refused("and a change to such a line is refused in items",
            "SELECT auto_serial_items_sale_lines(%s::jsonb, %s)",
            [json.dumps([counted(cable, 2, 60), sold(tab, 900, ["TB-3"])]), cable_sale],
            f"Sale invoice #{cable_sale} cannot be changed or deleted: a piece on it has been through a customer return.")
    refused("as is a line by quantity added to it",
            "SELECT auto_serial_items_sale_lines(%s::jsonb, %s)", [json.dumps(same + [counted(cover, 1, 900)]), cable_sale],
            "a piece on it has been through a customer return.")

    # A return one of whose pieces by quantity was sold again keeps its pieces. Among the pieces of one
    # bill line a piece that came back from a customer is taken last, so four of the five in stock reach one.
    t.check(g, "the return can be changed while its pieces are in stock",
            t.one("SELECT auto_serial_items_sale_return_blocked(%s)", [cable_return]) is None)
    again = sell([counted(cable, 4, 70)], date="2025-12-14", party_id=second_id)
    t.check(g, "a later sale takes the pieces never returned first, then one that came back",
            sale_pieces(again, cable) == first_cables[3:6] + [first_cables[1]], sale_pieces(again, cable))
    blocked = t.one("SELECT auto_serial_items_sale_return_blocked(%s)", [cable_return])
    t.check(g, "the return is then held, counted, with the sale to undo first",
            blocked == f"1 of this return's pieces has been sold again, so the return cannot be changed or deleted. "
                       f"Undo sale invoice #{again} first.", blocked)
    refusals.append(blocked)
    refused("a change to that return is refused in quantities",
            "SELECT auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb, %s)",
            [customer, json.dumps([{"invoice_id": cable_sale, "item_name": cable, "qty": 1}]), cable_return],
            "1 of this return's pieces has been sold again")
    t.check(g, "the same return sent again as it is, is not refused: its files can still be saved",
            sorted(t.call_json("SELECT auto_serial_items_sale_return_serials(%s, '[]', %s::jsonb, %s)",
                               [customer, json.dumps([{"invoice_id": cable_sale, "item_name": cable, "qty": 2}]),
                                cable_return])) == sorted([first_cables[2], first_cables[1]]))
    refused("that return left with typed serials alone is refused in quantities too",
            "SELECT auto_serial_items_sale_return_serials(%s, '[]', '[]', %s)", [customer, cable_return],
            "1 of this return's pieces has been sold again")
    refused("so is any change at all, as a delete is",
            "SELECT auto_serial_items_sale_return_guard(%s)", [cable_return],
            "1 of this return's pieces has been sold again")
    saved_pieces = json.dumps([row[0] for row in t.q(
        "SELECT serial_number::text FROM salesreturnitems WHERE sales_return_id = %s", [cable_return])])
    saved_date = t.one("SELECT return_date FROM salesreturns WHERE sales_return_id = %s", [cable_return])
    refused("and another date for it",
            "SELECT auto_serial_items_sale_return_guard(%s, %s::jsonb, %s::date + 1)",
            [cable_return, saved_pieces, saved_date], "1 of this return's pieces has been sold again")
    t.ok(g, "the same pieces on the same date pass the guard",
         "SELECT auto_serial_items_sale_return_guard(%s, %s::jsonb, %s::date)", [cable_return, saved_pieces, saved_date])
    t.ok(g, "and a return nothing stands on passes it whatever changes",
         "SELECT auto_serial_items_sale_return_guard(%s)", [returned])
    t.check(g, "a return whose typed serial was sold again is left to the existing refusal",
            t.one("SELECT auto_serial_items_sale_return_blocked(%s)", [returned]) is None)

    vendor_return = go_back(["TB-1"], [{"bill_id": second_bill, "item_name": cable, "qty": 1}])
    t.check(g, "a return to the vendor with a typed serial and a line by quantity sends both back",
            t.call_json("SELECT auto_serial_items_purchase_return_lines_json(%s)", [vendor_return])
            == [{"bill_id": second_bill, "item_name": "CABLE", "qty": 1, "unit_price": 21.0, "amount": 21.0}]
            and t.one("SELECT count(*) FROM purchasereturnitems WHERE purchase_return_id = %s", [vendor_return]) == 2
            and [(r["bill_id"], r["item_name"], r["returnable"])
                 for r in t.call_json("SELECT auto_serial_items_bill_returnable_json(%s, %s)", [vendor, vendor_return])]
            == [(second_bill, "CABLE", 1), (bill, "COVER", 14)])
    blocked = t.one("SELECT auto_serial_items_sale_return_blocked(%s)", [cable_return])
    t.check(g, "a customer return whose piece went back to the vendor names the purchase return to undo first",
            blocked == f"1 of this return's pieces has gone back to the vendor, so the return cannot be changed or "
                       f"deleted. Undo purchase return #{vendor_return} first.", blocked)
    refusals.append(blocked)

    # ── shipping on a bill reaches every piece of both kinds ─────────
    shipped = t.call_json("SELECT auto_serial_items_bill_lines(%s::jsonb)", [json.dumps(
        [dict(phones(tab, 700, ["TB-9"]), shipping=30), dict(counted(cable, 5, 20), shipping=2)])])
    shipped_bill = t.exec("SELECT create_purchase(%s, '2025-12-16', %s::jsonb, %s)",
                          [vendor_id, json.dumps(shipped), t.user_id])
    t.exec("SELECT save_landed_cost_bill_shipping(%s, %s::jsonb, %s::jsonb, %s)",
           [shipped_bill, json.dumps(shipped), json.dumps({"kind": "cash"}), t.user_id])
    t.check(g, "shipping per piece on a bill with both kinds of line is linked to each piece: 30 + 5 x 2",
            float(t.one("SELECT COALESCE(sum(s.amount), 0) FROM landed_cost_shares() s JOIN purchaseunits u USING (unit_id) "
                        "JOIN purchaseitems pi USING (purchase_item_id) WHERE pi.purchase_invoice_id = %s",
                        [shipped_bill])) == 40.0)
    panel = t.call_json("SELECT auto_serial_items_bill_cost_json(%s)", [shipped_bill])
    rows = panel["serials"]
    t.check(g, "the bill's linked expenses read the tablet as its serial and the cables as one row for the line",
            len(rows) == 2 and rows[0]["serial"] == "TB-9" and float(rows[0]["expenses"]) == 30.0
            and rows[1] == {"by_quantity": True, "item_name": cable, "qty": 5, "purchase_cost": rows[1]["purchase_cost"],
                            "expenses": rows[1]["expenses"], "final_cost": rows[1]["final_cost"],
                            "in_stock": 5, "sold": 0, "returned": 0}
            and (float(rows[1]["purchase_cost"]), float(rows[1]["expenses"]), float(rows[1]["final_cost"])) == (20.0, 2.0, 22.0)
            and float(panel["expense_total"]) == 40.0 and float(panel["final_total"]) == 700 + 100 + 40
            and "AS-" not in json.dumps(panel), str(panel)[:500])
    t.check(g, "and a bill that does not exist has none", t.one("SELECT auto_serial_items_bill_cost_json(-1)") is None)

    # ── two sales cannot take the same last pieces ───────────────────
    import psycopg2
    from _harness import DSN
    left = in_stock(cable)
    rival_conn = psycopg2.connect(**DSN)
    try:
        own = t.conn.cursor()
        rival = rival_conn.cursor()
        own.execute("BEGIN")
        own.execute(f'SET LOCAL search_path TO "{t.schema}", public')
        own.execute("SELECT create_sale(%s, '2025-12-17', auto_serial_items_sale_lines(%s::jsonb), %s)",
                    [customer_id, json.dumps([counted(cable, left, 60)]), t.user_id])
        winner = own.fetchone()[0]

        def rival_sale():
            rival.execute(f'SET search_path TO "{t.schema}", public')
            try:
                rival.execute("SELECT create_sale(%s, '2025-12-17', auto_serial_items_sale_lines(%s::jsonb), %s)",
                              [second_id, json.dumps([counted(cable, left, 60)]), t.user_id])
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
                answer == f'Only 0 of "CABLE" are in stock; this sale needs {left}.', answer)
        t.check(g, "the first sale has the pieces", len(sale_pieces(winner, cable)) == left and in_stock(cable) == 0)

        # The screens hold the company's lock for the whole of one save.
        own.execute(f'SET search_path TO "{t.schema}", public')
        own.execute("SELECT auto_serial_items_hold()")

        def rival_hold():
            rival.execute(f'SET search_path TO "{t.schema}", public')
            rival.execute("SELECT auto_serial_items_hold()")
            rival.execute("SELECT auto_serial_items_release()")
            rival_conn.commit()
            return "held"

        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(rival_hold)
            time.sleep(1.0)
            t.check(g, "a second save waits while the first holds the company's lock", not waiting.done())
            own.execute("SELECT auto_serial_items_release()")
            released = own.fetchone()[0]
            t.check(g, "and goes on once the first lets go", waiting.result(timeout=30) == "held" and released is True)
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
    t.check(g, "Stock Worth still equals the stock account",
            t.one("SELECT COALESCE(sum(purchase_price), 0) FROM stock_worth_report")
            == t.one("SELECT COALESCE(sum(jl.debit - jl.credit), 0) FROM journallines jl "
                     "JOIN chartofaccounts c USING (account_id) WHERE c.account_name = 'Inventory'"))
    t.check(g, "every piece of an item kept by quantity has a generated serial, and no other piece has one",
            t.q("SELECT auto_serial_items_by_quantity(pi.item_id), u.serial_number ~ '^AS-[0-9]{10}$', count(*) > 0 "
                "FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) GROUP BY 1, 2 ORDER BY 1")
            == [(False, False, True), (True, True, True)])
    state = status()
    t.check(g, "the status counts the items and the pieces of each kind",
            state["enabled"] is True and state["items_by_quantity"] == 2 and state["generated_pieces"] > 0
            and state["other_pieces"] > 0 and state["stock_documents"] > 0, state)
    t.check(g, "no refusal about a line by quantity names a generated serial",
            not any(NAMES_A_SERIAL.search(m or "") for m in refusals),
            [m for m in refusals if NAMES_A_SERIAL.search(m or "")])

    # ── both options on at once is refused wherever a serial is worked out ──
    with setup_conn.cursor() as cur:
        cur.execute(f'SET search_path TO "{t.schema}", public')
        cur.execute("INSERT INTO auto_serial_settings (singleton, enabled) VALUES (true, true) "
                    "ON CONFLICT (singleton) DO UPDATE SET enabled = true")
    setup_conn.commit()
    refused("with automatic serials for every item forced on as well, a sale is refused",
            "SELECT auto_serial_items_sale_lines(%s::jsonb)", [json.dumps([counted(cover, 1, 900)])],
            "are both switched on")
    with setup_conn.cursor() as cur:
        cur.execute("UPDATE auto_serial_settings SET enabled = false")
    setup_conn.commit()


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

    name = f"Chosen Items Suite {RUN_TAG}"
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
        assert company.name.startswith("Chosen Items Suite ")
        reset_search_path()
        with connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA "{company.schema_name}" CASCADE')
        company.delete()
        reset_search_path()
    return _print_and_exit([(company.schema_name, r) for r in t.results])


if __name__ == "__main__":
    if not PATCH.exists():
        print("SKIP: the historical runtime predates items kept by quantity.")
        raise SystemExit(0)
    raise SystemExit(main())
