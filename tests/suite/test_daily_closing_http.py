#!/usr/bin/env python3
"""The Daily Closing on the website: who opens it, who closes, which part each person is told, one press
of Close, plain refusals, the company's switch and Team Activity."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "daily closing HTTP"
PAGE, DAY, DAYS, CLOSE = "/daily-closing/", "/daily-closing/api/day/", "/daily-closing/api/days/", "/daily-closing/api/close/"
LOOK, COUNT = "view_daily_closing", "close_daily_cash"
ON = "2025-02-10"


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.core.cache import cache
    from django.db import connection
    from django.test import Client
    from tenancy.models import Company, Membership

    if not t.has_function("daily_closing_json"):
        print("  [daily closing HTTP] not run on this build, which predates the daily closing.")
        return
    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended

    def switched(*off):
        company.disabled_features, company.is_suspended = list(off), False
        company.save(update_fields=["disabled_features", "is_suspended"])

    switched()
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(*rights, view_only=False):
        user = get_user_model().objects.create(username=f"closing_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=rights))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    profit = "view_sale_wise_profit_report"
    accounts = ("view_accounts_reports_page", "view_receivable", "view_payable")
    stock = ("view_stock_reports_page", "view_stock_worth_report")
    owner = member(LOOK, COUNT, profit, "view_payment", *accounts, *stock)
    cashier, reader = member(LOOK, COUNT), member(LOOK)
    stranger, half = member(COUNT), member(LOOK, "view_receivable", *stock[1:])
    onlooker = member(LOOK, COUNT, view_only=True)
    cache.clear()

    def day(session, asked=ON):
        return session.get(DAY, {"date": asked}).json()

    def close(session, counted, expected=None, asked=ON, key=None, **more):
        body = {"date": asked, "counted": counted, "expected": day(owner, asked)["cash"]["expected"]
                if expected is None else expected, **more}
        return session.post(CLOSE, json.dumps(body), content_type="application/json",
                            headers={"X-Save-Key": key} if key else {})

    kept = lambda: t.one("SELECT count(*) FROM daily_closings")
    customer, vendor = t.add_party("Customer"), t.add_party("Vendor")
    paid = t.payment(vendor, 25, date=ON)["payment_id"]
    t.receipt(customer, 125.5, date=ON)
    try:
        # ── Who opens it ─────────────────────────────────────────────────────
        t.check(g, "the page opens for whoever may look", all(
            session.get(PAGE).status_code == 200 for session in (owner, cashier, reader, onlooker, half)))
        turned = stranger.get(PAGE)
        t.check(g, "and for nobody else", turned.status_code == 302 and turned.url == "/home/"
                and [stranger.get(path).status_code for path in (DAY, DAYS)] == [403, 403]
                and close(stranger, "1").status_code == 403)
        t.check(g, "only who may count gets the count form", [b'id="dcCount"' in session.get(PAGE).content
                for session in (owner, cashier, reader, onlooker)] == [True, True, False, False])
        t.check(g, "and is told so", [day(session)["may_close"] for session in (owner, cashier, reader, onlooker)]
                == [True, True, False, False])
        menu = owner.get("/home/").content.decode()
        t.check(g, "the side panel has it for them alone", PAGE in menu and PAGE not in stranger.get("/home/").content.decode())

        # ── What each is told ────────────────────────────────────────────────
        whole, plain, part = day(owner), day(cashier), day(half)
        t.check(g, "the owner is told everything", "profit" in whole and set(whole["balances"])
                == {"banks", "customers", "vendors", "stock"}, whole.keys())
        t.check(g, "amounts travel as text", all(isinstance(whole["cash"][name], str) for name in
                ("opening", "expected", "total_in", "total_out")) and isinstance(whole["profit"]["profit"], str), whole["cash"])
        t.check(g, "a cashier is told the cash and the sales, no profit and no balance", "profit" not in plain
                and plain["balances"] == {} and plain["cash"] == whole["cash"] and plain["sales"] == whole["sales"], plain.keys())
        t.check(g, "half the rights of a report open none of it", part["balances"] == {} and "profit" not in part, part["balances"])
        t.check(g, "without a day it is today's", owner.get(DAY).json()["date"] == date.today().isoformat())

        # ── Closing ──────────────────────────────────────────────────────────
        books = t.one("SELECT count(*) FROM journalentries")
        before = kept()
        for name, session in (("someone who only looks", reader), ("the view-only group", onlooker)):
            answer = close(session, "1")
            t.check(g, f"{name} closes nothing", answer.status_code == 403 and answer.json()["status"] in ("error", "denied"), answer.content)
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        for name, answer, word in (
            ("an empty count", close(cashier, ""), "counted"), ("a word for an amount", close(cashier, "many"), "number"),
            ("less than nothing", close(cashier, "-1"), "below zero"), ("three decimals", close(cashier, "1.005"), "two decimals"),
            ("too much money", close(cashier, "9" * 13), "too large"), ("a day to come", close(cashier, "1", "0", tomorrow), "not come yet"),
            ("the year 1999", close(cashier, "1", "0", "1999-12-31"), "2000"), ("no day", close(cashier, "1", "0", "soon"), "date"),
            ("a long note", close(cashier, "1", note="x" * 301), "too long"),
            ("an old screen", close(cashier, "1", "0.01"), "after you opened this page"),
            ("nothing", cashier.post(CLOSE, "[]", content_type="application/json"), "missing"),
            ("no figure of the screen", cashier.post(CLOSE, json.dumps({"date": ON, "counted": "1"}),
                                                     content_type="application/json"), "missing"),
        ):
            told = answer.json().get("message", "")
            t.check(g, f"{name} is refused in plain words", answer.status_code == 400 and word in told and "%" not in told, answer.content)
        t.check(g, "a refusal keeps nothing", kept() == before)
        t.check(g, "a link with no day in it is refused", owner.get(DAY, {"date": "yesterday"}).status_code == 400
                and owner.get(DAYS, {"date": "2025-13-01"}).status_code == 400)
        t.check(g, "closing is a POST", owner.get(CLOSE).status_code == 405)

        key = uuid4().hex
        first, again = close(cashier, "100.50", key=key, note="five notes of 20"), close(cashier, "100.50", key=key)
        t.check(g, "one press closes the day once", first.status_code == 200 and first.json()["status"] == "success"
                and again.json() == first.json() and kept() == before + 1, (first.content, again.content))
        closed = day(owner)
        t.check(g, "the day says who closed it", closed["state"] == "closed" and closed["closing"]["counted"] == "100.50"
                and closed["closing"]["by"] == users[1].username and closed["closing"]["note"] == "five notes of 20", closed["closing"])
        t.check(g, "nothing was posted", t.one("SELECT count(*) FROM journalentries") == books)
        listed = {one["date"]: one for one in owner.get(DAYS, {"date": "2025-02-28"}).json()["days"]}
        t.check(g, "the month lists it", listed[ON]["state"] == "closed" and listed[ON]["counted"] == "100.50"
                and all(one.startswith("2025-02-") for one in listed), listed.get(ON))
        event = t.q("SELECT action, label, username FROM activity_events WHERE kind = 'daily_closing' ORDER BY event_id DESC LIMIT 1")
        t.check(g, "Team Activity has who closed which day, once", event == [("create", f"Daily Closing · {ON}", users[1].username)]
                and t.one("SELECT count(*) FROM activity_events WHERE kind = 'daily_closing' AND username = %s",
                          [users[1].username]) == 1, event)

        # ── A late entry ─────────────────────────────────────────────────────
        t.exec("SELECT update_payment(%s, %s::jsonb)", [paid, json.dumps(
            {"party_name": vendor, "amount": 30, "method": "Cash", "payment_date": ON})])
        late, seen = day(owner), day(cashier)
        t.check(g, "a late entry is told, with the way to it for whoever may open it", late["state"] == "changed"
                and [(one["kind"], one["number"], one["before"], one["now"], one["url"]) for one in late["changes"]]
                == [("payment", paid, "25.00", "30.00", f"/payments/payment/?open={paid}")]
                and [one["url"] for one in seen["changes"]] == [None], (late["changes"], seen["changes"]))
        t.exec("SELECT add_party_from_json(%s::jsonb)", [json.dumps({"party_name": t.name("TEA"), "party_type": "Expense",
                                                                     "opening_balance": 0, "created_by_id": str(t.user_id)})])
        tea = t.one("SELECT party_name FROM parties ORDER BY party_id DESC LIMIT 1")
        t.payment(tea, 4, date=ON)
        late, seen = day(owner), day(cashier)
        t.check(g, "what is different in the profit is told only to whoever may see profit",
                {one["figure"] for one in late["moved"]} == {"expected", "expenses", "profit"}
                and {one["figure"] for one in seen["moved"]} == {"expected"}, (late["moved"], seen["moved"]))

        # Two people press Close at the same moment: both counts are kept, and the later one stands.
        def one(session):
            try:
                return close(session, "90", late["cash"]["expected"], key=uuid4().hex).status_code
            finally:
                connection.close()
        before = kept()
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(one, (owner, cashier)))
        t.check(g, "two counts at once are two counts", codes == [200, 200] and kept() == before + 2
                and len(day(owner)["earlier_counts"]) >= 2, codes)

        # ── The company's switch ─────────────────────────────────────────────
        switched("daily_closing")
        turned = owner.get(PAGE)
        t.check(g, "switched off, it is gone for everybody", turned.status_code == 302 and turned.url == "/home/"
                and owner.get(DAY).status_code == 403 and close(cashier, "1", "0").status_code == 403
                and PAGE not in owner.get("/home/").content.decode())
        switched()
        said = owner.get(PAGE).content.decode()
        t.check(g, "the page names the company and holds no figure of its own", company.name in said and "100.50" not in said)
    finally:
        company.disabled_features, company.is_suspended = disabled_features, suspended
        company.save(update_fields=["disabled_features", "is_suspended"])
        for user in users:
            user.delete()


if __name__ == "__main__":
    import os
    import django
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
