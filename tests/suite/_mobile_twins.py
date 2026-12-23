"""Shared by the modules that compare the phone app's saves with the website's.

Two companies are made alike: in one, somebody saves through the website's own screens; in the other,
somebody sends the same through the phone app. After every step the answers are compared, and every
table of the two companies. ``Twins`` makes them, sends to them and compares them; ``twins_run`` drops
them at the end.
"""

from contextlib import contextmanager
from copy import copy
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
import traceback
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")

import django  # noqa: E402
django.setup()

import psycopg2  # noqa: E402
from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.models import Group, Permission  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connection  # noqa: E402
from django.test import Client, override_settings  # noqa: E402
from tenancy.features import with_phone_app  # noqa: E402
from tenancy.models import Company, Membership  # noqa: E402
from tenancy.utils import reset_search_path  # noqa: E402
from _harness import DSN, RUN_TAG, Tester  # noqa: E402

HOST = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
GENERATED = re.compile(rb"AS-\d{10}", re.IGNORECASE)
KINDS = ("serial", "quantity", "mixed")
PHONE, CABLE = "TWIN PHONE", "TWIN CABLE"
CUSTOMER, VENDOR, BANK = "TWIN CUSTOMER", "TWIN VENDOR", "TWIN BANK"
APP_HEADER, KEY, VERSION = "HTTP_X_FINANCEE_GO", "HTTP_X_FINANCEE_GO_KEY", "HTTP_X_FINANCEE_GO_VERSION"

RESULTS, PEOPLE = [], []


def chk(name, ok, detail=""):
    RESULTS.append((name, bool(ok), "" if ok else str(detail)[:1500]))
    return bool(ok)


class Person:
    """Somebody signed in to a company, on the website or in the phone app."""

    def __init__(self, company, *rights, in_app=False, superuser=False, groups=()):
        self.user = get_user_model().objects.create(username=f"twin_{uuid4().hex[:12]}", is_superuser=superuser)
        PEOPLE.append(self.user.pk)
        self.user.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="auth", codename__in=(*rights, "use_mobile_app")))
        for group in groups:
            self.user.groups.add(Group.objects.get_or_create(name=group)[0])
        Membership.objects.create(user=self.user, company=company)
        self.client = Client(SERVER_NAME=HOST)
        self.client.force_login(self.user)
        self.headers = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        if in_app:
            self.headers[APP_HEADER] = self.client.get("/mobile/api/start/").json()["scope"]

    def again(self):
        """The same person on the same phone, for a request at the same moment as another."""
        copied = copy(self)
        copied.client = Client(SERVER_NAME=HOST)
        copied.client.force_login(self.user)
        copied.headers = dict(self.headers)
        if APP_HEADER in self.headers:
            copied.headers[APP_HEADER] = copied.client.get("/mobile/api/start/").json()["scope"]
        return copied

    def get(self, path, **asked):
        return self.client.get(path, asked, **self.headers)

    def post(self, path, body, key=None, version=None, **headers):
        if key:
            headers[KEY] = key
        if version:
            headers[VERSION] = version
        return self.client.post(path, json.dumps(body), content_type="application/json", **self.headers, **headers)

    def settle(self, kind, key):
        return self.post("/mobile/api/settle/", {"kind": kind, "key": key})


def lines_in_order(rows):
    """Journal lines, with the numbers of each journal given out again by what its lines say. The payments of a
    bank-paid sale are copied into its journal without an order (post_walk_in_sale_debits), so PostgreSQL may
    write the cash line first in one company and the bank line first in the other."""
    journals = {}
    for row in rows:
        journals.setdefault(row["journal_id"], []).append(row)
    ordered = []
    for lines in journals.values():
        numbers = sorted(line.pop("line_id") for line in lines)
        lines.sort(key=lambda line: json.dumps(line, sort_keys=True))
        ordered += [{**line, "line_id": number} for line, number in zip(lines, numbers)]
    return ordered


class Twin:
    """One of the two companies: its connection, and the owner who saves in it."""

    def __init__(self, kind, name, in_app):
        self.kind, self.in_app = kind, in_app
        label = f"Twin {name} {kind} {RUN_TAG}"
        call_command("provision_tenant", label, all_features=True, stdout=StringIO())
        self.company = Company.objects.get(name=label)
        Company.objects.filter(pk=self.company.pk).update(disabled_features=with_phone_app(
            ["draft_invoices.drafts"] if kind == "mixed" else [], True))
        self.company.refresh_from_db()
        self.conn = psycopg2.connect(**DSN)
        self.conn.autocommit = True
        self.owner = Person(self.company, in_app=in_app, superuser=True)
        self.t = Tester(self.conn, self.company.schema_name, self.owner.user.pk, RUN_TAG)
        switch = {"quantity": "set_auto_serial_settings", "mixed": "set_auto_serial_items_settings"}.get(kind)
        if switch:
            self.t.exec(f"SELECT {switch}('{{\"enabled\": true}}'::jsonb, 'twins', 'disposable company')")
        self.t.add_party("Customer", name=CUSTOMER)
        self.t.add_party("Vendor", name=VENDOR)
        self.t.add_party("Both", name=BANK, opening_balance=5000)
        self.t.exec("INSERT INTO party_reporting_classifications VALUES (%s, 'bank')", [self.t.party_id(BANK)])
        self.t.add_item(sale_price=900, name=PHONE)
        self.t.add_item(sale_price=90, name=CABLE)
        if kind == "mixed":
            self.t.exec("SELECT set_auto_serial_items_kind(%s, true, %s)", [self.t.item_id(CABLE), self.t.user_id])

    def books(self):
        """Every table of the company, without what differs by its nature: hours, random keys and who the
        owner is."""
        columns = {}
        for table, column, kind in self.t.q(
                "SELECT c.table_name, c.column_name, c.data_type FROM information_schema.columns c "
                "JOIN information_schema.tables t USING (table_schema, table_name) "
                "WHERE table_schema = %s AND table_type = 'BASE TABLE' AND table_name <> 'mobile_requests' "
                "ORDER BY 1, 2", [self.company.schema_name]):
            columns.setdefault(table, [])
            # request_digest is taken from the random key of a bank payment.
            if not kind.startswith("timestamp") and kind != "uuid" and column != "request_digest":
                columns[table].append(column)
        found = {}
        for table, names in columns.items():
            rows = []
            for (row,) in self.t.q(f'SELECT to_jsonb(x) FROM "{table}" x'):
                kept = {name: row[name] for name in names}
                for name in names:
                    if re.search(r"user|actor|_by", name) and kept[name] in (self.t.user_id, str(self.t.user_id)):
                        kept[name] = "the owner"
                rows.append(kept)
            if table == "journallines":
                rows = lines_in_order(rows)
            found[table] = sorted(json.dumps(row, sort_keys=True).replace(self.owner.user.username, "the owner")
                                  for row in rows)
        return found

    def drop(self):
        self.conn.close()
        reset_search_path()
        assert self.company.name.startswith("Twin ")
        # The schema goes first: its opening cash row refers to the member who set it.
        with connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA "{self.company.schema_name}" CASCADE')
        self.company.delete()


