#!/usr/bin/env python3
"""What the phone app ties together, and the same tied on the website (mobile/saving.py, mobile/shown.py).

A receipt, a payment or a contra entry stands on invoices and bills (Allocations), and a paid expense on the stock it
was spent on (Linked expenses). Neither posts anything. For each kind of company that has them:
* the same messages, links, history and books after every save, correction, removal and refusal;
* the two pages, which the website writes out itself, are given to the app as data: the same figures, to the same people;
* one press of Save counts once, and what somebody else changed meanwhile is not written over.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_links_http.py [serial|quantity|mixed]
"""
import json
from uuid import uuid4

from django.core.serializers.json import DjangoJSONEncoder

from _mobile_twins import (
    BANK, CABLE, CUSTOMER, GENERATED, PHONE, VENDOR, Form, Person, alongside, chk, twins_run)
from mobile import shown

EXPENSE = "TWIN CARRIER"
SWITCH = {"allocation": "SELECT set_invoice_allocations_enabled({}, 'twins', 'disposable company')",
          "linked_expense": "SELECT set_landed_cost_settings('{{\"attach_enabled\": {}}}'::jsonb, 'twins', 'disposable company')"}
KEPT = {"allocation": "SELECT count(*) FROM invoice_allocation_history", "linked_expense": "SELECT count(*) FROM landed_cost_link_history"}


def switched(twins, what, on):
    for twin in twins.both:
        twin.t.exec(SWITCH[what].format("true" if on else "false"))


def same_page(twins, name, address):
    """The app's data is what the website's own page holds."""
    page, told = twins.site.owner.get(address), twins.app.owner.get(address)
    drawn = page.status_code == 200
    chk(f"{twins.kind}: {name}: the page opens for both or for none", drawn == (told.status_code == 200),
        (page.status_code, told.status_code, told.content[:300]))
    if not drawn:
        return None
    theirs = {"status": "success", **shown.PAGES[page.template_name](page.context_data)}
    theirs, mine = json.loads(json.dumps(theirs, cls=DjangoJSONEncoder)), told.json()
    for said in (theirs, mine):
        for row in said["history"]:
            for own in ("at", "actor", "actor_name"):  # the hour, and who the owner is
                row.pop(own, None)
    chk(f"{twins.kind}: {name}: the app is given what the page holds", theirs == mine, (theirs, mine))
    chk(f"{twins.kind}: {name}: and never a generated serial", not GENERATED.search(told.content), told.content)
    asked = [twin.owner.get(address, availability=1).json() for twin in twins.both]
    chk(f"{twins.kind}: {name}: the button says the same", asked[0] == asked[1], asked)
    return mine


def once(twins, what, address, body, next_body):
    """One press of Save counts once, whatever happens on the way."""
    app, t, kind = twins.app.owner, twins.app.t, f"{twins.kind}, {what}"
    key, before = str(uuid4()), t.one(KEPT[what])
    phones = [app.again() for _ in range(3)]
    said = alongside(*[lambda one=one: one.post(address, body, key=key).json() for one in phones])
    chk(f"{kind}: three copies at the same moment count once", all(one.get("entry") for one in said)
        and t.one(KEPT[what]) == before + 1, said)
    again = app.post(address, body, key=key).json()
    chk(f"{kind}: sent once more it is answered, and not counted", again.get("success") and "" not in again
        and t.one(KEPT[what]) == before + 1, again)
    told = app.settle(what, key).json()
    chk(f"{kind}: asked after a lost answer, the server knows it", told.get("saved") is True
        and told["entry"]["id"] == int(address.strip("/").split("/")[-1]) and told["entry"]["document"] is None, told)
    unused = str(uuid4())
    chk(f"{kind}: a key nothing was saved with: not saved", app.settle(what, unused).json().get("saved") is False)
    late = app.post(address, next_body, key=unused)
    chk(f"{kind}: a late copy of it can then save nothing", late.status_code == 409 and t.one(KEPT[what]) == before + 1,
        late.content)
    chk(f"{kind}: without a key it is refused", app.post(address, next_body).status_code == 400
        and t.one(KEPT[what]) == before + 1)
    colleague = Person(twins.app.company, in_app=True, superuser=True)
    chk(f"{kind}: a colleague cannot ask about my save", colleague.settle(what, key).status_code == 409)


