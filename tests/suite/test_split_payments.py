#!/usr/bin/env python3
"""Posting and reconciliation for walk-in bank and split sales."""
import json
from decimal import Decimal
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

GROUP = "split payments"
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
    serials = t.serials("SPL", 4)
    t.purchase(vendor, serials, unit_price=120, item_name=item)
    destination = bank_key(t, bank)
    t.check(g, "bank picker returns a tenant-scoped destination", destination == f"{t.schema}:{t.party_id(bank)}")
    params = posting(t, item, serials[0], destination)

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
        t.ok(g, "split journal rebuild succeeds", "SELECT rebuild_sales_journal(%s)", [sale_id])
        t.check(g, "journal rebuild preserves the split", journal(t, sale_id) == expected)
        bank_only = posting(t, item, serials[1], destination, cash=0, transfer=150)
        bank_sale_id = t.ok(g, "bank-only checkout succeeds", POST, bank_only)
        t.check(g, "bank-only invoice has no cash leg",
                all(line[0] != "Cash" for line in journal(t, bank_sale_id)))
        t.assert_tb(g, "end of walk-in sale tests")
        t.no_empty_journals(g, "end of walk-in sale tests")
    finally:
        t.exec("UPDATE walk_in_payment_settings SET enabled=false")


def main():
    if not PAYMENT_PATCH.is_file():
        print("SKIP: the historical release image predates walk-in payments")
        return 0
    return standalone(run, GROUP)


if __name__ == "__main__":
    sys.exit(main())
