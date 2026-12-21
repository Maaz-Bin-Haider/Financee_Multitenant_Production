"""Shared by the modules that test a company with items kept by quantity through the Django runtime.

Each module provisions a company of its own with the option on, works on it through real requests and
drops it at the end. ``company_run`` does the provisioning and the cleaning up; ``Screens`` gives a
module its members, its requests and a record of every answer, so that the module can end by checking
that none of them carried a generated serial number.
"""

from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "tenancy/sql/add_auto_serial_items.sql"
GENERATED = re.compile(rb"AS-\d{10}", re.IGNORECASE)
PURCHASE = "/purchase/purchasing/"
REOPEN_BILL = "/purchase/get-purchase/"
SALE = "/sale/sales/"
REOPEN_SALE = "/sale/get-sale/"
OPENING = "/opening-stock/"


class Screens:
    """Members of the company, their requests, and every answer the company was sent."""

    def __init__(self, t, group):
        from django.conf import settings as django_settings
        from tenancy.models import Company
        self.t = t
        self.group = group
        self.company = Company.objects.get(schema_name=t.schema)
        self.host = next((value.lstrip(".") for value in django_settings.ALLOWED_HOSTS if value not in ("*", "")),
                         "localhost")
        self.bodies = []

    def member(self, *codenames, superuser=False, view_only=False, on=None):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group, Permission
        from django.test import Client
        from tenancy.models import Membership
        user = get_user_model().objects.create(username=f"asi_{uuid4().hex[:16]}", is_superuser=superuser)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
        if view_only:
            user.groups.add(Group.objects.get_or_create(name="view_only_users")[0])
        Membership.objects.create(user=user, company=on or self.company)
        session = Client(SERVER_NAME=self.host)
        session.force_login(user)
        session.user = user
        return session

    def kept(self, response):
        self.bodies.append((response.request.get("PATH_INFO"), response.content))
        return response

    def get(self, session, path, params=None):
        return self.kept(session.get(path, params or {}))

    def get_json(self, session, path, params=None):
        return self.get(session, path, params).json()

    def post_json(self, session, path, payload):
        return self.kept(session.post(path, json.dumps(payload), content_type="application/json")).json()

    def post_form(self, session, path, fields, **headers):
        return self.kept(session.post(path, fields, **headers))

    def nothing_generated(self, name="no answer to the company carried a generated serial number"):
        # An answer is checked once more as it leaves (auto_serial_items.state.at_the_door), which takes a
        # generated number out of it. Anything it had to take out is a reader that did not do its work.
        from auto_serial_items.state import TAKEN_OUT
        leaked = sorted({path for path, body in self.bodies if GENERATED.search(body)} | set(TAKEN_OUT))
        return self.t.check(self.group, name, self.bodies and not leaked, leaked)

    # ── documents ────────────────────────────────────────────────────
    def bill_body(self, vendor, lines, bill=None, action="submit", date="2025-12-10", kind="credit", description="",
                  **more):
        payload = {"party_name": vendor, "purchase_date": date, "items": lines, "action": action,
                   "description": description, "purchase_type": kind}
        if bill:
            payload["purchase_id"] = bill
        payload.update(more)
        return payload

    def sale_body(self, customer, lines, sale=None, action="submit", date="2025-12-12", kind="credit", description="",
                  **more):
        payload = {"sale_id": sale, "party_name": customer, "sale_date": date, "items": lines, "action": action,
                   "description": description, "sale_type": kind}
        payload.update(more)
        return payload

    def last_bill(self):
        return self.t.one("SELECT max(purchase_invoice_id) FROM purchaseinvoices WHERE NOT COALESCE(is_opening, false)")

    def last_sale(self):
        return self.t.one("SELECT max(sales_invoice_id) FROM salesinvoices")

    def bill_pieces(self, bill, item):
        return [row[0] for row in self.t.q(
            "SELECT u.serial_number::text FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
            "JOIN items i ON i.item_id = pi.item_id WHERE pi.purchase_invoice_id = %s AND i.item_name = %s "
            "ORDER BY u.unit_id", [bill, item])]

    def sale_pieces(self, sale, item):
        return [row[0] for row in self.t.q(
            "SELECT u.serial_number::text FROM soldunits su JOIN salesitems si USING (sales_item_id) "
            "JOIN purchaseunits u ON u.unit_id = su.unit_id JOIN items i ON i.item_id = si.item_id "
            "WHERE si.sales_invoice_id = %s AND i.item_name = %s AND su.status = 'Sold' ORDER BY su.sold_unit_id",
            [sale, item])]

    def in_stock(self, item):
        return self.t.one("SELECT count(*) FROM purchaseunits u JOIN purchaseitems pi USING (purchase_item_id) "
                          "JOIN items i ON i.item_id = pi.item_id WHERE i.item_name = %s AND u.in_stock", [item])

    def choose(self, item, by_quantity=True):
        """Set how an item's stock is kept, as the database does it."""
        self.t.exec("SELECT set_auto_serial_items_kind(%s, %s, %s)", [self.t.item_id(item), by_quantity, self.t.user_id])


