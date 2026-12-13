#!/usr/bin/env python3
"""Stock locations beside the stock reports and on the sale screens, through the Django runtime.

The plan's acceptance example, step by step: where each piece is on the serial
lists, each item's quantity per location on the Stock Report, a piece's moves
under its Serial Ledger, the Stock Transfers report and the panel on the sale
screens. Also who is shown each of them, that the existing reports answer
exactly as before, and that nothing is shown once the option is switched off.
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
GROUP = "stock location reports"
SETTINGS = "SELECT set_stock_location_settings(%s::jsonb, 'stock locations test', 'disposable fixture')"
PAGE = "/accountsReports/stock-summary/"
STOCK = "/stock-locations/reports/stock/"
SERIAL = "/stock-locations/reports/serial/"
TRANSFERS = "/stock-locations/reports/transfers/"
SHIP_DATE, RECEIVE_DATE = "2025-07-05", "2025-07-08"
REPORT_RIGHTS = ("view_stock_reports_page", "view_serial_wise_stock", "view_stock_summary", "view_item_detail",
                 "view_serial_ledger", "view_last_purchasing", "view_serial_ledger_purchase_only",
                 "view_serial_ledger_sale_only")
LEDGERS = ("serial-ledger", "serial-ledger-sold-flag", "serial-ledger-purchase-only", "serial-ledger-sale-only")


def run(t):
    saved = snapshot(t)
    try:
        clear(t)
        requests(t)
    finally:
        restore(t, saved)
    t.assert_tb(GROUP, "the stock location reports")
    t.no_empty_journals(GROUP, "stock location reports")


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

    def member(*codenames, view_only=False):
        user = get_user_model().objects.create(username=f"locrep_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    def features(*off):
        Company.objects.filter(pk=company.pk).update(disabled_features=list(off))

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def location_id(name):
        return t.one("SELECT location_id FROM stock_locations WHERE upper(location_name) = upper(%s)", [name])

    def post(session, url, payload=None):
        body = payload if isinstance(payload, str) else json.dumps(payload or {})
        return session.post(url, body, content_type="application/json")

    def page_data(session, url, holder):
        page = session.get(url)
        found = re.search(rb'<script id="' + holder.encode() + rb'" type="application/json">(.*?)</script>',
                          page.content, re.S)
        return page, (json.loads(found.group(1)) if found else None)

    def report_page(session):
        return page_data(session, PAGE, "stock-location-reports-data")

    def sale_page(session, url):
        return page_data(session, url, "stock-location-sale-data")

    def lookup(screen):
        return f"/stock-locations/lookup/sale-serials/{screen}/"

    def refused(answer, status=403):
        return answer.status_code == status and answer.json()["ok"] is False and bool(answer.json()["message"])

    def existing(session, serial, item):
        """What the existing stock reports answer, as bytes: a location must never change one of them."""
        answers = [post(session, "/accountsReports/stock-report/").content,
                   post(session, "/accountsReports/stock-summary/").content,
                   post(session, "/accountsReports/item-detail/", {"item_name": item}).content]
        return answers + [post(session, f"/accountsReports/{name}/", {"serial": serial}).content for name in LEDGERS]

    def in_stock_quantity(session, item):
        rows = post(session, "/accountsReports/stock-summary/").json()
        return next(int(row["quantity_in_stock"]) for row in rows if row["item_name"] == item)

    def quantities(session, item):
        found = session.get(STOCK, {"report": "stock-summary"}).json()
        counts = found["items"].get(str(t.item_id(item)), {})
        return {key: int(value) for key, value in counts.items()}

    def pieces(session, **asked):
        found = session.get(STOCK, asked).json()
        return found["locations"], {piece[0]: piece[1:] for piece in found["serials"]}

    def history(session, serial, report="serial-ledger"):
        return session.get(SERIAL, {"report": report, "serial": serial}).json()["history"]

    def transfers(session, **asked):
        return session.get(TRANSFERS, {"from": "2025-07-01", "to": "2025-07-31", **asked})

    try:
        reader = member(*REPORT_RIGHTS, "view_stock_transfer")
        plain = member(*REPORT_RIGHTS)
        partial = member("view_stock_reports_page", "view_stock_summary")
        outsider = member("view_purchase")
        seller = member("view_sale")
        drafter = member("view_draft_invoice")
        confirmer = member("confirm_draft_invoice")
        onlooker = member("view_sale", "view_draft_invoice", "confirm_draft_invoice", view_only=True)
        vendor, customer = t.add_party("Vendor"), t.add_party("Customer")
        phone, other = t.add_item(sale_price=1500), t.add_item(sale_price=900)
        serials, more = t.serials("SLR", 10), t.serials("SLQ", 3)
        t.purchase(vendor, serials, 1000, phone)
        t.purchase(vendor, more, 500, other)
        main, shop, depot = t.name("RP MAIN"), t.name("RP SHOP"), t.name("RP DEPOT")
        shipped, kept = serials[:6], serials[6:]
        late = shipped[5]           # the piece that arrives last
        sold = shipped[0]           # the piece that is sold from the shop and comes back

        # ── never switched on ────────────────────────────────────────────
        before = existing(reader, shipped[0], phone)
        page, shown = report_page(reader)
        t.check(g, "never switched on, the stock reports page says nothing about locations",
                page.status_code == 200 and shown is None and b"stock_location_reports" not in page.content
                and b"btn-stock-transfers" not in page.content and b"stock_locations.css" not in page.content)
        t.check(g, "never switched on, nothing about locations can be read beside a report",
                refused(reader.get(STOCK, {"report": "stock-summary"}))
                and refused(reader.get(SERIAL, {"report": "serial-ledger", "serial": shipped[0]}))
                and refused(transfers(reader)) and refused(post(seller, lookup("sale"), {"serials": shipped[:1]})))
        sale_screens = (("/sale/sales/", seller), ("/draft/", drafter), ("/draft/convert/screen/", confirmer))
        t.check(g, "never switched on, the sale screens carry no panel",
                all(session.get(url).status_code == 200 and sale_page(session, url)[1] is None
                    and b"stock-location-sale" not in session.get(url).content for url, session in sale_screens))

        settings(enabled=True, starting_location=main)
        for name in (shop, depot):
            t.exec("SELECT save_stock_location(%s::jsonb, %s)", [json.dumps({"name": name}), t.user_id])
        main_id, shop_id, depot_id = location_id(main), location_id(shop), location_id(depot)

        # ── who is shown what on the stock reports page ──────────────────
        page, shown = report_page(reader)
        t.check(g, "switched on, a user with every stock report is given every part",
                page.status_code == 200 and shown["stock_reports"] == ["stock-report", "stock-summary", "item-detail"]
                and shown["serial_reports"] == list(LEDGERS) and shown["stock_url"] == STOCK
                and shown["serial_url"] == SERIAL and shown["transfer_url"] == "/stock-locations/?transfer="
                and shown["report"]["data_url"] == TRANSFERS
                and {place["name"] for place in shown["report"]["locations"]} == {main, shop, depot}
                and b'id="btn-stock-transfers"' in page.content and b"js/stock_location_reports" in page.content,
                shown)
        page, shown = report_page(plain)
        t.check(g, "a user who may not see transfers gets the location columns, not the Stock Transfers report",
                shown is not None and "report" not in shown and shown["transfer_url"] is None
                and len(shown["stock_reports"]) == 3 and b"btn-stock-transfers" not in page.content
                and refused(transfers(plain)), shown)
        page, shown = report_page(partial)
        t.check(g, "a user with one stock report is given the locations of that report only",
                shown is not None and shown["stock_reports"] == ["stock-summary"] and shown["serial_reports"] == []
                and shown["serial_url"] is None and partial.get(STOCK, {"report": "stock-summary"}).status_code == 200
                and refused(partial.get(STOCK, {"report": "stock-report"}))
                and refused(partial.get(STOCK, {"report": "item-detail", "item": phone}))
                and refused(partial.get(SERIAL, {"report": "serial-ledger", "serial": shipped[0]})), shown)
        t.check(g, "a user without the stock reports page reads nothing beside a report",
                refused(outsider.get(STOCK, {"report": "stock-summary"}))
                and refused(outsider.get(SERIAL, {"report": "serial-ledger", "serial": shipped[0]}))
                and refused(transfers(outsider)))
        features("stock_reports.stock_report", "stock_reports.serial_ledger")
        page, shown = report_page(reader)
        t.check(g, "a report the company has switched off shows no locations",
                shown["stock_reports"] == ["stock-summary", "item-detail"]
                and shown["serial_reports"] == list(LEDGERS[1:])
                and refused(reader.get(STOCK, {"report": "stock-report"}))
                and refused(reader.get(SERIAL, {"report": "serial-ledger", "serial": shipped[0]}))
                and reader.get(SERIAL, {"report": LEDGERS[1], "serial": shipped[0]}).status_code == 200, shown)
        features("stock_reports")
        t.check(g, "with the company's stock reports switched off, no location is read beside them",
                refused(reader.get(STOCK, {"report": "stock-summary"})) and refused(transfers(reader))
                and refused(reader.get(SERIAL, {"report": LEDGERS[1], "serial": shipped[0]})))
        features()
        t.check(g, "bad requests are refused in words",
                refused(reader.get(STOCK)) and refused(reader.get(STOCK, {"report": "stock-worth-report"}))
                and refused(reader.get(STOCK, {"report": "item-detail"}), 400)
                and refused(reader.get(STOCK, {"report": "item-detail", "item": "x" * 201}), 400)
                and refused(reader.get(SERIAL, {"report": "serial-ledger"}), 400)
                and refused(reader.get(SERIAL, {"report": "serial-ledger", "serial": "x" * 101}), 400)
                and refused(reader.get(SERIAL, {"report": "item-history", "serial": shipped[0]}))
                and refused(reader.get(TRANSFERS), 400)
                and refused(reader.get(TRANSFERS, {"from": "2025-07-31", "to": "2025-07-01"}), 400)
                and refused(reader.get(TRANSFERS, {"from": "2025-7-1", "to": "tomorrow"}), 400)
                and refused(transfers(reader, state="lost"), 400) and refused(transfers(reader, location="shop"), 400)
                and post(reader, STOCK).status_code == 405 and post(reader, SERIAL).status_code == 405
                and post(reader, TRANSFERS).status_code == 405)

        # ── the acceptance example ───────────────────────────────────────
        names, placed = pieces(reader, report="stock-report")
        t.check(g, "bill saved: 10 at the starting location, on the Stock Report and both serial lists",
                quantities(reader, phone) == {str(main_id): 10} and in_stock_quantity(reader, phone) == 10
                and names[str(main_id)] == main and all(placed[serial] == [main_id, None, None] for serial in serials)
                and all(placed[serial] == [main_id, None, None] for serial in more)
                and set(pieces(reader, report="item-detail", item=phone.lower())[1]) == set(serials),
                quantities(reader, phone))
        columns = reader.get(STOCK, {"report": "stock-summary"}).json()["locations"]
        t.check(g, "the Stock Report gets a column for every active location, in the order of the locations screen",
                [place["id"] for place in columns]
                == [row[0] for row in t.q("SELECT location_id FROM stock_locations WHERE is_active "
                                          "ORDER BY upper(location_name)")]
                and {place["name"] for place in columns} == {main, shop, depot}, columns)
        blank = history(reader, kept[0])
        t.check(g, "a piece that never moved: bought into the starting location, no moves",
                blank["serial"] == kept[0] and blank["bill_location"] == main and blank["location"] == main
                and blank["in_shipping"] is False and blank["state"] == "in_stock" and blank["moves"] == []
                and history(reader, "NO-SUCH-SERIAL") is None, blank)

        transfer = t.call_json("SELECT create_stock_location_transfer(%s, %s, %s, %s, %s::text[], %s, %s)",
                               [main_id, shop_id, SHIP_DATE, "acceptance", shipped, t.user_id, str(uuid4())])
        number, transfer_id = transfer["transfer_no"], transfer["id"]
        names, placed = pieces(reader, report="stock-report")
        t.check(g, "6 shipped: 4 at the main location and 6 in shipping, each naming its destination and transfer",
                quantities(reader, phone) == {str(main_id): 4, "moving": 6} and in_stock_quantity(reader, phone) == 10
                and all(placed[serial] == [main_id, shop_id, number] for serial in shipped)
                and all(placed[serial] == [main_id, None, None] for serial in kept), quantities(reader, phone))
        moving = history(reader, late)
        t.check(g, "a piece in shipping: its ledger names the transfer and where it is heading",
                moving["in_shipping"] is True and moving["transfer_no"] == number and moving["to_location"] == shop
                and moving["location"] == main and len(moving["moves"]) == 1
                and (moving["moves"][0]["state"], moving["moves"][0]["from"], moving["moves"][0]["to"],
                     moving["moves"][0]["ship_date"], moving["moves"][0]["received_on"])
                == ("in_shipping", main, shop, SHIP_DATE, None), moving)

        t.call_json("SELECT receive_stock_location_transfer(%s, %s::text[], %s, %s, %s)",
                    [transfer_id, shipped[:5], RECEIVE_DATE, t.user_id, str(uuid4())])
        t.check(g, "5 received: 4 at the main location, 1 in shipping, 5 at the shop",
                quantities(reader, phone) == {str(main_id): 4, "moving": 1, str(shop_id): 5}
                and in_stock_quantity(reader, phone) == 10
                and pieces(reader, report="item-detail", item=phone)[1][shipped[0]] == [shop_id, None, None]
                and pieces(reader, report="item-detail", item=phone)[1][late] == [main_id, shop_id, number],
                quantities(reader, phone))
        t.check(g, "shipping and receiving changed no answer of an existing stock report",
                existing(reader, shipped[0], phone) == before)
        arrived = history(reader, shipped[0])
        t.check(g, "a received piece: its ledger shows the shipment and the receipt with their dates",
                arrived["location"] == shop and arrived["in_shipping"] is False and arrived["bill_location"] == main
                and [(move["transfer_no"], move["transfer_id"], move["state"], move["ship_date"], move["received_on"])
                     for move in arrived["moves"]] == [(number, transfer_id, "received", SHIP_DATE, RECEIVE_DATE)]
                and all(history(reader, shipped[0], name)["location"] == shop for name in LEDGERS), arrived)

        found = transfers(reader).json()
        waiting = t.one("SELECT GREATEST(CURRENT_DATE - %s::date, 0)", [SHIP_DATE])
        rows = {row["serial"]: row for row in found["rows"]}
        t.check(g, "Stock Transfers: one row per shipped piece, with its state, dates and days in shipping",
                found["ok"] is True and (found["from"], found["to"]) == ("2025-07-01", "2025-07-31")
                and set(rows) == set(shipped)
                and found["totals"] == {"pieces": 6, "transfers": 1, "in_shipping": 1, "received": 5,
                                        "cancelled": 0, "dropped": 0}
                and all((row["transfer_no"], row["transfer_id"], row["from"], row["to"], row["item_name"],
                         row["ship_date"]) == (number, transfer_id, main, shop, phone, SHIP_DATE)
                        for row in found["rows"])
                and (rows[shipped[0]]["state"], rows[shipped[0]]["received_on"], rows[shipped[0]]["days"])
                == ("received", RECEIVE_DATE, 3)
                and (rows[late]["state"], rows[late]["received_on"], rows[late]["days"])
                == ("in_shipping", None, waiting), found["totals"])
        t.check(g, "Stock Transfers filters by state, location, serial and ship date",
                len(transfers(reader, state="received").json()["rows"]) == 5
                and [row["serial"] for row in transfers(reader, state="in_shipping").json()["rows"]] == [late]
                and len(transfers(reader, location=shop_id).json()["rows"]) == 6
                and len(transfers(reader, location=main_id).json()["rows"]) == 6
                and transfers(reader, location=depot_id).json()["totals"]["pieces"] == 0
                and [row["serial"] for row in transfers(reader, serial=late.lower()).json()["rows"]] == [late]
                and transfers(reader, serial="NO-SUCH-SERIAL").json()["rows"] == []
                and reader.get(TRANSFERS, {"from": "2025-07-06", "to": "2025-07-31"}).json()["rows"] == []
                and len(reader.get(TRANSFERS, {"from": SHIP_DATE, "to": SHIP_DATE}).json()["rows"]) == 6)
        capped = t.call_json("SELECT stock_location_transfer_report_json('2025-07-01', '2025-07-31', NULL, NULL, NULL, 2)")
        t.check(g, "when more pieces match than are returned, the totals still count them all",
                len(capped["rows"]) == 2 and capped["totals"]["pieces"] == 6, capped["totals"])

        # ── the sale screens ─────────────────────────────────────────────
        for url, session in sale_screens:
            page, shown = sale_page(session, url)
            screen = {"/sale/sales/": "sale", "/draft/": "draft"}.get(url, "convert")
            t.check(g, f"the {screen} screen carries the panel and its lookup",
                    page.status_code == 200 and shown is not None and shown["screen"] == screen
                    and shown["lookup_url"] == lookup(screen) and b"data-stock-location-sale" in page.content
                    and b"js/stock_location_sale" in page.content, shown)
        answer = post(seller, lookup("sale"), {"serials": [late.lower(), shipped[0], kept[0], "NO-SUCH-SERIAL"]})
        told = answer.json()["serials"] if answer.status_code == 200 else []
        t.check(g, "the sale screen is told where each entered serial is, and which one is in shipping",
                [entry["entered"] for entry in told] == [late.lower(), shipped[0], kept[0], "NO-SUCH-SERIAL"]
                and (told[0]["serial"], told[0]["in_shipping"], told[0]["transfer_no"], told[0]["to_location"],
                     told[0]["location"], told[0]["state"]) == (late, True, number, shop, main, "in_stock")
                and (told[1]["location"], told[1]["in_shipping"]) == (shop, False)
                and (told[2]["location"], told[2]["in_shipping"]) == (main, False)
                and told[3]["found"] is False, told)
        t.check(g, "each sale screen answers only the user who may use that screen",
                refused(post(seller, lookup("draft"), {"serials": [late]}))
                and refused(post(seller, lookup("convert"), {"serials": [late]}))
                and post(drafter, lookup("draft"), {"serials": [late]}).status_code == 200
                and refused(post(drafter, lookup("convert"), {"serials": [late]}))
                and refused(post(drafter, lookup("sale"), {"serials": [late]}))
                and post(confirmer, lookup("convert"), {"serials": [late]}).status_code == 200
                and refused(post(confirmer, lookup("draft"), {"serials": [late]}))
                and refused(post(outsider, lookup("sale"), {"serials": [late]}))
                and refused(post(seller, lookup("purchase"), {"serials": [late]})))
        t.check(g, "the view-only group is answered on the sale screen and refused on the draft screens, as there",
                post(onlooker, lookup("sale"), {"serials": [late]}).status_code == 200
                and refused(post(onlooker, lookup("draft"), {"serials": [late]}))
                and refused(post(onlooker, lookup("convert"), {"serials": [late]})))
        t.check(g, "a bad list of serials is refused in words, and the lookup only takes a POST",
                refused(post(seller, lookup("sale"), {}), 400) and refused(post(seller, lookup("sale"), "[]"), 400)
                and refused(post(seller, lookup("sale"), "not json"), 400)
                and refused(post(seller, lookup("sale"), {"serials": []}), 400)
                and refused(post(seller, lookup("sale"), {"serials": [""]}), 400)
                and refused(post(seller, lookup("sale"), {"serials": ["x"] * 1001}), 400)
                and seller.get(lookup("sale")).status_code == 405)
        features("sales", "draft_invoices")
        t.check(g, "a sale screen the company has switched off answers nothing",
                refused(post(seller, lookup("sale"), {"serials": [late]}))
                and refused(post(drafter, lookup("draft"), {"serials": [late]}))
                and refused(post(confirmer, lookup("convert"), {"serials": [late]})))
        features()

        # ── sold from the shop, returned, and the last piece received ────
        t.sale(customer, [sold], 1500, phone)
        gone = history(reader, sold)
        t.check(g, "one sold from the shop: 4 / 1 / 4, the piece leaves the serial lists and keeps its last location",
                quantities(reader, phone) == {str(main_id): 4, "moving": 1, str(shop_id): 4}
                and in_stock_quantity(reader, phone) == 9
                and sold not in pieces(reader, report="stock-report")[1]
                and sold not in pieces(reader, report="item-detail", item=phone)[1]
                and (gone["state"], gone["location"], gone["in_shipping"]) == ("sold", shop, False)
                and {row["serial"]: row["sold"] for row in transfers(reader).json()["rows"]}[sold] is True,
                quantities(reader, phone))
        t.sale_return(customer, [sold])
        t.check(g, "the customer returns it: 4 / 1 / 5, and it is back at the shop without anyone choosing",
                quantities(reader, phone) == {str(main_id): 4, "moving": 1, str(shop_id): 5}
                and in_stock_quantity(reader, phone) == 10
                and pieces(reader, report="stock-report")[1][sold] == [shop_id, None, None]
                and history(reader, sold)["state"] == "in_stock", quantities(reader, phone))
        t.sale(customer, [late], 1500, phone)
        told = post(seller, lookup("sale"), {"serials": [late]}).json()["serials"][0]
        t.check(g, "a piece in shipping can be sold: it stays on its transfer and counts nowhere",
                quantities(reader, phone) == {str(main_id): 4, str(shop_id): 5} and in_stock_quantity(reader, phone) == 9
                and (told["state"], told["in_shipping"], told["transfer_no"]) == ("sold", True, number)
                and transfers(reader, state="in_shipping").json()["rows"][0]["sold"] is True, told)
        t.sale_return(customer, [late])
        t.call_json("SELECT receive_stock_location_transfer(%s, NULL, %s, %s, %s)",
                    [transfer_id, "2025-07-09", t.user_id, str(uuid4())])
        found = transfers(reader).json()
        t.check(g, "the last piece received: 4 at the main location, none in shipping, 6 at the shop",
                quantities(reader, phone) == {str(main_id): 4, str(shop_id): 6}
                and in_stock_quantity(reader, phone) == 10 and quantities(reader, other) == {str(main_id): 3}
                and found["totals"] == {"pieces": 6, "transfers": 1, "in_shipping": 0, "received": 6,
                                        "cancelled": 0, "dropped": 0}
                and {row["serial"]: row["days"] for row in found["rows"]}[late] == 4, quantities(reader, phone))
        per_item = reader.get(STOCK, {"report": "stock-summary"}).json()["items"]
        t.check(g, "every item's quantities per location add up to its quantity in stock on the Stock Report",
                all(sum(per_item.get(str(row["item_id"]), {}).values()) == int(row["quantity_in_stock"])
                    for row in post(reader, "/accountsReports/stock-summary/").json()))

        # ── a cancelled piece, and a location that holds nothing ─────────
        back = t.call_json("SELECT create_stock_location_transfer(%s, %s, %s, %s, %s::text[], %s, %s)",
                           [shop_id, depot_id, "2025-07-10", "", shipped[:2], t.user_id, str(uuid4())])
        t.call_json("SELECT cancel_stock_location_transfer(%s, %s::text[], %s, %s, %s)",
                    [back["id"], shipped[:1], "sent by mistake", t.user_id, str(uuid4())])
        moves = history(reader, shipped[0])["moves"]
        found = transfers(reader, location=depot_id).json()
        t.check(g, "a cancelled piece is back where it left, and both its moves stay in its ledger",
                [(move["transfer_no"], move["state"]) for move in moves]
                == [(number, "received"), (back["transfer_no"], "cancelled")]
                and history(reader, shipped[0])["location"] == shop
                and quantities(reader, phone) == {str(main_id): 4, str(shop_id): 5, "moving": 1}
                and found["totals"] == {"pieces": 2, "transfers": 1, "in_shipping": 1, "received": 0,
                                        "cancelled": 1, "dropped": 0}
                and {row["serial"]: row["days"] for row in found["rows"]}[shipped[0]] is None, moves)

        # ── switched off again ───────────────────────────────────────────
        settings(enabled=False)
        page, shown = report_page(reader)
        t.check(g, "switched off, the stock reports page says nothing about locations again",
                page.status_code == 200 and shown is None and b"stock_location_reports" not in page.content
                and b"btn-stock-transfers" not in page.content)
        t.check(g, "switched off, nothing about locations is read beside a report or on a sale screen",
                refused(reader.get(STOCK, {"report": "stock-summary"}))
                and refused(reader.get(SERIAL, {"report": "serial-ledger", "serial": shipped[0]}))
                and refused(transfers(reader)) and refused(post(seller, lookup("sale"), {"serials": [late]}))
                and all(sale_page(session, url)[1] is None and b"stock-location-sale" not in session.get(url).content
                        for url, session in sale_screens))
    finally:
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        for user in users:
            user.delete()


if __name__ == "__main__":
    if not (ROOT / "stock_locations/reports.py").is_file():
        print("SKIP: the historical runtime predates the stock location reports.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
