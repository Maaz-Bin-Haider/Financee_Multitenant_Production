"""Shared by the modules that compare the phone app's saves with the website's.

Two companies are made alike: in one, somebody saves through the website's own screens; in the other,
somebody sends the same through the phone app. After every step the answers are compared, and every
table of the two companies. ``Twins`` makes them, sends to them and compares them; ``twins_run`` drops
them at the end.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import copy
from dataclasses import dataclass
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
import traceback
from collections.abc import Callable
from unittest import mock
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")

if not (ROOT / "mobile/apps.py").is_file():
    # The release gates also run this suite against an older published image.
    print("SKIP: the historical runtime predates the phone app.")
    raise SystemExit(0)

import django  # noqa: E402
django.setup()

import psycopg2  # noqa: E402
from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.models import Group, Permission  # noqa: E402
from django.contrib.messages import SUCCESS, get_messages  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connection  # noqa: E402
from django.http import JsonResponse  # noqa: E402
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


@contextmanager
def one_at_a_time():
    """Making a company, dropping one and deleting users all lock what the companies share. Two runs side by side
    would each wait for the other."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_lock(hashtext('twins'))")
        try:
            yield
        finally:
            cursor.execute("SELECT pg_advisory_unlock(hashtext('twins'))")


def alongside(*jobs):
    """Runs them at the same moment, each with a connection of its own."""
    def one(job):
        try:
            return job()
        finally:
            connection.close()
    with ThreadPoolExecutor(len(jobs)) as pool:
        return [future.result() for future in [pool.submit(one, job) for job in jobs]]


class Form(dict):
    """What a page sends as a form."""

    def __or__(self, other):
        return type(self)({**self, **other})


class Plain(Form):
    """And as one the website answers in JSON, not with a page."""


def in_words(client, path, form, **headers):
    """The website answers a form with a page, or the way to one, that says in a message what became of it. Here it
    is said the way the other screens are answered."""
    client.cookies.pop("messages", None)  # what no page has shown yet
    response = client.post(path, form, **headers)
    told = list(get_messages(response.wsgi_request))
    done = any(one.level == SUCCESS for one in told)
    said = {"success": done, "status": "success" if done else "error", "message": " ".join(str(one) for one in told)}
    answer = JsonResponse(said, status=response.status_code if response.status_code >= 400 else 200 if done else 400)
    answer.json = lambda: said
    return answer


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
        if isinstance(body, Form):
            if APP_HEADER not in self.headers and not isinstance(body, Plain):
                return in_words(self.client, path, body, **self.headers, **headers)
            return self.client.post(path, body, **self.headers, **headers)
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
        with one_at_a_time():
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

    def beforehand(self, path, body):
        """Something both companies already have: their owner saves it on the website."""
        owner = Client(SERVER_NAME=HOST)
        owner.force_login(self.owner.user)
        said = (in_words(owner, path, body) if isinstance(body, Form) and not isinstance(body, Plain) else
                owner.post(path, body) if isinstance(body, Form) else
                owner.post(path, json.dumps(body), content_type="application/json")).json()
        assert said.get("success") or said.get("ok") or said.get("status") == "success", said
        return said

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
                    elif table == "document_attachments" and name in ("storage_path", "stored_name"):
                        # Its folder is the company's, and its own name random.
                        kept[name] = re.sub(r"^tenant_company_\d+/|[0-9a-f]{32}", "", str(kept[name]))
                    elif name == "payload" and isinstance(kept[name], list):
                        # What a request asked, and who did: at the end, or before the reason. A document in it
                        # may have the same number, so only that place is looked at.
                        who = -1 if table == "stock_location_requests" else -2
                        if kept[name][who] == self.t.user_id:
                            kept[name] = [*kept[name]]
                            kept[name][who] = "the owner"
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
        with one_at_a_time(), connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA "{self.company.schema_name}" CASCADE')
            self.company.delete()


def opened(person, reader, number, asked="current_id"):
    """A saved document, asked for the way its own reader is: in the address, beside it, or by its name."""
    if callable(reader):
        return reader(person, number)
    return person.get(reader.format(number)) if "{}" in reader else person.get(reader, action="current", **{asked: number})


