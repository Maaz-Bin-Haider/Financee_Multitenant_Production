#!/usr/bin/env python3
"""The phone app without a password and without internet (mobile/pin.py, mobile/ahead.py):

* a PIN signs its own person in on its own phone, and nobody else, nowhere else; five wrong ones end it, and so do
  another password, an account switched off and the admin's button for a lost phone;
* the session of such a phone is the app's alone: the website beside it asks for the password, and is whole again after;
* what a phone reads ahead is word for word what the website answers to the same person, behind the same rights and
  switches, never a save, never another company's, and is no report that somebody opened;
* a ledger from any day on is the whole ledger cut there, which is how the app shows it without internet;
* how long a phone may do without the server, and the helper that keeps the app's own files on it.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_offline_http.py [serial|quantity|mixed]
"""
from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
from unittest import mock

from django.core.cache import cache
from django.test import Client, override_settings
from django.utils import timezone

from _mobile_twins import APP_HEADER, BANK, CUSTOMER, GENERATED, HOST, VENDOR, Person, chk, twins_run
from django.contrib.sessions.models import Session  # once _mobile_twins has set Django up
from mobile import ahead, pin
from mobile.sessions import sign_out_everywhere
from tenancy.features import with_phone_app
from tenancy.models import Company
from test_mobile_reports_http import EXPENSE, prepared

START, SET, OPEN, FORGET, AHEAD = (f"/mobile/api/{name}/" for name in ("start", "pin", "pin/open", "pin/forget", "ahead"))
GOOD, OTHER = "274961", "850317"
ALL = {"from_date": "2000-01-01", "to_date": "2025-12-31"}


def answer(response):
    return response.status_code, response.json().get("status")


def with_pin(person, digits=GOOD):
    """Their phone, with a PIN."""
    told = person.post(SET, {"pin": digits})
    assert answer(told) == (200, "success"), told.content
    return person


def awake(person):
    """The app opened again: the code it sends from now on."""
    told = person.client.get(START, **{APP_HEADER: "-"}).json()
    person.headers[APP_HEADER] = told.get("scope", "-")
    return told


def ended(person):
    """Their session has run out; the phone keeps its own cookie."""
    person.client.cookies.pop("sessionid", None)
    person.headers[APP_HEADER] = "-"
    return person


def records(person):
    """What the server knows of their phones, wherever among the sessions it stands."""
    return [row for row in Session.objects.all() if row.get_decoded().get(pin.RECORD, {}).get("user") == person.user.pk]


def tried(person, digits):
    return person.post(OPEN, {"pin": digits}).json()


