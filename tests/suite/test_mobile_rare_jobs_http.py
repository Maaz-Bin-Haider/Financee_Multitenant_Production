#!/usr/bin/env python3
"""The jobs done once in a while, in the phone app and on the website (mobile/saving.py): opening cash, the owner's
withdrawals and capital, closing a day and a month, and what the PDF of a sale prints. And Team Activity, which only
reads.

* the same answers, journal lines, balances and Team Activity, for each kind of company;
* one press of Save counts once, and what somebody else changed meanwhile is not written over;
* the same people may look, and the same may change something.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_rare_jobs_http.py [serial|quantity|mixed]
"""
from uuid import uuid4

from _mobile_twins import (
    CUSTOMER, PHONE, Company, Person, chk, counts_once, twins_run, with_phone_app, written)

CASH, SET_CASH = "/set-opening/api/opening-cash/", "/set-opening/api/opening-cash/set/"
EQUITY, ADD, DELETE = "/owner-equity/api/transactions/", "/owner-equity/api/add/", "/owner-equity/api/delete/"
OVERVIEW, CLOSE, REVERSE = "/month-close/api/overview/", "/month-close/api/close/", "/month-close/api/reverse/"
DAY, DAYS, COUNT = "/daily-closing/api/day/", "/daily-closing/api/days/", "/daily-closing/api/close/"
SETTINGS, SAVE_SETTINGS, SCREEN = "/settings/", "/settings/invoice-pdf/", "/mobile/api/screen/invoice_pdf/"
JOURNALS = "SELECT count(*) FROM journalentries"
OF_EACH = "SELECT count(*) FROM activity_events WHERE kind = '{}'"


def without_hours(told):
    return [{name: value for name, value in row.items() if name != "closed_at"} for row in told]


def without_who(told):
    """A day or its month without who counted and when: each company has an owner of its own."""
    if isinstance(told, list):
        return [without_who(one) for one in told]
    return {name: without_who(value) for name, value in told.items() if name not in ("at", "by")} \
        if isinstance(told, dict) else told


def who_may(twins, what, right, look, save, body, count):
    """Who may look and who may change, by the website's own rules."""
    company, kind, t = twins.app.company, twins.kind, twins.app.t
    for name, rights, groups, looks, changes in (
            ("no right to it", (), (), False, False), ("the right", (right,), (), True, True),
            ("the right, in the group that may only look", (right,), ("view_only_users",), True, False)):
        person, plain = Person(company, *rights, in_app=True, groups=groups), Person(company, *rights, groups=groups)
        seen = person.get(look)
        chk(f"{kind}: {what}: somebody with {name} {'sees it' if looks else 'does not'}",
            (seen.status_code == 200) == looks and seen.content == plain.get(look).content, seen.content)
        before = t.one(count)
        said = person.post(save, body, key=str(uuid4()))
        chk(f"{kind}: {what}: and {'can' if changes else 'cannot'} change it",
            (b'"entry"' in said.content) == changes == (t.one(count) == before + 1), said.content)


