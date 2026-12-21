#!/usr/bin/env python3
"""Items kept by quantity: off by default, switched per company, never with three other options.

The terminal command and the company page of the admin panel: a new company
starts off, a company with stock documents cannot be switched, a refused group
changes nothing, automatic serials, stock locations and Draft Invoices never
share a company with the option (asked either way round), shipping on purchase
bills, linked expenses and invoice allocation can, the admin page shows each
refusal under its own switch, nothing reaches another company, and a reinstall
keeps the setting. Everything is rolled back.
"""

from html import unescape
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
HISTORY = "auto_serial_items_settings_history"
NO_DOCUMENTS = "only while the company has no purchase"


def run():
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.db import DatabaseError, connection, transaction
    from django.test import Client
    from tenancy import company_modules
    from tenancy.admin import MODULE_FIELDS, MODULES_MARKER, CompanyAdminForm, _feature_field_name
    from tenancy.features import all_feature_keys
    from tenancy.models import Company, PROVISIONING_READY
    from tenancy.utils import search_path_for

    def command(name, action, *ids, **options):
        output = StringIO()
        arguments = []
        for company_id in ids:
            arguments.extend(["--company-id", str(company_id)])
        if action != "status":
            options = {"actor": "switch test", "reason": "synthetic isolation check", **options}
        call_command(name, action, *arguments, stdout=output, **options)
        return {row["company_id"]: row for row in json.loads(output.getvalue())}

    def chosen(action, *ids, **options):
        return command("auto_serial_items", action, *ids, **options)

    def refused(name, action, *ids, **options):
        try:
            command(name, action, *ids, **options)
        except CommandError as exc:
            return str(exc)
        raise AssertionError(f"{name} {action} {ids} {options} should have been refused.")

    def in_schema(company, sql, params=None):
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SELECT current_setting('search_path')")
            previous = cursor.fetchone()[0]
            cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
            cursor.execute(sql, params or [])
            rows = cursor.fetchall() if cursor.description else None
            cursor.execute("SELECT set_config('search_path', %s, true)", [previous])
            return rows

    def recorded(company):
        return in_schema(company, f"SELECT count(*) FROM {HISTORY}")[0][0]

    def drafts(company, on):
        Company.objects.filter(pk=company.pk).update(disabled_features=[] if on else ["draft_invoices.drafts"])
        company.refresh_from_db()

    refusal = company_modules.quantity_items_refusal

    with transaction.atomic():
        existing = [company for company in Company.objects.filter(
            is_active=True, provisioning_state=PROVISIONING_READY).exclude(schema_name__isnull=True).order_by("id")
            if in_schema(company, "SELECT auto_serial_stock_documents() > 0 AND NOT auto_serial_enabled() "
                                  "AND NOT auto_serial_items_enabled()") == [(True,)]][:2]
        assert len(existing) == 2, "The synthetic switch test needs two existing serial companies with documents."
        first, second = existing
        before_first, before_second = chosen("status", first.pk)[first.pk], chosen("status", second.pk)[second.pk]
        name = f"Chosen Items Switch Fixture {uuid4().hex[:8]}"
        call_command("provision_tenant", name, all_features=True, stdout=StringIO())
        fresh = Company.objects.get(name=name)
        in_schema(fresh, "SELECT add_party_from_json(%s::jsonb)", [json.dumps({
            "party_name": "CHOSEN SWITCH SHIPPING", "party_type": "Expense", "opening_balance": 0,
            "balance_type": "Debit"})])

        # ── The terminal command ─────────────────────────────────────────
        state = chosen("status", fresh.pk)[fresh.pk]
        assert state["enabled"] is False and state["stock_documents"] == 0 and state["items_by_quantity"] == 0 \
            and state["generated_pieces"] == 0, state
        assert in_schema(fresh, "SELECT count(*) FROM auto_serial_items_settings") == [(0,)], \
            "A new company stores a row."
        assert not before_first["enabled"] and not before_second["enabled"], "An existing company has the option on."
        assert "--actor" in refused("auto_serial_items", "enable", fresh.pk, actor=" ")
        assert "--actor" in refused("auto_serial_items", "enable", fresh.pk, reason="")
        assert "ready schema" in refused("auto_serial_items", "enable", fresh.pk, 2147483647)
        Company.objects.filter(pk=fresh.pk).update(is_active=False)
        assert "Only active companies" in refused("auto_serial_items", "enable", fresh.pk)
        Company.objects.filter(pk=fresh.pk).update(is_active=True)
        assert company_modules.DRAFTS_WITH_QUANTITY_ITEMS in refused("auto_serial_items", "enable", fresh.pk)
        drafts(fresh, False)
        drafts(first, False)  # rolled back with everything else
        assert NO_DOCUMENTS in refused("auto_serial_items", "enable", first.pk)
        # A group is all or nothing: the first company has documents, so the new one stays off too.
        assert NO_DOCUMENTS in refused("auto_serial_items", "enable", fresh.pk, first.pk)
        assert not chosen("status", fresh.pk)[fresh.pk]["enabled"] and recorded(fresh) == 0

        # Automatic serials and stock locations each keep the option off while they are on.
        command("stock_locations", "enable", fresh.pk, starting_location="Main")
        assert "Switch stock locations off first" in refused("auto_serial_items", "enable", fresh.pk)
        command("stock_locations", "disable", fresh.pk)
        command("auto_serials", "enable", fresh.pk)
        assert "Switch automatic serials off first" in refused("auto_serial_items", "enable", fresh.pk)
        command("auto_serials", "disable", fresh.pk)
        assert recorded(fresh) == 0

        # Shipping on purchase bills, linked expenses and invoice allocation stay on beside it.
        command("invoice_allocations", "enable", fresh.pk)
        command("landed_cost", "configure", fresh.pk, shipping_account="CHOSEN SWITCH SHIPPING", paid_from="cash")
        command("landed_cost", "enable", fresh.pk, option="attach")
        command("landed_cost", "enable", fresh.pk, option="bill-shipping")
        state = chosen("enable", fresh.pk)[fresh.pk]
        assert state["enabled"] is True, state
        assert in_schema(fresh, f"SELECT actor, reason FROM {HISTORY}") == [("switch test", "synthetic isolation check")]
        assert chosen("status", first.pk)[first.pk] == before_first and chosen("status", second.pk)[second.pk] == \
            before_second, "Switching one company reached another."
        for company in (first, second):
            assert in_schema(company, "SELECT count(*) FROM auto_serial_items_settings") == [(0,)]
        landed = command("landed_cost", "status", fresh.pk)[fresh.pk]
        assert landed["attach_enabled"] is True and landed["bill_shipping_enabled"] is True, landed
        assert in_schema(fresh, "SELECT invoice_allocations_enabled()") == [(True,)]
        command("invoice_allocations", "disable", fresh.pk)
        command("invoice_allocations", "enable", fresh.pk)
        command("landed_cost", "disable", fresh.pk, option="bill-shipping")
        command("landed_cost", "enable", fresh.pk, option="bill-shipping")

        # While it is on, automatic serials and stock locations stay off.
        assert f"{fresh.name}: {refusal('Stock locations')}" in refused(
            "stock_locations", "enable", fresh.pk, starting_location="Main")
        assert f"{fresh.name}: {refusal('Automatic serials')}" in refused("auto_serials", "enable", fresh.pk)
        assert in_schema(fresh, "SELECT stock_location_enabled(), auto_serial_enabled()") == [(False, False)]
        assert command("stock_locations", "disable", fresh.pk)[fresh.pk]["enabled"] is False, \
            "Switching an option off was refused."
        # Another company is unaffected. It may have named its starting location already, which is named once.
        named = command("stock_locations", "status", first.pk)[first.pk]["starting_location"]
        command("stock_locations", "enable", first.pk, **({} if named else {"starting_location": "Main"}))
        command("stock_locations", "disable", first.pk)

        # Should both ever be on, whatever the switches refuse, nothing by quantity is saved.
        def quantity_work():
            try:
                with transaction.atomic():
                    in_schema(fresh, "SELECT auto_serial_items_require_on()")
            except DatabaseError as exc:
                return exc.__cause__.diag.message_primary
            return None

        assert quantity_work() is None
        for statement, words in (
            ("SELECT set_stock_location_settings('{\"enabled\": true, \"starting_location\": \"Main\"}', 'test', 'test')",
             "Stock locations and items kept by quantity are both switched on. Switch one of them off."),
            ("INSERT INTO auto_serial_settings (singleton, enabled) VALUES (true, true) "
             "ON CONFLICT (singleton) DO UPDATE SET enabled = true",
             "Automatic serials for every item and items kept by quantity are both switched on. "
             "Switch one of them off."),
        ):
            sid = transaction.savepoint()
            in_schema(fresh, statement)
            assert quantity_work() == words, quantity_work()
            transaction.savepoint_rollback(sid)
        assert quantity_work() is None

        state = chosen("disable", fresh.pk)[fresh.pk]
        assert state["enabled"] is False and recorded(fresh) == 2, state
        assert chosen("enable", fresh.pk)[fresh.pk]["enabled"] is True
        history = recorded(fresh)
        call_command("apply_sql_all_tenants", str(ROOT / "tenancy/sql/add_auto_serial_items.sql"),
                     family="serial", only=fresh.schema_name, stdout=StringIO())
        assert chosen("status", fresh.pk)[fresh.pk]["enabled"] is True and recorded(fresh) == history, \
            "Reinstalling changed a company's setting."
        chosen("disable", fresh.pk)

        # ── The company page of the admin panel ──────────────────────────
        drafts(fresh, True)
        admin_name = f"chosen_items_admin_{uuid4().hex[:10]}"
        admin = get_user_model().objects.create(username=admin_name, is_staff=True, is_superuser=True)
        host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
        client = Client(SERVER_NAME=host)
        client.force_login(admin)
        url = f"/admin/tenancy/company/{fresh.pk}/change/"
        drafts_field = _feature_field_name("draft_invoices.drafts")
        field = "module__auto_serial_items"

        def page(of=None):
            response = client.get(f"/admin/tenancy/company/{(of or fresh).pk}/change/")
            assert response.status_code == 200, response.status_code
            return response.content.decode("utf-8", "ignore")

        def payload(features_off=(), features_on=(), of=None, **modules):
            company = Company.objects.get(pk=(of or fresh).pk)
            html = page(company)
            data = {
                "name": company.name, "base_currency": company.base_currency_id,
                "tax_environment": company.tax_environment, "contact_email": company.contact_email or "",
                "paid_until": company.paid_until.isoformat() if company.paid_until else "",
                "grace_days": company.grace_days, "warn_days_before": company.warn_days_before,
                "_save": "Save", "is_active": "on",
            }
            for prefix in set(re.findall(r'name="([^"]+)-TOTAL_FORMS"', html)):
                data.update({f"{prefix}-TOTAL_FORMS": "0", f"{prefix}-INITIAL_FORMS": "0",
                             f"{prefix}-MIN_NUM_FORMS": "0", f"{prefix}-MAX_NUM_FORMS": "1000"})
            for key in all_feature_keys():
                name_ = _feature_field_name(key)
                if (company.feature_enabled(key) or name_ in features_on) and name_ not in features_off:
                    data[name_] = "on"
            now = company_modules.read_state(company)
            fields = {name_: now[key] for name_, key in MODULE_FIELDS.items()}
            if now["starting_location"]:
                fields.pop("module__stock_locations_starting")
            fields[MODULES_MARKER] = True
            fields.update(modules)
            for name_, value in fields.items():
                if value is True:
                    data[name_] = "on"
                elif value not in (False, None):
                    data[name_] = value
            return data

        def text_of(response):
            return " ".join(unescape(re.sub(r"<[^>]+>", " ", response.content.decode("utf-8", "ignore"))).split())

        def saved(**changes):
            response = client.post(url, payload(**changes), follow=True)
            assert response.redirect_chain, f"{changes} was not saved: {text_of(response)[:1500]}"
            return text_of(response)

        def refused_on_page(sentence, **changes):
            before, before_history = company_modules.read_state(fresh), recorded(fresh)
            before_features = list(Company.objects.get(pk=fresh.pk).disabled_features)
            data = payload(**changes)
            response = client.post(url, data, follow=True)
            assert not response.redirect_chain and sentence in text_of(response), f"{changes}: {text_of(response)[:1500]}"
            assert company_modules.read_state(fresh) == before and recorded(fresh) == before_history
            assert Company.objects.get(pk=fresh.pk).disabled_features == before_features, "A refused page saved."
            form = CompanyAdminForm(data=data, instance=Company.objects.get(pk=fresh.pk))
            assert not form.is_valid()
            return {name_ for name_, errors in form.errors.items() if sentence in " ".join(errors)}

        html = page()
        assert f'name="{field}"' in html and "Serial items and quantity items" in html
        assert not re.search(rf'<input[^>]*name="{field}"[^>]*checked', html)
        assert refused_on_page(company_modules.DRAFTS_WITH_QUANTITY_ITEMS, **{field: True}) == {field}
        # Ticked together with Draft Invoices off, the company row is saved first, so one save does both.
        text = saved(features_off=(drafts_field,), **{field: True, "module__reason": "phones and accessories"})
        assert "Items kept by quantity switched on." in text, text[:600]
        assert not Company.objects.get(pk=fresh.pk).feature_enabled("draft_invoices.drafts")
        assert in_schema(fresh, f"SELECT actor, reason FROM {HISTORY} ORDER BY id DESC LIMIT 1") == \
            [(admin_name, "phones and accessories")]
        assert re.search(rf'<input[^>]*name="{field}"[^>]*checked', page())
        # While it is on: each of the three is refused under its own switch.
        assert refused_on_page(refusal("Draft Invoices"), features_on=(drafts_field,)) == {drafts_field}
        assert refused_on_page(refusal("Stock locations"), module__stock_locations=True,
                               module__stock_locations_starting="Main") == {"module__stock_locations"}
        assert refused_on_page(refusal("Automatic serials"), module__auto_serials=True) == {"module__auto_serials"}
        # And the three it works with are switched as on any company.
        assert "Invoice allocation switched off." in saved(module__invoice_allocations=False)
        assert "Invoice allocation switched on." in saved(module__invoice_allocations=True)
        assert "Shipping on purchase bills switched off." in saved(module__landed_cost_bill_shipping=False)
        assert "Shipping on purchase bills switched on." in saved(module__landed_cost_bill_shipping=True)
        assert "Items kept by quantity switched off." in saved(**{field: False})

        # Both ticked in one save: each would be accepted alone, and the pair is refused on the page.
        assert refused_on_page(refusal("Stock locations"), module__stock_locations=True,
                               module__stock_locations_starting="Main", **{field: True}) == {"module__stock_locations"}
        saved(module__invoice_allocations=False, module__landed_cost_bill_shipping=False)
        assert refused_on_page(refusal("Automatic serials"),
                               **{field: True, "module__auto_serials": True}) == {"module__auto_serials"}
        # The other way round, the refusal is the database's own, under the option's switch.
        saved(module__stock_locations=True, module__stock_locations_starting="Main")
        assert refused_on_page("Switch stock locations off first", **{field: True}) == {field}
        saved(module__stock_locations=False)
        saved(module__auto_serials=True)
        assert refused_on_page("Switch automatic serials off first", **{field: True}) == {field}
        assert "Automatic serials switched off." in saved(module__auto_serials=False)
        assert "Items kept by quantity switched on." in saved(**{field: True})
        # A company with documents is refused in the database's own words, under the switch.
        form = CompanyAdminForm(data=payload(of=first, **{field: True}), instance=Company.objects.get(pk=first.pk))
        assert not form.is_valid() and NO_DOCUMENTS in " ".join(form.errors.get(field, [])), form.errors
        assert not chosen("status", first.pk)[first.pk]["enabled"]

        assert chosen("status", first.pk)[first.pk] == before_first and chosen("status", second.pk)[second.pk] == \
            before_second, "The company page reached another company."
        transaction.set_rollback(True)

    print("PASS: a new company starts with items kept by quantity off, a company with stock documents cannot be "
          "switched, a refused group changes nothing, automatic serials, stock locations and Draft Invoices never "
          "share a company with the option, shipping on purchase bills, linked expenses and invoice allocation can, "
          "the admin page shows each refusal under its own switch, nothing reaches another company, and a "
          "reinstall keeps the setting.")


if __name__ == "__main__":
    if not (ROOT / "tenancy/management/commands/auto_serial_items.py").is_file():
        print("SKIP: the historical runtime predates items kept by quantity.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    run()
