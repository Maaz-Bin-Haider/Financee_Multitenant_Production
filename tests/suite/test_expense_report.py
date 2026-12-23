#!/usr/bin/env python3
"""Accounts Reports: Expenses. The current balances are those of the Trial Balance; a period shows what was
spent from its first to its last day and the balance at its end, also in a month that is closed."""

from datetime import date, timedelta
from decimal import Decimal as D
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import standalone  # noqa: E402

GROUP = "expense report"
YEAR, MONTH = 2025, 4


def money(value):
    return D(str(value or 0)).quantize(D("0.01"))


def run(t):
    g = GROUP
    if not t.has_function("expense_balances_json"):
        print(f"  [{g}] left out: this build has no Expenses report.")
        return
    if t.one("SELECT count(*) FROM period_closes WHERE period_year = %s AND period_month = %s", [YEAR, MONTH]):
        t.exec("SELECT reverse_period_close(%s, %s)", [YEAR, MONTH])

    def report(start=None, end=None):
        return t.call_json("SELECT expense_balances_json(%s, %s)", [start, end])

    def figures(name, start=None, end=None):
        row = next(row for row in report(start, end) if row["name"] == name)
        return tuple(money(row[key]) for key in (("balance",) if end is None else ("spent", "closing_balance")))

    def books():
        return t.q("SELECT count(*), sum(debit), sum(credit), max(journal_id) FROM journallines")[0]

    rent, power, other = t.add_party("Expense"), t.add_party("Expense"), t.add_party("Expense")
    customer, both = t.add_party("Customer"), t.add_party("Both")
    t.payment(rent, 100, date="2025-03-20")
    t.payment(rent, 900, date="2025-04-02")
    t.payment(rent, 40.50, date="2025-04-10")
    t.payment(power, 60, date="2025-04-10")
    t.receipt(rent, 250, date="2025-04-15")
    t.contra(rent, both, 50, date="2025-04-16")
    t.payment(rent, 7, date="2025-05-01")
    before = books()

    # ── The current balances ─────────────────────────────────────────────────
    now = report()
    parties = [name for name, in t.q("SELECT party_name FROM parties WHERE party_type = 'Expense' ORDER BY party_name")]
    t.check(g, "every expense party is listed once, by name, and no other party",
            [row["name"] for row in now] == parties and not {customer, both} & {row["name"] for row in now}, now[:5])
    trial = {name: money(balance) for name, balance in t.q(
        "SELECT name, balance FROM vw_trial_balance WHERE code IS NULL AND type = 'Expense Party'")}
    t.check(g, "the current balances are those of the Trial Balance",
            {row["name"]: money(row["balance"]) for row in now if money(row["balance"])}
            == {name: balance for name, balance in trial.items() if balance})
    t.check(g, "money given back makes the balance smaller", figures(rent) == (D("747.50"),), figures(rent))
    t.check(g, "an expense without an entry stands at zero", figures(other) == (D(0),))

    # ── A range of dates and one day ─────────────────────────────────────────
    april = ("2025-04-01", "2025-04-30")
    t.check(g, "a range shows what was spent in it, less what came back, and the balance at its end",
            figures(rent, *april) == (D("640.50"), D("740.50")), figures(rent, *april))
    t.check(g, "one day shows that day", figures(rent, "2025-04-10", "2025-04-10") == (D("40.50"), D("1040.50"))
            and figures(power, "2025-04-10", "2025-04-10") == (D(60), D(60)))
    t.check(g, "a day of money given back is below zero", figures(rent, "2025-04-15", "2025-04-15") == (D(-250), D("790.50")))
    t.check(g, "a quiet day shows no spending and the balance as it stood",
            figures(rent, "2025-04-05", "2025-04-05") == (D(0), D(1000)))
    t.check(g, "a day before the first entry shows nothing", figures(rent, "2025-03-19", "2025-03-19") == (D(0), D(0)))
    first, days = date(2025, 4, 1), [date(2025, 4, 1) + timedelta(n) for n in range(30)]
    t.check(g, "the days of a month add up to the month",
            sum(figures(rent, day, day)[0] for day in days) == figures(rent, *april)[0])
    t.check(g, "the balance before a range and what was spent in it make the balance at its end",
            figures(rent, first - timedelta(1), first - timedelta(1))[1] + figures(rent, *april)[0] == figures(rent, *april)[1])
    mine = {rent, power, other}
    dashboard = {name: money(total) for name, total in t.q(
        "SELECT party_name, sum(amount) FROM vw_dash_expenses WHERE entry_date BETWEEN %s AND %s GROUP BY party_name", april)}
    t.check(g, "what was spent is what the dashboard counts as expenses",
            {name: figures(name, *april)[0] for name in mine} == {name: dashboard.get(name, D(0)) for name in mine})

    # ── A closed month ───────────────────────────────────────────────────────
    t.exec("SELECT close_period_from_json(%s::jsonb)",
           [json.dumps({"year": YEAR, "month": MONTH, "created_by_id": str(t.user_id)})])
    closed = figures(rent, *april)
    t.check(g, "closing the month leaves what was spent as it was and takes the month out of the balance",
            closed == (D("640.50"), D(100)), closed)
    t.check(g, "the current balance is again the one of the Trial Balance", figures(rent) == (D(107),) == (
        money(t.one("SELECT balance FROM vw_trial_balance WHERE code IS NULL AND name = %s", [rent])),), figures(rent))
    t.check(g, "a day before the close still shows its balance of that day",
            figures(rent, "2025-04-10", "2025-04-10") == (D("40.50"), D("1040.50")))
    t.exec("SELECT reverse_period_close(%s, %s)", [YEAR, MONTH])
    t.check(g, "opening the month again brings the balance back", figures(rent, *april) == (D("640.50"), D("740.50")))
    t.check(g, "the report writes nothing in the books", books()[:3] == before[:3], (before, books()))
    t.assert_tb(g, "the expense report")


if __name__ == "__main__":
    sys.exit(standalone(run, GROUP))
