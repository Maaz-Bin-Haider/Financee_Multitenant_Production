#!/usr/bin/env python3
"""Landed cost through the life of a bill, against real PostgreSQL tenant schemas.

Walks the "Returns and edits" table of LANDED_COST_PLAN.md on bills that carry
both an expense attached by hand and shipping entered on the bill: purchase
returns, sales, sale returns and resales, edits once pieces are sold, returned
or reserved, a month close, the option switched off, and two saves at the same
moment. Rows already proven by test_landed_cost.py and
test_landed_cost_purchase_shipping.py are not repeated here.

A step that must change nothing is compared with a picture of the bill taken
before it. A refused step must leave that picture and the books as they were.
"""

from decimal import Decimal
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "landed cost lifecycle"
SETTINGS = "SELECT set_landed_cost_settings(%s::jsonb, 'lifecycle test', 'disposable fixture')"
LINK = "SELECT save_landed_cost_links(%s,%s,%s::jsonb,%s,%s,%s)"
SAVE = "SELECT save_landed_cost_bill_shipping(%s, %s::jsonb, %s::jsonb, %s)"
RELEASE = "SELECT release_landed_cost_bill_shipping(%s, %s::jsonb, %s)"
UPDATE = "SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s)"
ALLOCATE = "SELECT apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)"
ALLOCATIONS = "SELECT set_invoice_allocations_enabled(%s, 'lifecycle test', 'disposable fixture')"
DATE = "2025-07-01"
CLOSED = (2023, 3)
D = Decimal


def run(t):
    g = GROUP
    saved = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, "
                "paid_from_party_id FROM landed_cost_settings")
    # Only this module's own bills are cleaned up: shipping entered by anyone else stays exactly as it is.
    earlier = t.one("SELECT COALESCE(max(purchase_invoice_id), 0) FROM purchaseinvoices")
    untouched = ("SELECT count(*), COALESCE(sum(posted), 0) FROM landed_cost_bill_shipping_state() "
                 "WHERE purchase_invoice_id <= %s")
    before = t.q(untouched, [earlier])
    closed = []
    try:
        t.exec("DELETE FROM landed_cost_settings")
        exercise(t, closed)
        t.exec("DELETE FROM landed_cost_settings")
        requests(t)
    finally:
        for year, month in closed:
            t.exec("SELECT reverse_period_close(%s,%s)", [year, month])
        t.exec("DELETE FROM landed_cost_settings")
        t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
               "paid_from_kind) SELECT true, true, party_id, 'cash' FROM parties WHERE party_type = 'Expense' "
               "ORDER BY party_id LIMIT 1")
        for bill in t.q("SELECT purchase_invoice_id FROM landed_cost_bill_shipping WHERE purchase_invoice_id > %s "
                        "ORDER BY 1", [earlier]):
            t.exec(RELEASE, [bill[0], None, t.user_id])
        left = t.one("SELECT count(*) FROM landed_cost_bill_shipping WHERE purchase_invoice_id > %s", [earlier])
        t.exec("DELETE FROM landed_cost_settings")
        if saved:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(saved[0]))
    t.check(g, "every bill's shipping can be released again, and shipping on other bills is untouched",
            left == 0 and t.q(untouched, [earlier]) == before, (left, before, t.q(untouched, [earlier])))
    t.assert_tb(g, "the landed cost lifecycle")
    t.no_empty_journals(g, "landed cost lifecycle")


def items_of(lines):
    """lines: [(item, unit price, shipping per piece or None, serials)]"""
    return json.dumps([
        {"item_name": item, "qty": len(serials), "unit_price": price,
         "serials": [{"serial": serial, "comment": ""} for serial in serials],
         **({} if rate is None else {"shipping": rate})}
        for item, price, rate, serials in lines])


def figures(found):
    return {key: D(str(value)) for key, value in (found or {}).items()
            if key in ("sold_price", "margin", "margin_after")}