def check_pin(company, other):
    one = Person(company, "view_sale", in_app=True)
    chk("a phone without a PIN is told so", awake(one)["pin"] is False)
    refused = {digits: answer(one.post(SET, {"pin": digits})) for digits in ("12345", "1234567", "12a456", "", "١٢٣٤٥٦")}
    chk("a PIN is six digits", set(refused.values()) == {(400, "error")}, refused)
    chk("not a list of them", one.post(SET, {"pin": [1, 2]}).status_code == 400)
    chk("and not one that everybody tries", all(answer(one.post(SET, {"pin": digits})) == (400, "easy")
                                                 for digits in ("111111", "123456", "654321", "567890")))
    with_pin(one)
    cookie = one.client.cookies[pin.COOKIE]
    chk("the phone's cookie is for the app's own addresses, and no script can read it",
        (cookie["path"], cookie["httponly"], cookie["samesite"]) == ("/mobile/", True, "Strict"), cookie.output())
    chk("the PIN is kept nowhere as it is", len(records(one)) == 1 and GOOD not in str([row.get_decoded() for row in records(one)]))
    chk("the start answer knows of it", awake(one)["pin"] is True)

    told = tried(ended(one), GOOD)
    now = awake(one)
    chk("it signs its person in once the session has ended", told["status"] == "success" and now["status"] == "ok"
        and now["name"] == one.user.get_username(), (told, now))
    chk("and they may do what they could before", now["rights"] == ["use_mobile_app", "view_sale"] and now["pin"], now["rights"])

    ended(one)
    said = [tried(one, OTHER) for _ in range(3)]
    chk("a wrong PIN says how many tries are left", said == [{"status": "wrong", "left": left} for left in (4, 3, 2)], said)
    chk("and signs nobody in", awake(one)["status"] == "signed_out")
    chk("the right one starts the count again", tried(one, GOOD)["status"] == "success"
        and tried(ended(one), OTHER) == {"status": "wrong", "left": 4})
    said = [tried(one, OTHER)["status"] for _ in range(4)]
    chk("the fifth wrong one in a row ends it", said == ["wrong"] * 3 + ["forgotten"], said)
    chk("and the right one is of no use any more", tried(one, GOOD) == {"status": "forgotten"}
        and awake(one)["status"] == "signed_out" and pin.COOKIE not in {
            name for name, morsel in one.client.cookies.items() if morsel.value})

    # Another person, another phone, no phone.
    mine, theirs = with_pin(Person(company, in_app=True)), with_pin(Person(other, in_app=True), OTHER)
    chk("one person's PIN is not another's", tried(ended(theirs), GOOD)["status"] == "wrong")
    chk("each phone signs in its own", tried(theirs, OTHER)["status"] == "success"
        and awake(theirs)["name"] == theirs.user.get_username() and awake(theirs)["company"] == other.name)
    stranger = Client(SERVER_NAME=HOST)
    chk("a PIN alone is of no use", stranger.post(OPEN, {"pin": GOOD}, content_type="application/json").json()
        == {"status": "forgotten"})
    stranger.cookies["sessionid"] = mine.client.cookies[pin.COOKIE].value
    chk("nor is the phone's cookie in place of a session",
        stranger.get(START, **{APP_HEADER: "-"}).json()["status"] == "signed_out")
    # Whoever signs in takes along what their session held before. Were that the phone's record, each sign-in
    # with a stolen cookie would make another one, with five tries of its own.
    thief = Person(other, in_app=True)
    thief.user.set_password("made-up-for-this-test-3")
    thief.user.save()
    done = stranger.post("/authentication/login/", {"username": thief.user.get_username(), "password": "made-up-for-this-test-3"})
    chk("nor can it be copied by signing in with it", answer(done) == (200, "success") and len(records(mine)) == 1
        and pin.RECORD not in stranger.session, len(records(mine)))
    chk("and the phone it is of goes on", tried(ended(mine), GOOD)["status"] == "success")

    # Who may set one.
    late = Person(company, in_app=True)
    session = late.client.session
    session[pin.SIGNED_IN] = 0
    session.save()
    chk("whoever finds the app open cannot set a PIN", answer(late.post(SET, {"pin": GOOD})) == (200, "password")
        and awake(late)["pin"] is False)
    chk("nor with a wrong password", answer(late.post(SET, {"pin": GOOD, "password": "no"})) == (200, "password"))
    late.user.set_password("made-up-for-this-test-4")
    late.user.save()
    late.client.force_login(late.user)
    session = late.client.session
    session[pin.SIGNED_IN] = 0
    session.save()
    awake(late)
    chk("with their password they can", answer(late.post(SET, {"pin": GOOD, "password": "made-up-for-this-test-4"}))
        == (200, "success"))
    chk("and change it with the old one", answer(late.post(SET, {"pin": OTHER, "old": "000000"})) == (200, "password")
        and answer(late.post(SET, {"pin": OTHER, "old": GOOD})) == (200, "success")
        and tried(ended(late), GOOD)["status"] == "wrong" and tried(late, OTHER)["status"] == "success")

    # What it does not outlive.
    lost = with_pin(Person(company, in_app=True))
    again = lost.again()
    chk("the admin's button for a lost phone counts the sign-ins", sign_out_everywhere(lost.user) == 2, again.user)
    chk("and ends the PIN too", awake(lost)["status"] == "signed_out" and tried(lost, GOOD) == {"status": "forgotten"})
    for what, change in (("another password", lambda user: user.set_password("another-made-up-9")),
                         ("an account that is switched off", lambda user: setattr(user, "is_active", False))):
        gone = with_pin(Person(company, in_app=True))
        change(gone.user)
        gone.user.save()
        chk(f"{what} ends it", tried(ended(gone), GOOD) == {"status": "forgotten"} and awake(gone)["status"] == "signed_out")
    old = with_pin(Person(company, in_app=True))
    Session.objects.filter(pk=records(old)[0].pk).update(expire_date=timezone.now() - timedelta(1))
    chk("and so do three months without the app", tried(ended(old), GOOD) == {"status": "forgotten"})
    used = with_pin(Person(company, in_app=True))
    row = Session.objects.filter(pk=records(used)[0].pk)
    row.update(expire_date=timezone.now() + timedelta(days=5))
    awake(used)
    chk("while it is used, it lives on", row.get().expire_date > timezone.now() + timedelta(days=pin.DAYS - 1))
    used.post(FORGET, {})
    chk("a phone can give it up", not row.exists() and awake(used)["pin"] is False)

    # The right and the switches are asked each time.
    shut = with_pin(Person(company, in_app=True))
    shut.user.user_permissions.clear()
    chk("without the right to the app, a PIN opens nothing", tried(ended(shut), GOOD)["status"] == "success"
        and awake(shut)["status"] == "not_allowed" and "company" not in awake(shut))
    with override_settings(MOBILE_APP_ENABLED=False):
        chk("nor while the app is off", answer(mine.post(OPEN, {"pin": GOOD})) == (403, "denied")
            and mine.post(SET, {"pin": OTHER}).status_code == 403)


