#!/usr/bin/env python3
"""Invoice allocation screen and permission checks against the Django runtime."""

import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "invoice allocation HTTP"


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from django.urls import NoReverseMatch, reverse
    from tenancy.models import Company, Membership

    company = Company.objects.get(schema_name=t.schema)
    disabled_features = company.disabled_features
    suspended = company.is_suspended
    company.disabled_features = []
    company.is_suspended = False  # a review stack keeps one suspended company
    company.save(update_fields=["disabled_features", "is_suspended"])
    enabled = t.one("SELECT invoice_allocations_enabled()")
    cutover = t.q("SELECT sale_cutover_id, purchase_cutover_id FROM invoice_allocation_settings")[0]
    manager = get_user_model().objects.create(username=f"allocation_{uuid4().hex[:16]}", is_superuser=True)
    viewer = get_user_model().objects.create(username=f"allocation_{uuid4().hex[:16]}")
    viewer.user_permissions.add(*Permission.objects.filter(
        content_type__app_label="auth", codename__in=["view_receipt", "view_sale"]))
    Membership.objects.create(user=manager, company=company)
    Membership.objects.create(user=viewer, company=company)
    host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
    client = Client(SERVER_NAME=host)
    client.force_login(manager)
    restricted = Client(SERVER_NAME=host)
    restricted.force_login(viewer)

    def switch(value):
        t.exec("SELECT set_invoice_allocations_enabled(%s,'http fixture','isolated test')", [value])

    report_url = reverse("invoice_allocations:outstanding")
    ledger_url = reverse("accountsReports:detailed_ledger2")
    # Allocations is a tab of Invoices & Bills since 2026-12-23; the image before it has a link of its own.
    try:
        menu_url, name = reverse("invoices:page"), "Invoices & Bills"
    except NoReverseMatch:
        menu_url, name = report_url, "Invoice Allocations"
    moved = menu_url != report_url
    sidebar_icon = f'aria-hidden="true"></i> {name}'.encode()
    current = f'href="{menu_url}" class="active"' + ("" if moved else ' aria-current="page"')

    def ledger_rows(session, party, to_date="2099-12-31"):
        return session.post(ledger_url, json.dumps({
            "party_name": party, "from_date": "2025-07-01", "to_date": to_date,
        }), content_type="application/json").json()

    def allocation_at(rows, kind, key, record_id):
        for row in rows:
            detail = row["invoice_details"]
            if isinstance(detail, str):
                detail = json.loads(detail)
            if detail and detail["type"] == kind and detail.get(key) == record_id:
                return row.get("allocation", {})
        return {}

    try:
        switch(True)
        customer, supplier = t.add_party("Customer"), t.add_party("Vendor")
        serials = t.serials("ALLOCWEB", 6)
        bill, item = t.purchase(supplier, serials, unit_price=75)
        legacy = t.sale(customer, serials[5:], unit_price=100, item_name=item)
        t.exec("UPDATE invoice_allocation_settings SET sale_cutover_id=%s", [legacy])
        a = t.sale(customer, serials[:1], unit_price=100, item_name=item)
        b = t.sale(customer, serials[1:2], unit_price=100, item_name=item)
        receipt = t.receipt(customer, 130)["receipt_id"]
        url = f"/invoice-allocations/receipt/{receipt}/"
        t.check(GROUP, "manager sees one saved receipt and two eligible invoices",
                client.get(url).content.count(b'name="document_id"') == 2)
        t.check(GROUP, "voucher can find an invoice by its exact number",
                client.get(url, {"document": str(b)}).content.count(b'name="document_id"') == 1)
        t.check(GROUP, "read-only permissions hide allocation actions",
                restricted.get(url + "?availability=1").json() == {
                    "available": True, "editable": False, "status": "unallocated",
                })

        def status(entry_url):
            return client.get(entry_url, {"availability": "1"}).json().get("status")

        bill_url = reverse("invoice_allocations:entry", args=("purchase", bill))
        bill_statuses = [status(bill_url)]

        def submission(first, second, initial_a="0", initial_b="0", reason=""):
            return {
                "request_key": str(uuid4()), "document_id": [str(a), str(b)], "reason": reason,
                f"initial_{a}": initial_a, f"initial_{b}": initial_b,
                f"amount_{a}": first, f"amount_{b}": second,
            }

        t.check(GROUP, "direct update needs a voucher edit permission",
                restricted.post(url, submission("75", "55")).status_code == 403)
        client.post(url, submission("75", "56"))
        t.check(GROUP, "failed second row rolls back the whole form",
                t.one("SELECT count(*) FROM invoice_allocations WHERE voucher_kind='receipt' AND voucher_id=%s", [receipt]) == 0)
        t.check(GROUP, "receipt toolbar reports an unapplied voucher as unallocated", status(url) == "unallocated")
        client.post(url, submission("75", "0"))
        t.check(GROUP, "receipt toolbar reports a partial allocation", status(url) == "partial")
        client.post(url, submission("0", "0", "75", "0", "reset partial test"))
        client.post(url, submission("75", "55"), follow=True)
        t.check(GROUP, "valid batch allocates both documents",
                t.q("SELECT document_id, amount FROM invoice_allocations WHERE voucher_kind='receipt' AND voucher_id=%s ORDER BY document_id",
                    [receipt]) == [(a, 75), (b, 55)])
        t.check(GROUP, "receipt toolbar reports full allocation across invoices", status(url) == "allocated")
        invoice_page = client.get(f"/invoice-allocations/sale/{a}/")
        t.check(GROUP, "invoice page shows its linked voucher and remaining due",
                url.encode() in invoice_page.content and b"25.00" in invoice_page.content)
        report = client.get("/invoice-allocations/", {"q": str(a)})
        t.check(GROUP, "report shows partial settlement and opens the relevant invoice",
                b"Partially settled" in report.content and f"/invoice-allocations/sale/{a}/".encode() in report.content)
        t.check(GROUP, "the report has its entry in the side panel and the invoice links back",
                current.encode() in report.content
                and sidebar_icon in report.content
                and b"</i>Outstanding Invoices &amp; Bills" in invoice_page.content)
        accounts_report = client.get(reverse("accountsReports:cash_ledger"))
        t.check(GROUP, "accounts reports no longer lists allocations inside the report menu",
                accounts_report.status_code == 200 and sidebar_icon in accounts_report.content
                and f'class="report-btn" href="{report_url}"'.encode() not in accounts_report.content)
        t.check(GROUP, "the switch replaces the type filter and preserves the search and status",
                b'class="allocation-kind-switch"' in report.content
                and b'<input type="hidden" name="kind" value="sale">' in report.content
                and b'<select name="kind"' not in report.content
                and f'href="?kind=purchase&amp;status=outstanding&amp;q={a}"'.encode() in report.content)
        # Whoever may see sales has the page for its Sales Invoices, and no Allocations tab there.
        hidden = f'href="{report_url}"'.encode() if moved else sidebar_icon
        t.check(GROUP, "report permissions hide the sidebar link and block direct access",
                hidden not in restricted.get(reverse("invoices:sale_page") if moved else url).content
                and restricted.get(report_url).status_code == 404)
        if moved:
            t.check(GROUP, "Allocations is a tab of Invoices & Bills, at the address it always had",
                    f'href="{report_url}" aria-current="page"'.encode() in report.content
                    and client.get(menu_url).headers.get("Location") == reverse("invoices:sale_page")
                    and restricted.get(menu_url).headers.get("Location") == reverse("invoices:sale_page"))
        client.post(url, submission("70", "60", "75", "55", "correct distribution"))
        client.post(url, submission("75", "50", "75", "55", "outdated form"))
        t.check(GROUP, "stale form preserves the newer distribution",
                t.q("SELECT amount FROM invoice_allocations WHERE voucher_kind='receipt' AND voucher_id=%s ORDER BY document_id",
                    [receipt]) == [(70,), (60,)])
        bank = t.add_party("Both")
        t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [t.party_id(bank)])
        payment = t.payment(supplier, 20)["payment_id"]
        contra = t.contra(customer, bank, 20)["contra_id"]
        for kind, source, document_kind, document in (("payment", payment, "purchase", bill), ("contra", contra, "sale", b)):
            entry_url = f"/invoice-allocations/{kind}/{source}/"
            expected = ["unallocated", "partial", "allocated"]
            observed = [status(entry_url)]
            for amount in (10, 20):
                t.exec("SELECT apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)",
                       [kind, source, document_kind, document, amount, t.user_id, "toolbar status fixture", str(uuid4())])
                observed.append(status(entry_url))
            t.check(GROUP, f"{kind} toolbar reports all allocation states", observed == expected, observed)

        opened = t.sale(customer, serials[2:3], unit_price=100, item_name=item)
        settled = t.sale(customer, serials[3:4], unit_price=100, item_name=item)
        returned = t.sale(customer, serials[4:5], unit_price=100, item_name=item)
        settlement = t.receipt(customer, 100)["receipt_id"]
        t.exec("SELECT apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)",
               ["receipt", settlement, "sale", settled, 100, t.user_id, "report status fixture", str(uuid4())])
        t.sale_return(customer, serials[4:5])
        t.check(GROUP, "sales toolbar reports all allocation states",
                [status(reverse("invoice_allocations:entry", args=("sale", doc))) for doc in (opened, a, settled)]
                == ["unallocated", "partial", "allocated"])
        t.check(GROUP, "returned and unverified invoices retain a neutral allocation shortcut",
                all(client.get(reverse("invoice_allocations:entry", args=("sale", doc)), {"availability": "1"}).json()
                    == {"available": True, "editable": False} for doc in (returned, legacy)))
        for key, doc in (("open", opened), ("partial", a), ("settled", settled),
                         ("returned", returned), ("unverified", legacy)):
            response = client.get("/invoice-allocations/", {"status": key, "q": doc})
            t.check(GROUP, f"{key} filter matches the corresponding report status badge",
                    f'data-status="{key}"'.encode() in response.content
                    and f'href="/invoice-allocations/sale/{doc}/"'.encode() in response.content)
        # The search also matches party names, and a fixture name carries the clock time and a process
        # number: the page may list other open invoices, never the partially settled one.
        excluded = client.get("/invoice-allocations/", {"status": "open", "q": a})
        t.check(GROUP, "open filter excludes partially settled invoices",
                excluded.status_code == 200
                and f'href="/invoice-allocations/sale/{a}/"'.encode() not in excluded.content
                and b'data-status="partial"' not in excluded.content)
        purchase_report = client.get("/invoice-allocations/", {"kind": "purchase", "status": "partial", "q": bill})
        t.check(GROUP, "purchase report uses its own theme and the same status filters",
                b'data-document-kind="purchase"' in purchase_report.content
                and b'data-status="partial"' in purchase_report.content
                and f'href="/invoice-allocations/purchase/{bill}/"'.encode() in purchase_report.content)
        bill_statuses.append(status(bill_url))
        remaining = len(serials) * 75 - 20
        final_payment = t.payment(supplier, remaining)["payment_id"]
        t.exec("SELECT apply_invoice_allocation(%s,%s,%s,%s,%s,%s,%s,%s)",
               ["payment", final_payment, "purchase", bill, remaining, t.user_id, "toolbar status fixture", str(uuid4())])
        bill_statuses.append(status(bill_url))
        t.check(GROUP, "purchase toolbar reports all allocation states",
                bill_statuses == ["unallocated", "partial", "allocated"], bill_statuses)
        customer_ledger = ledger_rows(client, customer)
        invoice_allocation = allocation_at(customer_ledger, "Sale Invoice", "sales_invoice_id", a)
        receipt_allocation = allocation_at(customer_ledger, "Receipt", "receipt_id", receipt)
        t.check(GROUP, "detailed ledger shows reciprocal invoice and voucher allocations",
                invoice_allocation.get("status") == "partial" and invoice_allocation.get("applied") == "70.00"
                and invoice_allocation.get("remainder") == "30.00"
                and invoice_allocation["links"][0]["url"] == url
                and receipt_allocation.get("status") == "settled" and receipt_allocation.get("remainder") == "0.00"
                and {link["id"] for link in receipt_allocation["links"]} == {str(a), str(b)})
        short_ledger = ledger_rows(client, customer, "2025-07-02")
        t.check(GROUP, "allocations reflect current settlement across ledger date ranges",
                allocation_at(short_ledger, "Sale Invoice", "sales_invoice_id", a) == invoice_allocation)
        supplier_ledger = ledger_rows(client, supplier)
        bill_allocation = allocation_at(supplier_ledger, "Purchase Invoice", "purchase_invoice_id", bill)
        payment_allocation = allocation_at(supplier_ledger, "Payment", "payment_id", payment)
        t.check(GROUP, "detailed ledger shows supplier bills and their payment allocations",
                bill_allocation.get("status") == "settled" and bill_allocation.get("remainder") == "0.00"
                and {link["id"] for link in bill_allocation["links"]} == {str(payment), str(final_payment)}
                and payment_allocation.get("links", [{}])[0].get("url") == bill_url)
        t.check(GROUP, "contra allocation appears on the trading party ledger only",
                allocation_at(customer_ledger, "Contra Entry", "contra_id", contra).get("applied") == "20.00"
                and not any(row.get("allocation") for row in ledger_rows(client, bank)))
        viewer.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="auth", codename__in=["view_accounts_reports_page", "view_detailed_ledger"]))
        restricted_ledger = ledger_rows(restricted, customer)
        restricted_invoice = allocation_at(restricted_ledger, "Sale Invoice", "sales_invoice_id", b)
        t.check(GROUP, "detailed ledger hides inaccessible allocation links and retains posted rows",
                restricted_invoice.get("restricted_links") is True
                and [link["kind"] for link in restricted_invoice["links"]] == ["receipt"]
                and not allocation_at(restricted_ledger, "Contra Entry", "contra_id", contra)
                and [{key: value for key, value in row.items() if key != "allocation"} for row in customer_ledger]
                == [{key: value for key, value in row.items() if key != "allocation"} for row in restricted_ledger])
        sale_only = restricted.get(report_url)
        t.check(GROUP, "sales-only users still reach the report and cannot switch to purchases",
                sale_only.status_code == 200 and sidebar_icon in sale_only.content
                and b'class="allocation-kind-switch"' not in sale_only.content
                and restricted.get(report_url, {"kind": "purchase"}).status_code == 404)
        Company.objects.filter(pk=company.pk).update(disabled_features=["accounts_reports"])
        t.check(GROUP, "allocation access follows its own module when accounts reports is disabled",
                client.get(report_url).status_code == 200 and sidebar_icon in client.get(url).content)
        Company.objects.filter(pk=company.pk).update(disabled_features=[])
        switch(False)
        read_only = client.post(url, submission("65", "65", "70", "60", "disabled form"), follow=True)
        removable = t.has_function("party_opening_account")  # an older build only shows what is saved
        saved = t.q("SELECT document_id, amount FROM invoice_allocations WHERE voucher_kind='receipt' AND voucher_id=%s ORDER BY 1", [receipt])
        t.check(GROUP, "disabled voucher still renders past allocations and rejects a stale update",
                b"disabled for this company" in read_only.content and saved == [(a, 70), (b, 60)]
                and (b"can only be removed" in read_only.content if removable else b"read-only" in read_only.content)
                and b'type="number"' not in read_only.content
                and read_only.content.count(b'name="document_id"') == (2 if removable else 0), saved)
        t.check(GROUP, "the sidebar and report remain available for saved allocations after disabling",
                sidebar_icon in read_only.content and client.get(report_url).status_code == 200)
        if (ROOT / "invoice_allocations/returning.py").exists():
            preview_url = "/invoice-allocations/return-preview/sale/"
            return_payload = json.dumps({"serials": serials[:1]})
            preview = client.post(preview_url, return_payload, content_type="application/json")
            t.check(GROUP, "return preview sees the original allocated voucher even while disabled",
                    preview.json().get("releases") == [
                        {"document": a, "voucher_kind": "receipt", "voucher": receipt, "amount": "70.00"},
                    ])
            t.check(GROUP, "return preview is read-only",
                    t.one("SELECT amount FROM invoice_allocations WHERE voucher_kind='receipt' AND voucher_id=%s AND document_id=%s",
                          [receipt, a]) == 70)
            t.check(GROUP, "only authorized return users can preview an allocation release",
                    restricted.post(preview_url, return_payload, content_type="application/json").status_code == 403)
        if removable:
            def ticked(document, amount, reason="switched off"):
                """The form of the page: every row sends its amount, a ticked one its zero after it."""
                return {"request_key": str(uuid4()), "document_id": [str(a), str(b)], "reason": reason,
                        **{f"initial_{row}": str(value) for row, value in saved},
                        **{f"amount_{row}": [str(value), *(["0"] if row == document else [])] for row, value in saved}}

            def left():
                return t.q("SELECT document_id, amount FROM invoice_allocations WHERE voucher_kind='receipt' "
                           "AND voucher_id=%s ORDER BY 1", [receipt])

            def delete():
                client.post("/receipts/receipt/", {"action": "delete", "current_id": receipt})
                return t.one("SELECT count(*) FROM receipts WHERE receipt_id=%s", [receipt]) == 0

            t.check(GROUP, "a person who may not change receipts gets no form and removes nothing",
                    b"Remove the ticked" not in restricted.get(url).content
                    and restricted.post(url, ticked(a, 70)).status_code == 403 and left() == saved)
            t.check(GROUP, "an allocated receipt cannot be deleted", not delete() and left() == saved)
            refused = client.post(url, ticked(a, 70, ""), follow=True)
            t.check(GROUP, "removing while disabled asks for a reason", b"reason" in refused.content and left() == saved)
            client.post(url, ticked(a, 70))
            t.check(GROUP, "the ticked allocation is removed while disabled, the other stays", left() == [(b, 60)], left())
            saved = left()
            last = client.post(url, {**ticked(b, 60), "document_id": [str(b)]}, follow=True)
            t.check(GROUP, "with the last one gone the page stays readable and has nothing to remove",
                    last.status_code == 200 and left() == [] and b"Remove the ticked" not in last.content, left())
            t.check(GROUP, "and the receipt can be deleted without switching the option on", delete())
    finally:
        switch(enabled)
        t.exec("UPDATE invoice_allocation_settings SET sale_cutover_id=%s, purchase_cutover_id=%s", cutover)
        Company.objects.filter(pk=company.pk).update(disabled_features=disabled_features, is_suspended=suspended)
        viewer.delete()
        manager.delete()


if __name__ == "__main__":
    if not (ROOT / "invoice_allocations/views.py").is_file():
        print("SKIP: the historical runtime predates invoice allocation.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    raise SystemExit(standalone(run, GROUP))
