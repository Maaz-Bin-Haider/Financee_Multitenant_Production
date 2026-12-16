#!/usr/bin/env python3
"""Posting and reconciliation for walk-in bank and split sales."""
from concurrent.futures import ThreadPoolExecutor
import json
from decimal import Decimal
from pathlib import Path
import sys
from threading import Barrier
from uuid import uuid4

from _harness import DSN, psycopg2, standalone
from psycopg2 import sql

GROUP = "split payments"
REFUND = "SELECT create_walk_in_sale_return(%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s)"
PAYMENT_PATCH = Path(__file__).resolve().parents[2] / "tenancy/sql/add_walk_in_sale_payments.sql"
POST = (
    "SELECT create_walk_in_bank_sale(%s::uuid, %s, %s::jsonb, %s, %s, "
    "%s, %s, %s, %s, %s)"
)


def bank_key(t, bank):
    return t.one("SELECT bank_key FROM walk_in_payment_banks() WHERE party_id=%s", [t.party_id(bank)])


def posting(t, item, serial, bank, cash=50, transfer=100):
    items = [{"item_name": item, "qty": 1, "unit_price": 150, "serials": [serial]}]
    return [str(uuid4()), "2025-07-03", json.dumps(items), t.user_id, "Split test",
            cash, transfer, bank, "BANK-TEST-1", True]


def journal(t, sale_id):
    return t.q(
        """
        SELECT c.account_name, p.party_name, l.debit, l.credit
        FROM salesinvoices s
        JOIN journallines l ON l.journal_id=s.journal_id
        JOIN chartofaccounts c USING (account_id)
        LEFT JOIN parties p ON p.party_id=l.party_id
        WHERE s.sales_invoice_id=%s
        ORDER BY c.account_name
        """, [sale_id]
    )


