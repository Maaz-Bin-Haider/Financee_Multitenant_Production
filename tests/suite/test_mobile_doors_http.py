#!/usr/bin/env python3
"""Every address, asked by many people: open in the phone app exactly when it is open on the website.

One company with something of everything. In each round somebody has other rights and the company other switches, by
chance but the same in every run. The same person asks every address on the website and in the app:

* what the website refuses them the app refuses too, and what it opens for them the app opens;
* what is read is the same, letter by letter, wherever the website answers a script;
* no answer holds a serial that the system made up;
* what the app has instead of a page of the website is open exactly when that page is;
* in a company that is suspended or not active, for somebody whose right or whose company's tick is taken away, and
  while the main switch is off, no address gives the app anything.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_doors_http.py [serial|quantity|mixed]
"""
from random import Random
import re
from unittest import mock
from uuid import uuid4

from django.test import override_settings

from _mobile_twins import APP_HEADER, GENERATED, KEY, Company, Permission, Person, chk, twins_run, with_phone_app
from mobile.screens import SCREENS
from tenancy.features import all_feature_keys
from test_mobile_apart_http import MANY, MINE, every_address, everything_asked, filled

ROUNDS = 12
# The website's page that carries what the app is told by a name of its own.
PAGE = {
    "sale": "/sale/sales/", "purchase": "/purchase/purchasing/", "sale_return": "/saleReturn/create-sale-return/",
    "purchase_return": "/purchaseReturn/create-purchase-return/", "receipt": "/receipts/receipt/", "payment": "/payments/payment/",
    "contra": "/contra/contra/", "opening_stock": "/opening-stock/", "draft": "/draft/", "confirm": "/draft/convert/screen/",
    "draft_return": "/draft/return/screen/", "transfer": "/stock-locations/", "ledger": "/accountsReports/detailed-ledger/",
    "ledger2": "/accountsReports/detailed-ledger2/", "history": "/accountsReports/item-history/", "detail": "/accountsReports/item-detail/",
    "stock": "/accountsReports/stock-summary/", "stock_serial": "/accountsReports/stock-report/",
    "serial": "/accountsReports/serial-ledger/", "serial_flag": "/accountsReports/serial-ledger-sold-flag/",
    "serial_purchase": "/accountsReports/serial-ledger-purchase-only/", "serial_sale": "/accountsReports/serial-ledger-sale-only/",
    "stock_transfers": "/stock-locations/reports/transfers/", "invoice_pdf": "/settings/", "team_activity": "/activity/",
    "list_linked_expenses": "/invoices-and-bills/linked-expenses/",
}


# Who may only look finds these pages of the website empty: every action there is refused, reading as well.
EMPTY = ("draft", "confirm", "draft_return")
# What anybody of the company is told, right or no right: empty lists.
FOR_ANYBODY = {"/home/api/cash/": {"cash_balance": 0.0}, "/home/api/expense-party-balances/": {}, "/home/api/party-balances/": {},
               "/home/api/payable/": {}, "/home/api/receivable/": {}, "/spotlight/search/": {"groups": []}}


def on_the_website(person):
    """The same person at the same moment, without the app."""
    other = person.again()
    other.headers.pop(APP_HEADER, None)
    return other


def shut(answer):
    return answer.status_code in (401, 403)


def body_of(answer):
    """What it says, but for the word by which the search of a signed-in person is known."""
    said = b"".join(answer.streaming_content) if answer.streaming else answer.content
    return re.sub(rb'"scope": "\w{40}"', b"", said)


