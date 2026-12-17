#!/usr/bin/env python3
"""Automatic serials through the Django runtime: the two return screens.

A company of its own, provisioned for this module and dropped at the end,
returns by sale invoice (or bill), item and quantity. It follows the plan's
acceptance example to its end: the customer returns 2 A10 from the sale, which
come back at 32,000 each; 3 A10 go back to the vendor from the 10 December bill;
the Stock Report shows 7. It then covers what each customer and vendor can
return, every refusal (over-returning is refused in quantities), permissions,
reopening as lines, changes that keep the pieces already returned, deletion,
the guard on a return whose piece was sold again, a cash sale's return, the
serial lookups and a refusal in Urdu. No response to that company carries a
serial number. The return screens of a company without the option still
return by serial.
"""

from datetime import date, timedelta
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
GROUP = "automatic serials return screens"
PATCH = ROOT / "tenancy/sql/add_auto_serials.sql"
GENERATED = re.compile(rb"AS-\d{10}")
SALE = "/sale/sales/"
PURCHASE = "/purchase/purchasing/"
OPENING = "/opening-stock/"
SALE_RETURN = "/saleReturn/create-sale-return/"
SALE_RETURN_REOPEN = "/saleReturn/get-sale-return/"
SALE_RETURN_SUMMARY = "/saleReturn/get-sale-return-summary/"
PURCHASE_RETURN = "/purchaseReturn/create-purchase-return/"
PURCHASE_RETURN_REOPEN = "/purchaseReturn/get-purchase-return/"
PURCHASE_RETURN_SUMMARY = "/purchaseReturn/get-purchase-return-summary/"
SALE_DATE = "2025-12-12"


