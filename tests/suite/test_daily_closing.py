#!/usr/bin/env python3
"""Daily closing: every line of a day's cash, sales, profit and balances against the entries behind
it and against the reports it must agree with; a closing that posts nothing; and a late entry, which
is always found, whatever way it was made, while an entry only saved again is not."""
from decimal import Decimal as D
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import Tester, standalone  # noqa: E402

GROUP = "daily_closing"
BEFORE, DAY, OTHER = "2025-03-09", "2025-03-10", "2025-03-11"
CLOSE = "SELECT daily_closing_close(%s::jsonb, %s)::text"
BOOKS = ("SELECT (SELECT count(*) FROM journalentries), (SELECT count(*) FROM journallines), "
         "(SELECT sum(debit) FROM journallines), (SELECT count(*) FROM stockmovements), "
         "(SELECT count(*) FROM purchaseunits WHERE in_stock)")


def said(t, sql, params):
    return json.loads(t.exec(sql, params), parse_float=D, parse_int=D)


def report(t, day=DAY, without=()):
    return said(t, "SELECT daily_closing_json(%s, %s)::text", [day, list(without)])


def days(t, first=DAY, last=DAY):
    return {one["date"]: one for one in said(t, "SELECT daily_closing_days_json(%s, %s)::text", [first, last])}


def lines(one, way):
    return {row["kind"]: row["amount"] for row in one["cash"][way]}


def close(t, counted, expected=None, day=DAY, **more):
    expected = report(t, day)["cash"]["expected"] if expected is None else expected
    return said(t, CLOSE, [json.dumps({"date": day, "counted": str(counted), "expected": str(expected),
                                       "created_by_id": str(t.user_id), **more}), []])


def equity(t, direction, amount):
    return t.call_json("SELECT add_owner_equity_txn(%s::jsonb)", [json.dumps({
        "direction": direction, "amount": amount, "txn_date": DAY, "created_by_id": str(t.user_id)})])


def agrees_with_the_reports(t):
    """Every day there is, against the Cash Ledger, and all of them together against the Income Statement."""
    wrong = t.q("""
        SELECT d.day, c.j, l.* FROM (SELECT DISTINCT entry_date AS day FROM journalentries) d
        CROSS JOIN LATERAL (SELECT daily_closing_cash(d.day) AS j) c
        CROSS JOIN LATERAL (
            SELECT COALESCE(sum(debit - credit), 0) AS balance,
                   COALESCE(sum(debit) FILTER (WHERE journal_id IS NOT NULL), 0) AS came,
                   COALESCE(sum(credit) FILTER (WHERE journal_id IS NOT NULL), 0) AS went
            FROM get_cash_ledger_with_party(d.day, d.day)) l
        WHERE (c.j ->> 'expected')::numeric <> l.balance OR (c.j ->> 'total_in')::numeric <> l.came
           OR (c.j ->> 'total_out')::numeric <> l.went
           OR l.came <> (SELECT COALESCE(sum((x ->> 'amount')::numeric), 0) FROM jsonb_array_elements(c.j -> 'in') x)
           OR l.went <> (SELECT COALESCE(sum((x ->> 'amount')::numeric), 0) FROM jsonb_array_elements(c.j -> 'out') x)""")
    t.check(GROUP, "the cash of every day is the Cash Ledger's, and its lines add up to it", not wrong, wrong and wrong[0])
    each, whole = t.q("""
        WITH d AS (SELECT DISTINCT entry_date AS day FROM journalentries),
             f AS (SELECT daily_closing_figures(day, '{}') AS j FROM d)
        SELECT ARRAY[sum((j #>> '{sales,net}')::numeric), sum((j #>> '{profit,cost}')::numeric),
                     sum((j #>> '{profit,expenses}')::numeric), sum((j #>> '{profit,profit}')::numeric)] FROM f
        UNION ALL
        SELECT ARRAY[(i ->> 'total_sales')::numeric, (i ->> 'total_cogs')::numeric,
                     (i ->> 'total_expenses')::numeric, (i ->> 'profit_loss')::numeric]
        FROM (SELECT auto_serial_income_statement(min(day), max(day)) AS i FROM d) s""")
    t.check(GROUP, "the days together are the Income Statement of the whole time", each == whole, f"{each} {whole}")


