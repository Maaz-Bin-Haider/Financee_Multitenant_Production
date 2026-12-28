#!/usr/bin/env python3
"""What the reports and the dashboard count: returns, refunds, opening balances and closed months.

Opening stock sent back to a vendor is no purchase return of the period. Money an expense party gives
back, by receipt or contra entry, makes its expense smaller, also after the party is edited. After a
month close the Trial Balance rows still add up to the journal. The dashboard shows what a party owes
after what we owe it, and leaves out pieces that came back. The ledgers start with the balance brought
forward, and Item History lists the returns in the order things happened.
"""

from datetime import date, timedelta
from decimal import Decimal as D
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import standalone  # noqa: E402

GROUP = "report rows"
TODAY = date.today()


def money(value):
    return D(str(value or 0)).quantize(D("0.01"))


def run(t):
    g = GROUP
    if not t.has_function("ledger_opening_balance"):
        print(f"  [{g}] left out: this build counts these reports the old way.")
        return

    def statement(start, end):
        return t.call_json("SELECT monthly_income_statement(%s, %s)", [start, end])

    def returned(kind, party, pieces, day):
        (t.sale_return if kind == "sale" else t.purchase_return)(party, pieces)
        number = t.one("SELECT max(sales_return_id) FROM salesreturns" if kind == "sale" else
                       "SELECT max(purchase_return_id) FROM purchasereturns")
        t.exec("SELECT set_return_date(%s, %s, %s)", [kind, number, day])
        return number

    def listed(sql, name, key="party_name"):
        return next((row for row in t.call_json(sql) if row[key] == name), None)

    vendor, customer, both = t.add_party("Vendor"), t.add_party("Customer"), t.add_party("Both")

    # ── Opening stock sent back is not a purchase return of the period ───────
    item = t.add_item(sale_price=321, category=f"CAT {t.tag}", brand="BR")
    opening, bought = t.serials("RR", 3), t.serials("RR", 3)
    t.call_json("SELECT create_opening_stock(%s::jsonb)", [json.dumps({
        "as_of_date": "2025-03-01", "vendor_name": vendor, "created_by_id": str(t.user_id),
        "items": [{"item_name": item, "qty": 3, "unit_price": 500, "serials": [{"serial": s, "comment": ""} for s in opening]}]})])
    t.purchase(vendor, bought, unit_price=100, item_name=item, date="2025-03-02")
    march = ("2025-03-01", "2025-03-31")
    start = statement(*march)
    returned("purchase", vendor, opening[:1], "2025-03-05")
    t.check(g, "opening stock sent back to the vendor changes no figure of the Income Statement",
            statement(*march) == start, (start, statement(*march)))

    # ── The Income Statement by cost of goods sold, for every company ────────
    # What is bought and not sold costs the period nothing; opening stock that is sold does.
    if t.has_function("auto_serial_income_statement"):
        april, goods = ("2025-04-01", "2025-04-30"), t.serials("RC", 3)

        def by_cost():
            found = t.call_json("SELECT auto_serial_income_statement(%s, %s)", april)
            return [money(found[key]) for key in ("total_sales", "total_cogs", "gross_profit", "profit_loss")]
        before = by_cost()
        t.call_json("SELECT create_opening_stock(%s::jsonb)", [json.dumps({
            "as_of_date": "2025-04-01", "vendor_name": vendor, "created_by_id": str(t.user_id),
            "items": [{"item_name": item, "qty": 3, "unit_price": 500,
                       "serials": [{"serial": s, "comment": ""} for s in goods]}]})])
        t.purchase(vendor, t.serials("RC", 2), unit_price=100, item_name=item, date="2025-04-02")
        t.check(g, "goods bought and not sold leave the Income Statement as it was", by_cost() == before,
                (before, by_cost()))
        t.sale(customer, goods[:2], unit_price=650, item_name=item, date="2025-04-03")
        returned("sale", customer, goods[:1], "2025-04-04")
        change = [now - then for now, then in zip(by_cost(), before)]
        t.check(g, "opening stock that is sold is counted at its cost, and a returned piece is taken off",
                change == [D(650), D(500), D(150), D(150)], change)
    returned("purchase", vendor, [opening[1], bought[0]], "2025-03-06")
    end = statement(*march)
    t.check(g, "one return with a piece of opening stock and a bought one counts the bought one",
            money(end["purchase_returns"]) - money(start["purchase_returns"]) == 100
            and money(end["profit_loss"]) - money(start["profit_loss"]) == 100, (start, end))

    # ── A refund makes the expense smaller ───────────────────────────────────
    rent = t.add_party("Expense")
    april = ("2025-04-01", "2025-04-30")

    def expense():
        row = next((e for e in statement(*april)["expenses"] if e["category"] == rent), None)
        return money(row["amount"]) if row else D(0)

    def category(start, end):
        row = listed(f"SELECT fn_dash_top_expense_categories(100000, '{start}', '{end}')", rent, "category")
        return (money(row["total"]), row["count"]) if row else None

    t.payment(rent, 900, date="2025-04-02")
    t.receipt(rent, 250, date="2025-04-03")
    t.check(g, "a receipt from an expense party makes the expense smaller", expense() == 650, expense())
    t.check(g, "and the dashboard's expense, which still counts one expense", category(*april) == (D(650), 1), category(*april))
    t.exec("SELECT update_party_from_json(%s, %s::jsonb)", [t.party_id(rent), json.dumps({
        "party_name": rent, "party_type": "Expense", "contact_info": "0300", "address": "", "opening_balance": 0,
        "balance_type": "Debit", "created_by_id": str(t.user_id)})])
    t.receipt(rent, 50, date="2025-04-04")
    t.check(g, "also after the party is edited", expense() == 600, expense())
    t.contra(rent, both, 100, date="2025-04-05")
    t.check(g, "a contra entry from an expense party makes the expense smaller too", expense() == 500, expense())
    t.check(g, "no line of these entries is left on Accounts Receivable", not t.one(
        "SELECT count(*) FROM journallines l JOIN chartofaccounts c USING (account_id) "
        "WHERE l.party_id = %s AND c.account_name = 'Accounts Receivable'", [t.party_id(rent)]))
    t.receipt(rent, 500, date="2025-04-06")
    t.check(g, "an expense given back in full leaves the list of top expenses", expense() == 0 and category(*april) is None)
    kpi = t.call_json("SELECT fn_dash_expense_kpi()")
    t.payment(rent, 70, date=TODAY.isoformat())
    t.receipt(rent, 30, date=TODAY.isoformat())
    later = t.call_json("SELECT fn_dash_expense_kpi()")
    t.check(g, "the expense figures of today, the month and the year go up by what was kept",
            {k: money(later[k]) - money(kpi[k]) for k in kpi} == {"today": D(40), "this_month": D(40), "this_year": D(40)}, (kpi, later))

    # ── After a month close the rows of the Trial Balance add up ─────────────
    def gap():
        """The journal's two sides less the rows; the two control rows repeat the parties."""
        rows = t.q("SELECT round(COALESCE(sum(total_debit), 0), 2), round(COALESCE(sum(total_credit), 0), 2) FROM vw_trial_balance "
                   "WHERE code IS NULL OR name NOT IN ('Accounts Receivable', 'Accounts Payable')")[0]
        books = t.q("SELECT round(sum(debit), 2), round(sum(credit), 2) FROM journallines")[0]
        return tuple(book - row for book, row in zip(books, rows))

    def balance(name):
        return money(t.one("SELECT balance FROM vw_trial_balance WHERE code IS NULL AND name = %s", [name]))

    def ledger(name, start, end, function="detailed_ledger"):
        return t.q(f"SELECT * FROM {function}(%s, %s, %s)", [name, start, end])

    if t.one("SELECT count(*) FROM period_closes WHERE period_year = 2025 AND period_month = 5"):
        t.exec("SELECT reverse_period_close(2025, 5)")
    t.payment(rent, 333, date="2025-05-10")
    t.receipt(rent, 33, date="2025-05-11")
    opened, before, owned = gap(), statement("2025-05-01", "2025-05-31"), balance(rent)
    t.exec("SELECT close_period_from_json(%s::jsonb)", [json.dumps({"year": 2025, "month": 5, "created_by_id": str(t.user_id)})])
    t.check(g, "closing a month leaves the rows of the Trial Balance adding up as before", gap() == opened, (opened, gap()))
    if not t.one("SELECT count(*) FROM journallines l JOIN journalentries e USING (journal_id) JOIN chartofaccounts c USING (account_id) "
                 "WHERE e.description LIKE 'Month-End Close%%' AND l.party_id IS NULL AND c.account_type = 'Expense' "
                 "AND c.account_name NOT ILIKE '%%cost of goods%%'"):
        t.check(g, "the rows add up to the journal", gap() == (0, 0), gap())
    t.check(g, "the closed month's expense leaves the expense party's row", owned - balance(rent) == 300, (owned, balance(rent)))
    t.check(g, "and its ledger ends on the same figure", money(ledger(rent, "2000-01-01", TODAY)[-1][7]) == balance(rent))
    t.check(g, "no side of the closing entry is empty", not t.one(
        "SELECT count(*) FROM journallines l JOIN period_closes p USING (journal_id) "
        "WHERE p.period_year = 2025 AND p.period_month = 5 AND (l.debit IS NULL OR l.credit IS NULL)"))
    t.check(g, "the Income Statement of the closed month is unchanged", statement("2025-05-01", "2025-05-31") == before)
    in_may = category("2025-05-01", "2025-05-31")
    t.check(g, "and so is the dashboard's expense of that month", in_may == (D(300), 1), in_may)
    t.exec("SELECT reverse_period_close(2025, 5)")
    t.check(g, "opening the month again brings the row back", balance(rent) == owned and gap() == opened)
    t.assert_tb(g, "the month close")

    # ── What a party owes after what we owe it ───────────────────────────────
    def owes(name):
        return money(t.one("SELECT ar_balance FROM vw_dash_party_ar_balance WHERE party_name = %s", [name]))

    def aging():
        shown = t.call_json("SELECT fn_dash_receivables_aging()")
        return {p["party_name"]: money(p["balance"]) for group in ("overdue", "medium_risk", "fresh") for p in shown[group]}

    two = t.add_party("Both")
    mine, theirs = t.serials("RR", 1), t.serials("RR", 1)
    t.purchase(two, theirs, unit_price=1000, item_name=item, date="2025-06-01")
    t.purchase(vendor, mine, unit_price=200, item_name=item, date="2025-06-01")
    t.sale(two, mine, unit_price=400, item_name=item, date="2025-06-02")
    t.check(g, "a party we owe more than it owes us is no debtor", owes(two) == 0 and two not in aging(), (owes(two), aging().get(two)))
    t.payment(two, 900, date="2025-06-03")
    t.check(g, "once we paid, it owes the difference", owes(two) == 300 and aging().get(two) == 300, (owes(two), aging().get(two)))
    bank = t.add_party("Both")
    t.payment(bank, 5000, date="2025-06-03")
    t.exec("INSERT INTO party_reporting_classifications (party_id, secondary_account_type) VALUES (%s, 'bank')", [t.party_id(bank)])
    t.check(g, "money in a bank account is not a debt", balance(bank) == 5000 and owes(bank) == 0 and bank not in aging())
    banks = {name for name, in t.q("SELECT party_name FROM parties JOIN party_reporting_classifications USING (party_id) "
                                   "WHERE secondary_account_type = 'bank'")}
    sold_to = {name for name, in t.q("SELECT party_name FROM parties WHERE party_type IN ('Customer', 'Both')")}
    report = {row["name"]: money(row["balance"]) for row in t.call_json("SELECT get_accounts_receivable_json_excluding()")}
    shown = aging()
    t.check(g, "the dashboard's debtors are those of the Accounts Receivable report",
            {name: amount for name, amount in report.items() if name in sold_to - banks}
            == {name: amount for name, amount in shown.items() if name in sold_to}, (len(report), len(shown)))

    # ── Pieces that came back are not sold ───────────────────────────────────
    day = TODAY.isoformat()
    buyer, seller = t.add_party("Customer"), t.add_party("Vendor")
    pieces = t.serials("RR", 4)
    _, moved = t.purchase(seller, pieces, unit_price=100, date=day)

    def today():
        figures = t.call_json("SELECT fn_dash_sales_today_kpi()")
        week = next(d for d in t.call_json("SELECT fn_dash_sales_last7days()") if d["date"] == day)
        chosen = next((d for d in t.call_json("SELECT fn_dash_sales_range(%s, %s)", [day, day]) or []), {"revenue": 0, "profit": 0})
        return [(money(a), money(b)) for a, b in ((figures["sales_today"], figures["profit_today"]), (week["revenue"], week["profit"]),
                                                  (chosen["revenue"], chosen["profit"]))]

    start = today()
    t.check(g, "the figures of today and both charts agree", len(set(start)) == 1, start)
    t.sale(buyer, pieces[:3], unit_price=150, item_name=moved, date=day)
    t.check(g, "a sale is in all three", today() == [(a + 450, b + 150) for a, b in start], (start, today()))
    t.sale_return(buyer, pieces[:1])
    t.check(g, "a piece that came back leaves the sales and the profit of all three",
            today() == [(a + 300, b + 100) for a, b in start], (start, today()))
    best = listed("SELECT fn_dash_top_customers(100000)", buyer)
    fast = listed("SELECT fn_dash_fast_moving_items(30, 100000)", moved, "item_name")
    t.check(g, "and the top customers", best and money(best["total_purchases"]) == 300, best)
    t.check(g, "and the fast-moving items", fast and (fast["units_sold"], money(fast["revenue"])) == (2, D(300)), fast)
    t.purchase_return(seller, [pieces[3]])
    source = listed("SELECT fn_dash_top_vendors(100000)", seller)
    t.check(g, "a piece sent back leaves the top vendors", source and money(source["total_purchased"]) == 300, source)
    t.sale_return(buyer, pieces[1:3])
    t.check(g, "a sale returned in full leaves every list", today() == start
            and not listed("SELECT fn_dash_top_customers(100000)", buyer)
            and not listed("SELECT fn_dash_fast_moving_items(30, 100000)", moved, "item_name"))
    both_ways = t.call_json("SELECT sale_wise_profit_json(%s, %s)", [day, day])["totals"]
    t.check(g, "the profit of today is the one of the Sale Wise Profit report", today()[0] == (
        money(both_ways["revenue"]), money(both_ways["profit"])), (today()[0], both_ways))

    # ── The cash warning reads the Cash account ──────────────────────────────
    def cash_warning():
        return [a["message"] for a in t.call_json("SELECT fn_dash_smart_alerts()") if a["title"] == "Negative Cash Balance"]

    cash = money(t.one("SELECT balance FROM vw_trial_balance WHERE code IS NOT NULL AND name = 'Cash'"))
    petty = t.add_party("Both", opening_balance=987654, balance_type="Credit", name=f"0 CASH CARRY {t.tag}")
    t.check(g, "a party with cash in its name does not set off the warning", bool(cash_warning()) == (cash < 0)
            and not any("987654" in text for text in cash_warning()), (cash, cash_warning()))
    if cash >= 0:
        t.payment(petty, float(cash) + 10, date=day)
        t.check(g, "cash below zero does", cash_warning() and "-10.00" in cash_warning()[0], cash_warning())
        t.receipt(petty, float(cash) + 10, date=day)

    # ── View Items ───────────────────────────────────────────────────────────
    row = listed("SELECT get_items_json()", item, "item_name")
    units = t.one("SELECT count(*) FROM purchaseunits JOIN purchaseitems USING (purchase_item_id) WHERE in_stock AND item_id = %s", [t.item_id(item)])
    t.check(g, "View Items has the units in stock, the price and the category", row and units > 0 and (
        row["units_in_stock"], money(row["sale_price"]), row["category"], row["brand"]) == (units, D(321), f"CAT {t.tag}", "BR"), (units, row))
    t.check(g, "an item never bought has no units", listed("SELECT get_items_json()", t.add_item(), "item_name")["units_in_stock"] == 0)
    stock = t.call_json("SELECT fn_dash_stock_kpi()")["total_units"]
    t.check(g, "the units of all items are the stock of the dashboard",
            sum(i["units_in_stock"] for i in t.call_json("SELECT get_items_json()")) == stock, stock)

    # ── The balance brought forward ──────────────────────────────────────────
    steady = t.add_party("Customer", opening_balance=0)
    t.receipt(steady, 40, date="2025-01-10")
    goods = t.serials("RR", 1)
    t.purchase(vendor, goods, unit_price=50, item_name=item, date="2025-01-05")
    t.sale(steady, goods, unit_price=240, item_name=item, date="2025-01-12")
    t.receipt(steady, 60, date="2025-03-15")
    for function in ("detailed_ledger", "detailed_ledger2", "landed_cost_detailed_ledger", "landed_cost_detailed_ledger2"):
        def rows(start, end):
            """Date, journal, text, debit, credit and balance of each line."""
            return [(str(r[0]), r[1], r[2], money(r[5]), money(r[6]), money(r[7])) for r in ledger(steady, start, end, function)]

        whole = rows("2000-01-01", "2025-12-31")
        t.check(g, f"{function}: from the first day there is nothing to bring forward",
                len(whole) == 3 and None not in [r[1] for r in whole] and whole[-1][5] == 140, whole)
        part = rows("2025-03-01", "2025-03-31")
        t.check(g, f"{function}: a later start begins with the balance before it",
                part[:1] == [("2025-03-01", None, "Opening Balance", D(200), D(0), D(200))] and part[1:] == whole[2:], part)
        quiet = rows("2025-02-01", "2025-02-28")
        t.check(g, f"{function}: a quiet period shows it too",
                quiet == [("2025-02-01", None, "Opening Balance", D(200), D(0), D(200))], quiet)
        t.check(g, f"{function}: its amounts are written with two decimals, as the others",
                [str(value) for value in ledger(steady, "2025-02-01", "2025-02-28", function)[0][5:8]] == ["200.00", "0.00", "200.00"])
        t.check(g, f"{function}: nothing is brought forward before the first entry", rows("2024-01-01", "2024-12-31") == [])
        t.check(g, f"{function}: a credit balance is brought forward on the credit side",
                rows("2025-01-11", "2025-01-11") == [("2025-01-11", None, "Opening Balance", D(0), D(40), D(-40))])
    for name in ("Cash Sale", "Cash Purchase"):
        if t.party_id(name):
            whole = ledger(name, "2000-01-01", "2100-12-31")
            middle = whole[len(whole) // 2][0] if whole else TODAY
            part = ledger(name, middle, "2100-12-31")
            t.check(g, f"the {name} ledger ends on one balance wherever it starts",
                    money(whole[-1][7] if whole else 0) == money(part[-1][7] if part else 0))

    # ── Item History ─────────────────────────────────────────────────────────
    def history(*period):
        return [tuple(r) for r in t.q("SELECT serial_number, transaction_type, transaction_date::text, counterparty, price::int "
                                      "FROM item_transaction_history(%s, %s, %s)", [thing, *(period or (None, None))])]

    thing = t.add_item()
    one, other = t.serials("RR", 2)
    t.purchase(vendor, [one, other], unit_price=100, item_name=thing, date="2025-08-05")
    t.sale(customer, [one], unit_price=150, item_name=thing, date="2025-08-05")
    returned("sale", customer, [one], "2025-08-05")
    t.sale(customer, [one], unit_price=160, item_name=thing, date="2025-08-05")
    returned("sale", customer, [one], "2025-08-07")
    returned("purchase", vendor, [one], "2025-08-07")
    expected = [(one, "PURCHASE", "2025-08-05", vendor, 100), (other, "PURCHASE", "2025-08-05", vendor, 100),
                (one, "SALE", "2025-08-05", customer, 150), (one, "SALE RETURN", "2025-08-05", customer, 150),
                (one, "SALE", "2025-08-05", customer, 160), (one, "SALE RETURN", "2025-08-07", customer, 160),
                (one, "PURCHASE RETURN", "2025-08-07", vendor, 100)]
    t.check(g, "Item History lists a day's purchase, sale, return and second sale in that order, then the returns",
            history() == expected, history())
    t.check(g, "a period shows its own rows", history("2025-08-06", "2025-08-31") == expected[5:]
            and history("2025-08-05", "2025-08-05") == expected[:5], history("2025-08-06", "2025-08-31"))
    counts = dict(t.q("SELECT transaction_type, count(*) FROM item_transaction_history('') GROUP BY 1"))
    for kind, table in (("PURCHASE", "purchaseunits"), ("SALE", "soldunits"), ("SALE RETURN", "salesreturnitems"),
                        ("PURCHASE RETURN", "purchasereturnitems")):
        t.check(g, f"every {kind.lower()} of every item is listed once", counts.get(kind, 0) == t.one(f"SELECT count(*) FROM {table}"), counts)

    t.assert_tb(g, "report rows")
    t.no_empty_journals(g, "report rows")


if __name__ == "__main__":
    sys.exit(standalone(run, GROUP))
