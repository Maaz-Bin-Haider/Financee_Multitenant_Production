#!/usr/bin/env python3
"""Stock locations: every document action on a piece, wherever the piece is.

A piece is at the location it was bought into, in shipping, or received at
another location. Every purchase, sale, return and draft action the system
has is run on a piece in each of those three places. The same actions are
also run with the option switched off, on the same parties and items: each
must post exactly what it posts there, none may be refused, and after every
one of them every piece in stock is at exactly one location or in shipping
on exactly one transfer.

Then the transfer corrections one after another, and every refusal: it names
the serial, the transfer or the location it is about, and changes nothing.
"""

import json
from pathlib import Path
from uuid import uuid4

from _harness import standalone
from test_stock_locations import SETTINGS, clear, ledger, restore, snapshot

ROOT = Path(__file__).resolve().parents[2]
GROUP = "stock location matrix"
PLACES = ("at the location it was bought into", "in shipping", "received at another location")
FIRST, MOVING, RECEIVED = range(3)

# What the books and the stock hold, as numbers that can be subtracted.
FIGURES = """
    SELECT 'journal entries', count(*)::numeric, 0::numeric FROM journalentries
    UNION ALL SELECT 'journal lines', count(*), 0 FROM journallines
    UNION ALL SELECT 'account ' || account_id || ' party ' || COALESCE(party_id::text, '-'), sum(debit), sum(credit)
              FROM journallines GROUP BY account_id, party_id
    UNION ALL SELECT 'movements ' || item_id || ' ' || movement_type || ' ' || COALESCE(reference_type, '-'),
                     count(*), sum(quantity) FROM stockmovements GROUP BY item_id, movement_type, reference_type
    UNION ALL SELECT 'in stock ' || item_id, sum(quantity_in_stock), 0 FROM stock_summary() GROUP BY item_id
    UNION ALL SELECT 'units', count(*), count(*) FILTER (WHERE in_stock) FROM purchaseunits
    UNION ALL SELECT 'sold units ' || status, count(*), COALESCE(sum(sold_price), 0) FROM soldunits GROUP BY status
"""


def figures(t):
    return {key: (first, second) for key, first, second in t.q(FIGURES)}


def difference(before, after):
    """What one action posted: every figure that moved, and by how much."""
    moved = {}
    for key in set(before) | set(after):
        old, new = before.get(key, (0, 0)), after.get(key, (0, 0))
        change = (float(new[0] or 0) - float(old[0] or 0), float(new[1] or 0) - float(old[1] or 0))
        if change != (0.0, 0.0):
            moved[key] = change
    return moved


def run(t):
    saved = snapshot(t)
    try:
        clear(t)
        exercise(t)
    finally:
        restore(t, saved)
    t.assert_tb(GROUP, "the stock location matrix")
    t.no_empty_journals(GROUP, "stock location matrix")


