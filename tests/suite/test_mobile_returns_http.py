#!/usr/bin/env python3
"""A return saved in the phone app and the same return saved on the website (mobile/saving.py).

Customer returns and returns to a vendor, on credit, for cash and with a bank refund, in each kind of company:
* the same answers, documents, stock, journal lines, balances and Team Activity, and the date typed on the screen;
* one press of Save makes one entry, nobody's change is written over, and one person's saves are out of reach of
  everybody else (_mobile_twins.py);
* what the screens only ask (what can come back, which refund, which payments are released) needs no key and saves
  nothing.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_returns_http.py [serial|quantity|mixed]
"""
import json
from uuid import uuid4

from _mobile_twins import (
    BANK, CABLE, CUSTOMER, GENERATED, PHONE, VENDOR, Paper, Person, alongside, chk, every_document, names_of, the_screen,
    twins_run)

SALES, SALES_OPEN = "/saleReturn/create-sale-return/", "/saleReturn/get-sale-return/"
BILLS, BILLS_OPEN = "/purchaseReturn/create-purchase-return/", "/purchaseReturn/get-purchase-return/"
COUNT = {"sale": "SELECT count(*) FROM salesreturns", "purchase": "SELECT count(*) FROM purchasereturns"}


class Returns:
    """Makes the returns of one side as the website's screen of such a company sends them."""

    def __init__(self, twins, side):
        self.twins, self.side = twins, side
        self.path, self.reader = (SALES, SALES_OPEN) if side == "sale" else (BILLS, BILLS_OPEN)
        self.document = "invoice_id" if side == "sale" else "bill_id"
        self.party, self.cash = (CUSTOMER, "Cash Sale") if side == "sale" else (VENDOR, "Cash Purchase")
        self.number = "sales_return_id" if side == "sale" else "purchase_return_id"

    def body(self, *serials, cables=None, phones=None, number="", action="submit", date="2025-12-20", party=None,
             description="", **more):
        """``cables`` and ``phones`` are (document, quantity) of a line by quantity. A company that keeps both kinds
        has only the cables by quantity, and no serials of them."""
        mixed = self.twins.kind == "mixed"
        sent = {"return_id": number, "party_name": self.party if party is None else party, "return_date": date,
                "action": action, "description": description, **more}
        lines = [{self.document: document, "item_name": item, "qty": qty}
                 for item, of in ((PHONE, None if mixed else phones), (CABLE, cables)) if of for document, qty in [of]]
        if self.twins.kind == "quantity":
            sent["lines"] = lines
        else:
            sent["serials"] = [serial for serial in serials if not (mixed and serial.startswith("RC"))]
            if mixed and lines:
                sent["lines"] = lines
        return sent

    def save(self, name, body, saved):
        return self.twins.save(f"{name} ({self.side})", self.path, body, reader=self.reader,
                               number=body["return_id"] or None, saved=saved)


def stock_and_sales(twins):
    """The same bills and sales in both companies. What each piece is, by its number."""
    line = twins.line
    twins.buy(line(PHONE, 12, 700, *(f"RT-{n}" for n in range(1, 13))),
              line(CABLE, 12, 50, *(f"RC-{n}" for n in range(1, 13))))
    sold = {}
    for name, lines, kind, party in (
            ("credit", [line(PHONE, 4, 900, "RT-1", "RT-2", "RT-3", "RT-4"), line(CABLE, 4, 90, "RC-1", "RC-2", "RC-3", "RC-4")],
             "credit", CUSTOMER),
            ("cash", [line(PHONE, 2, 910, "RT-5", "RT-6"), line(CABLE, 2, 95, "RC-5", "RC-6")], "cash", "")):
        for twin in twins.both:
            said = twin.beforehand("/sale/sales/", {
                "sale_id": None, "party_name": party, "sale_date": "2025-12-10", "items": lines, "action": "submit",
                "description": "", "sale_type": kind})
        sold[name] = said["sale_id"]
    return sold


