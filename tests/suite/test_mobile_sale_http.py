#!/usr/bin/env python3
"""A sale saved in the phone app and the same sale saved on the website (mobile/saving.py).

* the same answers, documents, stock, journal lines, balances and Team Activity,
  for each kind of company: by serial, by quantity, and both;
* one press of Save makes one entry: sent twice, sent twice at once, after a lost
  answer, after a worker that died, and when a late copy arrives;
* a sale somebody changed or deleted meanwhile is not written over;
* one person's key and documents are out of reach of everybody else;
* the app's Sale screen is given what the website writes into its page, and only
  for whoever may open that page.

Two companies of its own for each kind, dropped at the end.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \
        python tests/suite/test_mobile_sale_http.py [serial|quantity|mixed]
"""
from concurrent.futures import ThreadPoolExecutor
import html
import json
import re
from unittest import mock
from uuid import uuid4

from _mobile_twins import APP_HEADER, BANK, CABLE, CUSTOMER, GENERATED, PHONE, Person, chk, twins_run
from django.contrib.auth.models import Permission
from django.db import connection
from tenancy.features import with_phone_app
from tenancy.models import Company

SALE, OPEN, SCREEN = "/sale/sales/", "/sale/get-sale/", "/mobile/api/screen/sale/"


def sale(lines, number=None, action="submit", date="2025-12-12", kind="credit", party=CUSTOMER, description="", **more):
    """What the website's sale screen sends."""
    return {"sale_id": number, "party_name": party, "sale_date": date, "items": lines, "action": action,
            "description": description, "sale_type": kind, **more}


def alongside(*jobs):
    """Runs them at the same moment, each with a connection of its own."""
    def one(job):
        try:
            return job()
        finally:
            connection.close()
    with ThreadPoolExecutor(len(jobs)) as pool:
        return [future.result() for future in [pool.submit(one, job) for job in jobs]]


def same_as_the_website(twins):
    line, save = twins.line, lambda name, body, **more: twins.save(name, SALE, body, reader=OPEN,
                                                                  number=body["sale_id"], **more)
    twins.buy(line(PHONE, 6, 700, *(f"TW-{n}" for n in range(1, 7))), line(CABLE, 8, 50, *(f"CB-{n}" for n in range(1, 9))))
    twins.buy(line(PHONE, 2, 800, "TW-7", "TW-8"), date="2025-12-05")
    twins.same_books("before the first sale")

    two = [line(PHONE, 2, 900, "TW-1", "TW-2"), line(CABLE, 3, 90, "CB-1", "CB-2", "CB-3")]
    app, entry = save("a sale on credit", sale(two, description="by hand"), saved=True)
    first = app["sale_id"]
    chk(f"{twins.kind}: the app is told the number", entry["id"] == first == entry["document"]["sales_invoice_id"], entry)
    save("a cash sale", sale([line(CABLE, 1, 90, "CB-4")], kind="cash", party=""), saved=True)
    save("with a note and texts for the PDF",
         sale([line(PHONE, 1, 950, "TW-3")], pdf_notes={"note": "Handle with care", "text_ids": []}), saved=True)

    cheap = [line(PHONE, 1, 100, "TW-4")]
    app, _ = save("a sale below cost is asked about first", sale(cheap), saved=False)
    chk(f"{twins.kind}: it is a question, not an error", app.get("confirm") is True, app)
    save("and saved after the answer", sale(cheap, force=True), saved=True)

    for name, body in (
            ("without a customer", sale(two, party="")),
            ("to a customer that does not exist", sale(two, party="NOBODY")),
            ("to the cash account", sale(two, party="CASH SALE")),
            ("without a line", sale([])),
            ("on a day to come", sale(two, date="2099-01-01")),
            ("without a real day", sale(two, date="31-12-2025")),
            ("of an item that does not exist", sale([line("NO SUCH ITEM", 1, 10, "TW-5")])),
            ("without a price", sale([line(PHONE, 1, 0, "TW-5")])),
            ("without a quantity", sale([line(PHONE, 0, 900)])),
            ("of what was sold already", sale([line(PHONE, 1, 900, "TW-1")] if twins.kind != "quantity"
                                              else [line(PHONE, 50, 900)])),
            ("of more than there is", sale([line(CABLE, 70, 90, *(f"XX-{n}" for n in range(70)))])),
            ("with a text that does not exist", sale([line(PHONE, 1, 900, "TW-5")],
                                                     pdf_notes={"note": "", "text_ids": [999]}))):
        save(f"a sale {name}", body, saved=False)

    changed = [line(PHONE, 2, 910, "TW-2", "TW-5"), line(CABLE, 2, 95, "CB-1", "CB-2")]
    save("lines and prices of a sale changed", sale(changed, first, date="2025-12-13"), saved=True)
    save("only its description", sale(changed, first, date="2025-12-13", description="other words"), saved=True)
    save("only its note on the PDF", sale(changed, first, date="2025-12-13", description="other words",
                                          pdf_notes={"note": "New note", "text_ids": []}), saved=True)
    save("a change that is refused", sale([line(PHONE, 90, 910, "NO-1")], first), saved=False)

    # A piece comes back from the customer: its sale can then neither be changed nor deleted.
    for twin in twins.both:
        piece = twin.t.one("SELECT u.serial_number FROM soldunits su JOIN salesitems si USING (sales_item_id) "
                           "JOIN purchaseunits u ON u.unit_id = su.unit_id WHERE si.sales_invoice_id = %s "
                           "ORDER BY su.sold_unit_id LIMIT 1", [first])
        twin.t.sale_return(CUSTOMER, [piece])
    save("a sale with a returned piece changed", sale([line(PHONE, 1, 910, "TW-5")], first), saved=False)
    save("a sale with a returned piece deleted", sale([], first, "delete"), saved=False)

    if twins.kind != "quantity":
        for twin in twins.both:
            twin.t.exec("INSERT INTO walk_in_payment_settings VALUES (true,true) ON CONFLICT (singleton) DO UPDATE "
                        "SET enabled = true")
        bank = twins.app.t.one("SELECT bank_key FROM walk_in_payment_banks() WHERE bank_name = %s", [BANK])
        chk(f"{twins.kind}: the bank has the same number in both",
            bank and bank.split(":")[-1] == twins.site.t.one(
                "SELECT bank_key FROM walk_in_payment_banks() WHERE bank_name = %s", [BANK]).split(":")[-1], bank)
        paid_by_bank(twins, line)
    save("a sale deleted", sale([], first + 1, "delete"), saved=True)


