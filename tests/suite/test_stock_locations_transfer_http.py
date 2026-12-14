#!/usr/bin/env python3
"""Stock transfers through the Django runtime, against real PostgreSQL tenant schemas.

Shipping serials from one location to another, receiving them, and the
corrections: who may do each, what a bad or repeated request does, that two
people cannot ship the same serial, that a transfer never changes a book or a
stock quantity, and what stays readable once the option is switched off.
"""

import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from uuid import uuid4

from _harness import DSN, psycopg2, standalone
from psycopg2 import sql
from test_stock_locations import clear, ledger, restore, snapshot

ROOT = Path(__file__).resolve().parents[2]
GROUP = "stock transfers screens"
SETTINGS = "SELECT set_stock_location_settings(%s::jsonb, 'stock locations test', 'disposable fixture')"
SCREEN = "/stock-locations/"
LIST = "/stock-locations/lookup/transfers/"
CHECK = "/stock-locations/lookup/serials/"
CREATE = "/stock-locations/transfers/create/"
SHIP_DATE = "2025-07-05"


def run(t):
    saved = snapshot(t)
    try:
        clear(t)
        requests(t)
    finally:
        restore(t, saved)
    t.assert_tb(GROUP, "the stock transfers screens")
    t.no_empty_journals(GROUP, "stock transfers screens")