def from_a_customer(twins, sold):
    back, kind = Returns(twins, "sale"), twins.kind
    credit, cash = sold["credit"], sold["cash"]
    asked = [twin.owner.post(SALES, {"action": "returnable", "party_name": CUSTOMER, "return_id": ""}) for twin in twins.both]
    if kind != "serial":
        chk(f"{kind}: what can come back is asked without a key", asked[0].json() == asked[1].json()
            and asked[1].json()["lines"][0]["returnable"], asked[1].content)
    _, entry = back.save("a return", back.body("RT-1", "RC-1", phones=(credit, 1), cables=(credit, 1), description="scratched"),
                         True)
    first = entry["id"]
    chk(f"{kind}: the app is told its number and its day",
        entry["document"]["sales_return_id"] == first and entry["document"]["return_date"] == "2025-12-20", entry)
    whole = dict(phones=(credit, 1))
    for name, body in (
            ("without a customer", back.body("RT-2", **whole, party="")),
            ("from a customer that does not exist", back.body("RT-2", **whole, party="NOBODY")),
            ("from somebody else", back.body("RT-2", **whole, party=VENDOR)),
            ("of nothing", back.body()),
            ("on a day to come", back.body("RT-2", **whole, date="2099-01-01")),
            ("without a real day", back.body("RT-2", **whole, date="soon")),
            ("from before the sale", back.body("RT-2", **whole, date="2025-12-05")),
            ("of what is in stock", back.body("RT-12", phones=(credit, 90))),
            ("of what came back already", back.body("RT-1", phones=(credit, 4))),
            ("of a serial nobody knows", back.body("NEVER", phones=(99, 1)))):
        # The page never sends an empty one; the server of a serial company would take it.
        back.save(f"a return {name}", body, None if name == "of nothing" else False)
    changed = dict(phones=(credit, 2), cables=(credit, 1), number=first, date="2025-12-21")
    back.save("another piece on it", back.body("RT-1", "RT-2", "RC-1", **changed), True)
    back.save("only its description", back.body("RT-1", "RT-2", "RC-1", **changed, description="by hand"), True)
    back.save("its customer changed", back.body("RT-1", "RT-2", "RC-1", **changed, party=VENDOR), False)
    back.save("one piece fewer", back.body("RT-1", phones=(credit, 1), number=first, date="2025-12-21"), True)
    _, entry = back.save("a cash return", back.body("RT-5", phones=(cash, 1), party="Cash Sale"), True)
    back.save("a cash return deleted", back.body(number=entry["id"], action="delete", party="Cash Sale"), True)
    if kind != "quantity":
        refund_through_the_bank(twins, back)

    # A piece that came back is sold again: its return stands under that sale.
    for twin in twins.both:
        twin.beforehand("/sale/sales/", {
            "sale_id": None, "party_name": CUSTOMER, "sale_date": "2025-12-22", "action": "submit", "description": "",
            "items": [twins.line(PHONE, 1, 930, "RT-1")], "sale_type": "credit"})
    back.save("a return whose piece was sold again, changed",
              back.body("RT-2", phones=(credit, 2), number=first, date="2025-12-21"), None)
    back.save("a return whose piece was sold again, deleted", back.body(number=first, action="delete"), None)


