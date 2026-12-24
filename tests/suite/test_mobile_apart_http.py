#!/usr/bin/env python3
"""Two companies in the phone app, and nothing of one to be had from the other.

Both have parties, items, serials and document numbers of the same names, and texts, names and later numbers of their
own. Somebody who may do everything in one of them asks every address of the website, by every number and name of the
other company:

* no answer holds a word of the other company;
* an answer about what only the other company has is the answer about what nobody has, so nothing can be guessed;
* nothing of the other company is changed or deleted.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_apart_http.py [serial|quantity|mixed]
"""
import re
from unittest import mock
from uuid import uuid4

from django.urls import get_resolver
from django.utils import timezone

from _mobile_twins import BANK, CABLE, CUSTOMER, PHONE, VENDOR, Form, Person, chk, twins_run
from test_mobile_app import LEFT_OUT, addresses
from test_mobile_files_http import paper, picture, sheet

# The word in everything that is a company's own. NOBODY is in neither, and as long as THEIRS.
MINE, THEIRS, NOBODY = "BASALT", "QUARTZ", "ZYXWVU"
MANY = 900  # added to a number, it is one that nobody has
TODAY = timezone.localdate().isoformat()  # some lists refuse a later day
YEAR = {"from": "2025-01-01", "to": TODAY, "from_date": "2025-01-01", "to_date": TODAY}
FRAME = ("authentication/", "i18n/")  # signing in and out, and the language
DOCUMENTS = ("sale", "purchase", "sale_return", "purchase_return", "receipt", "payment", "contra")
# What an address may be asked for by name, where it does not take just any text.
WORDS = {
    "document_type": DOCUMENTS, "file_kind": ("image", "pdf"), "kind": (*DOCUMENTS, "receipts", "payments"),
    "screen": ("sale", "purchase", "opening", "sale-return", "purchase-return", "draft", "convert"),
    "step": ("add", "receive", "undo", "cancel", "edit", "note"), "path": ("start/", "settle/", "anything/"),
    "name": (*DOCUMENTS, "opening_stock", "draft", "confirm", "draft_return", "transfer", "stock_locations", "ledger", "ledger2", "history",
             "detail", "stock", "stock_serial", "stock_transfers", "serial", "invoice_pdf", "team_activity", "list_linked_expenses"),
}