def check_website(company):
    """The website in the same browser as a phone with a PIN."""
    one = Person(company, "view_sale", in_app=True)
    one.user.set_password("made-up-for-this-test-5")
    one.user.save()
    one.client.force_login(one.user)
    page = lambda path: one.client.get(path)
    chk("without a PIN, one sign-in is for both, as before", page("/home/").status_code == 200)
    awake(one)
    with_pin(one)
    chk("with one, the website asks for the password", page("/home/").status_code == 302
        and "/authentication/login/" in page("/home/")["Location"])
    chk("on its own page", page("/authentication/login/").status_code == 200)
    chk("and gives a script nothing", one.client.get("/home/api/cash/").status_code in (302, 401, 403))
    typed = {path: one.client.get(path) for path in ("/mobile/api/screen/sale/", "/mobile/api/screen/ledger/", START)}
    chk("nor do the app's own addresses, typed by hand past its lock", typed[START].json().keys() <= {"status", "language", "build"}
        and all(told.status_code in (302, 401, 403) for path, told in typed.items() if path != START),
        {path: (told.status_code, told.content[:120]) for path, told in typed.items()})
    chk("while the app goes on", awake(one)["status"] == "ok")
    done = one.client.post("/authentication/login/", {"username": one.user.get_username(), "password": "made-up-for-this-test-5"})
    chk("the password opens the website again", answer(done) == (200, "success") and page("/home/").status_code == 200)
    now = awake(one)
    chk("and the phone keeps its PIN", now["status"] == "ok" and now["pin"] is True)