def opening_cash(twins):
    kind, app = twins.kind, twins.app.owner

    def save(name, amount, saved):
        return twins.save(f"opening cash: {name}", SET_CASH, {"amount": amount}, reader=CASH, number=1, saved=saved)[1]

    first = app.get(CASH)
    chk(f"{kind}: opening cash never set has a version as well", first.headers.get("X-Financee-Go-Version")
        and first.json()["is_set"] is False, first.content)
    entry = save("set", "1500.50", True)
    chk(f"{kind}: opening cash: the app is told what it is now", float(entry["document"]["amount"]) == 1500.5, entry)
    save("put right", "1600", True)
    for name, amount in (("below zero", "-1"), ("no number", "abc"), ("nothing", None)):
        save(name, amount, False)
    save("none after all", "0", True)
    save("set again", "2000", True)

    yield
    old = app.get(CASH).headers["X-Financee-Go-Version"]
    Person(twins.app.company, superuser=True).post(SET_CASH, {"amount": "2100"})
    late = app.post(SET_CASH, {"amount": "2200"}, key=str(uuid4()), version=old)
    chk(f"{kind}: opening cash: what somebody set meanwhile is not written over", late.status_code == 409
        and late.json()["status"] == "stale" and float(app.get(CASH).json()["amount"]) == 2100, late.content)
    chk(f"{kind}: opening cash: without a version it is refused",
        app.post(SET_CASH, {"amount": "2200"}, key=str(uuid4())).status_code == 400)
    now = app.get(CASH).headers["X-Financee-Go-Version"]
    key = str(uuid4())
    said = [app.post(SET_CASH, {"amount": "2300"}, key=key, version=now).json() for _ in range(2)]
    chk(f"{kind}: opening cash: sent twice it is set once", said[0]["entry"] == said[1]["entry"]
        and float(said[1]["entry"]["document"]["amount"]) == 2300, said)
    told = app.settle("opening_cash", key).json()
    chk(f"{kind}: opening cash: asked after a lost answer, the server knows it", told["saved"] is True
        and told["entry"] == said[0]["entry"], told)
    for name, rights, groups, looks, changes in (
            ("no right to it", (), (), False, False), ("the right", ("can_set_or_update_opening",), (), True, True),
            ("the right, in the group that may only look", ("can_set_or_update_opening",), ("view_only_users",), True, False)):
        person = Person(twins.app.company, *rights, in_app=True, groups=groups)
        seen = person.get(CASH)
        chk(f"{kind}: opening cash: somebody with {name} {'sees it' if looks else 'does not'}",
            (seen.status_code == 200) == looks == ("X-Financee-Go-Version" in seen.headers), seen.content)
        said = person.post(SET_CASH, {"amount": "2400"}, key=str(uuid4()),
                           version=app.get(CASH).headers["X-Financee-Go-Version"])
        chk(f"{kind}: opening cash: and {'can' if changes else 'cannot'} set it", (b'"entry"' in said.content) == changes,
            said.content)


def owner_equity(twins):
    kind, app = twins.kind, twins.app.owner
    accounts = [twin.owner.get("/owner-equity/api/equity-accounts/").json() for twin in twins.both]
    chk(f"{kind}: owner equity: the same accounts", accounts[0] == accounts[1] and "Owner's Capital" in accounts[1]["accounts"],
        accounts)

    def entry(direction, amount, day="2025-12-10", account="Owner's Capital", note=""):
        return {"direction": direction, "equity_account": account, "amount": amount, "txn_date": day, "description": note}

    def save(name, body, saved, path=ADD):
        return twins.save(f"owner equity: {name}", path, body, saved=saved, opens=False)

    said, made = save("capital put in", entry("injection", "5000", note="Start \"up\", ملک"), True)
    chk(f"{kind}: owner equity: the app is told its number", made["id"] == said["result"]["txn_id"], (said, made))
    save("a withdrawal", entry("withdrawal", "750.25"), True)
    _, last = save("without an account and a day", entry("injection", "10", day="", account=""), True)
    for name, body in (
            ("of nothing", entry("injection", "0")), ("of no number", entry("injection", "x")),
            ("neither in nor out", entry("sideways", "5")), ("on a day to come", entry("injection", "5", day="2099-01-01")),
            ("on no day", entry("injection", "5", day="2025-13-40")),
            ("on an account that is not the owner's", entry("injection", "5", account="Cash"))):
        save(name, body, None if "account" in name else False)
    lists = [twin.owner.get(EQUITY, limit=100).json() for twin in twins.both]
    chk(f"{kind}: owner equity: the same list and totals", lists[0] == lists[1] and lists[1]["net_contributed"] is not None
        and len(lists[1]["transactions"]) >= 3, lists)
    gone = {"txn_id": last["id"]}
    _, told = save("deleted", gone, True, DELETE)
    chk(f"{kind}: owner equity: a delete names what is gone", told["id"] == last["id"], told)
    save("deleted once more", gone, False, DELETE)
    save("deleted without a number", {"txn_id": "x"}, False, DELETE)
    yield
    counts_once(twins, "owner_equity", OF_EACH.format("owner_equity"), None, ADD, entry("injection", "11"), entry("injection", "12"))
    who_may(twins, "owner equity", "can_manage_owner_equity", EQUITY, ADD, entry("withdrawal", "13"), JOURNALS)