def phones(item, price, numbers, **more):
    """A line of an item kept by serial number, as the purchase screen sends it."""
    return dict({"item_name": item, "qty": len(numbers), "unit_price": price,
                 "serials": [{"serial": number, "comment": "All Ok"} for number in numbers]}, **more)


def counted(item, qty, price, **more):
    """A line of an item kept by quantity, as the purchase and sale screens send it."""
    return dict({"item_name": item, "qty": qty, "unit_price": price, "serials": []}, **more)


def sold(item, price, numbers):
    """A line of an item kept by serial number, as the sale screen sends it."""
    return {"item_name": item, "qty": len(numbers), "unit_price": price, "serials": list(numbers)}


def company_run(run, group, label, options=()):
    """Provision a company with the option on, run the module against it and drop it.

    ``options`` names what else to switch on first: "shipping" (shipping on purchase bills and linked
    expenses) and "allocation" (invoice allocation)."""
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    import psycopg2
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connection
    from tenancy.models import Company
    from tenancy.utils import reset_search_path
    from _harness import DSN, RUN_TAG, Tester, _print_and_exit, discover_tenants

    conn = psycopg2.connect(**DSN)
    conn.autocommit = True
    # Every other company must read the same after the run.
    others = [schema for schema, _ in discover_tenants(conn, serial_only=False)]
    name = f"{label} {RUN_TAG}"
    call_command("provision_tenant", name, all_features=True, stdout=StringIO())
    company = Company.objects.get(name=name)
    # Draft Invoices works on particular serials and is not offered with the option.
    Company.objects.filter(pk=company.pk).update(disabled_features=["draft_invoices.drafts"])
    user = get_user_model().objects.order_by("pk").first()
    t = Tester(conn, company.schema_name, user.pk, RUN_TAG)
    existing_users = set(get_user_model().objects.values_list("pk", flat=True))
    try:
        if "allocation" in options:
            t.exec("SELECT set_invoice_allocations_enabled(true, 'chosen items test', 'disposable company')")
        if "shipping" in options:
            shipping = t.add_party("Expense", name="ASI SHIPPING")
            t.exec("SELECT set_landed_cost_settings(%s::jsonb, 'chosen items test', 'disposable company')",
                   [json.dumps({"attach_enabled": True, "bill_shipping_enabled": True, "shipping_party": shipping,
                                "paid_from_kind": "cash"})])
        t.exec("SELECT set_auto_serial_items_settings('{\"enabled\": true}', 'chosen items test', 'disposable company')")
        if not others:
            t.check(group, "another company exists to compare with", False, "no other ready company")
        else:
            run(t, others[0])
    except Exception as exc:  # a crashing module is itself a failure
        import traceback
        t.check(group, "module crashed", False,
                f"{type(exc).__name__}: {exc} | {traceback.format_exc().splitlines()[-4:]}")
    finally:
        conn.close()
        assert company.name.startswith(label + " ")
        reset_search_path()
        # The schema goes first: its opening cash row refers to the member who set it.
        with connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA "{company.schema_name}" CASCADE')
        company.delete()
        get_user_model().objects.exclude(pk__in=existing_users).delete()
        reset_search_path()
    return _print_and_exit([(company.schema_name, r) for r in t.results])


def main(run, group, label, options=()):
    if not PATCH.exists():
        print("SKIP: the historical runtime predates items kept by quantity.")
        raise SystemExit(0)
    raise SystemExit(company_run(run, group, label, options))