def run(t):
    g = GROUP
    bank = t.add_party("Both")
    vendor = t.add_party("Vendor")
    t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
    item = t.add_item(sale_price=150)
    serials = t.serials("SPL", 9)
    t.purchase(vendor, serials, unit_price=120, item_name=item)
    destination = bank_key(t, bank)
    t.check(g, "bank picker returns a tenant-scoped destination", destination == f"{t.schema}:{t.party_id(bank)}")
    params = posting(t, item, serials[0], destination)

    was_enabled = t.one("SELECT walk_in_payments_enabled()")
    t.exec("INSERT INTO walk_in_payment_settings (enabled) VALUES (false) "
           "ON CONFLICT (singleton) DO UPDATE SET enabled=false")
    t.err(g, "disabled company rejects posting", POST, params, contains="disabled")
    try:
        t.exec("UPDATE walk_in_payment_settings SET enabled=true")
        before = t.q("SELECT (SELECT count(*) FROM salesinvoices), "
                     "(SELECT count(*) FROM journalentries), (SELECT count(*) FROM stockmovements)")
        wrong_total = params.copy()
        wrong_total[6] = 99
        t.err(g, "mismatched split is rejected after computing invoice total", POST, wrong_total, contains="sale total")
        wrong_bank = params.copy()
        wrong_bank[7] = f"other_tenant:{t.party_id(bank)}"
        t.err(g, "foreign bank key is rejected", POST, wrong_bank, contains="valid bank account")
        unconfirmed = params.copy()
        unconfirmed[9] = False
        t.err(g, "transfer must be confirmed", POST, unconfirmed, contains="confirm receipt")
        invalid_precision = params.copy()
        invalid_precision[5] = Decimal("50.001")
        t.err(g, "sub-cent amounts are rejected", POST, invalid_precision, contains="decimal")
        t.check(g, "rejected posts leave counts unchanged", t.q(
            "SELECT (SELECT count(*) FROM salesinvoices), "
            "(SELECT count(*) FROM journalentries), (SELECT count(*) FROM stockmovements)") == before)
        t.assert_stock(g, serials[0], True)

        sale_id = t.ok(g, "split checkout succeeds", POST, params)
        if sale_id is None:
            return
        expected = [
            ("Accounts Payable", bank, 100, 0),
            ("Cash", None, 50, 0),
            ("Cost of Goods Sold", None, 120, 0),
            ("Inventory", None, 0, 120),
            ("Sales Revenue", None, 0, 150),
        ]
        t.check(g, "one journal has the exact cash, bank, revenue and cost lines", journal(t, sale_id) == expected,
                journal(t, sale_id))
        t.check(g, "bank party balance increased by the transfer amount", t.party_balance(bank) == 100)
        t.check(g, "walk-in customer does not accrue a balance", (t.party_balance("Cash Sale") or 0) == 0)
        t.assert_stock(g, serials[0], False)
        t.check(g, "Cash Ledger shows the cash portion under the walk-in party and invoice number",
                t.q("SELECT cl.party_name, cl.description, cl.debit, cl.credit FROM get_cash_ledger_with_party(%s,%s) cl "
                    "JOIN salesinvoices s USING (journal_id) WHERE sales_invoice_id=%s",
                    ["2025-07-03", "2025-07-03", sale_id]) == [("Cash Sale", f"Sale Invoice {sale_id}", 50, 0)])
        t.check(g, "only one sale is attributed to the serial in the serial ledger",
                t.one("SELECT count(*) FROM get_serial_ledger_sales(%s) WHERE reference=%s AND qty_out=1",
                      [serials[0], str(sale_id)]) == 1)
        t.check(g, "checkout writes one stock movement", t.one(
            "SELECT count(*) FROM stockmovements WHERE reference_type='SalesInvoice' AND reference_id=%s",
            [sale_id]) == 1)
        t.check(g, "identical retry returns the existing invoice", t.one(POST, params) == sale_id)
        changed_request = params.copy()
        changed_request[4] = "Different note"
        t.err(g, "different payload cannot reuse request key", POST, changed_request, contains="different sale")
        t.err(g, "second checkout cannot resell same IMEI", POST, [str(uuid4()), *params[1:]], contains="already sold")
        t.err(g, "protected sale cannot change the invoice date",
              "UPDATE salesinvoices SET invoice_date=invoice_date+1 WHERE sales_invoice_id=%s",
              [sale_id], contains="Use Sale Return")
        t.err(g, "protected sale cannot be deleted", "SELECT delete_sale(%s)", [sale_id], contains="Use Sale Return")
        t.ok(g, "two journal rebuilds in one transaction preserve the final split",
             "SELECT rebuild_sales_journal(%s); SELECT rebuild_sales_journal(%s)", [sale_id, sale_id])
        t.check(g, "journal rebuild preserves the split", journal(t, sale_id) == expected)
        bank_only = posting(t, item, serials[1], destination, cash=0, transfer=150)
        bank_sale_id = t.ok(g, "bank-only checkout succeeds", POST, bank_only)
        t.check(g, "bank-only invoice has no cash leg",
                all(line[0] != "Cash" for line in journal(t, bank_sale_id)))
        t.check(g, "bank-only invoice has no Cash Ledger row",
                t.q("SELECT cl.journal_id FROM get_cash_ledger_with_party(%s,%s) cl "
                    "JOIN salesinvoices s USING (journal_id) WHERE sales_invoice_id=%s",
                    ["2025-07-03", "2025-07-03", bank_sale_id]) == [])
        bank_preview = t.call_json("SELECT walk_in_refund_preview(%s::jsonb)", [json.dumps(serials[1:2])])
        t.check(g, "bank-only refund preview assigns the full amount to Bank",
                (Decimal(bank_preview["cash"]), Decimal(bank_preview["bank"])) == (0, 150), bank_preview)
        check_returns(t, bank, sale_id, item, serials, destination)
        t.exec("UPDATE walk_in_payment_settings SET enabled=true")
        if "check_sold_unit_acquisition_date" in PAYMENT_PATCH.read_text():
            check_acquisition_dates(t, vendor, item, destination)
        check_concurrency(t, item, serials[4:8], destination)
        t.err(g, "closed accounting month blocks a new split sale",
              "INSERT INTO period_closes (period_year, period_month) VALUES (2025,7); " + POST,
              posting(t, item, serials[8], destination), contains="period is closed")
        t.assert_tb(g, "end of walk-in sale tests")
        t.no_empty_journals(g, "end of walk-in sale tests")
    finally:
        t.exec("UPDATE walk_in_payment_settings SET enabled=%s", [was_enabled])