def paid_by_bank(twins, line):
    """Part cash, part bank. The banks' keys name the company, so each twin is sent its own."""
    said = []
    for twin in twins.both:
        body = sale([line(PHONE, 1, 1000, "TW-6")], kind="cash", party="", walk_in_payment={
            "request_key": str(uuid4()), "cash": "400", "bank": "600", "reference": "R-1", "confirmed": True,
            "bank_key": twin.t.one("SELECT bank_key FROM walk_in_payment_banks() WHERE bank_name = %s", [BANK])})
        said.append(twin.owner.post(SALE, body, key=str(uuid4()) if twin.in_app else None).json())
    entry = said[1].pop("entry", None)
    chk(f"{twins.kind}: a cash sale paid by bank: the same answer", said[0] == said[1] and said[0].get("success"), said)
    chk(f"{twins.kind}: the app is told how it was paid",
        entry and [row["amount"] for row in entry["document"]["walk_in_payments"]], entry)
    twins.same_books("a cash sale paid by bank")
    # Its lines stay as they are: only what is written on it may change.
    save_note = {"action": "save_payment_note", "sale_id": entry["id"], "description": "paid in two parts",
                 "pdf_notes": {"note": "Thank you", "text_ids": []}}
    twins.save("the description of a sale paid by bank", SALE, save_note, reader=OPEN, number=entry["id"], saved=True)