def month_close(twins):
    kind, app = twins.kind, twins.app.owner
    twins.buy(twins.line(PHONE, 3, 700, "RJ-1", "RJ-2", "RJ-3"), date="2025-10-02")
    for serial, day, price in (("RJ-1", "2025-10-05", 1000), ("RJ-2", "2025-11-05", 650), ("RJ-3", "2025-12-05", 900)):
        for twin in twins.both:
            twin.beforehand("/sale/sales/", {
                "sale_id": None, "party_name": CUSTOMER, "sale_date": day, "action": "submit", "description": "",
                "items": [twins.line(PHONE, 1, price, serial)], "sale_type": "credit", "force": True})

    def same_overview(name, closed):
        seen = [twin.owner.get(OVERVIEW).json() for twin in twins.both]
        for one in seen:
            one["closed"] = without_hours(one["closed"])
        chk(f"{kind}: closing a month: {name}: the same overview", seen[0] == seen[1]
            and [(row["year"], row["month"]) for row in seen[1]["closed"]] == closed, seen)
        return seen[1]

    def save(name, year, month, saved, path=CLOSE):
        return twins.save(f"closing a month: {name}", path, {"year": year, "month": month}, saved=saved, opens=False)

    chk(f"{kind}: closing a month: three months wait", len(same_overview("before", [])["open"]) >= 3)
    looks = [twin.owner.get("/month-close/api/preview/", year=2025, month=10).json() for twin in twins.both]
    said, told = save("the first", 2025, 10, True)
    chk(f"{kind}: closing a month: what was shown before is what was closed", looks[0] == looks[1]
        and looks[1]["profit"] == said["result"]["profit"] == 300 and told["id"] == 202510, (looks, said, told))
    save("the same once more", 2025, 10, False)
    save("one with a loss", 2025, 11, True)
    save("one that is not over", 2099, 1, False)
    save("no month", 2025, 13, False)
    save("nothing", None, None, False)
    same_overview("two closed", [(2025, 11), (2025, 10)])
    _, told = save("opened again", 2025, 11, True, REVERSE)
    chk(f"{kind}: closing a month: opening it again names the month", told["id"] == 202511, told)
    save("one that is open opened again", 2025, 11, False, REVERSE)
    same_overview("one opened again", [(2025, 10)])
    yield
    counts_once(twins, "month_close", OF_EACH.format("month_close"), 202511, CLOSE, {"year": 2025, "month": 11},
                {"year": 2025, "month": 12})
    who_may(twins, "closing a month", "can_close_period", OVERVIEW, CLOSE, {"year": 2025, "month": 12}, JOURNALS)


def daily_closing(twins):
    kind, app = twins.kind, twins.app.owner
    on = "2025-12-06"

    def same_day(name):
        seen = [[without_who(twin.owner.get(path, date=on).json()) for path in (DAY, DAYS)] for twin in twins.both]
        chk(f"{kind}: closing a day: {name}: the same day and the same month", seen[0] == seen[1], seen)
        return seen[1][0]

    def close(name, saved, counted, expected=None, day=on):
        body = {"date": day, "counted": counted, "expected": expected or same_day(name)["cash"]["expected"], "note": "Till"}
        return twins.save(f"closing a day: {name}", COUNT, body, saved=saved, opens=False)

    twins.buy(twins.line(PHONE, 1, 700, "RJ-9"), date="2025-12-06")
    chk(f"{kind}: closing a day: not closed yet", same_day("before")["state"] == "open")
    _, told = close("the first count", True, "120.50")
    chk(f"{kind}: closing a day: it is known by the day", told["id"] == 20251206, told)
    chk(f"{kind}: closing a day: what was counted stands in it", same_day("counted")["closing"]["counted"] == "120.50")
    close("counted again", True, "0")
    chk(f"{kind}: closing a day: the count before is kept", len(same_day("counted twice")["earlier_counts"]) == 1)
    for name, counted, more in (("nothing counted", "", {}), ("no number", "abc", {}), ("below nought", "-1", {}),
                                ("a day to come", "1", {"expected": "0.00", "day": "2099-01-01"}),
                                ("over a figure that is not that any more", "1", {"expected": "0.01"})):
        close(name, False, counted, **more)
    yield
    counts_once(twins, "daily_closing", OF_EACH.format("daily_closing"), 20251207, COUNT,
                *({"date": day, "counted": "5", "expected": app.get(DAY, date=day).json()["cash"]["expected"], "note": ""}
                  for day in ("2025-12-07", "2025-12-08")))
    company, t = twins.app.company, twins.app.t
    for name, rights, groups, looks, closes in (
            ("no right to it", (), (), False, False), ("the right to look", ("view_daily_closing",), (), True, False),
            ("both rights", ("view_daily_closing", "close_daily_cash"), (), True, True),
            ("both, in the group that may only look", ("view_daily_closing", "close_daily_cash"), ("view_only_users",), True, False)):
        person, plain = Person(company, *rights, in_app=True, groups=groups), Person(company, *rights, groups=groups)
        seen = person.get(DAY, date=on)
        chk(f"{kind}: closing a day: somebody with {name} {'sees it' if looks else 'does not'}",
            (seen.status_code == 200) == looks and seen.content == plain.get(DAY, date=on).content, seen.content)
        chk(f"{kind}: closing a day: and nothing of the profit or the balances", not looks
            or not ({"profit"} & set(seen.json())) and seen.json()["balances"] == {}, seen.content)
        before = t.one(OF_EACH.format("daily_closing"))
        said = person.post(COUNT, {"date": on, "counted": "7", "expected": same_expected(app, on), "note": ""}, key=str(uuid4()))
        chk(f"{kind}: closing a day: and {'can' if closes else 'cannot'} close it", (b'"entry"' in said.content) == closes
            == (t.one(OF_EACH.format("daily_closing")) == before + 1), said.content)


