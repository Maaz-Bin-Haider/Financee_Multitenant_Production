#!/usr/bin/env python3
"""A receipt, a payment or a contra entry saved in the phone app, and the same saved on the website (mobile/saving.py).

These three screens send a form and are answered with a page. The app is told the same in words:
* the same messages, entries, journal lines, balances and Team Activity, for one amount and for several in one save,
  and for the corrections and refusals of both;
* one press of Save makes one entry, nobody's change is written over, and one person's saves are out of reach of
  everybody else (_mobile_twins.py);
* the app's screens are given what the website writes into its pages.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_vouchers_http.py [serial|quantity|mixed]
"""
from dataclasses import dataclass
from uuid import uuid4

from _mobile_twins import (
    BANK, CUSTOMER, VENDOR, Form, Paper, Person, chk, every_document, names_of, the_screen, twins_run)

DAY = "2025-12-05"


@dataclass(frozen=True)
class Voucher:
    kind: str
    app: str
    right: str
    table: str
    switch: str

    @property
    def path(self):
        return f"/{self.app}/{self.kind}/"

    @property
    def reader(self):
        return f"{self.path}get/"

    @property
    def number(self):
        return f"{self.kind}_id"

    def sides(self, *names):
        """The party, or the two of a contra entry."""
        if self.kind != "contra":
            return {"search_name": names[0] if names else CUSTOMER}
        return dict(zip(("from_search_name", "to_search_name"), names if len(names) == 2 else (names or (CUSTOMER,)) + (VENDOR,)))

    def one(self, amount="1250.50", *names, note="", number="", day=DAY):
        """One amount, as the page's form sends it."""
        return Form({"action": "submit", "current_id": number, **self.sides(*names), f"{self.kind}_date": day,
                     "amount": amount, "description": note, "method": "Cash"})

    def several(self, *lines, names=(), number="", version="", day=DAY):
        """Several: (number of a saved one or "", amount, note) of each."""
        return Form({"action": "submit", "current_id": number, **self.sides(*names), f"{self.kind}_date": day,
                     "group_version": version, "line_id": [str(line[0]) for line in lines],
                     "line_amount": [line[1] for line in lines], "line_note": [line[2] for line in lines]})


VOUCHERS = (Voucher("receipt", "receipts", "receipt", "receipts", "receipts"),
            Voucher("payment", "payments", "payment", "payments", "payments"),
            Voucher("contra", "contra", "contra_entry", "contra_entries", "contra"))


def group_of(person, voucher, number):
    return person.get(f"{voucher.path}group/", current_id=number).json()["group"]


def one_amount(twins, voucher):
    kind, app = f"{twins.kind}, {voucher.kind}", twins.app.owner

    def save(name, body, saved, number=None):
        return twins.save(f"{voucher.kind}: {name}", voucher.path, body, reader=voucher.reader, number=number, saved=saved)

    said, entry = save("an amount with a note of two lines", voucher.one(note="cash at the shop\r\nO'Brien & \"Sons\" <b>"), True)
    chk(f"{kind}: the app is told in the website's words", "1250.5" in said["message"], said)
    first = entry["id"]
    chk(f"{kind}: and shown the entry", entry["document"][voucher.number] == first and
        entry["document"]["description"].startswith("cash at the shop\r\n"), entry)
    _, entry = save("another one", voucher.one("0.01"), True)
    second = entry["id"]
    for name, body in (
            ("without a party", voucher.one("5", "", "")),
            ("of a party that does not exist", voucher.one("5", "NOBODY", VENDOR)),
            ("of nothing", voucher.one("0")), ("of less than nothing", voucher.one("-5")),
            ("of no number", voucher.one("five")), ("of an empty amount", voucher.one("")),
            ("too large to keep", voucher.one("99999999999999")),
            ("on a day to come", voucher.one("5", day="2099-01-01")),
            ("on no day", voucher.one("5", day="")), ("long ago", voucher.one("5", day="0202-01-01"))):
        save(name, body, False)
    if voucher.kind == "contra":
        save("from a party to itself", voucher.one("5", CUSTOMER, CUSTOMER), False)
    save("corrected", voucher.one("999.99", BANK, note="corrected", number=first, day="2025-12-06"), True, first)
    save("corrected to nothing", voucher.one("0", number=first), False, first)
    save("deleted", Form({"action": "delete", "current_id": second}), True, second)
    # As the website's list says it: in lower case it is the same party.
    save("of a party typed in small letters", voucher.one("7", CUSTOMER.lower()), True)


