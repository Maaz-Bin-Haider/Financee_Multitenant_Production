#!/usr/bin/env python3
"""Invoice allocation behavior against real PostgreSQL tenant schemas."""

from datetime import date
import json
from pathlib import Path
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "invoice allocation"
APPLY = "SELECT apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)"
TOGGLE = "SELECT set_invoice_allocations_enabled(%s, 'allocation test', 'disposable fixture')"


def run(t):
    before_enabled = t.one("SELECT invoice_allocations_enabled()")
    before_cutover = t.q("SELECT sale_cutover_id, purchase_cutover_id FROM invoice_allocation_settings")[0]
    customer = t.add_party("Customer")
    vendor = t.add_party("Vendor")
    bank = t.add_party("Both")
    t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
    item = t.add_item()
    serials = t.serials("ALLOC", 4)
    bill, item = t.purchase(vendor, serials, unit_price=90, item_name=item)
    old_invoice = t.sale(customer, serials[:1], unit_price=100, item_name=item)

    def set_enabled(enabled):
        t.exec(TOGGLE, [enabled])

    def amount(kind, voucher_id, document_id):
        return t.one(
            "SELECT amount FROM invoice_allocations WHERE voucher_kind=%s AND voucher_id=%s AND document_id=%s",
            [kind, voucher_id, document_id],
        )

    def args(kind, voucher, document_kind, document, applied, reason="", key=None):
        return [kind, voucher, document_kind, document, applied, t.user_id, reason, key or str(uuid4())]

    def books():
        return t.q("""
            SELECT 'journals', count(*), md5(string_agg(to_jsonb(j)::text, ',' ORDER BY journal_id))
            FROM journalentries j
            UNION ALL
            SELECT 'lines', count(*), md5(string_agg(to_jsonb(j)::text, ',' ORDER BY line_id))
            FROM journallines j
            UNION ALL
            SELECT 'stock', count(*), md5(string_agg(to_jsonb(m)::text, ',' ORDER BY movement_id))
            FROM stockmovements m
        """)

    try:
        set_enabled(False)
        t.exec("UPDATE invoice_allocation_settings SET sale_cutover_id=NULL, purchase_cutover_id=NULL")
        receipt = t.receipt(customer, 130)["receipt_id"]
        t.err(GROUP, "disabled tenant rejects a manual allocation", APPLY,
              args("receipt", receipt, "sale", old_invoice, 40), contains="disabled")
        set_enabled(True)
        t.check(GROUP, "older document requires explicit review", not t.one(
            "SELECT verified FROM invoice_allocation_documents WHERE kind='sale' AND id=%s", [old_invoice]))
        t.err(GROUP, "unreviewed historic invoice rejects allocation", APPLY,
              args("receipt", receipt, "sale", old_invoice, 40), contains="verified")
        for kind, document in (("sale", old_invoice), ("purchase", bill)):
            t.exec("SELECT review_invoice_allocation_document(%s, %s, 'fixture', 'reviewed test history')",
                   [kind, document])
        invoice = t.sale(customer, serials[1:2], unit_price=80, item_name=item)
        t.check(GROUP, "credit sale created after cutover qualifies", t.one(
            "SELECT verified FROM invoice_allocation_documents WHERE kind='sale' AND id=%s", [invoice]))
        cash_sale = t.sale(t.ensure_cash_sale_party(), serials[2:3], unit_price=80, item_name=item)
        t.check(GROUP, "cash sale is excluded", not t.one(
            "SELECT 1 FROM invoice_allocation_documents WHERE kind='sale' AND id=%s", [cash_sale]))
        payment = t.payment(vendor, 50)["payment_id"]
        incoming = t.contra(customer, bank, 50)["contra_id"]
        outgoing = t.contra(bank, vendor, 60)["contra_id"]
        before = books()
        request = args("receipt", receipt, "sale", old_invoice, 65)
        t.ok(GROUP, "cash receipt allocates part of an invoice", APPLY, request)
        t.ok(GROUP, "identical retry succeeds once", APPLY, request)
        t.err(GROUP, "request key cannot be reused with a different amount", APPLY,
              args("receipt", receipt, "sale", old_invoice, 10, key=request[-1]), contains="different allocation")
        t.ok(GROUP, "one voucher allocates to a second invoice", APPLY, args("receipt", receipt, "sale", invoice, 45))
        t.err(GROUP, "voucher cap uses total applied across invoices", APPLY,
              args("receipt", receipt, "sale", invoice, 66, "correction"), contains="voucher balance")
        t.err(GROUP, "document cap uses all vouchers", APPLY,
              args("contra", incoming, "sale", old_invoice, 36), contains="document balance")
        t.ok(GROUP, "bank Contra and receipt can settle the same invoice", APPLY,
             args("contra", incoming, "sale", old_invoice, 35))
        t.ok(GROUP, "cash payment can be allocated to a bill", APPLY, args("payment", payment, "purchase", bill, 50))
        t.ok(GROUP, "outgoing Contra can be allocated to a bill", APPLY, args("contra", outgoing, "purchase", bill, 60))
        t.err(GROUP, "wrong direction is rejected", APPLY,
              args("contra", incoming, "purchase", bill, 1), contains="same party")
        t.err(GROUP, "correction needs a reason", APPLY, args("receipt", receipt, "sale", invoice, 0), contains="reason")
        set_enabled(False)
        # An older build stops the removal too; its voucher stays stuck until the option is on again.
        removable = t.has_function("party_opening_account")
        t.err(GROUP, "disable blocks a smaller amount", APPLY,
              args("receipt", receipt, "sale", invoice, 44, "correction"), contains="disabled")
        t.err(GROUP, "disable blocks an amount that is no amount", APPLY,
              args("receipt", receipt, "sale", invoice, None, "correction"), contains="disabled")
        if removable:
            t.err(GROUP, "removing while disabled needs a reason as well", APPLY,
                  args("receipt", receipt, "sale", invoice, 0), contains="reason")
        else:
            t.err(GROUP, "disable also blocks manual unapplication", APPLY,
                  args("receipt", receipt, "sale", invoice, 0, "correction"), contains="disabled")
        t.check(GROUP, "disable preserves existing allocation", amount("receipt", receipt, invoice) == 45)
        if not removable:
            set_enabled(True)
        t.ok(GROUP, "a saved allocation can be removed while the option is off", APPLY,
             args("receipt", receipt, "sale", invoice, 0, "use for another invoice"))
        set_enabled(True)
        t.check(GROUP, "unapplication retains the earlier audit history", t.q(
            "SELECT old_amount, new_amount FROM invoice_allocation_history WHERE voucher_kind='receipt'"
            " AND voucher_id=%s AND document_id=%s ORDER BY id", [receipt, invoice]) == [(0, 45), (45, 0)])
        closed = "INSERT INTO period_closes (period_year, period_month) VALUES (%s, %s) ON CONFLICT DO NOTHING; "
        t.err(GROUP, "allocation rejects a closed period", closed + APPLY,
              [date.today().year, date.today().month, *args("receipt", receipt, "sale", invoice, 1)],
              contains="period is closed")
        t.check(GROUP, "allocation operations leave accounting and stock rows byte-equivalent", books() == before)
        if "protect_allocated_voucher" in (ROOT / "tenancy/sql/add_invoice_allocations.sql").read_text():
            check_lifecycle(t, customer, vendor, item, args, set_enabled)
    finally:
        set_enabled(before_enabled)
        t.exec("UPDATE invoice_allocation_settings SET sale_cutover_id=%s, purchase_cutover_id=%s", before_cutover)