def same_expected(app, day):
    return app.get(DAY, date=day).json()["cash"]["expected"]


def invoice_pdf(twins):
    kind, app = twins.kind, twins.app.owner

    def seen(twin):
        """What each shows of it: the website in its page, the app through its screen."""
        if twin.in_app:
            return twin.owner.get(SCREEN).json()["settings"]
        return written(twin.owner.get(SETTINGS).content.decode(), "invoice-pdf-data")

    def save(name, saved, **typed):
        both = [seen(twin) for twin in twins.both]
        chk(f"{kind}: invoice PDF: {name}: the app is given what the page carries", both[0] == both[1], both)
        return twins.save(f"invoice PDF: {name}", SAVE_SETTINGS, {**both[1], **typed}, saved=saved, opens=False)[0]

    def text(title, body, always=False, number=None):
        return {"text_id": number, "title": title, "body": body, "on_new_sales": always}

    said = save("the first time", True, address="Main Bazaar\nLahore", phone="0300-1234567", email="shop@example.com",
                texts=[text("Warranty", "One year\non every phone.", True), text("Bank", "IBAN …"), text("ضمانت", "ایک سال")])
    kept = said["settings"]["texts"]
    chk(f"{kind}: invoice PDF: the texts have numbers now", len(kept) == 3 and all(one["text_id"] for one in kept), said)
    save("a text changed, one gone, one more, in another order", True,
         texts=[text("New", "Its wording"), {**kept[0], "body": "Two years"}, {**kept[2]}])
    for name, typed in (("two texts of one name", {"texts": [text("A", "1"), text("a", "2")]}),
                        ("a text without wording", {"texts": [text("A", " ")]}),
                        ("an address of four lines", {"address": "1\n2\n3\n4"}), ("no email", {"email": "nobody"}),
                        ("a phone that is too long", {"phone": "9" * 81}), ("too many texts",
                         {"texts": [text(f"T{n}", "x") for n in range(13)]})):
        save(name, False, **typed)
    old = seen(twins.app)
    save("no texts at all", True, texts=[])
    yield
    late = app.post(SAVE_SETTINGS, {**old, "phone": "1"}, key=str(uuid4()))
    chk(f"{kind}: invoice PDF: from an old page it is refused", late.status_code == 400 and not late.json()["success"]
        and seen(twins.app)["phone"] != "1", late.content)

    company = twins.app.company
    for name, rights, groups, may in (("no right to it", (), (), False), ("the right", ("manage_invoice_pdf",), (), True),
                                      ("the right, in the group that may only look", ("manage_invoice_pdf",),
                                       ("view_only_users",), False)):
        person = Person(company, *rights, in_app=True, groups=groups)
        told = person.get(SCREEN)
        carries = b"invoice-pdf-data" in Person(company, *rights, groups=groups).get(SETTINGS).content
        chk(f"{kind}: invoice PDF: somebody with {name} {'gets' if may else 'does not get'} it, as on the website",
            (told.status_code == 200) == may == carries
            and ("invoice_pdf" in person.get("/mobile/api/start/").json()["pages"]) == may, told.content)
        said = person.post(SAVE_SETTINGS, {**seen(twins.app), "phone": name}, key=str(uuid4()))
        chk(f"{kind}: invoice PDF: and {'can' if may else 'cannot'} save it", (b'"entry"' in said.content) == may, said.content)
    before = company.disabled_features
    for name, off, opens in (("the notes", ["pdf_export.invoice_notes"], True), ("the documents' PDFs", ["pdf_export.documents"], False)):
        Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app(off, True))
        told = app.get(SCREEN)
        chk(f"{kind}: invoice PDF: with {name} switched off {'the texts are left out' if opens else 'it is refused'}",
            (told.status_code == 200) == opens and b"texts" not in told.content, told.content)
    Company.objects.filter(pk=company.pk).update(disabled_features=before)