def priced_as_text(body):
    """The website sends a price as a number and the app as text: "900.00"."""
    lines = body.get("items")
    if not isinstance(lines, list):
        return body
    return {**body, "items": [{**line, "unit_price": f"{line['unit_price']:.2f}"} if "unit_price" in line else line
                              for line in lines]}


class Twins:
    def __init__(self, kind):
        self.kind = kind
        self.site, self.app = Twin(kind, "website", False), Twin(kind, "app", True)
        self.both = (self.site, self.app)

    def line(self, item, qty, price, *serials, **more):
        """A line as the website's screen of such a company sends it."""
        line = {"item_name": item, "qty": qty, "unit_price": price, **more}
        if self.kind != "quantity":
            line["serials"] = [] if self.kind == "mixed" and item == CABLE else list(serials)
        return line

    def buy(self, *lines, date="2025-12-01"):
        """The same bill in both, entered on the website."""
        for twin in self.both:
            bill = [{**line, "serials": [{"serial": serial, "comment": ""} for serial in line["serials"]]}
                    if "serials" in line else line for line in lines]
            answer = Client(SERVER_NAME=HOST)
            answer.force_login(twin.owner.user)
            said = answer.post("/purchase/purchasing/", json.dumps({
                "party_name": VENDOR, "purchase_date": date, "items": bill, "action": "submit", "description": "",
                "purchase_type": "credit"}), content_type="application/json").json()
            assert said.get("success"), said

    def same_books(self, name):
        one, two = self.site.books(), self.app.books()
        other = {table: {"website": [row for row in one[table] if row not in two[table]][:2],
                         "app": [row for row in two[table] if row not in one[table]][:2]}
                 for table in one if one[table] != two[table]}
        return chk(f"{self.kind}: {name}: the same books", one.keys() == two.keys() and not other, other)

    def save(self, name, path, body, reader=None, number=None, saved=None):
        """Sends it to both, the app with a key and the version it opened. Compares what each answers, then
        everything they hold. ``saved`` says what should have come of it."""
        said = []
        for twin in self.both:
            more = {}
            if number:
                opened = twin.owner.get(reader, action="current", current_id=number)
                more = {"version": opened.headers.get("X-Financee-Go-Version")} if twin.in_app else {}
            if twin.in_app:
                more["key"] = str(uuid4())
            response = twin.owner.post(path, priced_as_text(body) if twin.in_app else body, **more)
            said.append((response.status_code, response.json()))
        (site_code, site), (app_code, app) = said
        entry = app.pop("entry", None)
        done = site.get("success") is True or site.get("status") == "success"
        chk(f"{self.kind}: {name}: the same answer", (site_code, site) == (app_code, app), said)
        if saved is not None:
            chk(f"{self.kind}: {name}: {'saved' if saved else 'refused'}", done == saved, site)
        chk(f"{self.kind}: {name}: the app gets the document as it is now",
            (entry is not None) == done and (not done or "delete" == body.get("action") or
                                             (entry["document"] and entry["version"])), entry)
        self.same_books(name)
        return app, entry


@contextmanager
def twins_of(kind):
    twins = Twins(kind)
    try:
        yield twins
    finally:
        for twin in twins.both:
            twin.drop()


def twins_run(run, title):
    """Runs ``run(twins)`` for each kind of company, or for those named on the command line."""
    try:
        with override_settings(MOBILE_APP_ENABLED=True):
            for kind in sys.argv[1:] or KINDS:
                try:
                    with twins_of(kind) as twins:
                        run(twins)
                except Exception as error:  # a crashing module is itself a failure
                    chk(f"{kind}: the module ran to its end", False,
                        f"{type(error).__name__}: {error} | {traceback.format_exc()[-1200:]}")
    finally:
        get_user_model().objects.filter(pk__in=PEOPLE).delete()
    failed = [name for name, ok, _ in RESULTS if not ok]
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}: {name}{' :: ' + detail if detail else ''}")
    print(f"\n{title}: {len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    print(f"TOTAL FAILURES: {len(failed)}")
    sys.exit(1 if failed else 0)
