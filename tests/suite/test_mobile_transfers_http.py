#!/usr/bin/env python3
"""Stock locations in the phone app, and the same on the website (mobile/saving.py).

Pieces are shipped from one location and received at another. Nothing is posted and no stock changes.
* the same answers, places, history and books after every step and every refusal;
* one press of Save counts once, and a transfer somebody else has received from meanwhile is not received twice;
* a company that never had locations is refused them in the app as on the website.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_transfers_http.py [serial|quantity|mixed]
"""
from uuid import NAMESPACE_URL, uuid4, uuid5

from _mobile_twins import CABLE, CUSTOMER, PHONE, Paper, Person, chk, every_document, twins_run, written

PAGE, SCREEN = "/stock-locations/", "/mobile/api/screen/transfer/"
CREATE, OPEN = "/stock-locations/transfers/create/", "/stock-locations/lookup/transfer/{}/"
CHECK, SAVE, LIST = "/stock-locations/lookup/serials/", "/stock-locations/locations/save/", "/stock-locations/lookup/transfers/"


def step(number, name):
    return f"/stock-locations/transfers/{number}/{name}/"


def shipped(*serials, here=1, there=2, day="2025-12-10", note="", key=None):
    return {"from_id": here, "to_id": there, "ship_date": day, "note": note, "serials": list(serials),
            "request_key": key or str(uuid4())}


def both(twins, name, ask):
    said = [ask(twin.owner) for twin in twins.both]
    chk(f"{twins.kind}: {name}: the same in the app", said[0].status_code == said[1].status_code
        and said[0].json() == said[1].json(), [one.content for one in said])
    return said[1].json()


def carried(twins, person, name):
    """What the website writes into its page, and what the app is given."""
    site = Person(twins.app.company, superuser=person is None) if person is None else person
    page, told = site.get(PAGE), (twins.app.owner if person is None else person).get(SCREEN)
    opens = page.status_code == 200
    data = written(page.content.decode(), "stock-locations-data") if opens else None
    expected = opens and {
        "status": "success", "enabled": "stock-locations-notice" not in page.content.decode(), "manages": data["can_manage"],
        "locations": data["locations"],
        "transfers": data["transfers"] and {key: data["transfers"][key] for key in ("can_ship", "can_receive", "company", "limit")}}
    chk(f"{twins.kind}: {name} is given what the page carries, or neither", (told.status_code == 200) == opens
        and (not opens or told.json() == expected), (page.status_code, told.content, expected))
    return told


def locations(twins):
    """The list of locations: no key, because a name is given only once."""
    def save(name, body, ok):
        said = both(twins, name, lambda owner: owner.post(SAVE, body))
        chk(f"{twins.kind}: {name}: {'saved' if ok else 'refused'}", said["ok"] == ok, said)
        twins.same_books(name)
    save("a second location", {"name": "Shop"}, True)
    save("a third", {"name": "Depot"}, True)
    save("the same name again", {"name": "shop"}, False)
    save("no name", {"name": " "}, False)
    save("another name", {"id": 3, "name": "Old Depot"}, True)
    save("bills go to the shop", {"id": 2, "default": True}, True)
    save("which can then not be closed", {"id": 2, "active": False}, False)
    save("bills go to the first one again", {"id": 1, "default": True}, True)
    save("the third is closed", {"id": 3, "active": False}, True)
    save("and opened", {"id": 3, "active": True}, True)
    both(twins, "the locations", lambda owner: owner.get("/stock-locations/lookup/locations/"))


def transfers(twins):
    def save(name, path, body, saved, number=None):
        return twins.save(name, path, body, reader=OPEN, number=number, saved=saved)[1]

    first = save("three pieces shipped", CREATE, shipped("TR-1", "TR-2", "TC-1", note="by van"), True)["id"]
    for name, body in (
            ("a piece that is on its way", shipped("TR-1")), ("a piece that does not exist", shipped("NOBODY")),
            ("a piece from where it is not", shipped("TR-3", here=2, there=3)), ("to where it is", shipped("TR-3", there=1)),
            ("nothing", shipped()), ("on no day", shipped("TR-3", day="")), ("without a key of its own", {**shipped("TR-3"), "request_key": ""})):
        save(f"shipping {name}", CREATE, body, False)

    def key():
        return {"request_key": str(uuid4())}
    save("one more piece", step(first, "add"), {"serials": ["TR-3"], **key()}, True, first)
    save("another day and note", step(first, "update"), {"ship_date": "2025-12-11", "note": "by train"}, True, first)
    save("a piece received", step(first, "receive"), {"serials": ["TR-1"], "received_on": "2025-12-12", **key()}, True, first)
    save("received before it was shipped", step(first, "receive"), {"serials": ["TR-2"], "received_on": "2025-12-01", **key()}, False, first)
    save("a piece added too late", step(first, "add"), {"serials": ["TR-4"], **key()}, False, first)
    save("the day changed too late", step(first, "update"), {"ship_date": "2025-12-09", "note": ""}, False, first)
    save("the receipt undone", step(first, "undo"), {"serials": ["TR-1"], "reason": "wrong van", **key()}, True, first)
    save("undone without a reason", step(first, "undo"), {"serials": ["TR-1"], "reason": "", **key()}, False, first)
    save("one taken off", step(first, "cancel"), {"serials": ["TR-3"], "reason": "stays here", **key()}, True, first)
    save("the rest received", step(first, "receive"), {"serials": None, "received_on": "2025-12-13", **key()}, True, first)
    save("received again", step(first, "receive"), {"serials": None, "received_on": "2025-12-13", **key()}, False, first)
    second = save("another transfer", CREATE, shipped("TR-4", "TR-5"), True)["id"]
    save("taken back", step(second, "cancel"), {"serials": None, "reason": "not needed", **key()}, True, second)
    for state in ("", "in_shipping", "received", "cancelled", "nonsense"):
        both(twins, f"the transfers, {state or 'all'}", lambda owner, state=state: owner.get(LIST, **({"status": state} if state else {})))
    both(twins, "the check of serials, without a key", lambda owner: owner.post(CHECK, {"serials": ["TR-1", "tr-4", "NOBODY"]}))
    for screen in ("sale", "draft", "convert"):
        said = both(twins, f"where the pieces on the {screen} screen are",
                    lambda owner, screen=screen: owner.post(f"/stock-locations/lookup/sale-serials/{screen}/", {"serials": ["TR-1", "TR-6"]}))
        chk(f"serial: they are told ({screen})", [one["location"] for one in said["serials"]] == ["Shop", "Main"], said)
    for screen, name in (("sale", "sale"), ("draft", "draft"), ("confirm", "confirm")):
        chk(f"serial: the app's {name} page knows that places are shown",
            twins.app.owner.get(f"/mobile/api/screen/{screen}/").json()["places"] is True)


