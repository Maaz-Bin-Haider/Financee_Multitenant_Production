#!/usr/bin/env python3
"""A picture and a PDF attached to a document in the phone app and on the website (mobile/saving.py, attachments/).

* the same answers, documents, files and Team Activity for the seven documents that can have files, for each kind of
  company; a file that is replaced, kept, refused, or deleted with its document;
* one press of Save makes one entry with one file, and a file somebody else attached meanwhile is not written over;
* the same people may open a file, and nobody of another company.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \\
        python tests/suite/test_mobile_files_http.py [serial|quantity|mixed]
"""
import json
from pathlib import Path
import shutil
from unittest import mock
from uuid import uuid4

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile

from _mobile_twins import (
    CUSTOMER, PHONE, VENDOR, Company, Form, Paper, Person, Plain, chk, every_document, twins_run, with_phone_app)

ROOT = Path(settings.PRIVATE_MEDIA_ROOT) / "document_attachments"
RIGHTS = {"sale": "sale", "purchase": "purchase", "sale_return": "sale_return", "purchase_return": "purchase_return",
          "receipt": "receipt", "payment": "payment", "contra": "contra_entry"}


class Upload(SimpleUploadedFile):
    """A file that can be sent twice: once to each company."""

    def read(self, *size):
        self.seek(0)
        return super().read(*size)


def picture(name="photo.png", what="photo", kind="image/png"):
    return {"attachment_image": Upload(name, b"\x89PNG\r\n\x1a\n" + what.encode(), content_type=kind)}


def paper(name="bill.pdf", what="paper", kind="application/pdf"):
    return {"attachment_pdf": Upload(name, b"%PDF-1.4\n" + what.encode() + b"\n%%EOF\n", content_type=kind)}


def sheet(body, **files):
    """What a screen that sends JSON sends when a file goes with it."""
    return Plain({"payload": json.dumps(body), **files})


def files_of(twin, kind, number, person=None):
    """What is attached, and what is in it."""
    who = person or twin.owner
    said = who.get(f"/attachments/{kind}/{number}/")
    if said.status_code != 200:
        return said.status_code
    found = {}
    for name, one in said.json()["attachments"].items():
        for way in ("preview", "download"):
            answer = who.get(f"/attachments/{kind}/{number}/{name}/{way}/")
            found[name, way] = (one["file_name"], one["content_type"], one["file_size"], answer.headers["Content-Disposition"],
                                b"".join(answer.streaming_content))
    return found


LEFT_BEHIND = set()  # by an earlier test, for a company that had the same number


def stored_files(twin):
    folder = ROOT / twin.company.schema_name
    return [path for path in folder.rglob("*") if path.is_file()] if folder.exists() else []


def kept(twin):
    folder = ROOT / twin.company.schema_name
    return sorted((path.parent.relative_to(folder).as_posix(), path.read_bytes()) for path in stored_files(twin)
                  if path not in LEFT_BEHIND)


def same_files(twins, name, kind, number):
    seen = [files_of(twin, kind, number) for twin in twins.both]
    chk(f"{twins.kind}: {name}: the same files, with the same in them", seen[0] == seen[1] and isinstance(seen[1], dict), seen)
    stored = [kept(twin) for twin in twins.both]
    chk(f"{twins.kind}: {name}: and nothing else is stored", stored[0] == stored[1], stored)
    return seen[1]