def exercise(t, closed):
    g = GROUP

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def chosen(paid_from):
        return None if paid_from is None else json.dumps(paid_from)

    def buy(vendor, lines, paid_from=None, date=DATE):
        items = items_of(lines)
        bill = t.exec("SELECT create_purchase(%s,%s,%s::jsonb,%s)", [t.party_id(vendor), date, items, t.user_id])
        t.call_json(SAVE, [bill, items, chosen(paid_from), t.user_id])
        return bill

    def save(bill, lines, paid_from=None):
        """A change of shipping alone, as the purchase screen saves it."""
        return t.call_json(SAVE, [bill, items_of(lines), chosen(paid_from), t.user_id])

    def rewrite_sql(bill, vendor, lines, date=DATE):
        """The purchase screen's edit in one transaction: release, rewrite the bill, save its shipping."""
        items = items_of(lines)
        return "; ".join([RELEASE, UPDATE, SAVE]), [bill, items, t.user_id, bill, items, vendor, date, t.user_id,
                                                    bill, items, None, t.user_id]

    def rewrite(bill, vendor, lines, date=DATE):
        return t.call_json(*rewrite_sql(bill, vendor, lines, date))

    def refused(sql, params):
        """The first line of the error a call raises, or None when it goes through."""
        try:
            t.exec(sql, params)
        except Exception as exc:
            t._rollback()
            return str(exc).splitlines()[0]
        return None

    def pay(party, amount, date="2025-07-03"):
        return t.payment(party, amount, date=date)["payment_id"]

    def attach(payment, entries, reason=""):
        return t.call_json(LINK, ["payment", payment, json.dumps(entries), t.user_id, reason, str(uuid4())])

    def to_serial(serial, amount):
        return {"target": "serial", "serial": serial, "amount": amount}

    def to_bill(bill, amount):
        return {"target": "bill", "id": bill, "amount": amount, "share_method": "equal"}

    def voucher(bill):
        """(kind, id, reference, date, posted, linked, in step) of a bill's shipping voucher, or None."""
        rows = t.q("SELECT voucher_kind, voucher_id, reference_no, posted_on::text, posted, linked, in_step "
                   "FROM landed_cost_bill_shipping_state(%s)", [bill])
        return rows[0] if rows else None

    def picture(bill):
        """Everything landed cost holds for a bill: its shipping voucher, every link, each serial's cost."""
        return (
            voucher(bill),
            t.q("SELECT COALESCE(u.serial_number, 'the bill'), l.source, l.share_method, l.amount, "
                "l.payment_id, l.contra_id, l.charge_id FROM landed_cost_links l "
                "LEFT JOIN purchaseunits u USING (unit_id) LEFT JOIN purchaseitems i USING (purchase_item_id) "
                "WHERE l.purchase_invoice_id = %s OR i.purchase_invoice_id = %s ORDER BY 1, 2, 5, 6, 7",
                [bill, bill]),
            t.q("SELECT u.serial_number, c.purchase_cost, c.expenses, c.final_cost FROM purchaseitems i "
                "JOIN purchaseunits u USING (purchase_item_id), landed_cost_unit_cost(u.unit_id) c "
                "WHERE i.purchase_invoice_id = %s ORDER BY 1", [bill]))

    def by_hand(shown):
        return [row for row in shown[1] if row[1] == "manual"]

    def cost(serial):
        return tuple(t.q("SELECT c.purchase_cost, c.expenses, c.final_cost FROM purchaseunits u, "
                         "landed_cost_unit_cost(u.unit_id) c WHERE u.serial_number = %s", [serial])[0])

    def serial(number):
        return t.call_json("SELECT landed_cost_serial_json(%s, true)", [number])

    def owed(party):
        """What the books say the company owes this party."""
        return t.one("SELECT COALESCE(sum(credit - debit), 0) FROM journallines WHERE party_id = %s",
                     [t.party_id(party)])

    def spent(party, start, end):
        """What was spent on an expense party, apart from the closing entry that empties its account."""
        return t.one("SELECT COALESCE(sum(l.debit - l.credit), 0) FROM journallines l "
                     "JOIN journalentries e USING (journal_id) WHERE l.party_id = %s AND e.entry_date BETWEEN %s AND %s "
                     "AND e.description NOT LIKE 'Month-End Close%%'", [t.party_id(party), start, end])

    def profit(serials):
        """Revenue, cost of goods sold and profit of sold serials, as the profit reports read them."""
        return t.q("SELECT serial_number, revenue, cost, profit FROM vw_sold_serial_profit "
                   "WHERE serial_number = ANY(%s) ORDER BY 1", [list(serials)])

    def bill_row(bill):
        return t.q("SELECT vendor_id, invoice_date::text, total_amount FROM purchaseinvoices "
                   "WHERE purchase_invoice_id = %s", [bill])[0]

    def books():
        return t.q("SELECT (SELECT count(*) FROM journalentries), (SELECT count(*) FROM journallines), "
                   "(SELECT COALESCE(sum(debit), 0) FROM journallines), (SELECT count(*) FROM payments), "
                   "(SELECT count(*) FROM contra_entries), (SELECT count(*) FROM landed_cost_charges), "
                   "(SELECT count(*) FROM landed_cost_links), (SELECT count(*) FROM landed_cost_link_history), "
                   "(SELECT count(*) FROM stockmovements), (SELECT count(*) FROM purchaseunits), "
                   "(SELECT count(*) FROM soldunits)")

    shipping, repair = t.add_party("Expense"), t.add_party("Expense")
    vendor, second_vendor = t.add_party("Vendor"), t.add_party("Vendor")
    bank, customer = t.add_party("Both"), t.add_party("Customer")
    t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
    item = t.add_item()
    settings(attach_enabled=True, bill_shipping_enabled=True, shipping_party=shipping, paid_from_party=bank)

    # ── one bill with both kinds of expense ──────────────────────────────
    phones = t.serials("LLA", 8)
    bill = buy(vendor, [(item, 1000, "100", phones)], {"kind": "vendor"})
    repair_payment, freight = pay(repair, 300), pay(repair, 160)
    attach(repair_payment, [to_serial(phones[0], 300)])
    attach(freight, [to_bill(bill, 160)])
    start = picture(bill)
    t.check(g, "one bill carries shipping charged to its vendor, a repair on one serial and freight over all eight",
            start[0][0] == "charge" and start[0][4:] == (D("800.00"), D("800.00"), True)
            and cost(phones[0]) == (D("1000.00"), D("420.00"), D("1420.00"))
            and cost(phones[7]) == (D("1000.00"), D("120.00"), D("1120.00")) and owed(vendor) == D("8800.00"),
            (start[0], cost(phones[0]), cost(phones[7]), owed(vendor)))

    # ── purchase return, and editing or deleting that return ──────────────
    returned = t.purchase_return(vendor, phones[7:])
    after_return = picture(bill), owed(vendor), t.in_stock(phones[7]), serial(phones[7])["state"]
    t.exec("SELECT update_purchase_return(%s,%s::jsonb,%s)", [returned, json.dumps(phones[6:]), t.user_id])
    after_edit = picture(bill), owed(vendor)
    t.exec("SELECT delete_purchase_return(%s)", [returned])
    after_delete = picture(bill), owed(vendor), t.in_stock(phones[7])
    t.check(g, "a purchase return credits the vendor the purchase price only, and no link or voucher moves",
            after_return == (start, D("7800.00"), False, "returned"), after_return[1:])
    t.check(g, "editing that return to two pieces and then deleting it changes nothing either",
            after_edit == (start, D("6800.00")) and after_delete == (start, D("8800.00"), True),
            (after_edit[1], after_delete[1:]))

    # ── when the shipping on a returned piece does come back ──────────────
    t.purchase_return(vendor, phones[7:])
    own_line = [(item, 1000, "100", phones[:7]), (item, 1000, "", phones[7:])]
    rewrite(bill, vendor, own_line)
    now = picture(bill)
    t.check(g, "a returned piece moved to its own line with its shipping cleared takes 100 off the voucher and the vendor",
            now[0][:2] == start[0][:2] and now[0][4:] == (D("700.00"), D("700.00"), True)
            and cost(phones[7]) == (D("1000.00"), D("20.00"), D("1020.00")) and by_hand(now) == by_hand(start)
            and owed(vendor) == D("7700.00") and t.in_stock(phones[7]) is False
            and bill_row(bill)[2] == D("8000.00"), (now[0], cost(phones[7]), owed(vendor), bill_row(bill)))

    # ── sale, sale edit, sale delete ──────────────────────────────────────
    base = picture(bill)
    sale = t.sale(customer, phones[:2], unit_price=1500, item_name=item)
    sold, sold_profit, after_sale = serial(phones[1]), profit(phones[1:2]), picture(bill)
    t.exec("SELECT update_sale_invoice(%s,%s::jsonb,%s,%s,%s)",
           [sale, json.dumps([{"item_name": item, "qty": 2, "unit_price": 1600, "serials": phones[:2]}]),
            customer, "2025-07-02", t.user_id])
    repriced, after_reprice = serial(phones[1]), picture(bill)
    t.exec("SELECT delete_sale(%s)", [sale])
    unsold = serial(phones[1])
    t.check(g, "a sale shows its margin after linked expenses while cost of goods sold stays the purchase price",
            figures(sold["sale"]) == {"sold_price": D("1500"), "margin": D("500"), "margin_after": D("380")}
            and sold_profit == [(phones[1], D("1500.00"), D("1000.00"), D("500.00"))], (sold, sold_profit))
    t.check(g, "selling, repricing the sale and deleting it leave every link and the shipping voucher alone",
            figures(repriced["sale"]) == {"sold_price": D("1600"), "margin": D("600"), "margin_after": D("480")}
            and after_sale == base and after_reprice == base and picture(bill) == base
            and unsold["sale"] is None and unsold["state"] == "in_stock", (repriced, unsold))

    # ── sale return, then resale ──────────────────────────────────────────
    t.sale(customer, phones[:2], unit_price=1500, item_name=item)
    t.sale_return(customer, phones[:1])
    back = serial(phones[0])
    t.sale(customer, phones[:1], unit_price=1450, item_name=item)
    resold = serial(phones[0])
    t.check(g, "a returned sale is back in stock at the same final cost, and the resale counts its expenses once",
            back["state"] == "in_stock" and back["sale"] is None and D(str(back["final_cost"])) == D("1420")
            and figures(resold["sale"]) == {"sold_price": D("1450"), "margin": D("450"), "margin_after": D("30")}
            and D(str(resold["expense_total"])) == D("420") and picture(bill) == base, (back, resold))

    # ── editing the bill after pieces were sold or returned ───────────────
    sold_before = profit(phones[:2])
    raised = save(bill, [(item, 1000, "110", phones[:7]), (item, 1000, "", phones[7:])])
    t.check(g, "a rate changed after two pieces were sold moves the voucher and their final cost, never their cost of goods sold",
            raised["touched"] == ["charge"] and voucher(bill)[4:] == (D("770.00"), D("770.00"), True)
            and cost(phones[1]) == (D("1000.00"), D("130.00"), D("1130.00"))
            and figures(serial(phones[1])["sale"])["margin_after"] == D("370")
            and profit(phones[:2]) == sold_before and owed(vendor) == D("7770.00"),
            (raised, voucher(bill), cost(phones[1]), owed(vendor)))
    before = picture(bill), books()
    sold_leaving = refused(*rewrite_sql(bill, vendor, [(item, 1000, "110", phones[1:7]), (item, 1000, "", phones[7:])]))
    returned_leaving = refused(*rewrite_sql(bill, vendor, [(item, 1000, "110", phones[:7])]))
    t.check(g, "a sold or returned piece cannot leave its bill, and the refused edit leaves the shipping and the books alone",
            "already sold cannot be removed" in (sold_leaving or "")
            and "already returned cannot be removed" in (returned_leaving or "")
            and (picture(bill), books()) == before, (sold_leaving, returned_leaving))
    kept = rewrite(bill, vendor, [(item, 1050, "110", phones[:7]), (item, 1050, "", phones[7:])], date="2025-06-28")
    t.check(g, "a new price and date on that bill keep its links, move the voucher's date and reprice the sold pieces",
            voucher(bill)[3:] == ("2025-06-28", D("770.00"), D("770.00"), True)
            and by_hand(picture(bill)) == by_hand(start) and cost(phones[1]) == (D("1050.00"), D("130.00"), D("1180.00"))
            and [row[2] for row in profit(phones[:2])] == [D("1050.00"), D("1050.00")], (kept, voucher(bill)))

    # ── another bill: vendor, date and price together, then a typo ────────
    tabs = t.serials("LLB", 3)
    second = buy(vendor, [(item, 2000, "50", tabs)], {"kind": "vendor"})
    handling = pay(repair, 90)
    attach(handling, [to_bill(second, 90)])
    hand_links = by_hand(picture(second))
    first_vendor_owed = owed(vendor)
    rewrite(second, second_vendor, [(item, 2100, "50", tabs)], date="2025-07-09")
    t.check(g, "a bill moved to another vendor, date and price keeps its attached expense, and its shipping follows the vendor",
            by_hand(picture(second)) == hand_links and voucher(second)[0] == "charge"
            and voucher(second)[3:] == ("2025-07-09", D("150.00"), D("150.00"), True)
            and owed(second_vendor) == D("6450.00") and owed(vendor) == first_vendor_owed - D("6150.00")
            and cost(tabs[0]) == (D("2100.00"), D("80.00"), D("2180.00")),
            (voucher(second), owed(second_vendor), owed(vendor), first_vendor_owed))
    fixed = t.serials("LLF", 1)
    charge = voucher(second)[1]
    rewrite(second, second_vendor, [(item, 2100, "50", tabs[:2] + fixed)], date="2025-07-09")
    t.check(g, "a serial corrected for a typo: the new serial takes its line's rate and a share of the freight",
            cost(fixed[0]) == (D("2100.00"), D("80.00"), D("2180.00"))
            and voucher(second)[1] == charge and voucher(second)[4:] == (D("150.00"), D("150.00"), True)
            and t.in_stock(tabs[2]) is None, (cost(fixed[0]), voucher(second)))
    own = pay(repair, 40)
    attach(own, [to_serial(tabs[0], 40)])
    before = picture(second), books()
    two_left = [(item, 2100, "50", [tabs[1]] + fixed)]
    held_back = refused(*rewrite_sql(second, second_vendor, two_left, date="2025-07-09"))
    t.check(g, "a serial with its own attached expense cannot leave the bill, and the refusal undoes the shipping let go for it",
            "has an expense attached" in (held_back or "") and (picture(second), books()) == before, held_back)
    attach(own, [to_serial(tabs[0], 0)], "the serial is leaving the bill")
    rewrite(second, second_vendor, two_left, date="2025-07-09")
    t.check(g, "once that link is removed the serial leaves: its shipping is released and the freight is shared by two",
            voucher(second)[1] == charge and voucher(second)[4:] == (D("100.00"), D("100.00"), True)
            and cost(tabs[1]) == (D("2100.00"), D("95.00"), D("2195.00")) and owed(second_vendor) == D("4300.00"),
            (voucher(second), cost(tabs[1]), owed(second_vendor)))

    # ── drafts ────────────────────────────────────────────────────────────
    held = t.serials("LLD", 3)
    third = buy(vendor, [(item, 1000, "60", held)], {"kind": "cash"})
    polish = pay(repair, 30)
    attach(polish, [to_serial(held[0], 30)])
    if t.has_function("create_draft"):
        base = picture(third)
        draft = t.exec("SELECT create_draft(%s,%s,%s::jsonb,%s)",
                       [t.party_id(customer), "2025-07-04",
                        json.dumps([{"item_name": item, "qty": 1, "serials": [held[0]]}]), t.user_id])
        reserved = picture(third)
        leaving = refused(*rewrite_sql(third, vendor, [(item, 1000, "60", held[1:])]))
        after_refusal = picture(third)
        t.exec("SELECT convert_draft_tranche(%s,%s::jsonb,%s,%s)",
               [draft, json.dumps([{"item_name": item, "qty": 1, "unit_price": 1500, "serials": [held[0]]}]),
                "2025-07-06", t.user_id])
        converted = serial(held[0])
        t.check(g, "reserving a serial on a draft and converting it to a sale leave its links and the bill's shipping alone",
                reserved == base and picture(third) == base and voucher(third)[0] == "payment"
                and figures(converted["sale"]) == {"sold_price": D("1500"), "margin": D("500"), "margin_after": D("410")},
                (voucher(third), converted))
        t.check(g, "a reserved serial cannot leave its bill, and the refusal leaves the shipping in place",
                "reserved on an open draft" in (leaving or "") and after_refusal == base, leaving)

    # ── month close ───────────────────────────────────────────────────────
    year, month = CLOSED
    if not t.one("SELECT count(*) FROM period_closes WHERE period_year = %s AND period_month = %s", [year, month]):
        march = t.serials("LLM", 3)
        fourth = buy(vendor, [(item, 1000, "100", march)], {"kind": "cash"}, date="2023-03-10")
        ordinary = pay(repair, 200, date="2023-03-12")
        t.call_json("SELECT close_period_from_json(%s::jsonb)",
                    [json.dumps({"year": year, "month": month, "created_by_id": str(t.user_id)})])
        closed.append(CLOSED)
        close_row = t.q("SELECT expenses_amount, journal_id FROM period_closes WHERE period_year = %s "
                        "AND period_month = %s", [year, month])
        late = pay(repair, 25)
        posted = books()[0][:6] + books()[0][8:]
        attach(late, [to_serial(march[0], 25)])
        t.check(g, "after the month is closed an expense still attaches to its stock, and attaching posts nothing",
                books()[0][:6] + books()[0][8:] == posted
                and cost(march[0]) == (D("1000.00"), D("125.00"), D("1125.00")), (posted, books(), cost(march[0])))
        t.exec("SELECT update_payment(%s, %s::jsonb)", [ordinary, json.dumps(
            {"amount": 240, "payment_date": "2023-03-12", "created_by_id": t.user_id})])
        changed = save(fourth, [(item, 1000, "120", march)])
        t.check(g, "in a closed month a bill's shipping changes exactly as an ordinary payment does: that month's expense moves",
                changed["touched"] == ["payment"] and voucher(fourth)[3:] == ("2023-03-10", D("360.00"), D("360.00"), True)
                and spent(shipping, "2023-03-01", "2023-03-31") == D("360.00")
                and spent(repair, "2023-03-01", "2023-03-31") == D("240.00")
                and t.q("SELECT expenses_amount, journal_id FROM period_closes WHERE period_year = %s "
                        "AND period_month = %s", [year, month]) == close_row,
                (changed, voucher(fourth), spent(shipping, "2023-03-01", "2023-03-31"),
                 spent(repair, "2023-03-01", "2023-03-31")))

    # ── switched off: a bill's date and vendor stay with its voucher ──────
    settings(bill_shipping_enabled=False)

    def plain(bill_id, vendor_name, lines, date):
        """A bill saved by a page that knows nothing of shipping."""
        return refused(UPDATE, [bill_id, items_of(lines), vendor_name, date, t.user_id])

    lines = [(item, 2100, None, [tabs[1]] + fixed)]
    before = picture(second), bill_row(second), books()
    dated = plain(second, second_vendor, lines, "2025-07-11")
    after_date = picture(second), bill_row(second), books()
    moved = plain(second, vendor, lines, "2025-07-09")
    reason = "switched off for this company. Switch it on to change this bill's date or vendor."
    t.check(g, "switched off, a new date on a bill that has shipping is refused with the reason, and nothing changes",
            reason in (dated or "") and f"Purchase bill {second} has shipping entered on it" in dated
            and after_date == before, dated)
    t.check(g, "switched off, so is a new vendor where the shipping is charged to the bill's vendor",
            reason in (moved or "") and (picture(second), bill_row(second), books()) == before, moved)
    priced = plain(second, second_vendor, [(item, 2200, None, [tabs[1]] + fixed)], "2025-07-09")
    t.check(g, "switched off, a new price alone still saves and the shipping stays in step",
            priced is None and bill_row(second)[2] == D("4400.00")
            and voucher(second)[3:] == ("2025-07-09", D("100.00"), D("100.00"), True), (priced, voucher(second)))
    cash_bill = [(item, 1000, None, held)]
    other_vendor = plain(third, second_vendor, cash_bill, DATE)
    other_date = plain(third, second_vendor, cash_bill, "2025-07-02")
    t.check(g, "switched off, a bill whose shipping was paid from Cash can move to another vendor, but not to another date",
            other_vendor is None and bill_row(third)[0] == t.party_id(second_vendor)
            and reason in (other_date or "") and bill_row(third)[1] == DATE
            and voucher(third)[3:] == (DATE, D("180.00"), D("180.00"), True), (other_vendor, other_date, voucher(third)))
    settings(bill_shipping_enabled=True)
    rewrite(second, second_vendor, [(item, 2200, "50", [tabs[1]] + fixed)], date="2025-07-11")
    t.check(g, "switched on again, the same change of date goes through and the voucher follows it",
            bill_row(second)[1] == "2025-07-11"
            and voucher(second)[3:] == ("2025-07-11", D("100.00"), D("100.00"), True), voucher(second))

    # ── two saves at the same moment ──────────────────────────────────────
    from test_split_payments import post_together
    pair = t.serials("LLT", 4)
    fifth = buy(vendor, [(item, 1000, "10", pair)], {"kind": "cash"})

    def vouchers_of(bill_id):
        return t.q("SELECT (SELECT count(*) FROM payments WHERE description = %s), "
                   "(SELECT count(*) FROM contra_entries WHERE description = %s), "
                   "(SELECT count(*) FROM landed_cost_charges WHERE purchase_invoice_id = %s)",
                   [f"Shipping on purchase bill #{bill_id}", f"Shipping on purchase bill #{bill_id}", bill_id])[0]

    rates = post_together(t, SAVE, [[fifth, items_of([(item, 1000, "20", pair)]), None, t.user_id],
                                    [fifth, items_of([(item, 1000, "30", pair)]), None, t.user_id]])
    after_rates = voucher(fifth)
    t.check(g, "two rates saved for one bill at the same moment leave one voucher that matches its serials",
            all(isinstance(outcome, dict) for outcome in rates)
            and after_rates[0] == "payment" and after_rates[6] is True
            and after_rates[4] in (D("80.00"), D("120.00")) and vouchers_of(fifth) == (1, 0, 0),
            (rates, after_rates, vouchers_of(fifth)))
    same = items_of([(item, 1000, "30", pair)])
    payers = post_together(t, SAVE, [[fifth, same, json.dumps({"kind": "vendor"}), t.user_id],
                                     [fifth, same, json.dumps({"kind": "party", "party": bank}), t.user_id]])
    after_payers = voucher(fifth)
    t.check(g, "two different payers chosen at the same moment leave exactly one voucher, for 120",
            all(isinstance(outcome, dict) for outcome in payers) and after_payers[0] in ("charge", "contra")
            and after_payers[4:] == (D("120.00"), D("120.00"), True) and sum(vouchers_of(fifth)) == 1
            and vouchers_of(fifth)[0] == 0, (payers, after_payers, vouchers_of(fifth)))

    # ── with invoice allocations ──────────────────────────────────────────
    if t.has_function("apply_invoice_allocation"):
        allocating = t.one("SELECT invoice_allocations_enabled()")
        t.exec(ALLOCATIONS, [True])
        try:
            lot = t.serials("LLI", 2)
            sixth = buy(vendor, [(item, 500, "40", lot)], {"kind": "vendor"})
            refused("SELECT review_invoice_allocation_document('purchase', %s, 'fixture', 'reviewed test history')",
                    [sixth])
            document = ("SELECT total_amount, returned_amount, net_amount, verified FROM invoice_allocation_documents "
                        "WHERE kind = 'purchase' AND id = %s")
            listed = t.q(document, [sixth])
            settle = pay(vendor, 1080)

            def allocate(amount, reason=""):
                return refused(ALLOCATE, ["payment", settle, "purchase", sixth, amount, t.user_id, reason, str(uuid4())])

            whole, bill_only = allocate(1080), allocate(1000)
            held = t.one("SELECT amount FROM invoice_allocations WHERE voucher_kind = 'payment' AND voucher_id = %s "
                         "AND document_id = %s", [settle, sixth])
            t.check(g, "the allocation workspace lists a bill with shipping owed to its vendor at its bill amount only",
                    listed == [(D("1000.00"), D("0"), D("1000.00"), True)] and "document balance" in (whole or "")
                    and bill_only is None and held == D("1000.00"),
                    (listed, whole, bill_only, held))
            released = allocate(0, "the piece is going back")
            t.purchase_return(vendor, lot[:1])
            t.check(g, "unallocating and returning a piece behave as before, and the shipping voucher is not touched",
                    released is None and t.q(document, [sixth]) == [(D("1000.00"), D("500.00"), D("500.00"), True)]
                    and voucher(sixth)[0] == "charge" and voucher(sixth)[4:] == (D("80.00"), D("80.00"), True),
                    (released, t.q(document, [sixth]), voucher(sixth)))
        finally:
            t.exec(ALLOCATIONS, [allocating])

    # ── what must hold when everything above is done ──────────────────────
    status = t.call_json("SELECT landed_cost_status_json()")
    dangling = t.one(
        "SELECT count(*) FROM landed_cost_links l WHERE "
        "(l.payment_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM payments p WHERE p.payment_id = l.payment_id)) "
        "OR (l.contra_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM contra_entries c WHERE c.contra_id = l.contra_id)) "
        "OR (l.charge_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM landed_cost_charges g WHERE g.charge_id = l.charge_id)) "
        "OR (l.purchase_invoice_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM purchaseinvoices b "
        "    WHERE b.purchase_invoice_id = l.purchase_invoice_id)) "
        "OR (l.unit_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM purchaseunits u WHERE u.unit_id = l.unit_id))")
    t.check(g, "no link points at a missing voucher, bill or serial, and no voucher has more attached than it posted",
            dangling == 0 and status["vouchers_over_attached"] == 0 and status["vouchers_no_longer_expenses"] == 0,
            (dangling, status))
    t.check(g, "every bill's shipping voucher equals the shipping on its bill, and the books balance",
            status["bill_shipping_out_of_step"] == 0 and D(str(status["trial_balance_difference"])) == 0
            and status["safeguards_installed"] is True, status)


