#!/usr/bin/env python3
"""Opening stock entered in the phone app and the same entered on the website (mobile/saving.py).

* the same answers, documents, stock, journal lines, balances and Team Activity, for each kind of company;
* one press of Save makes one entry, and one person's saves are out of reach of everybody else (_mobile_twins.py);
* moving the opening balance to the owner's capital happens once, also from two phones at once;
* the app's screen is given what the website writes into its page.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_opening_stock_http.py [serial|quantity|mixed]
"""
import json
from uuid import uuid4

from _mobile_twins import (
    CABLE, CUSTOMER, GENERATED, PHONE, VENDOR, Paper, Person, alongside, chk, every_document, names_of, the_screen, twins_run,
    written)

PAGE, API = "/opening-stock/", "/opening-stock/api/"
CREATE, DETAILS, DELETE, MOVE = f"{API}create/", f"{API}details/", f"{API}delete/", f"{API}reclassify/"


def run(twins):
    kind, app = twins.kind, twins.app.owner

    def line(item, qty, cost, *serials, comment=""):
        made = twins.line(item, qty, cost, *serials)
        if made.get("serials"):
            made["serials"] = [{"serial": serial, "comment": comment} for serial in made["serials"]]
        if kind != "quantity" and made["serials"]:
            del made["qty"]  # the page counts the serials
        return made

    def load(lines, date="2025-06-30", vendor=None, **more):
        return {"as_of_date": date, "vendor_name": vendor, "items": lines, **more}

    def save(name, body, saved, path=CREATE, number=None):
        return twins.save(name, path, body, reader=DETAILS, number=number, saved=saved, asked="id")

    two = [line(PHONE, 2, 500, "OP-1", "OP-2", comment="Blue"), line(CABLE, 3, 20.5, "OC-1", "OC-2", "OC-3")]
    _, entry = save("opening stock", load(two, vendor=VENDOR), True)
    first = entry["id"]
    chk(f"{kind}: the app is told its number", entry["document"]["opening_stock_id"] == first, entry)
    _, entry = save("a load with a piece at no cost", load([line(PHONE, 1, 0, "OP-3"), line(CABLE, 1, 5, "OC-4")]), True)
    free = entry["id"]
    for name, body in (
            ("without an item", load([])),
            ("at no cost at all", load([line(PHONE, 1, 0, "OP-9")])),
            ("on a day to come", load(two, date="2099-01-01")),
            ("of an item that does not exist", load([line("NO SUCH ITEM", 1, 5, "OP-9")])),
            ("at a cost below zero", load([line(PHONE, 1, -5, "OP-9")])),
            ("from a vendor that does not exist", load([line(PHONE, 1, 5, "OP-8")], vendor="NOBODY")),
            ("of a serial that is in stock", load([line(PHONE, 1, 5, "OP-1")])),
            ("of a serial like those the system makes", load([line(PHONE, 1, 5, "AS-0000000009")]))):
        save(f"opening stock {name}", body, None if "serial" in name or "vendor" in name else False)
    version = app.get(DETAILS, id=first).headers["X-Financee-Go-Version"]
    for twin in twins.both:
        twin.beforehand("/sale/sales/", {
            "sale_id": None, "party_name": CUSTOMER, "sale_date": "2025-12-14", "action": "submit", "description": "",
            "items": [twins.line(CABLE, 1, 90, "OC-1")], "sale_type": "credit"})
    now = app.get(DETAILS, id=first)
    chk(f"{kind}: a sale of one of its pieces does not make it another document",
        now.headers["X-Financee-Go-Version"] == version, now.content)
    save("a load with a sold piece deleted", {"id": first}, False, DELETE, first)
    save("a load deleted", {"id": free}, True, DELETE, free)

    if kind == "serial":
        for twin in twins.both:
            twin.t.exec("SELECT set_stock_location_settings(%s::jsonb, 'twins', 'disposable company')",
                        [json.dumps({"enabled": True, "starting_location": "Main"})])
            twin.t.exec("SELECT save_stock_location('{\"name\": \"Second Shop\"}'::jsonb, %s)", [twin.t.user_id])
        _, entry = save("a load at a location", load([line(PHONE, 1, 5, "OL-1")], location_id=2), True)
        address = f"/stock-locations/opening-stock/{entry['id']}/location/"
        said = [twin.owner.post(address, {"location_id": 1}) for twin in twins.both]
        chk("serial: its location is corrected without a key", said[0].json() == said[1].json() and said[1].json()["ok"],
            said[1].content)
        twins.same_books("the location of a load corrected")
        now = app.get(DETAILS, id=entry["id"]).headers["X-Financee-Go-Version"]
        chk("serial: which gives it another version", now != entry["version"])

    status = [twin.owner.get(f"{API}obe-status/").json() for twin in twins.both]
    chk(f"{kind}: the same opening balance waits in both", status[0] == status[1] and status[1]["needs_reclass"], status)
    said = [twin.owner.post(MOVE, {}, key=str(uuid4()) if twin.in_app else None).json() for twin in twins.both]
    entry = said[1].pop("entry", None)
    chk(f"{kind}: it is moved to the owner's capital in both", said[0] == said[1] and said[1]["status"] == "success", said)
    chk(f"{kind}: there is no document to open", entry and entry["id"] == said[1]["journal_id"] and entry["document"] is None,
        entry)
    twins.same_books("the opening balance moved")
    before = twins.app.t.one("SELECT count(*) FROM journalentries")
    again = app.post(MOVE, {}, key=str(uuid4())).json()
    chk(f"{kind}: once more there is nothing to move", again["status"] == "noop" and "entry" not in again
        and twins.app.t.one("SELECT count(*) FROM journalentries") == before, again)

    every_document(twins, Paper(
        kind="opening_stock", path=CREATE, reader=DETAILS, right="opening_stock", number="opening_stock_id", asked="id",
        count="SELECT count(*) FROM purchaseinvoices",
        new=lambda n: load([line(PHONE, 1, 100 + n, f"EO-{n}")]), changed=None, gone=lambda number: (DELETE, {"id": number})))

    # Two phones, the same balance: the second finds nothing left.
    phones = [Person(twins.app.company, in_app=True, superuser=True) for _ in range(3)]
    keys = [str(uuid4()) for _ in phones]
    said = alongside(*[lambda one=one, key=key: one.post(MOVE, {}, key=key).json() for one, key in zip(phones, keys)])
    chk(f"{kind}: three phones move the balance: one does", sorted(one["status"] for one in said) == ["noop", "noop", "success"],
        said)
    left = app.get(f"{API}obe-status/").json()
    chk(f"{kind}: and nothing is left there", not left["needs_reclass"] and float(left["obe_equity_amount"]) == 0, left)
    winner = next(n for n, one in enumerate(said) if one["status"] == "success")
    told = phones[winner].settle("opening_balance", keys[winner]).json()
    chk(f"{kind}: asked after a lost answer, the server knows it was moved",
        told.get("saved") is True and told["entry"]["id"] == said[winner]["journal_id"], told)
    no_right = Person(twins.app.company, "view_opening_stock", in_app=True).post(MOVE, {}, key=str(uuid4()))
    chk(f"{kind}: who may only look cannot move it", no_right.status_code == 403, no_right.content)

    if kind != "quantity":
        asked = app.post(f"{API}check-serials/", {"serials": ["OP-1", "NEVER-1"]}).json()
        chk(f"{kind}: the app may ask about serials", asked["results"]["NEVER-1"]["status"] == "ok"
            and asked["results"]["OP-1"]["status"] == "in_stock", asked)
    if kind != "serial":
        answers = [app.get(DETAILS, id=row["opening_stock_id"]).content for row in app.get(f"{API}list/").json()]
        chk(f"{kind}: no answer names a generated serial", answers and not any(map(GENERATED.search, answers)))

    def website(page):
        parties, items = names_of(twins.app.t)
        location = written(page, "stock-location-bill-data")
        return {
            "parties": parties, "names": items,
            "items": (written(page, "auto-serial-items-data") or {}).get("items") or (
                [] if kind == "serial" else twins.app.t.one("SELECT auto_serial_stock_json()")),
            "location": location and {name: location[name] for name in ("screen", "locations", "default_id")},
        }
    the_screen(twins, "opening_stock", PAGE, "view_opening_stock", website, "opening_stock")


if __name__ == "__main__":
    twins_run(run, "opening stock in the phone app")
