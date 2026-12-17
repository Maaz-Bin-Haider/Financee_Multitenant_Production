#!/usr/bin/env python3
"""A document and its files are saved together, or not at all.

The disk that keeps the files is full: a sale, purchase, return, payment, receipt or contra entry
sent with a file is not saved, and the person is told so in plain words. A correction that cannot
keep its new file changes nothing, and the file it has stays. Both for a company that works by
serial number and for one with automatic serials.
"""

from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
GROUP = "document files"
DATE = "2025-07-01"
KINDS = {"sale": "salesinvoices", "purchase": "purchaseinvoices", "sale_return": "salesreturns",
         "purchase_return": "purchasereturns", "payment": "payments", "receipt": "receipts", "contra": "contra_entries"}
KEYS = {"sale": "sales_invoice_id", "purchase": "purchase_invoice_id", "sale_return": "sales_return_id",
        "purchase_return": "purchase_return_id", "payment": "payment_id", "receipt": "receipt_id", "contra": "contra_id"}


def run(t, automatic):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.messages import get_messages
    from django.core.cache import cache
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client
    from tenancy.models import Company, Membership

    g = f"{GROUP}, {'automatic serials' if automatic else 'by serial'}"
    user = get_user_model().objects.create(username=f"files_{uuid4().hex[:16]}", is_superuser=True)
    Membership.objects.create(user=user, company=Company.objects.get(schema_name=t.schema))
    session = Client(SERVER_NAME=next((v.lstrip(".") for v in settings.ALLOWED_HOSTS if v not in ("*", "")), "localhost"))
    session.force_login(user)
    cache.clear()
    store = Path(settings.PRIVATE_MEDIA_ROOT) / "document_attachments"

    def pdf(text):
        return SimpleUploadedFile("bill.pdf", b"%PDF-1.4\n" + text.encode() + b"\n%%EOF\n", content_type="application/pdf")

    def png():
        return SimpleUploadedFile("photo.png", b"\x89PNG\r\n\x1a\nphoto", content_type="image/png")

    def send(kind, data, **files):
        """Save a document the way its screen does; returns what the person is told."""
        url = {"sale": "/sale/sales/", "purchase": "/purchase/purchasing/",
               "sale_return": "/saleReturn/create-sale-return/", "purchase_return": "/purchaseReturn/create-purchase-return/",
               "payment": "/payments/payment/", "receipt": "/receipts/receipt/", "contra": "/contra/contra/"}[kind]
        data = {"action": "submit", **data}
        names = {f"attachment_{name}": file for name, file in files.items()}
        if kind in ("payment", "receipt", "contra"):
            response = session.post(url, {**data, **names})
            told = [(m.tags, str(m)) for m in get_messages(response.wsgi_request)]
            session.cookies.pop("messages", None)
            return all("success" in tags for tags, _ in told) and bool(told), " ".join(text for _, text in told)
        response = session.post(url, {"payload": json.dumps(data), **names})
        body = response.json()
        return body["success"], body["message"]

    def full_disk(*good):
        """Every file after the first len(good) cannot be written."""
        from attachments import utils
        write, left = utils._write_upload, list(good)

        def stop(upload, path):
            if left:
                left.pop()
                return write(upload, path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"half")  # what a full disk leaves behind
            raise OSError(28, "No space left on device")
        return patch("attachments.utils._write_upload", side_effect=stop)

    def books():
        return [t.q(f"SELECT * FROM {table} ORDER BY 1") for table in (
            "journalentries", "journallines", "stockmovements", "purchaseunits", "soldunits", *KINDS.values(), "document_attachments")]

    def stored():
        return sorted(str(path.relative_to(store)) for path in store.rglob("*") if path.is_file()) if store.exists() else []

    vendor, customer = t.add_party("Vendor"), t.add_party("Customer")
    both, other = t.add_party("Both"), t.add_party("Both")
    item = t.add_item()
    phones = [] if automatic else t.serials("FILE", 12)

    def pieces(first, last, price, kind="sale"):
        if automatic:
            return [{"item_name": item, "qty": last - first, "unit_price": price}]
        row = {"item_name": item, "qty": last - first, "unit_price": price, "serials": phones[first:last]}
        if kind == "purchase":
            row["serials"] = [{"serial": serial, "comment": ""} for serial in row["serials"]]
        return [row]

    def back(document, first, last):
        if automatic:
            return {"lines": [{"invoice_id" if document == "sale" else "bill_id": t.one(f"SELECT min({KEYS[document]}) FROM {KINDS[document]}"),
                               "item_name": item, "qty": last - first}]}
        return {"serials": phones[first:last]}

    saved, told = send("purchase", {"party_name": vendor, "purchase_date": DATE, "purchase_type": "credit",
                                    "items": pieces(0, 8, 100, "purchase")})
    t.check(g, "a bill without a file is saved as before", saved, told)
    saved, told = send("sale", {"party_name": customer, "sale_date": DATE, "sale_type": "credit", "force": True,
                                "items": pieces(0, 3, 150)})
    t.check(g, "a sale without a file is saved as before", saved, told)

    new = {
        "sale": {"party_name": customer, "sale_date": DATE, "sale_type": "credit", "force": True, "items": pieces(3, 4, 150)},
        "purchase": {"party_name": vendor, "purchase_date": DATE, "purchase_type": "credit", "items": pieces(8, 10, 90, "purchase")},
        "sale_return": {"party_name": customer, "return_date": DATE, **back("sale", 0, 1)},
        "purchase_return": {"party_name": vendor, "return_date": DATE, **back("purchase", 5, 6)},
        "payment": {"current_id": "", "payment_date": DATE, "search_name": vendor, "amount": "10", "description": "files"},
        "receipt": {"current_id": "", "receipt_date": DATE, "search_name": customer, "amount": "10", "description": "files"},
        "contra": {"current_id": "", "contra_date": DATE, "from_search_name": both, "to_search_name": other,
                   "amount": "10", "description": "files"},
    }
    sale_kinds = {**new, "cash sale": {"sale_date": DATE, "sale_type": "cash", "party_name": "", "force": True,
                                       "items": pieces(3, 4, 150)}}
    for name, data in sale_kinds.items():
        kind = "sale" if name == "cash sale" else name
        label = name.replace("_", " ")
        before, files = books(), stored()
        with full_disk():
            saved, told = send(kind, data, pdf=pdf(name))
        t.check(g, f"{label}: a file that cannot be stored saves nothing", not saved and books() == before, told)
        t.check(g, f"{label}: and the person is told what to do",
                "could not be stored, so nothing was saved" in told and "space" not in told, told)
        with full_disk("image"):
            saved, told = send(kind, data, image=png(), pdf=pdf(name))
        t.check(g, f"{label}: with two files, the one already written is taken away again",
                not saved and books() == before and stored() == files, (told, stored()))

    # ── the same documents once there is room, and then their corrections ─────
    for kind, data in new.items():
        label, table, key = kind.replace("_", " "), KINDS[kind], KEYS[kind]
        saved, told = send(kind, data, pdf=pdf("first"))
        number = t.one(f"SELECT max({key}) FROM {table}")
        kept = t.q("SELECT storage_path, original_name FROM document_attachments WHERE document_type=%s AND document_id=%s",
                   [kind, number])
        t.check(g, f"{label}: with room on the disk it is saved with its file",
                saved and len(kept) == 1 and (store / kept[0][0]).exists(), (told, kept))
        change = {**data, "description": "changed"}
        change[{"sale": "sale_id", "purchase": "purchase_id", "sale_return": "return_id", "purchase_return": "return_id"}
               .get(kind, "current_id")] = str(number)
        if kind in ("payment", "receipt", "contra"):
            change["amount"] = "12"
        before, files = books(), stored()
        with full_disk():
            saved, told = send(kind, change, pdf=pdf("second"))
        t.check(g, f"{label}: a correction whose new file cannot be stored changes nothing and keeps the first file",
                not saved and "could not be stored" in told and books() == before and stored() == files
                and b"first" in (store / kept[0][0]).read_bytes(), told)
        saved, told = send(kind, change, pdf=pdf("second"))
        now = t.q("SELECT storage_path FROM document_attachments WHERE document_type=%s AND document_id=%s", [kind, number])
        t.check(g, f"{label}: corrected with room on the disk, the new file takes the place of the first",
                saved and len(now) == 1 and b"second" in (store / now[0][0]).read_bytes()
                and not (store / kept[0][0]).exists()
                and t.one(f"SELECT description FROM {table} WHERE {key}=%s", [number]) == "changed", (told, now))
    before = books()
    t.check(g, "a file of the wrong kind is refused before anything is saved", not send(
        "sale", {**new["sale"], "items": pieces(6, 7, 150)},
        pdf=SimpleUploadedFile("x.txt", b"hello", content_type="text/plain"))[0] and books() == before)
    t.assert_tb(g, "the books balance")


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    import logging
    import psycopg2
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connection
    from tenancy.models import Company
    from tenancy.utils import reset_search_path
    from _harness import DSN, RUN_TAG, Tester, _print_and_exit

    logging.disable(logging.ERROR)  # the stopped writes are meant
    conn = psycopg2.connect(**DSN)
    conn.autocommit = True
    existing = set(get_user_model().objects.values_list("pk", flat=True))
    actor = get_user_model().objects.order_by("pk").first()
    root, settings.PRIVATE_MEDIA_ROOT = settings.PRIVATE_MEDIA_ROOT, Path(tempfile.mkdtemp(prefix="financee-files-"))
    results, companies = [], []
    try:
        for automatic in (False, True):
            name = f"Document Files {RUN_TAG} {'A' if automatic else 'S'}"
            call_command("provision_tenant", name, all_features=True, stdout=StringIO())
            company = Company.objects.get(name=name)
            companies.append(company)
            t = Tester(conn, company.schema_name, actor.pk, RUN_TAG)
            if not t.has_function("party_opening_account"):
                print("Leaving out the files of documents: this build has the older rules.")
                break
            if automatic:
                # Draft Invoices works on particular serials, so it stays off with the option.
                Company.objects.filter(pk=company.pk).update(disabled_features=["draft_invoices.drafts"])
                t.call_json("SELECT set_auto_serial_settings(%s::jsonb, 'test', 'test')", [json.dumps({"enabled": True})])
            try:
                run(t, automatic)
            except Exception as exc:  # a crashing module is itself a failure
                import traceback
                t.check(GROUP, "module crashed", False,
                        f"{type(exc).__name__}: {exc} | {traceback.format_exc().splitlines()[-3:]}")
            results += [(company.schema_name, r) for r in t.results]
    finally:
        conn.close()
        shutil.rmtree(settings.PRIVATE_MEDIA_ROOT, ignore_errors=True)
        settings.PRIVATE_MEDIA_ROOT = root
        reset_search_path()
        get_user_model().objects.exclude(pk__in=existing).delete()
        for company in companies:
            assert company.name.startswith("Document Files ")
            with connection.cursor() as cursor:
                cursor.execute(f'DROP SCHEMA "{company.schema_name}" CASCADE')
            company.delete()
        reset_search_path()
    return _print_and_exit(results)


if __name__ == "__main__":
    if not (ROOT / "auto_serials").is_dir():
        print("SKIP: the historical runtime predates automatic serials.")
        raise SystemExit(0)
    raise SystemExit(main())
