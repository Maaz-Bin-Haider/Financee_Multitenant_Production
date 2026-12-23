#!/usr/bin/env python3
"""The stock, sales and monthly reports in the phone app, and the same on the website.

* the same figures for the same person, company and moment, for each kind of company, and none of another company's,
  which has parties, items, serials and numbers of the same names;
* refused to exactly the people the website refuses, and where the company has the report switched off or its kind of
  stock has none;
* never a serial the system made.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_stock_reports_http.py [serial|quantity|mixed]
"""
from uuid import uuid4

from _mobile_twins import CABLE, CUSTOMER, GENERATED, PHONE, Person, chk, twins_run, written
from spotlight.policy import PAGES
from tenancy.features import feature_for_path
from test_mobile_reports_http import EXPENSE, YEAR, prepared, switched_off

AT, SALES = "/accountsReports/", "/sales-reports/api/"
DAYS = {"from": "2025-12-01", "to": "2025-12-31"}
NONE = None  # nothing a serial or an item of that name would show
# (the page, its address, what it is asked, what must be in the answer)
STOCK = (
    ("stock", "stock-summary/", {}, PHONE), ("stock_serial", "stock-report/", {}, PHONE),
    ("worth", "stock-worth-report/", {}, PHONE),
    ("history", "item-history/", {"item_name": PHONE, **YEAR}, "SALE"),
    ("history", "item-history/", {"item_name": CABLE, "from_date": "2025-12-05", "to_date": "2025-12-31"}, CUSTOMER),
    ("detail", "item-detail/", {"item_name": PHONE}, "RP-2"),
    ("serial", "serial-ledger/", {"serial": "RP-1"}, CUSTOMER), ("serial", "serial-ledger/", {"serial": "NOBODY"}, NONE),
    ("serial_flag", "serial-ledger-sold-flag/", {"serial": "RP-1"}, PHONE),
    ("serial_purchase", "serial-ledger-purchase-only/", {"serial": "RP-1"}, PHONE),
    ("serial_sale", "serial-ledger-sale-only/", {"serial": "RP-1"}, PHONE),
    ("last_purchase", "item-last-purchase/", {}, PHONE), ("last_sale", "item-last-sale/", {}, PHONE),
    ("position", "monthly-position/", {"as_of_date": "2025-12-31"}, "net_position"),
    ("income", "monthly-income/", {"from_date": "2025-12-01", "to_date": "2025-12-31"}, "profit_loss"),
)
REFUSED = (
    ("item-history/", {"item_name": PHONE, "from_date": "x", "to_date": ""}),
    ("item-detail/", {"item_name": ""}), ("serial-ledger/", {"serial": ""}), ("serial-ledger-sale-only/", {}),
    ("monthly-position/", {"as_of_date": "31.12.2025"}), ("monthly-income/", {"from_date": "x", "to_date": "2025-12-01"}))
FIGURES = ("summary", "product-profitability", "customer-profitability", "sales-by-product", "sales-by-customer", "sale-wise",
           "trend", "invoice-register")
# What a company that enters everything by quantity has no use for: each of them is about serials.
SERIALS_ONLY = ("stock_serial", "detail", "serial", "serial_flag", "serial_purchase", "serial_sale")


def told(name, theirs, mine):
    chk(f"{name}: the same answer", mine.status_code == theirs.status_code and mine.json() == theirs.json(),
        (theirs.status_code, theirs.content[:600], mine.status_code, mine.content[:600]))
    chk(f"{name}: no generated serial", not GENERATED.search(mine.content), mine.content[:600])


