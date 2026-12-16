#!/usr/bin/env python3
"""What a later movement of a piece locks, and what it does not.

A customer return can be changed or deleted only while its pieces are still in stock from that
return, an opening stock load only while none of its pieces was ever sold, and a sale only while
none of its own pieces is returned. Every refusal names the document to undo first, writes nothing,
and leaves the note of the document free. A corrected purchase bill also reaches the returns of its
pieces, and keeps its vendor while part of it is back with them.
"""

from datetime import date, timedelta
import json
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

GROUP = "undo order"
RETURN_PAGE, SALE_PAGE, BILL_PAGE = ("/saleReturn/create-sale-return/", "/sale/sales/", "/purchase/purchasing/")


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    if not t.has_function("sale_return_blockers"):
        print(f"  [{g}] not run on this build, which predates these rules")
        return

    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features, company.is_suspended = [], False
    company.save(update_fields=["disabled_features", "is_suspended"])
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(language=None):
        user = get_user_model().objects.create(username=f"undo_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=[
            f"{action}_{kind}" for action in ("view", "create", "update", "delete")
            for kind in ("sale", "sale_return", "purchase")]))
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        if language:
            session.cookies[settings.LANGUAGE_COOKIE_NAME] = language
        return session

    clerk, urdu = member(), member("ur")

    def day(ago):
        return (date.today() - timedelta(days=ago)).isoformat()

    def books():
        """Every row a refused change could have touched."""
        return t.q("SELECT (SELECT md5(string_agg(s::text, ',' ORDER BY sold_unit_id)) FROM soldunits s), "
                   "(SELECT md5(string_agg(p::text, ',' ORDER BY unit_id)) FROM purchaseunits p), "
                   "(SELECT md5(string_agg(l::text, ',' ORDER BY line_id)) FROM journallines l), "
                   "(SELECT md5(string_agg(m::text, ',' ORDER BY movement_id)) FROM stockmovements m), "
                   "(SELECT md5(string_agg(r::text, ',' ORDER BY sales_return_id)) FROM salesreturns r), "
                   "(SELECT md5(string_agg(i::text, ',' ORDER BY sales_invoice_id)) FROM salesinvoices i), "
                   "(SELECT md5(string_agg(b::text, ',' ORDER BY purchase_invoice_id)) FROM purchaseinvoices b)")

    def refused(name, sql, params, contains):
        before = books()
        t.err(g, name, sql, params, contains=contains)
        t.check(g, f"{name}: nothing is written", books() == before)

    def post(page, body, session=clerk):
        return session.post(page, json.dumps(body), content_type="application/json").json()

    def save_return(number, party, serials, when, note, session=clerk):
        return post(RETURN_PAGE, {"action": "submit", "party_name": party, "serials": serials, "return_date": when,
                                  "return_id": number, "description": note}, session)

    def save_sale(number, party, serials, price, when, note):
        return post(SALE_PAGE, {"action": "submit", "party_name": party, "sale_date": when, "sale_id": number,
                                "sale_type": "credit", "description": note, "items": [
                                    {"item_name": item, "qty": len(serials), "unit_price": price, "serials": serials}]})

    def note_of(table, key, number):
        return t.one(f"SELECT COALESCE(description, '') FROM {table} WHERE {key} = %s", [number])

    def return_lines(number):
        return [row[0] for row in t.q("SELECT serial_number FROM salesreturnitems WHERE sales_return_id = %s "
                                      "ORDER BY return_item_id", [number])]

    def returned(party, serials, ago):
        number = t.sale_return(party, serials)
        t.exec("SELECT set_return_date('sale', %s, %s)", [number, day(ago)])
        return number

    UPDATE, DELETE = "SELECT update_sale_return(%s, %s::jsonb, %s)", "SELECT delete_sale_return(%s)"

    vendor, other_vendor = t.add_party("Vendor"), t.add_party("Vendor")
    buyer, second_buyer, item = t.add_party("Customer"), t.add_party("Customer"), t.add_item()

    # ── Sold again ───────────────────────────────────────────────────
    a, b, c = t.serials("UA", 3)
    t.purchase(vendor, [a, b, c], unit_price=100, item_name=item, date=day(30))
    first = t.sale(buyer, [a, b, c], unit_price=150, item_name=item, date=day(25))
    back = returned(buyer, [a], 20)
    t.exec(UPDATE, [back, json.dumps([a, b]), t.user_id])
    t.check(g, "a return whose pieces are in stock is changed as before",
            return_lines(back) == [a, b] and t.in_stock(b) is True)
    again = t.sale(second_buyer, [a], unit_price=170, item_name=item, date=day(15))
    words = f'Serial "{a}" on this return was re-sold on sale invoice #{again}.'
    refused("changing a return of a piece sold again", UPDATE, [back, json.dumps([b]), t.user_id], words)
    refused("adding to a return of a piece sold again", UPDATE, [back, json.dumps([a, b, c]), t.user_id], words)
    refused("deleting a return of a piece sold again", DELETE, [back], words)
    refused("moving a return of a piece sold again to another day",
            "SELECT set_return_date('sale', %s, %s)", [back, day(19)], words)
    before = books()
    answer = save_return(back, buyer, [b], day(20), "note")
    t.check(g, "the screen shows why, and what to undo first",
            answer.get("success") is False and words in answer["message"] and books() == before, str(answer))
    answer = save_return(back, buyer, [b], day(20), "note", session=urdu)
    t.check(g, "the screen says it in the user's language", answer.get("success") is False
            and a in answer["message"] and f"#{again}" in answer["message"] and "re-sold" not in answer["message"],
            str(answer))
    answer = save_return(back, buyer, [a, b], day(20), "kept for repair")
    t.check(g, "its note can still be changed, and nothing else moves",
            answer.get("success") is True and note_of("salesreturns", "sales_return_id", back) == "kept for repair"
            and return_lines(back) == [a, b] and t.in_stock(a) is False and t.active_sold(a) == 1
            and books()[0][:2] == before[0][:2], str(answer))

    # ── Back from the second customer too ────────────────────────────
    again_back = returned(second_buyer, [a], 10)
    words = f'Serial "{a}" on this return was re-sold and came back on sale return #{again_back}.'
    refused("changing the first return after a second one", UPDATE, [back, json.dumps([b]), t.user_id], words)
    refused("deleting the first return after a second one", DELETE, [back], words)
    answer = save_return(back, buyer, [a, b], day(20), "older note")
    t.check(g, "the note of the first of two returns of a piece can be changed, on its own date",
            answer.get("success") is True and note_of("salesreturns", "sales_return_id", back) == "older note"
            and t.one("SELECT return_date::text FROM salesreturns WHERE sales_return_id = %s", [back]) == day(20),
            str(answer))
    t.exec(UPDATE, [again_back, json.dumps([a]), t.user_id])
    t.check(g, "the last return of the piece can be changed", return_lines(again_back) == [a] and t.in_stock(a) is True)
    t.exec(DELETE, [again_back])
    t.check(g, "deleting it puts the piece back with the second customer",
            t.in_stock(a) is False and t.q("SELECT si.sales_invoice_id FROM soldunits su JOIN salesitems si "
            "USING (sales_item_id) JOIN purchaseunits u USING (unit_id) WHERE u.serial_number = %s "
            "AND su.status = 'Sold'", [a]) == [(again,)])
    t.exec("SELECT delete_sale(%s)", [again])
    t.exec(DELETE, [back])
    t.check(g, "undone in order, every piece is with the first customer again",
            [t.active_sold(s) for s in (a, b, c)] == [1, 1, 1] and not any(t.in_stock(s) for s in (a, b, c)))
    t.assert_tb(g, "undoing the returns in order")

    # ── Gone back to the vendor ──────────────────────────────────────
    d, e = t.serials("UB", 2)
    t.purchase(vendor, [d, e], unit_price=100, item_name=item, date=day(30))
    t.sale(buyer, [d, e], unit_price=150, item_name=item, date=day(25))
    back = returned(buyer, [d, e], 20)
    to_vendor = t.purchase_return(vendor, [d])
    words = f'Serial "{d}" on this return went back to the vendor on purchase return #{to_vendor}.'
    refused("changing a return of a piece that went back to the vendor", UPDATE,
            [back, json.dumps([e]), t.user_id], words)
    refused("deleting a return of a piece that went back to the vendor", DELETE, [back], words)
    answer = save_return(back, buyer, [e, d], day(20), "with the vendor")
    t.check(g, "the note of a return can be changed while a piece is with the vendor",
            answer.get("success") is True and note_of("salesreturns", "sales_return_id", back) == "with the vendor"
            and t.in_stock(d) is False and t.active_sold(d) == 0, str(answer))
    t.exec("SELECT delete_purchase_return(%s)", [to_vendor])
    t.exec(DELETE, [back])
    t.check(g, "once the vendor return is undone, the customer return can be deleted",
            t.active_sold(d) == 1 and t.in_stock(d) is False)

    # ── Held on a draft ──────────────────────────────────────────────
    f = t.serials("UC", 1)[0]
    t.purchase(vendor, [f], unit_price=100, item_name=item, date=day(30))
    t.sale(buyer, [f], unit_price=150, item_name=item, date=day(25))
    back = returned(buyer, [f], 20)
    draft = t.exec("SELECT create_draft(%s, %s, %s::jsonb, %s)",
                   [t.party_id(second_buyer), day(5), json.dumps([{"item_name": item, "qty": 1, "serials": [f]}]),
                    t.user_id])
    refused("deleting a return of a piece held on a draft", DELETE, [back],
            f'Serial "{f}" on this return is held on draft invoice #{draft}.')
    t.exec("SELECT delete_draft(%s)", [draft])
    t.exec(DELETE, [back])
    t.check(g, "once the draft lets go, the return can be deleted", t.active_sold(f) == 1)

    # ── A confirmed draft return ─────────────────────────────────────
    h, i = t.serials("UD", 2)
    t.purchase(vendor, [h, i], unit_price=100, item_name=item, date=day(30))
    draft = t.exec("SELECT create_draft(%s, %s, %s::jsonb, %s)",
                   [t.party_id(buyer), day(26), json.dumps([{"item_name": item, "qty": 2, "serials": [h, i]}]),
                    t.user_id])
    sold = t.exec("SELECT convert_draft_tranche(%s, %s::jsonb, %s, %s)",
                  [draft, json.dumps([{"item_name": item, "qty": 2, "unit_price": 150, "serials": [h, i]}]),
                   day(25), t.user_id])
    draft_back = t.exec("SELECT create_draft_return(%s, %s::jsonb, %s, %s)",
                        [buyer, json.dumps([h]), day(20), t.user_id])
    again = t.sale(second_buyer, [h], unit_price=170, item_name=item, date=day(15))
    words = f'Serial "{h}" on this return was re-sold on sale invoice #{again}.'
    CHANGE = "SELECT update_draft_return(%s, %s::jsonb, %s, %s)"
    refused("changing a confirmed draft return of a piece sold again", CHANGE,
            [draft_back, json.dumps([i]), day(20), t.user_id], words)
    refused("moving a confirmed draft return of a piece sold again", CHANGE,
            [draft_back, json.dumps([h]), day(18), t.user_id], words)
    refused("deleting a confirmed draft return of a piece sold again",
            "SELECT delete_draft_return(%s)", [draft_back], words)
    came_from = t.q("SELECT draft_invoice_id FROM draftreturns WHERE draft_return_id = %s", [draft_back])
    before = books()[0][:2]
    t.exec(CHANGE, [draft_back, json.dumps([h]), day(20), t.user_id])
    t.check(g, "the same pieces on the same day change nothing, so its note can be saved", books()[0][:2] == before
            and t.q("SELECT draft_invoice_id FROM draftreturns WHERE draft_return_id = %s", [draft_back]) == came_from)
    t.err(g, "the sale of a converted draft says which draft return locks it",
          "SELECT delete_sale(%s)", [sold], contains=f"came back on confirmed draft return #{draft_back}")
    t.exec("SELECT delete_sale(%s)", [again])
    t.exec("SELECT delete_draft_return(%s)", [draft_back])
    t.check(g, "undone in order, the draft return is gone", t.active_sold(h) == 1)

    # ── Opening stock ────────────────────────────────────────────────
    j, k = t.serials("UE", 2)
    load = t.call_json("SELECT create_opening_stock(%s::jsonb)", [json.dumps({
        "as_of_date": day(30), "created_by_id": str(t.user_id), "items": [
            {"item_name": item, "unit_price": 100, "serials": [{"serial": s, "comment": ""} for s in (j, k)]}]})])
    load = load["opening_stock_id"]
    sold = t.sale(buyer, [j], unit_price=150, item_name=item, date=day(25))
    UNLOAD = "SELECT delete_opening_stock(%s)"

    def stays(name):
        before, answer = books(), t.call_json(UNLOAD, [load])
        t.check(g, name, answer["status"] == "error" and "1 unit(s)" in answer["message"]
                and "already been sold or used" in answer["message"] and books() == before, answer)

    stays("an opening stock load with a sold piece is not deleted")
    back = returned(buyer, [j], 20)
    stays("an opening stock load whose sold piece came back is not deleted")
    t.exec(DELETE, [back])
    t.exec("SELECT delete_sale(%s)", [sold])
    t.check(g, "once its sale is gone, the load can be deleted",
            t.call_json(UNLOAD, [load])["status"] == "success"
            and t.one("SELECT count(*) FROM purchaseunits WHERE serial_number = ANY(%s)", [[j, k]]) == 0)

    # ── The sale ─────────────────────────────────────────────────────
    m, n = t.serials("UF", 2)
    t.purchase(vendor, [m, n], unit_price=100, item_name=item, date=day(30))
    first = t.sale(buyer, [m, n], unit_price=150, item_name=item, date=day(25))
    back = returned(buyer, [m], 20)
    second = t.sale(second_buyer, [m], unit_price=170, item_name=item, date=day(15))
    answer = save_sale(second, second_buyer, [m], 180, day(14), "new price")
    t.check(g, "a sale of a piece returned before it can be changed",
            answer.get("success") is True and float(t.one("SELECT total_amount FROM salesinvoices "
            "WHERE sales_invoice_id = %s", [second])) == 180
            and note_of("salesinvoices", "sales_invoice_id", second) == "new price", str(answer))
    before = books()
    answer = save_sale(first, buyer, [m, n], 160, day(25), "")
    t.check(g, "the sale it came back from cannot, and names the return",
            answer.get("success") is False and f'serial "{m}" on it came back on sale return #{back}'
            in answer["message"] and books() == before, str(answer))
    answer = save_sale(first, buyer, [n], 150, day(25), "")
    t.check(g, "the returned piece cannot be taken off it", answer.get("success") is False and m in answer["message"]
            and books() == before, str(answer))
    answer = save_sale(first, buyer, [m, n], 150, day(25), "one came back")
    t.check(g, "its note can still be changed", answer.get("success") is True
            and note_of("salesinvoices", "sales_invoice_id", first) == "one came back"
            and books()[0][:4] == before[0][:4], str(answer))
    t.check(g, "the two checks of the Sale screen look at the invoice's own pieces",
            t.call_json("SELECT validate_sales_delete(%s)", [second])["is_valid"] is True
            and t.call_json("SELECT validate_sales_delete(%s)", [first])["returned_serials"] == [m]
            and t.call_json("SELECT validate_sales_update(%s, %s::jsonb)",
                            [first, json.dumps([{"item_name": item, "serials": [m]}])])["is_valid"] is True)
    answer = post(SALE_PAGE, {"action": "delete", "sale_id": second})
    t.check(g, "a sale of a piece returned before it can be deleted", answer.get("success") is True
            and t.in_stock(m) is True, str(answer))
    t.exec(DELETE, [back])
    answer = save_sale(first, buyer, [m, n], 160, day(25), "")
    t.check(g, "once the return is undone, the first sale can be changed again", answer.get("success") is True
            and float(t.one("SELECT total_amount FROM salesinvoices WHERE sales_invoice_id = %s", [first])) == 320,
            str(answer))
    t.assert_tb(g, "changing the sales")

    # ── A corrected purchase price ───────────────────────────────────
    def line_on(number, account):
        return float(t.one(
            "SELECT COALESCE(sum(l.debit - l.credit), 0) FROM journallines l JOIN chartofaccounts a USING (account_id) "
            "JOIN salesreturns r ON r.journal_id = l.journal_id WHERE r.sales_return_id = %s AND a.account_name = %s",
            [number, account]))

    def stock_difference():
        """The Inventory account less the pieces in stock at cost."""
        return float(t.one(
            "SELECT (SELECT COALESCE(sum(l.debit - l.credit), 0) FROM journallines l JOIN chartofaccounts a "
            "USING (account_id) WHERE a.account_name = 'Inventory') - (SELECT COALESCE(sum(pi.unit_price), 0) "
            "FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) WHERE u.in_stock)"))

    gap = stock_difference()
    p = t.serials("UG", 4)
    bill, _ = t.purchase(vendor, p, unit_price=100, item_name=item, date=day(30))
    t.sale(buyer, p[:2], unit_price=150, item_name=item, date=day(25))
    back = returned(buyer, p[:1], 20)
    to_vendor = t.purchase_return(vendor, [p[3]])
    owed = t.party_balance(vendor)
    REBILL = "SELECT update_purchase_invoice(%s, %s::jsonb, %s, %s, %s)"

    def bill_lines(price):
        return json.dumps([{"item_name": item, "qty": 4, "unit_price": price,
                            "serials": [{"serial": s, "comment": ""} for s in p]}])

    t.exec(REBILL, [bill, bill_lines(130), vendor, day(30), t.user_id])
    t.check(g, "a corrected purchase price reaches the customer return of its pieces",
            float(t.one("SELECT sum(cost_price) FROM salesreturnitems WHERE sales_return_id = %s", [back])) == 130
            and line_on(back, "Inventory") == 130 and line_on(back, "Cost of Goods Sold") == -130
            and line_on(back, "Sales Revenue") == 150)
    t.check(g, "and the return to the vendor",
            [float(v) for v in t.q("SELECT r.total_amount, i.unit_price, (SELECT sum(l.credit) FROM journallines l "
             "WHERE l.journal_id = r.journal_id) FROM purchasereturns r JOIN purchasereturnitems i "
             "USING (purchase_return_id) WHERE r.purchase_return_id = %s", [to_vendor])[0]] == [130, 130, 130])
    t.check(g, "and what a payment applied to the bill counts as returned", t.q(
        "SELECT amount::int FROM invoice_allocation_return_sources WHERE document_kind = 'purchase' "
        "AND return_id = %s", [to_vendor]) == [(130,)] and float(t.one(
            "SELECT invoice_allocation_returned('purchase', %s)", [bill])) == 130)
    t.check(g, "the vendor is owed for the three pieces that stayed", abs(t.party_balance(vendor) - owed) == 90,
            f"{owed} -> {t.party_balance(vendor)}")
    t.check(g, "the Inventory account still equals the stock at cost", abs(stock_difference() - gap) < 0.005,
            f"{gap} -> {stock_difference()}")
    journals = t.one("SELECT journal_id FROM purchasereturns WHERE purchase_return_id = %s", [to_vendor])
    t.exec(REBILL, [bill, bill_lines(130), vendor, day(30), t.user_id])
    t.check(g, "a bill saved at the same price leaves its returns alone",
            t.one("SELECT journal_id FROM purchasereturns WHERE purchase_return_id = %s", [to_vendor]) == journals)

    # ── The vendor of a bill ─────────────────────────────────────────
    words = f"The vendor of purchase bill #{bill} cannot be changed: part of it went back on purchase return #{to_vendor}."
    refused("changing the vendor of a bill with a return to them", REBILL,
            [bill, bill_lines(130), other_vendor, day(30), t.user_id], words)
    answer = post(BILL_PAGE, {"action": "submit", "party_name": other_vendor, "purchase_date": day(30),
                              "purchase_id": bill, "description": "", "items": [
                                  {"item_name": item, "qty": 4, "unit_price": 130, "serials": [
                                      {"serial": s, "comment": ""} for s in p]}]})
    t.check(g, "the purchase screen shows why", answer.get("success") is False and words in answer["message"], str(answer))
    t.exec("SELECT delete_purchase_return(%s)", [to_vendor])
    t.exec(REBILL, [bill, bill_lines(130), other_vendor, day(30), t.user_id])
    t.check(g, "once that return is undone, the vendor can be changed",
            t.one("SELECT vendor_id FROM purchaseinvoices WHERE purchase_invoice_id = %s", [bill])
            == t.party_id(other_vendor))
    t.assert_tb(g, "correcting the bill")
    t.no_empty_journals(g, "undo order")

    company.disabled_features, company.is_suspended = disabled_features, suspended
    company.save(update_fields=["disabled_features", "is_suspended"])
    for user in users:
        user.is_active = False
        user.save(update_fields=["is_active"])


if __name__ == "__main__":
    import os
    import django
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