def once_and_only_once(twins):
    app, t, line = twins.app.owner, twins.app.t, twins.line
    kind = twins.kind
    twins.buy(line(PHONE, 12, 700, *(f"ON-{n}" for n in range(1, 13))), date="2025-12-06")

    def held():
        """How much of everything a save touches there is."""
        return t.q("SELECT (SELECT count(*) FROM salesinvoices), (SELECT count(*) FROM journallines), "
                   "(SELECT count(*) FROM purchaseunits WHERE in_stock), (SELECT count(*) FROM activity_events), "
                   "(SELECT count(*) FROM mobile_requests)")[0]

    def grew(before):
        return [now - then for now, then in zip(held(), before)]

    def body(n, price=900, number=None, **more):
        return sale([line(PHONE, 1, price, f"ON-{n}")], number, **more)

    key, before = str(uuid4()), held()
    one = app.post(SALE, body(1), key=key).json()
    after = held()
    chk(f"{kind}: one save makes one sale, one activity and one key", grew(before)[0] == 1 and grew(before)[2:] == [-1, 1, 1],
        grew(before))
    again = app.post(SALE, body(1), key=key).json()
    chk(f"{kind}: the same save sent again is answered with the same sale",
        again.get("success") and again["sale_id"] == one["sale_id"] and again["entry"] == one["entry"], again)
    chk(f"{kind}: and saves nothing", held() == after, grew(after))
    other = app.post(SALE, body(2, 901), key=key)
    chk(f"{kind}: another sale with the same key is refused", other.status_code == 409 and held() == after, other.content)
    told = app.settle("sale", key).json()
    chk(f"{kind}: asked after a lost answer, the server knows the sale",
        told.get("saved") is True and told["entry"] == one["entry"], told)

    phones = [app.again() for _ in range(4)]
    key, before = str(uuid4()), held()
    said = alongside(*[lambda phone=phone: phone.post(SALE, body(2), key=key).json() for phone in phones])
    chk(f"{kind}: four copies at the same moment make one sale",
        len({one["sale_id"] for one in said}) == 1 and all(one["success"] for one in said)
        and grew(before)[0] == 1 and grew(before)[2:] == [-1, 1, 1], (said, grew(before)))

    key, before = str(uuid4()), held()
    told = app.settle("sale", key).json()
    chk(f"{kind}: a key nothing was saved with: not saved", told == {"status": "success", "saved": False}, told)
    chk(f"{kind}: asked twice, the same", app.settle("sale", key).json() == told)
    late = app.post(SALE, body(3), key=key)
    chk(f"{kind}: a late copy of it can then save nothing", late.status_code == 409 and grew(before) == [0, 0, 0, 0, 1],
        (late.content, grew(before)))

    key, before = str(uuid4()), held()
    refused = app.post(SALE, body(3, party="NOBODY"), key=key).json()
    chk(f"{kind}: a refused save leaves nothing, not even its key", not refused.get("success") and held() == before,
        (refused, grew(before)))
    chk(f"{kind}: and the same key saves it once it is right", app.post(SALE, body(3), key=key).json().get("success"))

    # The worker dies after the website's own code has finished, before the end of the transaction.
    key, before = str(uuid4()), held()
    with mock.patch("mobile.saving.entry_of", side_effect=RuntimeError("the worker died")):
        died = app.post(SALE, body(4), key=key)
    chk(f"{kind}: a worker that dies in the middle leaves nothing", died.status_code == 500 and held() == before,
        (died.content, grew(before)))
    chk(f"{kind}: and the entry can be sent again", app.post(SALE, body(4), key=key).json().get("success"))

    before = held()
    for name, response in (("without a key", app.post(SALE, body(5))),
                           ("with a key that is none", app.post(SALE, body(5), key="1")),
                           ("of a change without its version", app.post(SALE, body(1, 950, one["sale_id"]), key=str(uuid4()))),
                           ("that is no entry", app.post(SALE, [1], key=str(uuid4()))),
                           ("to an address the app does not save at",
                            app.post("/parties/add-new-party/", {"party_name": "X"}, key=str(uuid4())))):
        chk(f"{kind}: a save {name} is refused", response.status_code == 400 and held() == before,
            (response.status_code, response.content))


