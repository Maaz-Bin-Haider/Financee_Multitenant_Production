#!/usr/bin/env python3
"""Stock locations through the Django runtime, against real PostgreSQL tenant schemas.

The Stock Locations screen and its list of locations, and the Location box on
the purchase bill and the opening stock load: what a company that does not use
the option sees (the screens it always saw), who may do what, that a bill and
its location are saved together or not at all, and that a location never
changes what a purchase posts.
"""

import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone
from test_stock_locations import clear, restore, snapshot

ROOT = Path(__file__).resolve().parents[2]
GROUP = "stock locations screens"
SETTINGS = "SELECT set_stock_location_settings(%s::jsonb, 'stock locations test', 'disposable fixture')"
DATE = "2025-07-01"
PURCHASE = "/purchase/purchasing/"
OPENING = "/opening-stock/"
SCREEN = "/stock-locations/"
PER_REQUEST = re.compile(rb'(csrfmiddlewaretoken" value="|"(?:scope|token)":\s*"|nonce=")[^"]+')
RIGHTS = ("view_stock_transfer", "create_stock_transfer", "receive_stock_transfer", "manage_stock_locations")


def run(t):
    saved = snapshot(t)
    try:
        clear(t)
        requests(t)
    finally:
        restore(t, saved)
    t.assert_tb(GROUP, "the stock locations screens")
    t.no_empty_journals(GROUP, "stock locations screens")


