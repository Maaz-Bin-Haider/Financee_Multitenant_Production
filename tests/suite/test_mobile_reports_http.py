#!/usr/bin/env python3
"""The accounts reports and the lists of Invoices & Bills in the phone app, and the same on the website.

* the same figures for the same person, company and moment, for each kind of company, and none of another company's,
  which has parties, items and numbers of the same names;
* refused to exactly the people the website refuses, and where the company has the report switched off;
* never a serial the system made.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_reports_http.py [serial|quantity|mixed]
"""
import json

from django.core.serializers.json import DjangoJSONEncoder

from _mobile_twins import (
    BANK, CABLE, CUSTOMER, GENERATED, PHONE, VENDOR, Form, Person, chk, twins_run, written)
from mobile import shown
from spotlight.policy import PAGES
from tenancy.features import with_phone_app
from tenancy.models import Company

EXPENSE, YEAR = "TWIN FREIGHT", {"from_date": "2025-01-01", "to_date": "2025-12-31"}
LATER = {"from_date": "2025-12-05", "to_date": "2025-12-31"}
AT = "/accountsReports/"
# (the page, its address after /accountsReports/, what it is asked, what must be in the answer)
ACCOUNTS = (
    ("ledger", "detailed-ledger/", {"party_name": CUSTOMER, **YEAR}, CUSTOMER),
    ("ledger", "detailed-ledger/", {"party_name": VENDOR, **LATER}, "running_balance"),
    ("ledger2", "detailed-ledger2/", {"party_name": CUSTOMER, **YEAR}, PHONE),
    ("ledger2", "detailed-ledger2/", {"party_name": VENDOR, **LATER}, "running_balance"),
    ("cash", "cash-ledger/", YEAR, "by hand"),
    ("trial", "trial-balance/?include_totals=1", {}, "total_debit"),
    ("receivable", "accounts-receivable/", {}, CUSTOMER),
    ("payable", "accounts-payable/", {}, VENDOR),
    ("banks", "bank-accounts/", {}, BANK),
    ("expenses", "expenses/", {}, EXPENSE),
    ("expenses", "expenses/", YEAR, "spent"),
)
BANKS = ("view_accounts_reports_page", "view_receivable", "view_payable")
REFUSED = (
    ("detailed-ledger/", {"party_name": "", **YEAR}), ("detailed-ledger2/", {"party_name": CUSTOMER, "from_date": "", "to_date": ""}),
    ("cash-ledger/", {"from_date": "31.12.2025", "to_date": "2025-12-31"}),
    ("expenses/", {"from_date": "2025-12-31", "to_date": "2025-01-01"}))


def prepared(twin, twins, more):
    """Bills, sales, money and an expense. ``more`` makes the figures of one company others than those of the other."""
    twin.t.add_party("Expense", name=EXPENSE)
    if twins.kind != "quantity":
        twin.t.exec("SELECT set_invoice_allocations_enabled(true, 'twins', 'disposable company')")
    twin.t.exec("SELECT set_landed_cost_settings('{\"attach_enabled\": true}'::jsonb, 'twins', 'disposable company')")
    bill = [twins.line(PHONE, 2, 700 + more, "RP-1", "RP-2"), twins.line(CABLE, 4, 50, "RC-1", "RC-2", "RC-3", "RC-4")]
    twin.beforehand("/purchase/purchasing/", {
        "party_name": VENDOR, "purchase_date": "2025-12-01", "action": "submit", "description": "first", "purchase_type": "credit",
        "items": [{**line, "serials": [{"serial": one, "comment": ""} for one in line["serials"]]} if "serials" in line else line
                  for line in bill]})
    for day, item, price, serial, kind in (("2025-12-04", PHONE, 1000, "RP-1", "credit"), ("2025-12-06", CABLE, 90, "RC-1", "credit"),
                                           ("2025-12-07", CABLE, 95, "RC-2", "cash")):
        twin.beforehand("/sale/sales/", {
            "sale_id": None, "party_name": CUSTOMER, "sale_date": day, "action": "submit", "description": "",
            "items": [twins.line(item, 1, price + more, serial)], "sale_type": kind})

    def money(app, kind, day, sides, amount):
        twin.beforehand(f"/{app}/{kind}/", Form({
            "action": "submit", "current_id": "", f"{kind}_date": day, "amount": amount, "description": "by hand", **sides}))
    money("receipts", "receipt", "2025-12-05", {"search_name": CUSTOMER}, str(400 + more))
    money("payments", "payment", "2025-12-08", {"search_name": VENDOR}, "500")
    money("payments", "payment", "2025-12-08", {"search_name": EXPENSE}, str(90 + more))
    money("contra", "contra", "2025-12-09", {"from_search_name": CUSTOMER, "to_search_name": BANK}, str(100 + 3 * more))