def run(t, other_schema):
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from tenancy.models import Company, Membership
    from django.test import Client

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    today = date.today().isoformat()
    bodies = []

    def member(*codenames, superuser=False, view_only=False, on=company):
        user = get_user_model().objects.create(username=f"auto_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=on)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    def kept(response):
        bodies.append((response.request.get("PATH_INFO"), response.content))
        return response

    def post(session, url, payload):
        return kept(session.post(url, json.dumps(payload), content_type="application/json"))

    def body(party, lines, return_id=None, action="submit", day=None, description=""):
        payload = {"party_name": party, "return_date": day or today, "lines": lines, "action": action,
                   "description": description, "return_id": return_id or ""}
        return payload

    def customer_return(session, payload):
        return post(session, SALE_RETURN, payload).json()

    def vendor_return(session, payload):
        return post(session, PURCHASE_RETURN, payload).json()

    def returnable(url, party, return_id=""):
        return post(owner, url, {"action": "returnable", "party_name": party, "return_id": return_id}).json()

    def reopen(session, url, return_id, action="current"):
        return kept(session.get(url, {"action": action, "current_id": return_id})).json()

    def in_stock(item):
        return t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                     "JOIN items i ON i.item_id = pi.item_id WHERE i.item_name = %s AND u.in_stock", [item])

    def last(table, key):
        return t.one(f"SELECT max({key}) FROM {table}")

    def sale_return_pieces(return_id):
        return [row[0] for row in t.q("SELECT serial_number FROM salesreturnitems WHERE sales_return_id = %s "
                                      "ORDER BY return_item_id", [return_id])]

    def vendor_return_pieces(return_id):
        return [row[0] for row in t.q("SELECT serial_number FROM purchasereturnitems WHERE purchase_return_id = %s "
                                      "ORDER BY return_item_id", [return_id])]

    def tagged(page):
        found = re.search(rb'<script id="auto-serials-data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else None

    def refused(answer, words):
        return answer.get("success") is False and words.lower() in (answer.get("message") or "").lower()

    def sell(lines, party, kind="credit"):
        return post(owner, SALE, {"party_name": party, "sale_date": SALE_DATE, "items": lines, "action": "submit",
                                  "description": "", "sale_type": kind}).json()

    # The company: the option on, two vendors, two customers, three items.
    t.call_json("SELECT set_auto_serial_settings(%s::jsonb, 'return screens test', 'disposable company')",
                [json.dumps({"enabled": True})])
    vendor = t.add_party("Vendor", name=t.name("AUTO RETURN VENDOR"))
    other_vendor = t.add_party("Vendor", name=t.name("AUTO RETURN OTHER VENDOR"))
    buyer = t.add_party("Customer", name=t.name("AUTO RETURN CUSTOMER"))
    other_buyer = t.add_party("Customer", name=t.name("AUTO RETURN OTHER CUSTOMER"))
    a10 = t.add_item(name=t.name("AUTO RETURN A10"))
    cover = t.add_item(name=t.name("AUTO RETURN COVER"))
    case = t.add_item(name=t.name("AUTO RETURN CASE"))
    owner = member(superuser=True)

    # ── The acceptance example up to its sale, on its own screens ───────
    post(owner, OPENING + "api/create/", {"as_of_date": "2025-12-01",
                                          "items": [{"item_name": a10, "qty": 5, "unit_price": 30000}]})
    bought = post(owner, PURCHASE, {"party_name": vendor, "purchase_date": "2025-12-10", "action": "submit",
                                    "purchase_type": "credit", "description": "",
                                    "items": [{"item_name": a10, "qty": 10, "unit_price": 32000},
                                              {"item_name": cover, "qty": 3, "unit_price": 500}]}).json()
    bill = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE NOT is_opening")
    other_bill_answer = post(owner, PURCHASE, {"party_name": other_vendor, "purchase_date": "2025-12-11",
                                               "action": "submit", "purchase_type": "credit", "description": "",
                                               "items": [{"item_name": case, "qty": 2, "unit_price": 100}]}).json()
    other_bill = t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE NOT is_opening")
    sold = sell([{"item_name": a10, "qty": 7, "unit_price": 40000}], buyer)
    sale = sold.get("sale_id")
    t.check(g, "the example's stock and sale are in: 15 A10 bought, 7 sold",
            bought.get("success") is True and other_bill_answer.get("success") is True and sale
            and in_stock(a10) == 8 and in_stock(cover) == 3, f"{bought} {other_bill_answer} {sold}")

    # ── The pages ───────────────────────────────────────────────────────
    for url, screen, script in ((SALE_RETURN, "sale_return", b"auto_serial_returns"),
                                (PURCHASE_RETURN, "purchase_return", b"auto_serial_returns")):
        page = kept(owner.get(url))
        data = tagged(page.content)
        t.check(g, f"the {screen.replace('_', ' ')} screen loads the return lines",
                page.status_code == 200 and data and data["screen"] == screen and script in page.content
                and b"auto_serial_lines.js" not in page.content
                and data["labels"]["returnable"] == "%(count)s can be returned"
                and data["labels"]["total_qty"] == "Total Quantity", str(data)[:300])

    # ── What can be returned ────────────────────────────────────────────
    can = returnable(SALE_RETURN, buyer.lower())
    t.check(g, "a customer, typed in any case, can return the sale by invoice and item at its price",
            can.get("success") is True and can.get("party_name") == buyer
            and can.get("lines") == [{"invoice_id": sale, "invoice_date": SALE_DATE, "item_name": a10,
                                      "unit_price": 40000.0, "sold": 7, "returnable": 7}], str(can))
    nobody = returnable(SALE_RETURN, "NO SUCH CUSTOMER")
    t.check(g, "an unknown customer has nothing to return", nobody.get("success") is True
            and nobody.get("lines") == [], str(nobody))

    # ── Step 4: the customer returns 2 A10 ───────────────────────────────
    back = customer_return(owner, body(buyer.lower(), [{"invoice_id": str(sale), "item_name": a10.lower(), "qty": 2}],
                                       description="two back"))
    first_return = last("salesreturns", "sales_return_id")
    t.check(g, "example: the customer return is saved with the screen's own message",
            back.get("success") is True and back.get("message") == "Sale Return Sucessfull" and first_return, str(back))
    t.check(g, "example: the 2 A10 come back at 32,000 each, from the 10 December bill, and the sale price",
            t.q("SELECT r.sold_price::float, r.cost_price::float, pi.purchase_invoice_id FROM salesreturnitems r "
                "JOIN purchaseunits u ON u.serial_number = r.serial_number "
                "JOIN purchaseitems pi ON pi.purchase_item_id = u.purchase_item_id "
                "WHERE r.sales_return_id = %s ORDER BY r.return_item_id", [first_return])
            == [(40000.0, 32000.0, bill)] * 2 and in_stock(a10) == 10
            and t.one("SELECT description FROM salesreturns WHERE sales_return_id = %s", [first_return]) == "two back"
            and t.one("SELECT party_name FROM salesreturns s JOIN parties p ON p.party_id = s.customer_id "
                      "WHERE s.sales_return_id = %s", [first_return]) == buyer)

    # ── Step 5: 3 A10 go back to the vendor ──────────────────────────────
    can = returnable(PURCHASE_RETURN, vendor)
    t.check(g, "a vendor can take back what is in stock from its bills, by bill and item at the bill's price",
            {(r["bill_id"], r["item_name"], r["bought"], r["returnable"], r["unit_price"]) for r in can.get("lines", [])}
            == {(bill, a10, 10, 10, 32000.0), (bill, cover, 3, 3, 500.0)}
            and all(r["bill_date"] == "2025-12-10" for r in can["lines"]), str(can))
    away = vendor_return(owner, body(vendor, [{"bill_id": bill, "item_name": a10, "qty": 3}]))
    to_vendor = last("purchasereturns", "purchase_return_id")
    t.check(g, "example: the vendor return takes 3 A10 at the bill's price",
            away.get("success") is True and away.get("message") == "Purchase Return Sucessfull"
            and t.q("SELECT count(*), sum(unit_price)::float FROM purchasereturnitems WHERE purchase_return_id = %s",
                    [to_vendor]) == [(3, 96000.0)], str(away))
    t.check(g, "example: the Stock Report shows 7 A10 (5 + 10 - 7 + 2 - 3)",
            in_stock(a10) == 7 and t.one("SELECT quantity_in_stock FROM stock_summary() WHERE item_name = %s",
                                         [a10]) == 7)

    # ── Over-returning is refused in quantities ─────────────────────────
    returns_before = (last("salesreturns", "sales_return_id"), last("purchasereturns", "purchase_return_id"))
    too_many = customer_return(owner, body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 6}]))
    t.check(g, "returning more than the invoice has out is refused in quantities",
            refused(too_many, f'Invoice #{sale} has only 5 of "{a10}" left to return.'), str(too_many))
    split = customer_return(owner, body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 3},
                                                {"invoice_id": sale, "item_name": a10, "qty": 3}]))
    t.check(g, "two lines of one invoice and item count together",
            refused(split, f'Invoice #{sale} has only 5 of "{a10}" left to return.'), str(split))
    too_many = vendor_return(owner, body(vendor, [{"bill_id": bill, "item_name": a10, "qty": 8}]))
    t.check(g, "sending back more than the bill has in stock is refused in quantities",
            refused(too_many, f'Bill #{bill} has only 7 of "{a10}" in stock to return.'), str(too_many))

    # ── Refusals before anything is saved ───────────────────────────────
    one = [{"invoice_id": sale, "item_name": a10, "qty": 1}]
    for name, payload, words in (
        ("serials sent by a stale page", dict(body(buyer, one), serials=["X1"]), "serial numbers are made by the system"),
        ("a line with serials", body(buyer, [dict(one[0], serials=["X1"])]), "serial numbers are made by the system"),
        ("no lines", body(buyer, []), "Add at least one line with an invoice"),
        ("lines that are not a list", body(buyer, {"invoice_id": sale}), "Add at least one line with an invoice"),
        ("a line without its invoice", body(buyer, [{"item_name": a10, "qty": 1}]), "Choose the sale invoice"),
        ("an invoice that is not a number", body(buyer, [{"invoice_id": "12a", "item_name": a10, "qty": 1}]),
         "Choose the sale invoice"),
        ("an invoice of zero", body(buyer, [{"invoice_id": 0, "item_name": a10, "qty": 1}]), "Choose the sale invoice"),
        ("a quantity of zero", body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 0}]), "Invalid Quantity"),
        ("a part quantity", body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 1.5}]), "Invalid Quantity"),
        ("an unknown item", body(buyer, [{"invoice_id": sale, "item_name": "NO SUCH ITEM", "qty": 1}]), "Not exists"),
        ("more than 500 lines", body(buyer, one * 501), "between 1 and 500 lines"),
        ("no customer", body("", one), "Party name is required"),
        ("an unknown customer", body("NO SUCH CUSTOMER", one), "Not exists"),
        ("a future date", body(buyer, one, day=(date.today() + timedelta(days=2)).isoformat()), "future"),
        ("a date that is not a date", body(buyer, one, day="12/12/2025"), "Invalid date"),
        ("a walk-in refund", dict(body("Cash Sale", one), walk_in_refund={"cash": 1}),
         "not available with automatic serials"),
        ("another customer's invoice", body(other_buyer, one), f"Invoice #{sale} is not a sale to this customer."),
        ("an action the screen does not have", body(buyer, one, action="refund_preview"), "Invalid request data"),
    ):
        answer = customer_return(owner, payload)
        t.check(g, f"customer return refused: {name}", refused(answer, words), str(answer)[:300])
    one_back = [{"bill_id": bill, "item_name": a10, "qty": 1}]
    for name, payload, words in (
        ("serials sent by a stale page", dict(body(vendor, one_back), serials=["X1"]),
         "serial numbers are made by the system"),
        ("a line without its bill", body(vendor, [{"item_name": a10, "qty": 1}]), "Choose the purchase bill"),
        ("no lines", body(vendor, []), "Add at least one line with a bill"),
        ("another vendor's bill", body(vendor, [{"bill_id": other_bill, "item_name": case, "qty": 1}]),
         f"Bill #{other_bill} is not a purchase from this vendor."),
        ("an item the bill does not have", body(vendor, [{"bill_id": bill, "item_name": case, "qty": 1}]),
         "has only 0"),
        ("a future date", body(vendor, one_back, day=(date.today() + timedelta(days=2)).isoformat()), "future"),
    ):
        answer = vendor_return(owner, payload)
        t.check(g, f"vendor return refused: {name}", refused(answer, words), str(answer)[:300])
    t.check(g, "no refused request saved a return",
            (last("salesreturns", "sales_return_id"), last("purchasereturns", "purchase_return_id")) == returns_before
            and in_stock(a10) == 7)

    # ── Rights ──────────────────────────────────────────────────────────
    clerk = member("view_sale_return", "view_purchase_return")
    viewer = member("view_sale_return", "create_sale_return", "update_sale_return", "delete_sale_return",
                    "view_purchase_return", "create_purchase_return", view_only=True)
    t.check(g, "saving, changing or deleting a return needs its right",
            refused(customer_return(clerk, body(buyer, one)), "permission")
            and refused(customer_return(viewer, body(buyer, one)), "permission")
            and refused(customer_return(clerk, body(buyer, one, return_id=first_return)), "permission")
            and refused(customer_return(viewer, body(buyer, one, return_id=first_return, action="delete")),
                        "permission")
            and refused(vendor_return(clerk, body(vendor, one_back)), "permission")
            and refused(vendor_return(viewer, body(vendor, one_back)), "permission")
            and refused(vendor_return(clerk, body(vendor, one_back, return_id=to_vendor, action="delete")),
                        "permission")
            and (last("salesreturns", "sales_return_id"), last("purchasereturns", "purchase_return_id"))
            == returns_before and len(sale_return_pieces(first_return)) == 2
            and len(vendor_return_pieces(to_vendor)) == 3)
    nothing = kept(clerk.post(SALE_RETURN, json.dumps({"action": "returnable", "party_name": buyer}),
                              content_type="application/json")).json()
    t.check(g, "a member who may see returns may see what can be returned",
            nothing.get("success") is True and len(nothing.get("lines", [])) == 1, str(nothing))

    # ── Reopening ───────────────────────────────────────────────────────
    shown = reopen(owner, SALE_RETURN_REOPEN, first_return)
    t.check(g, "a reopened customer return has invoice, item, quantity, price and amount per line, and no serial",
            shown.get("sales_return_id") == first_return and shown.get("description") == "two back"
            and "items" not in shown
            and shown.get("lines") == [{"invoice_id": sale, "item_name": a10, "qty": 2, "unit_price": 40000.0,
                                        "amount": 80000.0}], str(shown)[:400])
    shown = reopen(owner, PURCHASE_RETURN_REOPEN, to_vendor)
    t.check(g, "a reopened vendor return has bill, item, quantity, price and amount per line, and no serial",
            shown.get("purchase_return_id") == to_vendor and "items" not in shown
            and shown.get("lines") == [{"bill_id": bill, "item_name": a10, "qty": 3, "unit_price": 32000.0,
                                        "amount": 96000.0}], str(shown)[:400])
    neighbours = [reopen(owner, SALE_RETURN_REOPEN, "", "previous"),
                  reopen(owner, PURCHASE_RETURN_REOPEN, "", "previous")]
    t.check(g, "the last customer and vendor returns come as lines too",
            all(isinstance(n, dict) and n.get("lines") and "items" not in n for n in neighbours), str(neighbours)[:400])
    editing = returnable(SALE_RETURN, buyer, str(first_return))
    t.check(g, "a return being changed can take its own pieces again",
            editing.get("lines", [{}])[0].get("returnable") == 7, str(editing))

    # ── Changing a return ───────────────────────────────────────────────
    kept_pieces = sale_return_pieces(first_return)
    raised = customer_return(owner, body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 3}],
                                         return_id=first_return, description="three back"))
    t.check(g, "raising a customer return keeps its pieces and takes one more from the invoice",
            raised.get("message") == "Sale-Return Updated Sucessfully" and len(sale_return_pieces(first_return)) == 3
            and set(kept_pieces) <= set(sale_return_pieces(first_return)) and in_stock(a10) == 8
            and t.one("SELECT description FROM salesreturns WHERE sales_return_id = %s", [first_return]) == "three back",
            str(raised))
    lowered = customer_return(owner, body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 1}],
                                          return_id=first_return, description="three back"))
    t.check(g, "lowering a customer return keeps its first piece",
            lowered.get("success") is True and sale_return_pieces(first_return) == kept_pieces[:1]
            and in_stock(a10) == 6, str(lowered))
    again = customer_return(owner, body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 1}],
                                        return_id=first_return, description="three back"))
    t.check(g, "saving a return again unchanged keeps its piece",
            again.get("success") is True and sale_return_pieces(first_return) == kept_pieces[:1], str(again))
    moved = customer_return(owner, body(other_buyer, [{"invoice_id": sale, "item_name": a10, "qty": 1}],
                                        return_id=first_return))
    t.check(g, "a saved return keeps its customer", refused(moved, "customer of a saved return cannot be changed")
            and sale_return_pieces(first_return) == kept_pieces[:1], str(moved))
    beyond = customer_return(owner, body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 8}],
                                         return_id=first_return))
    t.check(g, "a change beyond what was sold is refused in quantities and leaves the return as it was",
            refused(beyond, "has only 7") and sale_return_pieces(first_return) == kept_pieces[:1], str(beyond))
    sent = vendor_return_pieces(to_vendor)
    lowered = vendor_return(owner, body(vendor, [{"bill_id": bill, "item_name": a10, "qty": 2},
                                                 {"bill_id": bill, "item_name": cover, "qty": 1}], return_id=to_vendor))
    t.check(g, "changing a vendor return keeps its first pieces and adds another item",
            lowered.get("message") == "Purchase-Return Updated Sucessfully"
            and vendor_return_pieces(to_vendor)[:2] == sent[:2] and len(vendor_return_pieces(to_vendor)) == 3
            and in_stock(a10) == 7 and in_stock(cover) == 2, str(lowered))
    moved = vendor_return(owner, body(other_vendor, [{"bill_id": bill, "item_name": a10, "qty": 1}],
                                      return_id=to_vendor))
    t.check(g, "a saved vendor return keeps its vendor", refused(moved, "vendor of a saved return cannot be changed"),
            str(moved))
    shown = reopen(owner, PURCHASE_RETURN_REOPEN, to_vendor)
    t.check(g, "the changed vendor return reopens with its two lines in the order entered",
            [(line["item_name"], line["qty"]) for line in shown.get("lines", [])] == [(a10, 2), (cover, 1)],
            str(shown)[:300])

    # ── The date of a return ────────────────────────────────────────────
    one_line = [{"invoice_id": sale, "item_name": a10, "qty": 1}]
    bill_line = [{"bill_id": bill, "item_name": a10, "qty": 1}]

    def dates(table, key, return_id):
        return t.q(f"SELECT r.return_date::text, j.entry_date::text FROM {table} r JOIN journalentries j USING (journal_id) "
                   f"WHERE r.{key} = %s", [return_id])[0]

    bill_date = t.one("SELECT invoice_date FROM purchaseinvoices WHERE purchase_invoice_id = %s", [bill])
    day_before = (bill_date - timedelta(days=1)).isoformat()
    early = customer_return(owner, body(buyer, one_line, return_id=first_return, day="2025-12-11"))
    t.check(g, "a customer return dated before its sale is refused by invoice and date",
            early.get("message") == f"The return cannot be dated before the sale. Sale invoice #{sale} is dated {SALE_DATE}."
            and dates("salesreturns", "sales_return_id", first_return) == (today, today), str(early))
    early = vendor_return(owner, body(vendor, bill_line, day=day_before))
    t.check(g, "a vendor return dated before its bill is refused by bill and date",
            early.get("message") == "The return cannot be dated before the purchase. "
                                    f"Purchase bill #{bill} is dated {bill_date}." and in_stock(a10) == 7, str(early))
    dated = customer_return(owner, body(buyer, one_line, return_id=first_return, day="2025-12-13"))
    t.check(g, "a customer return is booked on the date that was typed, journal included", dated.get("success") is True
            and dates("salesreturns", "sales_return_id", first_return) == ("2025-12-13", "2025-12-13"), str(dated))
    dated = vendor_return(owner, body(vendor, bill_line, day=SALE_DATE))
    dated_return = last("purchasereturns", "purchase_return_id")
    t.check(g, "a vendor return is booked on the date that was typed, journal included", dated.get("success") is True
            and dates("purchasereturns", "purchase_return_id", dated_return) == (SALE_DATE, SALE_DATE), str(dated))
    undone = vendor_return(owner, body(vendor, [], return_id=dated_return, action="delete"))
    t.check(g, "and it can be deleted again", undone.get("success") is True and in_stock(a10) == 7, str(undone))

    # ── A cash sale's return ────────────────────────────────────────────
    cash = sell([{"item_name": cover, "qty": 1, "unit_price": 1000}], "Cash Sale", kind="cash")
    cash_sale = cash.get("sale_id")
    cash_lines = returnable(SALE_RETURN, "Cash Sale").get("lines", [])
    cash_back = customer_return(owner, body("Cash Sale", [{"invoice_id": cash_sale, "item_name": cover, "qty": 1}]))
    cash_return = last("salesreturns", "sales_return_id")
    t.check(g, "a cash sale is returned to the cash account by its invoice",
            cash.get("success") is True and [(r["invoice_id"], r["returnable"]) for r in cash_lines] == [(cash_sale, 1)]
            and cash_back.get("success") is True and in_stock(cover) == 2
            and t.one("SELECT p.is_cash FROM salesreturns s JOIN parties p ON p.party_id = s.customer_id "
                      "WHERE s.sales_return_id = %s", [cash_return]) is True, f"{cash} {cash_lines} {cash_back}")

    # ── A return whose piece was sold again ─────────────────────────────
    case_sale = sell([{"item_name": case, "qty": 2, "unit_price": 300}], other_buyer).get("sale_id")
    customer_return(owner, body(other_buyer, [{"invoice_id": case_sale, "item_name": case, "qty": 1}]))
    case_return = last("salesreturns", "sales_return_id")
    resold = sell([{"item_name": case, "qty": 1, "unit_price": 350}], other_buyer)
    returns_now = last("salesreturns", "sales_return_id")
    changed = customer_return(owner, body(other_buyer, [{"invoice_id": case_sale, "item_name": case, "qty": 2}],
                                          return_id=case_return))
    deleted = customer_return(owner, body(other_buyer, [], return_id=case_return, action="delete"))
    sold_again = "1 of this return's pieces has been sold again, so the return cannot be changed or deleted."
    t.check(g, "a customer return whose piece was sold again can be neither changed nor deleted, and says so",
            resold.get("success") is True and refused(changed, sold_again) and refused(deleted, sold_again)
            and len(sale_return_pieces(case_return)) == 1 and last("salesreturns", "sales_return_id") == returns_now
            and in_stock(case) == 0, f"{resold} {changed} {deleted}")

    # The first build with these rules also names the document to undo, refuses a return whose
    # piece went back to the vendor, and leaves the note of a locked return free.
    if t.has_function("sale_return_blockers"):
        case_line = [{"invoice_id": case_sale, "item_name": case, "qty": 1}]
        t.check(g, "the refusal names the invoice to undo first",
                refused(changed, f"Undo sale invoice #{resold.get('sale_id')} first."), str(changed))
        noted = customer_return(owner, body(other_buyer, case_line, return_id=case_return, description="box opened"))
        t.check(g, "the note of that return can still be changed, and its pieces stay", noted.get("success") is True
                and t.one("SELECT description FROM salesreturns WHERE sales_return_id = %s", [case_return]) == "box opened"
                and len(sale_return_pieces(case_return)) == 1 and in_stock(case) == 0, str(noted))
        lamp = t.add_item(name=t.name("AUTO RETURN LAMP"))
        post(owner, PURCHASE, {"party_name": vendor, "purchase_date": "2025-12-10", "action": "submit",
                               "purchase_type": "credit", "description": "",
                               "items": [{"item_name": lamp, "qty": 1, "unit_price": 500}]})
        lamp_bill = last("purchaseinvoices", "purchase_invoice_id")
        lamp_sale = sell([{"item_name": lamp, "qty": 1, "unit_price": 900}], other_buyer).get("sale_id")
        lamp_line = [{"invoice_id": lamp_sale, "item_name": lamp, "qty": 1}]
        customer_return(owner, body(other_buyer, lamp_line))
        lamp_return = last("salesreturns", "sales_return_id")
        vendor_return(owner, body(vendor, [{"bill_id": lamp_bill, "item_name": lamp, "qty": 1}]))
        lamp_to_vendor = last("purchasereturns", "purchase_return_id")
        words = ("1 of this return's pieces has gone back to the vendor, so the return cannot be changed or deleted. "
                 f"Undo purchase return #{lamp_to_vendor} first.")
        deleted = customer_return(owner, body(other_buyer, [], return_id=lamp_return, action="delete"))
        moved = customer_return(owner, body(other_buyer, lamp_line, return_id=lamp_return, day="2025-12-13"))
        noted = customer_return(owner, body(other_buyer, lamp_line, return_id=lamp_return, description="sent back"))
        t.check(g, "a customer return whose piece went back to the vendor is locked the same way",
                refused(deleted, words) and refused(moved, words) and noted.get("success") is True
                and in_stock(lamp) == 0 and t.one("SELECT count(*) FROM soldunits su JOIN salesitems si "
                "USING (sales_item_id) WHERE si.sales_invoice_id = %s AND su.status = 'Sold'", [lamp_sale]) == 0,
                f"{deleted} {moved} {noted}")
        swapped = post(owner, PURCHASE, {"party_name": other_vendor, "purchase_date": "2025-12-10", "action": "submit",
                                         "purchase_type": "credit", "description": "", "purchase_id": lamp_bill,
                                         "items": [{"item_name": lamp, "qty": 1, "unit_price": 500}]}).json()
        t.check(g, "the vendor of a bill with a return to them cannot be changed",
                refused(swapped, f"part of it went back on purchase return #{lamp_to_vendor}."), str(swapped))
        dearer = post(owner, PURCHASE, {"party_name": vendor, "purchase_date": "2025-12-10", "action": "submit",
                                        "purchase_type": "credit", "description": "", "purchase_id": lamp_bill,
                                        "items": [{"item_name": lamp, "qty": 1, "unit_price": 600}]}).json()
        t.check(g, "a corrected price reaches both returns of the piece", dearer.get("success") is True
                and t.q("SELECT (SELECT cost_price FROM salesreturnitems WHERE sales_return_id = %s)::int, "
                        "(SELECT total_amount FROM purchasereturns WHERE purchase_return_id = %s)::int",
                        [lamp_return, lamp_to_vendor]) == [(600, 600)], str(dearer))
        # The build with these words also refuses a bill dated after its own return.
        if t.has_function("party_opening_account"):
            def dated(purchase_id, name, qty, price, day):
                return post(owner, PURCHASE, {"party_name": vendor, "purchase_date": day, "action": "submit",
                                              "purchase_type": "credit", "description": "", "purchase_id": purchase_id,
                                              "items": [{"item_name": name, "qty": qty, "unit_price": price}]}).json()
            t.exec("SELECT set_return_date('purchase', %s, '2025-12-20')", [lamp_to_vendor])
            t.exec("UPDATE salesinvoices SET invoice_date = '2025-12-25' WHERE sales_invoice_id = %s", [lamp_sale])
            went_back = dated(lamp_bill, lamp, 1, 600, "2025-12-21")
            t.check(g, "a bill dated after its own return is refused by the day, without a serial",
                    went_back.get("message") == "The bill cannot be dated after 2025-12-20: a piece on it went back to the vendor "
                                                "on that day.", str(went_back))
            t.exec("UPDATE salesinvoices SET invoice_date = '2025-12-12' WHERE sales_invoice_id = %s", [lamp_sale])
            was_sold = dated(lamp_bill, lamp, 1, 600, "2025-12-13")
            t.check(g, "and a bill dated after its sale the same way",
                    was_sold.get("message") == "The bill cannot be dated after 2025-12-12: a piece on it was sold on that day.",
                    str(was_sold))
            for name, answer in (
                    ("purchase bill", dated("", lamp, 1, 600, "1999-12-31")),
                    ("customer return", customer_return(owner, body(other_buyer, lamp_line, return_id=lamp_return, day="0202-12-13"))),
                    ("vendor return", vendor_return(owner, body(vendor, [{"bill_id": lamp_bill, "item_name": lamp, "qty": 1}],
                                                                return_id=lamp_to_vendor, day="1999-12-31"))),
                    ("sale", post(owner, SALE, {"party_name": other_buyer, "sale_date": "1999-12-31", "action": "submit",
                                                "description": "", "sale_type": "credit",
                                                "items": [{"item_name": a10, "qty": 1, "unit_price": 900}]}).json()),
                    ("opening stock", post(owner, OPENING + "api/create/", {
                        "as_of_date": "1999-12-31", "items": [{"item_name": a10, "qty": 1, "unit_price": 900}]}).json())):
                t.check(g, f"{name}: a year before 2000 is refused", "before the year 2000" in (answer.get("message") or ""), str(answer))
            onlooker = member("view_opening_stock", "create_opening_stock", "delete_opening_stock", view_only=True)
            looked = post(onlooker, OPENING + "api/create/", {
                "as_of_date": "2025-12-01", "items": [{"item_name": a10, "qty": 1, "unit_price": 900}]})
            t.check(g, "the view-only group loads no opening stock", looked.status_code == 403, looked.content[:200])
        vendor_return(owner, body(vendor, [], return_id=lamp_to_vendor, action="delete"))
        deleted = customer_return(owner, body(other_buyer, [], return_id=lamp_return, action="delete"))
        t.check(g, "once the vendor return is undone, the customer return can be deleted",
                deleted.get("success") is True, str(deleted))

    # ── Deleting ────────────────────────────────────────────────────────
    gone = vendor_return(owner, body(vendor, [], return_id=to_vendor, action="delete"))
    t.check(g, "a vendor return is deleted by its number and its pieces come back into stock",
            gone.get("success") is True and in_stock(a10) == 9 and in_stock(cover) == 3
            and t.one("SELECT count(*) FROM purchasereturns WHERE purchase_return_id = %s", [to_vendor]) == 0,
            str(gone))
    gone = customer_return(owner, body(buyer, [], return_id=first_return, action="delete"))
    t.check(g, "a customer return is deleted by its number and its piece goes back to the sale",
            gone.get("success") is True and in_stock(a10) == 8
            and t.one("SELECT count(*) FROM salesreturns WHERE sales_return_id = %s", [first_return]) == 0
            and returnable(SALE_RETURN, buyer).get("lines", [{}])[0].get("returnable") == 7, str(gone))
    missing = customer_return(owner, body(buyer, [], action="delete"))
    t.check(g, "deleting needs a return", refused(missing, "Navigate to Return Invoice first"), str(missing))

    # ── The serial lookups are not offered ─────────────────────────────
    piece = t.one("SELECT serial_number FROM purchaseunits ORDER BY unit_id LIMIT 1")
    lookups = [kept(owner.get(f"/saleReturn/lookup/{piece}/")).json(),
               kept(owner.get(f"/purchaseReturn/lookup/{piece}/")).json()]
    t.check(g, "the return screens' serial lookups answer that the company enters no serials",
            all(refused(answer, "does not enter serial numbers") for answer in lookups), str(lookups))

    # ── The summaries carry no serial ───────────────────────────────────
    for url in (SALE_RETURN_SUMMARY, PURCHASE_RETURN_SUMMARY):
        kept(owner.get(url, {"from": "2025-01-01", "to": today}))

    # ── A refusal in the user's language ────────────────────────────────
    owner.cookies[django_settings.LANGUAGE_COOKIE_NAME] = "ur"
    urdu = customer_return(owner, body(buyer, [{"invoice_id": sale, "item_name": a10, "qty": 50}]))
    owner.cookies[django_settings.LANGUAGE_COOKIE_NAME] = "en"
    t.check(g, "an over-return reaches an Urdu user in Urdu, with the invoice, the item and the quantity",
            urdu.get("success") is False and a10 in urdu.get("message", "") and str(sale) in urdu.get("message", "")
            and "left to return" not in urdu.get("message", ""), str(urdu))

    # ── No response to the company carries a serial ──────────────────────
    leaked = [path for path, content in bodies if GENERATED.search(content)]
    t.check(g, "no response to the company carries a generated serial", not leaked and len(bodies) > 40,
            f"{leaked} of {len(bodies)}")

    # ── A company without the option is as it was ────────────────────────
    other = Company.objects.get(schema_name=other_schema)
    saved_features = other.disabled_features
    Company.objects.filter(pk=other.pk).update(disabled_features=[])
    try:
        others = member(superuser=True, on=other)
        pages = [others.get(SALE_RETURN), others.get(PURCHASE_RETURN)]
        t.check(g, "the return screens of a company without the option keep their serial entry",
                all(page.status_code == 200 and tagged(page.content) is None and b"auto_serial" not in page.content
                    and b"auto-serial" not in page.content and b"Serial Number" in page.content for page in pages))
        serial = f"AUTORET-{uuid4().hex[:10].upper()}"
        other_item = t.one(f'SELECT item_name FROM "{other_schema}".items ORDER BY item_id LIMIT 1')
        other_vendor_name = t.one(f'SELECT party_name FROM "{other_schema}".parties '
                                  "WHERE party_type = 'Vendor' AND NOT COALESCE(is_cash, false) ORDER BY party_id LIMIT 1")
        other_customer = t.one(f'SELECT party_name FROM "{other_schema}".parties '
                               "WHERE party_type = 'Customer' AND NOT COALESCE(is_cash, false) ORDER BY party_id LIMIT 1")

        def other_post(url, payload):
            return others.post(url, json.dumps(payload), content_type="application/json").json()

        other_post(PURCHASE, {"party_name": other_vendor_name, "purchase_date": SALE_DATE, "action": "submit",
                              "purchase_type": "credit", "description": "",
                              "items": [{"item_name": other_item, "qty": 1, "unit_price": 10,
                                         "serials": [{"serial": serial, "comment": "All Ok"}]}]})
        the_bill = t.one(f'SELECT i.purchase_invoice_id FROM "{other_schema}".purchaseunits u '
                         f'JOIN "{other_schema}".purchaseitems i USING (purchase_item_id) WHERE u.serial_number = %s',
                         [serial])
        the_sale = other_post(SALE, {"party_name": other_customer, "sale_date": SALE_DATE, "action": "submit",
                                     "description": "", "sale_type": "credit",
                                     "items": [{"item_name": other_item, "qty": 1, "unit_price": 20,
                                                "serials": [serial]}]}).get("sale_id")
        found = others.get(f"/saleReturn/lookup/{serial}/").json()
        came = other_post(SALE_RETURN, {"party_name": other_customer, "return_date": today, "serials": [serial],
                                        "action": "submit", "return_id": "", "description": ""})
        the_return = t.one(f'SELECT max(sales_return_id) FROM "{other_schema}".salesreturnitems '
                           "WHERE serial_number = %s", [serial])
        shown = others.get(SALE_RETURN_REOPEN, {"action": "current", "current_id": the_return}).json() \
            if the_return else {}
        found_back = others.get(f"/purchaseReturn/lookup/{serial}/").json()
        went = other_post(PURCHASE_RETURN, {"party_name": other_vendor_name, "return_date": today, "serials": [serial],
                                            "action": "submit", "return_id": "", "description": ""})
        the_vendor_return = t.one(f'SELECT max(purchase_return_id) FROM "{other_schema}".purchasereturnitems '
                                  "WHERE serial_number = %s", [serial])
        shown_back = others.get(PURCHASE_RETURN_REOPEN, {"action": "current", "current_id": the_vendor_return}).json() \
            if the_vendor_return else {}
        t.check(g, "a company without the option still looks up, returns and reopens returns by serial",
                the_bill and the_sale and found.get("success") is True and came.get("success") is True
                and [row.get("serial_number") for row in shown.get("items", [])] == [serial] and "lines" not in shown
                and found_back.get("success") is True and went.get("success") is True
                and [row.get("serial_number") for row in shown_back.get("items", [])] == [serial]
                and "lines" not in shown_back,
                f"{found} {came} {str(shown)[:200]} {found_back} {went} {str(shown_back)[:200]}")
        if the_vendor_return:
            other_post(PURCHASE_RETURN, {"party_name": other_vendor_name, "return_date": today, "serials": [serial],
                                         "action": "delete", "return_id": the_vendor_return, "description": ""})
        if the_return:
            other_post(SALE_RETURN, {"party_name": other_customer, "return_date": today, "serials": [serial],
                                     "action": "delete", "return_id": the_return, "description": ""})
        if the_sale:
            other_post(SALE, {"party_name": other_customer, "sale_date": SALE_DATE, "items": [], "action": "delete",
                              "description": "", "sale_type": "credit", "sale_id": the_sale})
        if the_bill:
            other_post(PURCHASE, {"action": "delete", "purchase_id": the_bill, "party_name": other_vendor_name,
                                  "purchase_date": SALE_DATE, "items": []})
        t.check(g, "the other company's returns, sale and bill are removed again",
                t.one(f'SELECT count(*) FROM "{other_schema}".purchaseunits WHERE serial_number = %s', [serial]) == 0
                and t.one(f'SELECT count(*) FROM "{other_schema}".salesreturnitems WHERE serial_number = %s',
                          [serial]) == 0
                and t.one(f'SELECT count(*) FROM "{other_schema}".purchasereturnitems WHERE serial_number = %s',
                          [serial]) == 0)
    finally:
        Company.objects.filter(pk=other.pk).update(disabled_features=saved_features)

    t.assert_tb(g, "the automatic serials return screens")
    t.no_empty_journals(g, "automatic serials return screens")


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    import psycopg2
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connection
    from tenancy.models import Company
    from tenancy.utils import reset_search_path
    from _harness import DSN, RUN_TAG, Tester, _print_and_exit, discover_tenants

    conn = psycopg2.connect(**DSN)
    conn.autocommit = True
    others = [schema for schema, _ in discover_tenants(conn)]
    name = f"Auto Serials Returns {RUN_TAG}"
    call_command("provision_tenant", name, all_features=True, stdout=StringIO())
    company = Company.objects.get(name=name)
    # Draft Invoices works on particular serials, so it stays off with the option.
    Company.objects.filter(pk=company.pk).update(disabled_features=["draft_invoices.drafts"])
    user = get_user_model().objects.order_by("pk").first()
    t = Tester(conn, company.schema_name, user.pk, RUN_TAG)
    existing_users = set(get_user_model().objects.values_list("pk", flat=True))
    try:
        if not others:
            t.check(GROUP, "another company exists to compare with", False, "no other ready company")
        else:
            run(t, others[0])
    except Exception as exc:  # a crashing module is itself a failure
        import traceback
        t.check(GROUP, "module crashed", False,
                f"{type(exc).__name__}: {exc} | {traceback.format_exc().splitlines()[-3:]}")
    finally:
        conn.close()
        assert company.name.startswith("Auto Serials Returns ")
        reset_search_path()
        get_user_model().objects.exclude(pk__in=existing_users).delete()
        with connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA "{company.schema_name}" CASCADE')
        company.delete()
        reset_search_path()
    return _print_and_exit([(company.schema_name, r) for r in t.results])


if __name__ == "__main__":
    if not PATCH.exists():
        print("SKIP: the historical runtime predates automatic serials.")
        raise SystemExit(0)
    raise SystemExit(main())