def requests(t):
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.db import connection
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    Company.objects.filter(pk=company.pk).update(disabled_features=[], is_suspended=False)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(*codenames, view_only=False):
        user = get_user_model().objects.create(username=f"transfer_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        return user

    def signed_in(user):
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def location_id(name):
        return t.one("SELECT location_id FROM stock_locations WHERE upper(location_name) = upper(%s)", [name])

    def post(session, url, payload):
        body = payload if isinstance(payload, str) else json.dumps(payload)
        return session.post(url, body, content_type="application/json")

    def detail(transfer):
        return f"/stock-locations/lookup/transfer/{transfer}/"

    def step(transfer, name):
        return f"/stock-locations/transfers/{transfer}/{name}/"

    def shipment(serials, origin, target, key=None, date=SHIP_DATE, note=""):
        return {"from_id": location_id(origin), "to_id": location_id(target), "ship_date": date, "note": note,
                "serials": serials, "request_key": key or str(uuid4())}

    def keyed(**payload):
        return {**payload, "request_key": str(uuid4())}

    def states(transfer):
        return {line["serial"]: line["state"] for line in transfer["lines"]}

    def numbers(transfer):
        return (transfer["status"], transfer["pieces"], transfer["waiting"], transfer["received"],
                transfer["cancelled"])

    def transfers():
        return t.one("SELECT count(*) FROM stock_location_transfers")

    def moving(serial):
        return t.one("SELECT count(*) FROM stock_location_transfer_units tu JOIN purchaseunits u USING (unit_id) "
                     "WHERE u.serial_number = %s AND tu.state = 'shipped'", [serial])

    def said(answer, words, status=409):
        return answer.status_code == status and answer.json()["ok"] is False and words in answer.json()["message"]

    def screen_data(session):
        page = session.get(SCREEN)
        found = re.search(rb'<script id="stock-locations-data" type="application/json">(.*?)</script>',
                          page.content, re.S)
        return page, (json.loads(found.group(1)) if found else None)

    try:
        rights = ("view_stock_transfer", "create_stock_transfer", "receive_stock_transfer", "manage_stock_locations")
        shipper_user = member("view_stock_transfer", "create_stock_transfer")
        receiver_user = member("view_stock_transfer", "receive_stock_transfer")
        shipper, receiver = signed_in(shipper_user), signed_in(receiver_user)
        watcher = signed_in(member("view_stock_transfer"))
        blind = signed_in(member("create_stock_transfer", "receive_stock_transfer"))
        keeper = signed_in(member("manage_stock_locations"))
        onlooker = signed_in(member(*rights, view_only=True))
        outsider = signed_in(member("view_purchase"))
        vendor, customer = t.add_party("Vendor"), t.add_party("Customer")
        item, other = t.add_item(sale_price=1500), t.add_item(sale_price=900)
        serials, more = t.serials("SLT", 9), t.serials("SLU", 3)
        t.purchase(vendor, serials, 1000, item)
        t.purchase(vendor, more, 500, other)
        main, shop, depot = t.name("TR MAIN"), t.name("TR SHOP"), t.name("TR DEPOT")

        # ── never switched on ────────────────────────────────────────────
        t.check(g, "never switched on, nothing about transfers can be read or saved",
                shipper.get(LIST).status_code == 403 and shipper.get(detail(1)).status_code == 403
                and post(shipper, CHECK, {"serials": serials[:1]}).status_code == 403
                and post(shipper, CREATE, {}).status_code == 403
                and post(receiver, step(1, "receive"), {}).status_code == 403 and transfers() == 0)

        settings(enabled=True, starting_location=main)
        for name in (shop, depot):
            t.exec("SELECT save_stock_location(%s::jsonb, %s)", [json.dumps({"name": name}), t.user_id])

        # ── who is shown what ────────────────────────────────────────────
        page, shown = screen_data(shipper)
        t.check(g, "a user who may ship is offered a new transfer, and the transfers script",
                page.status_code == 200 and shown["transfers"]["can_ship"] is True
                and shown["transfers"]["can_receive"] is False and b"data-stock-transfer-start" in page.content
                and b"data-stock-transfer-form" in page.content and b"js/stock_location_transfers" in page.content,
                shown and {key: shown["transfers"][key] for key in ("can_ship", "can_receive")})
        page, shown = screen_data(receiver)
        t.check(g, "a user who may only receive sees the transfers without the new transfer form",
                shown["transfers"]["can_ship"] is False and shown["transfers"]["can_receive"] is True
                and b"data-stock-transfers" in page.content and b"data-stock-transfer-start" not in page.content
                and b"data-stock-transfer-form" not in page.content)
        t.check(g, "the screen is told where to read and save transfers",
                (shown["transfers"]["list_url"], shown["transfers"]["detail_url"], shown["transfers"]["check_url"],
                 shown["transfers"]["create_url"], shown["transfers"]["step_url"])
                == (LIST, detail(0), CHECK, CREATE, step(0, "step")) and shown["transfers"]["company"] == company.name,
                shown["transfers"])
        t.check(g, "a user who may only see transfers, and a view-only user, may neither ship nor receive",
                all((data["transfers"]["can_ship"], data["transfers"]["can_receive"]) == (False, False)
                    for data in (screen_data(watcher)[1], screen_data(onlooker)[1])))
        page, shown = screen_data(keeper)
        t.check(g, "a user who only manages locations is shown no transfers at all",
                page.status_code == 200 and shown["transfers"] is None and b"data-stock-transfer" not in page.content
                and b"js/stock_location_transfers" not in page.content and keeper.get(LIST).status_code == 403)
        t.check(g, "the rights to ship and receive mean nothing without the right to see transfers",
                blind.get(LIST).status_code == 403 and post(blind, CHECK, {"serials": serials[:1]}).status_code == 403
                and post(blind, CREATE, shipment(serials[:1], main, shop)).status_code == 403
                and outsider.get(LIST).status_code == 403 and outsider.get(detail(1)).status_code == 403)

        # ── the serial check ─────────────────────────────────────────────
        sold = more[2]
        t.sale(customer, [sold], 900, other)
        before = ledger(t)
        answer = post(shipper, CHECK, {"serials": [f"  {serials[0].lower()} ", sold, "NO-SUCH-SERIAL"]})
        found = answer.status_code == 200 and answer.json()["serials"]
        t.check(g, "the serial check says where each entered serial is, in the order entered",
                found and [(entry["found"], entry["serial"], entry["state"], entry["location"], entry["in_shipping"])
                           for entry in found]
                == [(True, serials[0], "in_stock", main, False), (True, sold, "sold", main, False),
                    (False, None, None, None, False)] and found[2]["entered"] == "NO-SUCH-SERIAL", answer.content[:400])
        t.check(g, "only a user who may ship can check serials",
                all(post(session, CHECK, {"serials": serials[:1]}).status_code == 403
                    for session in (receiver, watcher, onlooker)))
        for label, payload in (("no serials", {}), ("an empty list", {"serials": []}), ("text for a list", {"serials": "A"}),
                               ("a number for a serial", {"serials": [5]}), ("a blank serial", {"serials": [" "]}),
                               ("a serial of 101 characters", {"serials": ["S" * 101]}),
                               ("1001 serials", {"serials": [f"S{n}" for n in range(1001)]}),
                               ("a body that is not an object", ["A"]), ("a body that is not JSON", "{serials")):
            answer = post(shipper, CHECK, payload)
            t.check(g, f"a serial check with {label} is refused", answer.status_code == 400, answer.content[:200])

        # ── shipping ─────────────────────────────────────────────────────
        first = shipment(serials[:3] + more[:1], main, shop, note="  weekly run  ")
        answer = post(shipper, CREATE, first)
        made = answer.status_code == 200 and answer.json()
        transfer = made and made["transfer"]
        t.check(g, "a transfer ships the serials: every piece is in shipping, under the name of who shipped it",
                transfer and numbers(transfer) == ("in_shipping", 4, 4, 0, 0) and transfer["from"] == main
                and transfer["to"] == shop and transfer["ship_date"] == SHIP_DATE and transfer["note"] == "weekly run"
                and transfer["created_by"] == shipper_user.username and transfer["can_add"] is True
                and set(states(transfer).values()) == {"in_shipping"}, answer.content[:400])
        number = transfer["id"]
        counted = {row["name"]: (row["leaving"], row["arriving"]) for row in made["locations"]}
        t.check(g, "the answer carries the locations with the stock leaving and arriving",
                counted[main] == (4, 0) and counted[shop] == (0, 4) and counted[depot] == (0, 0), counted)
        again = post(shipper, CREATE, first)
        t.check(g, "the same request sent again ships nothing twice", again.status_code == 200
                and again.json()["transfer"]["id"] == number and transfers() == 1 and moving(serials[0]) == 1,
                again.content[:200])
        answer = post(shipper, CREATE, {**first, "serials": serials[3:4]})
        t.check(g, "a request key used again for a different shipment is refused",
                said(answer, "already used for a different change") and transfers() == 1, answer.content[:200])
        t.check(g, "only a user who may ship can create a transfer",
                all(post(session, CREATE, shipment(serials[3:4], main, shop)).status_code == 403
                    for session in (receiver, watcher, onlooker)) and transfers() == 1)
        good = shipment(serials[3:4], main, shop)
        for label, change in (("no request key", {"request_key": None}), ("a request key that is not one", {"request_key": "x"}),
                              ("a date that is not one", {"ship_date": "2025-13-01"}), ("a date in another form", {"ship_date": "5/7/2025"}),
                              ("a location that is not a number", {"from_id": str(location_id(main))}),
                              ("a location that is true", {"to_id": True}), ("no serials", {"serials": []}),
                              ("a note that is not text", {"note": 5})):
            answer = post(shipper, CREATE, {**good, **change})
            t.check(g, f"a transfer with {label} is refused", answer.status_code == 400 and transfers() == 1,
                    answer.content[:200])
        for label, payload, words in (
                ("the same location twice", shipment(serials[3:4], main, main), "two different active locations"),
                ("a serial that does not exist", shipment(["NO-SUCH-SERIAL"], main, shop), "was not found"),
                ("a sold serial", shipment([sold], main, shop), "is not in stock"),
                ("a serial already in shipping", shipment(serials[:1], main, depot), "already in shipping"),
                ("a serial that is somewhere else", shipment(serials[3:4], shop, depot), "not at the location"),
                ("a note of 501 characters", shipment(serials[3:4], main, shop, note="n" * 501), "at most 500")):
            answer = post(shipper, CREATE, payload)
            t.check(g, f"a transfer with {label} is refused in words", said(answer, words) and transfers() == 1,
                    answer.content[:300])

        # ── reading ──────────────────────────────────────────────────────
        listed = watcher.get(LIST).json()["transfers"]
        t.check(g, "the list shows the transfer with its counts", len(listed) == 1 and listed[0]["id"] == number
                and (listed[0]["pieces"], listed[0]["waiting"], listed[0]["status"]) == (4, 4, "in_shipping"), listed)
        t.check(g, "the list can be narrowed to one state",
                len(watcher.get(LIST + "?status=in_shipping").json()["transfers"]) == 1
                and watcher.get(LIST + "?status=received").json()["transfers"] == []
                and watcher.get(LIST + "?status=shipped").status_code == 400)
        opened = watcher.get(detail(number))
        t.check(g, "one transfer opens with its pieces, item by item", opened.status_code == 200
                and sorted((line["item_name"], line["serial"]) for line in opened.json()["transfer"]["lines"])
                == sorted([(item, serial) for serial in serials[:3]] + [(other, more[0])]), opened.content[:400])
        t.check(g, "a transfer that does not exist is not found",
                watcher.get(detail(number + 1000)).status_code == 404 and watcher.get(detail(0)).status_code == 404
                and watcher.get(detail(10 ** 19)).status_code == 404)
        t.check(g, "reading routes answer only GET, saving routes only POST",
                post(watcher, LIST, {}).status_code == 405 and shipper.get(CREATE).status_code == 405
                and shipper.get(CHECK).status_code == 405 and shipper.get(step(number, "receive")).status_code == 405)

        # ── before the first receipt: more serials, another date ─────────
        joining = keyed(serials=[serials[3]])
        answer = post(shipper, step(number, "add"), joining)
        t.check(g, "more serials join a transfer that has not been received",
                answer.status_code == 200 and numbers(answer.json()["transfer"]) == ("in_shipping", 5, 5, 0, 0),
                answer.content[:300])
        answer = post(shipper, step(number, "add"), joining)
        t.check(g, "the same request to add serials sent again adds nothing twice",
                answer.status_code == 200 and answer.json()["transfer"]["pieces"] == 5, answer.content[:200])
        t.check(g, "only a user who may ship can add serials, and only with a request key",
                post(receiver, step(number, "add"), keyed(serials=[serials[4]])).status_code == 403
                and post(shipper, step(number, "add"), {"serials": [serials[4]]}).status_code == 400
                and post(shipper, step(number, "add"), keyed(serials=None)).status_code == 400
                and moving(serials[4]) == 0)
        answer = post(shipper, step(number, "update"), {"ship_date": "2025-07-06", "note": "second run"})
        t.check(g, "the ship date and note of a transfer can be corrected",
                answer.status_code == 200 and answer.json()["transfer"]["ship_date"] == "2025-07-06"
                and answer.json()["transfer"]["note"] == "second run", answer.content[:300])
        t.check(g, "only a user who may ship can correct them, and only with a real date",
                post(receiver, step(number, "update"), {"ship_date": "2025-07-07", "note": ""}).status_code == 403
                and post(shipper, step(number, "update"), {"ship_date": "soon", "note": ""}).status_code == 400
                and post(shipper, step(number, "update"), {"note": "no date"}).status_code == 400)

        # ── receiving ────────────────────────────────────────────────────
        t.check(g, "a receipt dated before the ship date is refused in words",
                said(post(receiver, step(number, "receive"), keyed(serials=serials[:2], received_on="2025-07-05")),
                     "cannot be before the ship date"))
        receipt = keyed(serials=serials[:2], received_on="2025-07-08")
        answer = post(receiver, step(number, "receive"), receipt)
        transfer = answer.status_code == 200 and answer.json()["transfer"]
        t.check(g, "the ticked pieces are received, under the name of who received them",
                transfer and numbers(transfer) == ("in_shipping", 5, 3, 2, 0) and transfer["can_add"] is False
                and [(line["state"], line["received_on"], line["received_by"]) for line in transfer["lines"]
                     if line["serial"] in serials[:2]] == [("received", "2025-07-08", receiver_user.username)] * 2,
                answer.content[:400])
        counted = {row["name"]: (row["pieces"], row["leaving"], row["arriving"]) for row in answer.json()["locations"]}
        t.check(g, "received pieces count at the location they arrived at", counted[shop] == (2, 0, 3)
                and counted[main][1] == 3, counted)
        answer = post(receiver, step(number, "receive"), receipt)
        t.check(g, "the same receipt sent again receives nothing twice",
                answer.status_code == 200 and numbers(answer.json()["transfer"]) == ("in_shipping", 5, 3, 2, 0)
                and t.one("SELECT count(*) FROM stock_location_history WHERE action = 'received'") == 2,
                answer.content[:200])
        t.check(g, "only a user who may receive can receive",
                all(post(session, step(number, "receive"), keyed(serials=None, received_on="2025-07-08")).status_code == 403
                    for session in (shipper, watcher, onlooker)))
        for label, payload in (("no date", keyed(serials=None)), ("serials that are not a list", keyed(serials="all", received_on="2025-07-08")),
                               ("no request key", {"serials": None, "received_on": "2025-07-08"})):
            answer = post(receiver, step(number, "receive"), payload)
            t.check(g, f"a receipt with {label} is refused", answer.status_code == 400, answer.content[:200])
        t.check(g, "once a piece is received no serial can join and the ship date is fixed, in words",
                said(post(shipper, step(number, "add"), keyed(serials=[serials[4]])), "can be added only while")
                and said(post(shipper, step(number, "update"), {"ship_date": "2025-07-07", "note": "x"}),
                         "cannot change after a piece has been received")
                and post(shipper, step(number, "update"), {"ship_date": "2025-07-06", "note": "third"}).status_code == 200)

        # ── corrections ──────────────────────────────────────────────────
        answer = post(receiver, step(number, "undo"), keyed(serials=serials[:1], reason="counted again"))
        t.check(g, "a receipt is undone with a reason: the piece is in shipping again",
                answer.status_code == 200 and numbers(answer.json()["transfer"]) == ("in_shipping", 5, 4, 1, 0)
                and states(answer.json()["transfer"])[serials[0]] == "in_shipping", answer.content[:300])
        t.check(g, "undoing a receipt needs the right to receive, the serials and a reason",
                post(shipper, step(number, "undo"), keyed(serials=serials[1:2], reason="x")).status_code == 403
                and post(receiver, step(number, "undo"), keyed(serials=None, reason="x")).status_code == 400
                and said(post(receiver, step(number, "undo"), keyed(serials=serials[1:2])), "enter a reason")
                and said(post(receiver, step(number, "undo"), keyed(serials=serials[1:2], reason="  ")), "enter a reason")
                and said(post(receiver, step(number, "undo"), keyed(serials=serials[2:3], reason="x")), serials[2]))
        answer = post(shipper, step(number, "cancel"), keyed(serials=serials[2:3], reason="left behind"))
        t.check(g, "a piece in shipping is cancelled with a reason and counts where it was shipped from again",
                answer.status_code == 200 and numbers(answer.json()["transfer"]) == ("in_shipping", 5, 3, 1, 1)
                and states(answer.json()["transfer"])[serials[2]] == "cancelled"
                and post(shipper, CHECK, {"serials": serials[2:3]}).json()["serials"][0]["location"] == main
                and moving(serials[2]) == 0, answer.content[:300])
        t.check(g, "cancelling needs the right to ship and a reason, and never touches a received piece",
                post(receiver, step(number, "cancel"), keyed(serials=None, reason="x")).status_code == 403
                and said(post(shipper, step(number, "cancel"), keyed(serials=None)), "Enter a reason")
                and said(post(shipper, step(number, "cancel"), keyed(serials=serials[1:2], reason="x")), serials[1]))
        answer = post(shipper, step(number, "cancel"), keyed(serials=None, reason="lorry broke down"))
        t.check(g, "cancelling everything not received leaves the received piece and closes the transfer",
                answer.status_code == 200 and numbers(answer.json()["transfer"]) == ("received", 5, 0, 1, 4)
                and states(answer.json()["transfer"])[serials[1]] == "received", answer.content[:300])
        t.check(g, "the closed transfer moves to the received list",
                [row["id"] for row in watcher.get(LIST + "?status=received").json()["transfers"]] == [number]
                and watcher.get(LIST + "?status=in_shipping").json()["transfers"] == [])
        second = post(shipper, CREATE, shipment(serials[2:5], main, depot)).json()["transfer"]["id"]
        answer = post(receiver, step(second, "receive"), keyed(serials=None, received_on=SHIP_DATE))
        t.check(g, "every piece in shipping is received at once when no serial is named",
                answer.status_code == 200 and numbers(answer.json()["transfer"]) == ("received", 3, 0, 3, 0)
                and said(post(receiver, step(second, "receive"), keyed(serials=None, received_on=SHIP_DATE)),
                         "waiting to be received"), answer.content[:300])
        third = post(shipper, CREATE, shipment(serials[5:6], main, shop)).json()["transfer"]["id"]
        answer = post(shipper, step(third, "cancel"), keyed(serials=None, reason="wrong lorry"))
        t.check(g, "a transfer whose every piece is cancelled is a cancelled transfer",
                answer.status_code == 200 and numbers(answer.json()["transfer"]) == ("cancelled", 1, 0, 0, 1)
                and [row["id"] for row in watcher.get(LIST + "?status=cancelled").json()["transfers"]] == [third])
        t.check(g, "a step that does not exist, or a transfer that does not, is refused",
                post(shipper, step(number, "delete"), {}).status_code == 404
                and post(shipper, step(0, "cancel"), keyed(serials=None, reason="x")).status_code == 404
                and said(post(shipper, step(number + 1000, "cancel"), keyed(serials=None, reason="x")), "was not found")
                and said(post(receiver, step(number + 1000, "receive"), keyed(serials=None, received_on=SHIP_DATE)),
                         "was not found"))
        t.check(g, "shipping, receiving and every correction changed no book, no stock and no stock report",
                ledger(t) == before)

        # ── two people, one serial ───────────────────────────────────────
        contested, answers, gate = serials[6], [], threading.Barrier(2)
        payloads = [shipment([contested, serials[7]], main, shop), shipment([contested, serials[8]], main, depot)]

        def race(payload):
            session = signed_in(shipper_user)
            try:
                gate.wait(timeout=30)
                answers.append(post(session, CREATE, payload))
            finally:
                connection.close()
        runners = [threading.Thread(target=race, args=[payload]) for payload in payloads]
        for runner in runners:
            runner.start()
        for runner in runners:
            runner.join(timeout=120)
        codes = sorted(answer.status_code for answer in answers)
        t.check(g, "two transfers sent at the same moment for one serial: one ships it, the other is refused in words",
                codes == [200, 409] and moving(contested) == 1 and moving(serials[7]) + moving(serials[8]) == 1
                and any(said(answer, "already in shipping") for answer in answers),
                [(answer.status_code, answer.content[:160]) for answer in answers])

        # ── one piece arrives while it is being cancelled ────────────────
        # The receipt is held open, not yet committed, until the cancellation is seen waiting for it.
        won = t.one("SELECT tu.transfer_id FROM stock_location_transfer_units tu JOIN purchaseunits u USING (unit_id) "
                    "WHERE u.serial_number = %s AND tu.state = 'shipped'", [contested])

        def direct():
            link = psycopg2.connect(**DSN)
            cursor = link.cursor()
            cursor.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(t.schema)))
            cursor.execute("SET statement_timeout TO '30s'")
            link.commit()
            return link, cursor

        outcome, waited = [], False
        receipt, receipt_cursor = direct()
        try:
            receipt_cursor.execute("SELECT receive_stock_location_transfer(%s, %s, %s::date, %s, %s::uuid)",
                                   [won, [contested], SHIP_DATE, receiver_user.pk, str(uuid4())])

            def cancel():
                link, cursor = direct()
                try:
                    cursor.execute("SELECT cancel_stock_location_transfer(%s, %s, %s, %s, %s::uuid)",
                                   [won, [contested], "sent by mistake", shipper_user.pk, str(uuid4())])
                    link.commit()
                    outcome.append("saved")
                except psycopg2.Error as exc:
                    link.rollback()
                    outcome.append(exc.diag.message_primary)
                finally:
                    link.close()
            runner = threading.Thread(target=cancel)
            runner.start()
            for _ in range(200):
                if not runner.is_alive():
                    break
                if t.one("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                         "AND pid <> pg_backend_pid() AND query LIKE %s", ["%cancel_stock_location_transfer(%"]):
                    waited = True
                    break
                time.sleep(0.05)
            receipt.commit()
            runner.join(timeout=60)
        finally:
            receipt.close()
        ended = t.q("SELECT state FROM stock_location_transfer_units WHERE transfer_id = %s AND serial_number = %s",
                    [won, contested])
        t.check(g, "a cancellation sent while the same piece is being received waits for the receipt, then is refused in words",
                waited and ended == [("received",)] and moving(contested) == 0
                and outcome == [f"Serial {contested} is not in shipping on this transfer."], (waited, ended, outcome))

        # ── switched off again ───────────────────────────────────────────
        count = transfers()
        settings(enabled=False)
        page, shown = screen_data(shipper)
        t.check(g, "switched off, the transfers stay readable and nothing is offered",
                page.status_code == 200 and (shown["transfers"]["can_ship"], shown["transfers"]["can_receive"]) == (False, False)
                and b"data-stock-transfer-start" not in page.content and b"data-stock-transfer-form" not in page.content
                and len(watcher.get(LIST).json()["transfers"]) == count and watcher.get(detail(number)).status_code == 200)
        t.check(g, "switched off, nothing can be checked, shipped, received or corrected",
                said(post(shipper, CHECK, {"serials": serials[:1]}), "switched off", 403)
                and said(post(shipper, CREATE, shipment(serials[5:6], main, shop)), "switched off", 403)
                and said(post(receiver, step(number, "undo"), keyed(serials=serials[1:2], reason="x")), "switched off", 403)
                and said(post(shipper, step(number, "update"), {"ship_date": "2025-07-06", "note": "x"}), "switched off", 403)
                and transfers() == count)
    finally:
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        for user in users:
            user.delete()


if __name__ == "__main__":
    if not (ROOT / "stock_locations/transfers.py").is_file():
        print("SKIP: the historical runtime predates stock transfers.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
