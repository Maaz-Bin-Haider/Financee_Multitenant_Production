#!/usr/bin/env python3
"""The attach screen, its lookups and its permission checks against the Django runtime."""

from decimal import Decimal
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "landed cost HTTP"
SETTINGS = "SELECT set_landed_cost_settings(%s::jsonb, 'landed cost http test', 'disposable fixture')"
D = Decimal
# What differs between two renderings of one page: the form token and the activity scope.
PER_REQUEST = re.compile(rb'(csrfmiddlewaretoken" value="|"(?:scope|token)":\s*"|nonce=")[^"]+')


def without_button(page):
    """The page with the attach button and its script taken out, per-request tokens blanked."""
    start = page.find(b'<a class="landed-cost-action')
    if start >= 0:
        end = page.index(b"</script>\n", page.index(b"landed_cost_shortcut", start)) + len(b"</script>\n")
        page = page[:start] + page[end:]
    return PER_REQUEST.sub(rb"\1", page)


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features = []
    company.is_suspended = False  # a review stack keeps one suspended company
    company.save(update_fields=["disabled_features", "is_suspended"])
    saved = t.q("SELECT attach_enabled, bill_shipping_enabled, shipping_party_id, paid_from_kind, "
                "paid_from_party_id FROM landed_cost_settings")
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(*codenames, superuser=False, group=None):
        user = get_user_model().objects.create(username=f"landed_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if group:
            user.groups.add(Group.objects.get_or_create(name=group)[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        return session

    manager = member(superuser=True)
    manager_name = users[0].username
    clerk = member("view_payment", "create_payment", "update_payment", "view_purchase")
    viewer = member("view_payment", "view_contra_entry", "view_purchase")
    no_stock = member("view_payment", "create_payment", "update_payment", "view_contra_entry",
                      "update_contra_entry")
    view_only = member("view_payment", "update_payment", "view_purchase", group="view_only_users")

    def switch(enabled):
        t.call_json(SETTINGS, [json.dumps({"attach_enabled": enabled})])

    def url(kind, voucher, tail=""):
        return f"/landed-cost/{kind}/{voucher}/{tail}"

    def availability(session, kind, voucher):
        return session.get(url(kind, voucher), {"availability": "1"}).json()

    def post(session, kind, voucher, links, reason="", key=None):
        return session.post(url(kind, voucher), json.dumps({
            "request_key": key or str(uuid4()), "reason": reason, "links": links,
        }), content_type="application/json")

    def books():
        return t.q("SELECT (SELECT count(*) FROM journalentries), (SELECT count(*) FROM journallines), "
                   "(SELECT COALESCE(sum(debit), 0) FROM journallines), "
                   "(SELECT COALESCE(sum(credit), 0) FROM journallines), "
                   "(SELECT count(*) FROM purchaseunits WHERE in_stock), "
                   "(SELECT md5(COALESCE(string_agg(amount::text || payment_date::text, ',' ORDER BY payment_id), '')) "
                   " FROM payments)")

    def links(kind, voucher):
        column = "payment_id" if kind == "payment" else "contra_id"
        return t.q(f"SELECT COALESCE(l.purchase_invoice_id::text, u.serial_number), l.amount, l.share_method "
                   f"FROM landed_cost_links l LEFT JOIN purchaseunits u USING (unit_id) "
                   f"WHERE l.{column} = %s ORDER BY 1", [voucher])

    link_columns = ("id, payment_id, contra_id, charge_id, purchase_invoice_id, unit_id, amount, share_method, "
                    "source, created_by, created_at")
    earlier_links = t.q(f"SELECT {link_columns} FROM landed_cost_links ORDER BY id")
    try:
        # Earlier modules leave links behind. This one starts as a company that never attached anything,
        # and puts them back when it is done.
        t.exec("DELETE FROM landed_cost_links")
        t.exec("DELETE FROM landed_cost_settings")
        shipping, repair = t.add_party("Expense"), t.add_party("Expense")
        vendor, bank = t.add_party("Vendor"), t.add_party("Both")
        t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
        phones = t.serials("LCW", 10)
        bill, item = t.purchase(vendor, phones, unit_price=100000)
        cash_expense = t.payment(shipping, 5000)["payment_id"]
        bank_expense = t.contra(bank, repair, 3000)["contra_id"]
        vendor_payment = t.payment(vendor, 700)["payment_id"]
        payment_page, contra_page = "/payments/payment/", "/contra/contra/"

        # ── switched off and nothing attached: the feature is invisible ──────
        t.check(g, "with attaching off the Payment and Contra pages carry no attach button",
                b"landed-cost" not in manager.get(payment_page).content
                and b"landed_cost" not in manager.get(payment_page).content
                and b"landed-cost" not in manager.get(contra_page).content)
        t.check(g, "with attaching off a voucher reports nothing to attach",
                availability(manager, "payment", cash_expense) == {"available": False}
                and manager.get(url("payment", cash_expense)).status_code == 404)
        refused = post(manager, "payment", cash_expense, [{"target": "bill", "id": bill, "amount": "5000.00"}])
        t.check(g, "with attaching off a direct save is refused and stores nothing",
                refused.status_code == 403 and "switched off" in refused.json()["message"]
                and not t.q("SELECT 1 FROM landed_cost_links")
                and not t.q("SELECT 1 FROM landed_cost_requests WHERE payload->>1 = %s", [str(cash_expense)]))
        t.check(g, "with attaching off the lookups are refused",
                manager.get(url("payment", cash_expense, "lookup/bills/"), {"q": str(bill)}).status_code == 403
                and manager.get(url("payment", cash_expense, "lookup/preview/"),
                                {"bill": bill, "amount": "10"}).status_code == 403
                and manager.post(url("payment", cash_expense, "lookup/serials/"), json.dumps({"serials": phones[:1]}),
                                 content_type="application/json").status_code == 403)
        saved_off = manager.post(payment_page, {
            "action": "submit", "current_id": "", "payment_date": "2025-07-04", "search_name": shipping,
            "amount": "40", "description": "off"})
        t.check(g, "with attaching off saving an expense goes back to a new payment as before",
                saved_off.status_code == 302 and saved_off["Location"] == payment_page, saved_off.get("Location"))

        # ── switched on ──────────────────────────────────────────────────────
        manager.get(payment_page)  # shows and clears the message from the save above
        off_pages = manager.get(payment_page).content, manager.get(contra_page).content
        switch(True)
        on_pages = manager.get(payment_page).content, manager.get(contra_page).content
        t.check(g, "with attaching on the Payment and Contra pages carry the attach button",
                b'data-landed-cost-lookup="/landed-cost/payment/0/"' in on_pages[0]
                and b"js/landed_cost_shortcut" in on_pages[0]
                and b'data-landed-cost-lookup="/landed-cost/contra/0/"' in on_pages[1])
        t.check(g, "apart from that button, both pages are the ones served with attaching off",
                [without_button(page) for page in on_pages] == [without_button(page) for page in off_pages]
                and without_button(on_pages[0]) != PER_REQUEST.sub(rb"\1", on_pages[0]))
        t.check(g, "an expense payment and a bank-paid expense can be attached",
                availability(manager, "payment", cash_expense)
                == {"available": True, "status": "unattached", "editable": True}
                and availability(manager, "contra", bank_expense)
                == {"available": True, "status": "unattached", "editable": True})
        t.check(g, "a vendor payment has nothing to attach",
                availability(manager, "payment", vendor_payment) == {"available": False}
                and manager.get(url("payment", vendor_payment)).status_code == 404)
        t.check(g, "a voucher that does not exist has nothing to attach",
                availability(manager, "payment", 987654321) == {"available": False}
                and manager.get(url("payment", 987654321)).status_code == 404
                and manager.get("/landed-cost/receipt/1/").status_code == 404)

        new_expense = manager.post(payment_page, {
            "action": "submit", "current_id": "", "payment_date": "2025-07-04", "search_name": shipping,
            "amount": "60", "description": "on"})
        created = t.one("SELECT max(payment_id) FROM payments")
        t.check(g, "saving a new expense payment reopens it with the offer to attach",
                new_expense.status_code == 302
                and new_expense["Location"] == f"{payment_page}?landed_cost_entry={created}&landed_cost_offer=1",
                new_expense.get("Location"))
        new_vendor = manager.post(payment_page, {
            "action": "submit", "current_id": "", "payment_date": "2025-07-04", "search_name": vendor,
            "amount": "61", "description": "vendor"})
        t.check(g, "saving a vendor payment goes back to a new payment as before",
                new_vendor.status_code == 302 and new_vendor["Location"] == payment_page)
        new_contra = manager.post(contra_page, {
            "action": "submit", "current_id": "", "contra_date": "2025-07-04", "from_search_name": bank,
            "to_search_name": repair, "amount": "62", "description": "bank repair"})
        created_contra = t.one("SELECT max(contra_id) FROM contra_entries")
        t.check(g, "saving a new bank-paid expense reopens it with the offer to attach",
                new_contra.status_code == 302
                and new_contra["Location"] == f"{contra_page}?landed_cost_entry={created_contra}&landed_cost_offer=1",
                new_contra.get("Location"))
        skipped = clerk.post(payment_page, {
            "action": "submit", "current_id": "", "payment_date": "2025-07-04", "search_name": shipping,
            "amount": "63", "description": "viewer"})
        t.check(g, "a user who may attach gets the offer, and one who may not goes back as before",
                "landed_cost_offer=1" in skipped["Location"]
                and no_stock.post(payment_page, {
                    "action": "submit", "current_id": "", "payment_date": "2025-07-04", "search_name": shipping,
                    "amount": "64", "description": "no stock"})["Location"] == payment_page
                and t.one("SELECT count(*) FROM payments WHERE amount IN (63, 64) AND party_id = %s",
                          [t.party_id(shipping)]) == 2)

        page = manager.get(url("payment", cash_expense))
        t.check(g, "the attach screen shows the expense and both ways to attach it",
                page.status_code == 200 and b"<dd>5,000.00</dd>" in page.content
                and b"data-landed-cost-bill>" in page.content and b"data-landed-cost-serials>" in page.content
                and shipping.encode() in page.content
                and f"{payment_page}?landed_cost_entry={cash_expense}".encode() in page.content)

        # ── lookups ──────────────────────────────────────────────────────────
        def found(query):
            return [row["id"] for row in manager.get(url("payment", cash_expense, "lookup/bills/"),
                                                     {"q": query}).json()["bills"]]

        t.check(g, "a bill is found by its number, vendor, date and by any serial on it",
                found(str(bill)) == [bill] and found(vendor.lower()) == [bill]
                and bill in found("2025-07-01") and found(phones[7]) == [bill] and found(phones[7].lower()) == [bill])
        t.check(g, "a search that matches nothing, or is empty, finds nothing",
                found("no such vendor zz") == [] and found("") == [] and found("999999999") == [])
        shares = manager.get(url("payment", cash_expense, "lookup/preview/"),
                             {"bill": bill, "amount": "1000.00", "method": "equal"}).json()
        t.check(g, "the preview shows every serial's share and the shares add up",
                [row["serial"] for row in shares["shares"]] == phones
                and sum(D(str(row["share"])) for row in shares["shares"]) == D("1000.00")
                and shares["bill"]["pieces"] == 10)
        t.check(g, "the preview refuses a missing bill and an unreadable amount",
                manager.get(url("payment", cash_expense, "lookup/preview/"),
                            {"bill": 987654321, "amount": "10"}).status_code == 404
                and manager.get(url("payment", cash_expense, "lookup/preview/"),
                                {"bill": bill, "amount": "1.234"}).status_code == 400
                and manager.get(url("payment", cash_expense, "lookup/preview/"), {"bill": "x"}).status_code == 400)
        scanned = manager.post(url("contra", bank_expense, "lookup/serials/"), json.dumps({
            "serials": [phones[0], "NOT-A-SERIAL", phones[1].lower()]}), content_type="application/json").json()
        t.check(g, "scanned serials come back in order with their item and bill, or as not found",
                [(row["entered"], row["found"], row["serial"], row["bill_id"]) for row in scanned["serials"]]
                == [(phones[0], True, phones[0], bill), ("NOT-A-SERIAL", False, None, None),
                    (phones[1].lower(), True, phones[1], bill)]
                and scanned["serials"][0]["item_name"] == item and scanned["serials"][0]["state"] == "in_stock")
        t.check(g, "a serial list that is empty or not a list is refused",
                manager.post(url("contra", bank_expense, "lookup/serials/"), json.dumps({"serials": []}),
                             content_type="application/json").status_code == 400
                and manager.post(url("contra", bank_expense, "lookup/serials/"), "nonsense",
                                 content_type="application/json").status_code == 400)

        # ── attaching, changing, removing ───────────────────────────────────
        before = books()
        attached = post(manager, "payment", cash_expense,
                        [{"target": "bill", "id": bill, "amount": "2000.00", "share_method": "equal",
                          "expected": "0.00"}])
        t.check(g, "a cash expense is attached to a bill in part",
                attached.status_code == 200 and attached.json()["ok"] and attached.json()["status"] == "partial"
                and links("payment", cash_expense) == [(str(bill), D("2000.00"), "equal")], attached.content[:200])
        key = str(uuid4())
        serial_links = [{"target": "serial", "serial": phones[0], "amount": "1500.00", "expected": "0.00"},
                        {"target": "serial", "serial": phones[1], "amount": "1500.00", "expected": "0.00"}]
        first = post(manager, "contra", bank_expense, serial_links, key=key)
        again = post(manager, "contra", bank_expense, serial_links, key=key)
        t.check(g, "a bank-paid expense is attached to two serials, and a repeated submission attaches once",
                first.json()["status"] == "attached" and again.status_code == 200
                and links("contra", bank_expense) == [(phones[0], D("1500.00"), "equal"),
                                                      (phones[1], D("1500.00"), "equal")]
                and t.one("SELECT count(*) FROM landed_cost_link_history WHERE voucher_kind = 'contra' "
                          "AND voucher_id = %s", [bank_expense]) == 2)
        full_page = manager.get(url("contra", bank_expense)).content
        part_page = manager.get(url("payment", cash_expense)).content
        t.check(g, "a fully attached voucher offers nothing more to attach, a partly attached one still does",
                b"data-landed-cost-bill>" not in full_page and b"data-landed-cost-serials>" not in full_page
                and b"All of this expense is attached." in full_page and b"data-landed-cost-links-save" in full_page
                and b"data-landed-cost-bill>" in part_page and b"All of this expense is attached." not in part_page)
        t.check(g, "amounts read the same in the page as in the script, and the history names who attached",
                b"<dd>3,000.00</dd>" in part_page and b'value="2000.00"' in part_page
                and b'data-amount="2000.00"' in part_page
                and f"<td>{manager_name}</td>".encode() in part_page and b"<td>2,000.00</td>" in part_page
                and b'<bdi dir="ltr">#' in part_page and b"data-landed-cost-time" in part_page)
        t.check(g, "the buttons report partly and fully attached vouchers",
                availability(manager, "payment", cash_expense)["status"] == "partial"
                and availability(manager, "contra", bank_expense)["status"] == "attached")
        no_reason = post(manager, "payment", cash_expense,
                         [{"target": "bill", "id": bill, "amount": "5000.00", "expected": "2000.00"}])
        t.check(g, "changing an amount without a reason is refused with the reason asked for",
                no_reason.status_code == 409 and "reason" in no_reason.json()["message"]
                and links("payment", cash_expense) == [(str(bill), D("2000.00"), "equal")])
        stale = post(manager, "payment", cash_expense,
                     [{"target": "bill", "id": bill, "amount": "5000.00", "expected": "100.00"}], "raise it")
        t.check(g, "a change from a screen opened before someone else's change asks for a refresh",
                stale.status_code == 409 and "Refresh" in stale.json()["message"]
                and links("payment", cash_expense) == [(str(bill), D("2000.00"), "equal")])
        changed = post(manager, "payment", cash_expense,
                       [{"target": "bill", "id": bill, "amount": "5000.00", "share_method": "value",
                         "expected": "2000.00"}], "the whole shipment")
        t.check(g, "an amount and its sharing are changed with a reason",
                changed.json().get("status") == "attached"
                and links("payment", cash_expense) == [(str(bill), D("5000.00"), "value")])
        too_much = post(manager, "payment", cash_expense,
                        [{"target": "serial", "serial": phones[2], "amount": "0.01", "expected": "0.00"}])
        t.check(g, "more than the expense posted is refused",
                too_much.status_code == 409 and "exceed" in too_much.json()["message"]
                and len(links("payment", cash_expense)) == 1)
        removed = post(manager, "contra", bank_expense,
                       [{"target": "serial", "serial": phones[1], "amount": "0.00", "expected": "1500.00"}],
                       "wrong phone")
        t.check(g, "a link is removed with a reason",
                removed.json().get("status") == "partial"
                and links("contra", bank_expense) == [(phones[0], D("1500.00"), "equal")])
        for body in ("nonsense", json.dumps({"links": []}), json.dumps({"request_key": "x", "links": [{}]}),
                     json.dumps({"request_key": str(uuid4()), "links": "all"}),
                     json.dumps({"request_key": str(uuid4()), "links": [{"target": "bill"}], "reason": "r" * 501})):
            response = manager.post(url("payment", cash_expense), body, content_type="application/json")
            t.check(g, f"an unreadable save is refused: {body[:40]}", response.status_code == 400, response.status_code)
        bad_entry = post(manager, "payment", cash_expense, [{"target": "bill", "id": bill, "amount": "-5"}])
        t.check(g, "an entry the database cannot read is refused with its message",
                bad_entry.status_code == 409 and "two decimals" in bad_entry.json()["message"])
        t.check(g, "attaching, changing and removing posted nothing", books() == before and t.tb_diff() == 0)

        listed = manager.get(url("payment", cash_expense))
        t.check(g, "the screen lists what is attached, its history and the form to change it",
                b"data-landed-cost-link" in listed.content and b"the whole shipment" in listed.content
                and b"data-landed-cost-links-save" in listed.content)

        # ── who may see and who may attach ──────────────────────────────────
        t.check(g, "a user without the update permission sees the links but cannot change them",
                availability(viewer, "payment", cash_expense)
                == {"available": True, "status": "attached", "editable": False}
                and b"data-landed-cost-links-save" not in viewer.get(url("payment", cash_expense)).content
                and post(viewer, "payment", cash_expense,
                         [{"target": "bill", "id": bill, "amount": "1.00"}], "no").status_code == 403)
        t.check(g, "a user who cannot see purchases cannot open the screen, its lookups or its save",
                availability(no_stock, "payment", cash_expense) == {"available": False}
                and no_stock.get(url("payment", cash_expense)).status_code == 404
                and no_stock.get(url("payment", cash_expense, "lookup/bills/"), {"q": str(bill)}).status_code == 403
                and post(no_stock, "payment", cash_expense,
                         [{"target": "bill", "id": bill, "amount": "1.00"}], "no").status_code == 403
                and b"landed-cost" not in no_stock.get(payment_page).content)
        t.check(g, "the view-only group cannot attach",
                availability(view_only, "payment", cash_expense)["editable"] is False
                and post(view_only, "payment", cash_expense,
                         [{"target": "bill", "id": bill, "amount": "1.00"}], "no").status_code == 403)
        t.check(g, "a payment clerk attaches payments but cannot reach contra entries",
                availability(clerk, "payment", cash_expense)["editable"] is True
                and availability(clerk, "contra", bank_expense) == {"available": False}
                and post(clerk, "contra", bank_expense,
                         [{"target": "serial", "serial": phones[3], "amount": "1.00"}]).status_code == 403)
        t.check(g, "no refused request changed a link",
                links("payment", cash_expense) == [(str(bill), D("5000.00"), "value")]
                and links("contra", bank_expense) == [(phones[0], D("1500.00"), "equal")])
        Company.objects.filter(pk=company.pk).update(disabled_features=["contra"])
        t.check(g, "a company without the Contra screen has no contra attach screen",
                availability(manager, "contra", bank_expense) == {"available": False}
                and availability(manager, "payment", cash_expense)["available"] is True)
        Company.objects.filter(pk=company.pk).update(disabled_features=["purchases"])
        t.check(g, "a company without the Purchases screen has no attach screen at all",
                availability(manager, "payment", cash_expense) == {"available": False}
                and b"landed-cost" not in manager.get(payment_page).content)
        Company.objects.filter(pk=company.pk).update(disabled_features=[])
        anonymous = Client(SERVER_NAME=host).get(url("payment", cash_expense))
        t.check(g, "a signed-out visitor is sent to sign in", anonymous.status_code == 302)

        # ── switched off again, with links ───────────────────────────────────
        switch(False)
        read_only = manager.get(url("payment", cash_expense))
        removable = t.has_function("party_opening_account")  # an older build only shows what is attached
        t.check(g, "switched off with links, the screen stays readable and nothing can be added or changed",
                read_only.status_code == 200
                and (b"data-landed-cost-links-save" in read_only.content) is removable
                and (b"can only be removed" in read_only.content) is removable
                and b"data-landed-cost-bill>" not in read_only.content
                and b"data-landed-cost-serials>" not in read_only.content
                and b"data-landed-cost-link-method" not in read_only.content
                and availability(manager, "payment", cash_expense)
                == {"available": True, "status": "attached", "editable": False}
                and post(manager, "payment", cash_expense,
                         [{"target": "bill", "id": bill, "amount": "4000.00", "expected": "5000.00"}],
                         "off").status_code == (409 if removable else 403)
                and links("payment", cash_expense) == [(str(bill), D("5000.00"), "value")])
        t.check(g, "switched off with links, the button stays on the voucher screens",
                b"data-landed-cost-lookup" in manager.get(payment_page).content)
        t.check(g, "switched off, a voucher without links has nothing to show",
                availability(manager, "payment", created) == {"available": False})
        t.check(g, "switched off, saving an expense goes back to a new payment as before",
                manager.post(payment_page, {
                    "action": "submit", "current_id": "", "payment_date": "2025-07-04", "search_name": shipping,
                    "amount": "65", "description": "off again"})["Location"] == payment_page)
        if removable:
            gone = [{"target": "bill", "id": bill, "amount": "0.00", "expected": "5000.00"}]

            def delete(session):
                session.post(payment_page, {"action": "delete", "current_id": cash_expense})
                return t.one("SELECT count(*) FROM payments WHERE payment_id = %s", [cash_expense]) == 0

            t.check(g, "switched off, who may not change the voucher gets no Remove and removes nothing",
                    all(b"data-landed-cost-links-save" not in session.get(url("payment", cash_expense)).content
                        and post(session, "payment", cash_expense, gone, "off").status_code == 403
                        for session in (viewer, view_only))
                    and links("payment", cash_expense) == [(str(bill), D("5000.00"), "value")])
            t.check(g, "switched off, an expense with something attached cannot be deleted", not delete(manager))
            manager.get(payment_page)  # shows and clears the refusal
            removed = post(manager, "payment", cash_expense, gone, "switched off")
            t.check(g, "switched off, what is attached can be removed, and the screen goes back to the voucher",
                    removed.status_code == 200 and links("payment", cash_expense) == []
                    and removed.json()["next"] == f"{payment_page}?landed_cost_entry={cash_expense}"
                    and b"Nothing was posted" in manager.get(removed.json()["next"]).content, removed.content)
            t.check(g, "and the expense can be deleted without switching the option on", delete(manager))
            first = links("contra", bank_expense)
            last = post(manager, "contra", bank_expense,
                        [{"target": "serial", "serial": serial, "amount": "0"} for serial, _, _ in first], "switched off")
            t.check(g, "with the last link of the company gone, the Payment and Contra pages are the ones without the option",
                    bool(first) and last.status_code == 200 and "next" in last.json()
                    and not t.q("SELECT 1 FROM landed_cost_links")
                    and b"landed-cost" not in manager.get(contra_page).content, last.content)
    finally:
        for row in earlier_links:
            t.exec(f"INSERT INTO landed_cost_links ({link_columns}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", list(row))
        t.exec("DELETE FROM landed_cost_settings")
        if saved:
            t.exec("INSERT INTO landed_cost_settings (attach_enabled, bill_shipping_enabled, shipping_party_id, "
                   "paid_from_kind, paid_from_party_id) VALUES (%s,%s,%s,%s,%s)", list(saved[0]))
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        for user in users:
            user.delete()
    t.assert_tb(g, "the attach screen")


if __name__ == "__main__":
    if not (ROOT / "landed_cost/views.py").is_file():
        print("SKIP: the historical runtime predates landed cost.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