def held(twins, site, name, page, ask, inside):
    """One report: what it says, whose it is, and who is refused."""
    app, company = twins.app.owner, twins.app.company
    theirs, mine = ask(site), ask(app)
    told(name, theirs, mine)
    if twins.kind == "quantity" and page in SERIALS_ONLY:
        chk(f"{name}: a company without serials has no such report", mine.status_code == 403, mine.content[:300])
        return
    chk(f"{name}: with what was entered", mine.status_code == 200 and (inside is NONE or inside in mine.content.decode()),
        mine.content[:600])
    chk(f"{name}: and with what Team Activity is told by, as on the website",
        ("X-Activity-Export" in mine.headers) == ("X-Activity-Export" in theirs.headers))
    if inside is not NONE:
        stranger = ask(Person(twins.site.company, superuser=True, in_app=True))
        chk(f"{name}: another company has its own", stranger.status_code == 200 and (
            stranger.json() != mine.json() or page in ("stock", "stock_serial", "detail")), stranger.content[:300])
    target = PAGES[page]
    for who, given in (("the rights", target.perms), ("one right less", target.perms[:-1]), ("no right", ())):
        one, there = ask(Person(company, *given, in_app=True)), ask(Person(company, *given))
        chk(f"{name}: somebody with {who} gets it as on the website",
            (one.status_code == 200) == (there.status_code == 200) == (who == "the rights"), (there.status_code, one.content[:300]))
    closed = switched_off(company, target.feature or feature_for_path(target.path), lambda: ask(app))
    chk(f"{name}: switched off for the company, it is refused", closed.status_code == 403, closed.content[:300])


def reports(twins, site):
    for page, path, body, inside in STOCK:
        what = body.get("serial") or body.get("item_name") or ""
        held(twins, site, f"{twins.kind}: {path} {what}", page, lambda who, path=path, body=body: who.post(AT + path, body), inside)
    for path, body in REFUSED:
        theirs, mine = site.post(AT + path, body), twins.app.owner.post(AT + path, body)
        told(f"{twins.kind}: {path} {body}", theirs, mine)
        chk(f"{twins.kind}: {path} {body}: refused", mine.status_code in (400, 403), mine.content[:300])
    pages = {target.report: page for page, target in PAGES.items() if target.path == "/sales-reports/"}
    for path in FIGURES:
        held(twins, site, f"{twins.kind}: sales {path}", pages[path.replace("-", "_")],
             lambda who, path=path: who.get(f"{SALES}{path}/", **DAYS), "2025-12-01")
    for asked in ({**DAYS, "granularity": "week"}, {**DAYS, "granularity": "month"}, {**DAYS, "granularity": "x"}, {}, {"from": "x"},
                  {"from": "2025-12-31", "to": "2025-12-01"}):
        told(f"{twins.kind}: sales trend {asked}", site.get(f"{SALES}trend/", **asked), twins.app.owner.get(f"{SALES}trend/", **asked))
    said = twins.app.owner.get(f"{SALES}sale-wise/", **DAYS).json()
    chk(f"{twins.kind}: each sale is in the profit by sale", len(said["rows"]) == 3, said)


def screens(twins, site):
    """What the website writes into a stock report's page, and what the app is given for it."""
    kind, app, company = twins.kind, twins.app.owner, twins.app.company
    for page in ("stock", "stock_serial", "history", "detail", "serial", "serial_flag", "serial_purchase", "serial_sale"):
        address, target = f"/mobile/api/screen/{page}/", PAGES[page]
        if kind == "quantity" and page in SERIALS_ONLY:
            chk(f"{kind}: {page}: no such page", app.get(address).status_code == 403)
            continue
        html, said = site.get(target.path).content.decode(), app.get(address).json()
        located, costed = written(html, "stock-location-reports-data"), written(html, "landed-cost-reports-data")
        report = target.path.strip("/").split("/")[-1]
        chk(f"{kind}: {page}: whether it shows locations, as on the website", said["places"] == bool(
            located and report in (*located["stock_reports"], *located["serial_reports"])), (said, located))
        cost = site.get("/landed-cost/lookup/serial-cost/", report=report, serial="RP-1")
        chk(f"{kind}: {page}: and whether it shows costs", said["costs"] == (cost.status_code == 200) and (costed or not said["costs"]),
            (said, cost.content))
        if page in ("history", "detail"):
            chk(f"{kind}: {page}: every item can be chosen", said["names"] == sorted([PHONE, CABLE]), said)
            some = Person(company, *target.perms, in_app=True).get(address).json()
            chk(f"{kind}: {page}: who may not see items gets no names", some["names"] is None, some)
        none = Person(company, "view_item", in_app=True).get(address)
        chk(f"{kind}: {page}: who may not open it gets nothing", none.status_code == 403, none.content)