def team_activity(twins):
    """The website's page and its four reads, for the same people."""
    company, kind = twins.app.company, twins.kind
    screen = "/mobile/api/screen/team_activity/"
    for name, rights, groups, may in (("no right to it", (), (), False), ("the right", ("view_team_activity",), (), True),
                                      ("the right, in the group that may only look", ("view_team_activity",),
                                       ("view_only_users",), True)):
        person = Person(company, *rights, in_app=True, groups=groups)
        page = person.get("/activity/")
        carried = written(page.content.decode(), "activity-page") if page.status_code == 200 else None
        told = person.get(screen)
        chk(f"{kind}: Team Activity: somebody with {name} {'gets' if may else 'does not get'} what the page carries",
            (told.status_code == 200) == may == bool(carried)
            and ("team_activity" in person.get("/mobile/api/start/").json()["pages"]) == may, told.content)
        if not may:
            chk(f"{kind}: Team Activity: nor any of its lists", all(
                person.get(f"/activity/api/{read}/").status_code == 403 for read in ("year", "day", "team", "watch")))
            continue
        del carried["scope"], carried["urls"]
        chk(f"{kind}: Team Activity: the same, for somebody with {name}", told.json() == {"status": "success", **carried},
            (told.content, carried))
    app, site = twins.app.owner, Person(company, superuser=True)
    who, today = twins.app.owner.user.pk, app.get(screen).json()["today"]
    for read, asked in (("year", {"user": who, "year": ""}), ("year", {"user": who, "year": today[:4]}),
                        ("day", {"user": who, "date": today}), ("team", {}), ("watch", {"days": 90}),
                        ("year", {"user": twins.site.owner.user.pk}), ("day", {"user": who, "date": "x"})):
        seen = [person.get(f"/activity/api/{read}/", **asked) for person in (site, app)]
        chk(f"{kind}: Team Activity: the same answer about {read} {asked}", seen[0].status_code == seen[1].status_code
            and seen[0].content == seen[1].content, [one.content[:300] for one in seen])
    chk(f"{kind}: Team Activity: nobody of another company can be asked about",
        app.get("/activity/api/year/", user=twins.site.owner.user.pk).status_code == 400)
    done = app.get("/activity/api/day/", user=who, date=today).json()
    chk(f"{kind}: Team Activity: what was saved in the app stands in it", {"opening_cash", "owner_equity", "month_close", "daily_closing"}
        <= {event["kind"] for event in done["work"]} and not any("AS-" in event["label"] for event in done["work"]), done)
    before = company.disabled_features
    Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app(["team_activity"], True))
    chk(f"{kind}: Team Activity: switched off for the company, it is refused", app.get(screen).status_code == 403
        and app.get("/activity/api/team/").status_code == 403)
    Company.objects.filter(pk=company.pk).update(disabled_features=before)


def run(twins):
    jobs = [job(twins) for job in (invoice_pdf, opening_cash, owner_equity, month_close, daily_closing)]
    for job in jobs:  # the same in both companies
        next(job)
    for job in jobs:  # and what is done in one of them alone
        next(job, None)
    team_activity(twins)


if __name__ == "__main__":
    twins_run(run, "the rare jobs in the phone app")
