#!/usr/bin/env python3
"""Shipping entered on a purchase bill, against real PostgreSQL tenant schemas.

The plan's acceptance example B, three ways: paid from a bank account, from
Cash, and charged to the vendor. Then what a bill does to its own voucher when
it is edited or deleted, what everyone else is refused, and that the purchase
itself posts exactly what it posts without shipping.
"""

from decimal import Decimal
import json
from pathlib import Path

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "landed cost bill shipping"
SETTINGS = "SELECT set_landed_cost_settings(%s::jsonb, 'bill shipping test', 'disposable fixture')"
SAVE = "SELECT save_landed_cost_bill_shipping(%s, %s::jsonb, %s::jsonb, %s)"
RELEASE = "SELECT release_landed_cost_bill_shipping(%s, %s::jsonb, %s)"
UPDATE = "SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s)"
DATE = "2025-07-01"
D = Decimal


def run(t):
    g = GROUP
    saved = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, "
                "paid_from_party_id FROM landed_cost_settings")
    bills = []
    try:
        t.exec("DELETE FROM landed_cost_settings")
        exercise(t, bills)
    finally:
        # Nothing of this module stays behind: later modules expect a company without bill shipping.
        t.exec("DELETE FROM landed_cost_settings")
        t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
               "paid_from_kind) SELECT true, true, party_id, 'cash' FROM parties WHERE party_type = 'Expense' "
               "ORDER BY party_id LIMIT 1")
        for bill in t.q("SELECT purchase_invoice_id FROM landed_cost_bill_shipping ORDER BY 1"):
            t.exec(RELEASE, [bill[0], None, t.user_id])
        left = t.one("SELECT (SELECT count(*) FROM landed_cost_bill_shipping) + (SELECT count(*) FROM landed_cost_charges) "
                     "+ (SELECT count(*) FROM landed_cost_links WHERE source = 'bill')")
        t.exec("DELETE FROM landed_cost_settings")
        if saved:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(saved[0]))
    t.check(g, "every bill's shipping can be released again, leaving no voucher, charge or link", left == 0, left)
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
    for name, sql, params, message in (
            ("changing a bill's shipping", SAVE,
             [bill, items_of([(item, 1000, "1", phones[:3] + [typo]), (other_item, 2000, "", added)]), None, t.user_id],
             "switched off"),
            ("releasing a bill's shipping", RELEASE, [bill, None, t.user_id], "switched off"),
            ("removing a serial that carries shipping", UPDATE,
             [bill, items_of([(item, 1000, None, phones[:3]), (other_item, 2000, None, added)]), vendor, "2025-07-09",
              t.user_id], "carries shipping entered on its purchase bill")):
        t.err(g, f"switched off, {name} is paused", sql, params, contains=message)
    t.check(g, "switched off, what was entered stays readable and in step",
            state(bill)[5:] == (D("480.00"), D("480.00"), True)
            and t.call_json("SELECT landed_cost_bill_shipping_json(%s)", [bill])["saved"]["voucher"]["id"] == payment
            and cost(typo) == (D("1000.00"), D("120.00"), D("1120.00")), state(bill))
    settings(bill_shipping_enabled=True)


if __name__ == "__main__":
    raise SystemExit(standalone(run, GROUP))