def by_whom(twins, number):
    app, company = twins.app.owner, twins.app.company
    may = ("view_stock_transfer",)
    people = {"nothing": Person(company, in_app=True), "looking": Person(company, *may, in_app=True),
              "managing": Person(company, "manage_stock_locations", in_app=True),
              "shipping": Person(company, *may, "create_stock_transfer", in_app=True),
              "receiving": Person(company, *may, "receive_stock_transfer", in_app=True)}
    for name, person in people.items():
        carried(twins, person, f"somebody with the right of {name}")
    entry = app.post(CREATE, shipped("TR-7", "TR-8"), key=str(uuid4())).json()["entry"]
    got = {"serials": ["TR-7"], "received_on": "2025-12-15"}
    for name in ("nothing", "looking", "shipping", "receiving"):
        said = people[name].post(step(entry["id"], "receive"), {**got, "request_key": str(uuid4())}, key=str(uuid4()),
                                 version=entry["version"])
        chk(f"serial: somebody with the right of {name} {'can' if name == 'receiving' else 'cannot'} receive",
            (b'"entry"' in said.content) == (name == "receiving"), said.content)
    late = app.post(step(entry["id"], "receive"), {**got, "serials": None, "request_key": str(uuid4())}, key=str(uuid4()),
                    version=entry["version"])
    chk("serial: who still had it open as it was is told so", late.status_code == 409 and late.json()["status"] == "stale", late.content)
    chk("serial: and the other piece is still on its way",
        app.get(OPEN.format(entry["id"])).json()["transfer"]["waiting"] == 1)


def run(twins):
    refused = [twin.owner.get(PAGE) for twin in twins.both]
    chk(f"{twins.kind}: a company without locations has no such page", refused[0].status_code == 404
        and twins.app.owner.get(SCREEN).status_code == 403)
    said = [twin.owner.post(CREATE, shipped("TR-1"), **({"key": str(uuid4())} if twin.in_app else {})) for twin in twins.both]
    chk(f"{twins.kind}: and ships nothing", said[0].status_code == said[1].status_code == 403 and said[0].json() == said[1].json(),
        [one.content for one in said])
    if twins.kind != "serial":
        return
    line = twins.line
    twins.buy(line(PHONE, 20, 700, *(f"TR-{n}" for n in range(1, 10)), *(f"TP-{n}" for n in range(11))),
              line(CABLE, 2, 50, "TC-1", "TC-2"))
    for twin in twins.both:
        twin.t.exec("SELECT set_stock_location_settings('{\"enabled\": true, \"starting_location\": \"Main\"}'::jsonb, 'twins', "
                    "'disposable company')")
    locations(twins)
    transfers(twins)
    carried(twins, None, "the owner")
    keys = {n: str(uuid5(NAMESPACE_URL, f"transfer {n}")) for n in range(10)}
    every_document(twins, Paper(
        "transfer", CREATE, OPEN, "SELECT count(*) FROM stock_location_transfers", "stock_transfer", "id",
        new=lambda n: shipped(f"TP-{n}", key=keys[n]),
        changed=lambda n, number: {"ship_date": "2025-12-14", "note": "somebody else"},
        gone=lambda number: (step(number, "cancel"), {"serials": None, "reason": "back", "request_key": str(uuid4())}),
        within="transfer", changes=lambda number: step(number, "update"), recorded=False, deletes=False))
    by_whom(twins, 1)
    for twin in twins.both:
        twin.t.exec("SELECT set_stock_location_settings('{\"enabled\": false}'::jsonb, 'twins', 'disposable company')")
    carried(twins, None, "the owner, once they are switched off,")
    off = twins.app.owner.post(CREATE, shipped("TR-9"), key=str(uuid4()))
    chk("serial: switched off, nothing more is shipped", off.status_code == 403 and b'"entry"' not in off.content, off.content)


if __name__ == "__main__":
    twins_run(run, "stock locations in the phone app")
