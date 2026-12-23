#!/usr/bin/env python3
"""Items kept by quantity through the Django runtime: the sale screen.

A company of its own, provisioned for this module and dropped at the end, keeps its phones by serial
number and its accessories by quantity. One invoice carries both kinds of line: a phone is sold by the
serial typed for it, an accessory by a quantity, which takes the oldest pieces in stock. The sale is
saved by the serial functions the screen has always called, so its cost of goods sold is first in,
first out. Credit sales, cash sales, cash sales paid by bank and by split payment, a change, a delete,
every refusal in items and quantities, and no generated serial number in any answer.
"""

import json
import re
import threading
from uuid import uuid4

from _auto_serial_items import (GENERATED, PURCHASE, REOPEN_SALE, SALE, Screens, counted, main, phones, sold)
from _invoice_notes import check_notes

GROUP = "items kept by quantity: sales"
LOOKUP = "/sale/lookup/"
BULK = "/sale/bulk-lookup/"
SUMMARY = "/sale/get-sale-summary/"
MARK = re.compile(rb"auto[-_ ]?serial[-_ ]?item", re.IGNORECASE)
COGS = ("SELECT COALESCE(sum(jl.debit - jl.credit), 0)::float FROM journallines jl JOIN chartofaccounts c "
        "USING (account_id) WHERE c.account_name ILIKE '%%cost of goods%%'")


