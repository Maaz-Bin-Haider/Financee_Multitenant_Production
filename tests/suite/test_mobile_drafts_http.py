#!/usr/bin/env python3
"""Draft bills in the phone app, and the same on the website (mobile/saving.py).

A draft holds pieces for a customer; confirming it makes the sale; a confirmed draft return takes pieces of such a sale
back. Only a company that keeps every item by serial number has them.
* the same answers, reservations, sales, returns, books and Team Activity after every step and every refusal;
* one press of Save counts once, and what somebody else did to a draft meanwhile is not written over;
* the two other kinds of company are refused them in the app as on the website.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_drafts_http.py [serial|quantity|mixed]
"""
from uuid import uuid4

from _mobile_twins import CABLE, CUSTOMER, PHONE, VENDOR, Paper, Person, chk, every_document, the_screen, twins_run
from tenancy.features import with_phone_app

SAVE, GET, CONVERT = "/draft/save/", "/draft/get/", "/draft/convert/"
RETURN, RETURNED = "/draft/return/save/", "/draft/return/get/"


def draft(*lines, number=None, date="2025-12-10", party=CUSTOMER, description=""):
    return {"draft_invoice_id": number, "party_name": party, "draft_date": date, "description": description,
            "items": list(lines)}


def back(*serials, number=None, date="2025-12-20", party=CUSTOMER, description=""):
    return {"draft_return_id": number, "party_name": party, "return_date": date, "description": description,
            "serials": list(serials)}