def check_ahead(twins, mine, theirs):
    company = mine.company
    one = with_pin(Person(company, in_app=True, superuser=True))
    awake(one)
    asks = [{"path": "/home/api/cash/"}, {"path": "/home/api/dash/sales/today/"}, {"path": "/home/api/receivable/"},
            {"path": "/parties/parties-list/"}, {"path": "/items/items-list/"}, {"path": "/mobile/api/screen/sale/"},
            {"path": "/accountsReports/stock-summary/", "send": {}}, {"path": "/accountsReports/trial-balance/?include_totals=1", "send": {}},
            {"path": "/accountsReports/cash-ledger/", "send": ALL}, {"path": "/invoices-and-bills/sales/list/?from=2025-01-01&to=2025-12-31"},
            {"path": "/sales-reports/api/summary/?from=2025-01-01&to=2025-12-31"}]
    asks += [{"path": f"/accountsReports/detailed-ledger{two}/", "send": {"party_name": name, **ALL}}
             for name in (CUSTOMER, VENDOR, BANK, EXPENSE) for two in ("", "2")]

    def runs():
        return mine.t.one("SELECT count(*) FROM activity_events WHERE user_id = %s AND kind = 'report'", [one.user.pk])

    def alone(ask):
        told = one.post(ask["path"], ask["send"]) if "send" in ask else one.get(ask["path"])
        return told.json() if told.status_code == 200 else told.status_code

    with mock.patch.object(ahead, "SECONDS", 60):
        before, got = runs(), one.post(AHEAD, {"asks": asks}).json()["answers"]
        chk("everything is answered", len(got) == len(asks) and all(told["code"] == 200 for told in got),
            [(ask["path"], told["code"]) for ask, told in zip(asks, got) if told["code"] != 200])
        chk("all of it is one line a day in Team Activity, not a report each", runs() == before + 1, runs() - before)
        one.post(AHEAD, {"asks": asks[-2:]})
        chk("also the second time", runs() == before + 1)
        unlike = [ask["path"] for ask, told in zip(asks, got) if told.get("json") != alone(ask)]
        chk("each word for word what the website answers", not unlike, unlike)
        chk("and those are reports that somebody opened", runs() > before + 5, runs() - before)
        whole = json.dumps(got)
        chk("no generated serial among it", not GENERATED.search(whole.encode()))
        chk("and it is this company's", str(got[0]["json"]) != str(one_of(theirs, "/home/api/cash/")), got[0])

        # Never anything that writes, and nothing outside the list.
        books = mine.books()
        closed = [{"path": "/parties/add-new-party/", "send": {"party_name": "NOBODY"}}, {"path": "/sale/sales/", "send": {"action": "submit"}},
                  {"path": "/authentication/logout/"}, {"path": "/mobile/api/pin/", "send": {"pin": OTHER}}, {"path": AHEAD, "send": {"asks": []}},
                  {"path": "https://example.com/home/api/cash/"}, {"path": "//example.com/home/api/cash/"}, {"path": "/admin/"},
                  {"path": "/sale/get-sale/", "send": {"action": "delete"}}, {"path": "/accountsReports/cash-ledger/"},
                  {"path": "/home/api/../../admin/"}, {"path": "/home/api/cash/", "send": {}}, {"path": "/parties/update-party/", "send": {"party_id": 1}},
                  {"path": "/items/update-item/", "send": {"item_id": 1}}, {"path": "home/api/cash/"}, {"path": ""}, {"path": "/activity/"}]
        said = one.post(AHEAD, {"asks": closed}).json()["answers"]
        chk("nothing that writes, and nothing else either", [told["code"] for told in said] == [404] * len(closed), said)
        chk("nothing was changed by asking", mine.books() == books)
        chk("the request after it is this company's as before", one.get("/home/api/cash/").json() == got[0]["json"])

        # Rights and switches, each address its own.
        clerk = with_pin(Person(company, "view_sale", "view_party", in_app=True))
        awake(clerk)
        said = {ask["path"] + str(ask.get("send", "")): told["code"] for ask, told in
                zip(asks, clerk.post(AHEAD, {"asks": asks}).json()["answers"])}
        opened = {ask["path"] + str(ask.get("send", "")): (clerk.post(ask["path"], ask["send"]) if "send" in ask
                                                           else clerk.get(ask["path"])).status_code for ask in asks}
        chk("somebody with few rights is refused what the website refuses them",
            all((said[key] == 200) == (opened[key] == 200) for key in said) and 403 in said.values(), (said, opened))
        Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app(["accounts_reports.cash_ledger"], True))
        cash = one.post(AHEAD, {"asks": [asks[8]]}).json()["answers"]
        Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app(
            ["draft_invoices.drafts"] if twins.kind == "mixed" else [], True))
        chk("a report that the company has switched off stays shut", cash[0]["code"] == 403, cash)

        plain = Person(company, in_app=True, superuser=True)
        chk("a phone without a PIN reads nothing ahead", answer(plain.post(AHEAD, {"asks": asks})) == (403, "denied"))
        with override_settings(MOBILE_APP_OFFLINE_DAYS=0):
            chk("nor does any while the server says that none may", answer(one.post(AHEAD, {"asks": asks})) == (403, "denied")
                and awake(one)["offline_until"] is None)
        chk("a list that is none is refused", one.post(AHEAD, {"asks": "all"}).status_code == 400
            and one.post(AHEAD, {"asks": [1]}).status_code == 400)

        # It neither uses up what they may ask themselves, nor crowds out the website.
        cache.clear()
        for _ in range(3):
            one.post(AHEAD, {"asks": [{"path": "/accountsReports/stock-summary/", "send": {}}] * 40})
        chk("reading ahead is not counted against them", one.post("/accountsReports/stock-summary/", {}).status_code == 200)
        for n in range(ahead.AT_ONCE):
            cache.add(f"mobile:ahead:{n}", 1, 20)
        chk("when enough phones are at it, the next one waits", one.post(AHEAD, {"asks": asks}).json() == {"status": "busy"})
        cache.clear()
    with mock.patch.object(ahead, "SECONDS", 0):
        some = one.post(AHEAD, {"asks": asks}).json()["answers"]
        chk("in the time there is, the first of them", len(some) == 1 and some[0]["json"] == got[0]["json"], len(some))
    chk("and the place is free again", cache.get("mobile:ahead:0") is None)


def one_of(twin, path):
    return Person(twin.company, in_app=True, superuser=True).get(path).json()