def several_amounts(twins, voucher):
    kind, app = f"{twins.kind}, {voucher.kind}", twins.app.owner

    def save(name, body, saved, number=None):
        return twins.save(f"{voucher.kind}: {name}", voucher.path, body, reader=voucher.reader, number=number, saved=saved)

    def now(number):
        both = [group_of(twin.owner, voucher, number) for twin in twins.both]
        chk(f"{kind}: the same ones stand together in both", both[0] == both[1], both)
        return both[1]

    _, entry = save("three in one save", voucher.several(("", "100", "a"), ("", "200.25", ""), ("", "0.5", "c\r\nd")), True)
    group = now(entry["id"])
    chk(f"{kind}: the app is told one of them, and the others stand with it",
        group["count"] == 3 and entry["id"] in [one["entry_id"] for one in group["entries"]], (entry, group))
    for name, body in (
            ("several, one of nothing", voucher.several(("", "100", ""), ("", "0", "b"))),
            ("several, one without an amount", voucher.several(("", "100", ""), ("", "", "b"))),
            ("several, all empty", voucher.several(("", "", ""), ("", "", ""))),
            ("more than twenty", voucher.several(*[("", str(n), "") for n in range(1, 22)])),
            ("several without a party", voucher.several(("", "1", ""), ("", "2", ""), names=("", ""))),
            ("several on a day to come", voucher.several(("", "1", ""), ("", "2", ""), day="2099-01-01"))):
        save(name, body, False)
    a, b, c = (one["entry_id"] for one in group["entries"])
    said, entry = save("one corrected, one taken out and one added", voucher.several(
        (b, "250", "more"), (c, "0.5", "c\r\nd"), ("", "42", "new"), names=(BANK,), number=a, version=group["version"],
        day="2025-12-07"), True, a)
    chk(f"{kind}: the open one was taken out, so the app is shown the first that stayed", entry["id"] == b, (a, b, entry))
    changed = now(b)
    chk(f"{kind}: three stand together again", changed["count"] == 3 and changed["total"] == "292.5", changed)
    save("a change made from an old screen", voucher.several((b, "1", ""), number=b, version=group["version"]), False, b)
    save("all of them deleted from an old screen",
         Form({"action": "delete_group", "current_id": b, "group_version": group["version"]}), False, b)
    # One corrected by itself on another day leaves the others.
    save("one of them corrected alone", voucher.one("250", BANK, number=b, day="2025-12-08"), True, b)
    chk(f"{kind}: which leaves the others", now(b) is None and now(c)["count"] == 2)
    left = now(c)
    save("the others deleted", Form({"action": "delete_group", "current_id": c, "group_version": left["version"]}), True, c)


def who_may(twins, voucher):
    """Only somebody who may delete takes one out, and only somebody who may make one adds one."""
    kind, app = f"{twins.kind}, {voucher.kind}", twins.app.owner
    entry = app.post(voucher.path, voucher.several(("", "10", ""), ("", "20", "")), key=str(uuid4())).json()["entry"]
    group = group_of(app, voucher, entry["id"])
    x, y = (one["entry_id"] for one in group["entries"])
    hand = Person(twins.app.company, f"view_{voucher.right}", f"update_{voucher.right}", in_app=True)
    version = app.get(voucher.reader, action="current", current_id=x).headers["X-Financee-Go-Version"]
    for name, lines, allowed in (("take one out", [(x, "10", "")], False),
                                 ("add one", [(x, "10", ""), (y, "20", ""), ("", "5", "")], False),
                                 ("correct them", [(x, "11", ""), (y, "20", "")], True)):
        said = hand.post(voucher.path, voucher.several(*lines, number=x, version=group["version"]), key=str(uuid4()),
                         version=version)
        chk(f"{kind}: who may only correct {'can' if allowed else 'cannot'} {name}", (b'"entry"' in said.content) == allowed,
            said.content)


def the_pages(twins, voucher):
    kind, t = f"{twins.kind}, {voucher.kind}", twins.app.t

    def website(page):
        return {"parties": names_of(t)[0], "allocates": "data-allocation-lookup" in page,
                "attaches": "data-landed-cost-lookup" in page}
    the_screen(twins, voucher.kind, voucher.path, f"view_{voucher.right}", website, voucher.switch)


def the_last_ones(twins, voucher):
    kind = f"{twins.kind}, {voucher.kind}"
    history = {"receipt": "get-old-receipts", "payment": "get-old-payments", "contra": "get-old-contras"}[voucher.kind]
    said = [twin.owner.get(f"/{voucher.app}/{history}/") for twin in twins.both]
    chk(f"{kind}: the app is given the same last ones", len(said[1].json()) > 2 and
        [row[voucher.number] for row in said[0].json()] == [row[voucher.number] for row in said[1].json()], said[1].content)


def run(twins):
    for voucher in VOUCHERS:
        one_amount(twins, voucher)
        several_amounts(twins, voucher)
        the_last_ones(twins, voucher)
    for voucher in VOUCHERS:
        who_may(twins, voucher)
        every_document(twins, Paper(
            kind=voucher.kind, path=voucher.path, reader=voucher.reader, right=voucher.right, number=voucher.number,
            count=f"SELECT count(*) FROM {voucher.table}",
            new=lambda n: voucher.one(str(100 + n), note=f"No. {n}"),
            changed=lambda n, number: voucher.one(str(500 + n), note="changed", number=number),
            gone=lambda number: (voucher.path, Form({"action": "delete", "current_id": number}))))
        the_pages(twins, voucher)
    if twins.kind != "quantity":
        for twin in twins.both:
            twin.t.exec("SELECT set_invoice_allocations_enabled(true, 'twins', 'disposable company')")
    for twin in twins.both:
        twin.t.exec("SELECT set_landed_cost_settings('{\"attach_enabled\": true}'::jsonb, 'twins', 'disposable company')")
    for voucher in VOUCHERS:
        the_pages(twins, voucher)


if __name__ == "__main__":
    twins_run(run, "receipts, payments and contra entries in the phone app")