def switched_off(company, feature, ask):
    before = company.disabled_features
    Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app([feature], True))
    try:
        return ask()
    finally:
        Company.objects.filter(pk=company.pk).update(disabled_features=before)


def accounts(twins, site):
    kind, app, company = twins.kind, twins.app.owner, twins.app.company
    for page, path, body, inside in ACCOUNTS:
        name = f"{kind}: {path} {'of the year' if body.get('from_date') == '2025-01-01' else ''}"
        theirs, mine = site.post(AT + path, body), app.post(AT + path, body)
        chk(f"{name}: the same figures", mine.status_code == theirs.status_code == 200 and mine.json() == theirs.json(),
            (theirs.content, mine.content))
        chk(f"{name}: with what was entered", inside in mine.content.decode(), mine.content)
        chk(f"{name}: no generated serial", not GENERATED.search(mine.content), mine.content)
        chk(f"{name}: and with what Team Activity is told by, as on the website",
            ("X-Activity-Export" in mine.headers) == ("X-Activity-Export" in theirs.headers) == (page != "banks"))
        # The other company has the same names, and other amounts.
        stranger = Person(twins.site.company, superuser=True, in_app=True).post(AT + path, body)
        chk(f"{name}: another company has its own", stranger.status_code == 200 and stranger.json() != mine.json(), stranger.content)
        rights = BANKS if page == "banks" else PAGES[page].perms
        for who, given in (("the rights", rights), ("one right less", rights[:-1]), ("no right", ())):
            person, plain = Person(company, *given, in_app=True), Person(company, *given)
            told, there = person.post(AT + path, body), plain.post(AT + path, body)
            chk(f"{name}: somebody with {who} gets it as on the website",
                (told.status_code == 200) == (there.status_code == 200) == (who == "the rights"), (there.status_code, told.content))
        feature = "accounts_reports." + path.split("/")[0].replace("-", "_")
        closed = switched_off(company, feature, lambda: app.post(AT + path, body))
        chk(f"{name}: switched off for the company, it is refused", closed.status_code == 403 and inside.encode() not in closed.content,
            closed.content)
    for path, body in REFUSED:
        theirs, mine = site.post(AT + path, body), app.post(AT + path, body)
        chk(f"{kind}: {path} {body}: the same refusal", mine.status_code == theirs.status_code == 400 and mine.json() == theirs.json(),
            (theirs.content, mine.content))


def ledger_names(twins):
    """The box for a party of the two ledgers offers the cash accounts too."""
    kind, app, t = twins.kind, twins.app.owner, twins.app.t
    everyone = t.one("SELECT json_agg(party_name ORDER BY party_name) FROM parties")
    for name, feature in (("ledger", "detailed_ledger"), ("ledger2", "detailed_ledger2")):
        address = f"/mobile/api/screen/{name}/"
        told = app.get(address).json()
        chk(f"{kind}: {name}: every party can be chosen", told == {"status": "success", "parties": everyone}, told)
        some = Person(twins.app.company, *PAGES[name].perms, in_app=True).get(address)
        chk(f"{kind}: {name}: who may not see parties gets no names", some.json() == {"status": "success", "parties": None}, some.content)
        none = Person(twins.app.company, "view_party", in_app=True).get(address)
        chk(f"{kind}: {name}: who may not open it gets nothing", none.status_code == 403, none.content)
        closed = switched_off(twins.app.company, f"accounts_reports.{feature}", lambda: app.get(address))
        chk(f"{kind}: {name}: switched off for the company, it is refused", closed.status_code == 403, closed.content)
    found = app.get("/parties/autocomplete-party", term="", include_cash="1").json()
    chk(f"{kind}: the names the website's box offers are among them", found and set(found) <= set(everyone), found)


