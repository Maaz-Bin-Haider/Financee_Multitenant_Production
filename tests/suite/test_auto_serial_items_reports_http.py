#!/usr/bin/env python3
"""Items kept by quantity through the Django runtime: the reports, search, linked expenses and the email.

A company of its own, provisioned for this module and dropped at the end, keeps its phones by serial
number and its accessories by quantity, and has bought, sold and returned both. Every report then holds
both kinds: a phone is a row with its serial, as in any serial company, and accessories are one row for
each document line, with how many they are. The totals are the serial reports' own over the same data.
A report asked for by one serial, Spotlight and the linked expense screens answer a generated number as
a serial nobody has, the Income Statement subtracts the cost of goods sold, and the report email reads
what the screen reads. The module ends with every page and report of the company, none of which may
carry a generated serial number, and with the last check at the door.
"""

import json
import re
from uuid import uuid4

from _auto_serial_items import GENERATED, PURCHASE, SALE, Screens, counted, main, phones, sold
from _invoice_lists import check_quantity_lists

GROUP = "items kept by quantity: reports"
SALE_RETURN = "/saleReturn/create-sale-return/"
PURCHASE_RETURN = "/purchaseReturn/create-purchase-return/"
REPORTS = "/accountsReports/"
MARK = b"auto-serials-reports-data"


