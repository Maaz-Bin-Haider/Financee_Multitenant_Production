#!/usr/bin/env python3
"""Shipping entered on a purchase bill, against real PostgreSQL tenant schemas.

The plan's acceptance example B, three ways: paid from a bank account, from
Cash, and charged to the vendor. Then what a bill does to its own voucher when
it is edited or deleted, what everyone else is refused, and that the purchase
itself posts exactly what it posts without shipping. The second half sends the
purchase screen's own requests through the Django runtime.
"""

from decimal import Decimal
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "landed cost bill shipping"
SETTINGS = "SELECT set_landed_cost_settings(%s::jsonb, 'bill shipping test', 'disposable fixture')"
SAVE = "SELECT save_landed_cost_bill_shipping(%s, %s::jsonb, %s::jsonb, %s)"
RELEASE = "SELECT release_landed_cost_bill_shipping(%s, %s::jsonb, %s)"
UPDATE = "SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s)"
DATE = "2025-07-01"
D = Decimal
PAGE = "/purchase/purchasing/"
PER_REQUEST = re.compile(rb'(csrfmiddlewaretoken" value="|"(?:scope|token)":\s*"|nonce=")[^"]+')


def run(t):
    g = GROUP
    saved = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, "
                "paid_from_party_id FROM landed_cost_settings")
    # Only this module's own bills are cleaned up: shipping entered by anyone else stays exactly as it is.
    earlier = t.one("SELECT COALESCE(max(purchase_invoice_id), 0) FROM purchaseinvoices")
    untouched = "SELECT count(*), COALESCE(sum(posted), 0) FROM landed_cost_bill_shipping_state() WHERE purchase_invoice_id <= %s"
    before = t.q(untouched, [earlier])
    bills = []
    try:
        t.exec("DELETE FROM landed_cost_settings")
        exercise(t, bills)
        t.exec("DELETE FROM landed_cost_settings")
        requests(t)
    finally:
        t.exec("DELETE FROM landed_cost_settings")
        t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
               "paid_from_kind) SELECT true, true, party_id, 'cash' FROM parties WHERE party_type = 'Expense' "
               "ORDER BY party_id LIMIT 1")
        for bill in t.q("SELECT purchase_invoice_id FROM landed_cost_bill_shipping WHERE purchase_invoice_id > %s "
                        "ORDER BY 1", [earlier]):
            t.exec(RELEASE, [bill[0], None, t.user_id])
        left = t.one(
            "SELECT (SELECT count(*) FROM landed_cost_bill_shipping WHERE purchase_invoice_id > %s) "
            "+ (SELECT count(*) FROM landed_cost_charges WHERE purchase_invoice_id > %s) "
            "+ (SELECT count(*) FROM landed_cost_links l JOIN purchaseunits u USING (unit_id) "
            "   JOIN purchaseitems i USING (purchase_item_id) WHERE l.source = 'bill' AND i.purchase_invoice_id > %s)",
            [earlier, earlier, earlier])
        t.exec("DELETE FROM landed_cost_settings")
        if saved:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(saved[0]))
    t.check(g, "every bill's shipping can be released again, leaving no voucher, charge or link", left == 0, left)
    t.check(g, "shipping on bills this module did not make is untouched", t.q(untouched, [earlier]) == before,
            (before, t.q(untouched, [earlier])))
    t.assert_tb(g, "the bill shipping lifecycle")
    t.no_empty_journals(g, "bill shipping")