def run(t: Tester):
    g = GROUP
    if not t.has_function("daily_closing_json"):
        print("  [daily_closing] not run on this build, which predates the daily closing.")
        return
    vendor, customer, both, tea = (t.add_party(kind) for kind in ("Vendor", "Customer", "Both", "Expense"))
    bank = t.add_party("Both")
    t.exec("INSERT INTO party_reporting_classifications (party_id, secondary_account_type) VALUES (%s, 'bank') "
           "ON CONFLICT (party_id) DO UPDATE SET secondary_account_type = 'bank'", [t.party_id(bank)])
    walk_in = t.ensure_cash_sale_party()
    pieces = t.serials("DCL", 8)
    _, item = t.purchase(vendor, pieces, unit_price=100, date=BEFORE)
    agrees_with_the_reports(t)

    # ---- one entry of every kind, each in its own line --------------------
    before = report(t)
    t.sale(walk_in, pieces[:2], 150, item, date=DAY)
    t.sale(customer, pieces[2:4], 170, item, date=DAY)
    back = t.sale_return(walk_in, pieces[:1])
    t.exec("SELECT set_return_date('sale', %s, %s)", [back, DAY])
    received, paid = t.receipt(customer, 60, date=DAY), t.payment(vendor, 90, date=DAY)
    t.receipt(both, 7, date=DAY)
    t.payment(both, 8, date=DAY)
    t.payment(tea, 12.5, date=DAY)
    t.payment(bank, 100, date=DAY)
    t.receipt(bank, 30, date=DAY)
    equity(t, "injection", 40)
    equity(t, "withdrawal", 10)
    now = report(t)

    def moved(*path):
        old, new = before, now
        for name in path:
            old, new = old[name], new[name]
        return new - old

    def grew(way):
        old, new = lines(before, way), lines(now, way)
        return {kind: new[kind] - old.get(kind, 0) for kind in new if new[kind] != old.get(kind, 0)}

    came = {"sales": D(300), "customers": D(67), "banks": D(30), "owner": D(40)}
    went = {"vendors": D(98), "expenses": D("12.5"), "banks": D(100), "owner": D(10), "sale_returns": D(150)}
    t.check(g, "money in stands under what it was for", grew("in") == came, f"{grew('in')}")
    t.check(g, "money out stands under what it was for", grew("out") == went, f"{grew('out')}")
    t.check(g, "the cash that should be there is the morning's, with what came and without what went",
            moved("cash", "opening") == 0 and moved("cash", "expected") == sum(came.values()) - sum(went.values())
            and now["cash"]["expected"] == now["cash"]["opening"] + now["cash"]["total_in"] - now["cash"]["total_out"],
            f"{now['cash']}")
    t.check(g, "sales stand by how they were paid, and a return on the day it came back",
            [moved("sales", name) for name in ("invoices", "cash", "credit", "returns", "net")]
            == [2, 300, 340, 150, 490], f"{now['sales']}")
    t.check(g, "profit is sales without the cost of the goods and the expenses",
            [moved("profit", name) for name in ("cost", "gross", "expenses", "profit")]
            == [D(300), D(190), D("12.5"), D("177.5")], f"{now['profit']}")
    t.check(g, "what is in the banks, owed by customers, owed to vendors and in stock moved with it",
            [moved("balances", name) for name in ("banks", "customers", "vendors", "stock")]
            == [D(70), D(340 - 60 + 1), D(-90), D(-300)], f"{before['balances']} {now['balances']}")
    left_out = report(t, without=[vendor])
    t.check(g, "a vendor the payable report leaves out is left out here",
            now["balances"]["vendors"] - left_out["balances"]["vendors"] == 800 - 90, f"{left_out['balances']}")
    agrees_with_the_reports(t)

    # ---- closing ----------------------------------------------------------
    books, expected = t.q(BOOKS), now["cash"]["expected"]
    nobody = report(t, "2025-03-08")
    t.check(g, "a day nobody closed says so", nobody["state"] == "open" and nobody["closing"] is None, f"{nobody}")
    t.err(g, "an old screen cannot close the day", CLOSE, [json.dumps(
        {"date": DAY, "counted": "1", "expected": str(expected + 1)}), []], contains="saved after you opened")
    t.err(g, "no count, no closing", CLOSE, [json.dumps({"date": DAY, "expected": str(expected)}), []], contains="counted")
    t.err(g, "less than nothing cannot be counted", CLOSE, [json.dumps(
        {"date": DAY, "counted": "-1", "expected": str(expected)}), []], contains="counted")
    t.err(g, "a day still to come cannot be closed", CLOSE, [json.dumps(
        {"date": "2099-01-01", "counted": "1", "expected": "0"}), []], contains="not come yet")
    counted = max(expected, D(0)) + 5
    told = close(t, counted, note="  five too many  ")
    closed = report(t)
    t.check(g, "a closing says what is short or extra", told["status"] == "success" and told["difference"] == counted - expected
            and closed["closing"]["difference"] == counted - expected == closed["closing"]["difference_now"], f"{told}")
    t.check(g, "a closed day shows who counted what, and nothing changed", closed["state"] == "closed"
            and closed["closing"]["counted"] == counted and closed["closing"]["note"] == "five too many"
            and closed["closing"]["by"] == t.one("SELECT username FROM public.auth_user WHERE id = %s", [t.user_id])
            and closed["changes"] == closed["moved"] == [], f"{closed['closing']} {closed['changes']} {closed['moved']}")
    t.check(g, "closing posts nothing and moves no stock", t.q(BOOKS) == books)
    t.check(g, "the list of days has it closed", days(t)[DAY]["state"] == "closed"
            and days(t)[DAY]["difference"] == counted - expected and days(t)[DAY]["expected"] == expected, f"{days(t)}")

    # ---- saved again without a change: not a late entry -------------------
    def still(name, state="closed"):
        found, listed = report(t), days(t)[DAY]["state"]
        return t.check(g, f"{name}: {state}", found["state"] == listed == state, f"{found['state']} {listed} {found['changes']}")

    receipt_id, payment_id = received["receipt_id"], paid["payment_id"]

    def pay(amount, date=DAY, party=vendor, note=None):
        t.exec("SELECT update_payment(%s, %s::jsonb)", [payment_id, json.dumps({
            "party_name": party, "amount": amount, "method": "Cash", "payment_date": date, "description": note})])

    journal = t.one("SELECT journal_id FROM payments WHERE payment_id = %s", [payment_id])
    pay(90, note="another note")
    t.check(g, "saving a payment again gives it another journal entry",
            t.one("SELECT journal_id FROM payments WHERE payment_id = %s", [payment_id]) != journal)
    still("only a note was written")
    t.exec("UPDATE parties SET party_name = %s WHERE party_id = %s", [t.name("RENAMED"), t.party_id(both)])
    still("a party got another name")

    # ---- late entries -----------------------------------------------------
    def change(name, kind, number, before, now, party):
        found = report(t)
        wanted = {"change": name, "kind": kind, "number": D(number), "what": None, "party": party,
                  "before": before, "now": now}
        t.check(g, f"a late entry is told: {name} {kind}", found["changes"] == [wanted], f"{found['changes']}")
        return {one["figure"]: (one["before"], one["now"]) for one in found["moved"]}

    pay(95)
    still("a payment was corrected", "changed")
    figures = change("changed", "payment", payment_id, D(90), D(95), vendor)
    t.check(g, "the cash that should be there is shown as it was and as it is",
            figures == {"expected": (expected, expected - 5)}, f"{figures}")
    row = days(t)[DAY]
    t.check(g, "the list compares the count with the figure it stands beside", row["expected"] == expected - 5
            and row["difference"] == row["counted"] - row["expected"] == report(t)["closing"]["difference_now"], f"{row}")
    pay(90, party=customer)
    change("changed", "payment", payment_id, D(90), D(90), customer)
    pay(90, date=OTHER)
    still("a payment was moved to another day", "changed")
    change("deleted", "payment", payment_id, D(90), None, vendor)
    pay(90)
    still("everything is as it was closed")

    late = t.sale(customer, pieces[4:5], 200, item, date=DAY)
    still("a sale on credit came late, which moves no cash", "changed")
    figures = change("added", "sale", late, None, D(200), customer)
    t.check(g, "sales, cost and profit are shown as they were and as they are", {name: new - old for name, (old, new)
            in figures.items()} == {"sales": D(200), "cost": D(100), "profit": D(100)}, f"{figures}")
    t.exec("SELECT delete_sale(%s)", [late])
    still("the late sale is gone again")
    t.exec("SELECT delete_receipt(%s)", [receipt_id])
    change("deleted", "receipt", receipt_id, D(60), None, customer)

    # ---- counted again ----------------------------------------------------
    again = report(t)["cash"]["expected"]
    close(t, max(again, D(0)), day=DAY)
    found = report(t)
    t.check(g, "counting again keeps the earlier count", found["state"] == "closed"
            and [one["counted"] for one in found["earlier_counts"]][:1] == [counted], f"{found['earlier_counts']}")
    early = t.receipt(customer, 11, date=BEFORE)
    still("an entry of an earlier day changed the morning's cash", "earlier")
    figures = {one["figure"]: one["now"] - one["before"] for one in report(t)["moved"]}
    t.check(g, "and it is told by how much", figures == {"opening": D(11), "expected": D(11)}, f"{figures}")
    t.exec("SELECT delete_receipt(%s)", [early["receipt_id"]])
    still("the earlier day is as it was")

    # ---- the end of a month -----------------------------------------------
    if t.one("SELECT count(*) FROM period_closes WHERE period_year = 2025 AND period_month = 3"):
        t.exec("SELECT reverse_period_close(2025, 3)")
    last = "2025-03-31"
    close(t, 0, day=last)
    whole = report(t, last)
    t.exec("SELECT close_period_from_json(%s::jsonb)", [json.dumps(
        {"year": 2025, "month": 3, "created_by_id": str(t.user_id)})])
    after = report(t, last)
    t.check(g, "the Month-End Close is no late entry and changes no figure", after["state"] == "closed"
            and all(after[part] == whole[part] for part in ("cash", "sales", "profit")), f"{after['state']} {after['changes']}")
    t.exec("SELECT reverse_period_close(2025, 3)")

    t.assert_tb(g, "daily closing")
    t.no_empty_journals(g, "daily closing")


if __name__ == "__main__":
    standalone(run, GROUP)
