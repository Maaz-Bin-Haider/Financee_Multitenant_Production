#!/usr/bin/env python3
"""What prints on the PDF of a sale invoice, through the real screens: the company's details and ready
texts on the Settings page, the note and texts of each sale, and the details the PDF asks for.

How the PDF itself is drawn is in tests/test_sale_invoice_pdf.js.
"""

from datetime import date
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "tenancy/sql/add_invoice_pdf.sql"
GROUP = "invoice PDF"
SALE, OPEN, DETAILS = "/sale/sales/", "/sale/get-sale/", "/sale/invoice-pdf/"
SETTINGS, SAVE = "/settings/", "/settings/invoice-pdf/"
DAY = "2025-07-03"


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    g = GROUP
    company = Company.objects.get(schema_name=t.schema)
    features, suspended = company.disabled_features, company.is_suspended
    walk_in = t.one("SELECT walk_in_payments_enabled()")
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    users = []

    def switches(*off):
        Company.objects.filter(pk=company.pk).update(disabled_features=list(off), is_suspended=False)

    def member(*codenames, view_only=False, language=None):
        user = get_user_model().objects.create(username=f"pdf_{uuid4().hex[:16]}")
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=company)
        users.append(user)
        session = Client(SERVER_NAME=host)
        session.force_login(user)
        if language:
            session.cookies[settings.LANGUAGE_COOKIE_NAME] = language
        return session

    selling = ("view_sale", "create_sale", "update_sale", "delete_sale")
    manager = member(*selling, "manage_invoice_pdf")
    clerk = member(*selling)
    creator = member("view_sale", "create_sale")
    viewer = member(*selling, "manage_invoice_pdf", view_only=True)
    stranger = member("view_purchase")
    urdu = member(*selling, "manage_invoice_pdf", language="ur")

    def post(session, url, payload, **headers):
        return session.post(url, json.dumps(payload), content_type="application/json", **headers)

    def held():
        return json.loads(t.one("SELECT invoice_pdf_settings_json()::text"))

    def save(session=manager, **changes):
        return post(session, SAVE, {**held(), **changes})

    def books():
        return t.q("SELECT (SELECT count(*) FROM salesinvoices), (SELECT count(*) FROM journalentries), "
                   "(SELECT COALESCE(max(line_id), 0) FROM journallines), (SELECT COALESCE(sum(debit), 0) FROM journallines), "
                   "(SELECT count(*) FROM stockmovements), (SELECT count(*) FROM soldunits), "
                   "(SELECT count(*) FROM purchaseunits WHERE in_stock)")[0]

    def opened(sale, session=clerk):
        return session.get(OPEN, {"action": "current", "current_id": sale}).json()

    def refused(name, response, words, status=None):
        answer = response.json()
        t.check(g, name, answer.get("success") is False and words in answer.get("message", "")
                and (status is None or response.status_code == status), (response.status_code, answer))

    try:
        switches()
        t.exec("DELETE FROM invoice_pdf_sale_notes")
        t.exec("DELETE FROM invoice_pdf_texts")
        t.exec("DELETE FROM invoice_pdf_settings")

        # ── The Settings page ───────────────────────────────────────────────
        t.check(g, "a company starts with no details and no ready text",
                {**held(), "version": None} == {"address": "", "phone": "", "email": "", "texts": [], "version": None}, held())
        card = b'id="invoicePdfForm"'
        t.check(g, "the card is on the Settings page of a user with the right only",
                [card in session.get(SETTINGS).content for session in (manager, clerk, viewer, stranger)]
                == [True, False, False, False])
        t.check(g, "everyone keeps the rest of the page",
                all(b'id="displayLanguage"' in session.get(SETTINGS).content for session in (manager, clerk, viewer, stranger)))
        for who, session in (("without the right", clerk), ("who may only look", viewer)):
            refused(f"a user {who} cannot change the details", save(session, address="Elsewhere"), "permission", 403)
        t.check(g, "the details are saved with a POST only", manager.get(SAVE).status_code == 405)
        t.check(g, "a visitor is sent to the login", post(Client(SERVER_NAME=host), SAVE, {}).status_code in (302, 401, 403))

        texts = [{"text_id": None, "title": " Warranty ", "body": "12 months.\r\nNot for water damage. ", "on_new_sales": True},
                 {"text_id": None, "title": "Returns", "body": "Within 3 days.", "on_new_sales": False},
                 {"text_id": None, "title": "بینک", "body": "اکاؤنٹ نمبر 123 </script><b>&", "on_new_sales": False}]
        saved = save(address=" Shop 12 \nMain Market ", phone=" 0300 0000000 ", email="sales@example.com", texts=texts).json()
        kept = held()
        t.check(g, "details and texts are saved together, without the spaces around them", saved.get("success")
                and saved["settings"] == kept and (kept["address"], kept["phone"], kept["email"])
                == ("Shop 12 \nMain Market", "0300 0000000", "sales@example.com")
                and [(x["title"], x["body"], x["on_new_sales"]) for x in kept["texts"]]
                == [("Warranty", "12 months.\nNot for water damage.", True), ("Returns", "Within 3 days.", False),
                    ("بینک", "اکاؤنٹ نمبر 123 </script><b>&", False)], saved)
        warranty, returns, bank = (x["text_id"] for x in kept["texts"])
        page = manager.get(SETTINGS).content.decode()
        shown = re.search(r'<script id="invoice-pdf-data"[^>]*>(.*?)</script>', page, re.S)
        t.check(g, "the page carries what is saved, and no text can break out of it",
                shown is not None and json.loads(shown[1]) == kept and "</script><b>&" not in page)

        old = kept["version"]
        for name, changes, words in (
            ("an address of four lines", {"address": "a\nb\nc\nd"}, "at most 200 characters on 3 lines"),
            ("an address too long", {"address": "a" * 201}, "at most 200 characters"),
            ("a phone line too long", {"phone": "1" * 81}, "at most 80 characters"),
            ("an email that is none", {"email": "sales@example"}, "valid email"),
            ("a text without wording", {"texts": [{"title": "Warranty", "body": " \n "}]}, "needs a title and its wording"),
            ("a text without a title", {"texts": [{"title": "", "body": "Words"}]}, "needs a title and its wording"),
            ("a title too long", {"texts": [{"title": "t" * 41, "body": "Words"}]}, "at most 40 characters"),
            ("a text too long", {"texts": [{"title": "T", "body": "w" * 1001}]}, "at most 1000 characters"),
            ("two texts of one title", {"texts": [{"title": "Same", "body": "1"}, {"title": "same ", "body": "2"}]}, "same title"),
            ("thirteen texts", {"texts": [{"title": f"T{n}", "body": "w"} for n in range(13)]}, "At most 12"),
            ("texts that are no list", {"texts": {"title": "T"}}, "At most 12"),
            ("a text of another number", {"texts": [{"text_id": bank + 1000, "title": "T", "body": "w"}]}, "Open the page again"),
            ("one text twice", {"texts": [{"text_id": bank, "title": "A", "body": "w"}, {"text_id": bank, "title": "B", "body": "w"}]},
             "Open the page again"),
            ("a number that is none", {"texts": [{"text_id": "x", "title": "T", "body": "w"}]}, "not valid"),
            ("a save from an old page", {"version": "old", "phone": "1"}, "Someone else changed these settings"),
        ):
            refused(f"{name} is refused", save(**changes), words, 400)
            t.check(g, f"{name} changes nothing", held() == kept, held())
        t.check(g, "a save that is no JSON object is refused", [post(manager, SAVE, []).status_code,
                manager.post(SAVE, "x", content_type="application/json").status_code] == [400, 400] and held() == kept)
        said = post(urdu, SAVE, {**held(), "email": "x"}).json()["message"]
        t.check(g, "a refusal is in the user's language", "ای میل" in said and "email" not in said, said)

        # ── What the PDF asks for ───────────────────────────────────────────
        customer = t.add_party("Customer")
        t.exec("UPDATE parties SET contact_info = %s, address = %s WHERE party_name = %s",
               ["0321 0000000", "Hall Road, Lahore", customer])
        t.ensure_cash_sale_party()
        t.exec("UPDATE parties SET contact_info = 'Till 1', address = 'Counter' WHERE party_name = 'Cash Sale' AND is_cash")
        details = clerk.get(DETAILS, {"party": f" {customer.lower()} "}).json()
        t.check(g, "the PDF gets the company's name and details and the customer's phone and address", details == {
            "success": True, "company": {"name": company.name, "address": "Shop 12 \nMain Market", "phone": "0300 0000000",
                                         "email": "sales@example.com"},
            "customer": {"phone": "0321 0000000", "address": "Hall Road, Lahore"}}, details)
        nobody = {"phone": "", "address": ""}
        cash_party = t.one("SELECT COALESCE(bool_or(is_cash), false) FROM parties WHERE party_name = 'Cash Sale'")
        t.check(g, "an unknown name, no name and the cash party have none",
                [clerk.get(DETAILS, {"party": name}).json()["customer"] for name in ("Nobody at all", "", "Cash Sale")][:3 if cash_party else 2]
                == [nobody] * (3 if cash_party else 2))
        t.check(g, "only a user who may see sales gets them",
                "customer" not in stranger.get(DETAILS, {"party": customer}, HTTP_X_REQUESTED_WITH="XMLHttpRequest").content.decode())

        # ── A sale with notes ───────────────────────────────────────────────
        vendor = t.add_party("Vendor")
        item = t.add_item(sale_price=150)
        pieces = t.serials("PDF", 12)
        t.purchase(vendor, pieces, unit_price=100, item_name=item)

        def body(serials, sale=None, notes=None, price=150, party=customer, **more):
            payload = {"party_name": party, "sale_date": DAY, "action": "submit", "description": "inside only", "sale_type": "credit",
                       "items": [{"item_name": item, "qty": len(serials), "unit_price": price, "serials": serials}], **more}
            if sale:
                payload["sale_id"] = sale
            if notes is not None:
                payload["pdf_notes"] = notes
            return payload

        def sell(session=clerk, **what):
            return post(session, SALE, body(**what)).json()

        screen = clerk.get(SALE).content.decode()
        offered = re.search(r'<script id="invoice-notes-data"[^>]*>(.*?)</script>', screen, re.S)
        t.check(g, "the sale screen has the box and every ready text", 'id="invoice_note"' in screen and offered is not None
                and json.loads(offered[1])["texts"] == kept["texts"] and "js/sale_invoice_pdf" in screen)

        before = books()
        first = sell(serials=pieces[:2], notes={"note": " Deliver before 5.\r\nAsk for Bilal. ", "text_ids": [returns, warranty]})
        first_id = first.get("sale_id")
        after = books()
        wanted = {"note": "Deliver before 5.\nAsk for Bilal.", "texts": [
            {"text_id": returns, "title": "Returns", "body": "Within 3 days."},
            {"text_id": warranty, "title": "Warranty", "body": "12 months.\nNot for water damage."}]}
        t.check(g, "a sale is saved with its note and texts, in the order sent", first.get("success") and opened(first_id)["pdf_notes"] == wanted,
                opened(first_id).get("pdf_notes"))
        plain = sell(serials=pieces[2:4])["sale_id"]
        t.check(g, "they change nothing in the books: the same sale without them posts the same",
                [b - a for a, b in zip(before, after)] == [b - a for a, b in zip(after, books())], (before, after, books()))
        t.check(g, "a sale sent without them has none", opened(plain)["pdf_notes"] == {"note": "", "texts": []}
                and t.one("SELECT count(*) FROM invoice_pdf_sale_notes WHERE sales_invoice_id = %s", [plain]) == 0)
        t.check(g, "the description stays inside", opened(first_id)["description"] == "inside only"
                and "inside only" not in json.dumps(opened(first_id)["pdf_notes"]))

        # Only the note changes: the invoice is not written again.
        still = books()
        changed = sell(serials=pieces[:2], sale=first_id, notes={"note": "Call first", "text_ids": [returns, warranty]})
        t.check(g, "a change of the note alone leaves the invoice and its journal as they are", changed.get("success")
                and opened(first_id)["pdf_notes"] == {**wanted, "note": "Call first"} and books() == still, (changed, still, books()))
        t.check(g, "a change of the sale without notes keeps them", sell(serials=pieces[:2], sale=first_id, price=160).get("success")
                and opened(first_id)["pdf_notes"] == {**wanted, "note": "Call first"} and float(opened(first_id)["total_amount"]) == 320)
        t.check(g, "a change of both saves both", sell(serials=pieces[:2], sale=first_id, price=170,
                                                      notes={"note": "Both", "text_ids": [warranty]}).get("success")
                and opened(first_id)["pdf_notes"] == {"note": "Both", "texts": wanted["texts"][1:]}
                and float(opened(first_id)["total_amount"]) == 340)

        # ── A text changed or deleted later ─────────────────────────────────
        t.check(g, "a text is corrected, one deleted, one added and the order changed in one save", save(texts=[
            {"text_id": bank, "title": "Bank", "body": "New account.", "on_new_sales": True},
            {"text_id": warranty, "title": "Warranty", "body": "6 months only.", "on_new_sales": True},
            {"title": "Thanks", "body": "Come again."}]).json().get("success")
            and [(x["text_id"], x["body"]) for x in held()["texts"]][:2] == [(bank, "New account."), (warranty, "6 months only.")]
            and returns not in [x["text_id"] for x in held()["texts"]] and len(held()["texts"]) == 3, held())
        t.check(g, "a saved invoice keeps the wording it was saved with", opened(first_id)["pdf_notes"]["texts"] == wanted["texts"][1:])
        t.check(g, "also when it is saved again", sell(serials=pieces[:2], sale=first_id, price=175,
                                                      notes={"note": "", "text_ids": [bank, warranty]}).get("success")
                and [x["body"] for x in opened(first_id)["pdf_notes"]["texts"]] == ["New account.", "12 months.\nNot for water damage."])
        second = sell(serials=pieces[4:5], notes={"note": "", "text_ids": [warranty]})["sale_id"]
        t.check(g, "a new invoice takes the new wording", opened(second)["pdf_notes"]["texts"][0]["body"] == "6 months only.")
        t.exec("UPDATE invoice_pdf_sale_notes SET texts = texts || jsonb_build_array(jsonb_build_object('text_id', %s, 'title', 'Returns', "
               "'body', 'Within 3 days.')) WHERE sales_invoice_id = %s", [returns, second])
        t.check(g, "a deleted text stays on the invoice that has it", sell(serials=pieces[4:5], sale=second, price=155, notes={
            "note": "", "text_ids": [warranty, returns]}).get("success") and len(opened(second)["pdf_notes"]["texts"]) == 2)

        # ── Refusals save nothing ───────────────────────────────────────────
        for name, notes, words in (
            ("a deleted text newly ticked", {"note": "", "text_ids": [returns]}, "Untick it and save again"),
            ("a note too long", {"note": "n" * 1001, "text_ids": []}, "at most 1000 characters"),
            ("texts that are no list", {"note": "", "text_ids": "1"}, "from the list"),
            ("a text that is no number", {"note": "", "text_ids": ["1"]}, "from the list"),
            ("a note that is no text", {"note": 5, "text_ids": []}, "from the list"),
            ("notes that are no object", ["x"], "from the list"),
        ):
            still = books()
            answer = sell(serials=pieces[5:6], notes=notes)
            t.check(g, f"{name} is refused in plain words, and the sale with it", answer.get("success") is False
                    and words in answer["message"] and books() == still, answer)
            answer = sell(serials=pieces[2:4], sale=plain, price=199, notes=notes)
            t.check(g, f"{name}: a saved sale stays as it was", answer.get("success") is False and words in answer["message"]
                    and books() == still and float(opened(plain)["total_amount"]) == 300, answer)
        answer = sell(serials=pieces[2:4], sale=plain, session=creator, notes={"note": "mine", "text_ids": []})
        t.check(g, "a user who may not change sales cannot change their notes", not answer.get("success")
                and opened(plain)["pdf_notes"]["note"] == "", answer)

        # ── One press, a returned piece, an empty note, a deleted sale ──────
        key = {"HTTP_X_SAVE_KEY": uuid4().hex}
        twice = [post(clerk, SALE, body(pieces[5:6], notes={"note": "once", "text_ids": []}), **key).json() for _ in range(2)]
        t.check(g, "one press of Save makes one sale with its note", twice[0].get("success") and twice[0] == twice[1]
                and opened(twice[0]["sale_id"])["pdf_notes"]["note"] == "once", twice)
        t.sale_return(customer, [pieces[0]])
        still = books()
        answer = sell(serials=pieces[:2], sale=first_id, price=175, notes={"note": "One came back", "text_ids": []})
        t.check(g, "an invoice with a returned piece still takes a note", answer.get("success")
                and opened(first_id)["pdf_notes"] == {"note": "One came back", "texts": []} and books() == still, answer)
        sell(serials=pieces[:2], sale=first_id, price=175, notes={"note": " ", "text_ids": []})
        t.check(g, "an emptied note is gone", opened(first_id)["pdf_notes"] == {"note": "", "texts": []}
                and t.one("SELECT count(*) FROM invoice_pdf_sale_notes WHERE sales_invoice_id = %s", [first_id]) == 0)
        gone = post(clerk, SALE, {"action": "delete", "sale_id": twice[0]["sale_id"]}).json()
        t.check(g, "a deleted sale takes its note with it", gone.get("success")
                and t.one("SELECT count(*) FROM invoice_pdf_sale_notes WHERE sales_invoice_id = %s", [twice[0]["sale_id"]]) == 0, gone)

        # ── A walk-in sale that is already paid ─────────────────────────────
        till_bank = t.add_party("Both")
        t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(till_bank)])
        t.exec("INSERT INTO walk_in_payment_settings VALUES (true, true) ON CONFLICT (singleton) DO UPDATE SET enabled = true")
        paid = sell(serials=pieces[6:7], party="", sale_type="cash", sale_date=date.today().isoformat(),
                    notes={"note": "Paid at the till", "text_ids": [bank]},
                    walk_in_payment={"request_key": str(uuid4()), "cash": "50.00", "bank": "100.00", "confirmed": True,
                                     "bank_key": f"{t.schema}:{t.party_id(till_bank)}", "reference": "TEST"})
        t.check(g, "a paid walk-in sale is saved with its note", paid.get("success")
                and opened(paid["sale_id"])["pdf_notes"]["note"] == "Paid at the till", paid)
        if paid.get("success"):
            still = books()
            note = {"action": "save_payment_note", "sale_id": paid["sale_id"], "description": "d"}
            answer = post(clerk, SALE, {**note, "pdf_notes": {"note": "Later", "text_ids": []}}).json()
            t.check(g, "its note can be changed later, and only that", answer.get("success") and books() == still
                    and opened(paid["sale_id"])["pdf_notes"] == {"note": "Later", "texts": []}, answer)
            refused("its note follows the same rules", post(clerk, SALE, {**note, "description": "x", "pdf_notes": {"note": "n" * 1001}}),
                    "at most 1000 characters", 400)
            t.check(g, "a refused note leaves the description too", opened(paid["sale_id"])["description"] == "d")

        # ── A sale made from a draft ────────────────────────────────────────
        drafter = member("view_draft_invoice", "create_draft_invoice", "confirm_draft_invoice", *selling)
        draft = t.exec("SELECT create_draft(%s,%s,%s::jsonb,%s)", [t.party_id(customer), DAY, json.dumps(
            [{"item_name": item, "qty": 2, "unit_price": 150, "serials": pieces[7:9]}]), t.user_id])
        convert = {"draft_invoice_id": draft, "invoice_date": DAY,
                   "items": [{"item_name": item, "qty": 1, "unit_price": 150, "serials": pieces[7:8]}]}
        made = post(drafter, "/draft/convert/", convert).json()
        t.check(g, "a confirmed draft gets the texts that come ticked on every new sale", made.get("success")
                and opened(made["sales_invoice_id"])["pdf_notes"]
                == {"note": "", "texts": [{key: x[key] for key in ("text_id", "title", "body")} for x in held()["texts"][:2]]}, made)

        # ── Switched off for the company ────────────────────────────────────
        for off in ("pdf_export.invoice_notes", "pdf_export.documents", "pdf_export"):
            switches(off)
            screen, holding = clerk.get(SALE).content.decode(), opened(second)
            t.check(g, f"{off} off: no box, and an opened sale carries none", 'id="invoice_note"' not in screen
                    and "pdf_notes" not in holding, holding)
            answer = sell(serials=pieces[4:5], sale=second, price=155, notes={"note": "ignored", "text_ids": []})
            t.check(g, f"{off} off: a sale saves and leaves its notes alone", answer.get("success")
                    and t.one("SELECT note FROM invoice_pdf_sale_notes WHERE sales_invoice_id = %s", [second]) == "", answer)
            documents = off == "pdf_export.invoice_notes"
            page = manager.get(SETTINGS).content
            t.check(g, f"{off} off: the Settings page keeps the company's details only while invoices are printed",
                    (card in page) == documents and b'id="invoicePdfList"' not in page
                    and clerk.get(DETAILS, {"party": customer}).status_code == (200 if documents else 403))
        switches("pdf_export.invoice_notes")
        ready = held()["texts"]
        answer = save(phone="042 000", texts=[]).json()
        t.check(g, "with the notes off the details are saved and the texts stay", answer.get("success")
                and held()["phone"] == "042 000" and held()["texts"] == ready, answer)
        switches()
        t.check(g, "and nothing was lost", len(opened(second)["pdf_notes"]["texts"]) == 2)
        t.assert_tb(g, "after every sale with notes")
    finally:
        t.exec("DELETE FROM invoice_pdf_sale_notes")
        t.exec("DELETE FROM invoice_pdf_texts")
        t.exec("DELETE FROM invoice_pdf_settings")
        t.exec("UPDATE walk_in_payment_settings SET enabled = %s", [walk_in])
        Company.objects.filter(pk=company.pk).update(disabled_features=features, is_suspended=suspended)


if __name__ == "__main__":
    if not PATCH.is_file():
        print("Leaving out the invoice PDF: this build does not have its notes and ready texts.")
        sys.exit(0)
    import os
    import django
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    django.setup()
    sys.exit(standalone(run, GROUP))