def exercise(t, bills):
    g = GROUP

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def items_of(lines):
        """lines: [(item, unit price, shipping per piece or None, serials)]"""
        return json.dumps([
            {"item_name": item, "qty": len(serials), "unit_price": price,
             "serials": [{"serial": serial, "comment": ""} for serial in serials],
             **({} if rate is None else {"shipping": rate})}
            for item, price, rate, serials in lines])

    def chosen(paid_from):
        return None if paid_from is None else json.dumps(paid_from)

    def buy(vendor, lines, paid_from=None, date=DATE, party_id=None):
        items = items_of(lines)
        bill = t.exec("SELECT create_purchase(%s,%s,%s::jsonb,%s)",
                      [party_id or t.party_id(vendor), date, items, t.user_id])
        bills.append(bill)
        return bill, t.call_json(SAVE, [bill, items, chosen(paid_from), t.user_id])

    def save(bill, lines, paid_from=None):
        return t.call_json(SAVE, [bill, items_of(lines), chosen(paid_from), t.user_id])

    def rewrite_sql(bill, vendor, lines, paid_from=None, date=DATE, then_save=True):
        """The purchase screen's edit in one transaction: release, rewrite the bill, save its shipping."""
        items = items_of(lines)
        steps, params = [RELEASE, UPDATE], [bill, items, t.user_id, bill, items, vendor, date, t.user_id]
        if then_save:
            steps.append(SAVE)
            params += [bill, items, chosen(paid_from), t.user_id]
        return "; ".join(steps), params

    def rewrite(bill, vendor, lines, paid_from=None, date=DATE):
        return t.call_json(*rewrite_sql(bill, vendor, lines, paid_from, date))

    def refused(sql, params):
        """The first line of the error a committed call raises, or None when it goes through."""
        try:
            t.exec(sql, params)
        except Exception as exc:
            t._rollback()
            return str(exc).splitlines()[0]
        return None

    def state(bill):
        rows = t.q("SELECT voucher_kind, voucher_id, reference_no, posted_on::text, bill_date::text, posted, linked, "
                   "in_step FROM landed_cost_bill_shipping_state(%s)", [bill])
        return rows[0] if rows else None

    def links(bill):
        return t.q("SELECT u.serial_number, l.amount, l.source FROM landed_cost_links l "
                   "JOIN purchaseunits u USING (unit_id) JOIN purchaseitems i USING (purchase_item_id) "
                   "WHERE i.purchase_invoice_id = %s AND l.source = 'bill' ORDER BY u.serial_number", [bill])

    def cost(serial):
        return tuple(t.q("SELECT c.purchase_cost, c.expenses, c.final_cost FROM purchaseunits u, "
                         "landed_cost_unit_cost(u.unit_id) c WHERE u.serial_number = %s", [serial])[0])

    def owed(party):
        """What the books say the company owes this party (negative: the party owes or holds money)."""
        return t.one("SELECT COALESCE(sum(credit - debit), 0) FROM journallines WHERE party_id = %s",
                     [t.party_id(party)])

    def spent(party):
        return t.one("SELECT COALESCE(sum(debit - credit), 0) FROM journallines WHERE party_id = %s",
                     [t.party_id(party)])

    def cash():
        return t.one("SELECT COALESCE(sum(l.debit - l.credit), 0) FROM journallines l "
                     "JOIN chartofaccounts a USING (account_id) WHERE a.account_name = 'Cash'")

    def journal(journal_id):
        return t.q("SELECT a.account_name, l.party_id, l.debit, l.credit FROM journallines l "
                   "JOIN chartofaccounts a USING (account_id) WHERE l.journal_id = %s ORDER BY l.debit DESC, 1",
                   [journal_id])

    def purchase_journal(bill):
        return [row[2:] + (row[0],) for row in journal(t.one(
            "SELECT journal_id FROM purchaseinvoices WHERE purchase_invoice_id = %s", [bill]))]

    def bill_row(bill):
        return t.q("SELECT vendor_id, invoice_date::text, total_amount FROM purchaseinvoices "
                   "WHERE purchase_invoice_id = %s", [bill])[0]

    def books():
        return t.q("SELECT (SELECT count(*) FROM journalentries), (SELECT max(journal_id) FROM journalentries), "
                   "(SELECT COALESCE(sum(debit), 0) FROM journallines), (SELECT count(*) FROM payments), "
                   "(SELECT count(*) FROM contra_entries), (SELECT count(*) FROM landed_cost_charges), "
                   "(SELECT count(*) FROM landed_cost_links), (SELECT count(*) FROM landed_cost_link_history), "
                   "(SELECT count(*) FROM stockmovements)")

    shipping, other_shipping = t.add_party("Expense"), t.add_party("Expense")
    vendor, second_vendor, carrier = t.add_party("Vendor"), t.add_party("Vendor"), t.add_party("Vendor")
    bank, second_bank, customer = t.add_party("Both"), t.add_party("Both"), t.add_party("Customer")
    vendor_bank = t.add_party("Vendor")
    for name in (bank, second_bank, vendor_bank):
        t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(name)])
    item, other_item = t.add_item(), t.add_item()
    username = t.one("SELECT username FROM auth_user WHERE id = %s", [t.user_id])

    # ── switched off ──────────────────────────────────────────────────────
    plain_serials = t.serials("SHO", 5)
    plain, nothing = buy(vendor, [(item, 1000, None, plain_serials)])
    t.check(g, "with the option off a bill without shipping saves nothing",
            nothing == {"changed": False, "touched": [], "saved": None} and state(plain) is None, nothing)
    t.err(g, "with the option off a shipping amount is refused, never dropped", SAVE,
          [plain, items_of([(item, 1000, "100", plain_serials)]), None, t.user_id], contains="switched off")
    page = t.call_json("SELECT landed_cost_bill_shipping_json(%s)", [plain])
    t.check(g, "the purchase screen reads that shipping is off", page["enabled"] is False and page["saved"] is None,
            page)

    settings(attach_enabled=True, bill_shipping_enabled=True, shipping_party=shipping, paid_from_party=bank)
    page = t.call_json("SELECT landed_cost_bill_shipping_json(NULL)")
    t.check(g, "switched on, the screen reads the shipping account, the default payer and the usable banks",
            page["enabled"] is True and page["shipping_party"] == shipping
            and page["default"] == {"kind": "party", "party": bank}
            and bank in page["banks"] and second_bank in page["banks"] and vendor_bank not in page["banks"], page)

    # ── acceptance example B, paid from the default bank account ─────────
    phones = t.serials("SHB", 5)
    before_bank, before_vendor = owed(bank), owed(vendor)
    bill, result = buy(vendor, [(item, 1000, "100", phones)])
    contra = result["saved"]["voucher"]["id"] if result["saved"] else None
    t.check(g, "example B: five phones at 100 a piece post 500 as one contra entry from the bank",
            result["changed"] is True and result["touched"] == ["contra"]
            and D(str(result["saved"]["total"])) == D("500.00")
            and result["saved"]["voucher"]["kind"] == "contra"
            and result["saved"]["paid_from"] == {"kind": "party", "party": bank}
            and result["saved"]["shipping_party"] == shipping, result)
    t.check(g, "example B: the bill total and what the vendor is owed stay 5,000",
            bill_row(bill)[2] == D("5000.00") and owed(vendor) - before_vendor == D("5000.00"),
            (bill_row(bill), owed(vendor) - before_vendor))
    t.check(g, "example B: the purchase journal is the journal of the same bill without shipping",
            purchase_journal(bill) == purchase_journal(plain), (purchase_journal(bill), purchase_journal(plain)))
    voucher = t.q("SELECT from_party_id, to_party_id, amount, contra_date::text, description, created_by, journal_id "
                  "FROM contra_entries WHERE contra_id = %s", [contra])[0]
    t.check(g, "example B: the voucher is dated the bill date, says which bill, and posts shipping against the bank",
            voucher[:6] == (t.party_id(bank), t.party_id(shipping), D("500.0000"), DATE,
                            f"Shipping on purchase bill #{bill}", t.user_id)
            and [row[2:] for row in journal(voucher[6])] == [(D("500.00"), D("0.00")), (D("0.00"), D("500.00"))]
            and spent(shipping) == D("500.00") and owed(bank) - before_bank == D("500.00"), (voucher, spent(shipping)))
    t.check(g, "example B: each serial carries 1,000 purchase cost, 100 shipping, 1,100 final cost",
            all(cost(serial) == (D("1000.00"), D("100.00"), D("1100.00")) for serial in phones)
            and links(bill) == [(serial, D("100.00"), "bill") for serial in sorted(phones)], links(bill))
    t.check(g, "example B: the voucher posted exactly what the serials carry",
            state(bill) == ("contra", contra, voucher and state(bill)[2], DATE, DATE, D("500.00"), D("500.00"), True),
            state(bill))
    reopened = t.call_json("SELECT landed_cost_bill_shipping_json(%s)", [bill])["saved"]
    t.check(g, "a reopened bill reads each serial's rate, who paid and the voucher",
            {key: D(str(value)) for key, value in reopened["rates"].items()} == dict.fromkeys(phones, D("100.00"))
            and reopened["voucher"] == {"kind": "contra", "id": contra, "reference_no": state(bill)[2]}, reopened)

    snapshot = books()
    again = save(bill, [(item, 1000, "100", phones)])
    t.check(g, "saving the same bill again changes nothing: no journal, voucher, link or history row moves",
            again["changed"] is False and again["touched"] == [] and books() == snapshot, (again, books(), snapshot))
    same_rewrite = rewrite(bill, vendor, [(item, 1000, "100.00", phones)])
    t.check(g, "rewriting the bill with the same lines leaves its shipping voucher alone",
            same_rewrite["changed"] is False and state(bill)[1] == contra and state(bill)[5] == D("500.00"),
            same_rewrite)

    # ── edits follow the bill ─────────────────────────────────────────────
    fewer = rewrite(bill, vendor, [(item, 1000, "100", phones[:4])])
    t.check(g, "removing one serial makes the same voucher 400 and the bill 4,000",
            fewer["touched"] == ["contra"] and state(bill)[1] == contra and state(bill)[5:] == (D("400.00"), D("400.00"), True)
            and bill_row(bill)[2] == D("4000.00") and len(links(bill)) == 4
            and t.one("SELECT count(*) FROM purchaseunits WHERE serial_number = %s", [phones[4]]) == 0, state(bill))
    higher = save(bill, [(item, 1000, "120", phones[:4])])
    t.check(g, "changing the rate to 120 makes it 480, and only the shipping moves",
            higher["changed"] is True and state(bill)[5:] == (D("480.00"), D("480.00"), True)
            and cost(phones[0]) == (D("1000.00"), D("120.00"), D("1120.00")) and bill_row(bill)[2] == D("4000.00"),
            state(bill))
    added = t.serials("SHB", 2)
    grown = rewrite(bill, vendor, [(item, 1000, "120", phones[:4]), (other_item, 2000, "50", added)])
    t.check(g, "a second line with its own rate adds its serials at that rate",
            state(bill)[5:] == (D("580.00"), D("580.00"), True) and cost(added[0]) == (D("2000.00"), D("50.00"), D("2050.00"))
            and D(str(grown["saved"]["total"])) == D("580.00"), state(bill))
    moved = rewrite(bill, vendor, [(item, 1000, "120", phones[:4]), (other_item, 2000, "", added)], date="2025-07-09")
    t.check(g, "clearing one line's rate releases its serials, and a new bill date moves the voucher's date",
            state(bill)[3:] == ("2025-07-09", "2025-07-09", D("480.00"), D("480.00"), True)
            and cost(added[0]) == (D("2000.00"), D("0"), D("2000.00")) and moved["touched"] == ["contra"], state(bill))
    typo = t.serials("SHB", 1)[0]
    rewrite(bill, vendor, [(item, 1000, "120", phones[:3] + [typo]), (other_item, 2000, "", added)], date="2025-07-09")
    t.check(g, "a corrected serial takes its line's rate and the voucher stays the same amount",
            state(bill)[1] == contra and state(bill)[5:] == (D("480.00"), D("480.00"), True)
            and cost(typo) == (D("1000.00"), D("120.00"), D("1120.00")), state(bill))
    history = t.q("SELECT old_amount, new_amount, reason, target_reference, source, actor_id FROM landed_cost_link_history "
                  "WHERE voucher_kind = 'contra' AND voucher_id = %s ORDER BY id", [contra])
    t.check(g, "each change of a bill's shipping is recorded with who made it",
            [row[:3] for row in history][:3] == [
                (D("0.00"), D("500.00"), "Shipping entered on the bill"),
                (D("500.00"), D("400.00"), "Shipping changed on the bill"),
                (D("400.00"), D("480.00"), "Shipping changed on the bill")]
            and all(row[3:] == (f"Purchase bill {bill}", "bill", t.user_id) for row in history), history)

    # ── nobody else changes a bill's voucher ──────────────────────────────
    reference = state(bill)[2]
    for name, sql, params in (
            ("the Contra screen cannot change a bill's shipping voucher", "SELECT update_contra(%s, %s::jsonb)",
             [contra, json.dumps({"amount": 10})]),
            ("the Contra screen cannot move its date either", "SELECT update_contra(%s, %s::jsonb)",
             [contra, json.dumps({"contra_date": "2025-08-01"})]),
            ("the Contra screen cannot delete it", "SELECT delete_contra(%s)", [contra])):
        t.err(g, name, sql, params, contains=f"Contra entry {reference} is the shipping on purchase bill {bill}")
    t.err(g, "a bill's shipping voucher cannot be attached to other stock by hand",
          "SELECT save_landed_cost_links('contra', %s, %s::jsonb, %s, '', gen_random_uuid())",
          [contra, json.dumps([{"target": "bill", "id": plain, "amount": "1"}]), t.user_id],
          contains="shipping on a purchase bill")
    t.err(g, "a serial that carries bill shipping cannot be removed behind the bill's back", UPDATE,
          [bill, items_of([(item, 1000, None, phones[:3])]), vendor, "2025-07-09", t.user_id],
          contains="carries shipping entered on its purchase bill")
    t.err(g, "a bill with shipping cannot be deleted behind its back", "SELECT delete_purchase(%s)", [bill],
          contains="carries shipping entered on its purchase bill")
    sql, params = rewrite_sql(bill, vendor, [(item, 1000, "120", phones[:2]), (other_item, 2000, "", added)],
                              date="2025-07-09", then_save=False)
    message = refused(sql, params)
    t.check(g, "a rewrite that lets go of serials but does not save the shipping again cannot commit",
            message is not None and "does not match its voucher" in message
            and state(bill)[5:] == (D("480.00"), D("480.00"), True) and len(links(bill)) == 4, message)

    # ── "Paid from": Cash, and a change of account ────────────────────────
    cash_before, journals_before = cash(), t.one("SELECT count(*) FROM journalentries")
    switched = save(bill, [(item, 1000, "120", phones[:3] + [typo]), (other_item, 2000, "", added)], {"kind": "cash"})
    payment = switched["saved"]["voucher"]["id"]
    t.check(g, "choosing Cash replaces the contra entry with a payment in one step",
            switched["touched"] == ["contra", "payment"] and switched["saved"]["voucher"]["kind"] == "payment"
            and switched["saved"]["paid_from"] == {"kind": "cash", "party": None}
            and t.one("SELECT count(*) FROM contra_entries WHERE contra_id = %s", [contra]) == 0
            and owed(bank) == before_bank and cash_before - cash() == D("480.00")
            and t.one("SELECT count(*) FROM journalentries") == journals_before
            and state(bill)[:2] == ("payment", payment) and state(bill)[5:] == (D("480.00"), D("480.00"), True),
            (switched, state(bill)))
    paid = t.q("SELECT party_id, amount, method, payment_date::text, description FROM payments WHERE payment_id = %s",
               [payment])[0]
    t.check(g, "the payment is a Cash payment to the shipping account, dated the bill date",
            paid == (t.party_id(shipping), D("480.0000"), "Cash", "2025-07-09", f"Shipping on purchase bill #{bill}"),
            paid)
    payment_reference = state(bill)[2]
    t.err(g, "the Payment screen cannot change a bill's shipping voucher", "SELECT update_payment(%s, %s::jsonb)",
          [payment, json.dumps({"amount": 10})],
          contains=f"Payment {payment_reference} is the shipping on purchase bill {bill}")
    t.err(g, "the Payment screen cannot delete it", "SELECT delete_payment(%s)", [payment],
          contains=f"Payment {payment_reference} is the shipping on purchase bill {bill}")
    kept = save(bill, [(item, 1000, "120", phones[:3] + [typo]), (other_item, 2000, "", added)])
    t.check(g, "a save that does not say who pays keeps the bill's choice",
            kept["changed"] is False and state(bill)[:2] == ("payment", payment), kept)

    # ── acceptance example B again: Cash from the start ───────────────────
    cash_phones = t.serials("SHC", 5)
    cash_before, shipping_before = cash(), spent(shipping)
    cash_bill, cash_result = buy(vendor, [(item, 1000, 100, cash_phones)], {"kind": "cash"})
    t.check(g, "example B from Cash: 500 leaves Cash for the shipping account and each serial costs 1,100",
            cash_result["touched"] == ["payment"] and cash_before - cash() == D("500.00")
            and spent(shipping) - shipping_before == D("500.00")
            and all(cost(serial) == (D("1000.00"), D("100.00"), D("1100.00")) for serial in cash_phones)
            and purchase_journal(cash_bill) == purchase_journal(plain), (cash_result, cost(cash_phones[0])))

    # ── acceptance example B once more: charged to the vendor ─────────────
    charged_phones = t.serials("SHV", 5)
    vendor_before, shipping_before, cash_before = owed(vendor), spent(shipping), cash()
    charged_bill, charged = buy(vendor, [(item, 1000, "100", charged_phones)], {"kind": "vendor"})
    charge = charged["saved"]["voucher"]["id"]
    charge_row = t.q("SELECT party_id, expense_party_id, amount, charge_date::text, description, reference_no, "
                     "journal_id, created_by FROM landed_cost_charges WHERE charge_id = %s", [charge])[0]
    t.check(g, "example B charged to the vendor: the vendor is owed the bill total plus the shipping, 5,500",
            charged["touched"] == ["charge"] and charged["saved"]["paid_from"] == {"kind": "vendor", "party": vendor}
            and owed(vendor) - vendor_before == D("5500.00") and spent(shipping) - shipping_before == D("500.00")
            and cash() == cash_before and bill_row(charged_bill)[2] == D("5000.00"), (charged, owed(vendor) - vendor_before))
    payable = t.one("SELECT a.account_name FROM parties p JOIN chartofaccounts a ON a.account_id = p.ap_account_id "
                    "WHERE p.party_id = %s", [t.party_id(vendor)])
    t.check(g, "the shipping charge has its own reference and one balanced entry: shipping expense against the vendor",
            charge_row[:5] == (t.party_id(vendor), t.party_id(shipping), D("500.00"), DATE,
                               f"Shipping on purchase bill #{charged_bill}")
            and charge_row[5].startswith("SHP-") and charge_row[7] == t.user_id
            and [(row[0], row[1], row[2], row[3]) for row in journal(charge_row[6])] == [
                (t.one("SELECT a.account_name FROM parties p JOIN chartofaccounts a ON a.account_id = p.ap_account_id "
                       "WHERE p.party_id = %s", [t.party_id(shipping)]), t.party_id(shipping), D("500.00"), D("0.00")),
                (payable, t.party_id(vendor), D("0.00"), D("500.00"))]
            and purchase_journal(charged_bill) == purchase_journal(plain), (charge_row, journal(charge_row[6])))
    ledger = t.q("SELECT description, debit, credit, created_by FROM landed_cost_detailed_ledger(%s, %s, %s) "
                 "WHERE journal_id = %s", [vendor, "2025-01-01", "2025-12-31", charge_row[6]])
    t.check(g, "the vendor's ledger shows the shipping as its own line, saved by the user who entered it",
            ledger == [(f"Shipping on purchase bill #{charged_bill}", D("0.00"), D("500.00"), username)], ledger)
    shipping_before, vendor_before = spent(shipping), owed(vendor)
    t.payment(vendor, 5500)
    t.check(g, "paying the vendor later is an ordinary payment and posts no second expense",
            spent(shipping) == shipping_before and vendor_before - owed(vendor) == D("5500.00"),
            (spent(shipping), shipping_before))
    serial_view = t.call_json("SELECT landed_cost_serial_json(%s)", [charged_phones[0]])
    bill_view = t.call_json("SELECT landed_cost_bill_cost_json(%s)", [charged_bill])
    t.check(g, "the Serial Ledger and the bill show the shipping as entered on the bill, one line for its voucher",
            [(e["voucher_kind"], e["reference_no"], e["source"], D(str(e["amount"]))) for e in serial_view["expenses"]]
            == [("charge", charge_row[5], "bill", D("100.00"))] and D(str(serial_view["final_cost"])) == D("1100.00")
            and [(e["voucher_kind"], e["source"], e["target"], D(str(e["amount"]))) for e in bill_view["expenses"]]
            == [("charge", "bill", "bill", D("500.00"))] and D(str(bill_view["final_total"])) == D("5500.00"),
            (serial_view["expenses"], bill_view["expenses"]))
    report = t.call_json("SELECT landed_cost_report_json(%s, %s, NULL, NULL, %s)", [DATE, DATE, charged_bill])
    t.check(g, "the Linked Expenses report lists the charge as fully attached to its bill",
            [(row["kind"], row["reference_no"], row["paid_from"], row["status"], row["source"], row["targets"],
              D(str(row["amount"])), D(str(row["attached"]))) for row in report["rows"]]
            == [("charge", charge_row[5], vendor, "attached", "bill", 1, D("500.00"), D("500.00"))]
            and report["rows"][0]["shown"][0]["bill_id"] == charged_bill
            and D(str(report["rows"][0]["shown"][0]["amount"])) == D("500.00"), report["rows"])

    # A vendor who also buys from the company (type Both) is owed the shipping on its payable side.
    both_vendor, both_phones = t.add_party("Both"), t.serials("SHO", 2)
    both_bill, both = buy(both_vendor, [(item, 1000, "100", both_phones)], {"kind": "vendor"})
    both_journal = t.one("SELECT journal_id FROM landed_cost_charges WHERE charge_id = %s", [both["saved"]["voucher"]["id"]])
    both_payable = t.one("SELECT a.account_name FROM parties p JOIN chartofaccounts a ON a.account_id = p.ap_account_id "
                         "WHERE p.party_id = %s", [t.party_id(both_vendor)])
    t.check(g, "a vendor of type Both is owed the bill plus the shipping, posted to its payable account",
            both["saved"]["paid_from"] == {"kind": "vendor", "party": both_vendor} and owed(both_vendor) == D("2200.00")
            and [row[0] for row in journal(both_journal) if row[1] == t.party_id(both_vendor)] == [both_payable]
            and state(both_bill)[5:] == (D("200.00"), D("200.00"), True)
            and all(cost(serial) == (D("1000.00"), D("100.00"), D("1100.00")) for serial in both_phones),
            (both, journal(both_journal)))

    # ── the vendor changes; another party paid the carrier ────────────────
    first_vendor, second_before = owed(vendor), owed(second_vendor)
    followed = rewrite(charged_bill, second_vendor, [(item, 1000, "100", charged_phones)], {"kind": "vendor"})
    t.check(g, "moving the bill to another vendor moves a charge made to the vendor with it",
            followed["touched"] == ["charge"] and followed["saved"]["paid_from"] == {"kind": "vendor", "party": second_vendor}
            and first_vendor - owed(vendor) == D("5500.00") and owed(second_vendor) - second_before == D("5500.00")
            and t.one("SELECT count(*) FROM landed_cost_charges WHERE charge_id = %s", [charge]) == 0, followed)
    carrier_before, second_before = owed(carrier), owed(second_vendor)
    third = save(charged_bill, [(item, 1000, "100", charged_phones)], {"kind": "party", "party": carrier.lower()})
    t.check(g, "any other party can be owed the shipping, and the vendor is then owed the bill only",
            third["saved"]["paid_from"] == {"kind": "party", "party": carrier} and third["saved"]["voucher"]["kind"] == "charge"
            and owed(carrier) - carrier_before == D("500.00") and second_before - owed(second_vendor) == D("500.00"),
            third)
    owing = save(charged_bill, [(item, 1000, "100", charged_phones)], {"kind": "party", "party": customer})
    t.check(g, "a customer who paid the carrier is owed it too: the charge lowers what the customer owes",
            owing["saved"]["voucher"]["kind"] == "charge" and owed(customer) == D("500.00")
            and owed(carrier) == carrier_before, owing)
    banked = save(charged_bill, [(item, 1000, "100", charged_phones)], {"kind": "party", "party": second_bank})
    t.check(g, "a bank account named in the party search is paid by contra entry",
            banked["touched"] == ["charge", "contra"] and owed(customer) == D("0.00")
            and owed(second_bank) == D("500.00") and state(charged_bill)[5:] == (D("500.00"), D("500.00"), True), banked)

    # ── the account a bill's shipping posts to ────────────────────────────
    settings(shipping_party=other_shipping, paid_from_kind="cash")
    first_account, new_account = spent(shipping), spent(other_shipping)
    save(charged_bill, [(item, 1000, "110", charged_phones)])
    later_phones = t.serials("SHL", 2)
    later_bill, later = buy(vendor, [(item, 1000, "10", later_phones)])
    t.check(g, "a bill keeps the shipping account it first posted to; a new bill takes the new default and payer",
            spent(shipping) - first_account == D("50.00") and spent(other_shipping) - new_account == D("20.00")
            and later["saved"]["shipping_party"] == other_shipping and later["saved"]["paid_from"]["kind"] == "cash",
            (spent(shipping) - first_account, later))

    # ── hand-attached expenses stay as they are ───────────────────────────
    by_hand = t.payment(other_shipping, 200)["payment_id"]
    t.call_json("SELECT save_landed_cost_links('payment', %s, %s::jsonb, %s, '', gen_random_uuid())",
                [by_hand, json.dumps([{"target": "bill", "id": later_bill, "amount": "200"}]), t.user_id])
    save(later_bill, [(item, 1000, "25", later_phones)])
    manual = t.q("SELECT amount, source FROM landed_cost_links WHERE payment_id = %s", [by_hand])
    t.check(g, "an expense attached by hand to the same bill is untouched by a bill save, and both count once",
            manual == [(D("200.00"), "manual")] and cost(later_phones[0]) == (D("1000.00"), D("125.00"), D("1125.00")),
            (manual, cost(later_phones[0])))
    t.err(g, "a bill with a hand-attached expense still cannot be deleted until that link is removed",
          "; ".join([RELEASE, "SELECT delete_purchase(%s)"]), [later_bill, None, t.user_id, later_bill],
          contains="has expenses attached")
    t.check(g, "and the refused delete left the bill's shipping in place",
            state(later_bill)[5:] == (D("50.00"), D("50.00"), True), state(later_bill))

    # ── what is refused ───────────────────────────────────────────────────
    cash_party = t.one("SELECT get_cash_party_id('purchase')")
    counter_serials = t.serials("SHX", 1)
    counter, _ = buy(None, [(item, 1000, None, counter_serials)], party_id=cash_party)
    for name, rate, paid_from, message in (
            ("a negative shipping amount", "-5", None, "zero or more"),
            ("a shipping amount with three decimals", "1.234", None, "zero or more"),
            ("a shipping amount that is not a number", "abc", None, "zero or more"),
            ("an expense account as the payer", "5", {"kind": "party", "party": other_shipping}, "expense account cannot pay"),
            ("a bank account that cannot pay a contra entry", "5", {"kind": "party", "party": vendor_bank}, "paying side"),
            ("a payer that does not exist", "5", {"kind": "party", "party": "NO SUCH PARTY"}, "existing account"),
            ("a named party without a name", "5", {"kind": "party"}, "Choose Cash"),
            ("an unknown kind of payer", "5", {"kind": "bank"}, "Choose Cash"),
            ("the cash purchase party as the payer of a cash purchase", "5", {"kind": "vendor"}, "Choose Cash instead")):
        t.err(g, f"{name} is refused", SAVE, [counter, items_of([(item, 1000, rate, counter_serials)]),
                                             chosen(paid_from), t.user_id], contains=message)
    t.check(g, "and none of those refusals left anything behind", state(counter) is None, state(counter))
    counter_cash = save(counter, [(item, 1000, "5", counter_serials)], {"kind": "cash"})
    t.check(g, "shipping on a cash purchase is paid from Cash", counter_cash["saved"]["voucher"]["kind"] == "payment",
            counter_cash)
    t.err(g, "lines that name a serial which is not on the bill are refused", SAVE,
          [counter, items_of([(item, 1000, "5", [])]), None, t.user_id], contains="have changed")
    t.err(g, "a bill that does not exist is refused", SAVE, [2147483600, "[]", None, t.user_id], contains="was not found")

    # ── clearing and deleting ─────────────────────────────────────────────
    cleared = save(counter, [(item, 1000, "0", counter_serials)])
    t.check(g, "clearing the shipping removes the voucher, the links and the bill's record",
            cleared == {"changed": True, "touched": ["payment"], "saved": None} and state(counter) is None
            and links(counter) == [] and cost(counter_serials[0]) == (D("1000.00"), D("0"), D("1000.00")), cleared)
    journals, vouchers = t.one("SELECT count(*) FROM journalentries"), t.one("SELECT count(*) FROM payments")
    gone = t.call_json("; ".join([RELEASE, "SELECT delete_purchase(%s)", "SELECT landed_cost_status_json()"]),
                       [cash_bill, None, t.user_id, cash_bill])
    t.check(g, "deleting a bill deletes its shipping voucher with it, in one transaction",
            t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = %s", [cash_bill]) == 0
            and t.one("SELECT count(*) FROM payments") == vouchers - 1
            and t.one("SELECT count(*) FROM journalentries") == journals - 2 and state(cash_bill) is None
            and gone["bill_shipping_out_of_step"] == 0, gone)

    # ── switched off again ────────────────────────────────────────────────
    status = t.call_json("SELECT landed_cost_status_json()")
    t.check(g, "the status counts the bills with shipping and finds every one in step with its voucher",
            status["bills_with_shipping"] == t.one("SELECT count(*) FROM landed_cost_bill_shipping")
            and status["bill_shipping_out_of_step"] == 0 and status["safeguards_installed"] is True
            and D(str(status["bill_shipping_total"])) == t.one(
                "SELECT COALESCE(sum(amount), 0) FROM landed_cost_links WHERE source = 'bill'")
            and status["vouchers_no_longer_expenses"] == 0 and status["vouchers_over_attached"] == 0, status)
    settings(bill_shipping_enabled=False)
    removable = t.has_function("party_opening_account")  # an older build keeps the whole bill until it is on again
    for name, sql, params, message in (
            ("changing a bill's shipping", SAVE,
             [bill, items_of([(item, 1000, "1", phones[:3] + [typo]), (other_item, 2000, "", added)]), None, t.user_id],
             "switched off"),
            ("releasing the shipping of a bill's leaving serials", RELEASE,
             [bill, items_of([(item, 1000, None, phones[:3]), (other_item, 2000, None, added)]), t.user_id], "switched off"),
            *([] if removable else [("releasing a bill's shipping", RELEASE, [bill, None, t.user_id], "switched off")]),
            ("deleting a bill without releasing its shipping", "SELECT delete_purchase(%s)", [bill],
             "carries shipping entered on its purchase bill"),
            ("removing a serial that carries shipping", UPDATE,
             [bill, items_of([(item, 1000, None, phones[:3]), (other_item, 2000, None, added)]), vendor, "2025-07-09",
              t.user_id], "carries shipping entered on its purchase bill")):
        t.err(g, f"switched off, {name} is paused", sql, params, contains=message)
    t.check(g, "switched off, what was entered stays readable and in step",
            state(bill)[5:] == (D("480.00"), D("480.00"), True)
            and t.call_json("SELECT landed_cost_bill_shipping_json(%s)", [bill])["saved"]["voucher"]["id"] == payment
            and cost(typo) == (D("1000.00"), D("120.00"), D("1120.00")), state(bill))
    settings(bill_shipping_enabled=True)


