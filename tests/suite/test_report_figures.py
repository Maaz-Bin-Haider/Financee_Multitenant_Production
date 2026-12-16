#!/usr/bin/env python3
"""Company Position by date, each piece counted once, and the opening cash in the Cash Ledger.

The position of a day counts what was entered up to that day: later cash, owner's money and stock do
not change it. A piece is in stock when it left no more often than it came back, also when that
happened twice on one day. The Cash Ledger ends on the cash the books have, also after the opening
cash is saved again and in a company whose entry still has an empty side from the old way of saving.
"""

from datetime import date, timedelta
import json
from pathlib import Path
import sys

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "report figures"


def run(t):
    g = GROUP

    def position(day):
        return t.call_json("SELECT monthly_company_position(%s)", [day])

    def line(report, name, part="assets"):
        return next((float(row["amount"]) for row in report[part] if row["name"] == name), 0.0)

    def books(day, kinds, skip=("Accounts Receivable", "Accounts Payable", "Inventory")):
        """What each account without a party holds on a day, added up here from the entries."""
        sign = 1 if kinds == "Asset" else -1
        return {name: float(amount) for name, amount in t.q(
            "SELECT c.account_name, round(sum(l.debit) - sum(COALESCE(l.credit, 0)), 2) * %s FROM journallines l "
            "JOIN journalentries e USING (journal_id) JOIN chartofaccounts c USING (account_id) "
            "WHERE c.account_type = %s AND l.party_id IS NULL AND e.entry_date <= %s AND c.account_name <> ALL(%s) "
            "AND c.account_id NOT IN (SELECT ap_account_id FROM parties WHERE party_type = 'Expense' AND ap_account_id IS NOT NULL) "
            "GROUP BY 1 HAVING round(sum(l.debit) - sum(COALESCE(l.credit, 0)), 2) <> 0", [sign, kinds, day, list(skip)])}

    # ── The position of a day ────────────────────────────────────────────────
    vendor, customer, expense = t.add_party("Vendor"), t.add_party("Customer"), t.add_party("Expense")
    old = t.serials("RF", 4)
    _, item = t.purchase(vendor, old, unit_price=100, date="2025-04-01")
    t.sale(customer, old[:1], unit_price=150, item_name=item, date="2025-04-02")
    days = ["2025-04-01", "2025-04-30", "2025-05-31"]
    before, own = [position(day) for day in days], position("2025-06-03")

    t.receipt(customer, 777, date="2025-06-01")
    t.payment(expense, 55, date="2025-06-01")
    t.exec("SELECT add_owner_equity_txn(%s::jsonb)", [json.dumps({
        "direction": "injection", "amount": 4000, "txn_date": "2025-06-02", "equity_account": "", "description": "",
        "created_by_id": t.user_id})])
    later = t.serials("RF", 2)
    t.purchase(vendor, later, unit_price=100, item_name=item, date="2025-06-02")
    t.sale(customer, old[1:2], unit_price=150, item_name=item, date="2025-06-03")
    t.check(g, "what is entered for a later day does not change the position of an earlier one",
            [position(day) for day in days] == before)
    moved = position("2025-06-03")
    t.check(g, "and it is in the position of its own day",
            abs(line(moved, "Cash") - line(own, "Cash") - (777 - 55 + 4000)) < 0.005
            and abs(line(moved, "Inventory") - line(own, "Inventory") - 100) < 0.005, (own, moved))
    for day in (*days, "2025-06-01", date.today().isoformat()):
        shown = position(day)
        for kind, part in (("Asset", "assets"), ("Liability", "liabilities"), ("Equity", "equity_accounts")):
            lines = {row["name"]: float(row["amount"]) for row in shown[part]
                     if row["name"] not in ("Accounts Receivable", "Accounts Payable", "Inventory")}
            t.check(g, f"{day}: every {kind.lower()} is what its entries up to that day add up to",
                    lines == books(day, kind), (lines, books(day, kind)))
        t.check(g, f"{day}: the totals are the sums of the lines",
                abs(shown["total_assets"] - sum(row["amount"] for row in shown["assets"])) < 0.005
                and abs(shown["net_position"] - shown["total_assets"] + shown["total_liabilities"]) < 0.005, shown)

    # ── Each piece once ──────────────────────────────────────────────────────
    august = ("2025-08-01", "2025-08-04", "2025-08-05", "2025-08-10", "2025-08-20", "2025-08-25")

    def held(day):
        return line(position(day), "Inventory")

    others = {day: held(day) for day in august}

    def in_position(*days):
        """On each day, whether the position has the piece of 3,000 on top of the other stock."""
        return [{3000: True, 0: False}.get(round(held(day) - others[day], 2), held(day) - others[day]) for day in days]

    def returned(kind, day):
        t.sale_return(customer, piece) if kind == "sale" else t.purchase_return(vendor, piece)
        number = t.one("SELECT max(sales_return_id) FROM salesreturns" if kind == "sale" else
                       "SELECT max(purchase_return_id) FROM purchasereturns")
        t.exec("SELECT set_return_date(%s, %s, %s)", [kind, number, day])

    piece = t.serials("RF", 1)
    t.purchase(vendor, piece, unit_price=3000, item_name=item, date="2025-08-01")
    t.check(g, "a piece is in stock from the day it was bought", in_position(*august) == [True] * 6, in_position(*august))
    t.sale(customer, piece, unit_price=3500, item_name=item, date="2025-08-05")
    returned("sale", "2025-08-05")
    t.check(g, "a piece that came back on the day it was sold is in stock", in_position(*august) == [True] * 6, in_position(*august))
    t.sale(customer, piece, unit_price=3400, item_name=item, date="2025-08-05")
    t.check(g, "a piece that came back and was sold again on the same day is not",
            in_position(*august) == [True, True, False, False, False, False], in_position(*august))
    returned("sale", "2025-08-20")
    t.check(g, "a piece that came back on a later day is in stock from that day",
            in_position(*august) == [True, True, False, False, True, True], in_position(*august))
    t.sale(customer, piece, unit_price=3300, item_name=item, date="2025-08-10")
    t.check(g, "nor is one whose next sale is dated before the return it followed",
            in_position(*august) == [True, True, False, False, False, False], in_position(*august))
    returned("sale", "2025-08-25")
    returned("purchase", "2025-08-25")
    t.check(g, "a piece that came back and went to the vendor on the same day is gone",
            in_position(*august) == [True, True, False, False, False, False] and t.in_stock(piece[0]) is False, in_position(*august))
    t.check(g, "today's stock is the cost of the pieces in stock", abs(held(date.today()) - float(t.one(
        "SELECT COALESCE(sum(pi.unit_price), 0) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
        "JOIN purchaseinvoices p USING (purchase_invoice_id) WHERE u.in_stock AND p.invoice_date <= current_date"))) < 0.005)

    # ── The opening cash ─────────────────────────────────────────────────────
    was = t.call_json("SELECT get_opening_cash_json()")
    original = float((was or {}).get("amount") or 0)
    cash = "SELECT round(sum(COALESCE(l.debit, 0) - COALESCE(l.credit, 0)), 2) FROM journallines l " \
           "JOIN chartofaccounts c USING (account_id) JOIN journalentries e USING (journal_id) " \
           "WHERE c.account_name = 'Cash' AND e.entry_date <= current_date"

    def save(amount):
        t.exec("SELECT set_opening_cash_from_json(%s::jsonb)", [json.dumps({"amount": amount, "created_by_id": str(t.user_id)})])

    def ledger(start=None):
        rows = t.q("SELECT balance, debit, credit, description FROM get_cash_ledger_with_party(%s, NULL)", [start])
        return rows, float(rows[-1][0])

    def ends_right(name):
        books_have = float(t.one(cash))
        for start in (None, "2025-06-02", date.today(), date.today() + timedelta(days=1)):
            if start and start == date.today() + timedelta(days=1):
                rows = t.q("SELECT balance FROM get_cash_ledger_with_party(%s, %s)", [start, start])
                end = float(rows[-1][0]) if rows else 0.0
            else:
                rows, end = ledger(start)
            t.check(g, f"{name}: the Cash Ledger from {start or 'the start'} ends on the cash in the books",
                    abs(end - books_have) < 0.005, (end, books_have))
        rows, _ = ledger()
        t.check(g, f"{name}: no line of it has an empty amount", all(None not in row[:3] for row in rows),
                [row for row in rows if None in row[:3]])

    save(60000)
    ends_right("opening cash saved once")
    save(70000)
    sides = t.q("SELECT l.debit, l.credit FROM opening_cash o JOIN journallines l USING (journal_id) ORDER BY l.debit DESC")
    t.check(g, "saving the opening cash again leaves no side of its entry empty",
            [tuple(float(side) if side is not None else None for side in row) for row in sides] == [(70000, 0), (0, 70000)], sides)
    ends_right("opening cash saved twice")
    # An entry the old way of saving left with an empty side, as a company may still have it.
    t.exec("UPDATE journallines l SET credit = NULLIF(l.credit, 0), debit = NULLIF(l.debit, 0) FROM opening_cash o "
           "WHERE o.journal_id = l.journal_id")
    ends_right("opening cash saved twice by the old rules")
    save(original)
    t.assert_tb(g, "report figures")


if __name__ == "__main__":
    if not (ROOT / "financee/save_once.py").is_file():
        print("Leaving out the report figures: this build counts them the old way.")
        sys.exit(0)
    sys.exit(standalone(run, GROUP))
