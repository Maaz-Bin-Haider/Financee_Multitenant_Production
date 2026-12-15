#!/usr/bin/env python3
"""Stock locations against real PostgreSQL tenant schemas.

The tracking rule, locations, the location of a purchase bill, shipping,
receiving, undoing and cancelling, and above all that a location never posts
and never changes stock: the books, the stock and every existing stock report
are compared before and after every location action.
"""

import json
from pathlib import Path
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "stock locations"
SETTINGS = "SELECT set_stock_location_settings(%s::jsonb, 'stock locations test', 'disposable fixture')"
OFF = "switched off"
# Every table of the feature, parents first.
TABLES = ("stock_locations", "stock_location_settings", "stock_location_settings_history",
          "stock_location_bills", "stock_location_transfers", "stock_location_transfer_units",
          "stock_location_history", "stock_location_requests")


def snapshot(t):
    """Every stock location row of this company, to put back after a module has had the tables to itself."""
    return {table: t.one(f"SELECT COALESCE(jsonb_agg(to_jsonb(r)), '[]'::jsonb)::text FROM {table} r")
            for table in TABLES}


def clear(t):
    for table in reversed(TABLES):
        t.exec(f"DELETE FROM {table}")


def restore(t, saved):
    clear(t)
    for table in TABLES:
        t.exec(f"INSERT INTO {table} OVERRIDING SYSTEM VALUE "
               f"SELECT * FROM jsonb_populate_recordset(NULL::{table}, %s::jsonb)", [saved[table]])


def ledger(t):
    """Everything a location must leave alone: journals, party balances, cost of goods sold, stock, serial
    states, documents, the stock reports, Stock Worth and the dashboard's stock and sales figures."""
    return t.q("""
        SELECT 'journals', count(*), md5(COALESCE(string_agg(to_jsonb(j)::text, ',' ORDER BY journal_id), ''))
        FROM journalentries j
        UNION ALL SELECT 'lines', count(*), md5(COALESCE(string_agg(to_jsonb(j)::text, ',' ORDER BY line_id), ''))
        FROM journallines j
        UNION ALL SELECT 'movements', count(*), md5(COALESCE(string_agg(to_jsonb(m)::text, ',' ORDER BY movement_id), ''))
        FROM stockmovements m
        UNION ALL SELECT 'units', count(*), md5(COALESCE(string_agg(to_jsonb(u)::text, ',' ORDER BY unit_id), ''))
        FROM purchaseunits u
        UNION ALL SELECT 'bills', count(*), md5(COALESCE(string_agg(to_jsonb(b)::text, ',' ORDER BY purchase_invoice_id), ''))
        FROM purchaseinvoices b
        UNION ALL SELECT 'sold', count(*), md5(COALESCE(string_agg(to_jsonb(s)::text, ',' ORDER BY sold_unit_id), ''))
        FROM soldunits s
        UNION ALL SELECT 'returned', count(*), md5(COALESCE(string_agg(to_jsonb(r)::text, ',' ORDER BY return_item_id), ''))
        FROM purchasereturnitems r
        UNION ALL SELECT 'trial balance', count(*), md5(COALESCE(string_agg(to_jsonb(v)::text, ',' ORDER BY to_jsonb(v)::text), ''))
        FROM vw_trial_balance v
        UNION ALL SELECT 'stock summary', count(*), md5(COALESCE(string_agg(to_jsonb(v)::text, ',' ORDER BY to_jsonb(v)::text), ''))
        FROM stock_summary() v
        UNION ALL SELECT 'stock report', count(*), md5(COALESCE(string_agg(to_jsonb(v)::text, ',' ORDER BY to_jsonb(v)::text), ''))
        FROM stock_report v
        UNION ALL SELECT 'stock worth', count(*), md5(COALESCE(string_agg(to_jsonb(v)::text, ',' ORDER BY to_jsonb(v)::text), ''))
        FROM stock_worth_report v
        UNION ALL SELECT 'party balances', count(*), md5(COALESCE(string_agg(b.party_id || ':' || b.balance, ',' ORDER BY b.party_id), ''))
        FROM (SELECT party_id, sum(debit - credit) AS balance FROM journallines WHERE party_id IS NOT NULL GROUP BY party_id) b
        UNION ALL SELECT 'cost of goods sold', count(*), md5(COALESCE(sum(l.debit - l.credit), 0)::text)
        FROM journallines l JOIN chartofaccounts a USING (account_id) WHERE a.account_name ILIKE 'cost of goods sold'
        UNION ALL SELECT 'dashboard', 2, md5(concat(fn_dash_stock_kpi(), fn_dash_sales_today_kpi()))
        -- These lists give equal figures in no fixed order, which changes with the query plan. They are
        -- compared as sets: every moving item, and an alert by its balance rather than by which of two
        -- customers owing the same it names.
        UNION ALL SELECT 'dashboard lists', count(*), md5(COALESCE(string_agg(d.entry, ',' ORDER BY d.entry), ''))
        FROM (SELECT 'low ' || value AS entry FROM jsonb_array_elements_text(fn_dash_low_stock_items()::jsonb)
              UNION ALL SELECT 'stale ' || value FROM jsonb_array_elements_text(fn_dash_stale_stock()::jsonb)
              UNION ALL SELECT 'fast ' || value
                        FROM jsonb_array_elements_text(fn_dash_fast_moving_items(p_limit => 1000000)::jsonb)
              UNION ALL SELECT concat_ws(' ', 'alert', value->>'icon', split_part(value->>'message', ' — ', 1))
                        FROM jsonb_array_elements(fn_dash_smart_alerts()::jsonb)) d
    """)