def prepared(twins):
    """The same bill, sales, receipts, payments and contra entries in both."""
    for twin in twins.both:
        twin.t.add_party("Expense", name=EXPENSE)
    twins.buy(twins.line(PHONE, 3, 700, "LK-1", "LK-2", "LK-3"), twins.line(CABLE, 4, 50, "LC-1", "LC-2", "LC-3", "LC-4"))
    twins.buy(twins.line(PHONE, 1, 800, "LK-4"), date="2025-12-02")
    for serial, price in (("LK-1", 1000), ("LK-2", 900)):
        for twin in twins.both:
            twin.beforehand("/sale/sales/", {
                "sale_id": None, "party_name": CUSTOMER, "sale_date": "2025-12-04", "action": "submit", "description": "",
                "items": [twins.line(PHONE, 1, price, serial)], "sale_type": "credit"})

    def money(app, kind, day, sides, amount):
        for twin in twins.both:
            twin.beforehand(f"/{app}/{kind}/", Form({
                "action": "submit", "current_id": "", f"{kind}_date": day, "amount": amount, "description": "", **sides}))
    money("receipts", "receipt", "2025-12-05", {"search_name": CUSTOMER}, "1200")
    money("payments", "payment", "2025-12-05", {"search_name": VENDOR}, "500")
    money("contra", "contra", "2025-12-05", {"from_search_name": CUSTOMER, "to_search_name": BANK}, "300")
    money("payments", "payment", "2025-12-06", {"search_name": EXPENSE}, "90.50")
    money("contra", "contra", "2025-12-06", {"from_search_name": BANK, "to_search_name": EXPENSE}, "60")
    money("payments", "payment", "2025-12-06", {"search_name": EXPENSE}, "20")


def address(voucher, number):
    return f"/invoice-allocations/{voucher}/{number}/"


def form(rows, reason=""):
    sent = Form({"request_key": str(uuid4()), "document_id": [str(row[0]) for row in rows], "reason": reason})
    for document, was, now in rows:
        sent |= {f"initial_{document}": was, f"amount_{document}": now}
    return sent


def switched_on(twins):
    """A company without automatic serials gets its allocations. Only what is entered from then on can be tied."""
    page = same_page(twins, "a receipt before the switch", address("receipt", 1))
    chk(f"{twins.kind}: allocations are not there while the company has none", page is None)
    refused = twins.app.owner.post(address("receipt", 1), form([(1, "0", "100")]), key=str(uuid4()))
    chk(f"{twins.kind}: nor can anything be saved", b'"entry"' not in refused.content, refused.content)
    if twins.kind != "quantity":
        switched(twins, "allocation", True)


def allocations(twins):
    kind, app = twins.kind, twins.app.owner

    def save(name, voucher, rows, saved, reason="", number=1):
        said, _ = twins.save(f"allocations: {name}", address(voucher, number), form(rows, reason), saved=saved, opens=False)
        return said

    sales = [row["id"] for row in same_page(twins, "a receipt", address("receipt", 1))["options"]]
    chk(f"{kind}: both sales wait for the money", len(sales) == 2, sales)
    a, b = sales
    save("a receipt over two sales", "receipt", [(a, "0.00", "1000.00"), (b, "0.00", "150.25")], True)
    same_page(twins, "a receipt over two sales", address("receipt", 1))
    same_page(twins, "a sale it stands on", address("sale", a))
    for name, rows in (
            ("more than was received", [(b, "150.25", "500")]), ("without a reason", [(b, "150.25", "100")]),
            ("from an old screen", [(b, "0.00", "10")]), ("of three decimals", [(b, "150.25", "1.234")]),
            ("of less than nothing", [(b, "150.25", "-1")]),
            ("to a sale that does not exist", [(99999, "0", "1")])):
        save(name, "receipt", rows, False, "" if "reason" in name else "correction")
    same = app.post(address("receipt", 1), form([(b, "150.25", "150.25")], "the same"), key=str(uuid4())).json()
    chk(f"{kind}: where nothing is new, the website says nothing and the app says so",
        same["success"] is False and same["message"], same)
    save("one corrected, one removed", "receipt", [(a, "1000.00", "0"), (b, "150.25", "200")], True, "wrong invoice")
    save("a contra entry on a sale", "contra", [(a, "0", "300")], True)
    bill = same_page(twins, "a payment", address("payment", 1))["options"][0]["id"]
    save("a payment on a bill", "payment", [(bill, "0", "500")], True)
    save("a payment with nothing left", "payment", [(bill + 1, "0", "1")], False)
    for voucher, number in (("receipt", 1), ("contra", 1), ("payment", 1), ("sale", a), ("sale", b), ("purchase", bill)):
        same_page(twins, f"{voucher} {number}", address(voucher, number))
    return b