def drafts(twins):
    line, app = twins.line, twins.app.owner

    def save(name, path, body, saved, reader=GET, asked="draft_invoice_id"):
        said, entry = twins.save(name, path, body, reader=reader, number=body.get(asked), saved=saved, asked=asked)
        return entry

    def confirm(number, *lines, date="2025-12-15"):
        return {"draft_invoice_id": number, "invoice_date": date, "items": list(lines)}

    first = save("a draft", SAVE, draft(line(PHONE, 3, 900, "DR-1", "DR-2", "DR-3"), line(CABLE, 2, None, "DC-1", "DC-2"),
                                        description="for the shop"), True)["id"]
    for name, body in (
            ("holding a piece of another one", draft(line(PHONE, 1, 900, "DR-1"))),
            ("of a piece that does not exist", draft(line(PHONE, 1, 900, "NOBODY"))),
            ("of a piece of another item", draft(line(CABLE, 1, 900, "DR-9"))),
            ("of one piece twice", draft(line(PHONE, 2, 900, "DR-9", "DR-9"))),
            ("of nothing", draft()), ("for nobody", draft(line(PHONE, 1, 1, "DR-9"), party="")),
            ("for a stranger", draft(line(PHONE, 1, 1, "DR-9"), party="NOBODY")),
            ("for a vendor", draft(line(PHONE, 1, 1, "DR-9"), party=VENDOR)),
            ("without a date", draft(line(PHONE, 1, 1, "DR-9"), date="")),
            ("on a day that does not exist", draft(line(PHONE, 1, 1, "DR-9"), date="2025-02-30")),
            ("for less than nothing", draft(line(PHONE, 1, -1, "DR-9")))):
        save(f"a draft {name}", SAVE, body, False)
    save("another day, customer's note and rate", SAVE, draft(
        line(PHONE, 2, 910, "DR-1", "DR-2"), line(PHONE, 1, 850, "DR-4"), line(CABLE, 2, None, "DC-1", "DC-2"),
        number=first, date="2025-12-11", description="changed"), True)

    for serial, name in (("DR-1", "held"), ("DR-9", "free"), ("NOBODY", "unknown"), ("", "empty")):
        said = [twin.owner.post("/draft/serial/lookup/", {"serial": serial}).json() for twin in twins.both]
        chk(f"serial: a piece that is {name} is told the same, without a key", said[0] == said[1], said)

    save("a piece released", "/draft/release/", {"draft_invoice_id": first, "serials": ["DR-4"]}, True)
    save("released again", "/draft/release/", {"draft_invoice_id": first, "serials": ["DR-4"]}, False)
    save("nothing released", "/draft/release/", {"draft_invoice_id": first, "serials": []}, False)

    save("confirmed without a rate", CONVERT, confirm(first, line(CABLE, 1, "", "DC-1")), False)
    save("confirmed for a piece it does not hold", CONVERT, confirm(first, line(PHONE, 1, 900, "DR-9")), False)
    save("confirmed without a piece", CONVERT, confirm(first), False)
    save("confirmed tomorrow", CONVERT, confirm(first, line(PHONE, 1, 900, "DR-1"), date="2099-01-01"), False)
    part = save("a part confirmed", CONVERT, confirm(first, line(PHONE, 1, 905.5, "DR-1"), line(CABLE, 1, 40, "DC-1")), True)
    chk("serial: the draft names the sale that was made of it", len(part["document"]["invoices"]) == 1
        and part["document"]["converted_units"] == 2, part)
    save("changed after a part was sold", SAVE, draft(line(PHONE, 1, 1, "DR-2"), number=first), False)
    save("deleted after a part was sold", "/draft/delete/", {"draft_invoice_id": first}, False)
    save("the rest confirmed", CONVERT, confirm(first, line(PHONE, 1, 900, "DR-2"), line(CABLE, 1, 95, "DC-2")), True)
    save("confirmed once more", CONVERT, confirm(first, line(PHONE, 1, 900, "DR-2")), False)

    second = save("another draft", SAVE, draft(line(PHONE, 2, 800, "DR-5", "DR-6")), True)["id"]
    save("cancelled", "/draft/cancel/", {"draft_invoice_id": second}, True)
    save("cancelled again", "/draft/cancel/", {"draft_invoice_id": second}, False)
    third = save("a third draft", SAVE, draft(line(PHONE, 1, 800, "DR-5")), True)["id"]
    save("deleted", "/draft/delete/", {"draft_invoice_id": third}, True)

    def give_back(name, path, body, saved):
        return save(name, path, body, saved, RETURNED, "draft_return_id")
    for serial in ("DR-1", "DR-9", "NOBODY", "DR-7"):
        said = [twin.owner.post("/draft/return/serial/lookup/", {"serial": serial}).json() for twin in twins.both]
        chk(f"serial: whether {serial} can come back is told the same", said[0] == said[1], said)
    returned = give_back("a return", RETURN, back("DR-1", "DC-1", description="broken"), True)["id"]
    give_back("a return changed", RETURN, back("DR-1", number=returned, date="2025-12-21"), True)
    for name, body in (("of a piece that was not sold", back("DR-9")), ("of nothing", back()), ("without a day", back("DR-2", date="")),
                       ("before the sale", back("DR-2", date="2025-12-01")), ("tomorrow", back("DR-2", date="2099-01-01")),
                       ("of somebody else", back("DR-2", party=VENDOR)), ("for nobody", back("DR-2", party=""))):
        give_back(f"a return {name}", RETURN, body, False)
    give_back("a return deleted", "/draft/return/delete/", {"draft_return_id": returned}, True)

    for path in ("/draft/summary/", "/draft/return/summary/", "/draft/pending/"):
        for days in ({}, {"start_date": "2025-12-01", "end_date": "2025-12-11"}):
            said = [twin.owner.post(path, days).content.decode().replace(twin.owner.user.username, "") for twin in twins.both]
            chk(f"serial: {path} lists the same {'for some days' if days else 'in all'}", said[0] == said[1] and "{" in said[1], said)
    chk("serial: an order the app has no key for is refused", app.post("/draft/save/", draft()).status_code == 400)