def run(t):
    g = GROUP
    saved = snapshot(t)
    try:
        clear(t)
        exercise(t)
    finally:
        restore(t, saved)
    t.assert_tb(g, "the stock locations lifecycle")
    t.no_empty_journals(g, "stock locations")


def exercise(t):
    g = GROUP

    def books():
        return ledger(t)

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def location(**change):
        return t.call_json("SELECT save_stock_location(%s::jsonb, %s)", [json.dumps(change), t.user_id])

    def location_id(name):
        return t.one("SELECT location_id FROM stock_locations WHERE upper(location_name) = upper(%s)", [name])

    def where(serial):
        """(location name, name of the location it is in shipping to or None, stock state)"""
        found = t.call_json("SELECT stock_location_serial_json(%s)", [serial])
        return (found["location"], found["to_location"] if found["in_shipping"] else None, found["state"])

    def counts(item):
        """{place: pieces in stock} for one item; 'shipping' counts pieces on the way."""
        return dict(t.q("""
            SELECT CASE WHEN u.transfer_id IS NULL THEN l.location_name ELSE 'shipping' END, count(*)::int
            FROM stock_location_units u JOIN stock_locations l ON l.location_id = u.location_id
            WHERE u.item_name = %s AND u.stock_state = 'in_stock' GROUP BY 1""", [item]))

    def ship(origin, target, serials, date="2025-07-05", note="", key=None):
        return ["SELECT create_stock_location_transfer(%s,%s,%s,%s,%s,%s,%s)",
                [location_id(origin), location_id(target), date, note, serials, t.user_id, key or str(uuid4())]]

    def shipped(origin, target, serials, **options):
        return t.call_json(*ship(origin, target, serials, **options))

    def receive(transfer, serials=None, date="2025-07-08", key=None):
        return ["SELECT receive_stock_location_transfer(%s,%s,%s,%s,%s)",
                [transfer, serials, date, t.user_id, key or str(uuid4())]]

    def undo(transfer, serials, reason="counted again"):
        return ["SELECT undo_stock_location_receipt(%s,%s,%s,%s,%s)",
                [transfer, serials, reason, t.user_id, str(uuid4())]]

    def cancel(transfer, serials=None, reason="sent by mistake"):
        return ["SELECT cancel_stock_location_transfer(%s,%s,%s,%s,%s)",
                [transfer, serials, reason, t.user_id, str(uuid4())]]

    def add(transfer, serials):
        return ["SELECT add_stock_location_transfer_serials(%s,%s,%s,%s)",
                [transfer, serials, t.user_id, str(uuid4())]]

    def bill_location(bill, name):
        return ["SELECT set_stock_location_bill(%s,%s,%s)", [bill, name and location_id(name), t.user_id]]

    def lines_of(transfer):
        return {line["serial"]: line["state"] for line in transfer["lines"]}

    def purchase(vendor, item, serials, price=1000, date="2025-07-01"):
        items = [{"item_name": item, "qty": len(serials), "unit_price": price,
                  "serials": [{"serial": s, "comment": ""} for s in serials]}]
        return t.exec("SELECT create_purchase(%s,%s,%s::jsonb,%s)",
                      [t.party_id(vendor), date, json.dumps(items), t.user_id])

    def update_purchase(bill, vendor, item, serials, price=1000, date="2025-07-01"):
        items = [{"item_name": item, "qty": len(serials), "unit_price": price,
                  "serials": [{"serial": s, "comment": ""} for s in serials]}]
        return ["SELECT update_purchase_invoice(%s,%s::jsonb,%s,%s,%s)",
                [bill, json.dumps(items), vendor, date, t.user_id]]

    vendor, customer = t.add_party("Vendor"), t.add_party("Customer")
    item, other_item = t.add_item(sale_price=1500), t.add_item(sale_price=900)
    old = t.serials("SLOLD", 3)
    old_bill = purchase(vendor, other_item, old, price=500)
    main, shop, depot = t.name("SL MAIN"), t.name("SL SHOP"), t.name("SL DEPOT")

    # ── off by default ───────────────────────────────────────────────
    status = t.call_json("SELECT stock_location_status_json()")
    t.check(g, "a company starts with the option off and no location records",
            status["enabled"] is False and status["starting_location"] is None and status["locations"] == 0
            and status["transfers"] == 0 and not t.q("SELECT 1 FROM stock_location_settings")
            and t.one("SELECT count(*) FROM stock_location_units") == 0, status)
    for name, call in (
            ("adding a location", ["SELECT save_stock_location(%s::jsonb, %s)", ['{"name": "X"}', t.user_id]]),
            ("setting a bill's location", ["SELECT set_stock_location_bill(%s,%s,%s)", [old_bill, 1, t.user_id]]),
            ("shipping", ["SELECT create_stock_location_transfer(%s,%s,%s,%s,%s,%s,%s)",
                          [1, 2, "2025-07-05", "", old[:1], t.user_id, str(uuid4())]]),
            ("receiving", receive(1)), ("cancelling", cancel(1)), ("undoing a receipt", undo(1, old[:1])),
            ("adding serials", add(1, old[:1]))):
        t.err(g, f"{name} is refused while the option is off", *call, contains=OFF)
    t.check(g, "a serial reads as untracked while the option is off",
            t.one("SELECT stock_location_serial_json(%s)", [old[0]]) is None
            and t.call_json("SELECT stock_location_serials_json(%s)", [old[:1]])[0]["location"] is None)

    # ── the switch ───────────────────────────────────────────────────
    t.err(g, "a settings change needs an operator",
          "SELECT set_stock_location_settings('{\"enabled\": true}'::jsonb, ' ', 'reason')", contains="operator")
    t.err(g, "an unknown setting is refused", SETTINGS, ['{"location": "X"}'], contains="only known")
    t.err(g, "a switch that is not true or false is refused", SETTINGS, ['{"enabled": "yes"}'], contains="only known")
    t.err(g, "switching on needs the starting location", SETTINGS, ['{"enabled": true}'], contains="starting location")
    t.err(g, "a starting location name over 60 characters is refused", SETTINGS,
          [json.dumps({"enabled": True, "starting_location": "M" * 61})], contains="60 characters")
    settings(enabled=False)
    t.check(g, "switching off what was never on stores nothing", not t.q("SELECT 1 FROM stock_location_settings"))

    before = books()
    state = settings(enabled=True, starting_location=main)
    t.check(g, "switching on creates the starting location and makes it the default for new bills",
            state["enabled"] is True and state["starting_location"] == main
            and t.q("SELECT location_name, is_active, is_default FROM stock_locations") == [(main, True, True)]
            and t.one("SELECT count(*) FROM stock_location_settings_history") == 1, state)
    t.check(g, "switching on changes no book, no stock and no stock report", books() == before)
    t.err(g, "the starting location cannot be changed", SETTINGS,
          [json.dumps({"starting_location": shop})], contains="cannot be changed")
    t.check(g, "naming the same starting location again is accepted",
            settings(starting_location=main.lower())["starting_location"] == main
            and t.one("SELECT count(*) FROM stock_location_settings_history") == 1)

    # ── the tracking rule for stock bought before ────────────────────
    in_stock = t.one("SELECT COALESCE(sum(quantity_in_stock), 0) FROM stock_summary()")
    t.check(g, "all stock bought before is at the starting location",
            t.one("SELECT count(*) FROM stock_location_units WHERE stock_state = 'in_stock'") == in_stock
            and t.one("SELECT count(*) FROM stock_location_units u WHERE u.stock_state = 'in_stock' "
                      "AND (u.transfer_id IS NOT NULL OR u.location_id <> %s)", [location_id(main)]) == 0
            and where(old[0]) == (main, None, "in_stock"), in_stock)
    t.check(g, "every serial appears once in the location view",
            t.one("SELECT count(*) FROM stock_location_units") == t.one("SELECT count(*) FROM purchaseunits"))

    # ── locations ────────────────────────────────────────────────────
    listed = location(name=f"  {shop}  ")
    t.check(g, "a location is added, trimmed, active and not the default",
            [(row["name"], row["active"], row["default"], row["starting"], row["pieces"]) for row in listed
             if row["name"] in (main, shop)] == [(main, True, True, True, in_stock), (shop, True, False, False, 0)],
            listed)
    t.err(g, "a second location with the same name is refused whatever its case",
          "SELECT save_stock_location(%s::jsonb, %s)", [json.dumps({"name": shop.upper()}), t.user_id],
          contains="already exists")
    t.err(g, "a location without a name is refused", "SELECT save_stock_location(%s::jsonb, %s)",
          ['{"name": "   "}', t.user_id], contains="Enter a location name")
    t.err(g, "a location name over 60 characters is refused", "SELECT save_stock_location(%s::jsonb, %s)",
          [json.dumps({"name": "L" * 61}), t.user_id], contains="60 characters")
    t.err(g, "an unknown location is refused", "SELECT save_stock_location(%s::jsonb, %s)",
          ['{"id": 2147483600, "name": "X"}', t.user_id], contains="was not found")
    location(name=depot)
    renamed = t.name("SL DEPOT RENAMED")
    location(id=location_id(depot), name=renamed)
    t.check(g, "a location is renamed and the history keeps the old name",
            location_id(depot) is None and location_id(renamed) is not None
            and t.q("SELECT old_value, new_value FROM stock_location_history WHERE action = 'location_renamed'")
            == [(depot, renamed)])
    depot = renamed
    t.err(g, "renaming to an existing name is refused", "SELECT save_stock_location(%s::jsonb, %s)",
          [json.dumps({"id": location_id(depot), "name": shop}), t.user_id], contains="already exists")
    t.err(g, "the starting location cannot be deactivated", "SELECT save_stock_location(%s::jsonb, %s)",
          [json.dumps({"id": location_id(main), "active": False}), t.user_id], contains="starting location")
    location(id=location_id(shop), default=True)
    t.check(g, "the default for new bills moves to another location and moves no stock",
            t.q("SELECT location_name FROM stock_locations WHERE is_default") == [(shop,)]
            and where(old[0]) == (main, None, "in_stock"))
    t.err(g, "the default location cannot be deactivated", "SELECT save_stock_location(%s::jsonb, %s)",
          [json.dumps({"id": location_id(shop), "active": False}), t.user_id], contains="another default")
    location(id=location_id(main), default=True)
    location(id=location_id(depot), active=False)
    t.err(g, "an inactive location cannot become the default", "SELECT save_stock_location(%s::jsonb, %s)",
          [json.dumps({"id": location_id(depot), "default": True}), t.user_id], contains="Only an active location")
    t.err(g, "a bill cannot be bought into an inactive location", *bill_location(old_bill, depot),
          contains="not an active location")
    t.err(g, "stock cannot be shipped to an inactive location", *ship(main, depot, old[:1]),
          contains="two different active locations")
    location(id=location_id(depot), active=True)

    # ── the location of a purchase bill ──────────────────────────────
    phones = t.serials("SLPH", 10)
    bill = purchase(vendor, item, phones)
    t.check(g, "a bill saved without a location counts at the starting location",
            t.call_json("SELECT stock_location_bill_json(%s)", [bill])
            == {"bill_id": bill, "location_id": location_id(main), "location": main, "recorded": False,
                "locked_by": None})
    before = books()
    t.check(g, "a bill step without a location records nothing",
            t.call_json(*bill_location(bill, None))["recorded"] is False
            and not t.q("SELECT 1 FROM stock_location_bills") and books() == before)
    shop_stock = t.serials("SLSH", 2)
    shop_bill = purchase(vendor, item, shop_stock)
    saved = t.call_json(*bill_location(shop_bill, shop))
    t.check(g, "a bill bought into another location puts its serials there",
            saved["location"] == shop and saved["recorded"] is True
            and where(shop_stock[0]) == (shop, None, "in_stock") and counts(item) == {main: 10, shop: 2}, saved)
    t.check(g, "saving the same location again changes nothing",
            t.call_json(*bill_location(shop_bill, shop)) == saved
            and t.one("SELECT count(*) FROM stock_location_history WHERE purchase_invoice_id = %s", [shop_bill]) == 1)
    t.call_json(*bill_location(shop_bill, depot))
    t.check(g, "a bill's location can be corrected before anything is shipped",
            where(shop_stock[1]) == (depot, None, "in_stock")
            and t.q("SELECT action, old_value, new_value FROM stock_location_history "
                    "WHERE purchase_invoice_id = %s ORDER BY id", [shop_bill])
            == [("bill_location_set", main, shop), ("bill_location_changed", shop, depot)])
    t.call_json(*bill_location(shop_bill, shop))
    t.err(g, "an unknown location on a bill is refused", "SELECT set_stock_location_bill(%s,%s,%s)",
          [shop_bill, 2147483600, t.user_id], contains="was not found")
    t.err(g, "a location for a bill that does not exist is refused", "SELECT set_stock_location_bill(%s,%s,%s)",
          [2147483600, location_id(shop), t.user_id], contains="purchase bill was not found")
    after_bills = books()
    t.call_json(*bill_location(shop_bill, depot))
    t.call_json(*bill_location(shop_bill, shop))
    t.check(g, "setting and correcting a bill's location changes no book, no stock and no stock report",
            books() == after_bills)
    added = t.serials("SLSH", 1)
    t.exec(*update_purchase(shop_bill, vendor, item, shop_stock + added))
    t.check(g, "a serial added to a bill later takes the bill's location",
            where(added[0]) == (shop, None, "in_stock"))
    t.exec(*update_purchase(shop_bill, vendor, item, shop_stock))
    before = books()

    # ── shipping ─────────────────────────────────────────────────────
    key = str(uuid4())
    transfer = shipped(main, shop, phones[:6], note="  first van  ", key=key)
    tr = transfer["id"]
    t.check(g, "a transfer ships serials: they are in shipping and counted at neither location",
            transfer["status"] == "in_shipping" and transfer["from"] == main and transfer["to"] == shop
            and transfer["note"] == "first van" and transfer["pieces"] == transfer["waiting"] == 6
            and transfer["transfer_no"].startswith("TR-") and transfer["can_add"] is True
            and set(lines_of(transfer).values()) == {"in_shipping"}
            and where(phones[0]) == (main, shop, "in_stock") and counts(item) == {main: 4, "shipping": 6, shop: 2},
            transfer)
    t.check(g, "shipping changes no book, no stock and no stock report", books() == before)
    t.check(g, "sending the same request again returns the same transfer without shipping twice",
            shipped(main, shop, phones[:6], note="  first van  ", key=key)["id"] == tr
            and t.one("SELECT count(*) FROM stock_location_transfers") == 1
            and t.one("SELECT count(*) FROM stock_location_transfer_units") == 6)
    t.err(g, "a request key reused for a different transfer is refused",
          *ship(main, shop, phones[6:7], key=key), contains="already used")
    for name, call, text in (
            ("a serial that does not exist", ship(main, shop, ["SL-NO-SUCH-SERIAL"]), "was not found"),
            ("a serial named twice", ship(main, shop, [phones[6], phones[6].lower()]), "appears twice"),
            ("a serial that is already in shipping", ship(main, shop, [phones[0]]), "already in shipping on transfer"),
            ("a serial that is at another location", ship(main, depot, [shop_stock[0]]), f"is at {shop}"),
            ("the same location twice", ship(main, main, [phones[6]]), "two different active locations"),
            ("an unknown location", ["SELECT create_stock_location_transfer(%s,%s,%s,%s,%s,%s,%s)",
                                     [location_id(main), 2147483600, "2025-07-05", "", [phones[6]], t.user_id,
                                      str(uuid4())]], "two different active locations"),
            ("no serials", ship(main, shop, []), "between 1 and 1000 serials"),
            ("more than 1000 serials", ship(main, shop, [f"X{n}" for n in range(1001)]), "between 1 and 1000"),
            ("no ship date", ship(main, shop, [phones[6]], date=None), "Enter a ship date"),
            ("a note over 500 characters", ship(main, shop, [phones[6]], note="n" * 501), "at most 500")):
        t.err(g, f"shipping {name} is refused", *call, contains=text)
    t.check(g, "a refused shipment leaves nothing behind",
            t.one("SELECT count(*) FROM stock_location_transfers") == 1 and counts(item)[main] == 4)
    t.check(g, "the database itself allows a serial in shipping on one transfer only",
            t.one("SELECT count(*) FROM pg_indexes WHERE schemaname = current_schema() "
                  "AND indexname = 'stock_location_transfer_units_in_shipping' "
                  "AND indexdef LIKE 'CREATE UNIQUE INDEX%%WHERE (state = ''shipped''::text)'") == 1)
    t.err(g, "a bill's location is fixed once one of its serials has been shipped",
          *bill_location(bill, depot), contains=f"serial {phones[0]} has been shipped")
    t.err(g, "a location with stock on its way cannot be deactivated", "SELECT save_stock_location(%s::jsonb, %s)",
          [json.dumps({"id": location_id(shop), "active": False}), t.user_id], contains="still has stock")

    # ── adding serials and changing the transfer ─────────────────────
    more = t.call_json(*add(tr, phones[6:7]))
    t.check(g, "a serial joins the transfer while every piece is still in shipping",
            more["pieces"] == 7 and counts(item) == {main: 3, "shipping": 7, shop: 2}, more)
    t.exec(*cancel(tr, phones[6:7], "added by mistake"))
    t.check(g, "a piece taken off the transfer is back at the location it left",
            where(phones[6]) == (main, None, "in_stock") and counts(item) == {main: 4, "shipping": 6, shop: 2})
    t.err(g, "cancelling needs a reason", *cancel(tr, phones[:1], "  "), contains="Enter a reason")
    changed = t.call_json("SELECT update_stock_location_transfer(%s,%s,%s,%s)",
                          [tr, "2025-07-06", "second van", t.user_id])
    t.check(g, "the ship date and the note can change before anything is received",
            changed["ship_date"] == "2025-07-06" and changed["note"] == "second van"
            and t.q("SELECT action, old_value, new_value FROM stock_location_history "
                    "WHERE transfer_id = %s AND action LIKE '%%changed' ORDER BY id", [tr])
            == [("ship_date_changed", "2025-07-05", "2025-07-06"), ("note_changed", "first van", "second van")])

    # ── receiving ────────────────────────────────────────────────────
    t.err(g, "a receipt dated before the shipment is refused", *receive(tr, phones[:5], "2025-07-05"),
          contains="before the ship date")
    t.err(g, "receiving a serial that is not on the transfer is refused", *receive(tr, [phones[8]]),
          contains=f"Serial {phones[8]} is not in shipping")
    t.err(g, "receiving a piece that was taken off the transfer is refused", *receive(tr, [phones[6]]),
          contains="is not in shipping")
    before = books()
    key = str(uuid4())
    partly = t.call_json(*receive(tr, phones[:5], "2025-07-08", key=key))
    t.check(g, "the serials that arrived are received and the rest stays in shipping on the same transfer",
            partly["status"] == "in_shipping" and (partly["waiting"], partly["received"], partly["cancelled"]) == (1, 5, 1)
            and partly["can_add"] is False and lines_of(partly)[phones[5]] == "in_shipping"
            and where(phones[0]) == (shop, None, "in_stock") and where(phones[5]) == (main, shop, "in_stock")
            and counts(item) == {main: 4, "shipping": 1, shop: 7}, partly)
    t.check(g, "receiving changes no book, no stock and no stock report", books() == before)
    t.check(g, "sending the same receipt again changes nothing",
            t.call_json(*receive(tr, phones[:5], "2025-07-08", key=key))["received"] == 5)
    t.err(g, "serials cannot join a transfer after its first receipt", *add(tr, phones[7:8]),
          contains="Create a new transfer")
    t.err(g, "the ship date cannot change after a receipt", "SELECT update_stock_location_transfer(%s,%s,%s,%s)",
          [tr, "2025-07-07", "second van", t.user_id], contains="cannot change after")
    t.check(g, "the note can still change after a receipt",
            t.call_json("SELECT update_stock_location_transfer(%s,%s,%s,%s)",
                        [tr, "2025-07-06", "arrived in two lots", t.user_id])["note"] == "arrived in two lots")

    # ── sale, customer return and resale ─────────────────────────────
    sale = t.sale(customer, [phones[0]], unit_price=1500, item_name=item)
    t.check(g, "a sale needs no location step: the piece leaves the stock counts and keeps its last location",
            counts(item) == {main: 4, "shipping": 1, shop: 6} and where(phones[0]) == (shop, None, "sold"))
    t.sale_return(customer, [phones[0]])
    t.check(g, "a customer return puts the piece back at the location it was sold from",
            counts(item) == {main: 4, "shipping": 1, shop: 7} and where(phones[0]) == (shop, None, "in_stock"))
    t.sale(customer, [phones[5]], unit_price=1500, item_name=item)
    in_transit = t.call_json("SELECT stock_location_transfer_json(%s)", [tr])
    t.check(g, "a serial can be sold while in shipping; it stays on its transfer, marked as sold",
            in_transit["waiting"] == 1 and [line["sold"] for line in in_transit["lines"]
                                           if line["serial"] == phones[5]] == [True]
            and counts(item) == {main: 4, shop: 7} and where(phones[5]) == (main, shop, "sold"), in_transit)
    t.sale_return(customer, [phones[5]])
    t.check(g, "returned by the customer before it arrived, it is in shipping again",
            where(phones[5]) == (main, shop, "in_stock") and counts(item) == {main: 4, "shipping": 1, shop: 7})
    done = t.call_json(*receive(tr, None, "2025-07-09"))
    t.check(g, "receiving without naming serials receives every piece that is still on the way",
            done["status"] == "received" and (done["waiting"], done["received"], done["cancelled"]) == (0, 6, 1)
            and counts(item) == {main: 4, shop: 8}, done)
    t.err(g, "a transfer with nothing on the way cannot be received again", *receive(tr, None, "2025-07-09"),
          contains="Nothing on this transfer is waiting")
    t.err(g, "a transfer with nothing on the way cannot be cancelled", *cancel(tr), contains="Nothing on this transfer")

    # ── undoing a receipt ────────────────────────────────────────────
    t.err(g, "undoing a receipt needs a reason", *undo(tr, [phones[1]], " "), contains="enter a reason")
    t.err(g, "undoing a receipt needs the serials", *undo(tr, None), contains="Choose the serials")
    t.err(g, "undoing a piece that was not received is refused", *undo(tr, [phones[6]]),
          contains="has not been received")
    undone = t.call_json(*undo(tr, [phones[1]]))
    t.check(g, "an undone receipt puts the piece back in shipping on its transfer",
            undone["status"] == "in_shipping" and undone["waiting"] == 1
            and where(phones[1]) == (main, shop, "in_stock") and counts(item) == {main: 4, "shipping": 1, shop: 7},
            undone)
    t.exec(*receive(tr, [phones[1]], "2025-07-10"))

    # ── shipping back and several moves of one serial ────────────────
    back = shipped(shop, main, [phones[2], shop_stock[0]], date="2025-07-12")
    t.check(g, "stock ships in the other direction, bought there or received there",
            where(phones[2]) == (shop, main, "in_stock") and where(shop_stock[0]) == (shop, main, "in_stock")
            and counts(item) == {main: 4, "shipping": 2, shop: 6}, back)
    t.err(g, "a receipt cannot be undone once the piece has moved again", *undo(tr, [phones[2]]),
          contains="has moved again")
    t.exec(*receive(back["id"], [phones[2]], "2025-07-13"))
    t.check(g, "a serial is where its latest receipt left it",
            where(phones[2]) == (main, None, "in_stock")
            and [(move["from"], move["to"], move["state"]) for move in
                 t.call_json("SELECT stock_location_serial_json(%s)", [phones[2]])["moves"]]
            == [(main, shop, "received"), (shop, main, "received")])
    t.exec(*cancel(back["id"], None, "van did not leave"))
    t.check(g, "cancelling a transfer returns its pieces in shipping and leaves the received ones",
            where(shop_stock[0]) == (shop, None, "in_stock") and where(phones[2]) == (main, None, "in_stock")
            and t.call_json("SELECT stock_location_transfer_json(%s)", [back["id"]])["status"] == "received")
    nothing = shipped(main, depot, [phones[7]], date="2025-07-12")
    t.exec(*cancel(nothing["id"]))
    t.check(g, "a transfer cancelled before anything arrived shows as cancelled",
            t.call_json("SELECT stock_location_transfer_json(%s)", [nothing["id"]])["status"] == "cancelled"
            and where(phones[7]) == (main, None, "in_stock"))
    t.err(g, "serials cannot join a closed transfer", *add(nothing["id"], [phones[7]]), contains="Create a new transfer")
    listing = t.call_json("SELECT stock_location_transfers_json()")
    t.check(g, "transfers are listed newest first and by state",
            [row["id"] for row in listing] == [nothing["id"], back["id"], tr]
            and [row["id"] for row in t.call_json("SELECT stock_location_transfers_json('cancelled')")]
            == [nothing["id"]]
            and t.call_json("SELECT stock_location_transfers_json('in_shipping')") == [], listing)

    # ── purchase return while in shipping ────────────────────────────
    going = shipped(main, depot, phones[7:10], date="2025-07-14")
    before_units = t.one("SELECT count(*) FROM stock_location_transfer_units")
    returned = t.purchase_return(vendor, [phones[7]])
    waiting = t.call_json("SELECT stock_location_transfer_json(%s)", [going["id"]])
    t.check(g, "a purchase return of a piece in shipping is not blocked; the transfer no longer waits for it",
            returned and lines_of(waiting)[phones[7]] == "returned" and (waiting["waiting"], waiting["dropped"]) == (2, 1)
            and where(phones[7])[2] == "returned" and counts(item) == {main: 2, "shipping": 2, shop: 7}
            and t.one("SELECT count(*) FROM stock_location_transfer_units") == before_units, waiting)
    t.err(g, "a piece that went back to the vendor cannot be received", *receive(going["id"], [phones[7]], "2025-07-15"),
          contains="is not in shipping")
    t.exec("SELECT delete_purchase_return(%s)", [returned])
    t.check(g, "deleting the purchase return puts the piece back in shipping",
            lines_of(t.call_json("SELECT stock_location_transfer_json(%s)", [going["id"]]))[phones[7]] == "in_shipping"
            and where(phones[7]) == (main, depot, "in_stock"))
    t.sale(customer, [phones[3]], unit_price=1500, item_name=item)
    t.err(g, "a serial that is sold cannot be shipped", *ship(shop, main, [phones[3]]), contains="is not in stock")
    gone_back = t.serials("SLRET", 1)
    purchase(vendor, other_item, gone_back, price=300)
    t.purchase_return(vendor, gone_back)
    t.err(g, "a serial that went back to the vendor cannot be shipped", *ship(main, shop, gone_back),
          contains="is not in stock")

    # ── a serial removed from its bill, and a bill deleted ───────────
    t.exec(*update_purchase(bill, vendor, item, [s for s in phones if s != phones[8]]))
    removed = t.call_json("SELECT stock_location_transfer_json(%s)", [going["id"]])
    t.check(g, "removing a serial in shipping from its bill is not blocked; the transfer keeps the serial number",
            lines_of(removed)[phones[8]] == "removed" and (removed["waiting"], removed["dropped"]) == (2, 1)
            and t.one("SELECT count(*) FROM purchaseunits WHERE serial_number = %s", [phones[8]]) == 0
            and t.q("SELECT unit_id, serial_number FROM stock_location_transfer_units WHERE serial_number = %s",
                    [phones[8]]) == [(None, phones[8])], removed)
    t.err(g, "a piece removed from its bill cannot be received", *receive(going["id"], [phones[8]], "2025-07-15"),
          contains="is not in shipping")
    typo = t.serials("SLFIX", 1)
    t.exec(*update_purchase(bill, vendor, item, [s for s in phones if s != phones[8]] + typo))
    t.check(g, "a corrected serial starts at its bill's location without the old serial's moves",
            where(typo[0]) == (main, None, "in_stock")
            and t.call_json("SELECT stock_location_serial_json(%s)", [typo[0]])["moves"] == [])
    t.exec(*cancel(going["id"], [phones[8]], "removed from its bill"))
    t.exec(*receive(going["id"], None, "2025-07-15"))
    gone = t.serials("SLDEL", 2)
    gone_bill = purchase(vendor, other_item, gone, price=400)
    t.exec(*bill_location(gone_bill, shop))
    moved = shipped(shop, main, gone[:1], date="2025-07-16")
    t.exec("SELECT delete_purchase(%s)", [gone_bill])
    after = t.call_json("SELECT stock_location_transfer_json(%s)", [moved["id"]])
    t.check(g, "deleting a bill is not blocked: its location record goes with it and its transfer keeps the serial",
            t.one("SELECT count(*) FROM stock_location_bills WHERE purchase_invoice_id = %s", [gone_bill]) == 0
            and lines_of(after) == {gone[0]: "removed"} and after["status"] == "cancelled", after)

    # ── a reserved serial ────────────────────────────────────────────
    if t.has_function("create_draft"):
        draft = t.exec("SELECT create_draft(%s,%s,%s::jsonb,%s)", [t.party_id(customer), "2025-07-17", json.dumps([{
            "item_name": item, "qty": 1, "unit_price": 1500, "serials": [phones[4]]}]), t.user_id])
        reserved = shipped(shop, main, [phones[4]], date="2025-07-17")
        t.check(g, "a serial reserved on a draft can be shipped and stays reserved",
                draft and reserved["waiting"] == 1
                and t.one("SELECT count(*) FROM draftunits d JOIN purchaseunits u ON u.unit_id = d.unit_id "
                          "WHERE u.serial_number = %s AND d.status = 'Reserved'", [phones[4]]) == 1, reserved)
        t.exec(*receive(reserved["id"], None, "2025-07-18"))

    # ── totals and the switched-off state ────────────────────────────
    t.check(g, "for every item the quantities by location and in shipping add up to the stock quantity",
            t.q("""SELECT s.item_name FROM stock_summary() s
                   LEFT JOIN (SELECT item_id, count(*) AS placed FROM stock_location_units
                              WHERE stock_state = 'in_stock' GROUP BY item_id) u USING (item_id)
                   WHERE s.quantity_in_stock <> COALESCE(u.placed, 0)""") == [])
    status = t.call_json("SELECT stock_location_status_json()")
    t.check(g, "no serial is in shipping twice and no stock is without a location",
            status["pieces_in_two_transfers"] == 0 and status["stock_without_location"] == 0
            and status["enabled"] is True and status["transfers"] == 5 + bool(t.has_function("create_draft")), status)
    t.check(g, "every history row names who did it",
            t.one("SELECT count(*) FROM stock_location_history WHERE actor_id IS NULL") == 0
            and t.one("SELECT count(*) FROM stock_location_history WHERE action IN ('cancelled', 'receipt_undone') "
                      "AND reason = ''") == 0)

    open_transfer = shipped(main, shop, [typo[0]], date="2025-07-19")
    settings(enabled=False)
    t.check(g, "switched off, the records stay readable",
            where(typo[0]) == (main, shop, "in_stock")
            and t.call_json("SELECT stock_location_transfer_json(%s)", [open_transfer["id"]])["waiting"] == 1)
    t.err(g, "switched off, a transfer cannot be received", *receive(open_transfer["id"], None, "2025-07-20"),
          contains=OFF)
    t.err(g, "switched off, a bill's location cannot be set", *bill_location(old_bill, shop), contains=OFF)
    bought_off = t.serials("SLOFF", 1)
    purchase(vendor, item, bought_off)
    state = settings(enabled=True)
    t.check(g, "switched on again, it continues from the recorded state and a bill saved meanwhile is at the "
               "starting location",
            state["enabled"] is True and state["starting_location"] == main
            and where(typo[0]) == (main, shop, "in_stock") and where(bought_off[0]) == (main, None, "in_stock")
            and t.one("SELECT count(*) FROM stock_location_settings_history") == 3, state)
    t.exec(*receive(open_transfer["id"], None, "2025-07-20"))


if __name__ == "__main__":
    if (ROOT / "tenancy/sql/add_stock_locations.sql").exists():
        raise SystemExit(standalone(run, GROUP))
    print("SKIP: the historical runtime predates stock locations.")
