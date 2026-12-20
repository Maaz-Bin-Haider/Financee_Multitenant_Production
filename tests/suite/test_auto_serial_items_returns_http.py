#!/usr/bin/env python3
"""Items kept by quantity through the Django runtime: customer returns and returns to a vendor.

A company of its own, provisioned for this module and dropped at the end, keeps its phones by serial
number and its accessories by quantity. One return carries both: a phone comes back by the serial
typed for it, accessories as a line of sale invoice (or purchase bill), item and quantity. Which
pieces such a line means is the database's choice, and the return is saved by the serial functions
the screens have always called. A change, a delete, a return whose pieces were sold again, the refund
of a cash sale paid by bank, the payments a return releases, every refusal in items and quantities,
and no generated serial number in any answer.
"""

import json
import re
from uuid import uuid4

from _auto_serial_items import GENERATED, PURCHASE, SALE, Screens, counted, main, phones, sold

GROUP = "items kept by quantity: returns"
SALE_RETURN = "/saleReturn/create-sale-return/"
REOPEN_SALE_RETURN = "/saleReturn/get-sale-return/"
SALE_RETURN_LOOKUP = "/saleReturn/lookup/"
PURCHASE_RETURN = "/purchaseReturn/create-purchase-return/"
REOPEN_PURCHASE_RETURN = "/purchaseReturn/get-purchase-return/"
PURCHASE_RETURN_LOOKUP = "/purchaseReturn/lookup/"
RELEASES = "/invoice-allocations/return-preview/"
MARK = re.compile(rb"auto[-_ ]?serial[-_ ]?item", re.IGNORECASE)