def allocated_by(twins, b):
    kind, app = twins.kind, twins.app.owner
    one = [(b, "200.00", "210")]
    company = twins.app.company
    for name, person, allowed in (
            ("no right", Person(company, in_app=True), False),
            ("only the right to look", Person(company, "view_receipt", "view_sale", in_app=True), False),
            ("no right to the sales", Person(company, "view_receipt", "update_receipt", in_app=True), False),
            ("the right, in the group that may only look",
             Person(company, "view_receipt", "update_receipt", "view_sale", in_app=True, groups=("view_only_users",)), False),
            ("the right to correct receipts", Person(company, "view_receipt", "update_receipt", "view_sale", in_app=True), True)):
        said = person.post(address("receipt", 1), form(one, "by hand"), key=str(uuid4()))
        chk(f"{kind}: allocations: somebody with {name} {'can' if allowed else 'cannot'}",
            (b'"entry"' in said.content) == allowed, (said.status_code, said.content))
    once(twins, "allocation", address("receipt", 1), form([(b, "210.00", "220")], "once"), form([(b, "220.00", "230")], "late"))

    switched(twins, "allocation", False)
    for twin in twins.both:  # as the other one has it by now
        said = twin.owner.post(address("receipt", 1), form([(b, "220.00" if twin.in_app else "200.00", "0")], "switched off"),
                               **({"key": str(uuid4())} if twin.in_app else {})).json()
        chk(f"{kind}: switched off, what stands can still be removed", said["success"], said)
    more = app.post(address("receipt", 1), form([(b, "0", "5")]), key=str(uuid4())).json()
    chk(f"{kind}: and nothing new is taken", more["success"] is False, more)


