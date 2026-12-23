#!/usr/bin/env python3
"""A purchase saved in the phone app and the same purchase saved on the website (mobile/saving.py).

* the same answers, documents, stock, journal lines, balances and Team Activity, for each kind of company, with the
  shipping and the location of a bill where a company has them;
* one press of Save makes one entry, nobody's change is written over, and one person's saves are out of reach of
  everybody else (_mobile_twins.py);
* the app's Purchase screen is given what the website writes into its page.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_purchase_http.py [serial|quantity|mixed]
"""
import json
from uuid import uuid4

from _mobile_twins import (
    BANK, CABLE, CUSTOMER, GENERATED, PHONE, VENDOR, Paper, Person, alongside, chk, every_document, names_of, the_screen, twins_run,
    written)

BUY, OPEN = "/purchase/purchasing/", "/purchase/get-purchase/"
CARRIER = "TWIN CARRIER"


def purchase(lines, number=None, action="submit", date="2025-12-12", kind="credit", party=VENDOR, description="", **more):
    """What the website's purchase screen sends."""
    return {"purchase_id": number, "party_name": party, "purchase_date": date, "items": lines, "action": action,
            "description": description, "purchase_type": kind, **more}


def bought(twins):
    """A line as the page of such a company sends it: each serial with its comment."""
    def line(item, qty, price, *serials, comment="All Ok", **more):
        made = twins.line(item, qty, price, *serials, **more)
        if made.get("serials"):
            made["serials"] = [{"serial": serial, "comment": comment} for serial in made["serials"]]
        return made
    return line


def same_as_the_website(twins):
    line = bought(twins)

    def save(name, body, saved):
        return twins.save(name, BUY, body, reader=OPEN, number=body["purchase_id"], saved=saved)

    two = [line(PHONE, 2, 700, "BU-1", "BU-2", comment="Blue"), line(CABLE, 3, 50.25, "BC-1", "BC-2", "BC-3")]
    _, entry = save("a purchase on credit", purchase(two, description="by hand"), True)
    first = entry["id"]
    chk(f"{twins.kind}: the app is told the number", first == entry["document"]["purchase_invoice_id"], entry)
    _, entry = save("a cash purchase", purchase([line(PHONE, 1, 690, "BU-3")], kind="cash", party=""), True)
    cash = entry["id"]
    for name, body in (
            ("without a vendor", purchase(two, party="")),
            ("from a vendor that does not exist", purchase(two, party="NOBODY")),
            ("from the cash account", purchase(two, party="CASH PURCHASE")),
            ("without a line", purchase([])),
            ("on a day to come", purchase(two, date="2099-01-01")),
            ("without a real day", purchase(two, date="31-12-2025")),
            ("of an item that does not exist", purchase([line("NO SUCH ITEM", 1, 10, "BU-9")])),
            ("without a price", purchase([line(PHONE, 1, 0, "BU-9")])),
            ("without a quantity", purchase([line(PHONE, 0, 700)])),
            ("of a serial that is in stock", purchase([line(PHONE, 1, 700, "BU-1")])),
            ("of the same serial twice", purchase([line(PHONE, 2, 700, "BU-9", "BU-9")])),
            ("of a serial like those the system makes", purchase([line(PHONE, 1, 700, "AS-0000000009")]))):
        # A quantity company sends no serials, so its last three are ordinary bills; both sides must agree.
        save(f"a purchase {name}", body, None if twins.kind != "mixed" and ("serial" in name) else False)

    changed = [line(PHONE, 2, 710, "BU-2", "BU-4", comment="Blue"), line(CABLE, 2, 55, "BC-1", "BC-2")]
    save("lines and prices of a purchase changed", purchase(changed, first, date="2025-12-13"), True)
    save("only its description", purchase(changed, first, date="2025-12-13", description="other words"), True)
    save("only a comment", purchase([line(PHONE, 2, 710, "BU-2", "BU-4", comment="Red"), changed[1]], first,
                                    date="2025-12-13", description="other words"), True)
    save("a change that is refused", purchase([line(PHONE, 1, 710, "BU-3" if twins.kind != "quantity" else "x"),
                                               line("NO SUCH ITEM", 1, 5, "ZZ")], first), False)

    # A piece of it is sold: the purchase can then neither lose it nor be deleted.
    for twin in twins.both:
        twin.beforehand("/sale/sales/", {
            "sale_id": None, "party_name": CUSTOMER, "sale_date": "2025-12-14", "action": "submit", "description": "",
            "items": [twins.line(CABLE, 2, 90, "BC-1", "BC-2")], "sale_type": "credit"})
    save("a purchase without a piece that was sold", purchase([line(PHONE, 2, 710, "BU-2", "BU-4")], first), None)
    save("a purchase with a sold piece deleted", purchase([], first, "delete"), None)
    save("a purchase deleted", purchase([], cash, "delete"), True)