def allocations(twins, site):
    """The list of what is not settled, which the website only draws."""
    kind, app, address = twins.kind, twins.app.owner, "/invoice-allocations/"
    if kind == "quantity":
        chk("quantity: no list of allocations", app.get(address).status_code == site.get(address).status_code == 404)
        return
    for asked in ({}, {"kind": "purchase"}, {"status": "all"}, {"status": "all", "q": CUSTOMER.lower()}, {"status": "settled"},
                  {"kind": "purchase", "status": "unverified"}, {"q": "1"}, {"page": "2"}, {"page": "x"}):
        page, told = site.get(address, **asked), app.get(address, **asked)
        theirs = {"status": "success", **shown.PAGES[page.template_name](page.context_data)}
        chk(f"{kind}: allocations {asked}: the app is given what the page holds", told.status_code == 200
            and told.json() == json.loads(json.dumps(theirs, cls=DjangoJSONEncoder)), (theirs, told.content))
        html = page.content.decode()
        chk(f"{kind}: allocations {asked}: and the page shows it", all(
            f"#{row['id']}" in html and row["party"] in html and row["total"] in html for row in told.json()["rows"]))
        chk(f"{kind}: allocations {asked}: no generated serial", not GENERATED.search(told.content))
    chk(f"{kind}: something waits to be settled", len(app.get(address).json()["rows"]) >= 2)
    for asked in ({"kind": "receipt"}, {"status": "nothing"}):
        chk(f"{kind}: allocations {asked}: there is no such list", app.get(address, **asked).status_code == site.get(address, **asked).status_code
            == 404)
    for who, rights in (("the reports, and the sales", ("view_accounts_reports_page", "view_sale")), ("the sales only", ("view_sale",)),
                        ("the reports only", ("view_accounts_reports_page",))):
        person, plain = Person(twins.app.company, *rights, in_app=True), Person(twins.app.company, *rights)
        for asked in ({}, {"kind": "purchase"}):
            told, there = person.get(address, **asked), plain.get(address, **asked)
            chk(f"{kind}: allocations {asked}: somebody with {who}", (told.status_code == 200) == (there.status_code == 200)
                == (len(rights) == 2 and not asked), (there.status_code, told.content[:300]))


def invoices(twins, site):
    kind, app = twins.kind, twins.app.owner
    for what, party in (("sales", CUSTOMER), ("purchases", VENDOR)):
        address = f"/invoices-and-bills/{what}/"
        for asked in ({}, {"from": "2025-12-05", "to": "2025-12-31"}, {"q": party.lower()}, {"q": "NOBODY"}, {"from": "2025-12-31", "to": "2025-12-01"}):
            theirs, mine = site.get(f"{address}list/", **asked), app.get(f"{address}list/", **asked)
            chk(f"{kind}: {what} {asked}: the same list", mine.status_code == theirs.status_code and mine.json() == theirs.json(),
                (theirs.content, mine.content))
            chk(f"{kind}: {what} {asked}: no generated serial", not GENERATED.search(mine.content))
        for row in app.get(f"{address}list/").json()["rows"]:
            theirs, mine = site.get(f"{address}{row['id']}/"), app.get(f"{address}{row['id']}/")
            chk(f"{kind}: {what} #{row['id']}: the same document", mine.status_code == 200 and mine.json() == theirs.json(), mine.content)
            chk(f"{kind}: {what} #{row['id']}: no generated serial", not GENERATED.search(mine.content))
        right = f"view_{what[:-1]}"
        for given in ((right,), ()):
            told = Person(twins.app.company, *given, in_app=True).get(f"{address}list/")
            chk(f"{kind}: {what}: {'who may open its page' if given else 'nobody else'} gets the list",
                (told.status_code == 200) == bool(given), told.content[:300])


def linked_expenses(twins, site):
    kind, app = twins.kind, twins.app.owner
    page, told = site.get("/invoices-and-bills/linked-expenses/").content.decode(), app.get("/mobile/api/screen/list_linked_expenses/")
    data = written(page, "landed-cost-reports-data")
    expected = {"status": "success", **{key: value for key, value in (data or {}).get("report", {}).items() if key != "data_url"}}
    chk(f"{kind}: linked expenses: the app is given what the page carries", data and told.json() == expected, (told.content, expected))
    chk(f"{kind}: linked expenses: which says whether there are serials", bool(told.json().get("no_serials")) == (kind == "quantity"))
    for asked in ({"from": "2025-12-01", "to": "2025-12-31"}, {"from": "2025-12-01", "to": "2025-12-31", "party": EXPENSE, "status": "unattached"},
                  {"from": "", "to": ""}):
        theirs, mine = site.get("/landed-cost/lookup/report/", **asked), app.get("/landed-cost/lookup/report/", **asked)
        chk(f"{kind}: linked expenses {asked}: the same", mine.status_code == theirs.status_code and mine.json() == theirs.json(),
            (theirs.content, mine.content))
    chk(f"{kind}: linked expenses: the paid expense is there", len(app.get(
        "/landed-cost/lookup/report/", **{"from": "2025-12-01", "to": "2025-12-31"}).json()["rows"]) == 1)
    none = Person(twins.app.company, "view_stock_reports_page", in_app=True).get("/mobile/api/screen/list_linked_expenses/")
    chk(f"{kind}: linked expenses: who sees no voucher gets nothing", none.status_code == 403, none.content)


def run(twins):
    prepared(twins.site, twins, 7)
    prepared(twins.app, twins, 0)
    site = Person(twins.app.company, superuser=True)
    accounts(twins, site)
    ledger_names(twins)
    allocations(twins, site)
    invoices(twins, site)
    linked_expenses(twins, site)


if __name__ == "__main__":
    twins_run(run, "accounts reports and invoice lists in the phone app")