def exercise(t):
    g = GROUP
    vendor, customer, supplier = t.add_party("Vendor"), t.add_party("Customer"), t.add_party("Vendor")
    item, other = t.add_item(sale_price=1500), t.add_item(sale_price=900)
    main, shop, depot = t.name("MX MAIN"), t.name("MX SHOP"), t.name("MX DEPOT")
    ids = {}

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def location(**change):
        return t.call_json("SELECT save_stock_location(%s::jsonb, %s)", [json.dumps(change), t.user_id])

    def ship(origin, target, serials, date="2025-07-05"):
        return ["SELECT create_stock_location_transfer(%s,%s,%s,%s,%s,%s,%s)",
                [ids[origin], ids[target], date, "", serials, t.user_id, str(uuid4())]]

    def receive(transfer, serials=None, date="2025-07-08"):
        return ["SELECT receive_stock_location_transfer(%s,%s,%s,%s,%s)",
                [transfer, serials, date, t.user_id, str(uuid4())]]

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
        return ["SELECT set_stock_location_bill(%s,%s,%s)", [bill, ids[name], t.user_id]]

    def deactivate(name):
        return ["SELECT save_stock_location(%s::jsonb, %s)", [json.dumps({"id": ids[name], "active": False}), t.user_id]]

    def lines(of, serials, price):
        return json.dumps([{"item_name": of, "qty": len(serials), "unit_price": price,
                            "serials": [{"serial": s, "comment": ""} for s in serials]}])

    def sold(of, serials, price):
        return json.dumps([{"item_name": of, "qty": len(serials), "unit_price": price, "serials": serials}])

    # ── the model: where every piece of this module should be ────────
    class Model:
        """Where each piece should be and what each transfer line should show, kept beside the database."""

        def __init__(self):
            self.pieces = {}      # serial -> [state, location, heading to or None]
            self.gone = set()     # serials taken off their bill
            self.stored = {}      # transfer id -> {serial: 'shipped' | 'received' | 'cancelled'}
            self.problems = []

        def bought(self, serials, at=None):
            for serial in serials:
                self.pieces[serial] = ["in_stock", at or main, None]
                self.gone.discard(serial)

        def removed(self, serials):
            for serial in serials:
                self.pieces.pop(serial)
                self.gone.add(serial)

        def state(self, serials, state):
            for serial in serials:
                self.pieces[serial][0] = state

        def shipped(self, transfer, serials, target):
            self.stored.setdefault(transfer, {}).update({serial: "shipped" for serial in serials})
            for serial in serials:
                self.pieces[serial][2] = target

        def arrived(self, transfer, serials):
            for serial in serials:
                self.stored[transfer][serial] = "received"
                self.pieces[serial][1:] = [self.pieces[serial][2], None]

        def waiting_again(self, transfer, serials, origin, target):
            for serial in serials:
                self.stored[transfer][serial] = "shipped"
                self.pieces[serial][1:] = [origin, target]

        def taken_off(self, transfer, serials):
            for serial in serials:
                self.stored[transfer][serial] = "cancelled"
                self.pieces[serial][2] = None

        def line(self, serial, stored):
            if serial in self.gone:
                return ("removed" if stored == "shipped" else stored, False)
            state = self.pieces[serial][0]
            shown = stored if stored != "shipped" else ("returned" if state == "returned" else "in_shipping")
            return (shown, state == "sold")

        def check(self, after):
            """Compare the database with the model, then the rules that hold whatever was done."""
            serials = sorted(self.pieces) + sorted(self.gone)
            found = {entry["entered"]: entry
                     for entry in t.call_json("SELECT stock_location_serials_json(%s)", [serials]) or []}
            for serial in sorted(self.pieces):
                entry = found.get(serial) or {}
                seen = [entry.get("state"), entry.get("location"),
                        entry.get("to_location") if entry.get("in_shipping") else None]
                if not entry.get("found") or seen != self.pieces[serial]:
                    self.problems.append(f"{after}: {serial} is {seen}, expected {self.pieces[serial]}")
            for serial in sorted(self.gone):
                if (found.get(serial) or {}).get("found"):
                    self.problems.append(f"{after}: {serial} was taken off its bill and is still listed")
            for transfer, stored in self.stored.items():
                shown = t.call_json("SELECT stock_location_transfer_json(%s)", [transfer])
                seen = {line["serial"]: (line["state"], line["sold"]) for line in shown["lines"]}
                expected = {serial: self.line(serial, state) for serial, state in stored.items()}
                waiting = sum(1 for state, _ in expected.values() if state == "in_shipping")
                if seen != expected or shown["waiting"] != waiting:
                    differing = {s: (seen.get(s), expected.get(s)) for s in expected if seen.get(s) != expected.get(s)}
                    self.problems.append(f"{after}: transfer {shown['transfer_no']} waits for {shown['waiting']}, "
                                         f"expected {waiting}; lines {differing}")
            self.problems.extend(f"{after}: {problem}" for problem in broken_rules())

    def broken_rules():
        """Every piece in stock is at one location or in shipping on one transfer, and nothing dangles."""
        problems = []
        status = t.call_json("SELECT stock_location_status_json()")
        if status["pieces_in_two_transfers"] or status["stock_without_location"]:
            problems.append(f"status {status}")
        listed, distinct, nowhere, both = t.q("""
            SELECT count(*), count(DISTINCT unit_id), count(*) FILTER (WHERE location_id IS NULL),
                   (SELECT count(*) FROM (SELECT unit_id FROM stock_location_transfer_units
                                          WHERE state = 'shipped' AND unit_id IS NOT NULL
                                          GROUP BY unit_id HAVING count(*) > 1) twice)
            FROM stock_location_units WHERE is_in_stock""")[0]
        in_stock = t.one("SELECT COALESCE(sum(quantity_in_stock), 0) FROM stock_summary()")
        if not (listed == distinct == in_stock) or nowhere or both:
            problems.append(f"{listed} pieces listed, {distinct} distinct, {in_stock} in stock, "
                            f"{nowhere} without a location, {both} in shipping twice")
        summary = t.call_json("SELECT stock_location_summary_json()")["items"]
        uneven = [(item_id, quantity, summary.get(str(item_id)))
                  for item_id, quantity in t.q("SELECT item_id, quantity_in_stock FROM stock_summary()")
                  if sum((summary.get(str(item_id)) or {}).values()) != quantity]
        if uneven:
            problems.append(f"quantities by location do not add up to the stock quantity: {uneven[:3]}")
        dangling = t.q("""
            SELECT 'transfer line for another serial', tu.serial_number FROM stock_location_transfer_units tu
            JOIN purchaseunits u ON u.unit_id = tu.unit_id WHERE u.serial_number <> tu.serial_number
            UNION ALL SELECT 'transfer line without a serial number', tu.transfer_unit_id::text
            FROM stock_location_transfer_units tu WHERE btrim(tu.serial_number) = ''
            UNION ALL SELECT 'location kept for a deleted bill', b.purchase_invoice_id::text FROM stock_location_bills b
            WHERE NOT EXISTS (SELECT 1 FROM purchaseinvoices p WHERE p.purchase_invoice_id = b.purchase_invoice_id)""")
        if dangling:
            problems.append(f"{dangling[:3]}")
        return problems

    # ── every document action, in the order a business would meet them ─
    def documents(tag, place=None, model=None):
        """Run every document action once. With a model, the pieces are first put in one of the three
        places and checked after every action. Returns what each action posted."""
        posted, names = {}, []

        def step(name, sql, values, after=None):
            before = figures(t)
            result = t.exec(sql, values)
            posted[name] = difference(before, figures(t))
            names.append(name)
            if model is not None:
                if after:
                    after()
                model.check(f"{PLACES[place]}, {name}")
            return result

        def put(serials):
            """Location actions only: they are not part of what the documents post."""
            if model is None or place == FIRST:
                return None
            transfer = t.call_json(*ship(main, shop, serials))["id"]
            model.shipped(transfer, serials, shop)
            if place == RECEIVED:
                t.exec(*receive(transfer))
                model.arrived(transfer, serials)
            model.check(f"{PLACES[place]}, placing")
            return transfer

        def act(method, *values):
            return (lambda: getattr(model, method)(*values)) if model is not None else None

        a, b, o = t.serials(f"MX{tag}A", 12), t.serials(f"MX{tag}B", 4), t.serials(f"MX{tag}O", 3)
        kept = a[:10]
        bill = step("a purchase bill", "SELECT create_purchase(%s,%s,%s::jsonb,%s)",
                    [t.party_id(vendor), "2025-07-01", lines(item, kept, 1000), t.user_id], act("bought", kept))
        if model is not None:
            t.exec(*bill_location(bill, main))
        put(kept)
        update = "SELECT update_purchase_invoice(%s,%s::jsonb,%s,%s,%s)"
        step("the bill's price, date and vendor edited, every serial kept", update,
             [bill, lines(item, kept, 1100), supplier, "2025-06-30", t.user_id])
        step("the bill moved to another item, every serial kept", update,
             [bill, lines(other, kept, 1100), supplier, "2025-06-30", t.user_id])
        step("the bill put back as it was, every serial kept", update,
             [bill, lines(item, kept, 1100), vendor, "2025-07-01", t.user_id])
        step("a serial added to the bill", update,
             [bill, lines(item, kept + a[10:11], 1100), vendor, "2025-07-01", t.user_id], act("bought", a[10:11]))

        def corrected():
            model.removed(a[9:10])
            model.bought(a[11:12])
        step("a serial corrected on the bill", update,
             [bill, lines(item, a[:9] + a[10:12], 1100), vendor, "2025-07-01", t.user_id],
             corrected if model is not None else None)
        step("a serial removed from the bill", update,
             [bill, lines(item, a[:8] + a[10:12], 1100), vendor, "2025-07-01", t.user_id], act("removed", a[8:9]))

        sale = step("a sale", "SELECT create_sale(%s,%s,%s::jsonb,%s)",
                    [t.party_id(customer), "2025-07-10", sold(item, a[:2], 1500), t.user_id], act("state", a[:2], "sold"))
        edit = "SELECT update_sale_invoice(%s,%s::jsonb,%s,%s,%s)"
        step("the sale edited, serials kept", edit, [sale, sold(item, a[:2], 1600), customer, "2025-07-10", t.user_id])

        def swapped():
            model.state(a[1:2], "in_stock")
            model.state(a[2:3], "sold")
        step("a serial swapped on the sale", edit,
             [sale, sold(item, [a[0], a[2]], 1600), customer, "2025-07-10", t.user_id],
             swapped if model is not None else None)
        returned = step("a customer return", "SELECT create_sale_return(%s,%s::jsonb,%s)",
                        [customer, json.dumps(a[:1]), t.user_id], act("state", a[:1], "in_stock"))
        step("the customer return deleted", "SELECT delete_sale_return(%s)", [returned], act("state", a[:1], "sold"))
        returned = step("a customer return again", "SELECT create_sale_return(%s,%s::jsonb,%s)",
                        [customer, json.dumps(a[:1]), t.user_id], act("state", a[:1], "in_stock"))
        step("the customer return edited", "SELECT update_sale_return(%s,%s::jsonb,%s)",
             [returned, json.dumps([a[0], a[2]]), t.user_id], act("state", a[2:3], "in_stock"))
        step("a resale", "SELECT create_sale(%s,%s,%s::jsonb,%s)",
             [t.party_id(customer), "2025-07-12", sold(item, a[:1], 1550), t.user_id], act("state", a[:1], "sold"))
        second = step("a second sale", "SELECT create_sale(%s,%s,%s::jsonb,%s)",
                      [t.party_id(customer), "2025-07-12", sold(item, a[3:4], 1500), t.user_id],
                      act("state", a[3:4], "sold"))
        step("that sale deleted", "SELECT delete_sale(%s)", [second], act("state", a[3:4], "in_stock"))

        back = step("a return to the vendor", "SELECT create_purchase_return(%s,%s::jsonb,%s)",
                    [vendor, json.dumps(a[4:5]), t.user_id], act("state", a[4:5], "returned"))

        def other_piece():
            model.state(a[4:5], "in_stock")
            model.state(a[5:6], "returned")
        step("the return to the vendor edited", "SELECT update_purchase_return(%s,%s::jsonb,%s)",
             [back, json.dumps(a[5:6]), t.user_id], other_piece if model is not None else None)
        step("the return to the vendor deleted", "SELECT delete_purchase_return(%s)", [back],
             act("state", a[5:6], "in_stock"))

        draft = step("a draft that reserves two serials", "SELECT create_draft(%s,%s,%s::jsonb,%s)",
                     [t.party_id(customer), "2025-07-13",
                      json.dumps([{"item_name": item, "qty": 2, "serials": a[6:8]}]), t.user_id])
        step("the draft edited", "SELECT update_draft(%s,%s::jsonb,NULL,NULL,%s)",
             [draft, json.dumps([{"item_name": item, "qty": 2, "unit_price": 1400, "serials": a[6:8]}]), t.user_id])
        step("a reserved serial released", "SELECT release_draft_units(%s,%s::jsonb,%s)",
             [draft, json.dumps(a[7:8]), t.user_id])
        step("the draft confirmed", "SELECT convert_draft_tranche(%s,%s::jsonb,%s,%s)",
             [draft, sold(item, a[6:7], 1500), "2025-07-14", t.user_id], act("state", a[6:7], "sold"))
        undone = step("a confirmed draft return", "SELECT create_draft_return(%s,%s::jsonb,%s,%s)",
                      [customer, json.dumps(a[6:7]), "2025-07-15", t.user_id], act("state", a[6:7], "in_stock"))
        step("the confirmed draft return deleted", "SELECT delete_draft_return(%s)", [undone],
             act("state", a[6:7], "sold"))

        spare = step("a second draft", "SELECT create_draft(%s,%s,%s::jsonb,%s)",
                     [t.party_id(customer), "2025-07-16",
                      json.dumps([{"item_name": item, "qty": 1, "serials": a[7:8]}]), t.user_id])
        step("that draft cancelled", "SELECT cancel_draft(%s,%s)", [spare, t.user_id])

        whole = step("a second bill", "SELECT create_purchase(%s,%s,%s::jsonb,%s)",
                     [t.party_id(vendor), "2025-07-01", lines(other, b, 700), t.user_id], act("bought", b))
        if model is not None:
            t.exec(*bill_location(whole, main))
        put(b)
        step("that bill deleted", "SELECT delete_purchase(%s)", [whole], act("removed", b))

        load = {"as_of_date": "2025-01-01", "created_by_id": str(t.user_id),
                "items": [{"item_name": other, "unit_price": 650, "serials": [{"serial": s, "comment": ""} for s in o]}]}
        opened = json.loads(step("an opening stock load", "SELECT create_opening_stock(%s::jsonb)::text",
                                 [json.dumps(load)], act("bought", o)))
        if model is not None:
            t.exec(*bill_location(opened["opening_stock_id"], main))
        put(o)
        step("that load deleted", "SELECT delete_opening_stock(%s)", [opened["opening_stock_id"]], act("removed", o))
        return posted, names, a, bill

    # The sale, return and draft screens were not changed for this option: they run the functions driven
    # here and nothing else. Only the purchase and opening stock screens have a location step.
    untouched = [path for path in ("sale/views.py", "saleReturn/views.py", "purchaseReturn/views.py", "draft/views.py")
                 if "stock_location" in (ROOT / path).read_text(encoding="utf-8")]
    t.check(g, "the sale, return and draft screens carry no stock location code", not untouched, untouched)

    # ── option off: what every action posts ──────────────────────────
    plain, names, _, _ = documents("N")
    t.check(g, "with the option off the documents run and no location is recorded",
            len(names) == 32 and not t.q("SELECT 1 FROM stock_location_settings")
            and t.one("SELECT count(*) FROM stock_location_bills") == 0, names)

    settings(enabled=True, starting_location=main)
    for name in (shop, depot):
        location(name=name)
    ids.update(t.q("SELECT location_name, location_id FROM stock_locations"))

    # ── option on: the same actions on a piece in each place ─────────
    tracked = None
    for place, where in enumerate(PLACES):
        model = Model()
        books = ledger(t)
        posted, ran, pieces, bill = documents("FMR"[place], place, model)
        t.check(g, f"a piece {where}: no document action is refused", ran == names, ran)
        different = [name for name in names if posted.get(name) != plain[name]]
        t.check(g, f"a piece {where}: every action posts exactly what it posts with the option off",
                not different, [(name, posted.get(name), plain[name]) for name in different[:2]])
        t.check(g, f"a piece {where}: after every action each piece is where the rules say, "
                   "and each transfer waits only for what is still on its way",
                not model.problems, model.problems[:4])
        t.check(g, f"a piece {where}: the documents changed the books, the location actions did not",
                ledger(t) != books)
        t.check(g, f"a piece {where}: the bill keeps its location record through every edit",
                t.one("SELECT location_id FROM stock_location_bills WHERE purchase_invoice_id = %s", [bill]) == ids[main])
        if place == FIRST:
            # Nothing of this bill was ever shipped, so its location can still be corrected.
            books = ledger(t)
            t.exec(*bill_location(bill, shop))
            for serial in pieces:
                if serial in model.pieces:
                    model.pieces[serial][1] = shop
            model.check("correcting the bill's location")
            t.check(g, "a bill none of whose serials was shipped can still change its location, sold pieces included",
                    not model.problems and ledger(t) == books, model.problems[:3])
        if place == MOVING:
            tracked = (model, pieces)

    # A transfer whose pieces were sold, returned or taken off their bills still receives what is left.
    model, pieces = tracked
    transfer = next(iter(model.stored))
    waiting = [serial for serial, state in model.stored[transfer].items()
               if model.line(serial, state)[0] == "in_shipping"]
    before = ledger(t)
    t.exec(*receive(transfer))
    model.arrived(transfer, waiting)
    model.check("receiving what is left")
    t.check(g, "after all of that, the transfer still receives exactly the pieces that are on their way",
            len(waiting) == 8 and not model.problems and ledger(t) == before, (waiting, model.problems[:3]))

    # ── the transfer corrections, one after another ──────────────────
    model = Model()
    c = t.serials("MXC", 12)
    stock = t.exec("SELECT create_purchase(%s,%s,%s::jsonb,%s)",
                   [t.party_id(vendor), "2025-07-01", lines(item, c, 1000), t.user_id])
    model.bought(c)
    before = ledger(t)

    def corrected(name):
        model.check(name)
        return not model.problems and ledger(t) == before

    first = t.call_json(*ship(main, shop, c[:4]))
    model.shipped(first["id"], c[:4], shop)
    t.exec(*add(first["id"], c[4:5]))
    model.shipped(first["id"], c[4:5], shop)
    t.check(g, "a serial joins a transfer that is still on its way", corrected("adding a serial"), model.problems[:3])
    t.exec(*cancel(first["id"], c[4:5]))
    model.taken_off(first["id"], c[4:5])
    t.check(g, "a serial taken off a transfer is back where it left", corrected("taking a serial off"),
            model.problems[:3])
    t.exec(*receive(first["id"], c[:2]))
    model.arrived(first["id"], c[:2])
    t.check(g, "part of a transfer is received and the rest stays in shipping", corrected("a partial receipt"),
            model.problems[:3])
    t.exec(*undo(first["id"], c[1:2]))
    model.waiting_again(first["id"], c[1:2], main, shop)
    t.check(g, "an undone receipt puts the piece back in shipping", corrected("undoing a receipt"), model.problems[:3])
    t.exec(*receive(first["id"]))
    model.arrived(first["id"], c[1:4])
    t.check(g, "the rest is received without naming it", corrected("receiving the rest"), model.problems[:3])
    home = t.call_json(*ship(shop, main, c[:1], date="2025-07-09"))
    model.shipped(home["id"], c[:1], main)
    t.exec(*receive(home["id"], None, "2025-07-10"))
    model.arrived(home["id"], c[:1])
    t.check(g, "a piece shipped back is at the first location again", corrected("shipping back")
            and model.pieces[c[0]] == ["in_stock", main, None], model.problems[:3])
    mistake = t.call_json(*ship(main, shop, c[5:7]))
    model.shipped(mistake["id"], c[5:7], shop)
    t.exec(*cancel(mistake["id"]))
    model.taken_off(mistake["id"], c[5:7])
    t.check(g, "a cancelled transfer returns every piece and shows as cancelled", corrected("cancelling")
            and t.call_json("SELECT stock_location_transfer_json(%s)", [mistake["id"]])["status"] == "cancelled",
            model.problems[:3])

    # A piece sold while on its way stays on its transfer; cancelling the transfer puts it back, still sold.
    on_way = t.call_json(*ship(main, shop, c[7:9]))
    model.shipped(on_way["id"], c[7:9], shop)
    t.exec("SELECT create_sale(%s,%s,%s::jsonb,%s)",
           [t.party_id(customer), "2025-07-12", sold(item, c[7:8], 1500), t.user_id])
    model.state(c[7:8], "sold")
    model.check("selling a piece on its way")
    before = ledger(t)
    t.exec(*cancel(on_way["id"], c[7:8]))
    model.taken_off(on_way["id"], c[7:8])
    cancelled_sold = corrected("cancelling a sold piece")
    t.exec("SELECT create_sale_return(%s,%s::jsonb,%s)", [customer, json.dumps(c[7:8]), t.user_id])
    model.state(c[7:8], "in_stock")
    model.check("the customer returning it")
    t.check(g, "a sold piece taken off its transfer comes back from the customer to the location it left",
            cancelled_sold and not model.problems and model.pieces[c[7]] == ["in_stock", main, None],
            model.problems[:3])
    before = ledger(t)

    t.exec(*deactivate(depot))
    t.check(g, "a location without stock is deactivated",
            t.one("SELECT is_active FROM stock_locations WHERE location_id = %s", [ids[depot]]) is False
            and corrected("deactivating an empty location"), model.problems[:3])
    location(id=ids[depot], active=True)
    heading = t.call_json(*ship(main, depot, c[9:10]))
    model.shipped(heading["id"], c[9:10], depot)
    model.check("shipping to the third location")

    # ── every refusal names what it is about and changes nothing ─────
    t.exec("SELECT create_sale(%s,%s,%s::jsonb,%s)",
           [t.party_id(customer), "2025-07-12", sold(item, c[10:11], 1500), t.user_id])
    model.state(c[10:11], "sold")
    way = on_way["transfer_no"]
    refusals = (
        ("shipping a piece that is already in shipping", ship(main, shop, c[8:9]), (c[8], way)),
        ("shipping a piece from a location it is not at", ship(main, shop, c[1:2]), (c[1], shop)),
        ("shipping a sold piece", ship(main, shop, c[10:11]), (c[10],)),
        ("shipping a serial nobody bought", ship(main, shop, ["MX-NO-SUCH-SERIAL"]), ("MX-NO-SUCH-SERIAL",)),
        # A refusal about the whole transfer is shown on that transfer's own card and says "this transfer".
        ("receiving a piece that is not on the transfer", receive(on_way["id"], c[11:12]), (c[11], "this transfer")),
        ("receiving on a transfer with nothing on its way", receive(first["id"]), ("Nothing on this transfer",)),
        ("cancelling a transfer with nothing on its way", cancel(first["id"]), ("Nothing on this transfer",)),
        ("undoing the receipt of a piece that has moved again", undo(first["id"], c[:1]), (c[0], "moved again")),
        ("undoing the receipt of a piece that was not received", undo(on_way["id"], c[8:9]), (c[8],)),
        ("adding a serial to a transfer after its first receipt", add(first["id"], c[11:12]),
         ("every piece of the transfer", "new transfer")),
        ("changing a bill's location after one of its serials was shipped", bill_location(stock, shop), (c[0],)),
        ("deactivating a location that holds stock", deactivate(shop), (shop,)),
        ("deactivating a location that stock is on its way to", deactivate(depot), (depot,)),
        ("deactivating the starting location", deactivate(main), ("starting location",)),
    )
    state = (snapshot(t), ledger(t))
    for name, call, named in refusals:
        message = None
        cursor = t.cur()
        try:
            cursor.execute(*call)
        except Exception as exc:
            t._rollback()
            message = str(exc).splitlines()[0]
        finally:
            cursor.close()
        missing = [word for word in named if word.lower() not in (message or "").lower()]
        t.check(g, f"{name} is refused in words that say what it is about",
                message is not None and not missing, f"{message!r} does not say {missing}")
    t.check(g, "no refusal changed a location record, a book or the stock", (snapshot(t), ledger(t)) == state)
    model.check("the refusals")
    t.check(g, "after the corrections and the refusals every piece is still at exactly one place",
            not model.problems, model.problems[:4])

    # A renamed location is shown under its new name everywhere; nothing else moves.
    renamed = t.name("MX STORE")
    location(id=ids[shop], name=renamed)
    for place in model.pieces.values():
        place[1:] = [renamed if name == shop else name for name in place[1:]]
    model.check("renaming a location")
    t.check(g, "a renamed location shows its new name for every piece at it or on its way to it",
            not model.problems and ledger(t) == state[1], model.problems[:3])

    # ── an expense linked to a piece stays with it wherever it goes ──
    kept_settings = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, "
                        "paid_from_party_id FROM landed_cost_settings")
    try:
        t.exec("DELETE FROM landed_cost_settings")
        t.exec("SELECT set_landed_cost_settings(%s::jsonb, 'stock locations test', 'disposable fixture')",
               [json.dumps({"attach_enabled": True})])
        carrier = t.add_party("Expense")
        carriage = t.payment(carrier, 300)["payment_id"]
        link = "SELECT save_landed_cost_links(%s,%s,%s::jsonb,%s,%s,%s)"
        t.exec(link, ["payment", carriage, json.dumps([{"target": "serial", "serial": c[11], "amount": 300}]),
                      t.user_id, "", str(uuid4())])
        cost = t.call_json("SELECT landed_cost_serial_json(%s, true)", [c[11]])
        books = ledger(t)
        carried = t.call_json(*ship(main, depot, c[11:12]))
        model.shipped(carried["id"], c[11:12], depot)
        on_the_way = t.call_json("SELECT landed_cost_serial_json(%s, true)", [c[11]])
        t.exec(*receive(carried["id"]))
        model.arrived(carried["id"], c[11:12])
        model.check("moving a piece that carries an expense")
        t.check(g, "a piece with a linked expense ships and is received, and its cost reads the same on the way and there",
                cost and on_the_way == cost and t.call_json("SELECT landed_cost_serial_json(%s, true)", [c[11]]) == cost
                and not model.problems and ledger(t) == books, (cost, model.problems[:3]))
        t.exec(link, ["payment", carriage, json.dumps([{"target": "serial", "serial": c[11], "amount": 0}]),
                      t.user_id, "the test is over", str(uuid4())])

        # A bill with shipping per piece: the same bill twice, the pieces of one moved about and the other left
        # alone. Every change of its shipping and of the bill itself gives both the same cost per piece.
        t.exec("SELECT set_landed_cost_settings(%s::jsonb, 'stock locations test', 'disposable fixture')",
               [json.dumps({"bill_shipping_enabled": True, "shipping_party": carrier, "paid_from_kind": "cash"})])
        save = "SELECT save_landed_cost_bill_shipping(%s, %s::jsonb, %s::jsonb, %s)"
        rewrite = ("SELECT release_landed_cost_bill_shipping(%s, %s::jsonb, %s); "
                   "SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s); " + save)

        def charged(serials, price, rate):
            return json.dumps([{"item_name": item, "qty": len(serials), "unit_price": price, "shipping": rate,
                                "serials": [{"serial": serial, "comment": ""} for serial in serials]}])

        def bought_with_shipping(serials):
            bill = t.exec("SELECT create_purchase(%s,%s,%s::jsonb,%s)",
                          [t.party_id(vendor), "2025-07-01", charged(serials, 1000, "50"), t.user_id])
            t.exec(save, [bill, charged(serials, 1000, "50"), '{"kind": "vendor"}', t.user_id])
            return bill

        def costs(bill):
            return t.q("SELECT c.purchase_cost, c.expenses, c.final_cost FROM purchaseitems i "
                       "JOIN purchaseunits u USING (purchase_item_id), landed_cost_unit_cost(u.unit_id) c "
                       "WHERE i.purchase_invoice_id = %s ORDER BY u.serial_number", [bill])

        moved, still = t.serials("MXS", 4), t.serials("MXT", 4)
        moved_bill, still_bill = bought_with_shipping(moved), bought_with_shipping(still)
        model.bought(moved)
        same = [costs(moved_bill) == costs(still_bill) and len(costs(moved_bill)) == 4]
        books = ledger(t)
        sent = t.call_json(*ship(main, depot, moved[:3]))
        model.shipped(sent["id"], moved[:3], depot)
        t.exec(*receive(sent["id"], moved[:2]))
        model.arrived(sent["id"], moved[:2])
        same.append(costs(moved_bill) == costs(still_bill) and ledger(t) == books)
        for serials, bill in ((moved, moved_bill), (still, still_bill)):     # the rate alone
            t.exec(save, [bill, charged(serials, 1000, "70"), None, t.user_id])
        same.append(costs(moved_bill) == costs(still_bill))
        for serials, bill in ((moved, moved_bill), (still, still_bill)):     # the bill's price, as the screen saves it
            lines_now = charged(serials, 1200, "70")
            t.exec(rewrite, [bill, lines_now, t.user_id, bill, lines_now, vendor, "2025-07-01", t.user_id,
                             bill, lines_now, None, t.user_id])
        same.append(costs(moved_bill) == costs(still_bill))
        for serials, bill in ((moved, moved_bill), (still, still_bill)):     # the last serial taken off the bill
            lines_now = charged(serials[:3], 1200, "70")
            t.exec(rewrite, [bill, lines_now, t.user_id, bill, lines_now, vendor, "2025-07-01", t.user_id,
                             bill, lines_now, None, t.user_id])
        model.removed(moved[3:])
        same.append(costs(moved_bill) == costs(still_bill)
                    and [tuple(float(value) for value in row) for row in costs(moved_bill)] == [(1200.0, 70.0, 1270.0)] * 3)
        model.check("a bill with shipping whose pieces are moved")
        t.check(g, "a bill with shipping costs the same per piece whether its pieces were moved or not: as bought, "
                   "after moving, after a change of rate, of price and of its serials",
                all(same) and not model.problems, (same, model.problems[:3], costs(moved_bill), costs(still_bill)))
        for bill in (moved_bill, still_bill):
            t.exec("SELECT release_landed_cost_bill_shipping(%s, %s::jsonb, %s)", [bill, None, t.user_id])
    finally:
        t.exec("DELETE FROM landed_cost_settings")
        if kept_settings:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(kept_settings[0]))

    # ── switched off: the documents run as they did before ───────────
    settings(enabled=False)
    again, ran, _, _ = documents("Z")
    different = [name for name in names if again.get(name) != plain[name]]
    t.check(g, "switched off again, every action posts what it always posted and none is refused",
            ran == names and not different, different)


if __name__ == "__main__":
    if (ROOT / "tenancy/sql/add_stock_locations.sql").exists():
        raise SystemExit(standalone(run, GROUP))
    print("SKIP: the historical runtime predates stock locations.")