def refund_through_the_bank(twins, back):
    """A cash sale paid partly through the bank is paid back the same way, after a look at how much."""
    kind, bodies, numbers = twins.kind, [], []
    for twin in twins.both:
        twin.t.exec("INSERT INTO walk_in_payment_settings VALUES (true,true) ON CONFLICT (singleton) DO UPDATE SET enabled = true")
        key = twin.t.one("SELECT bank_key FROM walk_in_payment_banks() WHERE bank_name = %s", [BANK])
        numbers.append(twin.beforehand("/sale/sales/", {
            "sale_id": None, "party_name": "", "sale_date": "2025-12-11", "items": [twins.line(PHONE, 1, 1000, "RT-7")],
            "action": "submit", "description": "", "sale_type": "cash", "walk_in_payment": {
                "request_key": str(uuid4()), "cash": "400", "bank": "600", "reference": "R-1", "confirmed": True,
                "bank_key": key}})["sale_id"])
        ask = {"action": "refund_preview", "serials": ["RT-7"], "return_date": "2025-12-20"}
        before = twin.t.one("SELECT count(*) FROM mobile_requests")
        refund = twin.owner.post(SALES, ask).json()["refund"]
        bodies.append((refund, before == twin.t.one("SELECT count(*) FROM mobile_requests")))
    chk(f"{kind}: the refund is asked without a key, and nothing is saved by it",
        bodies[0] == bodies[1] and bodies[1][1] and numbers[0] == numbers[1], bodies)
    refund = bodies[1][0]
    chk(f"{kind}: part cash, part bank", (float(refund["cash"]), float(refund["bank"])) == (400, 600), refund)
    paid = {"sale_id": refund["sale_id"], "cash": refund["cash"], "bank": refund["bank"], "bank_sent": True, "reference": "B-7"}
    back.save("a refund not sent yet", back.body("RT-7", party="Cash Sale", walk_in_refund={**paid, "bank_sent": False}), False)
    app, _ = back.save("a refund that is no longer right",
                       back.body("RT-7", party="Cash Sale", walk_in_refund={**paid, "cash": 1, "bank": 999}), False)
    chk(f"{kind}: the app is told to look again", app.get("refresh_refund") is True, app)
    _, entry = back.save("a cash return with a bank refund", back.body("RT-7", party="Cash Sale", walk_in_refund=paid), True)
    chk(f"{kind}: how it was paid back is on it", len(entry["document"]["walk_in_refunds"]) == 2, entry)
    note = {"action": "save_payment_note", "return_id": entry["id"], "description": "sent in the morning"}
    back.save("only its note", note, True)
    back.save("anything else of it", back.body("RT-6", party="Cash Sale", number=entry["id"]), False)
    back.save("a return with a bank refund deleted", back.body(number=entry["id"], action="delete", party="Cash Sale"), False)


def to_a_vendor(twins):
    back, kind = Returns(twins, "purchase"), twins.kind
    bill = 1
    _, entry = back.save("a return", back.body("RT-9", "RC-9", phones=(bill, 1), cables=(bill, 1), description="broken"), True)
    first = entry["id"]
    chk(f"{kind}: the app is told its number and its day (purchase)",
        entry["document"]["purchase_return_id"] == first and entry["document"]["return_date"] == "2025-12-20", entry)
    whole = dict(phones=(bill, 1))
    for name, body in (
            ("without a vendor", back.body("RT-10", **whole, party="")),
            ("to a vendor that does not exist", back.body("RT-10", **whole, party="NOBODY")),
            ("to somebody else", back.body("RT-10", **whole, party=CUSTOMER)),
            ("of nothing", back.body()),
            ("on a day to come", back.body("RT-10", **whole, date="2099-01-01")),
            ("from before the purchase", back.body("RT-10", **whole, date="2025-11-05")),
            ("of what was sold", back.body("RT-3", phones=(bill, 90))),
            ("of what went back already", back.body("RT-9", phones=(bill, 91))),
            ("of a serial nobody knows", back.body("NEVER", phones=(99, 1)))):
        back.save(f"a return {name}", body, None if name == "of nothing" else False)
    changed = dict(phones=(bill, 2), cables=(bill, 1), number=first, date="2025-12-21")
    back.save("another piece on it", back.body("RT-9", "RT-10", "RC-9", **changed), True)
    back.save("only its description", back.body("RT-9", "RT-10", "RC-9", **changed, description="by hand"), True)
    back.save("its vendor changed", back.body("RT-9", "RT-10", "RC-9", **changed, party=CUSTOMER), False)
    back.save("a return deleted", back.body(number=first, action="delete"), True)