def documents(twins):
    """kind -> (address, reader, what the page sends for a new one, and to correct it)"""
    def line(serial, price):
        return twins.line(PHONE, 1, price, serial)

    def bill(serial, price, **more):
        made = line(serial, price)
        if made.get("serials"):
            made["serials"] = [{"serial": one, "comment": ""} for one in made["serials"]]
        return {"action": "submit", "party_name": VENDOR, "purchase_date": "2025-12-06", "purchase_type": "credit",
                "description": "", "items": [made], **more}

    def sale(serial, price, **more):
        return {"action": "submit", "sale_id": None, "party_name": CUSTOMER, "sale_date": "2025-12-07", "sale_type": "credit",
                "description": "", "force": True, "items": [line(serial, price)], **more}

    def back(day, party, document, serial, number=None):
        more = ({"lines": [{f"{document}_id": 1, "item_name": PHONE, "qty": 1}]} if twins.kind == "quantity"
                else {"serials": [serial]})
        return {"action": "submit", "return_id": number, "party_name": party, "return_date": day, **more}

    def money(name, sides, amount, number=""):
        return Form({"action": "submit", "current_id": number, f"{name}_date": "2025-12-09", "amount": amount,
                     "description": "", "method": "Cash", **sides})

    both = {"from_search_name": CUSTOMER, "to_search_name": VENDOR}
    return {
        "purchase": ("/purchase/purchasing/", "/purchase/get-purchase/", bill("FL-9", 710), lambda n: bill("FL-9", 720, purchase_id=n)),
        "sale": ("/sale/sales/", "/sale/get-sale/", sale("FL-3", 910), lambda n: sale("FL-3", 920, sale_id=n)),
        "sale_return": ("/saleReturn/create-sale-return/", "/saleReturn/get-sale-return/",
                        back("2025-12-08", CUSTOMER, "invoice", "FL-1"), None),
        "purchase_return": ("/purchaseReturn/create-purchase-return/", "/purchaseReturn/get-purchase-return/",
                            back("2025-12-08", VENDOR, "bill", "FL-5"), None),
        "receipt": ("/receipts/receipt/", "/receipts/receipt/get/", money("receipt", {"search_name": CUSTOMER}, "10"),
                    lambda n: money("receipt", {"search_name": CUSTOMER}, "11", n)),
        "payment": ("/payments/payment/", "/payments/payment/get/", money("payment", {"search_name": VENDOR}, "10"),
                    lambda n: money("payment", {"search_name": VENDOR}, "11", n)),
        "contra": ("/contra/contra/", "/contra/contra/get/", money("contra", both, "10"), lambda n: money("contra", both, "11", n)),
    }


def with_files(body, **files):
    return body | Form(files) if isinstance(body, Form) else sheet(body, **files)


def each(twins, kind, path, reader, new, change):
    name = f"{kind} with files"

    def save(what, body, saved, number=None):
        return twins.save(f"{name}: {what}", path, body, reader=reader, number=number, saved=saved)[1]

    for what, files in (("a picture that is none", picture("photo.txt")), ("a PDF that is none", paper("bill.exe")),
                        ("a picture where the PDF belongs", {"attachment_pdf": picture()["attachment_image"]}),
                        ("a type that does not fit", picture(kind="text/html"))):
        save(what, with_files(new, **files), False)
    with mock.patch("attachments.utils.MAX_IMAGE_SIZE", 3):
        save("a picture that is too large", with_files(new, **picture()), False)
    number = save("both", with_files(new, **picture(), **paper()), True)["id"]
    first = same_files(twins, f"{name}: both", kind, number)
    chk(f"{twins.kind}: {name}: two files", isinstance(first, dict) and len(first) == 4, first)
    if change:
        save("another picture, the PDF stays", with_files(change(number), **picture("later.jpg", "later", "image/jpeg")), True, number)
        now = same_files(twins, f"{name}: another picture", kind, number)
        chk(f"{twins.kind}: {name}: one picture took the other's place", now["image", "preview"][0] == "later.jpg"
            and now["pdf", "preview"] == first["pdf", "preview"], now)
        save("corrected without a file", change(number), True, number)
        chk(f"{twins.kind}: {name}: which leaves both", same_files(twins, f"{name}: corrected", kind, number) == now)
        save("a wrong file in a correction", with_files(change(number), **paper("bill.exe")), False, number)
        chk(f"{twins.kind}: {name}: which changes nothing", same_files(twins, f"{name}: refused", kind, number) == now)
    return number


def seen_by(twins, kind, number):
    """The same people may open them, and nobody of another company."""
    twin, right = twins.app, f"view_{RIGHTS[kind]}"
    for who, rights, may in (("may see such documents", (right,), True), ("may not", (), False)):
        inside, outside = (Person(twin.company, *rights, in_app=app) for app in (True, False))
        seen = files_of(twin, kind, number, inside)
        chk(f"{twins.kind}: {kind}: somebody who {who} {'opens' if may else 'does not open'} its files",
            seen == (files_of(twin, kind, number) if may else 403) and seen == files_of(twin, kind, number, outside), seen)
    for way in ("preview", "download"):
        refused = Person(twin.company, in_app=True).get(f"/attachments/{kind}/{number}/image/{way}/")
        chk(f"{twins.kind}: {kind}: nor by its address ({way})", refused.status_code == 403, refused.status_code)


