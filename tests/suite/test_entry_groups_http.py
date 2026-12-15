#!/usr/bin/env python3
"""Several amounts for one party, saved, corrected and deleted together through the real screens.

The rules themselves are in test_entry_groups.py. Here: what each screen posts and answers, the
permission each part of a correction needs, the files, the activity log and the wording.
"""

from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "tenancy/sql/add_entry_groups.sql"
GROUP = "entry groups HTTP"
D = Decimal
# page, table, key, date column and the permission's noun
KINDS = {"receipt": ("/receipts/receipt/", "receipts", "receipt_id", "receipt_date", "receipt"),
         "payment": ("/payments/payment/", "payments", "payment_id", "payment_date", "payment"),
         "contra": ("/contra/contra/", "contra_entries", "contra_id", "contra_date", "contra_entry")}


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.contrib.messages import get_messages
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
    users, sessions = [], []

    def member(*codenames, group=None, language=None):
        user = get_user_model().objects.create(username=f"entries_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if group:
            user.groups.add(Group.objects.get_or_create(name=group)[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        if language:
            session.cookies[settings.LANGUAGE_COOKIE_NAME] = language
        session.user = user
        sessions.append(session)
        return session

    def may(*actions):
        return [f"{action}_{noun}" for action in actions for *_, noun in KINDS.values()]

    clerk = member(*may("view", "create", "update", "delete"))
    viewer = member(*may("view"))
    updater = member(*may("view", "update"))
    creator = member(*may("view", "create", "update"))
    view_only = member(*may("view", "create", "update", "delete"), group="view_only_users")
    stranger = member("view_sale")

    def said(response):
        """What this one request answered: a message waits in the cookie until a page shows it."""
        answer = [str(message) for message in get_messages(response.wsgi_request)]
        for user_session in sessions:
            user_session.cookies.pop("messages", None)
        return answer

    def count():
        return t.q("SELECT (SELECT count(*) FROM receipts), (SELECT count(*) FROM payments), "
                   "(SELECT count(*) FROM contra_entries), (SELECT count(*) FROM journalentries), "
                   "(SELECT COALESCE(sum(debit), 0) FROM journallines)")

    for kind, (page, table, key, day, _) in KINDS.items():
        wrong, right, target = (t.add_party("Both") for _ in range(3))

        def form(lines, party=right, when="2025-07-03", entry="", version="", action="submit", **files):
            parties = {"from_search_name": party, "to_search_name": target} if kind == "contra" else {"search_name": party}
            return {"action": action, "current_id": entry, "group_version": version, day: when, **parties,
                    "line_id": [line[0] for line in lines], "line_amount": [line[1] for line in lines],
                    "line_note": [line[2] for line in lines], **files}

        def newest(number):
            return sorted(row[0] for row in t.q(f"SELECT {key} FROM {table} ORDER BY {key} DESC LIMIT %s", [number]))

        def rows(entries):
            return t.q(f"SELECT {key}, amount, description, {day}::text, created_by FROM {table} "
                       f"WHERE {key} = ANY(%s) ORDER BY {key}", [entries])

        def seen(entry, session=clerk):
            return session.get(f"{page}group/", {"current_id": entry}).json()["group"]

        def refused(name, session, data, words, kept=True):
            before = count()
            response = session.post(page, data)
            answer = said(response)
            t.check(g, f"{kind}: {name}", len(answer) == 1 and words in answer[0], answer)
            t.check(g, f"{kind}: {name}: nothing is written", count() == before)
            if kept:
                posted = re.search(rb'id="entryGroupPosted"[^>]*>(.*?)</script>', response.content, re.S)
                t.check(g, f"{kind}: {name}: the screen comes back as it was filled in",
                        response.status_code == 200 and posted is not None
                        and [line["note"] for line in json.loads(posted[1])["lines"]]
                        == [note for entry, amount, note in zip(data["line_id"], data["line_amount"], data["line_note"])
                            if entry or amount or note])
            return response

        # ── One amount is the screen it always was ───────────────────────────
        shown = clerk.get(page)
        t.check(g, f"{kind}: the page offers another amount and shows no saved group",
                shown.status_code == 200 and b'id="entryLineAdd"' in shown.content
                and b'id="entryGroupPosted"' not in shown.content and b"js/entry_lines" in shown.content)
        names = {"from_search_name": right, "to_search_name": target} if kind == "contra" else {"search_name": right}
        single = clerk.post(page, {"action": "submit", "current_id": "", day: "2025-07-03", **names,
                                   "amount": "75", "description": "One"})
        one = newest(1)
        t.check(g, f"{kind}: one amount saves as before, without a group",
                len(said(single)) == 1 and single.status_code == 302 and rows(one)[0][1:3] == (D(75), "One") and seen(one[0]) is None)

        # ── Several ──────────────────────────────────────────────────────────
        before = count()
        picture = SimpleUploadedFile("bill.png", b"\x89PNG\r\n\x1a\nnot really", content_type="image/png")
        saved = clerk.post(page, form([("", "1000", "Rent"), ("", "", ""), ("", "1e3", "</script>&"), ("", "250.75", "")],
                                      party=wrong.lower(), attachment_image=picture))
        entries = newest(3)
        answer = said(saved)
        t.check(g, f"{kind}: three amounts make three entries; a line left empty is not one",
                saved.status_code == 302 and saved["Location"] == page
                and [row[1:3] for row in rows(entries)] == [(D(1000), "Rent"), (D(1000), "</script>&"), (D("250.75"), "")]
                and sum(count()[0][:3]) == sum(before[0][:3]) + 3, rows(entries))
        t.check(g, f"{kind}: the answer says how many, how much and to whom",
                len(answer) == 1 and ": 3, total 2,250.75 " in answer[0] and wrong in answer[0], answer)
        t.check(g, f"{kind}: the person who saved them is kept", {row[4] for row in rows(entries)} == {clerk.user.id})
        files = t.q("SELECT document_id, storage_path FROM document_attachments WHERE document_type = %s "
                    "AND document_id = ANY(%s)", [kind, entries])
        t.check(g, f"{kind}: the file goes on the first entry", [row[0] for row in files] == entries[:1], files)

        def log(action, ids):
            return t.q("SELECT record_id, user_id, document_date::text FROM activity_events WHERE kind = %s AND action = %s "
                       "AND record_id = ANY(%s) ORDER BY record_id", [kind, action, ids])

        t.check(g, f"{kind}: the activity log has every entry",
                [row[:2] for row in log("create", entries)] == [(entry, clerk.user.id) for entry in entries])
        details = clerk.get(f"{page}get/", {"current_id": entries[1]}).json()
        t.check(g, f"{kind}: an entry says it was saved with others", bool(details.get("entry_group_id")))
        group = seen(entries[2])
        t.check(g, f"{kind}: and the others can be read",
                [entry["entry_id"] for entry in group["entries"]] == entries and group["total"] == "2250.75", group)

        def all_lines(changed=None):
            return [(str(entry["entry_id"]), *(changed or {}).get(entry["entry_id"], (entry["amount"], entry["note"])))
                    for entry in seen(entries[0])["entries"]]

        # ── The wrong party ──────────────────────────────────────────────────
        fixed = updater.post(page, form(all_lines(), entry=entries[1], version=group["version"]))
        t.check(g, f"{kind}: one save moves all three to the right party",
                fixed.status_code == 302 and seen(entries[0])["party_name"] == right
                and [row[0] for row in rows(entries)] == entries and ": 3, total 2,250.75 " in said(fixed)[0], said(fixed))
        t.check(g, f"{kind}: every corrected entry is logged with the date it had",
                log("update", entries) == [(entry, updater.user.id, "2025-07-03") for entry in entries], log("update", entries))

        # ── What a correction may do is what each entry needs ────────────────
        version = seen(entries[0])["version"]
        refused("the version of an old screen is refused", clerk, form(all_lines(), entry=entries[0], version=group["version"]),
                "changed after you opened them")
        refused("adding an amount needs the create permission", updater,
                form(all_lines() + [("", "5", "More")], entry=entries[0], version=version), "permission")
        refused("taking one out needs the delete permission", creator,
                form(all_lines()[:2], entry=entries[0], version=version), "permission")
        refused("a correction needs the update permission", viewer, form(all_lines(), entry=entries[0], version=version),
                "permission")
        refused("several amounts need the create permission", updater, form([("", "5", "a"), ("", "6", "b")]), "permission")
        refused("a view-only member saves nothing", view_only, form([("", "5", "a"), ("", "6", "b")]), "permission")
        refused("deleting them needs the delete permission", creator,
                form([], entry=entries[0], version=version, action="delete_group"), "permission", kept=False)
        before = count()
        t.check(g, f"{kind}: someone without the screen cannot read or save a group",
                stranger.get(f"{page}group/", {"current_id": entries[0]}).status_code in (302, 403)
                and stranger.post(page, form([("", "5", "a"), ("", "6", "b")])).status_code in (302, 403) and count() == before)
        company.disabled_features = [page.split("/")[1]]
        company.save(update_fields=["disabled_features"])
        t.check(g, f"{kind}: nor can a company without the module",
                clerk.get(f"{page}group/", {"current_id": entries[0]}).status_code in (302, 403)
                and clerk.post(page, form([("", "5", "a"), ("", "6", "b")])).status_code in (302, 403) and count() == before)
        company.disabled_features = []
        company.save(update_fields=["disabled_features"])

        # ── What cannot be saved ─────────────────────────────────────────────
        two = [("", "5", "first"), ("", "0", "</script><b>")]
        refused("a bad amount is named", clerk, form(two), "Amount 2: Enter an amount greater than zero.")
        refused("a party that does not exist", clerk, form([("", "5", "a"), ("", "6", "b")], party=f"NOBODY {t.tag}"),
                "No such party exists")
        refused("no party", clerk, form([("", "5", "a"), ("", "6", "b")], party=""), "party", )
        refused("a date in the future", clerk,
                form([("", "5", "a"), ("", "6", "b")], when=(date.today() + timedelta(days=2)).isoformat()), "future")
        refused("no date", clerk, form([("", "5", "a"), ("", "6", "b")], when=""), "Invalid date")
        refused("more than 20 amounts", clerk, form([("", "5", "a")] * 21), "20 amounts at most")
        refused("a file of the wrong type", clerk, form([("", "5", "a"), ("", "6", "b")], attachment_pdf=SimpleUploadedFile(
            "bill.txt", b"text", content_type="text/plain")), "PDF")
        urdu = member(*may("view", "create"), language="ur").post(page, form(two))
        answer = said(urdu)
        t.check(g, f"{kind}: a refusal is worded in the person's language",
                len(answer) == 1 and "2" in answer[0] and not re.search(r"[A-Za-z]{4}", answer[0]), answer)

        # ── Add one, take one out with its file, then delete the rest ────────
        changed = clerk.post(page, form(all_lines({entries[1]: ("40", "Less")})[1:] + [("", "60", "Forgotten")],
                                        entry=entries[0], version=seen(entries[0])["version"]))
        added = newest(1)[0]
        t.check(g, f"{kind}: one save changes one, adds one and takes one out",
                changed.status_code == 302
                and [row[:3] for row in rows(entries + [added])] == [(entries[1], D(40), "Less"), (entries[2], D("250.75"), ""),
                                                                    (added, D(60), "Forgotten")], said(changed))
        t.check(g, f"{kind}: the one taken out takes its file with it, and all three are logged",
                not t.q("SELECT 1 FROM document_attachments WHERE document_type = %s AND document_id = %s", [kind, entries[0]])
                and [row[0] for row in log("delete", [entries[0]])] == [entries[0]]
                and [row[0] for row in log("create", [added])] == [added]
                and len(log("update", [entries[1]])) == 2 and len(log("update", [entries[2]])) == 1)
        left = [entries[1], entries[2], added]
        version = seen(added)["version"]
        refused("deleting from an old screen", clerk, form([], entry=added, version="old", action="delete_group"),
                "changed after you opened them", kept=False)
        gone = clerk.post(page, form([], entry=added, version=version, action="delete_group"))
        t.check(g, f"{kind}: Delete all deletes every one of them and no other",
                gone.status_code == 302 and not rows(left) and len(rows(one)) == 1 and said(gone)[0].endswith(": 3.")
                and [row[0] for row in log("delete", left)] == sorted(left), said(gone))
        t.check(g, f"{kind}: an entry that is gone has no group", clerk.get(
            f"{page}group/", {"current_id": added}).json() == {"group": None}
            and clerk.get(f"{page}group/", {"current_id": "x' OR 1=1"}).json() == {"group": None})

    check_applied_entry(t, clerk, said)
    t.assert_tb(g, "entry groups over HTTP")
    company.disabled_features, company.is_suspended = disabled_features, suspended
    company.save(update_fields=["disabled_features", "is_suspended"])
    for user in users:
        user.is_active = False
        user.save(update_fields=["is_active"])


def check_applied_entry(t, clerk, said):
    """An entry applied to an invoice keeps its party; the refusal names the entry and its amount."""
    allocations = t.one("SELECT invoice_allocations_enabled()")
    toggle = "SELECT set_invoice_allocations_enabled(%s, 'entry group test', 'disposable fixture')"
    t.exec(toggle, [True])
    try:
        customer, other, vendor = t.add_party("Customer"), t.add_party("Customer"), t.add_party("Vendor")
        serials = t.serials("EGH", 1)
        _, item = t.purchase(vendor, serials, unit_price=90)
        invoice = t.sale(customer, serials, unit_price=5000, item_name=item)
        if not t.one("SELECT verified FROM invoice_allocation_documents WHERE kind='sale' AND id=%s", [invoice]):
            t.exec("SELECT review_invoice_allocation_document('sale', %s, 'fixture', 'reviewed test history')", [invoice])
        created = t.call_json("SELECT create_entry_group('receipt', %s::jsonb)", [json.dumps({
            "party_name": customer, "entry_date": "2025-07-03", "created_by_id": t.user_id,
            "lines": [{"amount": "100", "note": ""}, {"amount": "1200", "note": ""}]})])["created"]
        t.exec("SELECT apply_invoice_allocation('receipt', %s, 'sale', %s, 50, %s, '', %s)",
               [created[1], invoice, t.user_id, str(uuid4())])
        group = clerk.get("/receipts/receipt/group/", {"current_id": created[0]}).json()["group"]
        response = clerk.post("/receipts/receipt/", {
            "action": "submit", "current_id": created[0], "group_version": group["version"], "receipt_date": "2025-07-03",
            "search_name": other, "line_id": created, "line_amount": ["100", "1200"], "line_note": ["", ""]})
        t.check(GROUP, "an entry applied to an invoice is named when the group cannot move", said(response) == [
            f"Entry #{created[1]}, 1,200.00: Unapply the affected allocations before changing this voucher."], said(response))
        t.check(GROUP, "and neither entry moved",
                clerk.get("/receipts/receipt/group/", {"current_id": created[0]}).json()["group"] == group)
    finally:
        t.exec(toggle, [allocations])


if __name__ == "__main__":
    if not PATCH.is_file():
        print("Leaving out the entry group screens: this build does not have them.")
        sys.exit(0)
    import os
    import django
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