def return_input(t, sale_id, serials, cash, bank):
    return [sale_id, "Cash Sale", json.dumps(serials), t.user_id,
            "2025-07-05", "Refund test", cash, bank, "REFUND-1", True]


def check_acquisition_dates(t, vendor, item, bank):
    from test_drafts import books, create_draft, reservation

    g = GROUP
    customer = t.add_party("Customer")
    cash_party = t.ensure_cash_sale_party()
    older, newer, reserved, opening = t.serials("ACQ", 4)
    purchase_id, _ = t.purchase(vendor, [older], item_name=item, date="2025-07-01")
    t.purchase(vendor, [newer, reserved], item_name=item, date="2025-07-03")

    def line(serials):
        return [{"item_name": item, "qty": len(serials), "unit_price": 150, "serials": serials}]

    draft = create_draft(t, customer, line([reserved]), date="2025-07-01")
    opening_stock = t.call_json("SELECT create_opening_stock(%s::jsonb)", [json.dumps({
        "as_of_date": "2025-07-03", "created_by_id": str(t.user_id),
        "items": [{"item_name": item, "unit_price": 100, "serials": [{"serial": opening}]}],
    })])
    t.check(g, "opening stock created with an acquisition date", opening_stock.get("status") == "success", opening_stock)
    before = books(t)
    original_reservation = reservation(t, reserved)
    legacy_post = "SELECT create_sale(%s,%s,%s::jsonb,%s)"
    for cash, bank_amount, method in ((50, 100, "split"), (0, 150, "bank-only")):
        params = posting(t, item, newer, bank, cash=cash, transfer=bank_amount)
        params[1] = "2025-07-02"
        t.err(g, f"{method} rejects a serial acquired the next day", POST, params, contains=f'{newer}" was acquired on 2025-07-03')
    t.err(g, "cash rejects a serial acquired the next day", legacy_post,
          [t.party_id(cash_party), "2025-07-02", json.dumps(line([newer])), t.user_id], contains=newer)
    t.err(g, "credit sale validates the last serial in a mixed-acquisition invoice", legacy_post,
          [t.party_id(customer), "2025-07-02", json.dumps(line([older, newer])), t.user_id], contains=newer)
    draft_post = "SELECT convert_draft_tranche(%s,%s::jsonb,%s,%s)"
    t.err(g, "draft conversion cannot precede acquisition", draft_post,
          [draft, json.dumps(line([reserved])), "2025-07-02", t.user_id], contains=reserved)
    t.err(g, "opening stock cannot be sold before its as-of date", legacy_post,
          [t.party_id(cash_party), "2025-07-02", json.dumps(line([opening])), t.user_id], contains=opening)
    t.check(g, "rejected backdating preserves journals and stock", books(t) == before)
    t.check(g, "rejected draft conversion preserves its reservation", reservation(t, reserved) == original_reservation)

    sale_id = t.sale(customer, [older], item_name=item, date="2025-07-01")
    prior = t.call_json("SELECT get_current_sale(%s)", [sale_id])
    t.check(g, "sale on acquisition date posts revenue and COGS", any(
        account == "Cost of Goods Sold" and debit == 100 for account, _, debit, _ in journal(t, sale_id)))
    t.err(g, "editable sales cannot move before acquisition", "SELECT update_sale_invoice(%s,%s::jsonb,%s,%s,%s)",
          [sale_id, json.dumps(line([older])), customer, "2025-06-30", t.user_id], contains=older)
    t.check(g, "rejected edit preserves the existing invoice", t.call_json("SELECT get_current_sale(%s)", [sale_id]) == prior)
    purchase_items = [{**line([older])[0], "unit_price": 100, "serials": [{"serial": older}]}]
    purchase_edit = "SELECT update_purchase_invoice(%s,%s::jsonb,%s,%s,%s)"
    t.err(g, "purchase date cannot move past a linked sale", purchase_edit,
          [purchase_id, json.dumps(purchase_items), vendor, "2025-07-02", t.user_id], contains=older)
    t.ok(g, "an earlier purchase date correction still works", purchase_edit,
         [purchase_id, json.dumps(purchase_items), vendor, "2025-06-30", t.user_id])
    t.ok(g, "moving a purchase to the linked sale date still works", purchase_edit,
         [purchase_id, json.dumps(purchase_items), vendor, "2025-07-01", t.user_id])
    t.ok(g, "draft conversion on acquisition date still posts", draft_post,
         [draft, json.dumps(line([reserved])), "2025-07-03", t.user_id])
    t.ok(g, "opening stock can sell on its as-of date", legacy_post,
         [t.party_id(cash_party), "2025-07-03", json.dumps(line([opening])), t.user_id])