def check_lifecycle(t, customer, vendor, item, args, set_enabled):
    from test_split_payments import post_together

    serials = t.serials("LIFEALLOC", 9)
    bill, _ = t.purchase(vendor, serials[:7], unit_price=60, item_name=item)
    invoice = t.sale(customer, serials[:2], unit_price=80, item_name=item)
    first = t.receipt(customer, 100)["receipt_id"]
    newest = t.receipt(customer, 60)["receipt_id"]
    t.exec(APPLY, args("receipt", first, "sale", invoice, 100))
    t.exec(APPLY, args("receipt", newest, "sale", invoice, 60))
    t.err(GROUP, "allocated voucher cannot be reduced below its applied amount",
          "UPDATE receipts SET amount=99 WHERE receipt_id=%s", [first], contains="Unapply")
    t.err(GROUP, "allocated voucher cannot be deleted", "SELECT delete_receipt(%s)", [first], contains="Unapply")
    t.err(GROUP, "allocated invoice cannot be deleted", "SELECT delete_sale(%s)", [invoice], contains="Unapply")
    t.ok(GROUP, "voucher note still saves", "UPDATE receipts SET description='Fixture note' WHERE receipt_id=%s", [first])
    t.ok(GROUP, "invoice note still saves", "UPDATE salesinvoices SET description='Fixture note' WHERE sales_invoice_id=%s", [invoice])
    set_enabled(False)
    return_id = t.ok(GROUP, "ordinary return can post on an allocated sale even while disabled",
                     "SELECT create_sale_return(%s,%s::jsonb,%s)", [customer, json.dumps(serials[:1]), t.user_id])
    t.check(GROUP, "return captures the exact source invoice and releases the newest allocation first", t.q(
        "SELECT voucher_id, amount FROM invoice_allocations WHERE document_kind='sale' AND document_id=%s",
        [invoice]) == [(first, 80)] and t.q(
        "SELECT document_id, amount FROM invoice_allocation_return_sources WHERE document_kind='sale' AND return_id=%s",
        [return_id]) == [(invoice, 80)])
    t.check(GROUP, "return release is audited against the original voucher", t.q(
        "SELECT old_amount, new_amount FROM invoice_allocation_history WHERE voucher_kind='receipt' AND voucher_id=%s ORDER BY id",
        [newest]) == [(0, 60), (60, 0)])
    t.err(GROUP, "application history is append-only",
          "DELETE FROM invoice_allocation_history WHERE voucher_kind='receipt' AND voucher_id=%s", [newest], contains="append-only")
    t.ok(GROUP, "reversing the return follows the existing stock workflow", "SELECT delete_sale_return(%s)", [return_id])
    t.check(GROUP, "reversing a return removes provenance and leaves the released money unapplied", t.q(
        "SELECT voucher_id, amount FROM invoice_allocations WHERE document_kind='sale' AND document_id=%s",
        [invoice]) == [(first, 80)] and not t.one(
        "SELECT 1 FROM invoice_allocation_return_sources WHERE document_kind='sale' AND return_id=%s", [return_id]))
    set_enabled(True)

    payment = t.payment(vendor, 420)["payment_id"]
    t.exec(APPLY, args("payment", payment, "purchase", bill, 420))
    purchase_return = t.purchase_return(vendor, serials[2:3])
    t.check(GROUP, "purchase return reduces the linked bill and releases the excess", t.q(
        "SELECT returned_amount, net_amount FROM invoice_allocation_documents WHERE kind='purchase' AND id=%s", [bill])
        == [(60, 360)] and t.one(
        "SELECT amount FROM invoice_allocations WHERE voucher_kind='payment' AND voucher_id=%s", [payment]) == 360)
    t.ok(GROUP, "legacy purchase-return edit retains correct allocation provenance",
         "SELECT update_purchase_return(%s,%s::jsonb,%s)", [purchase_return, json.dumps(serials[2:4]), t.user_id])
    t.check(GROUP, "purchase-return edit accounts for final lines only", t.q(
        "SELECT returned_amount, net_amount FROM invoice_allocation_documents WHERE kind='purchase' AND id=%s", [bill])
        == [(120, 300)] and t.one(
        "SELECT amount FROM invoice_allocations WHERE voucher_kind='payment' AND voucher_id=%s", [payment]) == 300)

    contested = t.sale(customer, serials[4:5], unit_price=100, item_name=item)
    source_a = t.receipt(customer, 100)["receipt_id"]
    source_b = t.receipt(customer, 100)["receipt_id"]
    results = post_together(t, APPLY, [args("receipt", source, "sale", contested, 75) for source in (source_a, source_b)])
    t.check(GROUP, "concurrent vouchers cannot overallocate an invoice",
            any("outstanding document balance" in str(result) for result in results) and t.one(
                "SELECT sum(amount) FROM invoice_allocations WHERE document_kind='sale' AND document_id=%s", [contested]) == 75)

    being_returned = t.sale(customer, serials[5:6], unit_price=100, item_name=item)
    race_sql = """
        SELECT CASE WHEN %s THEN create_sale_return(%s,%s::jsonb,%s)::text
               ELSE apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)::text END
    """
    common = [customer, json.dumps(serials[5:6]), t.user_id, *args("receipt", source_a, "sale", being_returned, 20)]
    outcomes = post_together(t, race_sql, [[True, *common], [False, *common]])
    t.check(GROUP, "concurrent return and allocation cannot leave an allocation against the returned value",
            any(isinstance(result, str) and result.isdigit() for result in outcomes)
            and t.one("SELECT net_amount FROM invoice_allocation_documents WHERE kind='sale' AND id=%s", [being_returned]) == 0
            and not t.one("SELECT 1 FROM invoice_allocations WHERE document_kind='sale' AND document_id=%s", [being_returned]))
    t.assert_tb(GROUP, "allocation and return lifecycle")


if __name__ == "__main__":
    if (ROOT / "tenancy/sql/add_invoice_allocations.sql").exists():
        raise SystemExit(standalone(run, GROUP))
    print("SKIP: the historical runtime predates invoice allocation.")