def changed_meanwhile(twins):
    app, site, t, line = twins.app.owner, Person(twins.app.company, superuser=True), twins.app.t, twins.line
    kind = twins.kind
    number = app.post(SALE, sale([line(PHONE, 1, 900, "ON-6")]), key=str(uuid4())).json()["sale_id"]

    def opened():
        return app.get(OPEN, action="current", current_id=number).headers["X-Financee-Go-Version"]

    version = opened()
    chk(f"{kind}: opened twice, the same version", version == opened())
    app.post(SALE, sale([line(PHONE, 1, 900, "ON-7")]), key=str(uuid4()))
    chk(f"{kind}: somebody else's sale does not change it", version == opened())
    theirs = site.post(SALE, sale([line(PHONE, 1, 955, "ON-6")], number)).json()
    chk(f"{kind}: somebody changes it on the website", theirs.get("success"), theirs)
    mine = app.post(SALE, sale([line(PHONE, 1, 977, "ON-6")], number), key=str(uuid4()), version=version)
    chk(f"{kind}: the change made from the old one is refused",
        mine.status_code == 409 and mine.json()["status"] == "stale" and "Someone changed" in mine.json()["message"], mine.content)
    gone = app.post(SALE, sale([], number, "delete"), key=str(uuid4()), version=version)
    chk(f"{kind}: so is deleting it", gone.status_code == 409, gone.content)
    chk(f"{kind}: theirs is still there", t.one("SELECT unit_price FROM salesitems WHERE sales_invoice_id = %s", [number]) == 955)
    done = app.post(SALE, sale([line(PHONE, 1, 977, "ON-6")], number), key=str(uuid4()), version=opened()).json()
    chk(f"{kind}: opened again, it can be changed", done.get("success") and done["entry"]["version"] == opened(), done)
    version = opened()
    site.post(SALE, sale([], number, "delete"))
    mine = app.post(SALE, sale([line(PHONE, 1, 978, "ON-6")], number), key=str(uuid4()), version=version)
    chk(f"{kind}: deleted meanwhile, it is not made again", mine.status_code == 409 and mine.json()["status"] == "deleted",
        mine.content)

    # Two phones, the same last pieces.
    left = t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                 "WHERE u.in_stock AND pi.item_id = item_id_for_name(%s)", [PHONE])
    serials = [row[0] for row in t.q("SELECT u.serial_number FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                                     "WHERE u.in_stock AND pi.item_id = item_id_for_name(%s)", [PHONE])]
    rivals = [Person(twins.app.company, in_app=True, superuser=True) for _ in range(3)]
    said = alongside(*[lambda one=one: one.post(SALE, sale([line(PHONE, left, 990, *serials)]), key=str(uuid4())).json()
                       for one in rivals])
    chk(f"{kind}: three phones sell the same last pieces: one does", sum(one.get("success") is True for one in said) == 1, said)
    chk(f"{kind}: the others are told why", all(one.get("message") and "unexpected" not in one["message"].lower()
                                                for one in said), said)


def out_of_reach(twins):
    app, t, line, kind = twins.app.owner, twins.app.t, twins.line, twins.kind
    twins.buy(line(PHONE, 4, 700, *(f"RE-{n}" for n in range(1, 5))), date="2025-12-07")
    key = str(uuid4())
    one = app.post(SALE, sale([line(PHONE, 1, 900, "RE-1")]), key=key).json()
    colleague = Person(twins.app.company, in_app=True, superuser=True)
    asked = colleague.settle("sale", key)
    chk(f"{kind}: a colleague cannot ask about my save", asked.status_code == 409 and b"entry" not in asked.content, asked.content)
    copied = colleague.post(SALE, sale([line(PHONE, 1, 900, "RE-1")]), key=key)
    chk(f"{kind}: nor be answered with it", copied.status_code == 409 and b"entry" not in copied.content, copied.content)

    # The other company has a sale with this number too.
    stranger = Person(twins.site.company, in_app=True, superuser=True)
    told = stranger.settle("sale", key).json()
    chk(f"{kind}: in another company the key was never used", told.get("saved") is False, told)
    before = t.q("SELECT count(*), sum(total_amount) FROM salesinvoices")
    stranger.post(SALE, sale([], one["sale_id"], "delete"), key=str(uuid4()), version=one["entry"]["version"])
    chk(f"{kind}: a stranger with my number and version touches nothing of mine",
        t.q("SELECT count(*), sum(total_amount) FROM salesinvoices") == before)
    stranger.headers[APP_HEADER] = app.headers[APP_HEADER]
    scope = stranger.post(SALE, sale([line(PHONE, 1, 900, "RE-2")]), key=str(uuid4()))
    chk(f"{kind}: my code from another sign-in is refused", scope.status_code == 409 and scope.json()["status"] == "changed",
        scope.content)

    lines = [line(PHONE, 1, 900, "RE-3")]
    for name, person, allowed in (
            ("no right to sales", Person(twins.app.company, in_app=True), False),
            ("only the right to look", Person(twins.app.company, "view_sale", in_app=True), False),
            ("every right, in the group that may only look",
             Person(twins.app.company, "view_sale", "create_sale", in_app=True, groups=("view_only_users",)), False),
            ("the right to sell", Person(twins.app.company, "view_sale", "create_sale", in_app=True), True)):
        said = person.post(SALE, sale(lines), key=str(uuid4()))
        chk(f"{kind}: somebody with {name} {'can' if allowed else 'cannot'} sell",
            (said.json().get("success") is True) == allowed, said.content)
    seller = Person(twins.app.company, "view_sale", "create_sale", in_app=True)
    key = str(uuid4())
    seller.post(SALE, sale([line(PHONE, 1, 900, "RE-4")]), key=key)
    seller.user.user_permissions.remove(*Permission.objects.filter(codename__in=("view_sale", "create_sale")))
    told = seller.settle("sale", key).json()
    chk(f"{kind}: who may no longer see sales is told the number, not the sale",
        told.get("saved") is True and told["entry"]["id"] and told["entry"]["document"] is None, told)
    before = t.one("SELECT count(*) FROM mobile_requests")
    plain = Person(twins.app.company, superuser=True).post(SALE, sale([line(PHONE, 1, 900, "RE-2")]), key=str(uuid4())).json()
    chk(f"{kind}: the website's own requests do not come through here", plain.get("success") and "entry" not in plain
        and t.one("SELECT count(*) FROM mobile_requests") == before, plain)


def no_generated_serial(twins):
    if twins.kind == "serial":
        return
    app = twins.app.owner
    last = twins.app.t.one("SELECT max(sales_invoice_id) FROM salesinvoices")
    answers = [app.get(OPEN, action="current", current_id=n).content for n in range(1, last + 1)]
    said = app.post(SALE, sale([twins.line(CABLE, 1, 95)]), key=str(uuid4()))
    chk(f"{twins.kind}: no answer names a generated serial", said.json().get("success") and
        not any(GENERATED.search(answer) for answer in [*answers, said.content]), said.content)
    pieces = twins.app.t.one("SELECT count(*) FROM purchaseunits WHERE serial_number LIKE 'AS-%%'")
    chk(f"{twins.kind}: though the company has them", pieces, pieces)


def the_screen(twins):
    company, t, kind = twins.app.company, twins.app.t, twins.kind
    # A version with an address and texts, as the Settings page saves it.
    t.exec("SELECT save_invoice_pdf_settings(%s::jsonb, %s)", [json.dumps({
        "address": "", "phone": "", "email": "", "version": t.one("SELECT invoice_pdf_settings_json()->'version'"),
        "texts": [{"title": "Warranty", "body": "One year.", "on_new_sales": True}]}), t.user_id])
    page = Person(company, superuser=True).get(SALE).content.decode()

    def written(name):
        found = re.search(rf'<script id="{name}" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found[1]) if found else {}
    website = {
        "status": "success",
        "parties": t.one("SELECT json_agg(party_name ORDER BY party_name) FROM parties WHERE NOT COALESCE(is_cash, false)"),
        "items": written("auto-serials-data").get("stock") or written("auto-serial-items-data").get("items") or [],
        "banks": [] if kind == "quantity" else [
            {"key": html.unescape(key), "name": html.unescape(name)} for key, name in re.findall(
                r'<option value="([^"]+)">([^<]+)</option>', page.partition('id="walkInBank"')[2].partition("</select>")[0])],
        "texts": written("invoice-notes-data")["texts"],
    }
    told = twins.app.owner.get(SCREEN)
    chk(f"{kind}: the app's Sale screen is given what the page carries", told.json() == website, (told.json(), website))
    chk(f"{kind}: which is something", website["texts"] and (website["items"] or kind == "serial")
        and (website["banks"] or kind == "quantity"), website)
    chk(f"{kind}: and never a generated serial", not GENERATED.search(told.content))
    offered = twins.app.owner.get("/parties/autocomplete-party", term="").json()
    chk(f"{kind}: its parties are those the page's box offers", offered and offered == website["parties"][:10], offered)

    for name, person in (("may look at sales", Person(company, "view_sale", in_app=True)),
                         ("may not", Person(company, in_app=True))):
        opens, said = person.get(SALE).status_code == 200, person.get(SCREEN)
        chk(f"{kind}: somebody who {name} gets it as they get the page",
            (said.status_code == 200) == opens and ("items" in said.json()) == opens == (name != "may not"), said.content)
        if opens:
            chk(f"{kind}: without the parties, which they may not see there either", said.json()["parties"] is None
                and person.get("/parties/autocomplete-party", term="").status_code == 403, said.content)
    outside = Person(company, superuser=True)
    outside.user.is_superuser = False
    outside.user.save()
    outside.user.user_permissions.set(Permission.objects.filter(codename="view_sale"))
    chk(f"{kind}: who may see sales but not use the app is refused", outside.get(SCREEN).status_code == 403)
    nobody = twins.app.owner.again()
    nobody.client.logout()
    chk(f"{kind}: signed out, there is nothing", nobody.get(SCREEN).status_code == 401)
    chk(f"{kind}: a screen there is not", twins.app.owner.get("/mobile/api/screen/nothing/").status_code == 404)
    before = company.disabled_features
    Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app(["sales"], True))
    closed = twins.app.owner.get(SCREEN)
    Company.objects.filter(pk=company.pk).update(disabled_features=before)
    chk(f"{kind}: with sales switched off it is refused", closed.status_code == 403 and b"items" not in closed.content,
        closed.content)


def run(twins):
    same_as_the_website(twins)
    once_and_only_once(twins)
    changed_meanwhile(twins)
    out_of_reach(twins)
    no_generated_serial(twins)
    the_screen(twins)


if __name__ == "__main__":
    twins_run(run, "sales in the phone app")