def check_returns(t, bank, sale_id, item, serials, destination):
    g = GROUP
    split = posting(t, item, serials[2], destination, cash=Decimal("80.01"), transfer=Decimal("219.99"))
    split[2] = json.dumps([{"item_name": item, "qty": 2, "unit_price": 150, "serials": serials[2:4]}])
    partial_sale = t.ok(g, "two-unit split sale", POST, split)
    preview = t.call_json("SELECT walk_in_refund_preview(%s::jsonb)", [json.dumps(serials[2:3])])
    t.check(g, "partial preview rounds the automatic split and links the original invoice",
            (preview["sale_id"], preview["cash"], preview["bank"]) == (partial_sale, "40.01", "109.99"), preview)
    t.err(g, "legacy return cannot refund a split sale in cash",
          "SELECT create_sale_return(%s,%s::jsonb,%s)", ["Cash Sale", json.dumps(serials[:1]), t.user_id],
          contains="refund amounts")
    t.err(g, "return preview rejects mixed invoices", "SELECT walk_in_refund_preview(%s::jsonb)",
          [json.dumps([serials[0], serials[2]])], contains="one bank-paid invoice")
    if "guard_walk_in_refund_date" in PAYMENT_PATCH.read_text():
        preview_sql = "SELECT walk_in_refund_preview(%s::jsonb, %s)"
        units = json.dumps(serials[2:4])
        duplicate = [serials[2], serials[2]]
        snapshot = "SELECT (SELECT count(*) FROM salesreturns), " \
                   "(SELECT count(*) FROM journalentries), (SELECT count(*) FROM stockmovements), " \
                   "(SELECT count(*) FROM walk_in_sale_refunds)"
        before = t.q(snapshot)
        t.err(g, "preview rejects duplicate serials before calculating amounts", preview_sql,
              [json.dumps(duplicate), "2025-07-03"], contains=serials[2])
        t.err(g, "posting rejects duplicate serials", REFUND,
              return_input(t, partial_sale, duplicate, Decimal("80.01"), Decimal("219.99")), contains=serials[2])
        for invalid_date, error in (("2025-07-02", "before the original sale"),
                                    ("9999-07-03", "valid posting date"), (None, "valid posting date")):
            t.err(g, f"preview rejects return date {invalid_date}", preview_sql, [units, invalid_date], contains=error)
            refund = return_input(t, partial_sale, serials[2:4], Decimal("80.01"), Decimal("219.99"))
            refund[4] = invalid_date
            t.err(g, f"posting rejects return date {invalid_date}", REFUND, refund, contains=error)
        close_period = "INSERT INTO period_closes (period_year, period_month) VALUES (2025,7); "
        t.err(g, "preview rejects a closed accounting period", close_period + preview_sql,
              [units, "2025-07-03"], contains="period is closed")
        t.err(g, "posting rejects a closed accounting period", close_period + REFUND,
              return_input(t, partial_sale, serials[2:4], Decimal("80.01"), Decimal("219.99")), contains="period is closed")
        t.err(g, "preview rejects an unknown serial alongside a settled serial", preview_sql,
              [json.dumps([serials[2], "UNKNOWN-REFUND-TEST-SERIAL"]), "2025-07-03"], contains="one bank-paid invoice")
        same_day = t.call_json(preview_sql, [units, "2025-07-03"])
        t.check(g, "same-day preview totals distinct serials to the cent",
                (same_day["total"], same_day["cash"], same_day["bank"]) == ("300.00", "80.01", "219.99"), same_day)
        t.check(g, "rejected and accepted previews write no refunds or movements", t.q(snapshot) == before)
        t.assert_stock(g, serials[2], False)
        t.assert_stock(g, serials[3], False)

    # Disabling checkout must leave posted sales refundable.
    t.exec("UPDATE walk_in_payment_settings SET enabled=false")
    full = return_input(t, sale_id, serials[:1], 50, 100)
    t.err(g, "cash and bank amounts cannot be changed even when they add up",
          REFUND, return_input(t, sale_id, serials[:1], 49, 101), contains="current refund breakdown")
    t.assert_stock(g, serials[0], False)
    refund_id = t.ok(g, "full refund is allowed while new payments are disabled", REFUND, full)
    t.assert_stock(g, serials[0], True)
    expected_credits = [("Accounts Payable", bank, 0, 100), ("Cash", None, 0, 50)]
    movement = """
        SELECT a.account_name, p.party_name, j.debit, j.credit
        FROM salesreturns r JOIN journallines j USING (journal_id)
        JOIN chartofaccounts a USING (account_id) LEFT JOIN parties p USING (party_id)
        WHERE r.sales_return_id=%s AND (a.account_name='Cash' OR p.party_name=%s)
        ORDER BY a.account_name
    """
    t.check(g, "full refund credits original settlement destinations",
            t.q(movement, [refund_id, bank]) == expected_credits, t.q(movement, [refund_id, bank]))
    t.check(g, "Cash Ledger shows the cash refund under the walk-in party and return number",
            t.q("SELECT cl.party_name, cl.description, cl.debit, cl.credit FROM get_cash_ledger_with_party(%s,%s) cl "
                "JOIN salesreturns r USING (journal_id) WHERE sales_return_id=%s",
                ["2025-07-05", "2025-07-05", refund_id]) == [("Cash Sale", f"Sales Return {refund_id}", 0, 50)])
    t.check(g, "full refund reverses cost and restores inventory",
            t.q("SELECT c.account_name,l.debit,l.credit FROM salesreturns r "
                "JOIN journallines l USING (journal_id) JOIN chartofaccounts c USING (account_id) "
                "WHERE r.sales_return_id=%s AND c.account_name IN ('Inventory','Cost of Goods Sold') "
                "ORDER BY c.account_name", [refund_id]) == [
                    ("Cost of Goods Sold", 0, 120), ("Inventory", 120, 0)])
    t.err(g, "settled bank refund cannot be deleted", "SELECT delete_sale_return(%s)", [refund_id],
          contains="cannot be edited or deleted")
    t.ok(g, "refund journal can safely rebuild", "SELECT rebuild_sales_return_journal(%s)", [refund_id])
    t.check(g, "refund journal rebuild keeps the cash and bank credit amounts",
            t.q(movement, [refund_id, bank]) == expected_credits)
    t.err(g, "can't refund a sale using serials from a different invoice", REFUND,
          return_input(t, partial_sale, serials[1:2], 20, 130), contains="one bank-paid invoice")
    t.ok(g, "first partial refund uses the calculated split", REFUND,
         return_input(t, partial_sale, serials[2:3], Decimal("40.01"), Decimal("109.99")))
    preview = t.call_json("SELECT walk_in_refund_preview(%s::jsonb)", [json.dumps(serials[3:4])])
    t.check(g, "final refund preview assigns the exact amounts remaining",
            (preview["cash"], preview["bank"]) == ("40.00", "110.00"), preview)
    t.err(g, "a stale preview cannot exceed the remaining cash amount", REFUND,
          return_input(t, partial_sale, serials[3:4], Decimal("40.01"), Decimal("109.99")),
          contains="current refund breakdown")
    t.assert_stock(g, serials[3], False)
    t.ok(g, "refund the remaining amounts through their original destinations", REFUND,
         return_input(t, partial_sale, serials[3:4], 40, 110))
    t.assert_stock(g, serials[3], True)
    t.check(g, "refunded sale has zero left for each payment method",
            t.q("SELECT remaining FROM walk_in_sale_payment_balances(%s)", [partial_sale]) == [(0,), (0,)])

    # A corrected purchase price changes what a refunded piece cost, and nothing of the refund.
    if t.has_function("refresh_returns_of_purchase"):
        bill, item, vendor = t.q(
            "SELECT b.purchase_invoice_id, i.item_name, p.party_name FROM purchaseunits u "
            "JOIN purchaseitems pi USING (purchase_item_id) JOIN purchaseinvoices b USING (purchase_invoice_id) "
            "JOIN items i USING (item_id) JOIN parties p ON p.party_id = b.vendor_id WHERE u.serial_number=%s",
            [serials[0]])[0]
        lines = [{"item_name": item, "qty": len(serials), "unit_price": 125,
                  "serials": [{"serial": serial, "comment": ""} for serial in serials]}]
        t.ok(g, "the bill of a refunded piece can be corrected",
             "SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s)",
             [bill, json.dumps(lines), vendor, "2025-07-01", t.user_id])
        t.check(g, "the refund keeps its cash and bank amounts and books the piece at its corrected cost",
                t.q(movement, [refund_id, bank]) == expected_credits
                and t.q("SELECT l.debit FROM salesreturns r JOIN journallines l USING (journal_id) "
                        "JOIN chartofaccounts c USING (account_id) WHERE r.sales_return_id=%s "
                        "AND c.account_name='Inventory'", [refund_id]) == [(125,)])
        t.err(g, "a settled refund's pieces still cannot be touched",
              "UPDATE salesreturnitems SET sold_price = 1 WHERE sales_return_id=%s", [refund_id],
              contains="cannot be edited or deleted")