def check_ledgers(twin):
    """The rule of lib/shelf.dart: a ledger from a day on is the whole one cut there, behind its balance until then."""
    one = Person(twin.company, in_app=True, superuser=True)
    def ledger(two, name, since, until="2025-12-31"):
        path, asked = f"/accountsReports/{'cash-ledger' if two is None else 'detailed-ledger' + two}/", {"from_date": since, "to_date": until}
        return one.post(path, asked if two is None else {"party_name": name, **asked}).json()
    unlike, plain = [], []
    for name in (CUSTOMER, VENDOR, BANK, EXPENSE, None):
        for two in ((None,) if name is None else ("", "2")):
            whole = ledger(two, name, "2000-01-01")
            for since, until in (("2025-12-01", "2025-12-31"), ("2025-12-05", "2025-12-31"), ("2025-12-06", "2025-12-07"),
                                 ("2025-12-08", "2025-12-08"), ("2025-12-31", "2025-12-31"), ("2000-01-01", "2025-12-05")):
                asked = ledger(two, name, since, until)
                before = [row for row in whole if row["entry_date"] < since]
                stands = "balance" if name is None else "running_balance"
                balance = float(before[-1][stands]) if before else 0
                mine = [row for row in whole if since <= row["entry_date"] <= until]
                if balance:
                    # The row the phone writes itself, with every field the server's has.
                    mine.insert(0, {**dict.fromkeys(before[-1]), "entry_date": since, "description": "Opening Balance",
                                    "party_name": name, "debit": max(balance, 0), "credit": max(-balance, 0), stands: balance})
                figures = lambda rows: [{key: float(value) if key in ("debit", "credit", stands) else value
                                         for key, value in row.items() if key != "allocation"} for row in rows]
                if figures(asked) != figures(mine):
                    unlike.append((name, two, since, until, figures(asked)[:1], figures(mine)[:1], len(asked), len(mine)))
        if name is not None:
            one_, two_ = ledger("", name, "2000-01-01"), ledger("2", name, "2000-01-01")
            two_ = [{key: value for key, value in row.items() if key not in ("invoice_details", "allocation")}
                    for row in two_]
            if one_ != two_:
                plain.append((name, len(one_), len(two_), [pair for pair in zip(one_, two_) if pair[0] != pair[1]][:1]))
    chk("a ledger from any day on is the whole one cut there", not unlike, unlike[:2])
    chk("the ledger without the documents is the one with them, less those", not plain, plain)


def check_days(company):
    one = Person(company, in_app=True)
    until = lambda: awake(one)["offline_until"]
    today = timezone.localdate()
    Company.objects.filter(pk=company.pk).update(paid_until=None)
    week = timezone.datetime.fromisoformat(until())
    chk("a phone may do without the server for a week", timedelta(days=6, hours=23) < week - timezone.now() <= timedelta(days=7), week)
    Company.objects.filter(pk=company.pk).update(paid_until=today, grace_days=2)
    end = timezone.localtime(timezone.datetime.fromisoformat(until()))
    chk("but not past the end of the subscription", (end.date(), end.hour) == (today + timedelta(days=3), 0), end)
    Company.objects.filter(pk=company.pk).update(paid_until=today - timedelta(days=30), grace_days=2)
    shut = awake(one)
    chk("a blocked company's phones are told no more than before", set(shut) == {"status", "language", "build", "company", "message"}, set(shut))
    Company.objects.filter(pk=company.pk).update(paid_until=None, grace_days=0)


def check_worker():
    anyone = Client(SERVER_NAME=HOST)
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "worker.js").write_text("// the app's")
        with override_settings(MOBILE_APP_DIR=Path(folder)):
            told = anyone.get("/mobile/worker")
            chk("the helper that keeps the app's files", told.content == b"// the app's"
                and told["Content-Type"].startswith("text/javascript") and "no-store" in told["Cache-Control"], told.headers)
            with override_settings(MOBILE_APP_ENABLED=False):
                off = anyone.get("/mobile/worker").content
                chk("while the app is off, one that removes them and itself", b"unregister" in off and b"caches.delete" in off)
        with override_settings(MOBILE_APP_DIR=Path(folder) / "none"):
            chk("and in an image without the app", b"unregister" in anyone.get("/mobile/worker").content)


def run(twins):
    mine, theirs = twins.site, twins.app
    prepared(mine, twins, 0)
    prepared(theirs, twins, 7)
    if twins.kind == "serial":
        check_pin(mine.company, theirs.company)
        check_website(mine.company)
        check_days(mine.company)
        check_worker()
    check_ahead(twins, mine, theirs)
    check_ledgers(mine)


if __name__ == "__main__":
    twins_run(run, "the phone app without a password and without internet")
