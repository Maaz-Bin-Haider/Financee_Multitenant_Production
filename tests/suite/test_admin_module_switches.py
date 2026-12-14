#!/usr/bin/env python3
"""The company page of the admin panel switches the modules kept in a company's own records.

Invoice allocation, linked expenses, shipping on purchase bills and stock
locations: what the page shows, that a change reaches the module's own
function under the admin's name with a reason, that a refusal is the module's
own sentence and saves nothing, that a switched-off module keeps its records,
that one company's switches never reach another, and that the page leaves
the connection where it found it. Everything is rolled back.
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
HISTORY = ("invoice_allocation_settings_history", "landed_cost_settings_history",
           "stock_location_settings_history")
NEEDS_NAME = "Name the starting location, where the existing stock is, to switch stock locations on."
NEEDS_DEFAULTS = ('Shipping on purchase bills needs attaching switched on, a default shipping account '
                  'and a default "Paid from" choice.')
NO_ACCOUNT = "The default shipping account must be an existing expense account."
NO_PAID_FROM = 'Choose Cash, the vendor on the bill, or one named account for "Paid from".'


def run():
    from django.conf import settings
    from django.contrib.admin.models import LogEntry
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connection, transaction
    from django.test import Client
    from tenancy import company_modules
    from tenancy.admin import MODULE_FIELDS, MODULES_FIELDSET, MODULES_MARKER, CompanyAdminForm, _feature_field_name
    from tenancy.features import all_feature_keys
    from tenancy.models import Company, PROVISIONING_READY
    from tenancy.utils import search_path_for

    def search_path():
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            return cursor.fetchone()[0]

    def in_schema(company, sql, params=None):
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SELECT current_setting('search_path')")
            previous = cursor.fetchone()[0]
            cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
            cursor.execute(sql, params or [])
            rows = cursor.fetchall() if cursor.description else None
            cursor.execute("SELECT set_config('search_path', %s, true)", [previous])
            return rows

    def state(company):
        found = company_modules.read_state(company)
        assert found["available"] == set(company_modules.MODULE_KEYS), found
        return {key: value for key, value in found.items() if key != "available"}

    def histories(company):
        return {table: in_schema(company, f"SELECT count(*) FROM {table}")[0][0] for table in HISTORY}

    def last_history(company, table):
        return in_schema(company, f"SELECT actor, reason FROM {table} ORDER BY id DESC LIMIT 1")[0]

    def payload(company, html, **modules):
        """What the rendered page would send: the company as it is, and the module fields given."""
        company = Company.objects.get(pk=company.pk)
        data = {
            "name": company.name,
            "base_currency": company.base_currency_id,
            "tax_environment": company.tax_environment,
            "contact_email": company.contact_email or "",
            "paid_until": company.paid_until.isoformat() if company.paid_until else "",
            "grace_days": company.grace_days,
            "warn_days_before": company.warn_days_before,
            "_save": "Save",
        }
        if company.is_active:
            data["is_active"] = "on"
        if company.is_suspended:
            data["is_suspended"] = "on"
        for prefix in set(re.findall(r'name="([^"]+)-TOTAL_FORMS"', html)):
            data.update({f"{prefix}-TOTAL_FORMS": "0", f"{prefix}-INITIAL_FORMS": "0",
                         f"{prefix}-MIN_NUM_FORMS": "0", f"{prefix}-MAX_NUM_FORMS": "1000"})
        for key in all_feature_keys():
            if company.feature_enabled(key):
                data[_feature_field_name(key)] = "on"
        for name, value in modules.items():
            if value is True:
                data[name] = "on"
            elif value not in (False, None):
                data[name] = value
        return data

    with transaction.atomic():
        other = (Company.objects.filter(is_active=True, provisioning_state=PROVISIONING_READY)
                 .exclude(schema_name__isnull=True).order_by("id").first())
        assert other is not None, "The synthetic admin test needs one existing active company."
        other_state, other_history = state(other), histories(other)

        name = f"Admin Module Switch Fixture {uuid4().hex[:8]}"
        call_command("provision_tenant", name, all_features=True, stdout=StringIO())
        fresh = Company.objects.get(name=name)
        in_schema(fresh, "SELECT add_party_from_json(%s::jsonb)", [json.dumps({
            "party_name": "ADMIN SWITCH SHIPPING", "party_type": "Expense", "opening_balance": 0,
            "balance_type": "Debit"})])
        in_schema(fresh, "SELECT add_party_from_json(%s::jsonb)", [json.dumps({
            "party_name": "ADMIN SWITCH AGENT", "party_type": "Both", "opening_balance": 0,
            "balance_type": "Debit"})])

        admin_name = f"module_admin_{uuid4().hex[:10]}"
        admin = get_user_model().objects.create(username=admin_name, is_staff=True, is_superuser=True)
        host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
        client = Client(SERVER_NAME=host)
        client.force_login(admin)
        url = f"/admin/tenancy/company/{fresh.pk}/change/"
        # Every request ends with the tenant middleware's own reset; an admin page that reads no company
        # shows where that leaves the connection.
        assert client.get("/admin/tenancy/currency/").status_code == 200
        started_with = search_path()
        assert "tenant_company" not in started_with, started_with

        def page():
            response = client.get(url)
            assert response.status_code == 200, response.status_code
            return response.content.decode("utf-8", "ignore")

        def current(**changes):
            """The module fields as the page shows them now, with some of them changed."""
            now = state(fresh)
            fields = {name: now[key] for name, key in MODULE_FIELDS.items()}
            if now["starting_location"]:
                fields.pop("module__stock_locations_starting")  # locked on the page: a browser sends nothing
            fields[MODULES_MARKER] = True
            fields.update(changes)
            return fields

        def save(**changes):
            html = page()
            response = client.post(url, payload(fresh, html, **current(**changes)), follow=True)
            return response, unescape(re.sub(r"<[^>]+>", " ", response.content.decode("utf-8", "ignore")))

        def saved(**changes):
            response, text = save(**changes)
            assert response.redirect_chain, f"{changes} was not saved: {' '.join(text.split())[:1500]}"
            return " ".join(text.split())

        def refused(sentence, **changes):
            before, before_history, before_name = state(fresh), histories(fresh), Company.objects.get(pk=fresh.pk).name
            html = page()
            data = payload(fresh, html, **current(**changes))
            data["name"] = before_name + " renamed"
            response = client.post(url, data, follow=True)
            text = " ".join(unescape(re.sub(r"<[^>]+>", " ", response.content.decode("utf-8", "ignore"))).split())
            assert not response.redirect_chain and sentence in text, f"{changes}: {text[:1500]}"
            assert state(fresh) == before and histories(fresh) == before_history, f"{changes} changed a module."
            assert Company.objects.get(pk=fresh.pk).name == before_name, "A refused page saved the company."
            form = CompanyAdminForm(data=data, instance=Company.objects.get(pk=fresh.pk))
            assert not form.is_valid()
            return {field for field, errors in form.errors.items() if sentence in " ".join(errors)}

        # ── What the pages show ──────────────────────────────────────────
        add_page = client.get("/admin/tenancy/company/add/").content.decode("utf-8", "ignore")
        assert "module__" not in add_page and unescape(MODULES_FIELDSET) not in unescape(add_page), \
            "A company that does not exist yet was offered module switches."
        html = page()
        assert MODULES_FIELDSET in unescape(html), "The company page has no module section."
        for field in (*MODULE_FIELDS, "module__reason", MODULES_MARKER):
            assert f'name="{field}"' in html, f"The company page has no {field}."
        assert not re.search(r'name="module__[a-z_]+"[^>]*\bchecked', html) and \
            not re.search(r'\bchecked[^>]*name="module__(?!shown)', html), "A new company shows a module switched on."
        assert state(fresh) == {key: None if key in ("shipping_account", "paid_from", "paid_from_party",
                                                     "starting_location") else False
                                for keys in company_modules.MODULE_KEYS.values() for key in keys}
        assert search_path() == started_with, f"Opening the company page moved the connection: {search_path()}"

        # A company whose records are not ready is offered nothing to switch.
        Company.objects.filter(pk=fresh.pk).update(provisioning_state="failed")
        assert "module__" not in page(), "A company without ready records was offered module switches."
        Company.objects.filter(pk=fresh.pk).update(provisioning_state=PROVISIONING_READY)

        # Saving the page as it is changes nothing and records nothing.
        untouched = histories(fresh)
        saved()
        assert histories(fresh) == untouched and not any(state(fresh).values())

        # ── Invoice allocation ───────────────────────────────────────────
        text = saved(module__invoice_allocations=True, module__reason="ticket 41")
        assert "Invoice allocation switched on." in text, text[:600]
        assert state(fresh)["invoice_allocations"] is True
        assert last_history(fresh, HISTORY[0]) == (admin_name, "ticket 41")
        assert in_schema(fresh, "SELECT sale_cutover_id IS NOT NULL AND purchase_cutover_id IS NOT NULL "
                                "FROM invoice_allocation_settings WHERE singleton") == [(True,)]
        assert histories(fresh) == {HISTORY[0]: 1, HISTORY[1]: 0, HISTORY[2]: 0}
        assert "Invoice allocation" in LogEntry.objects.filter(user=admin).order_by("-pk").first().get_change_message()

        # ── Stock locations ──────────────────────────────────────────────
        assert refused(NEEDS_NAME, module__stock_locations=True) == {"module__stock_locations_starting"}
        assert refused("A starting location is named when stock locations are switched on.",
                       module__stock_locations_starting="Main warehouse") == {"module__stock_locations_starting"}
        assert in_schema(fresh, "SELECT count(*) FROM stock_locations") == [(0,)]
        text = saved(module__stock_locations=True, module__stock_locations_starting="Main warehouse")
        assert "Stock locations switched on." in text and "Starting location set to Main warehouse." in text
        now = state(fresh)
        assert now["stock_locations"] is True and now["starting_location"] == "Main warehouse", now
        assert last_history(fresh, HISTORY[2]) == (admin_name, company_modules.DEFAULT_REASON)
        html = page()
        locked = re.search(r'<input[^>]*name="module__stock_locations_starting"[^>]*>', html).group(0)
        assert "disabled" in locked and 'value="Main warehouse"' in locked, locked
        assert "Stock locations switched off." in saved(module__stock_locations=False)
        now = state(fresh)
        assert now["stock_locations"] is False and now["starting_location"] == "Main warehouse", \
            "Switching stock locations off lost the starting location."
        assert in_schema(fresh, "SELECT count(*) FROM stock_locations") == [(1,)]
        saved(module__stock_locations=True)
        assert state(fresh)["stock_locations"] is True and histories(fresh)[HISTORY[2]] == 3

        # ── Linked expenses and shipping on purchase bills ───────────────
        assert "Linked expenses switched on." in saved(module__landed_cost_attach=True)
        assert refused(NEEDS_DEFAULTS, module__landed_cost_bill_shipping=True) == {"module__landed_cost_bill_shipping"}
        assert refused(NO_ACCOUNT, module__landed_cost_bill_shipping=True, module__landed_cost_paid_from="cash",
                       module__landed_cost_shipping_account="NO SUCH ACCOUNT") == \
            {"module__landed_cost_shipping_account"}
        assert refused(NO_PAID_FROM, module__landed_cost_shipping_account="ADMIN SWITCH SHIPPING",
                       module__landed_cost_paid_from="party") == {"module__landed_cost_paid_from_party"}
        text = saved(module__landed_cost_bill_shipping=True, module__landed_cost_paid_from="cash",
                     module__landed_cost_shipping_account="admin switch shipping",
                     module__landed_cost_paid_from_party="ignored unless one named account is chosen")
        assert "Shipping on purchase bills switched on." in text and "Shipping defaults saved." in text
        now = state(fresh)
        assert (now["landed_cost_attach"], now["landed_cost_bill_shipping"], now["shipping_account"],
                now["paid_from"], now["paid_from_party"]) == (True, True, "ADMIN SWITCH SHIPPING", "cash", None), now
        assert last_history(fresh, HISTORY[1])[0] == admin_name
        assert refused("An expense account cannot pay for shipping.", module__landed_cost_paid_from="party",
                       module__landed_cost_paid_from_party="ADMIN SWITCH SHIPPING") == \
            {"module__landed_cost_paid_from_party"}
        saved(module__landed_cost_paid_from="party", module__landed_cost_paid_from_party="ADMIN SWITCH AGENT")
        assert (state(fresh)["paid_from"], state(fresh)["paid_from_party"]) == ("party", "ADMIN SWITCH AGENT")
        # A stored name the page cannot send back exactly (outer spaces) is not taken for a change.
        counted = histories(fresh)
        for party in ("ADMIN SWITCH SHIPPING", "ADMIN SWITCH AGENT"):
            in_schema(fresh, "UPDATE parties SET party_name = party_name || ' ' WHERE party_name = %s", [party])
        assert state(fresh)["shipping_account"] == "ADMIN SWITCH SHIPPING ", state(fresh)
        assert "Shipping defaults saved." not in saved() and histories(fresh) == counted
        for party in ("ADMIN SWITCH SHIPPING", "ADMIN SWITCH AGENT"):
            in_schema(fresh, "UPDATE parties SET party_name = %s WHERE party_name = %s", [party, party + " "])
        # Linked expenses cannot go while shipping on bills stays; together they can, and the defaults stay.
        assert refused(NEEDS_DEFAULTS, module__landed_cost_attach=False) == {"module__landed_cost_attach"}
        assert refused(NEEDS_DEFAULTS, module__landed_cost_shipping_account="") == \
            {"module__landed_cost_shipping_account"}
        text = saved(module__landed_cost_attach=False, module__landed_cost_bill_shipping=False)
        assert "Linked expenses switched off." in text and "Shipping on purchase bills switched off." in text
        now = state(fresh)
        assert (now["landed_cost_attach"], now["landed_cost_bill_shipping"], now["shipping_account"]) == \
            (False, False, "ADMIN SWITCH SHIPPING"), now

        # ── A post that is not the rendered page changes no module ───────
        on = state(fresh)
        assert on["invoice_allocations"] and on["stock_locations"]
        counted = histories(fresh)
        response = client.post(url, payload(fresh, page()))
        assert response.status_code == 302, response.status_code
        assert state(fresh) == on and histories(fresh) == counted, "A partial post switched a module off."
        assert "shown" not in LogEntry.objects.filter(user=admin).order_by("-pk").first().get_change_message().lower()

        # ── Only an active company is switched on; it can always be switched off ──
        data = payload(fresh, page(), **current(module__landed_cost_attach=True))
        del data["is_active"]
        form = CompanyAdminForm(data=data, instance=Company.objects.get(pk=fresh.pk))
        assert not form.is_valid() and "Only an active company can have linked expenses switched on." in \
            " ".join(form.errors.get("module__landed_cost_attach", [])), form.errors.as_text()
        data = payload(fresh, page(), **current(module__invoice_allocations=False))
        del data["is_active"]
        form = CompanyAdminForm(data=data, instance=Company.objects.get(pk=fresh.pk))
        assert form.is_valid() and form.module_changes() == {"invoice_allocations": False}, form.errors.as_text()

        # ── Nothing reached another company, and the connection is where it was ──
        assert state(other) == other_state and histories(other) == other_history, \
            "One company's switches reached another company."
        assert company_modules.read_state(Company()) is None
        assert search_path() == started_with, f"The company page left the connection at {search_path()}."
        for company in (fresh, other):  # and outside a request, reading leaves it where it was
            in_schema(company, "SELECT 1")
            with connection.cursor() as cursor:
                cursor.execute(f"SET LOCAL search_path TO {search_path_for(company.schema_name)}")
            inside = search_path()
            company_modules.read_state(company)
            company_modules.apply_changes(company, {"invoice_allocations": True}, "admin check", "admin check",
                                          dry_run=True)
            assert search_path() == inside, "Reading a company's modules moved the caller's search path."
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, true)", [started_with])
        transaction.set_rollback(True)

    print("PASS: the company page shows the module switches for an existing company only, a change reaches the "
          "module's own function under the admin's name with the reason, a refusal is the module's own sentence "
          "under the right field and saves nothing, a switched-off module keeps its records, a partial post "
          "changes no module, only an active company is switched on, and nothing reaches another company.")


if __name__ == "__main__":
    if not (ROOT / "tenancy/company_modules.py").is_file():
        print("SKIP: the historical runtime predates the admin module switches.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    run()
