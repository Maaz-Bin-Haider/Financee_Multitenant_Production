#!/usr/bin/env python3
"""Invoice allocation behavior against real PostgreSQL tenant schemas."""

from datetime import date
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
        t.err(GROUP, "disable also blocks manual unapplication", APPLY,
              args("receipt", receipt, "sale", invoice, 0, "correction"), contains="disabled")
        t.check(GROUP, "disable preserves existing allocation", amount("receipt", receipt, invoice) == 45)
        set_enabled(True)
        t.ok(GROUP, "successful reopening preserves data and permits unapplication", APPLY,
             args("receipt", receipt, "sale", invoice, 0, "use for another invoice"))
        t.check(GROUP, "unapplication retains the earlier audit history", t.q(
            "SELECT old_amount, new_amount FROM invoice_allocation_history WHERE voucher_kind='receipt'"
            " AND voucher_id=%s AND document_id=%s ORDER BY id", [receipt, invoice]) == [(0, 45), (45, 0)])
        closed = "INSERT INTO period_closes (period_year, period_month) VALUES (%s, %s) ON CONFLICT DO NOTHING; "
        t.err(GROUP, "allocation rejects a closed period", closed + APPLY,
              [date.today().year, date.today().month, *args("receipt", receipt, "sale", invoice, 1)],
              contains="period is closed")
        t.check(GROUP, "allocation operations leave accounting and stock rows byte-equivalent", books() == before)
    finally:
        set_enabled(before_enabled)
        t.exec("UPDATE invoice_allocation_settings SET sale_cutover_id=%s, purchase_cutover_id=%s", before_cutover)


if __name__ == "__main__":
    if (ROOT / "tenancy/sql/add_invoice_allocations.sql").exists():
        raise SystemExit(standalone(run, GROUP))
    print("SKIP: the historical runtime predates invoice allocation.")