def filled(twin, twins, mark, rounds):
    """``rounds`` times one of everything, each with ``mark`` in it, so the last numbers are only one company's."""
    kind, t, say = twins.kind, twin.t, twin.beforehand
    own = {"party": f"{mark} PARTY", "item": f"{mark} ITEM"}
    t.exec("UPDATE parties SET contact_info = %s, address = %s", [f"{mark} PHONE", f"{mark} ROAD"])
    t.add_party("Both", name=own["party"])
    t.add_item(sale_price=70, name=own["item"])
    say("/set-opening/api/opening-cash/set/", {"amount": "100000"})
    settings = Person(twin.company, in_app=True, superuser=True).get("/mobile/api/screen/invoice_pdf/").json()["settings"]
    say("/settings/invoice-pdf/", {**settings, "address": f"{mark} STREET", "texts": [
        {"text_id": None, "title": mark, "body": f"{mark} text", "on_new_sales": True}]})
    if kind == "serial":
        t.exec("SELECT set_stock_location_settings('{\"enabled\": true, \"starting_location\": \"Main\"}'::jsonb, 'twins', "
               "'disposable company')")
        say("/stock-locations/locations/save/", {"name": f"{mark} SHOP"})
    if kind != "quantity":
        t.exec("SELECT set_landed_cost_settings('{\"attach_enabled\": true}'::jsonb, 'twins', 'disposable company')")
        t.exec("SELECT set_invoice_allocations_enabled(true, 'twins', 'disposable company')")

    def line(item, price, *serials, bill=False):
        made = twins.line(item, len(serials), price, *serials)
        if bill and made.get("serials"):
            made["serials"] = [{"serial": one, "comment": f"{mark} comment"} for one in made["serials"]]
        return made

    def money(app, name, sides, number, **files):
        say(f"/{app}/{name}/", Form({"action": "submit", "current_id": "", f"{name}_date": "2025-12-10", "amount": f"{10 + number}",
                                     "description": f"{mark} {name}", **sides, **files}))

    for n in range(1, rounds + 1):
        bought = [line(PHONE, 700, f"A-{n}", f"B-{n}", f"C-{n}", f"D-{n}", bill=True), line(own["item"], 50, f"{mark}-{n}", bill=True)]
        for party, items in ((VENDOR, bought), (own["party"], [line(CABLE, 30, f"E-{n}", f"F-{n}", bill=True)])):
            say("/purchase/purchasing/", sheet(
                {"action": "submit", "party_name": party, "purchase_date": "2025-12-01", "purchase_type": "credit",
                 "description": f"{mark} bill", "items": items}, **paper(f"{mark}.pdf", mark)))
        for party, items in ((CUSTOMER, [line(PHONE, 900, f"A-{n}")]), (own["party"], [line(PHONE, 910, f"B-{n}")])):
            say("/sale/sales/", sheet(
                {"action": "submit", "sale_id": None, "party_name": party, "sale_date": "2025-12-04", "sale_type": "credit",
                 "description": f"{mark} sale", "items": items}, **picture(f"{mark}.png", mark)))
        sales, bills = (t.one("SELECT max(sales_invoice_id) FROM salesinvoices"), t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices"))
        for address, day, document, number, item, serial in (
                ("/saleReturn/create-sale-return/", "2025-12-05", "invoice", sales, PHONE, f"B-{n}"),
                ("/purchaseReturn/create-purchase-return/", "2025-12-05", "bill", bills, CABLE, f"F-{n}")):
            if kind == "quantity" or kind == "mixed" and item == CABLE:
                what = {"lines": [{f"{document}_id": number, "item_name": item, "qty": 1}], **({"serials": []} if kind == "mixed" else {})}
            else:
                what = {"serials": [serial]}
            say(address, {"action": "submit", "return_id": None, "party_name": own["party"], "return_date": day, **what})
        money("receipts", "receipt", {"search_name": CUSTOMER}, n, **picture(f"{mark}.png", mark))
        money("payments", "payment", {"search_name": VENDOR}, n)
        money("contra", "contra", {"from_search_name": CUSTOMER, "to_search_name": BANK}, n)
        say("/opening-stock/api/create/", {"as_of_date": "2025-12-01", "items": [
            line(PHONE, 600, f"O-{n}", bill=True), line(own["item"], 40, f"{mark}-O-{n}", bill=True)]})
        say("/owner-equity/api/add/", {
            "direction": "injection", "equity_account": "Owner's Capital", "amount": "500", "txn_date": "2025-12-02",
            "description": f"{mark} capital"})
        if kind == "serial":
            say("/draft/save/", {"party_name": CUSTOMER, "draft_date": "2025-12-06", "description": f"{mark} draft",
                                 "items": [line(PHONE, 950, f"C-{n}")]})
            say("/stock-locations/transfers/create/", {
                "from_id": 1, "to_id": 2, "ship_date": "2025-12-10", "note": f"{mark} load", "serials": [f"D-{n}"], "request_key": str(uuid4())})


def last_number(twin):
    """The highest number of any document, party or item of a company."""
    return max(twin.t.one(f"SELECT coalesce(max({column}), 0) FROM {table}") for table, column in (
        ("salesinvoices", "sales_invoice_id"), ("purchaseinvoices", "purchase_invoice_id"), ("salesreturns", "sales_return_id"),
        ("purchasereturns", "purchase_return_id"), ("receipts", "receipt_id"), ("payments", "payment_id"),
        ("contra_entries", "contra_id"), ("parties", "party_id"), ("items", "item_id"),
        ("owner_equity_transactions", "txn_id")))


def every_address():
    """Each address as it is asked: its numbers left open as {n}, its words filled in, any other text as {word}."""
    for where in addresses(get_resolver().url_patterns):
        if where.startswith((*LEFT_OUT, *FRAME)) or where in ("mobile/<path:path>",):
            continue
        filled_in = [f"/{where}"]
        for kind, name in re.findall(r"<(\w+):(\w+)>", where):
            mark = f"<{kind}:{name}>"
            choices = ["{n}"] if kind == "int" else ["{word}"] if name == "serial" else WORDS[name]
            filled_in = [one.replace(mark, choice) for one in filled_in for choice in choices]
        yield from filled_in


def everything_asked(n, word, serial, action="current", who=None):
    """One request that says all that any address asks for: each takes what it knows. ``who`` is a person's number, which
    counts through all companies: a document's number may be the asker's own."""
    numbers = ("current_id", "id", "sale_id", "purchase_id", "return_id", "invoice_id", "bill_id", "entry_id", "draft_invoice_id",
               "draft_return_id", "transfer_id", "location_id", "party_id", "item_id", "txn_id", "journal_id", "from_id", "to_id")
    party, item = ((CUSTOMER, PHONE) if word is None else (f"{word} PARTY", f"{word} ITEM"))
    return {**dict.fromkeys(numbers, n), "user": who or n, **YEAR, "action": action, "nav": action, "party_name": party, "search_name": party, "party": party,
            "item_name": item, "item": item, "serial": serial, "serials": [serial], "term": word or "TWIN", "q": word or "TWIN",
            "query": word or "TWIN", "search": word or "TWIN", "date": "2025-12-04", "as_of_date": TODAY, "days": 30, "year": 2025,
            "month": 12, "report": "serial-ledger", "include_cash": 1, "granularity": "month", "format": "pdf", "token": "x", "kind": "sale",
            "key": str(uuid4()), "items": [{"item_name": item, "qty": 1, "serials": [serial]}]}


def asked(person, address, body):
    """The address asked in each way an app may, as (how, status, what it said)."""
    flat = {name: value for name, value in body.items() if name != "items"}
    for how, send in (("get", lambda: person.get(address, **flat)), ("json", lambda: person.post(address, body)),
                      ("form", lambda: person.post(address, Form(flat)))):
        answer = send()
        said = b"".join(answer.streaming_content) if answer.streaming else answer.content
        yield how, answer.status_code, said.decode("utf-8", "replace")


def shape(said, *words):
    """An answer without its numbers, its one-time codes and the name that was asked for."""
    said = re.sub(r"[\w-]{20,}:\w{6}:[\w-]{43}", "#", said)
    for word in words:
        said = re.sub(re.escape(word), "*", said, flags=re.IGNORECASE)
    return re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}|csrf[^>]*>|nonce=\S+|\d+", "#", said)