def run(t, other_schema):
    from django.contrib.auth import get_user_model
    from django.db import connections
    from tenancy.models import Company

    g = GROUP
    s = Screens(t, g)
    owner = s.member(superuser=True)
    vendor = t.add_party("Vendor", name="ASI SALE VENDOR")
    customer = t.add_party("Customer", name="ASI SALE CUSTOMER")
    bank = t.add_party("Both", name="ASI SALE BANK")
    bank_id = t.party_id(bank)
    t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [bank_id])
    t.exec("INSERT INTO walk_in_payment_settings (enabled) VALUES (true) "
           "ON CONFLICT (singleton) DO UPDATE SET enabled = true")
    phone = t.add_item(sale_price=40000, name="ASI S PHONE")
    cable = t.add_item(sale_price=450, name="ASI S CABLE")
    case = t.add_item(sale_price=600, name="ASI S CASE")
    s.choose(cable)
    s.choose(case)

    def buy(lines, date):
        answer = s.post_json(owner, PURCHASE, s.bill_body(vendor, lines, date=date))
        assert answer.get("success"), answer
        return s.last_bill()

    def sell(lines, session=owner, **more):
        return s.post_json(session, SALE, s.sale_body(customer, lines, **more))

    def reopen(sale):
        return s.get_json(owner, REOPEN_SALE, {"action": "current", "current_id": sale})

    def line_of(shown, item):
        return next((line for line in shown.get("items") or [] if line.get("item_name") == item), None)

    def cogs():
        return t.one(COGS)

    def total(sale):
        return float(t.one("SELECT total_amount FROM salesinvoices WHERE sales_invoice_id = %s", [sale]))

    def paid(cash, bank_amount, **more):
        return dict({"request_key": str(uuid4()), "cash": cash, "bank": bank_amount,
                     "bank_key": f"{t.schema}:{bank_id}", "reference": "ASI-DEPOSIT", "confirmed": True}, **more)

    # Stock: 10 cables at 300 on the 1st, 10 at 320 on the 5th; 8 cases at 150; four phones at 30,000.
    first = buy([counted(cable, 10, 300), phones(phone, 30000, ["SP-1", "SP-2"])], "2025-12-01")
    second = buy([counted(cable, 10, 320), counted(case, 8, 150), phones(phone, 30000, ["SP-3", "SP-4"])], "2025-12-05")

    # ── The screen ──────────────────────────────────────────────────────
    page = s.get(owner, SALE)
    found = re.search(rb'<script id="auto-serial-items-data" type="application/json">(.*?)</script>', page.content, re.S)
    data = json.loads(found.group(1)) if found else {}
    t.check(g, "the sale screen is told the items kept by quantity and their stock, and loads the option's script",
            page.status_code == 200 and data.get("screen") == "sale"
            and data.get("items") == [{"item_name": cable, "in_stock": 20}, {"item_name": case, "in_stock": 8}]
            and re.search(rb"js/auto_serial_items(\.[0-9a-f]+)?\.js", page.content)
            and data.get("labels", {}).get("add_line"), str(data)[:300])

    # ── A credit sale with both kinds of line ───────────────────────────
    before = cogs()
    answer = sell([sold(phone, 40000, ["SP-1"]), counted(cable, 12, 450)])
    sale = s.last_sale()
    taken = s.sale_pieces(sale, cable)
    t.check(g, "one invoice sells a phone by its serial and 12 cables by quantity: 45,400",
            answer.get("success") and total(sale) == 45400 and s.sale_pieces(sale, phone) == ["SP-1"]
            and len(taken) == 12 and all(GENERATED.fullmatch(piece.encode()) for piece in taken), f"{answer} {taken}")
    t.check(g, "the cables are the oldest in stock: the ten at 300 and two of those at 320",
            taken[:10] == s.bill_pieces(first, cable) and taken[10:] == s.bill_pieces(second, cable)[:2], taken)
    t.check(g, "its cost of goods sold is first in, first out: 30,000 + 10 x 300 + 2 x 320",
            cogs() - before == 30000 + 3000 + 640, cogs() - before)
    shown = reopen(sale)
    t.check(g, "the invoice reopens the cables as item, quantity and price, and the phone with its serial",
            line_of(shown, cable) == {"item_name": cable, "qty": 12, "unit_price": line_of(shown, cable)["unit_price"],
                                      "serials": [], "by_quantity": True, "in_stock": 8}
            and float(line_of(shown, cable)["unit_price"]) == 450
            and line_of(shown, phone)["serials"] == ["SP-1"] and "by_quantity" not in line_of(shown, phone),
            str(shown)[:400])
    page = s.get(owner, SALE)
    data = json.loads(re.search(rb'<script id="auto-serial-items-data" type="application/json">(.*?)</script>',
                                page.content, re.S).group(1))
    t.check(g, "and the screen now counts 8 cables in stock",
            {"item_name": cable, "in_stock": 8} in data["items"], data["items"])

    # ── What a sale line may be ─────────────────────────────────────────
    for name, lines, contains in (
        ("more than is in stock", [counted(cable, 9, 450)], f'Only 8 of "{cable}" are in stock; this sale needs 9.'),
        ("more than is in stock over two lines", [counted(cable, 5, 450), counted(cable, 4, 460)],
         f'Only 8 of "{cable}" are in stock; this sale needs 9.'),
        ("a quantity of zero", [counted(cable, 0, 450)], "whole quantity from 1 to 10,000"),
        ("a quantity with a fraction", [counted(cable, 1.5, 450)], "whole quantity from 1 to 10,000"),
        ("a price of zero", [counted(cable, 1, 0)], f'Enter a price above zero for "{cable}".'),
        ("a negative price", [counted(cable, 1, -5)], "price of zero or more"),
        ("serials typed for an item kept by quantity", [dict(counted(cable, 1, 450), serials=["X-1"])],
         f'"{cable}" is kept by quantity: enter how many, not serial numbers.'),
        ("a phone sent as a quantity", [counted(phone, 1, 40000)],
         f'"{phone}" is kept by serial number: enter its serial numbers.'),
        ("a typed serial with the generated look", [sold(phone, 40000, [taken[0]])], "AS- and ten digits"),
    ):
        count = t.one("SELECT count(*) FROM salesinvoices")
        refused = sell(lines)
        t.check(g, f"a sale is refused for {name}",
                refused.get("success") is False and not refused.get("confirm")
                and contains.lower() in str(refused.get("message")).lower()
                and t.one("SELECT count(*) FROM salesinvoices") == count, refused)

    # ── Below cost ──────────────────────────────────────────────────────
    count = t.one("SELECT count(*) FROM salesinvoices")
    asked = sell([counted(cable, 2, 320)])
    t.check(g, "selling cables at what they cost asks first, in items, and saves nothing",
            asked.get("confirm") is True and asked.get("success") is False and cable in asked.get("message", "")
            and "equal to the buying price" in asked["message"] and t.one("SELECT count(*) FROM salesinvoices") == count,
            asked)
    asked = sell([counted(cable, 2, 100)])
    t.check(g, "and below cost asks too", asked.get("confirm") is True and "less than the buying price" in
            asked.get("message", ""), asked)
    forced = sell([counted(cable, 2, 100)], force=True)
    cheap = s.last_sale()
    t.check(g, "the answer yes saves it", forced.get("success") and total(cheap) == 200
            and len(s.sale_pieces(cheap, cable)) == 2, forced)
    asked = sell([sold(phone, 100, ["SP-2"]), counted(case, 1, 600)])
    t.check(g, "a phone below cost still asks in the screen's own words",
            asked.get("confirm") is True and cable not in asked.get("message", ""), asked)

    # ── A change ────────────────────────────────────────────────────────
    kept = s.sale_pieces(sale, cable)
    before = cogs()
    changed = sell([sold(phone, 40000, ["SP-1"]), counted(cable, 10, 450)], sale=sale)
    t.check(g, "lowering the cables to 10 keeps the ten taken first and gives back the last two",
            changed.get("success") and s.sale_pieces(sale, cable) == kept[:10] and total(sale) == 44500
            and cogs() - before == -640, f"{changed} {cogs() - before}")
    changed = sell([sold(phone, 40000, ["SP-1"]), counted(cable, 11, 450), counted(case, 3, 600)], sale=sale)
    t.check(g, "raising them and adding cases takes the next oldest pieces",
            changed.get("success") and s.sale_pieces(sale, cable)[:10] == kept[:10]
            and len(s.sale_pieces(sale, cable)) == 11 and len(s.sale_pieces(sale, case)) == 3
            and total(sale) == 40000 + 11 * 450 + 3 * 600, changed)
    over = sell([sold(phone, 40000, ["SP-1"]), counted(cable, 40, 450)], sale=sale)
    t.check(g, "a change that needs more than there is is refused in quantities",
            over.get("success") is False and f'of "{cable}"' in str(over.get("message"))
            and len(s.sale_pieces(sale, cable)) == 11, over)
    note = sell([sold(phone, 40000, ["SP-1"]), counted(cable, 11, 450), counted(case, 3, 600)], sale=sale,
                description="Paid on delivery")
    t.check(g, "saving the same lines again changes nothing but the note",
            note.get("success") and s.sale_pieces(sale, cable)[:10] == kept[:10]
            and t.one("SELECT description FROM salesinvoices WHERE sales_invoice_id = %s", [sale]) == "Paid on delivery",
            note)

    # ── A cash sale, and one paid by bank and by split payment ──────────
    cash = sell([counted(case, 1, 600)], kind="cash")
    cash_sale = s.last_sale()
    t.check(g, "a cash sale of an item kept by quantity is saved for the cash customer",
            cash.get("success") and total(cash_sale) == 600
            and t.one("SELECT COALESCE(p.is_cash, false) FROM salesinvoices si JOIN parties p ON p.party_id = "
                      "si.customer_id WHERE si.sales_invoice_id = %s", [cash_sale]), cash)
    split = s.sale_body(customer, [sold(phone, 40000, ["SP-2"]), counted(case, 2, 600)], kind="cash",
                        date=t.one("SELECT current_date::text"), walk_in_payment=paid("11200.00", "30000.00"))
    count = t.one("SELECT count(*) FROM salesinvoices")
    answer = s.post_json(owner, SALE, split)
    split_sale = answer.get("sale_id")
    t.check(g, "a cash sale with both kinds of line is paid part in cash and part by bank",
            answer.get("success") and split_sale and total(split_sale) == 41200
            and len(s.sale_pieces(split_sale, case)) == 2 and s.sale_pieces(split_sale, phone) == ["SP-2"]
            and t.q("SELECT method, amount::float FROM walk_in_sale_payments WHERE sales_invoice_id = %s ORDER BY 1",
                    [split_sale]) == [("bank", 30000.0), ("cash", 11200.0)], answer)
    t.check(g, "and it posts one balanced journal",
            t.one("SELECT sum(jl.debit) = sum(jl.credit) AND count(DISTINCT jl.journal_id) = 1 FROM journallines jl "
                  "JOIN salesinvoices si ON si.journal_id = jl.journal_id WHERE si.sales_invoice_id = %s", [split_sale]))
    again = s.post_json(owner, SALE, split)
    t.check(g, "sending the same checkout again answers with the same invoice and sells nothing more",
            again.get("success") and again.get("sale_id") == split_sale
            and t.one("SELECT count(*) FROM salesinvoices") == count + 1 and s.in_stock(case) == 2, again)
    other_lines = s.post_json(owner, SALE, dict(split, items=[counted(case, 1, 600)]))
    t.check(g, "the same checkout with other lines is refused",
            other_lines.get("success") is False and t.one("SELECT count(*) FROM salesinvoices") == count + 1,
            other_lines)
    shown = reopen(split_sale)
    t.check(g, "the paid invoice reopens with its payments and its cases as a quantity",
            line_of(shown, case).get("by_quantity") and line_of(shown, case)["qty"] == 2
            and [row["method"] for row in shown.get("walk_in_payments", [])] == ["cash", "bank"], str(shown)[:400])
    bank_only = s.sale_body(customer, [counted(case, 1, 600)], kind="cash", date=t.one("SELECT current_date::text"),
                            walk_in_payment=paid("0.00", "600.00"))
    answer = s.post_json(owner, SALE, bank_only)
    t.check(g, "a cash sale by quantity alone is paid by bank in full",
            answer.get("success") and total(answer["sale_id"]) == 600, answer)
    short = s.post_json(owner, SALE, s.sale_body(customer, [counted(case, 5, 600)], kind="cash",
                                                 date=t.one("SELECT current_date::text"),
                                                 walk_in_payment=paid("0.00", "3000.00")))
    t.check(g, "a paid sale of more than is in stock is refused in quantities",
            short.get("success") is False and f'Only 1 of "{case}" is in stock; this sale needs 5.' in
            str(short.get("message")), short)

    # ── Two sales cannot take the same last pieces ──────────────────────
    left = s.in_stock(cable)
    rivals = [s.member(superuser=True), s.member(superuser=True)]
    answers = []

    def race(session):
        try:
            answers.append(session.post(SALE, json.dumps(s.sale_body(customer, [counted(cable, left, 450)])),
                                        content_type="application/json").json())
        finally:
            connections.close_all()

    threads = [threading.Thread(target=race, args=(rival,)) for rival in rivals]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wins = [answer for answer in answers if answer.get("success")]
    losses = [answer for answer in answers if not answer.get("success")]
    t.check(g, f"two users selling the last {left} cables at once: one sale is saved, the other is refused in quantities",
            len(wins) == 1 and len(losses) == 1 and f'of "{cable}"' in str(losses[0].get("message"))
            and s.in_stock(cable) == 0 and not GENERATED.search(json.dumps(answers).encode()), answers)

    # ── Lookups ─────────────────────────────────────────────────────────
    piece = taken[0]
    found = s.get_json(owner, f"{LOOKUP}{piece}/")
    t.check(g, "a generated serial typed on the sale screen is never looked up, and the answer says why",
            found.get("success") is False and "kept for the system" in found.get("message", "")
            and "item_name" not in found, found)
    good = s.get_json(owner, f"{LOOKUP}SP-3/")
    t.check(g, "a phone's serial is found as always", good.get("success") and good.get("item_name") == phone, good)
    pasted = s.post_json(owner, BULK, {"raw": f"SP-3\n{piece}\nSP-4"})
    t.check(g, "pasted serials keep the phones and turn the generated one away",
            pasted.get("success") and [group["serials"] for group in pasted["groups"]] == [["SP-3", "SP-4"]]
            and len(pasted["invalid"]) == 1 and "kept for the system" in pasted["invalid"][0]["reason"]
            and pasted["invalid"][0]["serial"] == "AS-…", pasted)

    # ── Delete ──────────────────────────────────────────────────────────
    stock_before = (s.in_stock(cable), s.in_stock(case))
    gone = s.post_json(owner, SALE, s.sale_body(customer, [], sale=cheap, action="delete"))
    t.check(g, "deleting an invoice puts its pieces by quantity back in stock",
            gone.get("success") and s.in_stock(cable) == stock_before[0] + 2
            and t.one("SELECT count(*) FROM salesinvoices WHERE sales_invoice_id = %s", [cheap]) == 0, gone)
    t.exec("SELECT create_sale_return(%s, %s::jsonb, %s)",
           [customer, json.dumps(s.sale_pieces(sale, cable)[:1]), t.user_id])
    held = s.post_json(owner, SALE, s.sale_body(customer, [], sale=sale, action="delete"))
    t.check(g, "an invoice one of whose cables came back is not deleted, and the refusal lists no serial",
            held.get("success") is False and "customer return" in str(held.get("message"))
            and not GENERATED.search(json.dumps(held).encode())
            and t.one("SELECT count(*) FROM salesinvoices WHERE sales_invoice_id = %s", [sale]) == 1, held)
    held = sell([sold(phone, 40000, ["SP-1"]), counted(cable, 9, 450), counted(case, 3, 600)], sale=sale)
    t.check(g, "nor are its lines changed",
            held.get("success") is False and "customer return" in str(held.get("message")), held)

    check_notes(t, g, lambda price, sale, notes, action: sell([counted(case, 1, price)], sale=sale, action=action,
                                                              pdf_notes=notes), reopen, 600)

    # ── Who may ─────────────────────────────────────────────────────────
    reader = s.member("view_sale")
    refused = sell([counted(case, 1, 600)], session=reader)
    t.check(g, "a member who may only look at sales cannot save one",
            not refused.get("success") and "permission" in str(refused.get("message")).lower(), refused)

    # ── History and the books ───────────────────────────────────────────
    history = s.get(owner, SUMMARY)
    t.check(g, "the history of sales answers", history.status_code == 200, history.status_code)
    t.check(g, "every journal balances",
            t.one("SELECT count(*) FROM (SELECT journal_id FROM journallines GROUP BY journal_id "
                  "HAVING sum(debit) <> sum(credit)) j") == 0)
    t.check(g, "Stock Worth equals the stock account",
            t.one("SELECT COALESCE(sum(purchase_price), 0) FROM stock_worth_report")
            == t.one("SELECT COALESCE(sum(jl.debit - jl.credit), 0) FROM journallines jl "
                     "JOIN chartofaccounts c USING (account_id) WHERE c.account_name = 'Inventory'"))
    s.nothing_generated()

    # ── A company without the option ────────────────────────────────────
    other = Company.objects.get(schema_name=other_schema)
    plain = s.member(superuser=True, on=other)
    page = plain.get(SALE)
    t.check(g, "the sale page of a company without the option carries nothing of it",
            page.status_code == 200 and not MARK.search(page.content), page.status_code)
    get_user_model().objects.filter(pk=plain.user.pk).delete()


if __name__ == "__main__":
    main(run, GROUP, "Chosen Items Sales")