def run(t, other_schema):
    from decimal import Decimal
    from django.http import HttpResponse, JsonResponse
    from django.test import RequestFactory
    from django.urls import get_resolver
    from django.urls.resolvers import URLPattern, URLResolver
    from auto_serial_items import state
    from tenancy.models import Company
    from tenancy.utils import reset_search_path, set_search_path

    g = GROUP
    s = Screens(t, g)
    owner = s.member(superuser=True)
    vendor = t.add_party("Vendor", name="ASI REPORT VENDOR")
    customer = t.add_party("Customer", name="ASI REPORT CUSTOMER")
    repair = t.add_party("Expense", name="ASI REPORT REPAIR")
    phone = t.add_item(sale_price=40000, name="ASI P PHONE")
    cable = t.add_item(sale_price=450, name="ASI P CABLE")
    case = t.add_item(sale_price=600, name="ASI P CASE")
    s.choose(cable)
    s.choose(case)
    today = t.one("SELECT current_date::text")
    del state.TAKEN_OUT[:]

    def post(path, body=None, session=owner):
        return s.post_json(session, path, body or {})

    def saved(answer):
        assert answer.get("success"), answer
        return answer

    # ── The company's documents ──────────────────────────────────────
    saved(post(PURCHASE, s.bill_body(vendor, [
        phones(phone, 30000, ["PH-1", "PH-2", "PH-3", "PH-4"], shipping="100"),
        counted(cable, 50, 300, shipping="2.5"), counted(case, 20, 150)],
        date="2025-12-10", shipping={"paid_from": {"kind": "cash"}})))
    bill = s.last_bill()
    saved(post(PURCHASE, s.bill_body(vendor, [counted(cable, 10, 320)], date="2025-12-11")))
    second_bill = s.last_bill()
    saved(post(SALE, s.sale_body(customer, [sold(phone, 36000, ["PH-1"]), counted(cable, 12, 450),
                                            counted(case, 4, 600)], date="2025-12-12")))
    sale = s.last_sale()
    # 45 cables: the 38 left of the first bill at 300 and 7 of the second at 320.
    saved(post(SALE, s.sale_body(customer, [sold(phone, 35500, ["PH-2"]), counted(cable, 45, 440)],
                                 date="2025-12-13")))
    second_sale = s.last_sale()
    saved(post(SALE_RETURN, {"return_id": "", "party_name": customer, "return_date": today, "serials": ["PH-1"],
                             "lines": [{"invoice_id": sale, "item_name": cable, "qty": 3}], "action": "submit",
                             "description": ""}))
    saved(post(PURCHASE_RETURN, {"return_id": "", "party_name": vendor, "return_date": today, "serials": ["PH-4"],
                                 "lines": [{"bill_id": bill, "item_name": case, "qty": 2}], "action": "submit",
                                 "description": ""}))
    carriage = t.payment(repair, 1500, date="2025-12-11")["payment_id"]
    mending = t.payment(repair, 400, date="2025-12-11")["payment_id"]

    def attach(voucher, links):
        return s.kept(owner.post(f"/landed-cost/payment/{voucher}/", json.dumps(
            {"request_key": str(uuid4()), "reason": "", "links": links}), content_type="application/json"))

    whole = attach(carriage, [{"target": "bill", "id": bill, "amount": "1500.00", "share_method": "equal"}])
    one = attach(mending, [{"target": "serial", "serial": "PH-3", "amount": "400.00"}])
    t.check(g, "an expense is attached to the whole bill and another to one phone",
            whole.status_code == 200 and one.status_code == 200 and whole.json().get("ok") and one.json().get("ok"),
            (whole.content[:200], one.content[:200]))
    generated = [row[0] for row in t.q(
        "SELECT u.serial_number::text FROM purchaseunits u JOIN purchaseitems i USING (purchase_item_id) "
        "WHERE i.purchase_invoice_id = %s AND auto_serial_items_by_quantity(i.item_id) ORDER BY u.unit_id", [bill])]
    hidden = generated[0]
    t.check(g, "the accessories on the bill have generated serial numbers the company never typed",
            len(generated) == 70 and all(GENERATED.fullmatch(number.encode()) for number in generated), generated[:3])

    def money(value):
        return Decimal(str(value or 0))

    # ── Stock reports ────────────────────────────────────────────────
    serial_wise = post(REPORTS + "stock-report/")
    t.check(g, "Stock Serial Wise lists the phones in stock by serial and no accessory",
            [row["serial_number"] for row in serial_wise] == ["PH-1", "PH-3"]
            and list(serial_wise[0]) == ["item_id", "item_name", "quantity", "serial_number", "serial_comment",
                                         "age_in_days", "age_in_months"]
            and serial_wise[0]["item_name"] == phone and serial_wise[0]["quantity"] == "2", serial_wise)
    summary = {row["item_name"]: row["quantity_in_stock"] for row in post(REPORTS + "stock-summary/")}
    t.check(g, "the Stock Report counts both kinds", (summary[phone], summary[cable], summary[case]) == (2, 6, 14),
            summary)

    worth = post(REPORTS + "stock-worth-report/")
    by_serial = {row["serial_number"]: row for row in worth if row["serial_number"]}
    lines = [row for row in worth if not row["serial_number"]]
    t.check(g, "Stock Worth has a row for each phone in stock and one for each bill line of accessories",
            sorted(by_serial) == ["PH-1", "PH-3"] and all(row["pieces"] == 1 for row in by_serial.values())
            and sorted((row["bill_id"], row["pieces"], money(row["purchase_price"])) for row in lines)
            == sorted([(bill, 3, Decimal(300)), (second_bill, 3, Decimal(320)), (bill, 14, Decimal(150))])
            and list(worth[0]) == ["item_name", "quantity", "serial_number", "serial_comment", "bill_id", "bill_date",
                                   "pieces", "purchase_price", "final_cost_per_piece", "purchase_value",
                                   "linked_expenses", "final_cost"], worth)
    own_worth = t.one("SELECT sum(purchase_price) FROM stock_worth_report")
    own_final = t.one("SELECT max(running_total_final) FROM landed_cost_stock_worth()")
    inventory = t.one("SELECT sum(jl.debit - jl.credit) FROM journallines jl JOIN chartofaccounts c USING (account_id) "
                      "WHERE c.account_name = 'Inventory'")
    t.check(g, "Stock Worth adds up to the serial report's own total, the Inventory account and the final cost",
            sum(money(row["purchase_value"]) for row in worth) == own_worth == inventory
            and sum(money(row["final_cost"]) for row in worth) == own_final
            and sum(row["pieces"] for row in worth) == 22
            and [row["quantity"] for row in worth if row["quantity"]] == ["2", "6", "14"],
            (own_worth, inventory, own_final, worth))
    t.check(g, "a phone's row carries its own linked expenses and a line's row those of its pieces",
            money(by_serial["PH-3"]["linked_expenses"]) == t.one(
                "SELECT sum(s.amount) FROM landed_cost_shares() s JOIN purchaseunits u USING (unit_id) "
                "WHERE u.serial_number = 'PH-3'")
            and money(by_serial["PH-3"]["linked_expenses"]) > 500, by_serial["PH-3"])

    history = post(REPORTS + "item-history/", {"item_name": "ASI P", "from_date": "2025-12-01", "to_date": today})
    own_history = t.q("SELECT transaction_type, count(*) FROM item_transaction_history('ASI P', '2025-12-01', %s) "
                      "GROUP BY 1", [today])
    counted_history = {}
    for row in history:
        counted_history[row["transaction_type"]] = counted_history.get(row["transaction_type"], 0) + row["quantity"]
    t.check(g, "Item History holds every piece the serial report holds, a phone by serial and accessories by line",
            counted_history == {kind: count for kind, count in own_history}
            and all(row["quantity"] == 1 for row in history if row["serial_number"])
            and {row["serial_number"] for row in history if row["item_name"] == phone} == {"PH-1", "PH-2", "PH-3", "PH-4"}
            and all(row["serial_number"] is None for row in history if row["item_name"] != phone)
            and [(row["quantity"], money(row["price"])) for row in history
                 if row["item_name"] == cable and row["transaction_type"] == "SALE"]
            == [(12, Decimal(450)), (45, Decimal(440))], (counted_history, own_history, history[:4]))
    bought = [row for row in history if row["transaction_type"] == "PURCHASE" and row["document_id"] == bill]
    t.check(g, "a purchase row names its linked expenses and what one piece costs in the end",
            all(row["linked_expenses"] and money(row["final_cost_per_piece"]) > money(row["price"]) for row in bought)
            and "ASI REPORT REPAIR" in next(row for row in bought if row["serial_number"] == "PH-3")["linked_expenses"]
            # Shipping typed on the bill is one amount for the line (50 pieces at 2.50), not one for each piece.
            and next(row for row in bought if row["item_name"] == cable)["linked_expenses"].count(";") == 1
            and " 125.00" in next(row for row in bought if row["item_name"] == cable)["linked_expenses"],
            bought)

    detail = post(REPORTS + "item-detail/", {"item_name": cable})
    phone_detail = post(REPORTS + "item-detail/", {"item_name": phone})
    t.check(g, "Item Detail shows accessories as one row with their quantity and a phone with its serials",
            len(detail) == 1 and detail[0]["quantity_out"] == "6" and detail[0]["serial_number_out"] is None
            and detail[0]["item_name_out"] == cable
            and [row["serial_number_out"] for row in phone_detail] == ["PH-1", "PH-3"], (detail, phone_detail))

    ledgers = ("serial-ledger/", "serial-ledger-sold-flag/", "serial-ledger-purchase-only/", "serial-ledger-sale-only/")
    t.check(g, "every Serial Ledger answers a phone's serial and finds nothing for a generated number",
            all(post(REPORTS + path, {"serial": "PH-2"}) for path in ledgers)
            and all(post(REPORTS + path, {"serial": hidden}) == [] for path in ledgers)
            and all(post(REPORTS + path, {"serial": hidden.lower()}) == [] for path in ledgers))
    cost = s.get_json(owner, "/landed-cost/lookup/serial-cost/", {"serial": "PH-3", "report": "serial-ledger"})
    no_cost = s.get_json(owner, "/landed-cost/lookup/serial-cost/", {"serial": hidden, "report": "serial-ledger"})
    t.check(g, "a serial's linked expenses are shown for a phone and not found for a generated number",
            cost.get("ok") and cost["cost"]["serial"] == "PH-3" and no_cost == {"ok": True, "cost": None},
            (cost, no_cost))

    # ── Sale-wise Profit, the Income Statement and the ledger ────────
    period = {"from": "2025-12-01", "to": today}
    sale_wise = s.get_json(owner, "/sales-reports/api/sale-wise/", period)
    own_totals = json.loads(t.one("SELECT sale_wise_profit_json('2025-12-01', %s)::text", [today]))["totals"]
    rows = sale_wise.get("rows") or []
    t.check(g, "Sale-wise Profit has a row for each phone sold and one for each sale line of accessories",
            sale_wise.get("by_line") is True
            and sorted((row["invoice_id"], row["item_name"], row["serial_note"] or "", row["quantity"]) for row in rows)
            == sorted([(sale, cable, "", 9), (sale, case, "", 4), (second_sale, phone, "PH-2", 1),
                       (second_sale, cable, "", 45)])
            and [row["invoice_id"] for row in rows] == [sale, sale, second_sale, second_sale]
            and all(row["serial_number"] == row["serial_note"] for row in rows), rows)
    t.check(g, "its totals are the serial report's own",
            {key: money(value) for key, value in sale_wise["totals"].items()}
            == {key: money(value) for key, value in own_totals.items()}
            and sum(row["quantity"] for row in rows) == own_totals["units"], (sale_wise.get("totals"), own_totals))
    spanning = next(row for row in rows if row["quantity"] == 45)
    t.check(g, "a line that took pieces of two bills costs what those pieces cost",
            money(spanning["purchase_price"]) == 38 * 300 + 7 * 320
            and money(spanning["profit_loss"]) == 45 * 440 - (38 * 300 + 7 * 320), spanning)

    income = post(REPORTS + "monthly-income/", {"from_date": "2025-12-01", "to_date": today})
    posted_cost = t.one("SELECT sum(jl.debit - jl.credit) FROM journallines jl JOIN chartofaccounts c USING (account_id) "
                        "WHERE c.account_name ILIKE '%%cost of goods%%'")
    t.check(g, "the Income Statement subtracts the cost of the goods sold, not the period's purchases",
            income.get("cost_basis") == "sold" and money(income["total_cogs"]) == posted_cost
            and money(income["gross_profit"]) == money(income["total_sales"]) - posted_cost, income)

    def panels(party):
        answer = post(REPORTS + "detailed-ledger2/", {"party_name": party, "from_date": "2025-12-01", "to_date": today})
        shown = [json.loads(row["invoice_details"]) if isinstance(row.get("invoice_details"), str)
                 else row.get("invoice_details") for row in answer]
        return {(panel["type"], panel.get("sales_invoice_id") or panel.get("purchase_invoice_id")
                 or panel.get("sales_return_id") or panel.get("purchase_return_id")): panel
                for panel in shown if panel and panel.get("type")}

    sold_panels, bought_panels = panels(customer), panels(vendor)
    invoice = {line["item_name"]: line for line in sold_panels[("Sale Invoice", sale)]["items"]}
    came_back = next(value for key, value in sold_panels.items() if key[0] == "Sale Return")
    bill_panel = {line["item_name"]: line for line in bought_panels[("Purchase Invoice", bill)]["items"]}
    went_back = next(value for key, value in bought_panels.items() if key[0] == "Purchase Return")
    t.check(g, "the Detailed Ledger lists serials under a phone's line and a quantity alone for accessories",
            [chip["serial"] for chip in invoice[phone]["serials"]] == ["PH-1"] and "serials" not in invoice[cable]
            and invoice[cable]["qty"] == 12
            and sorted(chip["serial"] for chip in bill_panel[phone]["serials"]) == ["PH-1", "PH-2", "PH-3", "PH-4"]
            and "serials" not in bill_panel[cable] and bill_panel[cable]["qty"] == 50, (invoice, bill_panel))
    t.check(g, "a return is shown by item and quantity, with the serial of the phone that came or went back",
            came_back.get("by_item") is True and went_back.get("by_item") is True
            and {line["item_name"]: (line["qty"], [chip["serial"] for chip in line.get("serials", [])])
                 for line in came_back["items"]} == {phone: (1, ["PH-1"]), cable: (3, [])}
            and {line["item_name"]: (line["qty"], [chip["serial"] for chip in line.get("serials", [])])
                 for line in went_back["items"]} == {phone: (1, ["PH-4"]), case: (2, [])}, (came_back, went_back))

    # ── The report pages ─────────────────────────────────────────────
    stock_page = s.get(owner, REPORTS + "stock-summary/").content
    sales_page = s.get(owner, "/sales-reports/").content
    monthly_page = s.get(owner, REPORTS + "monthly-income/").content
    t.check(g, "the stock, sales and monthly report pages bring the script that draws reports by line",
            all(page.count(MARK) == 1 and b"auto_serial_reports" in page for page in (stock_page, sales_page, monthly_page))
            and b'"page": "stock"' in stock_page and b'"page": "sales"' in sales_page
            and b'"page": "monthly"' in monthly_page)

    # ── Spotlight ────────────────────────────────────────────────────
    def found(text, kind="serial"):
        groups = s.get_json(owner, "/spotlight/search/", {"q": text}).get("groups") or []
        return [result["name"] for group in groups if group["key"] == kind for result in group["results"]]

    hidden_unit = t.one("SELECT unit_id FROM purchaseunits WHERE serial_number = %s", [hidden])
    phone_unit = t.one("SELECT unit_id FROM purchaseunits WHERE serial_number = 'PH-3'")
    resolved = s.get(owner, "/spotlight/resolve/", {"kind": "serial", "id": str(phone_unit)})
    refused = s.get(owner, "/spotlight/resolve/", {"kind": "serial", "id": str(hidden_unit)})
    recents = s.get_json(owner, "/spotlight/search/", {"recent": f"serial:{hidden_unit},serial:{phone_unit}"})
    t.check(g, "Spotlight finds a phone by its serial and never a generated number",
            found("PH-") == ["PH-1", "PH-2", "PH-3", "PH-4"] and found("AS-") == [] and found(hidden) == []
            and found(hidden[:9]) == [] and found(hidden.lower()) == [], (found("PH-"), found("AS-")))
    t.check(g, "a generated number is neither opened nor recalled as a recent",
            resolved.status_code == 200 and resolved.json()["name"] == "PH-3" and refused.status_code == 404
            and [result["name"] for group in recents["groups"] if group["key"] == "recent"
                 for result in group["results"]] == ["PH-3"],
            (resolved.status_code, refused.status_code, [group for group in recents["groups"] if group["key"] == "recent"]))

    # ── Linked expenses ──────────────────────────────────────────────
    more = t.payment(repair, 900, date="2025-12-11")["payment_id"]
    lookup = f"/landed-cost/payment/{more}/lookup/"

    def bills(text):
        return [found_bill["id"] for found_bill in s.get_json(owner, lookup + "bills/", {"q": text})["bills"]]

    t.check(g, "a bill is found by its number, its vendor or a phone's serial, never by a generated number",
            bills(str(bill)) == [bill] and bills("PH-2") == [bill] and bills(hidden) == []
            and bills(hidden.lower()) == [] and set(bills("REPORT VENDOR")) == {bill, second_bill},
            (bills("PH-2"), bills(hidden)))
    preview = s.get_json(owner, lookup + "preview/", {"bill": bill, "amount": "720.00", "method": "equal"})
    shares = preview.get("shares") or []
    t.check(g, "what the bill's pieces would carry is shown for each phone and for each line of accessories",
            [(share.get("serial"), share.get("qty"), share["item_name"]) for share in shares]
            == [("PH-1", None, phone), ("PH-2", None, phone), ("PH-3", None, phone), ("PH-4", None, phone),
                (None, 50, cable), (None, 20, case)]
            and sum(money(share["share"]) for share in shares) == Decimal("720.00")
            and money(shares[4]["purchase_cost"]) == 50 * 300, shares)
    checked = s.post_json(owner, lookup + "serials/", {"serials": ["PH-3", hidden, "NOT-A-SERIAL"]})["serials"]
    t.check(g, "a typed phone serial can carry an expense; a generated number is not found and not repeated",
            [(row["found"], row["entered"]) for row in checked] == [(True, "PH-3"), (False, ""), (False, "NOT-A-SERIAL")],
            checked)
    onto_piece = attach(more, [{"target": "serial", "serial": hidden, "amount": "10.00"}])
    t.check(g, "an expense cannot be attached to one piece of an item kept by quantity",
            onto_piece.status_code == 409 and not onto_piece.json().get("ok")
            and onto_piece.json()["message"] == "An expense is attached to one piece only for an item kept by serial number."
            and t.one("SELECT count(*) FROM landed_cost_links WHERE payment_id = %s", [more]) == 0,
            (onto_piece.status_code, onto_piece.content[:200]))

    def listed(**filters):
        query = dict({"from": "2025-12-01", "to": today}, **filters)
        return s.get_json(owner, "/landed-cost/lookup/report/", query)

    everything, by_phone, by_hidden = listed(), listed(serial="PH-3"), listed(serial=hidden)
    t.check(g, "Linked Expenses lists the vouchers, filters by a phone's serial and finds nothing by a generated number",
            everything.get("ok") and len(everything["rows"]) >= 3
            and by_phone.get("ok") and {row["id"] for row in by_phone["rows"] if row["kind"] == "payment"} >= {mending}
            and by_hidden.get("ok") and by_hidden["rows"] == [],
            (len(everything.get("rows", [])), by_phone.get("rows"), by_hidden.get("rows")))
    panel = s.get_json(owner, f"/landed-cost/lookup/bill-cost/{bill}/")
    t.check(g, "the bill's panel shows each phone and each line of accessories with their expenses",
            panel.get("ok") and [row.get("serial") for row in panel["serials"] if not row.get("by_quantity")]
            == ["PH-1", "PH-2", "PH-3", "PH-4"]
            and [(row["item_name"], row["qty"]) for row in panel["serials"] if row.get("by_quantity")]
            == [(cable, 50), (case, 20)], panel.get("serials"))
    entry_page = s.get(owner, f"/landed-cost/payment/{mending}/")
    t.check(g, "an expense's own page names the phone it is attached to",
            entry_page.status_code == 200 and b"PH-3" in entry_page.content)

    # ── The report email ─────────────────────────────────────────────
    from datetime import date
    from reportmailer import reports as mailed
    company = Company.objects.get(schema_name=t.schema)
    other = Company.objects.get(schema_name=other_schema)
    day = date(2025, 12, 13)
    try:
        set_search_path(t.schema)
        report = mailed.fetch_report(day)
        text = mailed.build_text(report, day, company)
        sheet = mailed.build_csv(report, day, company)
        page = mailed.build_html(report, day, company, "Asia/Karachi")
        set_search_path(other_schema)
        other_report = mailed.fetch_report(day)
        other_sheet = mailed.build_csv(other_report, day, other)
    finally:
        reset_search_path()
    own_day = json.loads(t.one("SELECT sale_wise_profit_json('2025-12-13', '2025-12-13')::text"))["totals"]
    t.check(g, "the report email reads the day as the screen does: the phone by serial, the accessories by line",
            report.get("by_line") is True
            and [(row["item_name"], row["serial_number"], row["quantity"]) for row in report["rows"]]
            == [(phone, "PH-2", 1), (cable, None, 45)]
            and {key: money(value) for key, value in report["totals"].items()}
            == {key: money(value) for key, value in own_day.items()}, report)
    header = sheet.splitlines()[1].split(",")
    t.check(g, "its table and its CSV gain a Quantity column and name no generated number",
            header == ["Sale date", "Customer", "Item", "Serial #", "Comment", "Quantity", "Supplier", "Sale price",
                       "Purchase cost", "Profit / loss", "Markup %"]
            and ",PH-2," in sheet and ",45," in sheet and page.count(">Quantity<") == 1
            and "Returned pieces are excluded" in text and "Full details are attached as CSV." in text
            and not GENERATED.search((text + sheet + page).encode()), (header, text, sheet))
    t.check(g, "another company's email keeps its columns and its words",
            "by_line" not in other_report and other_sheet.splitlines()[1].count(",") == 9
            and "Quantity" not in other_sheet.splitlines()[1], other_sheet.splitlines()[:2])

    # ── The lists of Invoices & Bills ────────────────────────────────
    read = lambda path, params: s.get(owner, path, params)
    check_quantity_lists(t, g, read, "sale", sale, [(cable, 12), (case, 4)], partial=True)
    check_quantity_lists(t, g, read, "purchase", bill, [(cable, 50), (case, 20)], partial=True)

    # ── Every page and report of the company ─────────────────────────
    def addresses(patterns, prefix=""):
        for entry in patterns:
            route = prefix + str(entry.pattern)
            if isinstance(entry, URLResolver):
                yield from addresses(entry.url_patterns, route)
            elif isinstance(entry, URLPattern) and "<" not in route and "(" not in route:
                yield "/" + route.lstrip("^").rstrip("$")

    skipped = ("/admin", "/authentication/logout", "/i18n", "/static", "/media")
    pages = sorted({path for path in addresses(get_resolver().url_patterns) if not path.startswith(skipped)})
    opened, broken = 0, []
    for path in pages:
        answer = s.get(owner, path)
        opened += answer.status_code == 200
        if answer.status_code >= 500:
            broken.append(path)
    bodies = (
        (REPORTS + "detailed-ledger/", {"party_name": customer, "from_date": "2025-12-01", "to_date": today}),
        (REPORTS + "detailed-ledger/", {"party_name": vendor, "from_date": "2025-12-01", "to_date": today}),
        (REPORTS + "trial-balance/", {}), (REPORTS + "cash-ledger/", {"from_date": "2025-12-01", "to_date": today}),
        (REPORTS + "accounts-receivable/", {}), (REPORTS + "accounts-payable/", {}), (REPORTS + "bank-accounts/", {}),
        (REPORTS + "item-last-purchase/", {}), (REPORTS + "item-last-sale/", {}),
        (REPORTS + "monthly-position/", {"as_of_date": today}),
    )
    for path, body in bodies:
        s.kept(owner.post(path, json.dumps(body), content_type="application/json"))
    for name in ("summary", "product-profitability", "customer-profitability", "sales-by-product", "sales-by-customer",
                 "trend", "invoice-register"):
        s.get(owner, f"/sales-reports/api/{name}/", period)
    for text in (hidden, hidden[:6], "AS-", "ASI P", "ASI REPORT", str(bill), str(sale), "PH-"):
        s.get(owner, "/spotlight/search/", {"q": text})
    for path in ("/purchase/get-purchase/", "/sale/get-sale/"):
        for number in (bill, second_bill) if "purchase" in path else (sale, second_sale):
            s.kept(owner.post(path, {"action": "current", "current_id": number}))
    # The addresses that take a serial or a document's number, asked with a generated number too.
    for number in (hidden, hidden.lower(), "PH-3"):
        for path in ("/sale/lookup/", "/saleReturn/lookup/", "/purchaseReturn/lookup/"):
            s.get(owner, f"{path}{number}/")
    for path in (f"/landed-cost/lookup/bill-shipping/{bill}/", f"/landed-cost/lookup/bill-cost/{second_bill}/",
                 f"/landed-cost/payment/{carriage}/", f"/attachments/purchase/{bill}/", f"/attachments/sale/{sale}/",
                 f"/purchase/purchasing/?landed_cost_bill={bill}", f"/sale/sales/?open={sale}",
                 f"/accountsReports/serial-ledger/?serial={hidden}&report=serial"):
        s.get(owner, path)
    t.check(g, "every page of the company opens and none breaks", opened >= 40 and not broken,
            (opened, len(pages), broken))
    s.nothing_generated("no page, report, search or lookup of the company carried a generated serial number")
    t.check(g, "and none of them needed the last check at the door", state.TAKEN_OUT == [], state.TAKEN_OUT[:5])

    # ── The last check at the door ───────────────────────────────────
    def through(schema, response):
        request = RequestFactory().get("/door-check/")
        request.tenant_is_active = True
        try:
            set_search_path(schema)
            return state.at_the_door(request, response)
        finally:
            reset_search_path()

    leaked = through(t.schema, JsonResponse({"serial": hidden, "note": f"piece {hidden.lower()} of 3"}))
    page = through(t.schema, HttpResponse(f"<td>{hidden}</td><td>PH-1</td>"))
    elsewhere = through(other_schema, JsonResponse({"serial": hidden}))
    picture = through(t.schema, HttpResponse(hidden.encode(), content_type="image/png"))
    t.check(g, "an answer that still carried a generated number leaves without it, and the slip is recorded",
            json.loads(leaked.content) == {"serial": "", "note": "piece  of 3"} and page.content == b"<td></td><td>PH-1</td>"
            and state.TAKEN_OUT == ["/door-check/", "/door-check/"], (leaked.content, page.content, state.TAKEN_OUT))
    t.check(g, "another company's answer, and anything that is not text, is left as it is",
            json.loads(elsewhere.content) == {"serial": hidden} and picture.content == hidden.encode())
    del state.TAKEN_OUT[:]

    # ── Draft Invoices ───────────────────────────────────────────────
    # The company's own switches leave the confirm, return and pending screens on; the option hides them.
    company.refresh_from_db()
    home = s.get(owner, "/home/").content
    draft_pages = [owner.get(path) for path in ("/draft/convert/screen/", "/draft/return/screen/",
                                                "/draft/pending/screen/")]
    card = owner.get("/home/api/dash/drafts/")
    t.check(g, "the draft screens, report and dashboard card are not offered to the company",
            company.feature_enabled("draft_invoices.confirm") and company.feature_enabled("draft_invoices.pending_report")
            and all(page.status_code == 302 and page["Location"].endswith("/home/") for page in draft_pages)
            and card.status_code == 403 and b"/draft/" not in home,
            ([page.status_code for page in draft_pages], card.status_code, b"/draft/" in home))
    found_pages = [result["name"] for group in s.get_json(owner, "/spotlight/search/", {"q": "draft"}).get("groups", [])
                   for result in group["results"]]
    t.check(g, "and Spotlight offers no draft page", not any("Draft" in name for name in found_pages), found_pages)

    # ── Another company ──────────────────────────────────────────────
    outsider = s.member(superuser=True, on=other)
    their_pages = [outsider.get(path).content for path in (REPORTS + "stock-summary/", "/sales-reports/",
                                                           REPORTS + "monthly-income/")]
    their_income = outsider.post(REPORTS + "monthly-income/", json.dumps({"from_date": "2025-12-01", "to_date": today}),
                                 content_type="application/json").json()
    their_worth = outsider.post(REPORTS + "stock-worth-report/", "{}", content_type="application/json").json()
    if other.feature_enabled("draft_invoices.confirm"):
        t.check(g, "another company keeps its draft screens",
                outsider.get("/draft/convert/screen/").status_code == 200)
    t.check(g, "another company's report pages bring nothing of this but the Income Statement by cost",
            not any(MARK in page for page in their_pages[:2]) and their_income.get("cost_basis") == "sold"
            and (not their_worth or "bill_id" not in their_worth[0]), (their_income.get("cost_basis"),))


if __name__ == "__main__":
    main(run, GROUP, "Chosen Items Reports", options=("shipping", "allocation"))