def papers(twins):
    line = twins.line
    for twin in twins.both:  # sold from a draft: what the returns below bring back
        held = twin.beforehand(SAVE, draft(line(PHONE, 8, 900, *(f"RP-{n}" for n in range(8))), date="2025-12-05"))
        twin.beforehand(CONVERT, {"draft_invoice_id": held["draft_invoice_id"], "invoice_date": "2025-12-06",
                                  "items": [line(PHONE, 8, 900, *(f"RP-{n}" for n in range(8)))]})
    every_document(twins, Paper(
        "draft", SAVE, GET, "SELECT count(*) FROM draftinvoices", "draft_invoice", "draft_invoice_id",
        new=lambda n: draft(line(PHONE, 1, "900.00", f"DP-{n}")),
        changed=lambda n, number: draft(line(PHONE, 1, "950.00", f"DP-{n}"), number=number, description="other"),
        gone=lambda number: ("/draft/delete/", {"draft_invoice_id": number}), asked="draft_invoice_id", within="draft"))
    every_document(twins, Paper(
        "draft_return", RETURN, RETURNED, "SELECT count(*) FROM draftreturns", "draft_return", "draft_return_id",
        new=lambda n: back(f"RP-{n}"),
        changed=lambda n, number: back(f"RP-{n}", number=number, description="other"),
        gone=lambda number: ("/draft/return/delete/", {"draft_return_id": number}),
        asked="draft_return_id", within="draft_return"))


def two_at_the_till(twins):
    """Two phones confirm the same draft: one sale."""
    app, t = twins.app.owner, twins.app.t
    number = app.post(SAVE, draft(twins.line(PHONE, 2, "900.00", "DR-10", "DR-11")), key=str(uuid4())).json()["entry"]
    sold = {"draft_invoice_id": number["id"], "invoice_date": "2025-12-15",
            "items": [twins.line(PHONE, 1, "900.00", "DR-10")]}
    before = t.one("SELECT count(*) FROM salesinvoices")
    one = app.post(CONVERT, sold, key=str(uuid4()), version=number["version"])
    chk("serial: the first confirms it", b'"entry"' in one.content, one.content)
    two = app.post(CONVERT, {**sold, "items": [twins.line(PHONE, 1, "900.00", "DR-11")]}, key=str(uuid4()),
                   version=number["version"])
    chk("serial: the second is told that it was changed", two.status_code == 409 and two.json()["status"] == "stale", two.content)
    chk("serial: and one sale was made", t.one("SELECT count(*) FROM salesinvoices") == before + 1)

    holder = Person(twins.app.company, "view_draft_invoice", "create_draft_invoice", in_app=True)
    seen = holder.get(GET, draft_invoice_id=number["id"])
    said = holder.post(CONVERT, {**sold, "items": [twins.line(PHONE, 1, "900.00", "DR-11")]}, key=str(uuid4()),
                       version=seen.headers["X-Financee-Go-Version"])
    chk("serial: who may only hold pieces cannot sell them", said.status_code == 403 and b'"entry"' not in said.content,
        said.content)


def run(twins):
    if twins.kind != "serial":
        for twin in twins.both:  # as every new company starts
            type(twin.company).objects.filter(pk=twin.company.pk).update(
                disabled_features=with_phone_app(["draft_invoices"], True))
        for path, body in ((SAVE, draft(twins.line(PHONE, 1, 900, "DR-1"))), (RETURN, back("DR-1")), ("/draft/summary/", {})):
            said = [twin.owner.post(path, body, **({"key": str(uuid4())} if twin.in_app else {})) for twin in twins.both]
            chk(f"{twins.kind}: {path} is refused in the app as on the website",
                said[0].status_code == said[1].status_code >= 400 and said[0].json() == said[1].json(),
                [one.content for one in said])
        for name in ("draft", "confirm", "draft_return"):
            chk(f"{twins.kind}: and the app has no page for it",
                twins.app.owner.get(f"/mobile/api/screen/{name}/").status_code == 403)
        return
    line = twins.line
    twins.buy(line(PHONE, 28, 700, *(f"DR-{n}" for n in range(1, 13)), *(f"DP-{n}" for n in range(8)), *(f"RP-{n}" for n in range(8))),
              line(CABLE, 4, 50, "DC-1", "DC-2", "DC-3", "DC-4"))
    chosen = twins.app.t.one("SELECT json_agg(party_name ORDER BY party_name) FROM parties "
                             "WHERE party_type IN ('Customer', 'Both') AND NOT COALESCE(is_cash, false)")
    drafts(twins)
    the_screen(twins, "draft", "/draft/", "view_draft_invoice", lambda page: {"parties": chosen, "places": False},
               "draft_invoices.drafts")
    papers(twins)
    two_at_the_till(twins)


if __name__ == "__main__":
    twins_run(run, "draft bills in the phone app")