def places(twins, site):
    """Where each piece is, in a company that keeps its stock by location."""
    kind, app, address = twins.kind, twins.app.owner, "/stock-locations/reports/"
    asked = [("stock/", {"report": "stock-summary"}), ("stock/", {"report": "stock-report"}), ("stock/", {"report": "item-detail", "item": PHONE}),
             ("stock/", {"report": "nothing"}), ("transfers/", DAYS), ("transfers/", {**DAYS, "state": "in_shipping"}),
             ("transfers/", {**DAYS, "serial": "RP-2"}), ("transfers/", {**DAYS, "location": "2"}), ("transfers/", {"from": "x"}),
             *(("serial/", {"report": report, "serial": serial}) for serial in ("RP-2", "NOBODY") for report in (
                 "serial-ledger", "serial-ledger-sold-flag", "serial-ledger-purchase-only", "serial-ledger-sale-only"))]
    if kind != "serial":
        for path, what in asked:
            one = app.get(address + path, **what)
            chk(f"{kind}: {path} {what}: no locations, no answer", one.status_code == site.get(address + path, **what).status_code == 403)
        chk(f"{kind}: and no transfers report", app.get("/mobile/api/screen/stock_transfers/").status_code == 403
            and "stock_transfers" not in app.get("/mobile/api/start/").json()["pages"])
        return
    for twin in twins.both:
        twin.t.exec("SELECT set_stock_location_settings('{\"enabled\": true, \"starting_location\": \"Main\"}'::jsonb, 'twins', "
                    "'disposable company')")
        twin.beforehand("/stock-locations/locations/save/", {"name": "Shop"})
        twin.beforehand("/stock-locations/transfers/create/", {
            "from_id": 1, "to_id": 2, "ship_date": "2025-12-10", "note": "", "serials": ["RP-2", "RC-3"], "request_key": str(uuid4())})
    for path, what in asked:
        told(f"{kind}: {path} {what}", site.get(address + path, **what), app.get(address + path, **what))
    listed = app.get(f"{address}transfers/", **DAYS).json()
    chk(f"{kind}: both pieces are on their way", listed["totals"]["in_shipping"] == 2 and len(listed["rows"]) == 2, listed)
    page = written(site.get("/accountsReports/stock-summary/").content.decode(), "stock-location-reports-data")
    said = app.get("/mobile/api/screen/stock_transfers/").json()
    chk(f"{kind}: the transfers report is given what the page carries", said == {
        "status": "success", **{name: value for name, value in page["report"].items() if name != "data_url"}}, (said, page))
    chk(f"{kind}: and is in the menu", app.get("/mobile/api/start/").json()["pages"].get("stock_transfers"))
    for rights in (("view_stock_reports_page", "view_stock_transfer"), ("view_stock_reports_page",), ("view_stock_transfer",)):
        person, plain = Person(twins.app.company, *rights, in_app=True), Person(twins.app.company, *rights)
        chk(f"{kind}: the transfers report for somebody with {rights}", (person.get(f"{address}transfers/", **DAYS).status_code == 200)
            == (plain.get(f"{address}transfers/", **DAYS).status_code == 200) == ("stock_transfers" in person.get("/mobile/api/start/").json()["pages"])
            == (person.get("/mobile/api/screen/stock_transfers/").status_code == 200) == (len(rights) == 2))


def costs(twins, site):
    """What a piece cost in the end, under its ledger."""
    kind, app = twins.kind, twins.app.owner
    for report in ("serial-ledger", "serial-ledger-sold-flag", "serial-ledger-purchase-only", "serial-ledger-sale-only", "nothing"):
        for serial in ("RP-1", "RP-2", "NOBODY"):
            asked = {"report": report, "serial": serial}
            told(f"{kind}: cost {asked}", site.get("/landed-cost/lookup/serial-cost/", **asked),
                 app.get("/landed-cost/lookup/serial-cost/", **asked))
    one = app.get("/landed-cost/lookup/serial-cost/", report="serial-ledger", serial="RP-1")
    chk(f"{kind}: a piece's cost is told where there are serials", (one.status_code == 200) == (kind != "quantity"), one.content)


def run(twins):
    prepared(twins.site, twins, 7)
    prepared(twins.app, twins, 0)
    site = Person(twins.app.company, superuser=True)
    reports(twins, site)
    screens(twins, site)
    costs(twins, site)
    places(twins, site)
    if twins.kind == "serial":
        screens(twins, site)


if __name__ == "__main__":
    twins_run(run, "stock, sales and monthly reports in the phone app")