def with_shipping(twins):
    """Shipping entered on a bill, and who pays for it."""
    if twins.kind == "quantity":
        return
    line, kind = bought(twins), twins.kind
    for twin in twins.both:
        twin.t.add_party("Expense", name=CARRIER)
        twin.t.exec("SELECT set_landed_cost_settings(%s::jsonb, 'twins', 'disposable company')", [json.dumps({
            "attach_enabled": True, "bill_shipping_enabled": True, "shipping_party": CARRIER, "paid_from_kind": "cash"})])

    def save(name, body, saved):
        return twins.save(name, BUY, body, reader=OPEN, number=body["purchase_id"], saved=saved)

    def shipped(*rates, payer=None, number=None, action="submit", **more):
        lines = [line(PHONE, 2, 700, "SH-1", "SH-2", shipping=rates[0]), line(CABLE, 2, 50, "SC-1", "SC-2", shipping=rates[1])]
        return purchase(lines, number, action, shipping={"paid_from": payer}, **more)

    cash, vendor, bank = {"kind": "cash"}, {"kind": "vendor"}, {"kind": "party", "party": BANK}
    app, entry = save("a bill with shipping from cash", shipped("10.50", "0", payer=cash), None)
    if not entry:
        return chk(f"{kind}: a bill with shipping is saved", False, app)
    number = entry["id"]

    def saved():
        return twins.app.owner.get(f"/landed-cost/lookup/bill-shipping/{number}/").json()["saved"]
    chk(f"{kind}: its shipping is there", saved()["total"] == 21, saved())
    version = twins.app.owner.get(OPEN, action="current", current_id=number).headers["X-Financee-Go-Version"]
    save("its shipping owed to the vendor", shipped("10.50", "2", payer=vendor, number=number), True)
    now = twins.app.owner.get(OPEN, action="current", current_id=number).headers["X-Financee-Go-Version"]
    chk(f"{kind}: a change of its shipping alone gives it another version", now != version)
    save("its shipping from the bank", shipped("5", "2", payer=bank, number=number), True)
    without = shipped("5", "2", number=number)
    del without["shipping"]
    save("the bill sent without its shipping", without, False)
    save("a rate that is none", shipped("5.555", "2", payer=cash, number=number), False)
    save("its shipping taken off", shipped("0", "0", number=number), True)
    chk(f"{kind}: and it is gone", saved() is None, saved())
    save("shipping on it again", shipped("3", "3", payer=cash, number=number), True)
    save("the bill and its shipping deleted", purchase([], number, "delete"), True)


def at_a_location(twins):
    if twins.kind != "serial":
        return
    line = bought(twins)
    for twin in twins.both:
        twin.t.exec("SELECT set_stock_location_settings(%s::jsonb, 'twins', 'disposable company')",
                    [json.dumps({"enabled": True, "starting_location": "Main"})])
        twin.t.exec("SELECT save_stock_location('{\"name\": \"Second Shop\"}'::jsonb, %s)", [twin.t.user_id])

    def save(name, body, saved):
        return twins.save(name, BUY, body, reader=OPEN, number=body["purchase_id"], saved=saved)

    lines, second = [line(PHONE, 1, 700, "LO-1", shipping="0")], 2
    paid = {"shipping": {"paid_from": None}}
    app, entry = save("a bill at a location", purchase(lines, location_id=second, **paid), None)
    if not entry:
        return chk("serial: a bill at a location is saved", False, app)
    where = twins.app.owner.get(f"/stock-locations/lookup/bill/purchase/{entry['id']}/").json()["bill"]
    chk("serial: it is at that location", where["location"].upper() == "SECOND SHOP", where)
    version = entry["version"]
    _, entry = save("its location changed", purchase(lines, entry["id"], location_id=1, **paid), True)
    chk("serial: a change of its location alone gives it another version", entry["version"] != version)
    save("at a location there is not", purchase(lines, entry["id"], location_id=99, **paid), False)


