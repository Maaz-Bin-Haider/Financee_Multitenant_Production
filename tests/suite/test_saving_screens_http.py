#!/usr/bin/env python3
"""Saving through the real screens: a refused correction stays on its entry, and one press saves once.

A payment, receipt or transfer that is refused comes back as it was filled in and on the same entry,
so the next save corrects that entry instead of making another. A save that is sent twice, by a second
press or after an answer that got lost, is answered twice and saved once; two saves that only look
alike are two saves.
"""

from datetime import date, timedelta
from decimal import Decimal
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "saving screens HTTP"
D = Decimal
# page, table, key, date column and the permission's noun
KINDS = {"receipt": ("/receipts/receipt/", "receipts", "receipt_id", "receipt_date", "receipt"),
         "payment": ("/payments/payment/", "payments", "payment_id", "payment_date", "payment"),
         "contra": ("/contra/contra/", "contra_entries", "contra_id", "contra_date", "contra_entry")}


class Screen(HTMLParser):
    """What the fields of an entry screen hold, by name."""

    def __init__(self, response):
        super().__init__()
        self.values, self.note = {}, False
        self.feed(response.content.decode())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input" and attrs.get("name"):
            self.values[attrs["name"]] = attrs.get("value") or ""
        if tag == "textarea" and attrs.get("name") == "description":
            self.note, self.values["description"] = True, ""

    def handle_data(self, data):
        if self.note:
            self.values["description"] += data

    def handle_endtag(self, tag):
        self.note = False


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.contrib.messages import get_messages
    from django.core.cache import cache
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    disabled_features, suspended = company.disabled_features, company.is_suspended
    company.disabled_features = []
    company.is_suspended = False
    company.save(update_fields=["disabled_features", "is_suspended"])
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    nouns = [noun for *_, noun in KINDS.values()] + ["sale", "purchase", "sale_return", "purchase_return"]
    rights = [f"{action}_{noun}" for action in ("view", "create", "update", "delete") for noun in nouns]
    rights += ["create_opening_stock", "view_opening_stock", "can_manage_owner_equity"]
    users = []

    def member():
        user = get_user_model().objects.create(username=f"saving_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=rights))
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        session.user = user
        return session

    clerk, colleague = member(), member()
    new_key = lambda: uuid4().hex

    def said(response):
        answer = [str(message) for message in get_messages(response.wsgi_request)]
        clerk.cookies.pop("messages", None)
        colleague.cookies.pop("messages", None)
        return answer

    for kind, (page, table, key, day, _) in KINDS.items():
        party, other, target = (t.add_party("Both") for _ in range(3))

        def form(amount, entry="", note="Rent", name=party, when="2025-07-03", action="submit", **more):
            parties = {"from_search_name": name, "to_search_name": target} if kind == "contra" else {"search_name": name}
            return {"action": action, "current_id": entry, day: when, **parties, "amount": amount, "description": note, **more}

        def rows():
            return t.q(f"SELECT {key}, amount, description, {day}::text FROM {table} ORDER BY {key}")

        # ── A refused correction ─────────────────────────────────────────────
        said(clerk.post(page, form("500")))
        entry = rows()[-1][0]
        tomorrow = (date.today() + timedelta(days=2)).isoformat()
        party_field = "from_search_name" if kind == "contra" else "search_name"
        before = rows()
        for name, data in (
                ("an amount of zero", form("0", entry, "New note")),
                ("an amount that is not a number", form("abc", entry, "New note")),
                ("a date in the future", form("650", entry, "New note", when=tomorrow)),
                ("a party that does not exist", form("650", entry, "New note", name="NOBODY BY THIS NAME")),
                ("an amount the database refuses", form("100000000000", entry, "New note")),
                ("a file that is not allowed", form("650", entry, "New note", attachment_image=SimpleUploadedFile(
                    "a.exe", b"MZ", content_type="application/octet-stream")))):
            response = clerk.post(page, data)
            shown = Screen(response).values
            t.check(g, f"{kind}: {name}: refused, and the screen stays on entry #{entry}",
                    response.status_code == 200 and len(said(response)) == 1 and rows() == before
                    and shown["current_id"] == str(entry), shown["current_id"])
            t.check(g, f"{kind}: {name}: with what was typed",
                    [shown["amount"], shown["description"], shown[day], shown[party_field]]
                    == [data["amount"], "New note", data[day], data[party_field].upper()], shown)
        again = form("650", shown["current_id"], shown["description"])
        fixed = clerk.post(page, again)
        t.check(g, f"{kind}: the next save corrects the same entry and makes no other",
                fixed.status_code == 302 and len(rows()) == len(before) and rows()[-1][:3] == (entry, D(650), "New note"),
                said(fixed))

        before = rows()
        refused = clerk.post(page, form("100000000000", "", "First try"))
        shown = Screen(refused).values
        t.check(g, f"{kind}: a refused new entry comes back as it was filled in, still new",
                len(said(refused)) == 1 and rows() == before
                and [shown["current_id"], shown["amount"], shown["description"]] == ["", "100000000000", "First try"], shown)
        gone = clerk.post(page, form("650", entry + 100000, action="delete"))
        shown = Screen(gone).values
        t.check(g, f"{kind}: a refused delete keeps the screen too", len(said(gone)) == 1 and rows() == before
                and [shown["current_id"], shown["amount"]] == [str(entry + 100000), "650"], shown)

        # ── One press, one entry ─────────────────────────────────────────────
        key_one = new_key()
        first = clerk.post(page, form("70", save_key=key_one))
        told = said(first)
        second = clerk.post(page, form("70", save_key=key_one))
        t.check(g, f"{kind}: the same save sent twice makes one entry",
                first.status_code == second.status_code == 302 and len(rows()) == len(before) + 1
                and told and told[0] not in (repeated := said(second)), told)
        t.check(g, f"{kind}: and the second answer says why",
                repeated == ["This was already saved, so it was not saved again. For a second one like it, start a new entry."], repeated)
        clerk.post(page, form("70", save_key=new_key()))
        clerk.post(page, form("70"))
        clerk.post(page, form("70", save_key="not a key"))
        colleague.post(page, form("70", save_key=key_one))
        t.check(g, f"{kind}: saves that only look alike are all saved",
                [row[1] for row in rows()[len(before):]] == [D(70)] * 5, rows()[len(before):])
        said(first)

        key_two, before = new_key(), rows()
        refused = clerk.post(page, form("0", save_key=key_two))
        saved = clerk.post(page, form("71", save_key=key_two))
        t.check(g, f"{kind}: a refused save gives its key back",
                refused.status_code == 200 and saved.status_code == 302 and len(rows()) == len(before) + 1)
        said(saved)
        key_three = new_key()
        cache.add(f"save-once:{t.schema}:{clerk.user.pk}:{key_three}", {"saving": True}, 60)
        early = clerk.post(page, form("72", save_key=key_three))
        t.check(g, f"{kind}: a save that is still on its way is not started again",
                early.status_code == 302 and len(rows()) == len(before) + 1
                and said(early) == ["This is still being saved. Wait a moment and look at the last entry before you save again."])

        # Several amounts in one save go through the same guard.
        key_four, before = new_key(), rows()
        group = {k: v for k, v in form("", save_key=key_four).items() if k not in ("amount", "description")}
        group.update(line_id=["", ""], line_amount=["5", "6"], line_note=["a", "b"])
        clerk.post(page, group)
        clerk.post(page, group)
        t.check(g, f"{kind}: several amounts sent twice are saved once", len(rows()) == len(before) + 2)
        said(clerk.get(page))

    # ── The screens that save in the background ──────────────────────────────
    def send(url, data, key=None, session=clerk):
        headers = {"X-Save-Key": key} if key else {}
        return session.post(url, data=json.dumps(data), content_type="application/json", headers=headers)

    def once(name, url, data, count, ok=lambda answer: answer.get("success") is True):
        """Send one save twice, then the same content with a key of its own; return what the last one answered."""
        key, before = new_key(), t.one(count)
        answers = [send(url, data, key) for _ in range(2)]
        t.check(g, f"{name}: sent twice, saved once and answered twice",
                all(answer.status_code == 200 and ok(answer.json()) for answer in answers)
                and answers[0].json() == answers[1].json() and t.one(count) == before + 1,
                [answer.content[:200] for answer in answers])
        key = new_key()
        cache.add(f"save-once:{t.schema}:{clerk.user.pk}:{key}", {"saving": True}, 60)
        early = send(url, data, key)
        t.check(g, f"{name}: one that is still on its way is refused", early.status_code == 409
                and "still being saved" in early.json()["message"] and t.one(count) == before + 1, early.content[:200])

    vendor, customer = t.add_party("Vendor"), t.add_party("Customer")
    serials = t.serials("ONCE", 3)
    _, item = t.purchase(vendor, t.serials("ONCEITEM", 1), unit_price=90)
    events = "SELECT count(*) FROM activity_events WHERE action = 'create' AND user_id = %s" % clerk.user.pk
    logged = t.one(events)
    once("purchase bill", "/purchase/purchasing/", {
        "action": "submit", "party_name": vendor, "purchase_date": "2025-07-01", "purchase_type": "credit",
        "items": [{"item_name": item, "qty": 3, "unit_price": 100,
                   "serials": [{"serial": serial, "comment": "All Ok"} for serial in serials]}]},
        "SELECT count(*) FROM purchaseinvoices")
    once("sale", "/sale/sales/", {
        "action": "submit", "party_name": customer, "sale_date": "2025-07-02", "sale_type": "credit",
        "items": [{"item_name": item, "qty": 1, "unit_price": 150, "serials": serials[:1]}]},
        "SELECT count(*) FROM salesinvoices")
    once("sale return", "/saleReturn/create-sale-return/", {
        "action": "submit", "party_name": customer, "return_date": "2025-07-03", "serials": serials[:1]},
        "SELECT count(*) FROM salesreturns")
    once("purchase return", "/purchaseReturn/create-purchase-return/", {
        "action": "submit", "party_name": vendor, "return_date": "2025-07-03", "serials": serials[1:2]},
        "SELECT count(*) FROM purchasereturns")
    t.check(g, "a save answered again is not logged again", t.one(events) == logged + 4, (logged, t.one(events)))
    once("opening stock", "/opening-stock/api/create/", {
        "as_of_date": "2025-06-30", "items": [{"item_name": item, "unit_price": 80, "serials": [
            {"serial": t.serials("ONCEOPEN", 1)[0], "comment": "All Ok"}]}]},
        "SELECT count(*) FROM purchaseinvoices WHERE is_opening", ok=lambda answer: answer["status"] == "success")
    owner = {"direction": "withdrawal", "amount": 500, "txn_date": "2025-07-03", "equity_account": "", "description": "Home"}
    count = "SELECT count(*) FROM owner_equity_transactions"
    once("owner withdrawal", "/owner-equity/api/add/", owner, count, ok=lambda answer: answer["status"] == "success")
    before = t.one(count)
    for _ in range(2):
        send("/owner-equity/api/add/", owner, new_key())
    t.check(g, "two withdrawals that look the same are both saved", t.one(count) == before + 2)

    # The question before selling below cost is not a save.
    key, below = new_key(), {
        "action": "submit", "party_name": customer, "sale_date": "2025-07-02", "sale_type": "credit",
        "items": [{"item_name": item, "qty": 1, "unit_price": 10, "serials": serials[2:]}]}
    asked = send("/sale/sales/", below, key).json()
    agreed = send("/sale/sales/", {**below, "force": True}, key).json()
    t.check(g, "selling below cost still asks first, and then saves", asked.get("confirm") is True and agreed.get("success") is True,
            (asked, agreed))

    t.assert_tb(g, "saving screens")
    company.disabled_features, company.is_suspended = disabled_features, suspended
    company.save(update_fields=["disabled_features", "is_suspended"])
    for user in users:
        user.is_active = False
        user.save(update_fields=["is_active"])


if __name__ == "__main__":
    if not (ROOT / "financee/save_once.py").is_file():
        print("Leaving out the saving screens: this build saves without a key.")
        sys.exit(0)
    import os
    import django
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