def run(t, other_schema):
    from django.contrib.auth import get_user_model
    from tenancy.models import Company

    g = GROUP
    s = Screens(t, g)
    owner = s.member(superuser=True)
    vendor = t.add_party("Vendor", name="ASI RETURN VENDOR")
    other_vendor = t.add_party("Vendor", name="ASI RETURN VENDOR TWO")
    customer = t.add_party("Customer", name="ASI RETURN CUSTOMER")
    other_customer = t.add_party("Customer", name="ASI RETURN CUSTOMER TWO")
    bank = t.add_party("Both", name="ASI RETURN BANK")
    bank_id = t.party_id(bank)
    t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [bank_id])
    t.exec("INSERT INTO walk_in_payment_settings (enabled) VALUES (true) "
           "ON CONFLICT (singleton) DO UPDATE SET enabled = true")
    phone = t.add_item(sale_price=40000, name="ASI R PHONE")
    cable = t.add_item(sale_price=450, name="ASI R CABLE")
    case = t.add_item(sale_price=600, name="ASI R CASE")
    s.choose(cable)
    s.choose(case)
    today = t.one("SELECT current_date::text")

    def buy(lines, date, party=vendor):
        answer = s.post_json(owner, PURCHASE, s.bill_body(party, lines, date=date))
        assert answer.get("success"), answer
        return s.last_bill()

    def sell(lines, date, party=customer, **more):
        answer = s.post_json(owner, SALE, s.sale_body(party, lines, date=date, **more))
        assert answer.get("success"), answer
        return answer.get("sale_id") or s.last_sale()

    def back(serials=(), lines=(), return_id="", date="2025-12-13", party=customer, session=owner, **more):
        body = {"return_id": return_id, "party_name": party, "return_date": date, "serials": list(serials),
                "action": "submit", "description": ""}
        if lines:
            body["lines"] = list(lines)
        body.update(more)
        return s.post_json(session, SALE_RETURN, body)

    def to_vendor(serials=(), lines=(), return_id="", date="2025-12-14", party=vendor, **more):
        body = {"return_id": return_id, "party_name": party, "return_date": date, "serials": list(serials),
                "action": "submit", "description": ""}
        if lines:
            body["lines"] = list(lines)
        body.update(more)
        return s.post_json(owner, PURCHASE_RETURN, body)

    def of(invoice, item, qty):
        return {"invoice_id": invoice, "item_name": item, "qty": qty}

    def of_bill(bill, item, qty):
        return {"bill_id": bill, "item_name": item, "qty": qty}

    def last_return():
        return t.one("SELECT max(sales_return_id) FROM salesreturns")

    def last_vendor_return():
        return t.one("SELECT max(purchase_return_id) FROM purchasereturns")

    def returned(return_id, item=None):
        return [row[0] for row in t.q(
            "SELECT r.serial_number::text FROM salesreturnitems r JOIN items i ON i.item_id = r.item_id "
            "WHERE r.sales_return_id = %s AND (%s::text IS NULL OR i.item_name = %s) ORDER BY r.return_item_id",
            [return_id, item, item])]

    def sent_back(return_id, item=None):
        return [row[0] for row in t.q(
            "SELECT r.serial_number::text FROM purchasereturnitems r JOIN items i ON i.item_id = r.item_id "
            "WHERE r.purchase_return_id = %s AND (%s::text IS NULL OR i.item_name = %s) ORDER BY r.return_item_id",
            [return_id, item, item])]

    def total(return_id):
        return float(t.one("SELECT total_amount FROM salesreturns WHERE sales_return_id = %s", [return_id]))

    def reopen(return_id):
        return s.get_json(owner, REOPEN_SALE_RETURN, {"action": "current", "current_id": return_id})

    def reopen_vendor(return_id):
        return s.get_json(owner, REOPEN_PURCHASE_RETURN, {"action": "current", "current_id": return_id})

    def returnable(party, path=SALE_RETURN, return_id=""):
        return s.post_json(owner, path, {"action": "returnable", "party_name": party, "return_id": return_id})

    def clean(answer):
        return not GENERATED.search(json.dumps(answer).encode())

    # Stock: 10 cables at 300 on the 1st, 10 at 320 on the 5th with 6 cases at 150; four phones at 30,000.
    first = buy([counted(cable, 10, 300), phones(phone, 30000, ["RP-1", "RP-2"])], "2025-12-01")
    second = buy([counted(cable, 10, 320), counted(case, 6, 150), phones(phone, 30000, ["RP-3", "RP-4"])],
                 "2025-12-05")
    elsewhere = buy([counted(case, 2, 140)], "2025-12-05", party=other_vendor)
    # Sold: invoice one, a phone and 12 cables at 450; invoice two, 4 cables at 460 and 2 cases at 600.
    one = sell([sold(phone, 40000, ["RP-1"]), counted(cable, 12, 450)], "2025-12-10")
    two = sell([counted(cable, 4, 460), counted(case, 2, 600)], "2025-12-11")
    foreign = sell([counted(case, 1, 600)], "2025-12-11", party=other_customer)
    taken = s.sale_pieces(one, cable)

    # ── The screens ─────────────────────────────────────────────────────
    for name, path, screen in (("customer return", SALE_RETURN, "sale_return"),
                               ("vendor return", PURCHASE_RETURN, "purchase_return")):
        page = s.get(owner, path)
        found = re.search(rb'<script id="auto-serial-items-return-data" type="application/json">(.*?)</script>',
                          page.content, re.S)
        data = json.loads(found.group(1)) if found else {}
        t.check(g, f"the {name} screen keeps its serial rows and loads the lines by quantity under them",
                page.status_code == 200 and data.get("screen") == screen
                and re.search(rb"js/auto_serial_items_returns(\.[0-9a-f]+)?\.js", page.content)
                and b'id="serials"' in page.content and data.get("labels", {}).get("add_line")
                and b"auto-serials-data" not in page.content, str(data)[:200])

    # ── What can come back ──────────────────────────────────────────────
    can = returnable(customer)
    t.check(g, "the screen is told what the customer can return of items kept by quantity, newest invoice first",
            can.get("success") and [(line["invoice_id"], line["item_name"], line["returnable"], line["unit_price"])
                                    for line in can["lines"]]
            == [(two, cable, 4, 460.0), (two, case, 2, 600.0), (one, cable, 12, 450.0)], can)
    t.check(g, "a phone is not offered there: it comes back by its serial",
            all(line["item_name"] != phone for line in can["lines"]) and clean(can))

    # ── A customer return with both kinds ───────────────────────────────
    stock = (s.in_stock(cable), s.in_stock(phone))
    answer = back(["RP-1"], [of(one, cable, 3)])
    first_return = last_return()
    pieces = returned(first_return, cable)
    t.check(g, "one return brings back a phone by its serial and 3 cables by quantity: 41,350",
            answer.get("success") and total(first_return) == 40000 + 3 * 450
            and returned(first_return, phone) == ["RP-1"] and len(pieces) == 3
            and all(GENERATED.fullmatch(piece.encode()) for piece in pieces), f"{answer} {pieces}")
    t.check(g, "the cables are the ones the invoice took last, and all are in stock again",
            pieces == taken[:-4:-1] and (s.in_stock(cable), s.in_stock(phone)) == (stock[0] + 3, stock[1] + 1), pieces)
    t.check(g, "its journal balances and is dated as typed",
            t.one("SELECT sum(jl.debit) = sum(jl.credit) FROM journallines jl JOIN salesreturns r "
                  "ON r.journal_id = jl.journal_id WHERE r.sales_return_id = %s", [first_return])
            and str(t.one("SELECT return_date FROM salesreturns WHERE sales_return_id = %s", [first_return]))
            == "2025-12-13")
    shown = reopen(first_return)
    t.check(g, "the return reopens the phone with its serial and the cables as invoice, item and quantity",
            [piece["serial_number"] for piece in shown.get("items") or []] == ["RP-1"]
            and shown.get("lines") == [{"invoice_id": one, "item_name": cable, "qty": 3, "unit_price": 450.0,
                                        "amount": 1350.0}] and clean(shown), str(shown)[:400])
    can = returnable(customer, return_id=first_return)
    t.check(g, "for that return the screen counts its own cables as returnable: 12 of invoice one",
            (one, cable, 12) in [(line["invoice_id"], line["item_name"], line["returnable"]) for line in can["lines"]],
            can)
    can = returnable(customer)
    t.check(g, "and for a new return 9 are left",
            (one, cable, 9) in [(line["invoice_id"], line["item_name"], line["returnable"]) for line in can["lines"]],
            can)

    # ── What a return line may be ───────────────────────────────────────
    for name, serials, lines, contains in (
        ("more than the invoice has left", [], [of(one, cable, 10)],
         f'Invoice #{one} has only 9 of "{cable}" left to return.'),
        ("more than is left over two lines", [], [of(one, cable, 5), of(one, cable, 5)],
         f'Invoice #{one} has only 9 of "{cable}" left to return.'),
        ("an invoice of another customer", [], [of(foreign, case, 1)], f"Invoice #{foreign} is not a sale to this customer."),
        ("a phone on a line by quantity", [], [of(one, phone, 1)],
         f'"{phone}" is kept by serial number: enter the serial numbers that come back.'),
        ("a quantity of zero", [], [of(one, cable, 0)], "whole quantity from 1 to 10,000"),
        ("a quantity with a fraction", [], [of(one, cable, 1.5)], "whole quantity from 1 to 10,000"),
        ("a line without its invoice", [], [{"item_name": cable, "qty": 1}], "Choose the sale invoice of each line."),
        ("an item that does not exist", [], [of(one, "ASI R NOTHING", 1)], "Not exists"),
        ("a typed serial with the generated look", [taken[0]], [], "AS- and ten digits"),
        ("lines that are not a list", [], {"invoice_id": one}, "between 1 and 500 lines"),
    ):
        count = t.one("SELECT count(*) FROM salesreturns")
        body = {"return_id": "", "party_name": customer, "return_date": "2025-12-13", "serials": serials,
                "lines": lines, "action": "submit", "description": ""}
        refused = s.post_json(owner, SALE_RETURN, body)
        t.check(g, f"a customer return is refused for {name}",
                refused.get("success") is False and contains.lower() in str(refused.get("message")).lower()
                and t.one("SELECT count(*) FROM salesreturns") == count and clean(refused), refused)
    early = back([], [of(two, cable, 1)], date="2025-12-10")
    t.check(g, "a return dated before its sale is refused, and nothing is saved",
            early.get("success") is False and "cannot be dated before the sale" in str(early.get("message"))
            and t.one("SELECT count(*) FROM salesreturns") == 1, early)

    # ── A change ────────────────────────────────────────────────────────
    changed = back(["RP-1"], [of(one, cable, 5)], return_id=first_return)
    now = returned(first_return, cable)
    t.check(g, "raising the cables to 5 keeps the three it has and brings back the next two taken last",
            changed.get("success") and sorted(now[:3]) == sorted(pieces) and now == taken[:-6:-1]
            and total(first_return) == 40000 + 5 * 450, f"{changed} {now}")
    changed = back([], [of(one, cable, 2), of(two, case, 1)], return_id=first_return)
    now = returned(first_return, cable)
    t.check(g, "lowering them to 2, dropping the phone and adding a case: the phone is sold again, 2 cables stay",
            changed.get("success") and len(now) == 2 and set(now) <= set(pieces)
            and returned(first_return, phone) == [] and len(returned(first_return, case)) == 1
            and s.sale_pieces(one, phone) == ["RP-1"] and total(first_return) == 2 * 450 + 600, f"{changed} {now}")
    shown = reopen(first_return)
    t.check(g, "it reopens as two lines by quantity and no serial",
            not shown.get("items")
            and [(line["invoice_id"], line["item_name"], line["qty"]) for line in shown.get("lines") or []]
            == [(one, cable, 2), (two, case, 1)] and clean(shown), str(shown)[:400])
    note = back([], [of(one, cable, 2), of(two, case, 1)], return_id=first_return, description="Wrong colour")
    t.check(g, "saving the same lines again changes nothing but the note",
            note.get("success") and returned(first_return, cable) == now
            and t.one("SELECT description FROM salesreturns WHERE sales_return_id = %s", [first_return]) == "Wrong colour",
            note)
    stranger = back([], [of(one, cable, 1)], return_id=first_return, party=other_customer)
    t.check(g, "the customer of a saved return cannot be changed",
            stranger.get("success") is False and "cannot be changed" in str(stranger.get("message")), stranger)

    # ── A return whose pieces were sold again ───────────────────────────
    # A cable that came back is sold after the others of its bill line: a sale of all but one takes one.
    resale = sell([counted(cable, s.in_stock(cable) - 1, 470)], "2025-12-14")
    resold = s.sale_pieces(resale, cable)
    blocked = f"1 of this return's pieces has been sold again, so the return cannot be changed or deleted. " \
              f"Undo sale invoice #{resale} first."
    t.check(g, "a later sale takes one of the cables that came back", len(set(resold) & set(now)) == 1, resold)
    for name, answer in (
        ("more cables", back([], [of(one, cable, 4), of(two, case, 1)], return_id=first_return)),
        ("its line by quantity taken off", back([], [of(two, case, 1)], return_id=first_return)),
        ("another date", back([], [of(one, cable, 2), of(two, case, 1)], return_id=first_return, date="2025-12-14")),
    ):
        t.check(g, f"that return is not saved with {name}, and the refusal counts the pieces",
                answer.get("success") is False and answer.get("message") == blocked and clean(answer)
                and returned(first_return, cable) == now, answer)
    gone = s.post_json(owner, SALE_RETURN, {"action": "delete", "return_id": first_return, "party_name": customer})
    t.check(g, "nor is it deleted",
            gone.get("success") is False and gone.get("message") == blocked and clean(gone)
            and t.one("SELECT count(*) FROM salesreturns WHERE sales_return_id = %s", [first_return]) == 1, gone)
    note = back([], [of(one, cable, 2), of(two, case, 1)], return_id=first_return, description="Checked")
    t.check(g, "but its note can still be changed",
            note.get("success") and returned(first_return, cable) == now
            and t.one("SELECT description FROM salesreturns WHERE sales_return_id = %s", [first_return]) == "Checked",
            note)

    # ── Lookups on the return screens ───────────────────────────────────
    found = s.get_json(owner, f"{SALE_RETURN_LOOKUP}{taken[0]}/")
    t.check(g, "a generated serial typed on the customer return screen is never looked up",
            found.get("success") is False and "kept for the system" in found.get("message", "")
            and "item_name" not in found, found)
    found = s.get_json(owner, f"{SALE_RETURN_LOOKUP}RP-1/")
    t.check(g, "a sold phone's serial is found as always",
            found.get("success") and found.get("item_name") == phone, found)
    found = s.get_json(owner, f"{PURCHASE_RETURN_LOOKUP}{taken[0]}/")
    t.check(g, "nor on the vendor return screen",
            found.get("success") is False and "kept for the system" in found.get("message", ""), found)
    found = s.get_json(owner, f"{PURCHASE_RETURN_LOOKUP}RP-4/")
    t.check(g, "where a phone in stock is found as always",
            found.get("success") and found.get("item_name") == phone, found)

    # ── The payments a return releases ──────────────────────────────────
    # Invoice two came to 3,040 and one of its cases (600) is back, so 2,440 of it stands.
    receipt = t.receipt(customer, 2440)["receipt_id"]
    allocated = s.kept(owner.post(f"/invoice-allocations/receipt/{receipt}/", {
        "request_key": str(uuid4()), "document_id": [str(two)], "reason": "",
        f"initial_{two}": "0", f"amount_{two}": "2440"}))
    linked = t.q("SELECT document_id, amount::float FROM invoice_allocations WHERE voucher_kind = 'receipt' "
                 "AND voucher_id = %s", [receipt])
    t.check(g, "a receipt is allocated to what stands of invoice two", linked == [(two, 2440.0)],
            f"{allocated.status_code} {linked}")
    release = s.post_json(owner, f"{RELEASES}sale/", {"serials": [], "return_id": "", "party_name": customer,
                                                     "lines": [of(two, cable, 2)]})
    t.check(g, "before a return of 2 of its cables is saved, the screen is told the 920 of that receipt it releases",
            release.get("releases") == [{"document": two, "voucher_kind": "receipt", "voucher": receipt,
                                         "amount": "920.00"}] and clean(release), release)
    release = s.post_json(owner, f"{RELEASES}sale/", {"serials": [], "return_id": "", "party_name": customer,
                                                     "lines": [of(two, cable, 9)]})
    t.check(g, "and asking about more than can come back is refused in quantities",
            f'Invoice #{two} has only 4 of "{cable}" left to return.' in str(release.get("error")), release)
    answer = back([], [of(two, cable, 2)], date="2025-12-14")
    t.check(g, "saving that return releases it",
            answer.get("success") and t.one("SELECT COALESCE(sum(amount), 0)::float FROM invoice_allocations "
                                            "WHERE voucher_kind = 'receipt' AND voucher_id = %s", [receipt]) == 1520.0,
            answer)

    # ── A cash sale paid by bank, and its refund ────────────────────────
    cash_party = t.one("SELECT party_name FROM parties WHERE COALESCE(is_cash, false) ORDER BY party_id LIMIT 1")
    paid = {"request_key": str(uuid4()), "cash": "11200.00", "bank": "30000.00", "bank_key": f"{t.schema}:{bank_id}",
            "reference": "ASI-DEPOSIT", "confirmed": True}
    split_sale = sell([sold(phone, 40000, ["RP-2"]), counted(case, 2, 600)], today, kind="cash", walk_in_payment=paid)
    preview = s.post_json(owner, SALE_RETURN, {"action": "refund_preview", "serials": [], "return_date": today,
                                              "party_name": cash_party, "lines": [of(split_sale, case, 1)]})
    refund = preview.get("refund") or {}
    t.check(g, "the refund of one case of a sale paid by cash and bank is worked out before it is saved: 600",
            preview.get("success") and refund.get("sale_id") == split_sale and float(refund.get("total", 0)) == 600
            and float(refund.get("cash", 0)) + float(refund.get("bank", 0)) == 600 and clean(preview), preview)
    answer = back([], [of(split_sale, case, 1)], date=today, party=cash_party,
                  walk_in_refund={"sale_id": split_sale, "cash": refund.get("cash"), "bank": refund.get("bank"),
                                  "bank_sent": True, "reference": "ASI-REFUND"})
    refund_return = answer.get("return_id")
    t.check(g, "the return is saved with that refund, part in cash and part by bank",
            answer.get("success") and refund_return and len(returned(refund_return, case)) == 1
            and t.one("SELECT sum(amount)::float FROM walk_in_sale_refunds WHERE sales_return_id = %s",
                      [refund_return]) == 600.0
            and t.one("SELECT sum(jl.debit) = sum(jl.credit) FROM journallines jl JOIN salesreturns r "
                      "ON r.journal_id = jl.journal_id WHERE r.sales_return_id = %s", [refund_return]), answer)
    shown = reopen(refund_return)
    t.check(g, "it reopens with its refund and its case as a line by quantity",
            shown.get("walk_in_refunds") and not shown.get("items")
            and [(line["invoice_id"], line["item_name"], line["qty"]) for line in shown.get("lines") or []]
            == [(split_sale, case, 1)] and clean(shown), str(shown)[:400])
    plain = back([], [of(split_sale, case, 1)], date=today, party=cash_party)
    t.check(g, "a return from that sale without its refund is refused",
            plain.get("success") is False and "refund" in str(plain.get("message")).lower() and clean(plain), plain)
    reader = s.member("view_sale_return")
    looked = s.kept(reader.post(SALE_RETURN, json.dumps({"action": "refund_preview", "serials": [], "return_date": today,
                                                         "party_name": cash_party,
                                                         "lines": [of(split_sale, case, 1)]}),
                                content_type="application/json"))
    t.check(g, "a member who may only look at returns is not told a refund", looked.status_code == 403,
            looked.status_code)
    refused = back([], [of(two, cable, 1)], session=reader)
    t.check(g, "and cannot save a return",
            not refused.get("success") and "permission" in str(refused.get("message")).lower(), refused)

    # ── A return to the vendor with both kinds ──────────────────────────
    can = returnable(vendor, PURCHASE_RETURN)
    stock_now = {(line["bill_id"], line["item_name"]): line["returnable"] for line in can.get("lines") or []}
    t.check(g, "the vendor return screen is told what is in stock of each bill's items kept by quantity",
            can.get("success") and stock_now.get((second, case)) == t.one(
                "SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                "WHERE pi.purchase_invoice_id = %s AND pi.item_id = %s AND u.in_stock", [second, t.item_id(case)])
            and all(item != phone for _, item in stock_now) and clean(can), can)
    cases_left = stock_now.get((second, case), 0)
    stock = (s.in_stock(case), s.in_stock(phone))
    answer = to_vendor(["RP-4"], [of_bill(second, case, 2)])
    vendor_return = last_vendor_return()
    gone_back = sent_back(vendor_return, case)
    t.check(g, "one return sends back a phone by its serial and 2 cases by quantity at the bill's price: 30,300",
            answer.get("success") and sent_back(vendor_return, phone) == ["RP-4"] and len(gone_back) == 2
            and set(gone_back) <= set(s.bill_pieces(second, case))
            and float(t.one("SELECT total_amount FROM purchasereturns WHERE purchase_return_id = %s", [vendor_return]))
            == 30000 + 2 * 150 and (s.in_stock(case), s.in_stock(phone)) == (stock[0] - 2, stock[1] - 1),
            f"{answer} {gone_back}")
    shown = reopen_vendor(vendor_return)
    t.check(g, "it reopens the phone with its serial and the cases as bill, item and quantity",
            [piece["serial_number"] for piece in shown.get("items") or []] == ["RP-4"]
            and shown.get("lines") == [{"bill_id": second, "item_name": case, "qty": 2, "unit_price": 150.0,
                                        "amount": 300.0}] and clean(shown), str(shown)[:400])
    for name, lines, contains in (
        ("more than the bill has in stock", [of_bill(second, case, cases_left)],
         f'Bill #{second} has only {cases_left - 2} of "{case}" in stock to return.'),
        ("a bill of another vendor", [of_bill(elsewhere, case, 1)], f"Bill #{elsewhere} is not a purchase from this vendor."),
        ("a phone on a line by quantity", [of_bill(second, phone, 1)],
         f'"{phone}" is kept by serial number: enter the serial numbers that go back.'),
        ("a line without its bill", [{"item_name": case, "qty": 1}], "Choose the purchase bill of each line."),
        ("a quantity of zero", [of_bill(second, case, 0)], "whole quantity from 1 to 10,000"),
    ):
        count = t.one("SELECT count(*) FROM purchasereturns")
        refused = to_vendor([], lines)
        t.check(g, f"a return to the vendor is refused for {name}",
                refused.get("success") is False and contains.lower() in str(refused.get("message")).lower()
                and t.one("SELECT count(*) FROM purchasereturns") == count and clean(refused), refused)
    early = to_vendor([], [of_bill(second, case, 1)], date="2025-12-04")
    t.check(g, "a return to the vendor dated before its purchase is refused",
            early.get("success") is False and "cannot be dated before the purchase" in str(early.get("message")),
            early)
    changed = to_vendor(["RP-4"], [of_bill(second, case, 3)], return_id=vendor_return)
    now = sent_back(vendor_return, case)
    t.check(g, "raising the cases to 3 keeps the two it has and sends one more",
            changed.get("success") and len(now) == 3 and set(gone_back) <= set(now)
            and s.in_stock(case) == stock[0] - 3, f"{changed} {now}")
    changed = to_vendor([], [of_bill(second, case, 1)], return_id=vendor_return)
    t.check(g, "lowering them to 1 and dropping the phone puts the rest back in stock",
            changed.get("success") and len(sent_back(vendor_return, case)) == 1 and sent_back(vendor_return, phone) == []
            and (s.in_stock(case), s.in_stock(phone)) == (stock[0] - 1, stock[1]), changed)
    release = s.post_json(owner, f"{RELEASES}purchase/", {"serials": [], "return_id": "", "party_name": vendor,
                                                         "lines": [of_bill(second, case, 1)]})
    t.check(g, "the payments a return to the vendor would release can be asked for with lines by quantity",
            release.get("releases") == [] and clean(release), release)
    gone = s.post_json(owner, PURCHASE_RETURN, {"action": "delete", "return_id": vendor_return, "party_name": vendor})
    t.check(g, "deleting the return puts its case back in stock",
            gone.get("success") and s.in_stock(case) == stock[0]
            and t.one("SELECT count(*) FROM purchasereturns WHERE purchase_return_id = %s", [vendor_return]) == 0, gone)

    # ── A customer return that is deleted ───────────────────────────────
    answer = back(["RP-1"], [of(one, cable, 1)], date="2025-12-15")
    last = last_return()
    stock = (s.in_stock(cable), s.in_stock(phone))
    gone = s.post_json(owner, SALE_RETURN, {"action": "delete", "return_id": last, "party_name": customer})
    t.check(g, "a return nothing stands on is deleted, and its pieces are sold again",
            answer.get("success") and gone.get("success")
            and (s.in_stock(cable), s.in_stock(phone)) == (stock[0] - 1, stock[1] - 1)
            and t.one("SELECT count(*) FROM salesreturns WHERE sales_return_id = %s", [last]) == 0, gone)

    # ── The books ───────────────────────────────────────────────────────
    t.check(g, "every journal balances",
            t.one("SELECT count(*) FROM (SELECT journal_id FROM journallines GROUP BY journal_id "
                  "HAVING sum(debit) <> sum(credit)) j") == 0)
    t.check(g, "Stock Worth equals the stock account",
            t.one("SELECT COALESCE(sum(purchase_price), 0) FROM stock_worth_report")
            == t.one("SELECT COALESCE(sum(jl.debit - jl.credit), 0) FROM journallines jl "
                     "JOIN chartofaccounts c USING (account_id) WHERE c.account_name = 'Inventory'"))
    t.check(g, "every piece is in one place: in stock, sold or back with the vendor",
            t.one("SELECT count(*) FROM purchaseunits u WHERE u.in_stock AND EXISTS (SELECT 1 FROM soldunits su "
                  "WHERE su.unit_id = u.unit_id AND su.status = 'Sold')") == 0)
    s.nothing_generated()

    # ── A company without the option ────────────────────────────────────
    other = Company.objects.get(schema_name=other_schema)
    plain = s.member(superuser=True, on=other)
    for name, path in (("customer return", SALE_RETURN), ("vendor return", PURCHASE_RETURN)):
        page = plain.get(path)
        t.check(g, f"the {name} page of a company without the option carries nothing of it",
                page.status_code == 200 and not MARK.search(page.content), page.status_code)
    ignored = plain.post(SALE_RETURN, json.dumps({"action": "returnable", "party_name": "X"}),
                         content_type="application/json")
    t.check(g, "and its return view does not answer the option's request",
            b'"lines"' not in ignored.content, ignored.content[:200])
    get_user_model().objects.filter(pk=plain.user.pk).delete()


if __name__ == "__main__":
    main(run, GROUP, "Chosen Items Returns", options=("allocation",))