def without_names(said, username):
    """An answer without what differs by its nature: who the owner is, and the hour."""
    said = json.loads(json.dumps(said).replace(username, "the owner"))
    if isinstance(said.get("transfer"), dict):
        said["transfer"].pop("created_at", None)
    return said


def priced_as_text(body):
    """The website sends a price as a number and the app as text: "900.00". A price that is none is sent as it is."""
    lines = body.get("items")
    if not isinstance(lines, list):
        return body
    return {**body, "items": [{**line, "unit_price": f"{line['unit_price']:.2f}"}
                              if isinstance(line.get("unit_price"), (int, float)) else line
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
            twin.beforehand("/purchase/purchasing/", {
                "party_name": VENDOR, "purchase_date": date, "items": bill, "action": "submit", "description": "",
                "purchase_type": "credit"})

    def same_books(self, name):
        one, two = self.site.books(), self.app.books()
        other = {table: {"website": [row for row in one[table] if row not in two[table]][:2],
                         "app": [row for row in two[table] if row not in one[table]][:2]}
                 for table in one if one[table] != two[table]}
        return chk(f"{self.kind}: {name}: the same books", one.keys() == two.keys() and not other, other)

    def save(self, name, path, body, reader=None, number=None, saved=None, asked="current_id", opens=True):
        """Sends it to both, the app with a key and the version it opened. Compares what each answers, then
        everything they hold. ``saved`` says what should have come of it, ``opens`` that a document did."""
        said = []
        for twin in self.both:
            more = {}
            if number:
                seen = opened(twin.owner, reader, number, asked)
                more = {"version": seen.headers.get("X-Financee-Go-Version")} if twin.in_app else {}
            if twin.in_app:
                more["key"] = str(uuid4())
            response = twin.owner.post(path, priced_as_text(body) if twin.in_app else body, **more)
            answer = response.json()
            entries = answer.pop("entry", None)
            said.append((response.status_code, without_names(answer, twin.owner.user.username)))
        (site_code, site), (app_code, app) = said
        entry = entries  # the app was the second
        done = site.get("success") is True or site.get("status") == "success" or site.get("ok") is True
        chk(f"{self.kind}: {name}: the same answer", (site_code, site) == (app_code, app), said)
        if saved is not None:
            chk(f"{self.kind}: {name}: {'saved' if saved else 'refused'}", done == saved, site)
        chk(f"{self.kind}: {name}: the app gets the document as it is now",
            (entry is not None) == done and (not done or bool(entry["document"] and entry["version"]) == (opens and not any(
                str(one).startswith("delete") for one in (body.get("action"), path.strip("/").rsplit("/", 1)[-1])))), entry)
        self.same_books(name)
        return app, entry


# ── What holds for every document the app saves ─────────────────────

@dataclass(frozen=True)
class Paper:
    """One of the documents, for the checks every one of them has to pass."""
    kind: str  # as mobile/saving.py calls it
    path: str
    reader: str | Callable
    count: str  # a query: how many there are
    right: str  # view_<right>, create_<right>
    number: str  # its number in the saved document
    new: Callable  # n -> what the page sends for the nth one
    changed: Callable | None  # (n, number) -> the same one with something else in it; None where nothing can be
    gone: Callable  # number -> (address, what the page sends to delete it)
    asked: str = "current_id"
    within: str = ""  # where the reader gives the document under a name
    changes: Callable | None = None  # number -> the address a change is sent to, where that is another one
    recorded: bool = True  # in Team Activity, as the website does
    deletes: bool = True  # False where nothing is ever deleted, and ``gone`` only takes it back

    def open(self, person, number):
        """(document, version)"""
        answer = opened(person, self.reader, number, self.asked)
        said = answer.json()
        return (said.get(self.within) or {}) if self.within else said, answer.headers.get("X-Financee-Go-Version")

    def change(self, number):
        return self.changes(number) if self.changes else self.path


def once(twins, paper):
    """One press of Save makes one entry, whatever happens on the way."""
    app, t, kind = twins.app.owner, twins.app.t, f"{twins.kind}, {paper.kind}"

    def held():
        return t.q(f"SELECT ({paper.count}), (SELECT count(*) FROM activity_events), (SELECT count(*) FROM mobile_requests), "
                   "(SELECT count(*) FROM journallines), (SELECT count(*) FROM purchaseunits WHERE in_stock)")[0]

    def grew(before):
        return [now - then for now, then in zip(held(), before)]

    key, before = str(uuid4()), held()
    one = app.post(paper.path, paper.new(1), key=key).json()
    after = held()
    chk(f"{kind}: one save makes one document, one activity and one key", grew(before)[:3] == [1, paper.recorded, 1], (one, grew(before)))
    number = (one.get("entry") or {}).get("id")
    chk(f"{kind}: the app is told its number and what was saved",
        number and one["entry"]["document"][paper.number] == number and one["entry"]["version"], one)
    again = app.post(paper.path, paper.new(1), key=key).json()
    chk(f"{kind}: the same save sent again is answered with the same document",
        again.get("success") and again.get("entry") == one["entry"], again)
    chk(f"{kind}: and saves nothing", held() == after, grew(after))
    other = app.post(paper.path, paper.new(2), key=key)
    chk(f"{kind}: another one with the same key is refused", other.status_code == 409 and held() == after, other.content)
    told = app.settle(paper.kind, key).json()
    chk(f"{kind}: asked after a lost answer, the server knows it", told.get("saved") is True and told["entry"] == one["entry"],
        told)

    phones = [app.again() for _ in range(3)]
    key, before = str(uuid4()), held()
    said = alongside(*[lambda phone=phone: phone.post(paper.path, paper.new(2), key=key).json() for phone in phones])
    chk(f"{kind}: three copies at the same moment make one", len({(one.get("entry") or {}).get("id") for one in said}) == 1
        and all(one.get("entry") for one in said) and grew(before)[:3] == [1, paper.recorded, 1], (said, grew(before)))

    key, before = str(uuid4()), held()
    told = app.settle(paper.kind, key).json()
    chk(f"{kind}: a key nothing was saved with: not saved", told == {"status": "success", "saved": False}, told)
    late = app.post(paper.path, paper.new(3), key=key)
    chk(f"{kind}: a late copy of it can then save nothing", late.status_code == 409 and grew(before) == [0, 0, 1, 0, 0],
        (late.content, grew(before)))

    # The worker dies after the website's own code has finished, before the end of the transaction.
    key, before = str(uuid4()), held()
    with mock.patch("mobile.saving.entry_of", side_effect=RuntimeError("the worker died")):
        died = app.post(paper.path, paper.new(3), key=key)
    chk(f"{kind}: a worker that dies in the middle leaves nothing", died.status_code == 500 and held() == before,
        (died.content, grew(before)))
    third = app.post(paper.path, paper.new(3), key=key).json()
    chk(f"{kind}: and the entry can be sent again", third.get("entry"), third)

    before, (path, gone) = held(), paper.gone(number)
    for name, response in (("without a key", app.post(paper.path, paper.new(4))),
                           ("of a delete without a version", app.post(path, gone, key=str(uuid4()))),
                           ("that is no entry", app.post(paper.path, [1], key=str(uuid4())))):
        chk(f"{kind}: a save {name} is refused", response.status_code == 400 and held() == before,
            (response.status_code, response.content))
    return number, third["entry"]["id"]


def counts_once(twins, what, count, number, address, body, next_body):
    """One press of Save counts once, whatever happens on the way, for a save that leaves no document to open.
    ``count`` is a query, ``number`` what the save is known by, or None where the database gives it one."""
    app, t, kind = twins.app.owner, twins.app.t, f"{twins.kind}, {what}"
    key, before = str(uuid4()), t.one(count)
    phones = [app.again() for _ in range(3)]
    said = alongside(*[lambda phone=phone: phone.post(address, body, key=key).json() for phone in phones])
    chk(f"{kind}: three copies at the same moment count once", all(one.get("entry") for one in said)
        and t.one(count) == before + 1, (said, before, t.one(count)))
    again = app.post(address, body, key=key).json()
    chk(f"{kind}: sent once more it is answered, and not counted", again.get("success") and "" not in again
        and t.one(count) == before + 1, again)
    told = app.settle(what, key).json()
    chk(f"{kind}: asked after a lost answer, the server knows it", told.get("saved") is True
        and told["entry"]["id"] == (number or said[0]["entry"]["id"]) and told["entry"]["document"] is None, told)
    unused = str(uuid4())
    chk(f"{kind}: a key nothing was saved with: not saved", app.settle(what, unused).json().get("saved") is False)
    late = app.post(address, next_body, key=unused)
    chk(f"{kind}: a late copy of it can then save nothing", late.status_code == 409 and t.one(count) == before + 1,
        late.content)
    chk(f"{kind}: without a key it is refused", app.post(address, next_body).status_code == 400
        and t.one(count) == before + 1)
    colleague = Person(twins.app.company, in_app=True, superuser=True)
    chk(f"{kind}: a colleague cannot ask about my save", colleague.settle(what, key).status_code == 409)


def meanwhile(twins, paper, number, other):
    """What somebody else did to a document after it was opened is not written over."""
    app, site, t = twins.app.owner, Person(twins.app.company, superuser=True), twins.app.t
    kind = f"{twins.kind}, {paper.kind}"
    document, version = paper.open(app, number)
    chk(f"{kind}: opened twice, the same version", version and version == paper.open(app, number)[1], document)
    if paper.changed:
        theirs = site.post(paper.change(number), paper.changed(1, number)).json()
        chk(f"{kind}: somebody changes it on the website",
            theirs.get("success") or theirs.get("ok") or theirs.get("status") == "success", theirs)
        now = paper.open(app, number)
        chk(f"{kind}: which gives it another version", now[1] != version, now)
        mine = app.post(paper.change(number), paper.new(1) | paper.changed(1, number), key=str(uuid4()), version=version)
        chk(f"{kind}: a change made from the old one is refused",
            mine.status_code == 409 and mine.json()["status"] == "stale", mine.content)
        path, gone = paper.gone(number)
        mine = app.post(path, gone, key=str(uuid4()), version=version)
        chk(f"{kind}: so is deleting it", mine.status_code == 409 and paper.open(app, number) == now, mine.content)
    if not paper.deletes:
        return
    path, gone = paper.gone(other)
    version = paper.open(app, other)[1]
    theirs = site.post(path, gone).json()
    chk(f"{kind}: somebody deletes another", theirs.get("success") or theirs.get("status") == "success", theirs)
    mine = app.post(path, gone, key=str(uuid4()), version=version)
    chk(f"{kind}: deleting it once more says so", mine.status_code == 409 and mine.json()["status"] == "deleted", mine.content)
    if paper.changed:
        mine = app.post(paper.path, paper.changed(3, other), key=str(uuid4()), version=version)
        chk(f"{kind}: and a change does not make it again", mine.status_code == 409 and mine.json()["status"] == "deleted",
            mine.content)
    chk(f"{kind}: it is not among them any more",
        paper.open(app, other)[0].get(paper.number) is None and paper.open(app, other)[1] is None)


def apart(twins, paper, number):
    """One person's key and documents are out of reach of everybody else."""
    company, app, t = twins.app.company, twins.app.owner, twins.app.t
    kind = f"{twins.kind}, {paper.kind}"
    key = str(uuid4())
    mine = app.post(paper.path, paper.new(4), key=key).json()
    chk(f"{kind}: saved, to be asked about", mine.get("entry"), mine)
    colleague = Person(company, in_app=True, superuser=True)
    for name, said in (("ask about my save", colleague.settle(paper.kind, key)),
                       ("be answered with it", colleague.post(paper.path, paper.new(4), key=key))):
        chk(f"{kind}: a colleague cannot {name}", said.status_code == 409 and b"entry" not in said.content, said.content)
    # The other company has one with this number too.
    stranger = Person(twins.site.company, in_app=True, superuser=True)
    chk(f"{kind}: in another company the key was never used", stranger.settle(paper.kind, key).json().get("saved") is False)
    before = t.q(paper.count)
    path, gone = paper.gone(mine["entry"]["id"])
    stranger.post(path, gone, key=str(uuid4()), version=mine["entry"]["version"])
    chk(f"{kind}: a stranger with my number and version touches nothing of mine", t.q(paper.count) == before)

    look, make = f"view_{paper.right}", f"create_{paper.right}"
    n = 5
    for name, person, allowed in (
            ("no right to it", Person(company, in_app=True), False),
            ("only the right to look", Person(company, look, in_app=True), False),
            ("the right, in the group that may only look",
             Person(company, look, make, in_app=True, groups=("view_only_users",)), False),
            ("the right to make one", Person(company, look, make, in_app=True), True)):
        said = person.post(paper.path, paper.new(n), key=str(uuid4()))
        chk(f"{kind}: somebody with {name} {'can' if allowed else 'cannot'}", (b'"entry"' in said.content) == allowed,
            said.content)
        if allowed:
            entry = said.json()["entry"]
            if paper.deletes:
                path, gone = paper.gone(entry["id"])
                said = person.post(path, gone, key=str(uuid4()), version=entry["version"])
                chk(f"{kind}: but not delete it", b'"entry"' not in said.content, said.content)
            key = str(uuid4())
            person.post(paper.path, paper.new(6), key=key)
            person.user.user_permissions.remove(*Permission.objects.filter(codename__in=(look, make)))
            told = person.settle(paper.kind, key).json()
            chk(f"{kind}: who may no longer see it is told the number, not the document",
                told.get("saved") is True and told["entry"]["id"] and told["entry"]["document"] is None, told)
    before = t.one("SELECT count(*) FROM mobile_requests")
    plain = Person(company, superuser=True).post(paper.path, paper.new(7), key=str(uuid4())).json()
    chk(f"{kind}: the website's own requests do not come through here", "entry" not in plain
        and (plain.get("success") or plain.get("status") == "success" or plain.get("ok"))
        and t.one("SELECT count(*) FROM mobile_requests") == before, plain)


def every_document(twins, paper):
    number, other = once(twins, paper)
    meanwhile(twins, paper, number, other)
    apart(twins, paper, number)


def written(page, name):
    """What the website wrote into a page of its own for the page's script."""
    found = re.search(rf'<script id="{name}" type="application/json">(.*?)</script>', page, re.S)
    return json.loads(found[1]) if found else None


def the_screen(twins, name, path, right, website, switch):
    """The app's screen is given what the page carries, and only for whoever may open that page. ``website`` makes
    it out of the page."""
    company, owner, kind = twins.app.company, twins.app.owner, f"{twins.kind}, {name}"
    address = f"/mobile/api/screen/{name}/"
    page = Person(company, superuser=True).get(path).content.decode()
    told, expected = owner.get(address), {"status": "success", **website(page)}
    chk(f"{kind}: the app is given what the page carries", told.status_code == 200 and told.json() == expected,
        (told.content, expected))
    chk(f"{kind}: and never a generated serial", not GENERATED.search(told.content))
    for who, person in (("may open the page", Person(company, right, in_app=True)), ("may not", Person(company, in_app=True))):
        opens, said = person.get(path).status_code == 200, person.get(address)
        chk(f"{kind}: somebody who {who} gets it as they get the page",
            (said.status_code == 200) == opens == (who != "may not"), said.content)
        if opens:
            chk(f"{kind}: without the names they may not see there either",
                said.json()["parties"] is None and said.json().get("names") is None, said.content)
    before = company.disabled_features
    Company.objects.filter(pk=company.pk).update(disabled_features=with_phone_app([switch], True))
    closed = owner.get(address)
    Company.objects.filter(pk=company.pk).update(disabled_features=before)
    chk(f"{kind}: switched off for the company, it is refused", closed.status_code == 403 and b"parties" not in closed.content,
        closed.content)


def names_of(t):
    """(the parties, the items) a box of the website offers."""
    return (t.one("SELECT json_agg(party_name ORDER BY party_name) FROM parties WHERE NOT COALESCE(is_cash, false)"),
            t.one("SELECT json_agg(item_name ORDER BY item_name) FROM items"))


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
        with one_at_a_time():
            get_user_model().objects.filter(pk__in=PEOPLE).delete()
    failed = [name for name, ok, _ in RESULTS if not ok]
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}: {name}{' :: ' + detail if detail else ''}")
    print(f"\n{title}: {len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    print(f"TOTAL FAILURES: {len(failed)}")
    sys.exit(1 if failed else 0)