def requests(t):
    """The purchase screen's own requests: what is saved, who may save it, and what a refusal leaves behind."""
    from django.conf import settings as django_settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    Company.objects.filter(pk=company.pk).update(disabled_features=[], is_suspended=False)
    host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(*codenames, superuser=False):
        user = get_user_model().objects.create(username=f"landed_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    def settings(**changes):
        return t.call_json(SETTINGS, [json.dumps(changes)])

    def lines(*rows):
        """rows: (item, unit price, shipping per piece or None for a line that sends none, serials)"""
        return [{"item_name": item, "qty": len(serials), "unit_price": price,
                 "serials": [{"serial": serial, "comment": "All Ok"} for serial in serials],
                 **({} if rate is None else {"shipping": rate})} for item, price, rate, serials in rows]

    def body(vendor, items, paid_from="unsent", bill=None, action="submit", kind="credit", date=DATE):
        payload = {"party_name": vendor, "purchase_date": date, "items": items, "action": action,
                   "description": "", "purchase_type": kind}
        if paid_from != "unsent":
            payload["shipping"] = {"paid_from": paid_from}
        if bill:
            payload["purchase_id"] = bill
        return payload

    def send(session, payload, file=None):
        if file is None:
            response = session.post(PAGE, json.dumps(payload), content_type="application/json")
        else:
            response = session.post(PAGE, data={"payload": json.dumps(payload), "attachment_pdf": file})
        return response.json()

    def last_bill():
        return t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices")

    def bill_of(serial):
        return t.one("SELECT i.purchase_invoice_id FROM purchaseunits u JOIN purchaseitems i USING (purchase_item_id) "
                     "WHERE u.serial_number = %s", [serial])

    def state(bill):
        rows = t.q("SELECT voucher_kind, voucher_id, reference_no, posted, linked, in_step "
                   "FROM landed_cost_bill_shipping_state(%s)", [bill])
        return rows[0] if rows else None

    def bill_journal(bill):
        return t.one("SELECT journal_id FROM purchaseinvoices WHERE purchase_invoice_id = %s", [bill])

    def pieces(bill):
        return t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems i USING (purchase_item_id) "
                     "WHERE i.purchase_invoice_id = %s", [bill])

    def page_data(session):
        page = session.get(PAGE).content
        found = re.search(rb'<script id="bill-shipping-data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(found.group(1)) if found else None

    def without_block(page):
        start = page.find(b'<section class="bill-shipping"')
        if start >= 0:
            end = page.index(b"</script>\n", page.index(b"js/landed_cost_purchase", start)) + len(b"</script>\n")
            page = page[:start] + page[end:]
        return PER_REQUEST.sub(rb"\1", page)

    def saved(session, bill):
        return session.get(f"/landed-cost/lookup/bill-shipping/{bill}/")

    try:
        purchase_rights = ("view_purchase", "create_purchase", "update_purchase", "delete_purchase")
        manager = member(superuser=True)
        buyer = member(*purchase_rights)
        cashier = member(*purchase_rights, "view_payment", "create_payment")
        shipping, vendor, other_vendor = t.add_party("Expense"), t.add_party("Vendor"), t.add_party("Vendor")
        bank = t.add_party("Both")
        t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
        item = t.add_item()

        # ── switched off: the purchase screen is the screen it was ──────────
        settings(attach_enabled=True, shipping_party=shipping, paid_from_party=bank)
        off_page = manager.get(PAGE).content
        off_serials = t.serials("SRO", 2)
        made = send(manager, body(vendor, lines((item, 1000, None, off_serials))))
        off_bill = bill_of(off_serials[0])
        t.check(g, "switched off, the purchase page carries no shipping field and a purchase saves as before",
                b"bill-shipping" not in off_page and b"landed_cost_purchase" not in off_page
                and made == {"success": True, "message": "Purchase Successfull"} and state(off_bill) is None, made)
        stale = send(manager, body(vendor, lines((item, 1000, "50", t.serials("SRO", 1))), {"kind": "cash"}))
        t.check(g, "switched off, a page left open that still sends a shipping amount is refused, not saved without it",
                stale.get("success") is False and "switched off" in stale.get("message", "")
                and last_bill() == off_bill, stale)
        t.check(g, "switched off, the saved shipping of a bill cannot be looked up",
                saved(manager, off_bill).status_code == 403)

        # ── switched on ───────────────────────────────────────────────────
        settings(bill_shipping_enabled=True)
        on_page = manager.get(PAGE).content
        t.check(g, "switched on, the page is the same page with the shipping block added in one place",
                b'<section class="bill-shipping"' in on_page and without_block(on_page) == PER_REQUEST.sub(rb"\1", off_page))
        data, buyer_data, cashier_data = page_data(manager), page_data(buyer), page_data(cashier)
        t.check(g, "the page is given the addresses its script asks: a saved bill's shipping and the party search",
                data["saved_url"] == "/landed-cost/lookup/bill-shipping/0/"
                and data["party_search_url"] == "/parties/autocomplete-party"
                and manager.get(data["party_search_url"], {"term": bank[:5]}).status_code == 200, data)
        t.check(g, "the page is told the shipping account, the default payer, the banks and what this user may post",
                data["shipping_party"] == shipping and data["default"] == {"kind": "party", "party": bank}
                and bank in data["banks"] and data["can"] == {"cash": True, "bank": True}
                and buyer_data["can"] == {"cash": False, "bank": False} and buyer_data["banks"] == []
                and cashier_data["can"] == {"cash": True, "bank": False}
                and data["labels"]["taken"] == "Shipping %(amount)s will be taken from %(account)s.", data)

        # ── example B through the screen's request, paid from the default bank ─
        phones = t.serials("SRQ", 5)
        made = send(manager, body(vendor, lines((item, 1000, "100", phones)), {"kind": "party", "party": bank}))
        bill = bill_of(phones[0])
        contra = state(bill)
        t.check(g, "example B saved through the purchase request posts 500 from the bank and says so",
                made.get("success") is True and contra[0] == "contra" and contra[3:] == (D("500.00"), D("500.00"), True)
                and made["message"] == f"Purchase Successfull. Shipping 500.00 was taken from {bank} ({contra[2]}).", made)
        looked = saved(manager, bill).json()["saved"]
        t.check(g, "the reopened bill reads its rates, payer and a link to the voucher's own screen",
                {key: D(str(value)) for key, value in looked["rates"].items()} == dict.fromkeys(phones, D("100.00"))
                and looked["paid_from"] == {"kind": "party", "party": bank}
                and looked["voucher"]["url"] == f"/contra/contra/?landed_cost_entry={contra[1]}"
                and saved(buyer, bill).json()["saved"]["voucher"]["url"] is None
                and saved(manager, off_bill).json() == {"ok": True, "saved": None}
                and saved(manager, 0).status_code == 404, looked)
        available = manager.get(f"/landed-cost/contra/{contra[1]}/", {"availability": "1"}).json()
        workspace = manager.get(f"/landed-cost/contra/{contra[1]}/").content
        t.check(g, "the Contra screen is told which bill the voucher is the shipping of, and links to it",
                available == {"available": True, "status": "bill", "editable": False, "bill_id": bill}
                and f'href="/purchase/purchasing/?landed_cost_bill={bill}"'.encode() in workspace, available)

        # ── saving again, and a change of shipping alone ──────────────────
        history = t.one("SELECT count(*) FROM landed_cost_link_history")
        again = send(manager, body(vendor, lines((item, 1000, "100", phones)), {"kind": "party", "party": bank}, bill))
        t.check(g, "saving the same bill again leaves its shipping voucher and history untouched",
                again == {"success": True, "message": "Update Successfull"} and state(bill) == contra
                and t.one("SELECT count(*) FROM landed_cost_link_history") == history, again)
        journal = bill_journal(bill)
        rate_only = send(manager, body(vendor, lines((item, 1000, "120", phones)), {"kind": "party", "party": bank}, bill))
        t.check(g, "a change of shipping alone saves the shipping and leaves the bill's own journal unwritten",
                rate_only == {"success": True, "message": f"Shipping 600.00 was taken from {bank} ({contra[2]})."}
                and state(bill)[3:] == (D("600.00"), D("600.00"), True) and bill_journal(bill) == journal, rate_only)
        upload = SimpleUploadedFile("scan.pdf", b"%PDF-1.4\nshipping\n%%EOF\n", content_type="application/pdf")
        with_file = send(manager, body(vendor, lines((item, 1000, "110", phones)), {"kind": "party", "party": bank}, bill),
                         upload)
        t.check(g, "a change of shipping sent together with an attachment saves both, not the attachment alone",
                with_file.get("success") is True
                and with_file["message"].startswith("Purchase attachments saved successfully. Shipping 550.00 was taken from")
                and state(bill)[3:] == (D("550.00"), D("550.00"), True) and bill_journal(bill) == journal
                and t.one("SELECT count(*) FROM document_attachments WHERE document_type = 'purchase' "
                          "AND document_id = %s", [bill]) == 1, with_file)
        fewer = send(manager, body(vendor, lines((item, 1000, "110", phones[:4])), {"kind": "party", "party": bank}, bill))
        t.check(g, "removing a serial on the screen lowers the same voucher to four pieces",
                fewer.get("success") is True and state(bill)[1] == contra[1]
                and state(bill)[3:] == (D("440.00"), D("440.00"), True) and pieces(bill) == 4, fewer)

        # ── a page that does not know about shipping ──────────────────────
        unaware = send(manager, body(vendor, lines((item, 1000, None, phones[:3])), bill=bill))
        t.check(g, "a page loaded before shipping was switched on cannot rewrite a bill that has shipping",
                unaware.get("success") is False and "Reload the page" in unaware.get("message", "")
                and pieces(bill) == 4 and state(bill)[3:] == (D("440.00"), D("440.00"), True), unaware)
        plain = send(manager, body(vendor, lines((item, 1200, None, off_serials)), bill=off_bill))
        t.check(g, "and it still edits a bill that has none, exactly as before",
                plain == {"success": True, "message": "Update Successfull"} and state(off_bill) is None
                and t.one("SELECT total_amount FROM purchaseinvoices WHERE purchase_invoice_id = %s", [off_bill])
                == D("2400.00"), plain)

        # ── who may post which voucher ────────────────────────────────────
        bills_before = t.one("SELECT count(*) FROM purchaseinvoices")
        wanted = t.serials("SRP", 2)
        no_cash = send(buyer, body(vendor, lines((item, 1000, "10", wanted)), {"kind": "cash"}))
        no_bank = send(cashier, body(vendor, lines((item, 1000, "10", wanted)), {"kind": "party", "party": bank}))
        t.check(g, "shipping from Cash needs the right to create payments, and from a bank to create contra entries",
                no_cash.get("success") is False and "permission to create payments" in no_cash.get("message", "")
                and no_bank.get("success") is False and "permission to create contra entries" in no_bank.get("message", "")
                and t.one("SELECT count(*) FROM purchaseinvoices") == bills_before
                and t.one("SELECT count(*) FROM purchaseunits WHERE serial_number = ANY(%s)", [wanted]) == 0,
                (no_cash, no_bank))
        owed = send(buyer, body(vendor, lines((item, 1000, "10", wanted)), {"kind": "vendor"}))
        charge_bill = bill_of(wanted[0])
        charge = state(charge_bill)
        t.check(g, "charging the vendor needs only the right to make the purchase",
                owed.get("success") is True and charge[0] == "charge" and charge[3:] == (D("20.00"), D("20.00"), True)
                and owed["message"] == f"Purchase Successfull. Shipping 20.00 was added to what you owe {vendor} ({charge[2]}).",
                owed)
        paid = send(cashier, body(vendor, lines((item, 1000, "10", wanted)), {"kind": "cash"}, charge_bill))
        t.check(g, "a user who may create payments moves that shipping to Cash",
                paid.get("success") is True and state(charge_bill)[0] == "payment"
                and "was taken from Cash" in paid.get("message", ""), paid)
        kept = send(buyer, body(vendor, lines((item, 1100, "10", wanted)), {"kind": "cash"}, charge_bill))
        t.check(g, "a user without that right still edits the bill while its shipping stays as it is",
                kept == {"success": True, "message": "Update Successfull"} and state(charge_bill)[0] == "payment"
                and state(charge_bill)[3:] == (D("20.00"), D("20.00"), True), kept)
        blocked = send(buyer, body(vendor, lines((item, 1100, "10", wanted[:1])), {"kind": "cash"}, charge_bill))
        blocked_delete = send(buyer, body(vendor, lines((item, 1100, "10", wanted)), bill=charge_bill, action="delete"))
        t.check(g, "but cannot change or delete what would change the payment, and the bill stays whole",
                blocked.get("success") is False and "permission to create payments" in blocked.get("message", "")
                and blocked_delete.get("success") is False
                and "permission to create payments" in blocked_delete.get("message", "")
                and pieces(charge_bill) == 2 and state(charge_bill)[3:] == (D("20.00"), D("20.00"), True),
                (blocked, blocked_delete))

        # ── refusals leave no bill behind ─────────────────────────────────
        bills_before = t.one("SELECT count(*) FROM purchaseinvoices")
        failing = t.serials("SRF", 1)
        refusals = [send(manager, body(vendor, lines((item, 1000, rate, failing)), paid_from, kind=kind))
                    for rate, paid_from, kind in (
                        ("5", {"kind": "party", "party": shipping}, "credit"),
                        ("abc", {"kind": "cash"}, "credit"),
                        ("-1", {"kind": "cash"}, "credit"),
                        ("5", {"kind": "party", "party": "NO SUCH PARTY"}, "credit"),
                        ("5", {"kind": "vendor"}, "cash"))]
        t.check(g, "a shipping post that is refused leaves no bill, serial or voucher behind, and says why",
                [reply.get("success") for reply in refusals] == [False] * 5
                and "expense account cannot pay" in refusals[0]["message"] and "zero or more" in refusals[1]["message"]
                and "zero or more" in refusals[2]["message"] and "existing account" in refusals[3]["message"]
                and "Choose Cash instead" in refusals[4]["message"]
                and t.one("SELECT count(*) FROM purchaseinvoices") == bills_before
                and t.one("SELECT count(*) FROM purchaseunits WHERE serial_number = %s", [failing[0]]) == 0, refusals)
        counter = send(manager, body("Cash Purchase", lines((item, 1000, "5", failing)), {"kind": "cash"}, kind="cash"))
        t.check(g, "a cash purchase pays its shipping from Cash",
                counter.get("success") is True and state(bill_of(failing[0]))[0] == "payment", counter)

        # ── the vendor changes ────────────────────────────────────────────
        moving = t.serials("SRM", 2)
        send(manager, body(vendor, lines((item, 1000, "25", moving)), {"kind": "vendor"}))
        moved_bill = bill_of(moving[0])
        moved = send(manager, body(other_vendor, lines((item, 1000, "25", moving)), {"kind": "vendor"}, moved_bill))
        t.check(g, "changing the vendor on the screen moves shipping charged to the vendor, and says who is owed now",
                moved.get("success") is True and f"what you owe {other_vendor}" in moved.get("message", "")
                and saved(manager, moved_bill).json()["saved"]["paid_from"] == {"kind": "vendor", "party": other_vendor},
                moved)
        report = manager.get("/landed-cost/lookup/report/", {"from": DATE, "to": DATE, "bill": moved_bill}).json()
        bill_cost = manager.get(f"/landed-cost/lookup/bill-cost/{moved_bill}/").json()
        serial_cost = manager.get("/landed-cost/lookup/serial-cost/",
                                  {"serial": moving[0], "report": "serial-ledger"}).json()["cost"]
        t.check(g, "the reports list the shipping charge and open the bill it was entered on; under that bill it is plain text",
                [(row["kind"], row["source"], row["url"]) for row in report["rows"]]
                == [("charge", "bill", f"/purchase/purchasing/?landed_cost_bill={moved_bill}")]
                and [(e["voucher_kind"], e["url"]) for e in bill_cost["expenses"]] == [("charge", None)]
                and [(e["voucher_kind"], e["url"]) for e in serial_cost["expenses"]]
                == [("charge", f"/purchase/purchasing/?landed_cost_bill={moved_bill}")],
                (report["rows"], bill_cost, serial_cost))
        no_purchases = member("view_payment")
        t.check(g, "and a user who cannot see purchases is not shown the charge",
                no_purchases.get("/landed-cost/lookup/report/", {"from": DATE, "to": DATE}).status_code == 403)

        # ── deleting ──────────────────────────────────────────────────────
        vouchers = t.one("SELECT count(*) FROM landed_cost_charges")
        deleted = send(manager, body(other_vendor, lines((item, 1000, "25", moving)), bill=moved_bill, action="delete"))
        t.check(g, "deleting the bill on the screen deletes its shipping voucher with it",
                deleted == {"success": True, "message": "Deleted Successfully"}
                and t.one("SELECT count(*) FROM purchaseinvoices WHERE purchase_invoice_id = %s", [moved_bill]) == 0
                and t.one("SELECT count(*) FROM landed_cost_charges") == vouchers - 1 and state(moved_bill) is None,
                deleted)

        # ── switched off again: what is saved is kept, and kept whole ─────
        settings(bill_shipping_enabled=False)
        t.check(g, "switched off again, the page is the plain purchase page",
                PER_REQUEST.sub(rb"\1", manager.get(PAGE).content) == PER_REQUEST.sub(rb"\1", off_page))
        price_only = send(manager, body(vendor, lines((item, 1050, None, phones[:4])), bill=bill))
        t.check(g, "switched off, a bill that has shipping can still be edited where its serials stay",
                price_only == {"success": True, "message": "Update Successfull"}
                and state(bill)[3:] == (D("440.00"), D("440.00"), True), price_only)
        removing = send(manager, body(vendor, lines((item, 1050, None, phones[:3])), bill=bill))
        t.check(g, "switched off, removing a serial that carries shipping is refused with the reason",
                removing.get("success") is False and "carries shipping entered on its purchase bill" in removing.get("message", "")
                and pieces(bill) == 4 and state(bill)[3:] == (D("440.00"), D("440.00"), True), removing)
        vouchers = t.one("SELECT (SELECT count(*) FROM landed_cost_charges) + (SELECT count(*) FROM payments) "
                         "+ (SELECT count(*) FROM contra_entries)")
        deleting = send(manager, body(vendor, lines((item, 1050, None, phones[:4])), bill=bill, action="delete"))
        if t.has_function("party_opening_account"):
            t.check(g, "switched off, the whole bill can be deleted, its shipping voucher with it, and the person is told",
                    deleting.get("success") is True and "The shipping on this bill was removed." in deleting["message"]
                    and pieces(bill) == 0 and state(bill) is None
                    and t.one("SELECT (SELECT count(*) FROM landed_cost_charges) + (SELECT count(*) FROM payments) "
                              "+ (SELECT count(*) FROM contra_entries)") == vouchers - 1, deleting)
            plain = t.serials("SHO", 1)
            send(manager, body(vendor, lines((item, 1000, None, plain))))
            t.check(g, "switched off, a bill without shipping is deleted as before",
                    send(manager, body(vendor, lines((item, 1000, None, plain)), bill=bill_of(plain[0]), action="delete"))
                    == {"success": True, "message": "Deleted Successfully"})
        else:  # an older build keeps the bill until the option is on again
            t.check(g, "switched off, deleting the bill is refused with the reason",
                    deleting.get("success") is False
                    and "while shipping on purchase bills is switched on" in deleting.get("message", "")
                    and pieces(bill) == 4, deleting)
        settings(bill_shipping_enabled=True)
    finally:
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        members = [user.pk for user in users]
        for (stored,) in t.q("SELECT storage_path FROM document_attachments WHERE document_type = 'purchase' "
                             "AND uploaded_by = ANY(%s)", [members]):
            (Path(django_settings.PRIVATE_MEDIA_ROOT) / "document_attachments" / stored).unlink(missing_ok=True)
        t.exec("DELETE FROM document_attachments WHERE document_type = 'purchase' AND uploaded_by = ANY(%s)", [members])
        for user in users:
            user.delete()


if __name__ == "__main__":
    if not (ROOT / "landed_cost/purchase.py").is_file():
        print("SKIP: the historical runtime predates shipping on purchase bills.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