def run(twins):
    kind, company, chance = twins.kind, twins.app.company, Random(2026)
    filled(twins.app, twins, MINE, 2)
    rights = sorted(Permission.objects.filter(content_type__app_label="auth").values_list("codename", flat=True))
    switches = sorted(all_feature_keys())
    chk(f"{kind}: every page the app is told about in its own words is named here", set(PAGE) == set(SCREENS), set(PAGE) ^ set(SCREENS))
    everywhere = sorted(one.format(n=1, word="A-1") for one in set(every_address()) if not one.startswith("/mobile/"))
    wrong, other, seen, own, read, made_up, count = [], [], {}, [], set(), [], 0

    for number in range(ROUNDS):
        most = number % 2  # half of them may do most things, for what needs several rights at once
        has = [name for name in rights if chance.random() < (0.9 if most else 0.45)]
        off = [name for name in switches if number % 4 > 1 and chance.random() < 0.15]
        Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app(off, True))
        looks = number % 5 == 4
        person = Person(company, *has, in_app=True, groups=("view_only_users",) if looks else ())
        site = on_the_website(person)

        def beside(address, how, one, two):
            nonlocal count
            count += 1
            if GENERATED.search(body_of(two)):
                made_up.append((address, how))
            seen.setdefault((address, how), set()).add(shut(one))
            # What the app cannot save at all it refuses before the website would look at the right.
            if two.status_code < 400 if shut(one) else shut(two):
                wrong.append((number, how, address, one.status_code, two.status_code, body_of(two)[:200]))
                return False
            return True

        asked = {name: value for name, value in everything_asked(1, None, "A-1").items() if name != "items"}
        nobody = everything_asked(MANY, "ZYXWVU", "ZYXWVU-1")
        questions = everything_asked(1, None, "A-1")
        for address in everywhere:
            # The accounts reports are asked with a body.
            ask = ((lambda who: who.post(address, questions)) if address.startswith("/accountsReports/") else
                   (lambda who: who.get(address, **asked)))
            one, two = ask(site), ask(person)
            if beside(address, "read", one, two) and one.status_code == 200 and "json" in one.headers.get("Content-Type", ""):
                first, second = body_of(one), body_of(two)
                read.add(address)
                if first != second:
                    other.append((number, address, first[:300], second[:300]))
            beside(address, "saved", site.post(address, nobody), person.post(address, nobody, **{KEY: str(uuid4())}))
        for name, page in PAGE.items():
            one, two = site.client.get(page, asked), person.get(f"/mobile/api/screen/{name}/")
            opens = one.status_code == 200 and (name != "invoice_pdf" or b"invoicePdfForm" in one.content)
            if name in EMPTY and looks:
                opens = False
            if opens != (two.status_code == 200):
                own.append((number, name, one.status_code, two.status_code, two.content[:200]))
            seen.setdefault((page, "told"), set()).add(not opens)

    both = [door for door, found in seen.items() if len(found) == 2]
    chk(f"{kind}: {count} times the same door is open or shut on the website and in the app", not wrong, (len(wrong), wrong[:6]))
    chk(f"{kind}: and what is read at {len(read)} of them is the same", len(read) > 60 and not other, (len(read), len(other), other[:4]))
    chk(f"{kind}: what the app has instead of a page is open when the page is", not own, (len(own), own[:6]))
    chk(f"{kind}: and no answer has a serial the system made up", not made_up, made_up[:5])
    chk(f"{kind}: most of the doors were found open and shut", len(both) > len(seen) * (0.7 if kind == "serial" else 0.6),
        (len(both), len(seen), sorted((*door, *found) for door, found in seen.items() if len(found) == 1)))
    nothing(kind, company, everywhere)
    closed(kind, company, everywhere, rights)


def nothing(kind, company, everywhere):
    """Somebody of the company who has only the app, and no right to anything in it."""
    Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app([], True))
    person, told, words = Person(company, in_app=True), {}, []
    question = everything_asked(1, None, "A-1")
    asked = {name: value for name, value in question.items() if name != "items"}
    for address in everywhere:
        for answer in (person.get(address, **asked), person.post(address, question, **{KEY: str(uuid4())})):
            said = body_of(answer)
            if any(word in said for word in (MINE.encode(), b"TWIN ")):
                words.append((address, said[:200]))
            if answer.status_code == 200 and "json" in answer.headers["Content-Type"] and not said.startswith(b'{"success": false'):
                told[address] = {name: value for name, value in answer.json().items() if name != "scope"}
    chk(f"{kind}: somebody without any right is told nothing", not words, words[:5])
    chk(f"{kind}: and what anybody may ask is empty", told == FOR_ANYBODY, told)


def closed(kind, company, everywhere, rights):
    """Nothing is given where the app is shut as a whole, whatever somebody may do on the website."""
    own = [f"/mobile/api/screen/{name}/" for name in PAGE] + ["/mobile/api/settle/"]
    company_is = lambda **fields: Company.objects.filter(pk=company.pk).update(**fields)
    right = Permission.objects.get(content_type__app_label="auth", codename="use_mobile_app")

    def given(person):
        body = {"kind": "sale", "key": str(uuid4())}
        return [(address, answer.status_code, body_of(answer)[:120]) for address in (*everywhere, *own)
                for answer in (person.get(address), person.post(address, body, **{KEY: str(uuid4())})) if answer.status_code not in (401, 403, 409)]

    for name, before, after, main in (
            ("a suspended company", lambda who: company_is(is_suspended=True), lambda: company_is(is_suspended=False), True),
            ("a company that is not active", lambda who: company_is(is_active=False), lambda: company_is(is_active=True), True),
            ("a company without its tick", lambda who: company_is(disabled_features=[]),
             lambda: company_is(disabled_features=with_phone_app([], True)), True),
            ("somebody whose right was taken away", lambda who: who.user.user_permissions.remove(right), lambda: None, True),
            ("somebody who has signed out", lambda who: who.client.logout(), lambda: None, True),
            ("everybody while the main switch is off", lambda who: None, lambda: None, False)):
        person = Person(company, *rights, in_app=True)
        chk(f"{kind}: open before: {name}", person.get("/sale/get-sale/", action="current", current_id=1).status_code == 200)
        before(person)
        with override_settings(MOBILE_APP_ENABLED=main):
            found = given(person)
        after()
        chk(f"{kind}: every address is shut to {name}", not found, (len(found), found[:5]))


if __name__ == "__main__":
    # So many questions in a minute would be refused, and this is not about how many.
    with mock.patch("financee.security._rate_limit_key", side_effect=lambda *_: uuid4().hex):
        twins_run(run, "the doors of the phone app")