def post_together(t, statement, payloads):
    ready = Barrier(len(payloads))

    def post(params):
        conn = psycopg2.connect(**DSN)
        conn.autocommit = True
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(t.schema)))
                cursor.execute("SET statement_timeout TO '15s'")
                ready.wait(timeout=15)
                cursor.execute(statement, params)
                return cursor.fetchone()[0]
        except psycopg2.Error as exc:
            return exc.diag.message_primary
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=len(payloads)) as executor:
        return list(executor.map(post, payloads))


def check_concurrency(t, item, serials, destination):
    g = GROUP
    duplicate = posting(t, item, serials[0], destination)
    results = post_together(t, POST, [duplicate, duplicate])
    t.check(g, "two simultaneous retries return one invoice",
            isinstance(results[0], int) and results[0] == results[1], results)

    first = posting(t, item, serials[1], destination)
    second = [str(uuid4()), *first[1:]]
    results = post_together(t, POST, [first, second])
    successful = [result for result in results if isinstance(result, int)]
    t.check(g, "two simultaneous checkouts cannot sell the same serial twice",
            len(successful) == 1 and any("already sold" in str(result) for result in results), results)

    multi = posting(t, item, serials[2], destination, cash=Decimal("80.01"), transfer=Decimal("219.99"))
    multi[2] = json.dumps([{"item_name": item, "qty": 2, "unit_price": 150, "serials": serials[2:]}])
    sale_id = t.one(POST, multi)
    refunds = [return_input(t, sale_id, [serial], Decimal("40.01"), Decimal("109.99")) for serial in serials[2:]]
    results = post_together(t, REFUND, refunds)
    successful = [result for result in results if isinstance(result, int)]
    t.check(g, "two simultaneous refunds require the second cashier to review the remaining split",
            len(successful) == 1 and any("current refund breakdown" in str(result) for result in results), results)
    t.check(g, "just one serial from the concurrent refunds was restored to stock",
            t.one("SELECT count(*) FROM purchaseunits WHERE serial_number=ANY(%s) AND in_stock",
                  [serials[2:]]) == 1)


def main():
    if not PAYMENT_PATCH.is_file():
        print("SKIP: the historical release image predates walk-in payments")
        return 0
    return standalone(run, GROUP)


if __name__ == "__main__":
    sys.exit(main())
