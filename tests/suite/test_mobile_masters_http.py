#!/usr/bin/env python3
"""Parties and items added and changed in the phone app, and the same on the website (mobile/saving.py).

* the same answers, names, opening balances, journal lines and Team Activity, for each kind of company;
* one press of Save makes one party, and what somebody else changed meanwhile is not written over;
* how an item's stock is kept is chosen, and stays once the item was bought, where the company has that choice.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_masters_http.py [serial|quantity|mixed]
"""
from uuid import uuid4

from _mobile_twins import CABLE, CUSTOMER, PHONE, Paper, Person, Plain, chk, every_document, twins_run

ADD_PARTY, PARTY, PARTIES = "/parties/add-new-party/", "/parties/update-party/", "/parties/parties-list/"
ADD_ITEM, ITEM, ITEMS = "/items/add-new-item/", "/items/update-item/", "/items/items-list/"


def party(name, **more):
    return Plain({"party_name": name, "party_type": "Both", "secondary_account_type": "", "contact_info": "", "address": "",
                  "opening_balance": "0", "balance_type": "Debit", **more})


def item(name, **more):
    return Plain({"item_name": name, "sale_price": "0", "storage": "", "item_code": "", "category": "", "brand": "", **more})


def by_name(twins, address, table, column, key):
    """Opens one the way the pages do: by its name, in which the signs of a pattern are to stand for themselves."""
    def reader(person, number):
        name = twins.app.t.one(f"SELECT {column} FROM {table} WHERE {key} = %s", [number]) or "NOBODY"
        for sign in "\\%_":
            name = name.replace(sign, f"\\{sign}")
        return person.get(address, search_name=name)
    return reader


def parties(twins):
    kind, app = twins.kind, twins.app.owner
    reader = by_name(twins, PARTY, "parties", "party_name", "party_id")

    def save(name, body, saved, number=None):
        return twins.save(f"party: {name}", PARTY if number else ADD_PARTY, body | ({"party_id": number} if number else {}),
                          reader=reader, number=number, saved=saved)[1]

    first = save("a new one", party("al noor mobile", contact_info="0300-1234567", address="Main Bazaar\nLahore",
                                    opening_balance="1500.50"), True)
    chk(f"{kind}: the app is told its name as it was saved", first["document"]["party_name"] == "AL NOOR MOBILE", first)
    save("one the company owes", party("Late Payer", opening_balance="99999.99", balance_type="Credit",
                                              secondary_account_type="vendor"), True)
    spent = save("an expense", party("Shop Rent", party_type="Expense"), True)
    odd = save("one whose name has the signs of a pattern", party("50% OFF_SHOP \\ CO"), True)
    save("one that this name is a pattern for", party("50X OFFYSHOP CO"), True)
    chk(f"{kind}: its own document comes back", odd["document"]["party_name"] == "50% OFF_SHOP \\ CO", odd)
    for name, body in (
            ("the same name in other letters", party("Al Noor Mobile")), ("no name", party("  ")),
            ("a name that is too long", party("N" * 151)), ("a contact that is too long", party("Long", contact_info="9" * 51)),
            ("a balance below zero", party("Minus", opening_balance="-5")),
            ("three decimals", party("Decimals", opening_balance="1.234")), ("no number", party("Words", opening_balance="abc")),
            ("a kind there is not", party("Odd", party_type="Friend")),
            ("a class there is not", party("Class", secondary_account_type="friend"))):
        save(f"a new one with {name}", body, False)
    number = first["id"]
    save("another name and balance", party("NOOR TRADERS", opening_balance="1600"), True, number)
    save("the balance turned round", party("NOOR TRADERS", opening_balance="1600", balance_type="Credit"), True, number)
    save("only its class for the reports", party("NOOR TRADERS", opening_balance="1600", balance_type="Credit",
                                                 secondary_account_type="customer"), True, number)
    save("no class any more", party("NOOR TRADERS", opening_balance="1600", balance_type="Credit"), True, number)
    save("the name of another", party("late payer"), None, number)
    save("no name left", party(""), False, number)
    save("the odd name kept, another address", party("50% OFF_SHOP \\ CO", address="Corner"), True, odd["id"])
    save("an expense made an ordinary party", party("SHOP RENT"), None, spent["id"])
    gone = app.post(PARTY, party("NOBODY", party_id=999999), key=str(uuid4()), version="x")
    chk(f"{kind}: one there is not cannot be changed", gone.status_code == 409 and gone.json()["status"] == "deleted", gone.content)
    lists = [[{key: row[key] for key in row if key not in ("created_by", "date_created")} for row in
              twin.owner.get(PARTIES).json()["parties"]] for twin in twins.both]
    chk(f"{kind}: the same list of parties", lists[0] == lists[1] and len(lists[1]) > 7, lists)

    return Paper(
        kind="party", path=ADD_PARTY, reader=reader, right="party", number="party_id", within="party",
        count="SELECT count(*) FROM parties", new=lambda n: party(f"ONE OF MANY {n}", opening_balance=str(n)),
        changed=lambda n, number: party(f"CHANGED {n}", opening_balance="77", party_id=number), changes=lambda number: PARTY,
        gone=lambda number: (PARTY, party("CHANGED AGAIN", party_id=number)), deletes=False)


