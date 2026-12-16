#!/usr/bin/env python3
"""Rules that keep stock, parties and drafts telling one story.

Two people cannot return the same piece to the vendor. An item is the same item in capitals and in
small letters. A piece keeps the item its sale, its return or its draft shows. A bill's shipping and
its location are saved together or not at all. A party keeps the accounts its entries stand on, its
opening entry keeps its date, the built-in cash parties keep their names, and a credit sale is made
to a customer. A draft says when its sale was deleted, and a saved sale takes its own serials back.
The server, the database and the screens go by one date, Pakistan's.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

from _harness import DSN, standalone
from test_stock_locations import clear, restore, snapshot

GROUP = "stock and party rules"
BILL_PAGE, SALE_PAGE, VENDOR_RETURN_PAGE, PARTY_PAGE, DRAFT_PAGE = (
    "/purchase/purchasing/", "/sale/sales/", "/purchaseReturn/create-purchase-return/", "/parties/update-party/",
    "/draft/")


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.db import connection as site
    from django.test import Client
    import psycopg2
    from tenancy.models import Company, Membership

    g = GROUP
    if not t.has_function("item_id_for_name"):
        print(f"  [{g}] not run on this build, which predates these rules")
        return

    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features, company.is_suspended = [], False
    company.save(update_fields=["disabled_features", "is_suspended"])
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(language=None):
        user = get_user_model().objects.create(username=f"rules_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=[
            f"{action}_{kind}" for action in ("view", "create", "update", "delete")
            for kind in ("sale", "purchase", "purchase_return", "party", "draft_invoice", "payment")]))
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        if language:
            session.cookies[settings.LANGUAGE_COOKIE_NAME] = language
        return session

    clerk, urdu = member(), member("ur")

    def day(ago):
        return (date.today() - timedelta(days=ago)).isoformat()

    def books():
        """Every row a refused change could have touched."""
        return t.q("SELECT (SELECT md5(string_agg(s::text, ',' ORDER BY sold_unit_id)) FROM soldunits s), "
                   "(SELECT md5(string_agg(p::text, ',' ORDER BY unit_id)) FROM purchaseunits p), "
                   "(SELECT md5(string_agg(p::text, ',' ORDER BY purchase_item_id)) FROM purchaseitems p), "
                   "(SELECT md5(string_agg(l::text, ',' ORDER BY line_id)) FROM journallines l), "
                   "(SELECT md5(string_agg(p::text, ',' ORDER BY party_id)) FROM parties p), "
                   "(SELECT md5(string_agg(i::text, ',' ORDER BY item_id)) FROM items i), "
                   "(SELECT md5(string_agg(i::text, ',' ORDER BY sales_invoice_id)) FROM salesinvoices i), "
                   "(SELECT md5(string_agg(b::text, ',' ORDER BY purchase_invoice_id)) FROM purchaseinvoices b)")

    def refused(name, sql, params, contains):
        before = books()
        t.err(g, name, sql, params, contains=contains)
        t.check(g, f"{name}: nothing is written", books() == before)

    def post(page, body, session=clerk):
        return session.post(page, json.dumps(body), content_type="application/json").json()

    def line(item, serials, price=100, **more):
        return {"item_name": item, "qty": len(serials), "unit_price": price,
                "serials": [{"serial": s, "comment": ""} for s in serials], **more}

    def save_bill(number, party, lines, when, session=clerk, **more):
        return post(BILL_PAGE, {"action": "submit", "party_name": party, "purchase_date": when, "purchase_id": number,
                                "purchase_type": "credit", "description": "", "items": lines, **more}, session)

    def save_sale(number, party, item, serials, price, when, session=clerk):
        return post(SALE_PAGE, {"action": "submit", "party_name": party, "sale_date": when, "sale_id": number,
                                "sale_type": "credit", "description": "", "force": True, "items": [
                                    {"item_name": item, "qty": len(serials), "unit_price": price,
                                     "serials": serials}]}, session)

    def said(answer, *words):
        return answer.get("success") is False and all(word in answer["message"] for word in words)

    def item_of(serial):
        return t.one("SELECT i.item_name FROM purchaseunits u JOIN purchaseitems p USING (purchase_item_id) "
                     "JOIN items i ON i.item_id = p.item_id WHERE u.serial_number = %s", [serial])

    vendor, other_vendor = t.add_party("Vendor"), t.add_party("Vendor")
    buyer, item, other_item = t.add_party("Customer"), t.add_item(), t.add_item()

    # ── At one in the morning in Pakistan it is the new day everywhere ─
    moment = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)
    with site.cursor() as cursor:
        cursor.execute("SELECT CURRENT_DATE, %s::timestamptz::date", [moment])
        database_today, database_day = cursor.fetchone()
    t.check(g, "the server and the database turn the day at midnight in Pakistan",
            [datetime.fromtimestamp(moment.timestamp()).date(), database_day] == [date(2026, 12, 16)] * 2, database_day)
    t.check(g, "and have one today", database_today == date.today() == t.one("SELECT CURRENT_DATE"), database_today)
    t.check(g, "which the screens are told", 'data-time-zone="Asia/Karachi"' in clerk.get(SALE_PAGE).content.decode())

    # ── A saved sale takes its own piece back, and no other ───────────
    mine, theirs, free = t.serials("OWN", 3)
    t.purchase(vendor, [mine, theirs, free], item_name=item, date=day(30))
    mine_sale, theirs_sale = t.sale(buyer, [mine], item_name=item, date=day(20)), t.sale(buyer, [theirs], item_name=item, date=day(20))

    def look(serial, sale_id=None):
        return clerk.get(f"/sale/lookup/{serial}/", {} if sale_id is None else {"sale_id": sale_id}).json()["success"]

    t.check(g, "a saved sale takes its own piece back", look(mine, mine_sale) is True)
    t.check(g, "and a piece in stock", look(free, mine_sale) is True)
    t.check(g, "not the piece of another sale", look(theirs, mine_sale) is False)
    t.check(g, "a new sale takes no sold piece",
            [look(mine), look(mine, ""), look(mine, "x"), look(free)] == [False, False, False, True])
    pasted = post("/sale/bulk-lookup/", {"raw": f"{mine}\n{theirs}\n{free}", "sale_id": str(mine_sale)})
    t.check(g, "the same for pasted serials", [line["serials"] for line in pasted["groups"]] == [[mine, free]]
            and [line["serial"] for line in pasted["invalid"]] == [theirs], pasted)

    # ── Two people return the same piece ─────────────────────────────
    a, b = t.serials("RA", 2)
    t.purchase(vendor, [a, b], item_name=item, date=day(30))
    RETURN = "SELECT create_purchase_return(%s, %s::jsonb, %s)"
    first, second = (psycopg2.connect(**DSN) for _ in range(2))
    try:
        for connection in (first, second):
            with connection.cursor() as cursor:
                cursor.execute(f'SET search_path TO "{t.schema}", public')
        own, rival = first.cursor(), second.cursor()
        own.execute(RETURN, [vendor, json.dumps([a]), t.user_id])
        kept = own.fetchone()[0]

        def colleague():
            try:
                rival.execute(RETURN, [vendor, json.dumps([a, b]), t.user_id])
                second.commit()
                return "saved"
            except Exception as exc:
                second.rollback()
                return str(exc).splitlines()[0]

        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(colleague)
            time.sleep(1.0)
            t.check(g, "a second return of the same piece waits for the first", not waiting.done())
            first.commit()
            answer = waiting.result(timeout=30)
    finally:
        first.close()
        second.close()
    t.check(g, "and is refused once the first is saved",
            answer == f"Serial {a} is not in stock or not found for this vendor", answer)
    t.check(g, "the piece is on one return, and the other piece is still in stock",
            t.q("SELECT purchase_return_id FROM purchasereturnitems WHERE serial_number = ANY(%s)", [[a, b]])
            == [(kept,)] and t.in_stock(a) is False and t.in_stock(b) is True)
    answer = post(VENDOR_RETURN_PAGE, {"action": "submit", "party_name": vendor, "serials": [b], "return_date": day(1),
                                       "description": ""})
    t.check(g, "a return saved alone works as before", answer.get("success") is True and t.in_stock(b) is False, answer)

    # ── One item, in capitals or small letters ───────────────────────
    phone = t.add_item(name=t.name("RULES PHONE"))
    count = lambda: t.one("SELECT count(*) FROM items WHERE upper(item_name) = upper(%s)", [phone])
    c, d, e, f = t.serials("RB", 4)
    answer = save_bill(None, vendor, [line(phone.lower(), [c, d])], day(30))
    bill = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices")
    t.check(g, "an item typed in small letters is the same item on a new bill",
            answer.get("success") is True and count() == 1 and item_of(c) == phone, answer)
    answer = save_bill(bill, vendor, [line(phone.title(), [c, d, e])], day(30))
    t.check(g, "and on a corrected bill", answer.get("success") is True and count() == 1 and item_of(e) == phone, answer)
    answer = save_sale(None, buyer, phone.lower(), [c], 150, day(20))
    sale = t.one("SELECT max(sales_invoice_id) FROM salesinvoices")
    t.check(g, "and on a new sale", answer.get("success") is True and t.in_stock(c) is False
            and t.q("SELECT i.item_name FROM salesitems s JOIN items i USING (item_id) WHERE sales_invoice_id = %s",
                    [sale]) == [(phone,)], answer)
    answer = save_sale(sale, buyer, phone.lower(), [c, d], 150, day(20))
    t.check(g, "and on a corrected sale", answer.get("success") is True and t.in_stock(d) is False, answer)
    t.check(g, "and on a draft", t.exec("SELECT create_draft(%s, %s, %s::jsonb, %s)", [
        t.party_id(buyer), day(5), json.dumps([{"item_name": phone.lower(), "qty": 1, "serials": [e]}]), t.user_id])
        is not None)
    held = t.one("SELECT max(draft_invoice_id) FROM draftinvoices")
    t.check(g, "and when that draft is converted", t.exec(
        "SELECT convert_draft_tranche(%s, %s::jsonb, %s, %s)", [held, json.dumps([
            {"item_name": phone.lower(), "qty": 1, "unit_price": 150, "serials": [e]}]), day(4), t.user_id]) is not None)
    twin = t.name("Rules Twin")
    for name in (twin.upper(), twin.lower()):
        t.exec("INSERT INTO items (item_name, sale_price) VALUES (%s, 1)", [name])
    save_bill(None, vendor, [line(twin.lower(), [f])], day(30))
    t.check(g, "two items that already differ only in capitals are told apart", item_of(f) == twin.lower(), item_of(f))
    answer = save_bill(None, vendor, [line(t.name("NO SUCH ITEM"), t.serials("RX", 1))], day(30))
    t.check(g, "an item that does not exist is still refused", said(answer, "Not exists"), answer)
    answer = save_sale(None, buyer, other_item, [b], 150, day(20))
    t.check(g, "a piece is still not sold as another item", said(answer, "does not belong to"), answer)

    # ── The item of a piece that moved ───────────────────────────────
    sold, back, vend, kept_piece, free, other = t.serials("RC", 6)
    pieces = [sold, back, vend, kept_piece, free]
    bill, _ = t.purchase(vendor, pieces, item_name=item, date=day(30))
    number = t.sale(buyer, [sold, back], item_name=item, date=day(20))
    returned = t.sale_return(buyer, [back])
    to_vendor = t.purchase_return(vendor, [vend])
    draft = t.exec("SELECT create_draft(%s, %s, %s::jsonb, %s)", [
        t.party_id(buyer), day(5), json.dumps([{"item_name": item, "qty": 1, "serials": [kept_piece]}]), t.user_id])
    UPDATE = "SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s)"
    for name, moved in (("sold", sold), ("sold and returned", back), ("returned to the vendor", vend),
                        ("held on a draft", kept_piece)):
        lines = [line(item, [s for s in pieces if s != moved]), line(other_item, [moved])]
        refused(f"another item for a piece that is {name}", UPDATE,
                [bill, json.dumps(lines), vendor, day(30), t.user_id], moved)
        before, answer = books(), save_bill(bill, vendor, lines, day(30))
        t.check(g, f"the screen says which piece is {name}", said(answer, moved, "item") and books() == before, answer)
    answer = save_bill(bill, vendor, lines, day(30), session=urdu)
    t.check(g, "the screen says it in the user's language", answer.get("success") is False
            and kept_piece in answer["message"] and "The item" not in answer["message"], answer)
    answer = save_bill(bill, vendor, [line(item, pieces[:4], 110), line(other_item, [free, other], 90)], day(29))
    t.check(g, "the other lines, the price, the date and a piece in stock can be changed",
            answer.get("success") is True and [item_of(s) for s in (sold, free, other)] == [item, other_item, other_item]
            and float(t.one("SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [bill])) == 620,
            answer)
    answer = save_bill(bill, vendor, [line(item.lower(), pieces[:4], 110), line(other_item, [free, other], 90)], day(29))
    t.check(g, "small letters are not another item", answer.get("success") is True and item_of(sold) == item, answer)
    t.exec("SELECT delete_draft(%s)", [draft])
    t.exec("SELECT delete_purchase_return(%s)", [to_vendor])
    t.exec("SELECT delete_sale_return(%s)", [returned])
    t.exec("SELECT delete_sale(%s)", [number])
    answer = save_bill(bill, vendor, [line(other_item, [*pieces, other])], day(29))
    t.check(g, "once its documents are undone, a piece can be given another item",
            answer.get("success") is True and item_of(sold) == other_item, answer)
    t.assert_tb(g, "changing the items of a bill")

    # ── A bill's shipping and its location ───────────────────────────
    carrier, piece = t.add_party("Expense"), t.serials("RD", 1)
    columns = "attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, paid_from_party_id"
    shipping, locations = t.q(f"SELECT {columns} FROM landed_cost_settings"), snapshot(t)
    try:
        clear(t)
        t.exec("DELETE FROM landed_cost_settings")
        t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
               "paid_from_kind) VALUES (true, true, %s, 'cash')", [t.party_id(carrier)])
        t.call_json("SELECT set_stock_location_settings(%s::jsonb, 'rules test', 'disposable fixture')",
                    [json.dumps({"enabled": True, "starting_location": t.name("MAIN")})])
        bill, _ = t.purchase(vendor, piece, item_name=item, date=day(10))
        same = [line(item, piece, 100, shipping="15")]
        vouchers = lambda: t.q("SELECT (SELECT count(*) FROM payments), (SELECT count(*) FROM journalentries), "
                               "(SELECT count(*) FROM landed_cost_links), (SELECT count(*) FROM landed_cost_bill_shipping)")
        before, payment = vouchers(), {"shipping": {"paid_from": {"kind": "cash"}}}
        answer = save_bill(bill, vendor, same, day(10), location_id=987654321, **payment)
        t.check(g, "a refused location saves no shipping either", answer.get("success") is False
                and vouchers() == before, (answer, before, vouchers()))
        answer = save_bill(bill, vendor, same, day(10), **payment)
        t.check(g, "the same shipping alone is saved", answer.get("success") is True and vouchers() != before, answer)
        answer = save_bill(bill, vendor, [line(item, piece, 100, shipping="")], day(10), shipping={"paid_from": None})
        t.check(g, "and can be taken off again", answer.get("success") is True
                and vouchers()[0][3] == before[0][3], (answer, vouchers()))
    finally:
        t.exec("DELETE FROM landed_cost_settings")
        if shipping:
            t.exec(f"INSERT INTO landed_cost_settings ({columns}) VALUES (%s, %s, %s, %s, %s)", list(shipping[0]))
        restore(t, locations)

    # ── A party keeps the accounts its entries stand on ──────────────
    SAVE = "SELECT update_party_from_json(%s, %s::jsonb)"

    def details(name, **changes):
        row = t.q("SELECT party_name, party_type, opening_balance::float, balance_type FROM parties "
                  "WHERE party_name = %s", [name])[0]
        return {"party_name": row[0], "party_type": row[1], "opening_balance": row[2], "balance_type": row[3],
                "contact_info": "", "address": "", **changes}

    def save_party(name, session=clerk, **changes):
        answer = session.post(PARTY_PAGE, {**details(name, **changes), "party_id": t.party_id(name),
                                           "secondary_account_type": ""}, HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()
        return {"success": answer["status"] == "success", "message": answer["message"]}

    def type_of(name):
        return t.one("SELECT party_type FROM parties WHERE party_name = %s", [name])

    def new_stock():
        serial = t.serials("RE", 1)
        t.purchase(vendor, serial, item_name=item, date=day(30))
        return serial

    def from_sale(party):
        t.sale(party, new_stock(), item_name=item, date=day(20))

    def from_sale_return(party):
        serial = new_stock()
        t.sale(party, serial, item_name=item, date=day(20))
        t.sale_return(party, serial)

    def from_purchase_return(party):
        serial = t.serials("RF", 1)
        t.purchase(party, serial, item_name=item, date=day(30))
        t.purchase_return(party, serial)

    partner = t.add_party("Both")
    customer_side = {"a sale": from_sale, "a sale return": from_sale_return,
                     "a receipt": lambda party: t.receipt(party, 50), "a transfer": lambda party: t.contra(party, partner, 50)}
    vendor_side = {"a purchase": lambda party: t.purchase(party, t.serials("RG", 1), item_name=item, date=day(30)),
                   "a purchase return": from_purchase_return, "a payment": lambda party: t.payment(party, 50),
                   "a transfer": lambda party: t.contra(partner, party, 50)}
    for kind, other_kind, made, words in (("Customer", "Vendor", customer_side, "as a customer"),
                                          ("Vendor", "Customer", vendor_side, "as a vendor")):
        for entry, make in made.items():
            party = t.add_party(kind)
            make(party)
            refused(f"a {kind.lower()} with {entry} cannot become only a {other_kind.lower()}", SAVE,
                    [t.party_id(party), json.dumps(details(party, party_type=other_kind))], words)
        before, answer = books(), save_party(party, party_type=other_kind)
        t.check(g, f"the screen says why, and suggests Both, for a {kind.lower()}",
                said(answer, words, "Both") and books() == before, answer)
        answer = save_party(party, session=urdu, party_type=other_kind)
        t.check(g, f"in the user's language, for a {kind.lower()}",
                answer["success"] is False and words not in answer["message"], answer)
        owed = t.party_balance(party)
        answer = save_party(party, party_type="Both")
        t.check(g, f"a {kind.lower()} with entries can become Both", answer["success"] is True and type_of(party) == "Both"
                and t.party_balance(party) == owed, answer)
        answer = save_party(party, party_type=other_kind)
        t.check(g, f"and then not only a {other_kind.lower()}", said(answer, words) and type_of(party) == "Both", answer)
        answer = save_party(party, party_type=kind)
        t.check(g, f"but a {kind.lower()} again", answer["success"] is True and type_of(party) == kind, answer)
        empty = t.add_party(kind)
        answer = save_party(empty, party_type=other_kind)
        t.check(g, f"a {kind.lower()} without entries can become a {other_kind.lower()}",
                answer["success"] is True and type_of(empty) == other_kind, answer)
        opened = t.add_party(kind, 70, "Debit" if kind == "Customer" else "Credit")
        answer = save_party(opened, party_type=other_kind, balance_type="Credit" if kind == "Customer" else "Debit")
        t.check(g, f"and so can one with only an opening balance ({kind.lower()})",
                answer["success"] is True and type_of(opened) == other_kind, answer)

    # A party already changed, as the old rule allowed it: its account is gone from the party.
    changed = t.add_party("Customer")
    serial = new_stock()
    number = t.sale(changed, serial, item_name=item, date=day(20))
    t.exec("UPDATE parties SET party_type = 'Vendor', ar_account_id = NULL, ap_account_id = "
           "(SELECT account_id FROM chartofaccounts WHERE account_code = '2000') WHERE party_name = %s", [changed])
    answer = save_party(changed, contact_info="0300")
    t.check(g, "a party that was already changed can still be edited", answer["success"] is True
            and type_of(changed) == "Vendor", answer)
    answer = save_sale(number, changed, item, serial, 160, day(20))
    t.check(g, "its old sale says what to do", said(answer, changed, "Both"), answer)
    answer = save_party(changed, party_type="Both")
    t.check(g, "it can become Both", answer["success"] is True and type_of(changed) == "Both", answer)
    answer = save_sale(number, changed, item, serial, 160, day(20))
    t.check(g, "and then its old sale can be changed again", answer.get("success") is True
            and abs(t.party_balance(changed)) == 160, answer)

    # ── The date of an opening entry ─────────────────────────────────
    def opening(name):
        return t.q("SELECT j.journal_id, j.entry_date::text, j.description, "
                   "(SELECT json_agg(json_build_array(a.account_code, l.party_id IS NOT NULL, l.debit::float, "
                   "l.credit::float) ORDER BY l.debit DESC) FROM journallines l JOIN chartofaccounts a USING (account_id) "
                   "WHERE l.journal_id = j.journal_id) FROM journalentries j WHERE EXISTS (SELECT 1 FROM journallines l "
                   "WHERE l.journal_id = j.journal_id AND l.party_id = %s) ORDER BY 1", [t.party_id(name)])

    opened = t.add_party("Customer", 500, "Debit")
    t.exec("UPDATE journalentries SET entry_date = %s WHERE journal_id = %s", [day(90), opening(opened)[0][0]])
    first = opening(opened)
    answer = save_party(opened, opening_balance=750)
    now = opening(opened)
    t.check(g, "a corrected opening balance keeps its entry and its date", answer["success"] is True and len(now) == 1
            and now[0][:3] == first[0][:3]
            and now[0][3] == [["1200", True, 750, 0], ["3000", False, 0, 750]], now)
    answer = save_party(opened, party_type="Both", balance_type="Credit")
    now = opening(opened)
    t.check(g, "so does a changed direction", answer["success"] is True and now[0][:3] == first[0][:3]
            and now[0][3] == [["3000", False, 750, 0], ["2000", True, 0, 750]], now)
    renamed = opened + " NEW"
    answer = save_party(opened, party_name=renamed, opening_balance=800)
    now = opening(renamed)
    t.check(g, "and a new name together with a new balance", answer["success"] is True
            and now[0][:3] == (first[0][0], day(90), f"Opening Balance for {renamed}") and now[0][3][0][2] == 800, now)
    answer = save_party(renamed, contact_info="0300")
    t.check(g, "an edit without a new balance leaves the entry alone", answer["success"] is True
            and opening(renamed) == now)
    answer = save_party(renamed, opening_balance=0)
    t.check(g, "an opening balance of nothing has no entry", answer["success"] is True and opening(renamed) == []
            and t.party_balance(renamed) == 0, opening(renamed))
    answer = save_party(renamed, opening_balance=90)
    t.check(g, "one entered later is dated the day it is entered", answer["success"] is True
            and [row[1] for row in opening(renamed)] == [date.today().isoformat()], opening(renamed))
    t.assert_tb(g, "correcting opening balances")

    # ── The built-in cash parties ────────────────────────────────────
    for kind, name in (("sale", "Cash Sale"), ("purchase", "Cash Purchase")):
        FIND = "SELECT get_cash_party_id(%s)"
        built_in = t.exec(FIND, [kind])
        rows = lambda: t.q("SELECT party_id, party_name, party_type, is_cash FROM parties "
                           "WHERE upper(party_name) = upper(%s) OR party_id = %s ORDER BY 1", [name, built_in])
        before = rows()
        answer = save_party(name, contact_info="021", address="Shop 4")
        t.check(g, f"the details of {name} can be edited, and it keeps its name", answer["success"] is True
                and rows() == before == [(built_in, name, before[0][2], True)]
                and t.q("SELECT contact_info, address FROM parties WHERE party_id = %s", [built_in]) == [("021", "Shop 4")],
                (answer, rows()))
        answer = save_party(name, party_name="OUR WALK-IN")
        t.check(g, f"{name} cannot be renamed", said(answer, "built-in") and rows() == before, answer)
        answer = save_party(name, party_type="Both")
        t.check(g, f"nor given another type ({name})", said(answer, "built-in") and rows() == before, answer)
        t.check(g, f"there is still one {name}", t.exec(FIND, [kind]) == built_in and rows() == before)
        # As an edit saved it before this rule: in capitals.
        t.exec("UPDATE parties SET party_name = upper(party_name) WHERE party_id = %s", [built_in])
        t.check(g, f"{name} is also found in capitals, so no second one is made",
                t.exec(FIND, [kind]) == built_in and len(rows()) == 1, rows())
        t.exec("UPDATE parties SET party_name = %s WHERE party_id = %s", [name, built_in])

    # ── A credit sale is made to a customer ──────────────────────────
    expense, only_vendor, stock = t.add_party("Expense"), t.add_party("Vendor"), new_stock()
    for party in (expense, only_vendor):
        refused(f"a credit sale to {'an expense' if party == expense else 'a vendor'} party",
                "SELECT create_sale(%s, %s, %s::jsonb, %s)", [t.party_id(party), day(10), json.dumps(
                    [{"item_name": item, "qty": 1, "unit_price": 150, "serials": stock}]), t.user_id], party)
        before, answer = books(), save_sale(None, party, item, stock, 150, day(10))
        t.check(g, "the Sale screen says who can be billed", said(answer, party, "Customer or Both")
                and books() == before, answer)
    number = t.sale(buyer, stock, item_name=item, date=day(10))
    before, answer = books(), save_sale(number, expense, item, stock, 150, day(10))
    t.check(g, "a saved sale cannot be moved to an expense party", said(answer, expense) and books() == before, answer)
    t.exec("UPDATE salesinvoices SET customer_id = %s WHERE sales_invoice_id = %s", [t.party_id(expense), number])
    answer = save_sale(number, expense, item, stock, 155, day(10))
    t.check(g, "a sale already made to one can still be corrected", answer.get("success") is True, answer)
    answer = save_sale(number, buyer, item, stock, 155, day(10))
    t.check(g, "and moved to a customer", answer.get("success") is True
            and t.one("SELECT customer_id FROM salesinvoices WHERE sales_invoice_id = %s", [number])
            == t.party_id(buyer), answer)
    t.check(g, "a cash sale needs no customer", t.exec("SELECT create_sale(get_cash_party_id('sale'), %s, %s::jsonb, %s)", [
        day(9), json.dumps([{"item_name": item, "qty": 1, "unit_price": 150, "serials": new_stock()}]), t.user_id])
        is not None)

    # ── A draft whose sale was deleted ───────────────────────────────
    x, y, z = t.serials("RH", 3)
    t.purchase(vendor, [x, y, z], item_name=item, date=day(30))

    def make_draft(serials):
        return t.exec("SELECT create_draft(%s, %s, %s::jsonb, %s)", [t.party_id(buyer), day(9), json.dumps(
            [{"item_name": item, "qty": len(serials), "serials": serials}]), t.user_id])

    def convert(number, serials):
        return t.exec("SELECT convert_draft_tranche(%s, %s::jsonb, %s, %s)", [number, json.dumps(
            [{"item_name": item, "qty": len(serials), "unit_price": 150, "serials": serials}]), day(8), t.user_id])

    def label(number):
        """The draft as its own screen, and as the list of drafts, show it."""
        listed = t.call_json("SELECT get_draft_summary()")
        listed = [row for row in listed if row["draft_invoice_id"] == number]
        opened = t.call_json("SELECT get_current_draft(%s)", [number])
        return (opened["status"], opened["status_label"], listed[0]["status_label"] if listed else None)

    one = make_draft([x])
    number = convert(one, [x])
    t.check(g, "a converted draft reads as before", label(one) == ("Converted",) * 3, label(one))
    t.exec("SELECT delete_sale(%s)", [number])
    t.check(g, "a draft whose sale was deleted says so, and stays closed",
            label(one) == ("Converted", "Sale deleted", "Sale deleted"), label(one))
    t.check(g, "its piece is free in stock", t.in_stock(x) is True and t.one(
        "SELECT count(*) FROM draftunits d JOIN purchaseunits u USING (unit_id) WHERE u.serial_number = %s "
        "AND d.status = 'Reserved'", [x]) == 0)
    t.check(g, "and can go on another draft", (lambda n: t.exec("SELECT delete_draft(%s)", [n]) or True)(make_draft([x])))
    two = make_draft([x, y, z])
    first_sale = convert(two, [x])
    t.check(g, "a partly converted draft reads as before", label(two)[:2] == ("Open", "Partially Converted"), label(two))
    second_sale = convert(two, [y, z])
    t.exec("SELECT delete_sale(%s)", [first_sale])
    t.check(g, "with one of two sales deleted, the draft says that",
            label(two) == ("Converted", "Sale partly deleted", "Sale partly deleted"), label(two))
    t.exec("SELECT delete_sale(%s)", [second_sale])
    t.check(g, "and with both", label(two)[1:] == ("Sale deleted",) * 2, label(two))
    page = clerk.get(f"{DRAFT_PAGE}get/", {"nav": "current", "draft_invoice_id": two})
    t.check(g, "the draft screen gets the same words", page.status_code == 200
            and "Sale deleted" in page.content.decode(), page.content[:200])
    t.assert_tb(g, "the drafts")
    t.no_empty_journals(g, "stock and party rules")

    company.disabled_features, company.is_suspended = disabled_features, suspended
    company.save(update_fields=["disabled_features", "is_suspended"])
    for user in users:
        user.is_active = False
        user.save(update_fields=["is_active"])


if __name__ == "__main__":
    import os
    import django
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