def requests(t):
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    Company.objects.filter(pk=company.pk).update(disabled_features=[], is_suspended=False)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(*codenames, superuser=False, view_only=False):
        user = get_user_model().objects.create(username=f"location_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def location_id(name):
        return t.one("SELECT location_id FROM stock_locations WHERE upper(location_name) = upper(%s)", [name])

    def lines(item, price, serials):
        return [{"item_name": item, "qty": len(serials), "unit_price": price,
                 "serials": [{"serial": serial, "comment": "All Ok"} for serial in serials]}]

    def body(vendor, items, location="unsent", bill=None, action="submit"):
        payload = {"party_name": vendor, "purchase_date": DATE, "items": items, "action": action,
                   "description": "", "purchase_type": "credit"}
        if location != "unsent":
            payload["location_id"] = location
        if bill:
            payload["purchase_id"] = bill
        return payload

    def send(session, payload):
        return session.post(PURCHASE, json.dumps(payload), content_type="application/json").json()

    def post(session, url, payload):
        return session.post(url, json.dumps(payload), content_type="application/json")

    def last_bill():
        return t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices")

    def bill_of(serial):
        return t.one("SELECT i.purchase_invoice_id FROM purchaseunits u JOIN purchaseitems i USING (purchase_item_id) "
                     "WHERE u.serial_number = %s", [serial])

    def placed(bill):
        """(location name, whether it is recorded on the bill)"""
        found = t.call_json("SELECT stock_location_bill_json(%s)", [bill])
        return found and (found["location"], found["recorded"])

    def where(serial):
        found = t.call_json("SELECT stock_location_serial_json(%s)", [serial])
        return found and found["location"]

    def journal(bill):
        return t.q("SELECT l.account_id, l.party_id, l.debit, l.credit FROM purchaseinvoices b "
                   "JOIN journallines l ON l.journal_id = b.journal_id WHERE b.purchase_invoice_id = %s "
                   "ORDER BY l.account_id, l.debit, l.credit", [bill])

    def box(page):
        found = re.search(rb'<script id="stock-location-bill-data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else None

    def without_box(page):
        start = page.find(b'<div class="sale-field-group stock-location-bill"')
        if start >= 0:
            end = page.index(b"</script>\n", page.index(b"js/stock_location_bill", start)) + len(b"</script>\n")
            page = page[:start] + page[end:]
        return PER_REQUEST.sub(rb"\1", page)

    def screen_data(session):
        page = session.get(SCREEN)
        found = re.search(rb'<script id="stock-locations-data" type="application/json">(.*?)</script>',
                          page.content, re.S)
        return page, (json.loads(found.group(1)) if found else None)

    def names(listed):
        return [(row["name"], row["active"], row["default"], row["starting"]) for row in listed]

    def opening(session, serials, item, location="unsent"):
        payload = {"as_of_date": DATE, "vendor_name": None,
                   "items": [{"item_name": item, "unit_price": 700,
                              "serials": [{"serial": serial, "comment": ""} for serial in serials]}]}
        if location != "unsent":
            payload["location_id"] = location
        return post(session, "/opening-stock/api/create/", payload)

    try:
        purchase_rights = ("view_purchase", "create_purchase", "update_purchase", "delete_purchase")
        opening_rights = ("view_opening_stock", "create_opening_stock", "delete_opening_stock")
        manager = member(superuser=True)
        buyer = member(*purchase_rights)
        opener = member(*opening_rights)
        keeper = member(*RIGHTS)
        watcher = member("view_stock_transfer")
        onlooker = member(*RIGHTS, *purchase_rights, *opening_rights, view_only=True)
        vendor = t.add_party("Vendor")
        item = t.add_item()
        main, shop, depot = t.name("HTTP MAIN"), t.name("HTTP SHOP"), t.name("HTTP DEPOT")

        t.check(g, "the four stock location permissions are seeded",
                Permission.objects.filter(content_type__app_label="auth", codename__in=RIGHTS).count() == 4)

        # ── never switched on: every screen is the screen it was ─────────
        opened = [buyer.get(PURCHASE), opener.get(OPENING), manager.get(PURCHASE)]
        t.check(g, "the purchase and opening stock pages open", [page.status_code for page in opened] == [200, 200, 200],
                [page.status_code for page in opened])
        off_purchase, off_opening, off_manager = (page.content for page in opened)
        t.check(g, "never switched on, the purchase and opening stock pages carry no Location box and no menu entry",
                all(b"stock-location" not in page and b"stock_location" not in page and b"/stock-locations/" not in page
                    for page in (off_purchase, off_opening, off_manager)))
        t.check(g, "never switched on, the Stock Locations screen does not exist",
                manager.get(SCREEN).status_code == 404 and keeper.get(SCREEN).status_code == 404)
        t.check(g, "never switched on, nothing can be looked up or saved",
                manager.get("/stock-locations/lookup/locations/").status_code == 403
                and manager.get("/stock-locations/lookup/bill/purchase/1/").status_code == 403
                and post(manager, "/stock-locations/locations/save/", {"name": "X"}).status_code == 403
                and post(manager, "/stock-locations/opening-stock/1/location/", {"location_id": 1}).status_code == 403
                and t.one("SELECT count(*) FROM stock_locations") == 0)
        off_serials = t.serials("SLO", 2)
        made = send(buyer, body(vendor, lines(item, 1000, off_serials)))
        off_bill = bill_of(off_serials[0])
        t.check(g, "never switched on, a purchase saves as before", made == {"success": True, "message": "Purchase Successfull"}
                and off_bill and t.one("SELECT count(*) FROM stock_location_bills") == 0, made)
        stale = send(buyer, body(vendor, lines(item, 1000, t.serials("SLO", 1)), location=1))
        t.check(g, "never switched on, a request that names a location is refused, not saved without it",
                stale.get("success") is False and "switched off" in stale.get("message", "") and last_bill() == off_bill,
                stale)
        loaded = opening(opener, t.serials("SLO", 1), item)
        t.check(g, "never switched on, opening stock saves as before",
                loaded.status_code == 200 and loaded.json()["status"] == "success", loaded.content[:200])
        before = last_bill()
        refused = opening(opener, t.serials("SLO", 1), item, location=1)
        t.check(g, "never switched on, an opening stock request that names a location is refused",
                refused.status_code == 400 and "switched off" in refused.json()["message"] and last_bill() == before,
                refused.content[:200])

        # ── switched on ───────────────────────────────────────────────────
        settings(enabled=True, starting_location=main)
        on_purchase, on_opening = buyer.get(PURCHASE).content, opener.get(OPENING).content
        t.check(g, "switched on, the purchase page is the same page with the Location box added in one place",
                b'stock-location-bill"' in on_purchase and without_box(on_purchase) == PER_REQUEST.sub(rb"\1", off_purchase))
        t.check(g, "switched on, the opening stock page is the same page with the Location box added in one place",
                b'stock-location-bill"' in on_opening and without_box(on_opening) == PER_REQUEST.sub(rb"\1", off_opening))
        t.check(g, "the menu shows Stock Locations to a user who may open it, and to nobody else",
                b'href="/stock-locations/"' in manager.get(PURCHASE).content
                and b'href="/stock-locations/"' in keeper.get("/home/", follow=True).content
                and b"/stock-locations/\"" not in on_purchase)
        data = box(on_purchase)
        t.check(g, "the box is given the active locations, the default for new bills and where to ask for a saved bill",
                data["screen"] == "purchase" and data["locations"] == [{"id": location_id(main), "name": main}]
                and data["default_id"] == location_id(main)
                and data["lookup_url"] == "/stock-locations/lookup/bill/purchase/0/" and data["change_url"] is None, data)
        opening_data = box(on_opening)
        t.check(g, "on opening stock the box also knows where a saved load's location is corrected",
                opening_data["screen"] == "opening" and opening_data["lookup_url"] == "/stock-locations/lookup/bill/opening/0/"
                and opening_data["change_url"] == "/stock-locations/opening-stock/0/location/"
                and (box(onlooker.get(OPENING).content) or {}).get("change_url") is None, opening_data)

        # ── the Stock Locations screen and its list ──────────────────────
        page, shown = screen_data(keeper)
        t.check(g, "the screen opens for a user who manages locations, with the starting location and its stock",
                page.status_code == 200 and shown["can_manage"] is True and names(shown["locations"]) == [(main, True, True, True)]
                and shown["locations"][0]["pieces"] == t.one("SELECT COALESCE(sum(quantity_in_stock), 0) FROM stock_summary()"),
                shown)
        page, shown = screen_data(watcher)
        t.check(g, "a user who may only see transfers opens it read only",
                page.status_code == 200 and shown["can_manage"] is False and b"data-stock-location-add" not in page.content)
        t.check(g, "a view-only user opens it read only whatever their rights",
                screen_data(onlooker)[1]["can_manage"] is False
                and post(onlooker, "/stock-locations/locations/save/", {"name": shop}).status_code == 403)
        t.check(g, "a user without stock location rights is sent away from the screen and its list",
                buyer.get(SCREEN).status_code == 302 and buyer.get("/stock-locations/lookup/locations/").status_code == 403
                and post(buyer, "/stock-locations/locations/save/", {"name": shop}).status_code == 403
                and post(watcher, "/stock-locations/locations/save/", {"name": shop}).status_code == 403
                and location_id(shop) is None)
        added = post(keeper, "/stock-locations/locations/save/", {"name": f"  {shop}  "})
        t.check(g, "a location is added from the screen", added.status_code == 200 and added.json()["ok"] is True
                and names(added.json()["locations"]) == [(main, True, True, True), (shop, True, False, False)],
                added.content[:300])
        again = post(keeper, "/stock-locations/locations/save/", {"name": shop.lower()})
        t.check(g, "a second location with the same name is refused in words",
                again.status_code == 409 and "already exists" in again.json()["message"], again.content[:200])
        for label, payload in (("no change", {}), ("a name that is not text", {"name": 5}),
                               ("an id that is not a number", {"id": "1", "name": "X"}),
                               ("a switch that is not true or false", {"id": location_id(shop), "active": "no"}),
                               ("a body that is not an object", ["name"])):
            answer = post(keeper, "/stock-locations/locations/save/", payload)
            t.check(g, f"a locations request with {label} is refused", answer.status_code == 400, answer.content[:200])
        post(keeper, "/stock-locations/locations/save/", {"name": depot})
        renamed = t.name("HTTP DEPOT B")
        answer = post(keeper, "/stock-locations/locations/save/", {"id": location_id(depot), "name": renamed})
        t.check(g, "a location is renamed from the screen", answer.status_code == 200 and location_id(renamed)
                and location_id(depot) is None, answer.content[:200])
        depot = renamed
        answer = post(keeper, "/stock-locations/locations/save/", {"id": location_id(main), "active": False})
        t.check(g, "the starting location cannot be deactivated from the screen",
                answer.status_code == 409 and "starting location" in answer.json()["message"], answer.content[:200])
        answer = post(keeper, "/stock-locations/locations/save/", {"id": location_id(depot), "active": False})
        listed = keeper.get("/stock-locations/lookup/locations/").json()
        t.check(g, "an empty location is deactivated, stays listed, and is no longer offered on a bill",
                answer.status_code == 200 and (depot, False, False, False) in names(listed["locations"])
                and [row["name"] for row in box(buyer.get(PURCHASE).content)["locations"]] == [main, shop], listed)

        # ── the location of a purchase bill ──────────────────────────────
        plain_serials = t.serials("SLH", 2)
        send(buyer, body(vendor, lines(item, 1000, plain_serials)))
        plain_bill = bill_of(plain_serials[0])
        t.check(g, "a purchase from a page that names no location counts at the starting location",
                placed(plain_bill) == (main, False) and where(plain_serials[0]) == main)
        shop_serials = t.serials("SLH", 3)
        made = send(buyer, body(vendor, lines(item, 1000, shop_serials), location=location_id(shop)))
        shop_bill = bill_of(shop_serials[0])
        t.check(g, "a purchase saves its location with the bill and says nothing more than before",
                made == {"success": True, "message": "Purchase Successfull"} and placed(shop_bill) == (shop, True)
                and where(shop_serials[2]) == shop, made)
        t.check(g, "a bill with a location posts exactly what a bill without one posts",
                [row[2:] for row in journal(shop_bill)] != [] and len(journal(shop_bill)) == len(journal(plain_bill))
                and {row[0] for row in journal(shop_bill)} == {row[0] for row in journal(plain_bill)})
        before = last_bill()
        for label, location, text in (("an unknown location", 2147483600, "was not found"),
                                      ("an inactive location", location_id(depot), "not an active location"),
                                      ("a location that is not a number", "shop", "Choose a location"),
                                      ("a location sent as a list", [1], "Choose a location")):
            answer = send(buyer, body(vendor, lines(item, 1000, t.serials("SLH", 1)), location=location))
            t.check(g, f"a purchase that names {label} is refused and no bill is saved",
                    answer.get("success") is False and text in answer.get("message", "") and last_bill() == before, answer)
        answer = send(buyer, body(vendor, lines(item, 1000, t.serials("SLH", 1)), location=str(location_id(shop))))
        t.check(g, "a location sent as text digits is accepted", answer.get("success") is True
                and placed(last_bill()) == (shop, True), answer)

        looked = buyer.get(f"/stock-locations/lookup/bill/purchase/{shop_bill}/")
        t.check(g, "a saved bill's location can be looked up by a user who may open purchases",
                looked.status_code == 200 and looked.json()["bill"] == {
                    "bill_id": shop_bill, "location_id": location_id(shop), "location": shop, "recorded": True,
                    "locked_by": None}, looked.content[:300])
        t.check(g, "a bill's location is not shown to a user who may not open that screen, nor under the wrong screen",
                opener.get(f"/stock-locations/lookup/bill/purchase/{shop_bill}/").status_code == 403
                and keeper.get(f"/stock-locations/lookup/bill/purchase/{shop_bill}/").status_code == 403
                and manager.get(f"/stock-locations/lookup/bill/opening/{shop_bill}/").status_code == 404
                and manager.get("/stock-locations/lookup/bill/purchase/2147483600/").status_code == 404
                and manager.get(f"/stock-locations/lookup/bill/sale/{shop_bill}/").status_code == 403)

        # ── correcting a bill's location ─────────────────────────────────
        journal_before = t.one("SELECT journal_id FROM purchaseinvoices WHERE purchase_invoice_id = %s", [shop_bill])
        moved = send(buyer, body(vendor, lines(item, 1000, shop_serials), location=location_id(main), bill=shop_bill))
        t.check(g, "changing only the location of a bill saves only that: the bill and its journal are not rewritten",
                moved == {"success": True, "message": f"The location of this bill is now {main}."}
                and placed(shop_bill) == (main, True)
                and t.one("SELECT journal_id FROM purchaseinvoices WHERE purchase_invoice_id = %s", [shop_bill])
                == journal_before, moved)
        both = send(buyer, body(vendor, lines(item, 1100, shop_serials), location=location_id(shop), bill=shop_bill))
        t.check(g, "a changed bill and its new location are saved together",
                both == {"success": True, "message": f"Update Successfull. The location of this bill is now {shop}."}
                and placed(shop_bill) == (shop, True)
                and t.one("SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [shop_bill]) == 3300,
                both)
        same = send(buyer, body(vendor, lines(item, 1200, shop_serials), location=location_id(shop), bill=shop_bill))
        t.check(g, "an edit that keeps the location says only what it always said",
                same == {"success": True, "message": "Update Successfull"}, same)
        silent = send(buyer, body(vendor, lines(item, 1300, shop_serials), bill=shop_bill))
        t.check(g, "an edit from a page that names no location leaves the location as it is",
                silent.get("success") is True and placed(shop_bill) == (shop, True), silent)
        shipped = t.call_json("SELECT create_stock_location_transfer(%s,%s,%s,%s,%s,%s,%s)",
                              [location_id(shop), location_id(main), "2025-07-05", "", shop_serials[:1], t.user_id,
                               str(uuid4())])
        looked = buyer.get(f"/stock-locations/lookup/bill/purchase/{shop_bill}/").json()["bill"]
        t.check(g, "once a serial has been shipped the bill says which one fixes its location",
                looked["locked_by"] == shop_serials[0] and looked["location"] == shop, looked)
        fixed = send(buyer, body(vendor, lines(item, 1400, shop_serials), location=location_id(main), bill=shop_bill))
        t.check(g, "after that a new location is refused in words, and the edit sent with it is not saved either",
                fixed.get("success") is False and f"serial {shop_serials[0]} has been shipped" in fixed.get("message", "")
                and placed(shop_bill) == (shop, True)
                and t.one("SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [shop_bill]) == 3900,
                fixed)
        kept = send(buyer, body(vendor, lines(item, 1400, shop_serials), location=location_id(shop), bill=shop_bill))
        t.check(g, "the bill can still be edited while its location stays",
                kept == {"success": True, "message": "Update Successfull"}
                and t.one("SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [shop_bill]) == 4200,
                kept)
        fewer = send(buyer, body(vendor, lines(item, 1400, shop_serials[1:]), location=location_id(shop), bill=shop_bill))
        line = t.call_json("SELECT stock_location_transfer_json(%s)", [shipped["id"]])["lines"][0]
        t.check(g, "removing a serial that is in shipping from its bill is not blocked; its transfer keeps the number",
                fewer.get("success") is True and line["serial"] == shop_serials[0] and line["state"] == "removed", (fewer, line))
        gone = send(buyer, body(vendor, [], bill=plain_bill, action="delete"))
        t.check(g, "a bill is deleted as before", gone.get("success") is True
                and t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = %s", [plain_bill]) == 0, gone)
        gone = send(buyer, body(vendor, [], bill=shop_bill, action="delete", location=location_id(shop)))
        t.check(g, "deleting a bill removes its location record with it",
                gone.get("success") is True
                and t.one("SELECT count(*) FROM stock_location_bills WHERE purchase_invoice_id = %s", [shop_bill]) == 0, gone)

        # ── opening stock ────────────────────────────────────────────────
        load_serials = t.serials("SLL", 2)
        loaded = opening(opener, load_serials, item, location=location_id(shop))
        load = loaded.json().get("opening_stock_id")
        t.check(g, "an opening stock load saves its location with the load",
                loaded.status_code == 200 and loaded.json()["status"] == "success" and placed(load) == (shop, True)
                and where(load_serials[0]) == shop, loaded.content[:300])
        before = last_bill()
        refused = opening(opener, t.serials("SLL", 1), item, location=location_id(depot))
        t.check(g, "an opening stock load that names an inactive location is refused and nothing is saved",
                refused.status_code == 400 and "not an active location" in refused.json()["message"]
                and last_bill() == before, refused.content[:300])
        unplaced = opening(opener, t.serials("SLL", 1), item)
        t.check(g, "an opening stock load from a page that names no location counts at the starting location",
                unplaced.json()["status"] == "success" and placed(unplaced.json()["opening_stock_id"]) == (main, False))
        looked = opener.get(f"/stock-locations/lookup/bill/opening/{load}/")
        t.check(g, "a saved load's location can be looked up from the opening stock screen only",
                looked.status_code == 200 and looked.json()["bill"]["location"] == shop
                and opener.get(f"/stock-locations/lookup/bill/purchase/{load}/").status_code == 403
                and manager.get(f"/stock-locations/lookup/bill/purchase/{load}/").status_code == 404)
        change = f"/stock-locations/opening-stock/{load}/location/"
        t.check(g, "a load's location is not corrected by a user who may not add opening stock",
                post(buyer, change, {"location_id": location_id(main)}).status_code == 403
                and post(onlooker, change, {"location_id": location_id(main)}).status_code == 403
                and post(member("view_opening_stock"), change, {"location_id": location_id(main)}).status_code == 403
                and placed(load) == (shop, True))
        corrected = post(opener, change, {"location_id": location_id(main)})
        t.check(g, "a load's location is corrected where the load is viewed",
                corrected.status_code == 200 and corrected.json()["bill"]["location"] == main
                and placed(load) == (main, True) and where(load_serials[1]) == main, corrected.content[:300])
        some_bill = bill_of(off_serials[0])
        t.check(g, "that correction is for opening stock loads only, and needs a location",
                post(manager, f"/stock-locations/opening-stock/{some_bill}/location/",
                     {"location_id": location_id(shop)}).status_code == 404
                and post(opener, change, {}).status_code == 400
                and post(opener, change, {"location_id": "x"}).status_code == 400
                and post(opener, change, {"location_id": 2147483600}).status_code == 409
                and placed(some_bill) == (main, False))
        t.exec("SELECT create_stock_location_transfer(%s,%s,%s,%s,%s,%s,%s)",
               [location_id(main), location_id(shop), "2025-07-06", "", load_serials[:1], t.user_id, str(uuid4())])
        fixed = post(opener, change, {"location_id": location_id(shop)})
        t.check(g, "once one of its serials has been shipped a load's location is fixed too",
                fixed.status_code == 409 and "has been shipped" in fixed.json()["message"] and placed(load) == (main, True),
                fixed.content[:300])

        # ── switched off again: the records stay, the screens go back ────
        settings(enabled=False)
        t.check(g, "switched off again, the purchase and opening stock pages are the pages they were",
                PER_REQUEST.sub(rb"\1", buyer.get(PURCHASE).content) == PER_REQUEST.sub(rb"\1", off_purchase)
                and PER_REQUEST.sub(rb"\1", opener.get(OPENING).content) == PER_REQUEST.sub(rb"\1", off_opening))
        page, shown = screen_data(keeper)
        t.check(g, "switched off again, the Stock Locations screen still shows what is recorded, read only",
                page.status_code == 200 and shown["can_manage"] is False and len(shown["locations"]) == 3
                and b"switched off for this company" in page.content
                and post(keeper, "/stock-locations/locations/save/", {"name": "X"}).status_code == 403
                and post(opener, change, {"location_id": location_id(shop)}).status_code == 403
                and opener.get(f"/stock-locations/lookup/bill/opening/{load}/").status_code == 403)
        made = send(buyer, body(vendor, lines(item, 1000, t.serials("SLH", 1))))
        t.check(g, "switched off again, a purchase saves as before and records no location",
                made == {"success": True, "message": "Purchase Successfull"}
                and t.one("SELECT count(*) FROM stock_location_bills WHERE purchase_invoice_id = %s", [last_bill()]) == 0,
                made)
    finally:
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        for user in users:
            user.delete()


if __name__ == "__main__":
    if not (ROOT / "stock_locations/purchase.py").is_file():
        print("SKIP: the historical runtime predates stock locations.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