def items(twins):
    kind, app = twins.kind, twins.app.owner
    reader = by_name(twins, ITEM, "items", "item_name", "item_id")
    choice = {"stock_kept": "serial"} if kind == "mixed" else {}

    def save(name, body, saved, number=None):
        return twins.save(f"item: {name}", ITEM if number else ADD_ITEM, body | ({"item_id": number} if number else {}),
                          reader=reader, number=number, saved=saved)[1]

    def version(number):
        return reader(app, number).headers.get("X-Financee-Go-Version")

    first = save("a new one", item("tablet 10", sale_price="450.25", storage="Shelf 3", item_code="TB-10", category="Tablets",
                                   brand="Orio", **choice), True)
    chk(f"{kind}: the app is told its name as it was saved", first["document"]["item_name"] == "TABLET 10", first)
    save("one without a price or a code", item("Plain Case", **choice), True)
    save("another without a code", item("Clear Case", **choice), True)
    odd = save("one whose name has the signs of a pattern", item("100%_COTTON", **choice), True)
    chk(f"{kind}: its own document comes back", odd["document"]["item_name"] == "100%_COTTON", odd)
    for name, body in (
            ("the same name in other letters", item("Tablet 10")), ("no name", item("")), ("a name that is too long", item("N" * 151)),
            ("the code of another", item("Second Tablet", item_code="TB-10")),
            ("a code that is too long", item("Long Code", item_code="C" * 51)),
            ("a price below zero", item("Minus", sale_price="-1")), ("three decimals", item("Decimals", sale_price="1.234")),
            ("too high a price", item("High", sale_price="99999999999"))):
        save(f"a new one with {name}", body, False)
    number = first["id"]
    save("another name and price", item("TABLET 11", sale_price="500", item_code="TB-10", **choice), True, number)
    save("the code of its own kept", item("TABLET 11", sale_price="505", item_code="TB-10", **choice), True, number)
    save("the code of another", item("PLAIN CASE", item_code="TB-10"), False, number + 1)
    save("the name of another", item("PLAIN CASE", item_code="TB-10"), None, number)
    save("no name left", item(" "), False, number)

    before = version(number)
    how = [twin.owner.get("/items/stock-kept/", id=number) for twin in twins.both]
    chk(f"{kind}: how it is kept is told only where there is a choice", how[0].content == how[1].content
        and (how[1].status_code == 200) == (kind == "mixed"), how[1].content)
    if kind == "mixed":
        save("kept by quantity from now on", item("TABLET 11", sale_price="505", item_code="TB-10", stock_kept="quantity"), True,
             number)
        chk("mixed: which gives it another version", version(number) != before)
        for name, body in (("by quantity at once", item("Loose Screws", stock_kept="quantity")),
                           ("without the choice", item("No Choice"))):
            save(name, body, True)
        listed = [[(row["item_name"], row["stock_kept"]) for row in twin.owner.get(ITEMS).json()["items"]] for twin in twins.both]
        chk("mixed: the list says how each is kept", listed[0] == listed[1] and ("LOOSE SCREWS", "quantity") in listed[1], listed)
        before = version(number)
        twins.buy({"item_name": "TABLET 11", "qty": 2, "unit_price": 300, "serials": []})
        chk("mixed: an item that was bought is still the same item", version(number) == before)
        save("kept another way after it was bought",
             item("TABLET 11", sale_price="505", item_code="TB-10", stock_kept="serial"), False, number)
        save("another price after it was bought", item("TABLET 11", sale_price="510", item_code="TB-10"), True, number)
    else:
        twins.buy(twins.line(PHONE, 1, 700, "MS-1"), twins.line(CABLE, 2, 50, "MC-1", "MC-2"))
        one = twins.app.t.item_id(PHONE)
        save("a price while pieces of it are in stock", item(PHONE, sale_price="950"), True, one)

    return Paper(
        kind="item", path=ADD_ITEM, reader=reader, right="item", number="item_id", within="item",
        count="SELECT count(*) FROM items", new=lambda n: item(f"ONE OF MANY {n}", sale_price=str(n), **choice),
        changed=lambda n, number: item(f"CHANGED {n}", sale_price="77", item_id=number, **choice), changes=lambda number: ITEM,
        gone=lambda number: (ITEM, item("CHANGED AGAIN", item_id=number)), deletes=False)


def run(twins):
    # From the first of these on, the two companies hold different things.
    for paper in [parties(twins), items(twins)]:
        every_document(twins, paper)
    kind, company = twins.kind, twins.app.company
    # Who may add one may not change it, and the other way round.
    for table, new, path, body in (("party", ADD_PARTY, PARTY, party), ("item", ADD_ITEM, ITEM, item)):
        number, name = ((twins.app.t.party_id(CUSTOMER), CUSTOMER) if table == "party" else (twins.app.t.item_id(PHONE), PHONE))
        for right, adds, changes in ((f"create_{table}", True, False), (f"update_{table}", False, True)):
            person = Person(company, f"view_{table}", right, in_app=True)
            added = person.post(new, body(f"BY {right}"), key=str(uuid4()))
            seen = person.get(path, search_name=name).headers["X-Financee-Go-Version"]
            changed = person.post(path, body(name) | {f"{table}_id": number, "address": right, "storage": right},
                                  key=str(uuid4()), version=seen)
            chk(f"{kind}: with only {right}", (b'"entry"' in added.content, b'"entry"' in changed.content) == (adds, changes),
                (added.content, changed.content))


if __name__ == "__main__":
    twins_run(run, "parties and items in the phone app")
