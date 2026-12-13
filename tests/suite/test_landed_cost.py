#!/usr/bin/env python3
"""Landed cost links against real PostgreSQL tenant schemas.

Attaching, sharing, limits, the safeguards on vouchers, bills and serials, the
settings, and above all that a link never posts: the books and the stock are
compared before and after every link action.
"""

from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "landed cost"
SAVE = "SELECT save_landed_cost_links(%s,%s,%s::jsonb,%s,%s,%s)"
SETTINGS = "SELECT set_landed_cost_settings(%s::jsonb, 'landed cost test', 'disposable fixture')"
D = Decimal


def run(t):
    g = GROUP
    saved = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, "
                "paid_from_party_id FROM landed_cost_settings")
    try:
        t.exec("DELETE FROM landed_cost_settings")
        exercise(t)
    finally:
        t.exec("DELETE FROM landed_cost_settings")
        if saved:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(saved[0]))
    t.assert_tb(g, "the landed cost lifecycle")
    t.no_empty_journals(g, "landed cost")


def exercise(t):
    g = GROUP

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def link(kind, voucher, entries, reason="", key=None):
        return [kind, voucher, json.dumps(entries), t.user_id, reason, key or str(uuid4())]

    def bill_entry(bill, amount, method="equal"):
        return {"target": "bill", "id": bill, "amount": amount, "share_method": method}

    def serial_entry(serial, amount):
        return {"target": "serial", "serial": serial, "amount": amount}

    def save(kind, voucher, entries, reason="", key=None):
        return t.call_json(SAVE, link(kind, voucher, entries, reason, key))

    def books():
        """Everything a link must leave alone: journals, stock, serial states, vouchers, balances."""
        return t.q("""
            SELECT 'journals', count(*), md5(COALESCE(string_agg(to_jsonb(j)::text, ',' ORDER BY journal_id), ''))
            FROM journalentries j
            UNION ALL SELECT 'lines', count(*), md5(COALESCE(string_agg(to_jsonb(j)::text, ',' ORDER BY line_id), ''))
            FROM journallines j
            UNION ALL SELECT 'stock', count(*), md5(COALESCE(string_agg(to_jsonb(m)::text, ',' ORDER BY movement_id), ''))
            FROM stockmovements m
            UNION ALL SELECT 'units', count(*), md5(COALESCE(string_agg(to_jsonb(u)::text, ',' ORDER BY unit_id), ''))
            FROM purchaseunits u
            UNION ALL SELECT 'payments', count(*), md5(COALESCE(string_agg(to_jsonb(p)::text, ',' ORDER BY payment_id), ''))
            FROM payments p
            UNION ALL SELECT 'contras', count(*), md5(COALESCE(string_agg(to_jsonb(c)::text, ',' ORDER BY contra_id), ''))
            FROM contra_entries c
            UNION ALL SELECT 'bills', count(*), md5(COALESCE(string_agg(to_jsonb(b)::text, ',' ORDER BY purchase_invoice_id), ''))
            FROM purchaseinvoices b
            UNION ALL SELECT 'trial balance', count(*), md5(COALESCE(string_agg(to_jsonb(v)::text, ',' ORDER BY to_jsonb(v)::text), ''))
            FROM vw_trial_balance v
        """)

    def links():
        return t.q("SELECT payment_id, contra_id, purchase_invoice_id, unit_id, amount, share_method, source "
                   "FROM landed_cost_links ORDER BY id")

    def shares(bill, voucher_kind, voucher):
        column = "payment_id" if voucher_kind == "payment" else "contra_id"
        return [row[0] for row in t.q(
            f"SELECT s.amount FROM landed_cost_shares(%s) s JOIN landed_cost_links l ON l.id = s.link_id "
            f"WHERE l.{column} = %s AND l.purchase_invoice_id = %s ORDER BY s.unit_id", [bill, voucher, bill])]

    def cost(serial):
        return t.q("SELECT c.* FROM purchaseunits u, landed_cost_unit_cost(u.unit_id) c WHERE u.serial_number = %s",
                   [serial])[0]

    def purchase(vendor, lines, date="2025-07-01"):
        """lines: [(item, unit_price, serials)]; returns the bill id."""
        items = [{"item_name": item, "qty": len(serials), "unit_price": price,
                  "serials": [{"serial": s, "comment": ""} for s in serials]} for item, price, serials in lines]
        return t.exec("SELECT create_purchase(%s,%s,%s::jsonb,%s)",
                      [t.party_id(vendor), date, json.dumps(items), t.user_id])

    def update_purchase(bill, vendor, lines, date="2025-07-01"):
        items = [{"item_name": item, "qty": len(serials), "unit_price": price,
                  "serials": [{"serial": s, "comment": ""} for s in serials]} for item, price, serials in lines]
        return ["SELECT update_purchase_invoice(%s,%s::jsonb,%s,%s,%s)",
                [bill, json.dumps(items), vendor, date, t.user_id]]

    def pay(party, amount):
        return t.payment(party, amount)["payment_id"]

    # ── off by default ────────────────────────────────────────────────────
    status = t.call_json("SELECT landed_cost_status_json()")
    t.check(g, "a company starts with both options off and the safeguards installed",
            status["attach_enabled"] is False and status["bill_shipping_enabled"] is False
            and status["safeguards_installed"] is True and not t.q("SELECT 1 FROM landed_cost_settings"), status)
    t.check(g, "the switch functions read a missing settings row as off",
            t.one("SELECT landed_cost_attach_enabled()") is False
            and t.one("SELECT landed_cost_bill_shipping_enabled()") is False)

    shipping = t.add_party("Expense")
    repair = t.add_party("Expense")
    vendor = t.add_party("Vendor")
    customer = t.add_party("Customer")
    bank = t.add_party("Both")
    t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
    item = t.add_item()

    # Acceptance example A: ten phones at 100,000, shipping 5,000 on the bill, repair 3,000 on one serial.
    phones = t.serials("LC", 10)
    bill = purchase(vendor, [(item, 100000, phones)])
    shipping_payment = pay(shipping, 5000)
    repair_payment = pay(repair, 3000)

    def stored():
        return (links(), t.one("SELECT count(*) FROM landed_cost_requests"),
                t.one("SELECT count(*) FROM landed_cost_link_history"))

    untouched = stored()
    t.err(g, "a company with attaching off refuses a link", SAVE,
          link("payment", shipping_payment, [bill_entry(bill, 5000)]), contains="switched off")
    t.check(g, "a refused link leaves no rows behind", stored() == untouched)

    # ── settings ──────────────────────────────────────────────────────────
    t.err(g, "a settings change needs an operator and a reason",
          "SELECT set_landed_cost_settings('{\"attach_enabled\": true}'::jsonb, ' ', 'reason')", contains="operator")
    t.err(g, "an unknown setting is refused", SETTINGS, [json.dumps({"attach": True})], contains="known")
    t.err(g, "a switch must be true or false", SETTINGS, [json.dumps({"attach_enabled": "yes"})], contains="known")
    history_before = t.one("SELECT count(*) FROM landed_cost_settings_history")
    t.check(g, "switching off what is already off stores nothing",
            settings(attach_enabled=False)["attach_enabled"] is False
            and not t.q("SELECT 1 FROM landed_cost_settings")
            and t.one("SELECT count(*) FROM landed_cost_settings_history") == history_before)
    t.err(g, "bill shipping cannot be switched on by itself", SETTINGS,
          [json.dumps({"bill_shipping_enabled": True})], contains="needs attaching")
    t.check(g, "attaching switches on", settings(attach_enabled=True)["attach_enabled"] is True
            and t.one("SELECT landed_cost_attach_enabled()") is True)
    settings(attach_enabled=True)
    t.check(g, "one change writes one history row and a repeat writes none",
            t.one("SELECT count(*) FROM landed_cost_settings_history") == history_before + 1)
    t.err(g, "the default shipping account must be an expense account", SETTINGS,
          [json.dumps({"shipping_party": vendor})], contains="expense account")
    t.err(g, "an expense account cannot be the default Paid from", SETTINGS,
          [json.dumps({"paid_from_party": repair})], contains="cannot pay")
    t.err(g, "an unknown Paid from account is refused", SETTINGS,
          [json.dumps({"paid_from_party": "NO SUCH PARTY " + t.tag})], contains="existing account")
    t.err(g, "Paid from must be Cash, the vendor or one named account", SETTINGS,
          [json.dumps({"paid_from_kind": "bank"})], contains="Choose Cash")
    t.err(g, "a named account needs the party kind", SETTINGS,
          [json.dumps({"paid_from_kind": "cash", "paid_from_party": bank})], contains="Choose Cash")
    cash_party = t.one("SELECT party_name FROM parties WHERE party_id = get_cash_party_id('purchase')")
    t.err(g, "the Cash Purchase party cannot be the default Paid from", SETTINGS,
          [json.dumps({"paid_from_party": cash_party})], contains="Choose Cash instead")
    vendor_bank = t.add_party("Vendor")
    t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(vendor_bank)])
    t.err(g, "a bank account that cannot pay a contra entry is refused", SETTINGS,
          [json.dumps({"paid_from_party": vendor_bank})], contains="paying side")
    t.err(g, "bill shipping still needs a default Paid from", SETTINGS,
          [json.dumps({"bill_shipping_enabled": True, "shipping_party": shipping})], contains="needs attaching")
    ready = settings(bill_shipping_enabled=True, shipping_party=shipping.lower(), paid_from_party=bank)
    t.check(g, "bill shipping switches on with an expense account and a bank account",
            ready["bill_shipping_enabled"] is True and ready["shipping_party"] == shipping
            and ready["paid_from_kind"] == "party" and ready["paid_from_party"] == bank
            and t.one("SELECT landed_cost_bill_shipping_enabled()") is True, ready)
    for kind in ("cash", "vendor"):
        changed = settings(paid_from_kind=kind)
        t.check(g, f"the default Paid from can be {kind}",
                changed["paid_from_kind"] == kind and changed["paid_from_party_id"] is None, changed)
    t.err(g, "attaching cannot be switched off while bill shipping is on", SETTINGS,
          [json.dumps({"attach_enabled": False})], contains="needs attaching")
    t.err(g, "the default shipping account cannot be cleared while bill shipping is on", SETTINGS,
          [json.dumps({"shipping_party": ""})], contains="needs attaching")
    t.err(g, "a party named in the settings cannot be deleted",
          "DELETE FROM parties WHERE party_id = %s", [t.party_id(shipping)])
    off = settings(bill_shipping_enabled=False)
    t.check(g, "bill shipping switches off and keeps its defaults",
            off["bill_shipping_enabled"] is False and off["shipping_party"] == shipping and off["attach_enabled"], off)
    t.check(g, "every settings change is recorded with its operator and reason",
            t.one("SELECT count(*) FROM landed_cost_settings_history WHERE actor = 'landed cost test' "
                  "AND reason = 'disposable fixture' AND old_settings <> new_settings") == history_before + 5)

    # ── acceptance example A ──────────────────────────────────────────────
    before = books()
    result = save("payment", shipping_payment, [bill_entry(bill, 5000)])
    t.check(g, "a whole payment attaches to a bill",
            result["attached"] == 5000 and result["remaining"] == 0 and result["eligible"]
            and result["links"][0]["pieces"] == 10 and result["links"][0]["target"] == "bill", result)
    t.check(g, "ten serials share 5,000 as 500.00 each",
            shares(bill, "payment", shipping_payment) == [D("500.00")] * 10)
    save("payment", repair_payment, [serial_entry(phones[0], 3000)])
    t.check(g, "the repaired serial costs 100,000 + 500 + 3,000 = 103,500",
            cost(phones[0]) == (D("100000.00"), D("3500.00"), D("103500.00")), cost(phones[0]))
    t.check(g, "the other nine serials cost 100,500",
            all(cost(s) == (D("100000.00"), D("500.00"), D("100500.00")) for s in phones[1:]))
    t.check(g, "attaching posts nothing and changes no stock, voucher or balance", books() == before)
    expenses = t.q("SELECT expense_party, voucher_kind, target_kind, source, amount FROM landed_cost_unit_expenses e "
                   "JOIN purchaseunits u USING (unit_id) WHERE u.serial_number = %s ORDER BY amount", [phones[0]])
    t.check(g, "a serial lists each expense with its account and voucher",
            expenses == [(shipping, "payment", "bill", "manual", D("500.00")),
                         (repair, "payment", "serial", "manual", D("3000.00"))], expenses)
    t.check(g, "an attachment is recorded in the history with its references",
            t.q("SELECT target_kind, target_reference, old_amount, new_amount, actor_id, reason "
                "FROM landed_cost_link_history WHERE voucher_kind = 'payment' AND voucher_id = %s", [repair_payment])
            == [("serial", phones[0], D("0.00"), D("3000.00"), t.user_id, "Attached")])

    # ── sharing and rounding ──────────────────────────────────────────────
    trio = t.serials("LC3", 3)
    mixed = purchase(vendor, [(item, 200000, trio[:1]), (item, 50000, trio[1:])])
    odd = pay(shipping, 1000)
    save("payment", odd, [bill_entry(mixed, 1000)])
    t.check(g, "1,000 over three serials is 333.34, 333.33, 333.33",
            shares(mixed, "payment", odd) == [D("333.34"), D("333.33"), D("333.33")], shares(mixed, "payment", odd))
    six = pay(shipping, 6000)
    save("payment", six, [bill_entry(mixed, 6000)])
    t.check(g, "6,000 shared equally is 2,000 each", shares(mixed, "payment", six) == [D("2000.00")] * 3)
    t.err(g, "changing how a link is shared needs a reason", SAVE,
          link("payment", six, [bill_entry(mixed, 6000, "value")]), contains="reason")
    save("payment", six, [bill_entry(mixed, 6000, "value")], "share by value")
    t.check(g, "6,000 shared by purchase value is 4,000, 1,000, 1,000",
            shares(mixed, "payment", six) == [D("4000.00"), D("1000.00"), D("1000.00")], shares(mixed, "payment", six))
    seven = t.serials("LC7", 7)
    uneven = purchase(vendor, [(item, 333.33, seven[:3]), (item, 0, seven[3:5]), (item, 1999.99, seven[5:])])
    awkward = pay(shipping, 200.02)
    for method in ("equal", "value"):
        save("payment", awkward, [bill_entry(uneven, 100.01, method)], "re-share")
        parts = shares(uneven, "payment", awkward)
        t.check(g, f"awkward amounts shared by {method} are whole paisa and add up exactly",
                sum(parts) == D("100.01") and all(p == p.quantize(D("0.01")) and p >= 0 for p in parts), parts)
    t.check(g, "by purchase value, a zero-priced serial carries nothing",
            shares(uneven, "payment", awkward)[3:5] == [D("0.00"), D("0.00")])
    save("payment", awkward, [bill_entry(mixed, 100.01)])
    t.check(g, "one voucher can sit on several bills",
            t.one("SELECT attached FROM landed_cost_vouchers WHERE kind='payment' AND id=%s", [awkward]) == D("200.02"))

    # ── what the attach screen reads ──────────────────────────────────────
    before = books(), links()

    def preview(bill_id, amount, method):
        return t.call_json("SELECT landed_cost_preview_json(%s,%s,%s)", [bill_id, amount, method])

    def found(query):
        return [row["id"] for row in t.call_json("SELECT landed_cost_find_bills_json(%s)", [query])]

    shown = preview(mixed, 6000, "value")
    t.check(g, "the preview of an amount is exactly what attaching it then stores",
            [D(str(row["share"])) for row in shown["shares"]] == shares(mixed, "payment", six)
            and [row["serial"] for row in shown["shares"]] == trio
            and [D(str(row["purchase_cost"])) for row in shown["shares"]] == [D("200000"), D("50000"), D("50000")]
            and shown["bill"]["id"] == mixed and shown["bill"]["pieces"] == 3 and shown["method"] == "value",
            shown)
    t.check(g, "the preview shares 1,000 over three serials as 333.34, 333.33, 333.33",
            [D(str(row["share"])) for row in preview(mixed, 1000, "equal")["shares"]]
            == [D("333.34"), D("333.33"), D("333.33")])
    for amount, method in ((0.01, "equal"), (0.02, "value"), (999999.99, "value"), (12345.67, "equal")):
        parts = [D(str(row["share"])) for row in preview(uneven, amount, method)["shares"]]
        t.check(g, f"a preview of {amount} by {method} is whole paisa and adds up",
                sum(parts) == D(str(amount)) and len(parts) == 7 and all(part >= 0 for part in parts), parts)
    t.check(g, "an unknown sharing method previews as equal, and a missing bill previews as nothing",
            preview(mixed, 300, "other")["method"] == "equal"
            and [D(str(row["share"])) for row in preview(mixed, 300, "other")["shares"]] == [D("100.00")] * 3
            and t.one("SELECT landed_cost_preview_json(%s, 10, 'equal')", [2 ** 40]) is None)
    t.check(g, "a bill's summary counts its serials and what is attached to it",
            t.call_json("SELECT landed_cost_bill_json(%s)", [mixed])
            == {"id": mixed, "opening": False, "vendor": vendor, "date": "2025-07-01", "total": 300000.0,
                "pieces": 3, "expenses": 7100.01},
            t.call_json("SELECT landed_cost_bill_json(%s)", [mixed]))
    t.check(g, "a bill is found by number, by vendor, by date and by any serial on it",
            found(str(mixed)) == [mixed] and {bill, mixed, uneven} <= set(found(vendor.lower()))
            and mixed in found("2025-07-01") and found(trio[2]) == [mixed] and found(trio[2].lower()) == [mixed]
            and found(f"  {mixed}  ") == [mixed])
    t.check(g, "a bill search for nothing, for an unknown number or for another company's words finds nothing",
            found("") == [] and found(None) == [] and found(str(2 ** 40)) == []
            and found("no vendor is called this") == [] and found("'; DROP TABLE payments; --") == [])
    t.check(g, "a bill search returns the newest bills first and at most 25",
            len(found("2025-07-01")) <= 25 and found("2025-07-01") == sorted(found("2025-07-01"), reverse=True))
    scanned = t.call_json("SELECT landed_cost_serials_json(%s::text[])",
                          [[trio[1], "no such serial", f" {trio[0].lower()} ", phones[0]]])
    t.check(g, "scanned serials come back in the order given, found or not, with item, bill and state",
            [(row["entered"].strip(), row["found"], row["serial"], row["bill_id"], row["state"]) for row in scanned]
            == [(trio[1], True, trio[1], mixed, "in_stock"), ("no such serial", False, None, None, None),
                (trio[0].lower(), True, trio[0], mixed, "in_stock"), (phones[0], True, phones[0], bill, "in_stock")]
            and D(str(scanned[0]["purchase_cost"])) == D("50000") and scanned[0]["item_name"] == item, scanned)
    t.check(g, "reading for the attach screen changes nothing", before == (books(), links()))

    # ── limits and eligibility ────────────────────────────────────────────
    part = pay(repair, 900)
    save("payment", part, [serial_entry(phones[1], 400), serial_entry(phones[2], 300)])
    t.check(g, "a voucher can be attached in part and over several serials",
            t.q("SELECT amount, attached, remaining FROM landed_cost_vouchers WHERE kind='payment' AND id=%s", [part])
            == [(D("900.00"), D("700.00"), D("200.00"))])
    t.err(g, "attaching more than the voucher posted is refused", SAVE,
          link("payment", part, [serial_entry(phones[3], 200.01)]), contains="exceed")
    t.err(g, "raising a link past the voucher amount is refused", SAVE,
          link("payment", part, [serial_entry(phones[1], 600.01)], "raise"), contains="exceed")
    save("payment", part, [serial_entry(phones[3], 200)])
    t.check(g, "several vouchers can sit on one serial",
            cost(phones[1]) == (D("100000.00"), D("900.00"), D("100900.00")), cost(phones[1]))
    vendor_payment = pay(vendor, 1000)
    t.err(g, "a payment to a vendor cannot be attached", SAVE,
          link("payment", vendor_payment, [bill_entry(bill, 100)]), contains="expense account")
    trade_contra = t.contra(bank, vendor, 500)["contra_id"]
    t.err(g, "a contra entry to a vendor cannot be attached", SAVE,
          link("contra", trade_contra, [bill_entry(bill, 100)]), contains="expense account")
    bank_paid = t.contra(bank, shipping, 800)["contra_id"]
    paid = save("contra", bank_paid, [serial_entry(phones[4], 300), serial_entry(phones[5], 500)])
    t.check(g, "an expense paid from a bank account attaches to serials",
            paid["attached"] == 800 and paid["paid_from"] == bank and paid["expense_party"] == shipping, paid)
    for name, kind, voucher, entries, text in [
        ("a missing voucher", "payment", 2147483000, [bill_entry(bill, 1)], "no longer exists"),
        ("a missing bill", "payment", part, [bill_entry(2147483000, 0)], "not found"),
        ("a missing serial", "payment", part, [serial_entry("NO-SUCH-SERIAL-" + t.tag, 0)], "not found"),
        ("an unknown voucher kind", "receipt", part, [bill_entry(bill, 1)], "payment or a contra"),
        ("a negative amount", "payment", part, [serial_entry(phones[1], -1)], "two decimals"),
        ("three decimals", "payment", part, [serial_entry(phones[1], "1.005")], "two decimals"),
        ("a non-numeric amount", "payment", part, [serial_entry(phones[1], "abc")], "two decimals"),
        ("an unknown sharing method", "payment", part, [bill_entry(bill, 1, "weight")], "two decimals"),
        ("an unknown target", "payment", part, [{"target": "item", "id": 1, "amount": 1}], "two decimals"),
        ("the same serial twice", "payment", part, [serial_entry(phones[1], 1), serial_entry(phones[1], 2)], "twice"),
        ("an empty list", "payment", part, [], "between 1 and 1000"),
    ]:
        t.err(g, f"{name} is refused", SAVE, link(kind, voucher, entries, "invalid"), contains=text)
    t.err(g, "a request needs a user", SAVE,
          ["payment", part, json.dumps([serial_entry(phones[1], 1)]), None, "", str(uuid4())], contains="between 1 and 1000")

    # ── changing, removing and repeating ──────────────────────────────────
    before = books()
    t.err(g, "changing an amount needs a reason", SAVE,
          link("payment", part, [serial_entry(phones[1], 350)]), contains="reason")
    history = t.one("SELECT count(*) FROM landed_cost_link_history")
    save("payment", part, [serial_entry(phones[1], 350), serial_entry(phones[2], 300)], "typing error")
    t.check(g, "a change with a reason is saved, and an unchanged target writes no history",
            t.one("SELECT amount FROM landed_cost_links l JOIN purchaseunits u USING (unit_id) "
                  "WHERE l.payment_id=%s AND u.serial_number=%s", [part, phones[1]]) == D("350.00")
            and t.one("SELECT count(*) FROM landed_cost_link_history") == history + 1
            and t.q("SELECT old_amount, new_amount, reason FROM landed_cost_link_history ORDER BY id DESC LIMIT 1")
            == [(D("400.00"), D("350.00"), "typing error")])
    key = str(uuid4())
    first = save("payment", part, [serial_entry(phones[2], 0)], "wrong serial", key)
    state = (links(), t.one("SELECT count(*) FROM landed_cost_link_history"))
    again = save("payment", part, [serial_entry(phones[2], 0)], "wrong serial", key)
    t.check(g, "removing a link deletes it and a repeated request changes nothing",
            first == again and state == (links(), t.one("SELECT count(*) FROM landed_cost_link_history"))
            and not t.q("SELECT 1 FROM landed_cost_links l JOIN purchaseunits u USING (unit_id) "
                        "WHERE l.payment_id=%s AND u.serial_number=%s", [part, phones[2]]))
    t.err(g, "a request key cannot be reused for a different attachment", SAVE,
          link("payment", part, [serial_entry(phones[2], 5)], "wrong serial", key), contains="already used")
    # A screen sends the amount it showed; if that moved, the change is refused and nothing is saved.
    state = (links(), t.one("SELECT count(*) FROM landed_cost_link_history"))
    t.err(g, "a change from a screen that showed an older amount is refused", SAVE,
          link("payment", part, [dict(serial_entry(phones[1], 100), expected="400.00")], "stale"),
          contains="has changed")
    t.err(g, "a new link from a screen that did not show the existing one is refused", SAVE,
          link("payment", part, [dict(serial_entry(phones[1], 100), expected="0.00")], "stale"),
          contains="has changed")
    t.err(g, "an unreadable expected amount is refused", SAVE,
          link("payment", part, [dict(serial_entry(phones[1], 100), expected="lots")], "stale"),
          contains="two decimals")
    t.err(g, "one stale entry refuses the whole request", SAVE,
          link("payment", part, [dict(serial_entry(phones[3], 10), expected="0.00"),
                                 dict(serial_entry(phones[1], 100), expected="1.00")], "stale"),
          contains="has changed")
    t.check(g, "refused stale changes leave the links and their history alone",
            state == (links(), t.one("SELECT count(*) FROM landed_cost_link_history")))
    save("payment", part, [dict(serial_entry(phones[1], 360), expected="350.00")], "seen and changed")
    save("payment", part, [dict(serial_entry(phones[1], 350), expected="360")], "and back")
    t.check(g, "a change that names the amount now shown is saved",
            t.one("SELECT amount FROM landed_cost_links l JOIN purchaseunits u USING (unit_id) "
                  "WHERE l.payment_id=%s AND u.serial_number=%s", [part, phones[1]]) == D("350.00"))
    t.check(g, "changing and removing links posts nothing either", books() == before and t.tb_diff() == 0)

    # ── safeguards on vouchers ────────────────────────────────────────────
    def payment_update(payment, **changes):
        return ["SELECT update_payment(%s, %s::jsonb)", [payment, json.dumps(changes)]]

    def contra_update(contra, **changes):
        return ["SELECT update_contra(%s, %s::jsonb)", [contra, json.dumps(changes)]]

    t.err(g, "a linked payment cannot be deleted", "SELECT delete_payment(%s)", [part], contains="attached to stock")
    t.err(g, "a linked payment cannot drop below what is attached",
          *payment_update(part, amount=549.99), contains="550.00 attached")
    t.err(g, "a linked payment cannot move to another expense account",
          *payment_update(part, party_name=shipping), contains="expense account")
    before_links = links()
    t.ok(g, "a linked payment can drop exactly to what is attached", *payment_update(part, amount=550))
    t.ok(g, "a linked payment can rise, and change its date and description",
         *payment_update(part, amount=1200, payment_date="2025-08-15", description="repair, corrected"))
    t.check(g, "editing a linked payment keeps its links and reposts the new amount",
            links() == before_links and t.q(
                "SELECT amount, attached, remaining, posted_on::text FROM landed_cost_vouchers "
                "WHERE kind='payment' AND id=%s", [part]) == [(D("1200.00"), D("550.00"), D("650.00"), "2025-08-15")])
    t.err(g, "a linked contra entry cannot be deleted", "SELECT delete_contra(%s)", [bank_paid],
          contains="attached to stock")
    t.err(g, "a linked contra entry cannot drop below what is attached",
          *contra_update(bank_paid, amount=799), contains="800.00 attached")
    t.err(g, "a linked contra entry cannot move to another receiving party",
          *contra_update(bank_paid, to_party_name=repair), contains="expense account")
    other_bank = t.add_party("Both")
    t.ok(g, "a linked contra entry can change its paying account and rise",
         *contra_update(bank_paid, from_party_name=other_bank, amount=850))
    t.err(g, "an expense account with a linked payment cannot be deleted",
          "DELETE FROM parties WHERE party_id = %s", [t.party_id(repair)], contains="attached to stock")
    loose = pay(repair, 40)
    t.ok(g, "an unlinked payment is still edited and deleted as before", *payment_update(loose, amount=45))
    t.ok(g, "an unlinked payment deletes", "SELECT delete_payment(%s)", [loose])

    # ── safeguards on bills and serials ───────────────────────────────────
    t.err(g, "a bill with an attached expense cannot be deleted", "SELECT delete_purchase(%s)", [mixed],
          contains=f"Purchase bill {mixed} has expenses attached")
    t.err(g, "a serial with an attached expense cannot be removed from its bill",
          *update_purchase(bill, vendor, [(item, 100000, phones[1:])]), contains=f"Serial {phones[0]} has an expense")
    t.err(g, "a bill whose serial has an expense cannot be deleted", "SELECT delete_purchase(%s)", [bill],
          contains="has an expense attached")
    before_links = links()
    t.ok(g, "a bill keeps its links when prices change",
         *update_purchase(mixed, vendor, [(item, 50000, trio[:1]), (item, 200000, trio[1:2]), (item, 50000, trio[2:])]))
    t.check(g, "shares by purchase value follow the new prices",
            links() == before_links
            and shares(mixed, "payment", six) == [D("1000.00"), D("4000.00"), D("1000.00")], shares(mixed, "payment", six))
    t.ok(g, "a serial without its own expense can leave a bill that has a bill-level expense",
         *update_purchase(mixed, vendor, [(item, 50000, trio[:1]), (item, 200000, trio[1:2])]))
    t.check(g, "the bill-level expense is shared again over the serials that remain",
            links() == before_links and shares(mixed, "payment", odd) == [D("500.00"), D("500.00")]
            and shares(mixed, "payment", six) == [D("1200.00"), D("4800.00")], shares(mixed, "payment", six))
    extra = t.serials("LC3B", 2)
    t.ok(g, "serials can be added to a bill that has a bill-level expense",
         *update_purchase(mixed, vendor, [(item, 50000, trio[:1]), (item, 200000, trio[1:2]), (item, 50000, extra)]))
    t.check(g, "added serials take a share",
            shares(mixed, "payment", odd) == [D("250.00")] * 4 and sum(shares(mixed, "payment", six)) == D("6000.00"))
    plain = t.serials("LCP", 2)
    unlinked = purchase(vendor, [(item, 10, plain)])
    t.ok(g, "a bill with no expense is edited as before", *update_purchase(unlinked, vendor, [(item, 12, plain[:1])]))
    t.ok(g, "a bill with no expense deletes as before", "SELECT delete_purchase(%s)", [unlinked])

    opening = t.serials("LCO", 2)
    load = t.call_json("SELECT create_opening_stock(%s::jsonb)", [json.dumps({
        "as_of_date": "2025-01-01", "created_by_id": str(t.user_id),
        "items": [{"item_name": item, "unit_price": 700, "serials": [{"serial": s, "comment": ""} for s in opening]}]})])
    load_id = load["opening_stock_id"]
    carriage = pay(shipping, 60)
    save("payment", carriage, [bill_entry(load_id, 60)])
    t.check(g, "an expense attaches to an opening stock load",
            cost(opening[0]) == (D("700.00"), D("30.00"), D("730.00")), cost(opening[0]))
    t.err(g, "an opening stock load with an attached expense cannot be deleted",
          "SELECT delete_opening_stock(%s)", [load_id], contains=f"Opening stock {load_id} has expenses attached")

    # ── sales and returns never touch a link ──────────────────────────────
    before_links = links()
    before_costs = [cost(s) for s in phones]
    t.sale(customer, phones[:3], unit_price=110000, item_name=item)
    t.sale_return(customer, phones[:1])
    t.sale(customer, phones[:1], unit_price=109000, item_name=item)
    t.purchase_return(vendor, phones[9:])
    t.check(g, "selling, returning, reselling and purchase-returning serials leaves every link and cost as it was",
            links() == before_links and [cost(s) for s in phones] == before_costs
            and t.in_stock(phones[9]) is False and t.active_sold(phones[0]) == 1)
    t.check(g, "cost of goods sold stays the purchase price: the sale's profit ignores linked expenses",
            t.q("SELECT revenue, cost, profit FROM vw_sold_serial_profit WHERE serial_number = %s", [phones[1]])
            == [(D("110000.00"), D("100000.00"), D("10000.00"))])

    # ── two requests for the last amount ──────────────────────────────────
    from test_split_payments import post_together
    last = pay(repair, 100)
    outcomes = post_together(t, SAVE, [link("payment", last, [serial_entry(phones[6], 100)]),
                                      link("payment", last, [serial_entry(phones[7], 100)])])
    t.check(g, "two simultaneous requests for a voucher's last amount give exactly one success",
            sum(isinstance(o, dict) or (isinstance(o, str) and o.startswith("{")) for o in outcomes) == 1
            and any("exceed" in str(o) for o in outcomes)
            and t.one("SELECT attached FROM landed_cost_vouchers WHERE kind='payment' AND id=%s", [last]) == D("100.00"),
            outcomes)

    # ── switched off with links present ───────────────────────────────────
    settings(attach_enabled=False)
    t.check(g, "with attaching off, links and costs stay readable",
            cost(phones[0]) == (D("100000.00"), D("3500.00"), D("103500.00"))
            and t.call_json("SELECT landed_cost_voucher_json('payment', %s)", [repair_payment])["attached"] == 3000)
    t.err(g, "with attaching off, a link cannot be added", SAVE,
          link("payment", part, [serial_entry(phones[8], 10)]), contains="switched off")
    t.err(g, "with attaching off, a link cannot be removed", SAVE,
          link("payment", repair_payment, [serial_entry(phones[0], 0)], "remove"), contains="switched off")
    t.err(g, "with attaching off, the safeguards stay in force", "SELECT delete_payment(%s)", [repair_payment],
          contains="attached to stock")
    settings(attach_enabled=True)

    # ── removing links frees the records again ────────────────────────────
    save("payment", carriage, [bill_entry(load_id, 0)], "undo")
    t.check(g, "an opening stock load deletes once its expense is removed",
            t.call_json("SELECT delete_opening_stock(%s)", [load_id])["status"] == "success")
    save("payment", last, [{"target": "serial", "serial": row[0], "amount": 0} for row in t.q(
        "SELECT u.serial_number FROM landed_cost_links l JOIN purchaseunits u USING (unit_id) WHERE l.payment_id=%s",
        [last])], "undo")
    t.ok(g, "a payment deletes once its links are removed", "SELECT delete_payment(%s)", [last])

    final = t.call_json("SELECT landed_cost_status_json()")
    t.check(g, "no voucher has more attached than it posted and none stopped being an expense",
            final["vouchers_over_attached"] == 0 and final["vouchers_no_longer_expenses"] == 0
            and final["trial_balance_difference"] == 0 and final["safeguards_installed"] is True
            and final["links"] == len(links()), final)
    t.check(g, "no link points at a missing voucher, bill or serial",
            t.one("""SELECT count(*) FROM landed_cost_links l
                     WHERE (l.payment_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM payments p WHERE p.payment_id = l.payment_id))
                        OR (l.contra_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM contra_entries c WHERE c.contra_id = l.contra_id))
                        OR (l.purchase_invoice_id IS NOT NULL AND NOT EXISTS (
                                SELECT 1 FROM purchaseinvoices b WHERE b.purchase_invoice_id = l.purchase_invoice_id))
                        OR (l.unit_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM purchaseunits u WHERE u.unit_id = l.unit_id))
                  """) == 0)


if __name__ == "__main__":
    if (ROOT / "tenancy/sql/add_landed_cost.sql").exists():
        raise SystemExit(standalone(run, GROUP))
    print("SKIP: the historical runtime predates landed cost.")