def strangers(twins, number):
    """Both companies have a payment of this number. A new picture in one of them is not seen in the other."""
    before = files_of(twins.site, "payment", number)
    body = Form({"action": "submit", "current_id": number, "payment_date": "2025-12-09", "amount": "11", "description": "",
                 "method": "Cash", "search_name": VENDOR, **picture(what="ours alone")})
    version = twins.app.owner.get("/payments/payment/get/", action="current", current_id=number).headers["X-Financee-Go-Version"]
    said = twins.app.owner.post("/payments/payment/", body, key=str(uuid4()), version=version)
    ours = files_of(twins.app, "payment", number)
    stranger = Person(twins.site.company, in_app=True, superuser=True)
    chk(f"{twins.kind}: a file of one company never opens in another, by the same number", b"ours alone" in ours["image", "preview"][4]
        and files_of(twins.site, "payment", number, stranger) == before and b"later" in before["image", "preview"][4],
        (said.content, before, ours))


def once_with_a_file(twins):
    """The checks every document has to pass, for one that carries a file."""
    app = twins.app.owner

    def receipt(n, more=0):
        return Form({"action": "submit", "current_id": "", "search_name": CUSTOMER, "receipt_date": "2025-12-10",
                     "amount": f"{100 + n + more}", "description": f"file {n}", "method": "Cash", **picture(what=f"{n}")})
    every_document(twins, Paper(
        kind="receipt", path="/receipts/receipt/", reader="/receipts/receipt/get/", count="SELECT count(*) FROM receipts",
        right="receipt", number="receipt_id", new=receipt, changed=lambda n, number: Form({**receipt(n, 50), "current_id": number}),
        gone=lambda number: ("/receipts/receipt/", Form({"action": "delete", "current_id": number}))))

    key, path = str(uuid4()), "/receipts/receipt/"
    said = app.post(path, receipt(20), key=key).json()
    other = app.post(path, receipt(20) | Form(picture(what="another")), key=key)
    chk(f"{twins.kind}: the same save with another file is another save", said.get("entry") and other.status_code == 409, other.content)
    number = said["entry"]["id"]
    opened = app.get("/receipts/receipt/get/", action="current", current_id=number).headers["X-Financee-Go-Version"]
    theirs = Person(twins.app.company, superuser=True)
    theirs.post(path, receipt(20) | Form({"current_id": number, **paper()}))
    late = app.post(path, receipt(20) | Form({"current_id": number, **paper("mine.pdf")}), key=str(uuid4()), version=opened)
    chk(f"{twins.kind}: a file somebody attached meanwhile is not written over", late.status_code == 409
        and files_of(twins.app, "receipt", number)["pdf", "preview"][0] == "bill.pdf", late.content)


def run(twins):
    LEFT_BEHIND.update(path for twin in twins.both for path in stored_files(twin))
    rows = [twins.line(PHONE, 1, 700, f"FL-{n}") for n in range(1, 8)]
    twins.buy({**twins.line(PHONE, 7, 700), **({"serials": [row["serials"][0] for row in rows]} if twins.kind != "quantity" else {})})
    for twin in twins.both:
        twin.beforehand("/sale/sales/", {
            "sale_id": None, "party_name": CUSTOMER, "sale_date": "2025-12-05", "action": "submit", "description": "",
            "items": [twins.line(PHONE, 2, 900, "FL-1", "FL-2")], "sale_type": "credit"})
    numbers = {kind: each(twins, kind, *more) for kind, more in documents(twins).items()}
    before = [twin.company.disabled_features for twin in twins.both]
    for twin in twins.both:
        Company.objects.filter(pk=twin.company.pk).update(disabled_features=with_phone_app(["attachments"], True))
    path, reader, new, _ = documents(twins)["receipt"]
    twins.save("files while they are switched off", path, with_files(new, **picture()), reader=reader, saved=False)
    twins.save("no files while they are switched off", path, new, reader=reader, saved=True)
    chk(f"{twins.kind}: switched off, no file opens", files_of(twins.app, "sale", numbers["sale"]) == 403)
    for twin, off in zip(twins.both, before):
        Company.objects.filter(pk=twin.company.pk).update(disabled_features=off)
    twins.save("a receipt with files deleted", path, Form({"action": "delete", "current_id": numbers["receipt"]}), reader=reader,
               number=numbers["receipt"], saved=True)
    chk(f"{twins.kind}: its files are gone with it", files_of(twins.app, "receipt", numbers["receipt"]) == 404
        and kept(twins.site) == kept(twins.app), kept(twins.app))
    for kind in ("sale", "purchase", "sale_return", "purchase_return", "payment", "contra"):
        seen_by(twins, kind, numbers[kind])
    strangers(twins, numbers["payment"])
    once_with_a_file(twins)


def cleaned(twins):
    try:
        run(twins)
    finally:
        for twin in twins.both:
            shutil.rmtree(ROOT / twin.company.schema_name, ignore_errors=True)


if __name__ == "__main__":
    twins_run(cleaned, "attached files in the phone app")