def requests(t):
    """What a refusal says on the screens that used to report every refusal the same way."""
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    Company.objects.filter(pk=company.pk).update(disabled_features=[], is_suspended=False)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    user = get_user_model().objects.create(username=f"landed_{uuid4().hex[:16]}", is_superuser=True)
    Membership.objects.create(user=user, company=company)
    manager = Client(SERVER_NAME=host)
    manager.force_login(user)

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def delete_load(load_id):
        response = manager.post("/opening-stock/api/delete/", json.dumps({"id": load_id}),
                                content_type="application/json")
        return response.status_code, response.json()

    def load_of(serials, item):
        return t.call_json("SELECT create_opening_stock(%s::jsonb)", [json.dumps({
            "as_of_date": "2025-01-01", "created_by_id": str(t.user_id),
            "items": [{"item_name": item, "unit_price": 700,
                       "serials": [{"serial": serial, "comment": ""} for serial in serials]}]})])["opening_stock_id"]

    try:
        shipping, vendor, customer, item = (t.add_party("Expense"), t.add_party("Vendor"), t.add_party("Customer"),
                                            t.add_item())
        settings(attach_enabled=True, bill_shipping_enabled=True, shipping_party=shipping, paid_from_kind="cash")

        # ── the opening stock delete screen ───────────────────────────────
        linked, used = t.serials("LLO", 2), t.serials("LLU", 2)
        linked_load, used_load = load_of(linked, item), load_of(used, item)
        carriage = t.payment(shipping, 60)["payment_id"]
        key = [carriage, json.dumps([{"target": "bill", "id": linked_load, "amount": 60, "share_method": "equal"}]),
               t.user_id, "", str(uuid4())]
        t.call_json(LINK, ["payment"] + key)
        t.sale(customer, used[:1], unit_price=900, item_name=item)
        with_expense, consumed = delete_load(linked_load), delete_load(used_load)
        t.check(g, "the opening stock screen says an expense is attached, and still says so plainly when stock was used",
                with_expense == (400, {"status": "error", "message":
                                       f"Opening stock {linked_load} has expenses attached. Remove those links before deleting it."})
                and consumed[0] == 400 and "already been sold or used" in consumed[1].get("message", "")
                and t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = ANY(%s)",
                          [[linked_load, used_load]]) == 2, (with_expense, consumed))
        t.call_json(LINK, ["payment", carriage, json.dumps([{"target": "bill", "id": linked_load, "amount": 0}]),
                           t.user_id, "the load is being deleted", str(uuid4())])
        removed = delete_load(linked_load)
        t.check(g, "once the link is removed the opening stock load deletes as before",
                removed[0] == 200 and removed[1].get("status") == "success"
                and t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = %s", [linked_load]) == 0,
                removed)

        # ── the purchase screen with shipping switched off ────────────────
        phones = t.serials("LLH", 3)
        page = "/purchase/purchasing/"

        def body(date, action="submit", bill=None, rate=None):
            payload = {"party_name": vendor, "purchase_date": date, "action": action, "description": "",
                       "purchase_type": "credit", "items": json.loads(items_of([(item, 1000, rate, phones)]))}
            if rate is not None:
                payload["shipping"] = {"paid_from": {"kind": "vendor"}}
            if bill:
                payload["purchase_id"] = bill
            return payload

        def send(payload):
            return manager.post(page, json.dumps(payload), content_type="application/json").json()

        made = send(body(DATE, rate="100"))
        bill = t.one("SELECT i.purchase_invoice_id FROM purchaseunits u JOIN purchaseitems i USING (purchase_item_id) "
                     "WHERE u.serial_number = %s", [phones[0]])
        settings(bill_shipping_enabled=False)
        state = ("SELECT b.invoice_date::text, s.posted_on::text, s.posted, s.in_step FROM purchaseinvoices b, "
                 "landed_cost_bill_shipping_state(b.purchase_invoice_id) s WHERE b.purchase_invoice_id = %s")
        before = t.q(state, [bill])
        late = send(body("2025-07-08", bill=bill))
        t.check(g, "switched off, the purchase screen refuses a new date on a bill that has shipping and says why",
                made.get("success") is True and late.get("success") is False
                and "shipping on purchase bills is switched off for this company" in late.get("message", "")
                and "Switch it on to change this bill's date or vendor." in late.get("message", "")
                and t.q(state, [bill]) == before == [(DATE, DATE, D("300.00"), True)], (made, late, before))
        settings(bill_shipping_enabled=True)
        moved = send(body("2025-07-08", bill=bill, rate="100"))
        t.check(g, "switched on, the same change saves and the shipping voucher takes the new date",
                moved.get("success") is True
                and t.q(state, [bill]) == [("2025-07-08", "2025-07-08", D("300.00"), True)], (moved, t.q(state, [bill])))
    finally:
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        user.delete()


if __name__ == "__main__":
    if not (ROOT / "landed_cost/purchase.py").is_file():
        print("SKIP: the historical runtime predates shipping on purchase bills.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
