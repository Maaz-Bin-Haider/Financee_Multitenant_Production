#!/usr/bin/env python3
"""The date of a return: what the Sale Return and Purchase Return screens save, and refuse.

Both screens always had a date field, and every return was saved on today's date whatever it
said. set_return_date (tenancy/sql/production_hardening.sql) books it on the date that was typed.
Returns of a company with automatic serials are in test_auto_serials_returns_http.py.
"""

from datetime import date, timedelta
import json
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

GROUP = "return dates"
# page, table, key and the table of its pieces
KINDS = {"sale": ("/saleReturn/create-sale-return/", "salesreturns", "sales_return_id", "salesreturnitems"),
         "purchase": ("/purchaseReturn/create-purchase-return/", "purchasereturns", "purchase_return_id",
                      "purchasereturnitems")}


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    if not t.has_function("set_return_date"):
        print(f"  [{g}] not run on this build, whose return screens save every return on today's date")
        return

    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features = []
    company.is_suspended = False
    company.save(update_fields=["disabled_features", "is_suspended"])
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def member(language=None):
        user = get_user_model().objects.create(username=f"dates_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=[
            f"{action}_{kind}_return" for action in ("view", "create", "update", "delete") for kind in KINDS]))
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        if language:
            session.cookies[settings.LANGUAGE_COOKIE_NAME] = language
        return session

    today = date.today()

    def day(ago):
        return (today - timedelta(days=ago)).isoformat()

    clerk, urdu = member(), member("ur")
    vendor, customer, item = t.add_party("Vendor"), t.add_party("Customer"), t.add_item()
    pieces = t.serials("RD", 8)
    bill, _ = t.purchase(vendor, pieces[:6], unit_price=100, item_name=item, date=day(20))
    late_bill, _ = t.purchase(vendor, pieces[6:], unit_price=100, item_name=item, date=day(4))
    sold = t.sale(customer, pieces[:3], unit_price=150, item_name=item, date=day(10))
    late_sold = t.sale(customer, pieces[3:4], unit_price=150, item_name=item, date=day(2))

    def count():
        return t.q("SELECT (SELECT count(*) FROM salesreturns), (SELECT count(*) FROM purchasereturns), "
                   "(SELECT count(*) FROM journalentries), (SELECT count(*) FROM stockmovements), "
                   "(SELECT count(*) FROM purchaseunits WHERE in_stock)")

    for kind, (page, table, key, lines) in KINDS.items():
        sale = kind == "sale"
        party = customer if sale else vendor
        first, second, late = ((pieces[0], pieces[1], pieces[3]) if sale else (pieces[4], pieces[5], pieces[6]))
        came_from = 10 if sale else 20            # days since the sale or the purchase of the first two
        late_source, late_day = ((late_sold, 2) if sale else (late_bill, 4))
        words = (f"The return cannot be dated before the sale. Sale invoice #{late_sold} is dated {day(2)}." if sale
                 else f"The return cannot be dated before the purchase. Purchase bill #{late_bill} is dated {day(4)}.")

        def post(serials, when, return_id="", session=clerk, note=""):
            return session.post(page, json.dumps({"action": "submit", "party_name": party, "serials": serials,
                                                  "return_date": when, "return_id": return_id, "description": note}),
                                content_type="application/json").json()

        def saved(return_id):
            return t.q(f"SELECT r.return_date::text, j.entry_date::text, r.total_amount, COALESCE(r.description, ''), "
                       f"(SELECT array_agg(serial_number::text ORDER BY serial_number) FROM {lines} i WHERE i.{key} = r.{key}) "
                       f"FROM {table} r JOIN journalentries j ON j.journal_id = r.journal_id WHERE r.{key} = %s",
                       [return_id])[0]

        def refused(name, answer, text, before):
            t.check(g, f"{kind}: {name} is refused", answer.get("success") is False and text in str(answer.get("message")),
                    str(answer))
            t.check(g, f"{kind}: {name}: nothing is written", count() == before)

        before = count()
        refused("a return dated tomorrow", post([first], (today + timedelta(days=1)).isoformat()), "future", before)
        refused("a return dated before its document", post([first], day(came_from + 1)), "cannot be dated before", before)
        refused("a return with one piece from a later document", post([first, late], day(late_day + 1)), words, before)
        answer = post([first, late], day(late_day + 1), session=urdu)
        t.check(g, f"{kind}: the refusal is in the user's language, with its number and date",
                answer.get("success") is False and str(late_source) in answer["message"]
                and day(late_day) in answer["message"] and "cannot" not in answer["message"], str(answer))

        balance = t.party_balance(party)
        answer = post([first], day(came_from - 3), note="dated")
        number = t.one(f"SELECT max({key}) FROM {table}")
        price = 150 if sale else 100
        t.check(g, f"{kind}: a return is saved on the date that was typed, journal included",
                answer.get("success") is True
                and saved(number) == (day(came_from - 3), day(came_from - 3), price, "dated", [first]),
                f"{answer} {saved(number)}")
        t.check(g, f"{kind}: the same day as the document is allowed",
                post([first], day(came_from), number, note="dated").get("success") is True
                and saved(number)[:2] == (day(came_from), day(came_from)), saved(number))
        t.check(g, f"{kind}: the balance moves as for any return",
                abs(t.party_balance(party) - balance - (-price if sale else price)) < 0.005,
                f"{balance} -> {t.party_balance(party)}")

        post([first, second], day(5), number, note="two")
        t.check(g, f"{kind}: correcting the date and the pieces keeps one entry on the new date",
                saved(number) == (day(5), day(5), 2 * price, "two", sorted([first, second]))
                and t.one("SELECT count(*) FROM journalentries WHERE description = %s",
                          [f"{'Sales' if sale else 'Purchase'} Return {number}"]) == 1, saved(number))

        before, kept = count(), saved(number)
        refused("moving a saved return before its document", post([first, second], day(came_from + 1), number),
                "cannot be dated before", before)
        refused("adding a later piece to a saved return", post([first, second, late], day(late_day + 1), number),
                words, before)
        t.check(g, f"{kind}: a refused correction leaves the return as it was", saved(number) == kept, saved(number))

        answer = post([first], day(0), number)
        t.check(g, f"{kind}: a saved return can be moved to today", answer.get("success") is True
                and saved(number)[:2] == (day(0), day(0)), f"{answer} {saved(number)}")

        # The functions other callers use still book a new return on today's date and leave a saved date alone.
        t.exec("SELECT set_return_date(%s, %s, %s)", [kind, number, day(1)])
        t.exec(f"SELECT update_{kind}_return(%s, %s::jsonb, %s)", [number, json.dumps([second]), t.user_id])
        t.check(g, f"{kind}: a correction without a date leaves the date alone", saved(number)[:2] == (day(1), day(1)),
                saved(number))
        plain = (t.sale_return if sale else t.purchase_return)(party, [first])
        t.check(g, f"{kind}: a return made without a date is today's", saved(plain)[:2] == (day(0), day(0)), saved(plain))
        t.err(g, f"{kind}: no date is refused", "SELECT set_return_date(%s, %s, NULL)", [kind, plain],
              contains="valid return date")
        t.assert_tb(g, f"after the {kind} returns")

    t.check(g, "the sale and bills behind the returns are untouched",
            t.q("SELECT invoice_date::text FROM salesinvoices WHERE sales_invoice_id = %s", [sold]) == [(day(10),)]
            and t.q("SELECT invoice_date::text FROM purchaseinvoices WHERE purchase_invoice_id = %s", [bill])
            == [(day(20),)])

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