def linked_expenses(twins):
    kind, app = twins.kind, twins.app.owner
    freight, transfer = "/landed-cost/payment/2/", "/landed-cost/contra/2/"

    def piece(serial, amount, expected="0.00"):
        return {"target": "serial", "serial": serial, "amount": amount, "share_method": "equal", "expected": expected}

    def save(name, address, links, saved, reason=""):
        both = body(links, reason)
        said = []
        for twin in twins.both:
            answer = twin.owner.post(address, both, **({"key": str(uuid4())} if twin.in_app else {})).json()
            answer.pop("entry", None)
            said.append({name: answer[name] for name in ("ok", "message", "status", "voucher", "next") if name in answer}
                        if answer.get("ok") else answer["message"])
        chk(f"{kind}: linked expenses: {name}: the same answer", said[0] == said[1], said)
        chk(f"{kind}: linked expenses: {name}: {'saved' if saved else 'refused'}", isinstance(said[1], dict) == saved, said[1])
        twins.same_books(f"linked expenses: {name}")

    chk(f"{kind}: linked expenses are not there while the company has none",
        same_page(twins, "an expense before the switch", freight) is None)
    switched(twins, "linked_expense", True)
    same_page(twins, "an expense", freight)
    chk(f"{kind}: a payment to a vendor is no expense", same_page(twins, "a payment to a vendor", "/landed-cost/payment/1/") is None)
    for asked in ("1", VENDOR.lower(), "2025-12-02", "NOTHING"):
        found = [twin.owner.get(f"{freight}lookup/bills/", q=asked).json() for twin in twins.both]
        chk(f"{kind}: the same bills are found by {asked}", found[0] == found[1] and found[1]["ok"], found)
    first = app.get(f"{freight}lookup/bills/", q="2025-12-01").json()["bills"][0]["id"]
    for method in ("equal", "value"):
        shares = [twin.owner.get(f"{freight}lookup/preview/", bill=first, amount="70.50", method=method) for twin in twins.both]
        chk(f"{kind}: the same shares, {method}", shares[0].json() == shares[1].json()
            and not GENERATED.search(shares[1].content), [one.content for one in shares])
    save("on a bill", freight, [bill(first, "70.50")], True)
    save("by value, more", freight, [bill(first, "80", "70.50", "value")], True, "by value")
    for name, links, reason in (("more than was paid", [bill(first, "900", "80")], "x"),
                                ("without a reason", [bill(first, "10", "80")], ""),
                                ("from an old screen", [bill(first, "10", "70.50")], "x"),
                                ("on a bill that does not exist", [bill(99999, "1")], ""),
                                ("of three decimals", [bill(first, "1.234", "80")], "x"), ("of nothing", [], "")):
        save(name, freight, links, False, reason)
    checked = app.post(f"{freight}lookup/serials/", {"serials": ["LK-3", "NOBODY"]})
    save("on a serial", transfer, [piece("LK-3", "25")], kind != "quantity")
    chk(f"{kind}: serials are checked without a key, where there are any",
        (checked.status_code == 200 and [one["found"] for one in checked.json()["serials"]] == [True, False])
        if kind != "quantity" else checked.status_code == 403, checked.content)
    for address in (freight, transfer):
        same_page(twins, address, address)
    said = [twin.owner.get(f"/landed-cost/lookup/bill-cost/{first}/") for twin in twins.both]
    chk(f"{kind}: the same final cost stands under the bill", said[0].json() == said[1].json() and said[1].json()["ok"]
        and not GENERATED.search(said[1].content), [one.content for one in said])
    return first


def body(links, reason=""):
    return {"request_key": str(uuid4()), "links": links, "reason": reason}


def bill(number, amount, expected="0.00", method="equal"):
    return {"target": "bill", "id": number, "amount": amount, "share_method": method, "expected": expected}


def linked_by(twins, first):
    kind, app, small = twins.kind, twins.app.owner, "/landed-cost/payment/3/"
    company = twins.app.company
    may = ("view_payment", "view_purchase")
    for name, person, allowed in (
            ("no right", Person(company, in_app=True), False), ("only the right to look", Person(company, *may, in_app=True), False),
            ("no right to the bills", Person(company, "view_payment", "update_payment", in_app=True), False),
            ("the right to correct payments", Person(company, *may, "update_payment", in_app=True), True)):
        chk(f"{kind}: linked expenses: the page opens for somebody with {name} as it does on the website",
            person.get(small).status_code == Person(company, *(may if "look" in name or allowed else ())).get(small).status_code)
        said = person.post(small, body([bill(first, "5")]), key=str(uuid4()))
        chk(f"{kind}: linked expenses: somebody with {name} {'can' if allowed else 'cannot'}",
            (b'"entry"' in said.content) == allowed, (said.status_code, said.content))
    once(twins, "linked_expense", small, body([bill(first, "6", "5.00")], "once"), body([bill(first, "7", "6.00")], "late"))
    switched(twins, "linked_expense", False)
    gone = app.post(small, body([bill(first, "0", "6.00")], "switched off"), key=str(uuid4())).json()
    chk(f"{kind}: switched off, what stands can still be removed, and the app is told to leave the page",
        gone.get("ok") and gone.get("next") and gone.get("entry"), gone)


def run(twins):
    switched_on(twins)
    prepared(twins)
    bill_number = linked_expenses(twins)
    sale = None if twins.kind == "quantity" else allocations(twins)
    # From here on somebody else has been in one of the two.
    linked_by(twins, bill_number)
    if sale:
        allocated_by(twins, sale)


if __name__ == "__main__":
    twins_run(run, "allocations and linked expenses in the phone app")
