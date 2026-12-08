#!/usr/bin/env python3
"""Walk-in payments through real Django views, middleware and reports."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from _harness import standalone

ROOT = Path(__file__).resolve().parents[2]
GROUP = "split payment HTTP"
SALE = "/sale/sales/"
RETURN = "/saleReturn/create-sale-return/"


def check_history(t, client, vendor, item):
    today = date.today()
    yesterday = today - timedelta(days=1)
    serials = t.serials("HIST", 23)
    customer = t.add_party("Customer")
    t.purchase(vendor, serials, item_name=item, date=yesterday)

    def returned_ids(url, key, filters=None):
        rows = client.get(url, filters or {}).json()
        if isinstance(rows, str):
            rows = json.loads(rows)
        return [row[key] for row in rows] if isinstance(rows, list) else []

    surfaces = (
        ("Sale", "/sale/get-sale-summary/", "/sale/get-sale/", "salesinvoices", "sales_invoice_id", "invoice_date", "TRUE"),
        ("Return", "/saleReturn/get-sale-return-summary/", "/saleReturn/get-sale-return/", "salesreturns",
         "sales_return_id", "return_date", "draft_return_id IS NULL"),
    )
    for index, serial in enumerate(serials, 1):
        # Older documents on both ends of the ID sequence ensure the date sorts first.
        document_date = yesterday if index in (1, len(serials)) else today
        t.sale(customer, [serial], item_name=item, date=document_date)
        t.exec("SELECT sale_return_core(%s,%s::jsonb,%s,%s,false)",
               [customer, json.dumps([serial]), t.user_id, document_date])
        if index not in (20, 21, len(serials)):
            continue
        for label, url, document_url, table, key, date_field, predicate in surfaces:
            query = f"SELECT {key} FROM {table} WHERE {predicate}"
            order = f" ORDER BY {date_field} DESC, {key} DESC"
            default = returned_ids(url, key)
            expected = [row[0] for row in t.q(query + order + " LIMIT 20")]
            t.check(GROUP, f"{label} History selects the exact latest documents with {index - 1} same-day fixtures",
                    default == expected, default)
            if index == len(serials):
                by_date = returned_ids(url, key, {"from": yesterday, "to": today})
                expected = [row[0] for row in t.q(query + f" AND {date_field} BETWEEN %s AND %s" + order,
                                               [yesterday, today])]
                t.check(GROUP, f"{label} date range retains all eligible documents in order",
                        by_date == expected and len(by_date) > 20, by_date)
                reopened = client.get(document_url, {"action": "current", "current_id": default[0]}).json()
                t.check(GROUP, f"the first {label} History document opens through its ID",
                        reopened.get(key) == default[0], reopened)


def run(t):
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Permission
    from django.test import Client
    from tenancy.models import Company, Membership

    company = Company.objects.get(schema_name=t.schema)
    features = company.disabled_features
    enabled = t.one("SELECT walk_in_payments_enabled()")
    company.disabled_features = []
    company.save(update_fields=["disabled_features"])
    user_model = get_user_model()
    manager = user_model.objects.create(username=f"split_{uuid4().hex[:16]}", is_superuser=True)
    viewer = user_model.objects.create(username=f"view_{uuid4().hex[:16]}")
    viewer.user_permissions.add(Permission.objects.get(content_type__app_label="auth", codename="view_sale"))
    Membership.objects.create(user=manager, company=company)
    Membership.objects.create(user=viewer, company=company)
    host = next((h.lstrip(".") for h in settings.ALLOWED_HOSTS if h not in ("*", "")), "localhost")
    client = Client(SERVER_NAME=host)
    client.force_login(manager)
    read_only = Client(SERVER_NAME=host)
    read_only.force_login(viewer)
    g = GROUP

    def post(url, payload, http=client):
        return http.post(url, json.dumps(payload), content_type="application/json")

    def bank_entry():
        accounts = client.get("/home/api/bank-accounts/").json()["data"]["accounts"]
        return next(row for row in accounts if row["account"] == bank)

    def trade_rows(side):
        result = client.get(f"/home/api/{side}/").json()
        return json.loads(result) if isinstance(result, str) else result

    try:
        bank = t.add_party("Both", opening_balance=40, balance_type="Credit")
        bank_id = t.party_id(bank)
        t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [bank_id])
        vendor = t.add_party("Vendor")
        item = t.add_item(sale_price=150)
        serial = t.serials("SPLWEB", 1)
        t.purchase(vendor, serial, unit_price=120, item_name=item)
        payload = {
            "action": "submit", "sale_type": "cash", "sale_date": date.today().isoformat(),
            "items": [{"item_name": item, "qty": 1, "unit_price": 150, "serials": serial}],
            "walk_in_payment": {
                "request_key": str(uuid4()), "cash": "50.00", "bank": "100.00",
                "bank_key": f"{t.schema}:{bank_id}", "reference": "TEST-DEPOSIT",
                "confirmed": True,
            },
        }
        original_trade = [trade_rows("receivable"), trade_rows("payable")]
        initial_bank = bank_entry()
        t.check(g, "bank starts with a credit balance", float(initial_bank["credit_balance"]) == 40)
        t.exec("INSERT INTO walk_in_payment_settings VALUES (true,false) "
               "ON CONFLICT (singleton) DO UPDATE SET enabled=false")
        t.check(g, "disabled checkout does not render the payment picker",
                b'id="walkInPaymentMethod"' not in client.get(SALE).content)
        t.check(g, "disabled checkout rejects direct POST", post(SALE, payload).status_code == 403)
        t.exec("UPDATE walk_in_payment_settings SET enabled=true")
        t.check(g, "enabled checkout includes the bank picker", payload["walk_in_payment"]["bank_key"].encode()
                in client.get(SALE).content)
        t.check(g, "users without create permission cannot post a split sale",
                post(SALE, payload, read_only).status_code == 403)
        foreign = next(Company.objects.exclude(id=company.id).values_list("schema_name", flat=True).iterator(), "other")
        rejected = post(SALE, {**payload, "walk_in_payment": {
            **payload["walk_in_payment"], "bank_key": f"{foreign}:{bank_id}",
        }}).json()
        t.check(g, "bank identifier from another tenant is rejected", not rejected["success"], rejected)

        result = post(SALE, payload).json()
        t.check(g, "split sale posts through the checkout", result.get("success"), result)
        if not result.get("success"):
            return
        sale_id = result["sale_id"]
        t.check(g, "checkout retry gives the original invoice ID", post(SALE, payload).json().get("sale_id") == sale_id)
        invoice = client.get("/sale/get-sale/", {"action": "current", "current_id": sale_id}).json()
        displayed = [(row["method"], float(row["amount"]), row["bank_name"], row["reference"])
                     for row in invoice.get("walk_in_payments", [])]
        t.check(g, "invoice API supplies the saved PDF breakdown",
                displayed == [("cash", 50, None, None), ("bank", 100, bank, "TEST-DEPOSIT")], displayed)
        reported_bank = bank_entry()
        t.check(g, "dashboard bank rolls from credit to correct debit",
                float(reported_bank["debit_balance"]) == 60 and float(reported_bank["credit_balance"]) == 0)
        accounts = client.post("/accountsReports/bank-accounts/").json()["accounts"]
        t.check(g, "Accounts Reports has the same bank balance", reported_bank in accounts)
        t.check(g, "trade receivables and payables are unchanged",
                [trade_rows("receivable"), trade_rows("payable")] == original_trade)

        t.exec("UPDATE walk_in_payment_settings SET enabled=false")
        preview_request = {"action": "refund_preview", "serials": serial, "return_date": payload["sale_date"]}
        dated_preview = "guard_walk_in_refund_date" in (ROOT / "tenancy/sql/add_walk_in_sale_payments.sql").read_text()
        if dated_preview:
            invalid_requests = (
                ("duplicate serial including scanner whitespace", {"serials": [serial[0], f" {serial[0]} "]}, serial[0]),
                ("return before sale", {"return_date": (date.today() - timedelta(days=1)).isoformat()}, "before the original sale"),
                ("future return date", {"return_date": (date.today() + timedelta(days=1)).isoformat()}, "valid posting date"),
                ("malformed return date", {"return_date": "tomorrow"}, "valid return date"),
                ("missing return date", {"return_date": None}, "valid return date"),
            )
            for name, override, message in invalid_requests:
                invalid = post(RETURN, {**preview_request, **override})
                body = invalid.json()
                t.check(g, f"preview rejects {name} without refund amounts",
                        invalid.status_code == 400 and not body.get("refund") and message in body["message"], body)
        preview = post(RETURN, preview_request).json()
        preview = preview.get("refund")
        t.check(g, "refund preview returns original invoice and total with checkout disabled",
                isinstance(preview, dict) and preview["sale_id"] == sale_id and float(preview["total"]) == 150, preview)
        t.check(g, "refund preview returns the fixed cash and bank amounts",
                (float(preview["cash"]), float(preview["bank"])) == (50, 100), preview)
        return_page = client.get(RETURN)
        t.check(g, "sale return page cannot pair the popup template with cached inline refund JavaScript",
                "no-store" in return_page.headers.get("Cache-Control", "")
                and re.search(rb'/js/sale_return_script(?:\.[a-z0-9]+)?\.js\?v='
                              + (b'refund-preview-date' if dated_preview else b'refund-popup')
                              + b'"', return_page.content))
        page, _, dialog = return_page.content.partition(b'<template id="walkInRefundDialogTemplate">')
        dialog = dialog.partition(b'</template>')[0]
        t.check(g, "new returns keep fixed amounts and bank confirmation in the popup template",
                b'id="walkInRefundSummary"' in page and b'id="walkInRefundSent"' not in page
                and b'id="walkInRefundSent" type="checkbox"' in dialog
                and all(f'id="walkInRefund{method}" class="sale-input" type="text" readonly'.encode() in dialog
                        for method in ("Cash", "Bank")))
        refund_payload = {
            "action": "submit", "party_name": "Cash Sale", "return_date": date.today().isoformat(),
            "serials": serial, "walk_in_refund": {
                "sale_id": sale_id, "cash": preview["cash"], "bank": preview["bank"], "bank_sent": True,
            },
        }
        altered = post(RETURN, {
            **refund_payload, "walk_in_refund": {
                **refund_payload["walk_in_refund"], "cash": "49.00", "bank": "101.00",
            },
        })
        t.check(g, "tampering with the refund split requires a fresh preview",
                altered.status_code == 409 and altered.json().get("refresh_refund") is True, altered.content)
        unconfirmed = post(RETURN, {
            **refund_payload, "walk_in_refund": {**refund_payload["walk_in_refund"], "bank_sent": False},
        }).json()
        t.check(g, "bank refund must be confirmed before the return is recorded",
                unconfirmed.get("success") is False and "confirm" in unconfirmed.get("message", "").lower(), unconfirmed)
        refund = post(RETURN, refund_payload).json()
        t.check(g, "original invoice remains refundable with checkout disabled", refund.get("success"), refund)
        if refund.get("success"):
            reopened = client.get("/saleReturn/get-sale-return/", {
                "action": "current", "current_id": refund["return_id"],
            }).json()
            t.check(g, "refund invoice links each leg to the original sale",
                    [row["sale_id"] for row in reopened.get("walk_in_refunds", [])] == [sale_id, sale_id], reopened)
            t.check(g, "refund restores the bank's original credit balance", bank_entry() == initial_bank)
        if "ORDER BY si.invoice_date DESC, si.sales_invoice_id DESC" in (
            ROOT / "tenancy/sql/production_hardening.sql"
        ).read_text():
            check_history(t, client, vendor, item)
    finally:
        t.exec("UPDATE walk_in_payment_settings SET enabled=%s", [enabled])
        Company.objects.filter(pk=company.pk).update(disabled_features=features)
        # The manager may be referenced by successful test invoices, so keep the
        # synthetic audit identity. The read-only user has no transactions.
        viewer.delete()


def main():
    if not (ROOT / "sale/walk_in.py").is_file():
        print("SKIP: the historical release image predates walk-in checkout")
        return 0
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    return standalone(run, GROUP)


if __name__ == "__main__":
    sys.exit(main())
