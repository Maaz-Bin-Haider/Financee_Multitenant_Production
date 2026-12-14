#!/usr/bin/env python3
"""Automatic serials: off by default, switched per company, never with the options that work on serials.

The terminal command and the company page of the admin panel: a new company
starts off, a company with stock documents cannot be switched, a refused group
changes nothing, Draft Invoices, stock locations, shipping on purchase bills
and invoice allocation stay off while the option is on (and the option stays
off while any of them is on), linked expenses can be on with it, nothing
reaches another company, and a reinstall keeps the setting. Everything is
rolled back.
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
HISTORY = "auto_serial_settings_history"
ON_WITH_SERIALS = "cannot be switched on while automatic serials are on"


def run():
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.db import connection, transaction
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

    def auto(action, *ids, **options):
        return command("auto_serials", action, *ids, **options)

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

    with transaction.atomic():
        existing = list(Company.objects.filter(is_active=True, provisioning_state=PROVISIONING_READY)
                        .exclude(schema_name__isnull=True).order_by("id")[:2])
        assert len(existing) == 2, "The synthetic switch test needs two existing active companies."
        first, second = existing
        before_first, before_second = auto("status", first.pk)[first.pk], auto("status", second.pk)[second.pk]
        name = f"Auto Serials Switch Fixture {uuid4().hex[:8]}"
        call_command("provision_tenant", name, all_features=True, stdout=StringIO())
        fresh = Company.objects.get(name=name)
        in_schema(fresh, "SELECT add_party_from_json(%s::jsonb)", [json.dumps({
            "party_name": "AUTO SWITCH SHIPPING", "party_type": "Expense", "opening_balance": 0,
            "balance_type": "Debit"})])

        # ── The terminal command ─────────────────────────────────────────
        state = auto("status", fresh.pk)[fresh.pk]
        assert state["enabled"] is False and state["stock_documents"] == 0 and state["generated_pieces"] == 0, state
        assert in_schema(fresh, "SELECT count(*) FROM auto_serial_settings") == [(0,)], "A new company stores a row."
        assert not before_first["enabled"] and not before_second["enabled"], "An existing company has the option on."
        assert "--actor" in refused("auto_serials", "enable", fresh.pk, actor=" ")
        assert "--actor" in refused("auto_serials", "enable", fresh.pk, reason="")
        assert "ready schema" in refused("auto_serials", "enable", fresh.pk, 2147483647)
        Company.objects.filter(pk=fresh.pk).update(is_active=False)
        assert "Only active companies" in refused("auto_serials", "enable", fresh.pk)
        Company.objects.filter(pk=fresh.pk).update(is_active=True)
        assert company_modules.DRAFTS_WITH_AUTO_SERIALS in refused("auto_serials", "enable", fresh.pk)
        assert company_modules.DRAFTS_WITH_AUTO_SERIALS in refused("auto_serials", "enable", first.pk) \
            or not first.feature_enabled("draft_invoices.drafts")
        drafts(fresh, False)
        drafts(first, False)  # rolled back with everything else
        assert "only while the company has no purchase" in refused("auto_serials", "enable", first.pk)
        # A group is all or nothing: the first company has documents, so the new one stays off too.
        assert "only while the company has no purchase" in refused("auto_serials", "enable", fresh.pk, first.pk)
        assert not auto("status", fresh.pk)[fresh.pk]["enabled"] and recorded(fresh) == 0

        # Each option that works on serials keeps the option off while it is on.
        for name_, action, options, words in (
            ("stock_locations", "enable", {"starting_location": "Main"}, "Switch stock locations off first"),
            ("invoice_allocations", "enable", {}, "Switch invoice allocation off first"),
        ):
            command(name_, action, fresh.pk, **options)
            assert words in refused("auto_serials", "enable", fresh.pk), name_
            command(name_, "disable", fresh.pk)
        command("landed_cost", "configure", fresh.pk, shipping_account="AUTO SWITCH SHIPPING", paid_from="cash")
        command("landed_cost", "enable", fresh.pk, option="attach")
        command("landed_cost", "enable", fresh.pk, option="bill-shipping")
        assert "Switch shipping on purchase bills off first" in refused("auto_serials", "enable", fresh.pk)
        command("landed_cost", "disable", fresh.pk, option="bill-shipping")
        assert recorded(fresh) == 0

        state = auto("enable", fresh.pk)[fresh.pk]
        assert state["enabled"] is True, state
        assert in_schema(fresh, f"SELECT actor, reason FROM {HISTORY}") == [("switch test", "synthetic isolation check")]
        assert auto("status", first.pk)[first.pk] == before_first and auto("status", second.pk)[second.pk] == \
            before_second, "Switching one company reached another."
        for company in (first, second):
            assert in_schema(company, "SELECT count(*) FROM auto_serial_settings") == [(0,)]
        # And while it is on, those options stay off; linked expenses alone stay on.
        assert f"{fresh.name}: Stock locations {ON_WITH_SERIALS}" in refused(
            "stock_locations", "enable", fresh.pk)
        assert f"{fresh.name}: Invoice allocation {ON_WITH_SERIALS}" in refused(
            "invoice_allocations", "enable", fresh.pk)
        assert f"{fresh.name}: Shipping on purchase bills {ON_WITH_SERIALS}" in refused(
            "landed_cost", "enable", fresh.pk, option="bill-shipping")
        assert command("landed_cost", "status", fresh.pk)[fresh.pk]["attach_enabled"] is True
        assert command("stock_locations", "disable", fresh.pk)[fresh.pk]["enabled"] is False, \
            "Switching an option off was refused."
        # Another company is unaffected. It may have named its starting location already, which is named once.
        named = command("stock_locations", "status", first.pk)[first.pk]["starting_location"]
        command("stock_locations", "enable", first.pk, **({} if named else {"starting_location": "Main"}))
        command("stock_locations", "disable", first.pk)

        state = auto("disable", fresh.pk)[fresh.pk]
        assert state["enabled"] is False and recorded(fresh) == 2, state
        assert auto("enable", fresh.pk)[fresh.pk]["enabled"] is True
        history = recorded(fresh)
        call_command("apply_sql_all_tenants", str(ROOT / "tenancy/sql/add_auto_serials.sql"),
                     family="serial", only=fresh.schema_name, stdout=StringIO())
        assert auto("status", fresh.pk)[fresh.pk]["enabled"] is True and recorded(fresh) == history, \
            "Reinstalling changed a company's setting."
        auto("disable", fresh.pk)

        # ── The company page of the admin panel ──────────────────────────
        drafts(fresh, True)
        admin_name = f"auto_serials_admin_{uuid4().hex[:10]}"
        admin = get_user_model().objects.create(username=admin_name, is_staff=True, is_superuser=True)
        host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
        client = Client(SERVER_NAME=host)
        client.force_login(admin)
        url = f"/admin/tenancy/company/{fresh.pk}/change/"
        drafts_field = _feature_field_name("draft_invoices.drafts")

        def page():
            response = client.get(url)
            assert response.status_code == 200, response.status_code
            return response.content.decode("utf-8", "ignore")

        def payload(features_off=(), features_on=(), **modules):
            company = Company.objects.get(pk=fresh.pk)
            html = page()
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
                field = _feature_field_name(key)
                if (company.feature_enabled(key) or field in features_on) and field not in features_off:
                    data[field] = "on"
            now = company_modules.read_state(company)
            fields = {field: now[key] for field, key in MODULE_FIELDS.items()}
            if now["starting_location"]:
                fields.pop("module__stock_locations_starting")
            fields[MODULES_MARKER] = True
            fields.update(modules)
            for field, value in fields.items():
                if value is True:
                    data[field] = "on"
                elif value not in (False, None):
                    data[field] = value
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
            return {field for field, errors in form.errors.items() if sentence in " ".join(errors)}

        html = page()
        assert 'name="module__auto_serials"' in html and "Automatic serials" in html
        assert not re.search(r'<input[^>]*name="module__auto_serials"[^>]*checked', html)
        assert refused_on_page(company_modules.DRAFTS_WITH_AUTO_SERIALS, module__auto_serials=True) == \
            {"module__auto_serials"}
        # Ticked together with Draft Invoices off, the company row is saved first, so one save does both.
        text = saved(features_off=(drafts_field,), module__auto_serials=True, module__reason="quantity entry")
        assert "Automatic serials switched on." in text, text[:600]
        assert not Company.objects.get(pk=fresh.pk).feature_enabled("draft_invoices.drafts")
        assert in_schema(fresh, f"SELECT actor, reason FROM {HISTORY} ORDER BY id DESC LIMIT 1") == \
            [(admin_name, "quantity entry")]
        assert re.search(r'<input[^>]*name="module__auto_serials"[^>]*checked', page())
        refusal = company_modules.piece_option_refusal
        assert refused_on_page(refusal("Draft Invoices"), features_on=(drafts_field,)) == {drafts_field}
        assert refused_on_page(refusal("Stock locations"), module__stock_locations=True) == {"module__stock_locations"}
        assert refused_on_page(refusal("Invoice allocation"), module__invoice_allocations=True) == \
            {"module__invoice_allocations"}
        assert refused_on_page(refusal("Shipping on purchase bills"), module__landed_cost_bill_shipping=True) == \
            {"module__landed_cost_bill_shipping"}
        saved(module__landed_cost_attach=False)
        assert "Linked expenses switched on." in saved(module__landed_cost_attach=True)
        assert "Automatic serials switched off." in saved(module__auto_serials=False)
        # The other way round: with stock locations on, the option is the database's own refusal.
        saved(module__stock_locations=True)
        assert refused_on_page("Switch stock locations off first", module__auto_serials=True) == \
            {"module__auto_serials"}

        assert auto("status", first.pk)[first.pk] == before_first and auto("status", second.pk)[second.pk] == \
            before_second, "The company page reached another company."
        transaction.set_rollback(True)

    print("PASS: a new company starts with automatic serials off, a company with stock documents cannot be "
          "switched, a refused group changes nothing, Draft Invoices, stock locations, shipping on purchase bills "
          "and invoice allocation never share a company with the option, linked expenses can, the admin page "
          "shows each refusal under its own switch, nothing reaches another company, and a reinstall keeps "
          "the setting.")


if __name__ == "__main__":
    if not (ROOT / "tenancy/management/commands/auto_serials.py").is_file():
        print("SKIP: the historical runtime predates automatic serials.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    run()