def the_last_checks(twins):
    app, kind, line = twins.app.owner, twins.kind, bought(twins)
    if kind != "quantity":
        rivals = [Person(twins.app.company, in_app=True, superuser=True) for _ in range(3)]
        said = alongside(*[lambda one=one: one.post(BUY, purchase([line(PHONE, 1, 650, "RIVAL-1")]), key=str(uuid4())).json()
                           for one in rivals])
        chk(f"{kind}: three phones enter the same serial: one does", sum(bool(one.get("entry")) for one in said) == 1, said)
        before = twins.app.t.one("SELECT count(*) FROM purchaseinvoices")
        may_not_pay = Person(twins.app.company, "view_purchase", "create_purchase", in_app=True)
        refused = may_not_pay.post(BUY, purchase([line(PHONE, 1, 700, "SH-9", shipping="4")],
                                                 shipping={"paid_from": {"kind": "cash"}}), key=str(uuid4()))
        chk(f"{kind}: shipping from cash needs the right to pay, and nothing of the bill stays without it",
            not refused.json().get("success")
            and twins.app.t.one("SELECT count(*) FROM purchaseinvoices") == before, refused.content)
        # Asking about serials needs no key, on the way to a save that does.
        asked = app.post("/purchase/check-serials/", {"serials": ["RIVAL-1", "NEVER-1"], "purchase_id": None}).json()
        chk(f"{kind}: the app may ask about serials", asked["results"]["RIVAL-1"]["status"] == "in_stock"
            and asked["results"]["NEVER-1"]["status"] == "ok", asked)
    if kind != "serial":
        last = twins.app.t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices")
        answers = [app.get(OPEN, action="current", current_id=n).content for n in range(1, last + 1)]
        said = app.post(BUY, purchase([line(CABLE, 2, 50)]), key=str(uuid4()))
        chk(f"{kind}: no answer names a generated serial", b"entry" in said.content
            and not any(GENERATED.search(answer) for answer in [*answers, said.content]), said.content)

    def website(page):
        shipping, location = written(page, "bill-shipping-data"), written(page, "stock-location-bill-data")
        parties, items = names_of(twins.app.t)
        return {
            "parties": parties, "names": items,
            "items": (written(page, "auto-serial-items-data") or {}).get("items") or (
                [] if kind == "serial" else twins.app.t.one("SELECT auto_serial_stock_json()")),
            "shipping": shipping and {name: shipping[name] for name in ("shipping_party", "default", "banks", "can")},
            "location": location and {name: location[name] for name in ("screen", "locations", "default_id")},
            "allocates": "data-allocation-lookup" in page, "costs": "data-landed-cost-bill-panel" in page,
        }
    the_screen(twins, "purchase", BUY, "view_purchase", website, "purchases")


def run(twins):
    line = bought(twins)
    same_as_the_website(twins)
    with_shipping(twins)
    at_a_location(twins)
    every_document(twins, Paper(
        kind="purchase", path=BUY, reader=OPEN, right="purchase", number="purchase_invoice_id",
        count="SELECT count(*) FROM purchaseinvoices",
        new=lambda n: purchase([line(PHONE, 1, 600 + n, f"EV-{n}")]),
        changed=lambda n, number: purchase([line(PHONE, 1, 655, f"EV-{n}")], number),
        gone=lambda number: (BUY, purchase([], number, "delete"))))
    the_last_checks(twins)


if __name__ == "__main__":
    twins_run(run, "purchases in the phone app")