def every_return(twins):
    """Bought and sold for this, so that any of them can come back or go back."""
    line, kind = twins.line, twins.kind
    twins.buy(line(PHONE, 9, 700, *(f"ES-{n}" for n in range(1, 10))), date="2025-12-02")
    twins.buy(line(PHONE, 9, 700, *(f"EP-{n}" for n in range(1, 10))), date="2025-12-03")
    for twin in twins.both:
        # A quantity company sells its oldest pieces first; what is left over from before goes with them.
        said = twin.beforehand("/sale/sales/", {
            "sale_id": None, "party_name": CUSTOMER, "sale_date": "2025-12-11", "action": "submit", "description": "",
            "items": [line(PHONE, 9, 900, *(f"ES-{n}" for n in range(1, 10)))], "sale_type": "credit"})
    sale = said["sale_id"]
    bill = twins.app.t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices")
    for side, document, tag in (("sale", sale, "ES"), ("purchase", bill, "EP")):
        back = Returns(twins, side)
        # By quantity the pieces have no names: two returns differ in their description.
        every_document(twins, Paper(
            kind=f"{side}_return", path=back.path, reader=back.reader, right=f"{side}_return", number=back.number,
            count=COUNT[side],
            new=lambda n, back=back, tag=tag, document=document: back.body(
                f"{tag}-{n}", phones=(document, 1), description=f"number {n}"),
            changed=lambda n, number, back=back, tag=tag, document=document: back.body(
                f"{tag}-{n}", phones=(document, 1), number=number, description="changed"),
            gone=lambda number, back=back: (back.path, back.body(number=number, action="delete"))))
        if kind != "quantity":
            piece = twins.app.t.one(
                "SELECT serial_number FROM purchaseunits WHERE in_stock = %s AND serial_number LIKE %s ORDER BY 1 LIMIT 1",
                [side == "purchase", f"{tag}-%"])
            rivals = [Person(twins.app.company, in_app=True, superuser=True) for _ in range(3)]
            said = alongside(*[lambda one=one: one.post(back.path, back.body(piece), key=str(uuid4())).json() for one in rivals])
            chk(f"{kind}: three phones return the same piece: one does ({side})",
                sum(bool(one.get("entry")) for one in said) == 1, said)


def what_the_app_reads(twins):
    kind, t = twins.kind, twins.app.t
    for side in ("sale", "purchase"):
        back = Returns(twins, side)
        if kind != "serial":
            last = t.one(COUNT[side].replace("count(*)", f"max({back.number})"))
            answers = [twins.app.owner.get(back.reader, action="current", current_id=n).content for n in range(1, last + 1)]
            answers.append(twins.app.owner.post(back.path, {"action": "returnable", "party_name": back.party,
                                                            "return_id": ""}).content)
            chk(f"{kind}: no answer names a generated serial ({side})", not any(map(GENERATED.search, answers)))
        the_screen(twins, f"{side}_return", back.path, f"view_{side}_return", lambda page: {
            "parties": names_of(t)[0], "releases": "js/invoice_allocation_return" in page}, f"{side}_returns")
    if kind != "quantity":
        for twin in twins.both:
            twin.t.exec("SELECT set_invoice_allocations_enabled(true, 'twins', 'disposable company')")
        asked = [twin.owner.post("/invoice-allocations/return-preview/sale/", {"serials": ["RT-3"], "return_id": None})
                 for twin in twins.both]
        chk(f"{kind}: which payments a return sets free is asked without a key",
            asked[0].json() == asked[1].json() == {"releases": []}, [one.content for one in asked])
        told = twins.app.owner.get("/mobile/api/screen/sale_return/").json()
        page = Person(twins.app.company, superuser=True).get(SALES).content.decode()
        chk(f"{kind}: where payments stand on invoices, both ask first",
            told["releases"] is True and "js/invoice_allocation_return" in page, told)


def run(twins):
    sold = stock_and_sales(twins)
    from_a_customer(twins, sold)
    to_a_vendor(twins)
    every_return(twins)
    what_the_app_reads(twins)


if __name__ == "__main__":
    twins_run(run, "returns in the phone app")