def difference(one, two):
    """Where two answers part."""
    at = next((n for n, (a, b) in enumerate(zip(one, two)) if a != b), min(len(one), len(two)))
    return one[max(0, at - 60):at + 160], two[max(0, at - 60):at + 160]


def run(twins):
    kind, mine, theirs = twins.kind, twins.app, twins.site
    filled(mine, twins, MINE, 1)
    filled(theirs, twins, THEIRS, 4)
    me = Person(mine.company, in_app=True, superuser=True)
    before, theirs_last = theirs.books(), last_number(theirs)
    first_only_theirs = last_number(mine) + 1
    chk(f"{kind}: the other company has numbers this one has not", theirs_last > first_only_theirs, (theirs_last, first_only_theirs))
    everywhere = sorted(set(every_address()))
    leaked, told, broken, own, count = [], [], [], set(), 0

    def ask(address, n, word, serial, action="current", who=None):
        nonlocal count
        where = address.format(n=n, word=serial)
        for how, status, said in asked(me, where, everything_asked(n, word, serial, action, who)):
            count += 1
            # A report takes JSON alone, and its page never sends it anything else.
            if status >= 500 and how != "form":
                broken.append((how, where, status, said[:200]))
            if MINE in said:
                own.add(address)
            yield how, status, said

    # Names, numbers and serials that both companies have: only this one's are told.
    for address in everywhere:
        for n in range(1, theirs_last + 1) if "{n}" in address else range(1, 5):
            for how, status, said in ask(address, n, None, f"{'ABCD'[n % 4]}-1"):
                if THEIRS.lower() in said.lower():
                    leaked.append((how, address, n, said[max(0, said.lower().find(THEIRS.lower()) - 80):][:200]))
    # What only the other has, its people too, beside what nobody has.
    person = theirs.owner.user.pk
    for address in everywhere:
        for n, serial, nobody in ((first_only_theirs, "A-3", "A-7"), (theirs_last, f"{THEIRS}-1", f"{NOBODY}-1")):
            for action in ("current", "delete"):
                one = [(how, status, shape(said, THEIRS, serial)) for how, status, said in ask(address, n, THEIRS, serial, action, person)]
                two = [(how, status, shape(said, NOBODY, nobody)) for how, status, said in ask(address, n + MANY, NOBODY, nobody, action, person + MANY)]
                if one != two:
                    told.append((address, n, action, [(a[:2], b[1], *difference(a[2], b[2]))
                                                          for a, b in zip(one, two) if a != b][:1]))
    chk(f"{kind}: {count} requests to {len(everywhere)} addresses hold no word of the other company", count > 3000 and not leaked,
        leaked[:5])
    chk(f"{kind}: what only the other company has is answered like what nobody has", not told, (len(told), told[:4]))
    chk(f"{kind}: and none of them breaks the server", not broken, (len(broken), sorted({(how, re.sub(r'\d+', 'n', where)) for how, where, *_ in broken}), broken[:1]))
    after = theirs.books()
    chk(f"{kind}: nothing of the other company is changed", after == before,
        {table: [row for row in after[table] if row not in before[table]][:2] for table in after if after[table] != before.get(table)})
    # The questions do reach what they ask for: this company's own is told in all these places.
    reached = ["/sale/get-sale/", "/purchase/get-purchase/", "/saleReturn/get-sale-return/", "/purchaseReturn/get-purchase-return/",
               "/receipts/receipt/get/", "/payments/payment/get/", "/contra/contra/get/", "/opening-stock/api/details/", "/parties/update-party/",
               "/parties/parties-list/", "/items/items-list/", "/owner-equity/api/transactions/", "/mobile/api/screen/invoice_pdf/",
               "/accountsReports/stock-summary/", "/sales-reports/api/invoice-register/", "/attachments/sale/{n}/",
               "/attachments/sale/{n}/image/download/", "/attachments/purchase/{n}/pdf/preview/", "/attachments/receipt/{n}/",
               "/invoices-and-bills/sales/{n}/", "/sale/get-sale-summary/", "/sale/invoice-pdf/"]
    if kind == "serial":
        reached += ["/draft/get/", "/stock-locations/lookup/transfer/{n}/", "/stock-locations/lookup/transfers/", "/mobile/api/screen/transfer/"]
    chk(f"{kind}: and its own is told where it is asked for", set(reached) <= own, sorted(set(reached) - own))


if __name__ == "__main__":
    # So many questions by one person in a minute would be refused, and this is not about how many.
    with mock.patch("financee.security._rate_limit_key", side_effect=lambda *_: uuid4().hex):
        twins_run(run, "two companies apart in the phone app")
