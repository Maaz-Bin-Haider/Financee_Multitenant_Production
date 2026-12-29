#!/usr/bin/env python3
"""The phone app's own routes and locks (mobile/, MOBILE_APP_PLAN.md):

* the start page and the start answer open in every state and give away nothing;
* no other view has their way past the company and subscription checks;
* three locks: the server's switch, on unless its settings say no, and two shut at the start, the company's tick
  and the person's right;
* a request of the app is refused in words it can read: signed out, somebody
  else signed in since, not switched on;
* the website is the same with and without the app;
* the company's tick in the admin panel, and what the bulk actions leave alone;
* the admin's button that signs one person out of all devices.

Everything mutates only public-schema registry fields and throwaway users, and
puts them back in ``finally``.

Run inside the web container:
    docker compose -f deploy/docker-compose.yml exec -e PYTHONPATH=/app web \
        python tests/suite/test_mobile_app.py
"""
from __future__ import annotations

from datetime import date, timedelta
import json
import os
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")

if not (Path(__file__).resolve().parents[2] / "mobile/apps.py").is_file():
    print("SKIP: the historical runtime predates the phone app.")
    raise SystemExit(0)

import django  # noqa: E402
django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.models import Group, Permission  # noqa: E402
from django.db import transaction  # noqa: E402
from django.db.models.signals import post_migrate  # noqa: E402
from django.test import Client, override_settings  # noqa: E402
from django.urls import get_resolver, reverse  # noqa: E402
from tenancy import features as registry  # noqa: E402
from tenancy.models import Company, Membership, PROVISIONING_READY  # noqa: E402

START, SHELL, MANIFEST = "/mobile/api/start/", "/mobile/", "/mobile/manifest.json"
HEADER = "HTTP_X_FINANCEE_GO"
FIELDS = ("name", "disabled_features", "is_suspended", "is_active", "paid_until", "grace_days", "warn_days_before")
HOST = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
RESULTS, USERS = [], []


def chk(name, ok, detail=""):
    RESULTS.append((name, bool(ok), "" if ok else str(detail)[:600]))
    return bool(ok)


def person(company, *rights, app=True, groups=(), **extra):
    user = get_user_model().objects.create(username=f"app_{uuid4().hex[:12]}", **extra)
    USERS.append(user)
    codenames = rights + (("use_mobile_app",) if app else ())
    user.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", codename__in=codenames))
    for group in groups:
        user.groups.add(Group.objects.get_or_create(name=group)[0])
    if company is not None:
        Membership.objects.create(user=user, company=company)
    client = Client(SERVER_NAME=HOST)
    client.force_login(user)
    client.user = user
    return client


def start(client, **headers):
    return client.get(START, **headers)


def app(client, path, scope=None, method="get", **data):
    """A request as the phone app sends it."""
    if scope is None:
        scope = start(client).json().get("scope", "")
    return getattr(client, method)(path, **data, **{HEADER: scope, "HTTP_X_REQUESTED_WITH": "XMLHttpRequest",
                                                    "HTTP_ACCEPT": "application/json"})


def setup(company, *off, on=True, **fields):
    plain = {"is_suspended": False, "is_active": True, "paid_until": None}
    Company.objects.filter(pk=company.pk).update(
        disabled_features=registry.with_phone_app(list(off), on), **{**plain, **fields})


def check_views():
    """Who may pass the company and subscription checks: these, by name. None gives business data: the
    start page and its manifest, the start answer, the PIN that signs in, and the helper that keeps the app's files."""
    def views(patterns, prefix=""):
        for one in patterns:
            where = prefix + str(one.pattern)
            if hasattr(one, "url_patterns"):
                yield from views(one.url_patterns, where)
            else:
                yield where, one.callback
    free = {(view.__module__, view.__name__) for _, view in views(get_resolver().url_patterns)
            if getattr(view, "answers_in_every_state", False)}
    chk("only the start page, its manifest, the start answer, the PIN and the worker pass in every state",
        free == {("mobile.views", name) for name in ("shell", "manifest", "start", "open_with_pin", "forget_pin",
                                                     "worker")}, free)


def check_seed():
    from mobile.apps import seed_phone_app_permission
    right = Permission.objects.get(content_type__app_label="auth", codename="use_mobile_app")
    chk("the right exists, and no group has it", not right.group_set.exists(), list(right.group_set.all()))
    chk("it is made after each migrate, not by a migration",
        any("mobile.seed_phone_app_permission" in str(entry[0]) for entry in post_migrate.receivers))
    with transaction.atomic():
        right.delete()
        seed_phone_app_permission(None)
        again = Permission.objects.filter(content_type__app_label="auth", codename="use_mobile_app")
        chk("a deleted right comes back, given to nobody",
            again.count() == 1 and not again.get().user_set.exists() and not again.get().group_set.exists())
        transaction.set_rollback(True)


def check_states(one, two, dist):
    visitor = Client(SERVER_NAME=HOST)
    member, website = person(one, "view_sale"), person(one, "view_sale", app=False)
    alone = person(None)
    operator = person(one, app=False, is_superuser=True, is_staff=True)
    setup(one)

    answer = start(visitor)
    chk("a visitor is told to sign in, and nothing else",
        answer.status_code == 200 and set(answer.json()) == {"status", "language", "build"}
        and answer.json()["status"] == "signed_out", answer.content)
    chk("the start answer is kept by no cache", "no-store" in answer.headers.get("Cache-Control", ""), answer.headers)
    chk("it brings the token the app's requests need", settings.CSRF_COOKIE_NAME in visitor.cookies)
    chk("it names the finished app the server has", answer.json()["build"] == "0123456789abcdef", answer.json())

    said = start(member).json()
    chk("a person with the company's tick and the right gets in", said["status"] == "ok", said)
    chk("the answer names the person and their own company",
        (said["name"], said["company"]) == (member.user.username, Company.objects.get(pk=one.pk).name), said)
    chk("it gives the company's currency, the server's day and how stock is kept",
        said["currency"]["code"] and said["currency"]["decimals"] in range(5)
        and said["today"] == date.today().isoformat() and said["stock"] in ("serial", "quantity", "mixed"), said)
    chk("it lists the rights in the system, and none of Django's own",
        said["rights"] == ["use_mobile_app", "view_sale"], said["rights"])
    chk("no company number, schema or email is in it",
        not any(word in json.dumps(said) for word in (one.schema_name, "schema", "@", "company_id")), said)
    chk("a PDF is made with the script that draws every language's letters, and that one comes first",
        [url.split("/")[-1].split(".")[0] for url in said["scripts"]["pdf"]] == [
            "locale_pdf", "report_pdf", "sale_invoice_pdf", "purchase_invoice_pdf", "draft_reports"],
        said["scripts"])
    chk("the scripts it names are files of the website", all(url.startswith("/static/js/") for urls in
        said["scripts"].values() for url in urls), said["scripts"])
    chk("a person without the right does not", start(website).json() == {**answer.json(), "status": "not_allowed"},
        start(website).json())
    chk("the operator needs only the company's tick", start(operator).json()["status"] == "ok")
    chk("a person without a company is told so", start(alone).json()["status"] == "no_company")

    setup(one, on=False)
    chk("without the company's tick nobody gets in", [start(c).json()["status"] for c in (member, operator, website)]
        == ["not_allowed"] * 3)
    setup(one, is_active=False)
    chk("a company that is not active is told so", start(member).json()["status"] == "inactive", start(member).json())
    today = date.today()
    for name, fields in (("suspended", {"is_suspended": True}),
                         ("unpaid past its days of grace", {"paid_until": today - timedelta(days=9), "grace_days": 3})):
        setup(one, **fields)
        said = start(member).json()
        chk(f"a {name} company is told why, and gets nothing else",
            set(said) == {"status", "language", "build", "company", "message"} and said["status"] == "blocked"
            and "suspended" in said["message"], said)
        chk(f"a {name} company still blocks every other address",
            app(member, "/sale/get-sale/?action=current", scope="").status_code in (403, 409)
            and member.get("/sale/sales/").status_code == 403)
        chk(f"the operator still gets into a {name} company", start(operator).json()["status"] == "ok")
    setup(one, paid_until=today + timedelta(days=2), warn_days_before=7)
    said = start(member).json()["subscription"]
    chk("a subscription that ends soon is announced", said and said["state"] == "expiring" and said["days_left"] == 2
        and said["paid_until"] == (today + timedelta(days=2)).isoformat(), said)
    setup(one, paid_until=today - timedelta(days=1), grace_days=3, warn_days_before=7)
    said = start(member).json()
    chk("in the days of grace the app opens, and says until when", said["status"] == "ok"
        and said["subscription"]["state"] == "grace"
        and said["subscription"]["blocked_on"], said.get("subscription"))
    setup(one)
    chk("a paid subscription is not mentioned", start(member).json()["subscription"] is None)

    looker = person(one, "view_sale", "create_sale", groups=("view_only_users",))
    chk("who may only look is marked so", start(looker).json()["read_only"] is True
        and start(member).json()["read_only"] is False)
    setup(one, "sales_reports", "stock_reports.worth" if "stock_reports.worth" in registry.all_feature_keys() else "attachments")
    said = start(member).json()["features"]
    chk("a part that is switched off is off with everything in it", said["sales_reports"] is False
        and not any(on for key, on in said.items() if key.startswith("sales_reports."))
        and said["sales"] is True, said)
    chk("the company's look and its phone app are no parts", not {"classic_look", "phone_app"} & set(said))
    member.cookies[settings.LANGUAGE_COOKIE_NAME] = "ur"
    chk("the app speaks the language chosen on the website", start(member).json()["language"] == "ur")


# ── The pages of the app, against the website's own addresses ────

# Where each of the website's addresses is in the app: beside a page the app names (mobile/pages.py),
# on its Home, in its search or its frame. A page of the website that is on neither list fails here.
IN_THE_APP = {
    "": "home", "home/": "home", "settings/": "settings", "settings/invoice-pdf/": "invoice_pdf",
    "i18n/": "frame", "authentication/": "frame", "activity/": "team_activity", "spotlight/": "search",
    "parties/": "party", "items/": "item", "payments/": "payment", "receipts/": "receipt", "contra/": "contra",
    "purchase/": "purchase", "sale/": "sale", "purchaseReturn/": "purchase_return", "saleReturn/": "sale_return",
    "set-opening/": "opening_cash", "owner-equity/": "owner_equity", "month-close/": "month_close",
    "daily-closing/": "daily_closing",
    "opening-stock/": "opening_stock", "stock-locations/": "stock_locations",
    "attachments/<str:document_type>/": "files of a document",
    "invoice-allocations/": "list_allocations", "invoices-and-bills/sales/": "list_sale",
    "invoices-and-bills/purchases/": "list_purchase", "invoices-and-bills/linked-expenses/": "list_linked_expenses",
    "landed-cost/": "list_linked_expenses",
    "draft/": "draft", "draft/convert/": "confirm", "draft/return/": "draft_return", "draft/pending/": "pending",
    "mobile/": "the app itself",
}
# These have a list of reports each, so a new report is found by its own address.
REPORTS = ("accountsReports/", "sales-reports/api/")
LEFT_OUT = ("admin/", "report-email/")
BARE = ("invoices-and-bills/", "sales-reports/")  # each leads to its first page


def addresses(patterns, prefix=""):
    for one in patterns:
        where = prefix + str(one.pattern)
        if hasattr(one, "url_patterns"):
            yield from addresses(one.url_patterns, where)
        else:
            yield where


def check_scope():
    from mobile.pages import BANKS
    from spotlight.policy import PAGES
    # A sales report's own request is named like its switch: sales_reports.sale_wise, api/sale-wise/.
    reports = {target.path.lstrip("/") for target in (*PAGES.values(), BANKS)} | {
        "sales-reports/api/" + target.report.replace("_", "-") + "/" for target in PAGES.values() if target.report}
    found, lost, parts = 0, [], [one for one in IN_THE_APP if one]
    for where in addresses(get_resolver().url_patterns):
        if where.startswith(LEFT_OUT):
            continue
        found += 1
        if where.startswith(REPORTS):
            if where not in reports:
                lost.append(where)
        elif where not in BARE and where not in IN_THE_APP and not where.startswith(tuple(parts)):
            lost.append(where)
    chk("every address of the website is in the app, or named as left out", found > 150 and not lost, lost)


def opens(client, address):
    """Whether the website opens a page for this person: it shows it, and leads nowhere else. The eight
    sales reports share one page, so there the question each of them asks is what counts."""
    page, _, report = address.partition("?report=")
    if page == "/sales-reports/":
        address = f"{page}api/{report.replace('_', '-')}/?from={date.today()}&to={date.today()}"
    return client.get(address).status_code == 200


def check_pages(one):
    from mobile.pages import BANKS, LEFT_OUT as named, OWN
    from spotlight.policy import PAGES
    setup(one)
    rights = [right.codename for right in Permission.objects.filter(content_type__app_label="auth")]
    everything, nothing = person(one, *rights), person(one)
    pages = start(everything).json()["pages"]
    asked = {**{key: target for key, target in PAGES.items() if key not in named + OWN}, "banks": BANKS}
    chk("whoever may do everything has every page of the website's list", not set(asked) - set(pages),
        set(asked) - set(pages))
    chk("the report by email, and what is the app's own, are not in it", not set(pages) & set(named + OWN), pages)
    wrong = [key for key, address in pages.items() if not opens(everything, address)]
    chk("each of them opens on the website", not wrong, wrong)
    chk("whoever has no right has no page", start(nothing).json()["pages"] == {}, start(nothing).json()["pages"])

    # One right less, one page after another: listed here exactly when the website opens it.
    listed, wrong = 0, []
    for right in sorted({perm for target in asked.values() for perm in target.perms}):
        less = person(one, *(name for name in rights if name != right))
        now = start(less).json()["pages"]
        for key, target in asked.items():
            if right in target.perms:
                listed += 1
                # The website shows the form to add one also to those whose saving it refuses.
                if key in now or (not right.startswith("create_") and opens(less, pages[key])):
                    wrong.append((right, key, key in now))
    chk("without one of its rights a page is neither listed nor opened", listed > 50 and not wrong, wrong)

    wrong = []
    for switch in sorted({registry.feature_for_path(target.path) or "" for target in asked.values()} - {""}):
        setup(one, switch)
        now = start(everything).json()["pages"]
        for key, target in asked.items():
            if registry.feature_for_path(target.path) == switch and (key in now or opens(everything, pages[key])):
                wrong.append((switch, key, key in now))
    setup(one)
    chk("a page whose part is switched off is neither listed nor opened", not wrong, wrong)

    looker = person(one, *rights, groups=("view_only_users",))
    now = start(looker).json()["pages"]
    chk("who may only look is offered no page to add on, and no draft",
        not {"add_party", "add_item", "draft", "confirm", "pending", "invoice_pdf"} & set(now)
        and {"sale", "party", "ledger"} <= set(now), sorted(now))


def check_main_switch(one, dist):
    setup(one)
    member = person(one, "view_sale")
    scope = start(member).json()["scope"]
    page = member.get(SHELL)
    chk("the start page is the finished app's", page.status_code == 200 and page.content == b"<html>app</html>"
        and "no-store" in page.headers["Cache-Control"], page.content)
    chk("an address inside the app gives the start page too", member.get("/mobile/sale/41").content == page.content)
    chk("a missing file is missing", member.get("/mobile/main.dart.js").status_code == 404)
    chk("the page never answers a change", member.post(SHELL).status_code == 405
        and member.post(START).status_code == 405)
    chk("an unknown address of the app is refused as JSON", app(member, "/mobile/api/nothing/").status_code == 404
        and app(member, "/mobile/api/nothing/").json()["status"] == "error")
    chk("the manifest is one", member.get(MANIFEST).headers["Content-Type"] == "application/manifest+json")
    with override_settings(MOBILE_APP_ENABLED=False):
        chk("switched off, /mobile/ leads to the website", member.get(SHELL).status_code == 302
            and member.get(SHELL).headers["Location"] == reverse("home_redirect"))
        chk("switched off, the start answer says only that", set(start(member).json()) == {"status", "language", "build"}
            and start(member).json()["status"] == "off")
        chk("switched off, there is no manifest", member.get(MANIFEST).status_code == 404)
        refused = app(member, "/sale/get-sale/?action=current", scope=scope)
        chk("switched off, an app still open is refused", refused.status_code == 403
            and refused.json()["phone_app"] == "off", refused.content)
        chk("switched off, the website is not", member.get("/sale/sales/").status_code == 200)
    with override_settings(MOBILE_APP_DIR=dist / "nowhere"):
        chk("a server without the finished app says so", member.get(SHELL).status_code == 503)


def check_requests(one, two):
    """What the app's own header adds to the website's addresses."""
    url = "/sale/get-sale-summary/"
    setup(one), setup(two)
    first, second = person(one, "view_sale"), person(two, "view_sale")
    mine, theirs = start(first).json(), start(second).json()
    chk("two people of two companies share no code", not {mine["scope"], mine["owner"]} & {theirs["scope"], theirs["owner"]})
    chk("each sees their own company", (mine["company"], theirs["company"])
        == tuple(Company.objects.get(pk=c.pk).name for c in (one, two)))
    answer = app(first, url, scope=mine["scope"])
    chk("their own code is accepted", answer.status_code == 200, (answer.status_code, answer.content))
    for name, scope in (("another person's", theirs["scope"]), ("an empty", ""), ("a made-up", "f" * 64)):
        refused = app(first, url, scope=scope)
        chk(f"{name} code is refused", refused.status_code == 409 and refused.json()["status"] == "changed", refused.content)
    chk("nothing the app is told is kept by the phone",
        app(first, url, scope=mine["scope"]).headers["Cache-Control"] == "private, no-store")

    out = app(Client(SERVER_NAME=HOST), url, scope=mine["scope"])
    chk("a session that ended is said in JSON, not with the sign-in page",
        out.status_code == 401 and out.json()["status"] == "signed_out", out.content)
    again = Client(SERVER_NAME=HOST)
    again.force_login(first.user)
    chk("the next sign-in of the same person has a code of its own",
        start(again).json()["scope"] != mine["scope"] and start(again).json()["owner"] == mine["owner"])
    chk("a screen of the last sign-in cannot go on", app(again, url, scope=mine["scope"]).status_code == 409)

    first.user.user_permissions.remove(Permission.objects.get(codename="use_mobile_app", content_type__app_label="auth"))
    refused = app(first, url, scope=mine["scope"])
    chk("a right taken away stops an open app at once", refused.status_code == 403
        and refused.json()["phone_app"] == "not_allowed", refused.content)
    chk("and not the website", first.get("/sale/sales/").status_code == 200)
    refused = app(second, "/purchase/purchasing/", scope=theirs["scope"])
    chk("a right the person never had is refused as on the website", refused.status_code == 403
        and refused.json()["status"] == "denied" and "phone_app" not in refused.json(), refused.content)
    setup(two, "sales")
    refused = app(second, "/sale/sales/", scope=theirs["scope"])
    chk("a part switched off for the company is refused as on the website", refused.status_code == 403
        and refused.json()["status"] == "denied", refused.content)
    setup(two)
    page, plain = app(second, "/sale/sales/", scope=theirs["scope"]), second.get("/sale/sales/")
    chk("without the header the website is as it was", plain.status_code == page.status_code == 200
        and plain.headers.get("Cache-Control") != "private, no-store")
    chk("signing in and out needs no code", app(second, "/authentication/logout/", scope="").status_code in (200, 302)
        and start(second).json()["status"] == "signed_out")


def check_company_page(one):
    from financee.admin_site import financee_admin_site
    from tenancy.admin import LOOK_FIELD, PHONE_APP_FIELD, CompanyAdminForm

    key = registry.PHONE_APP
    chk("the tick is none of the feature switches", key not in registry.all_feature_keys()
        and key not in registry.default_disabled_features())
    chk("it is not counted as something switched off", registry.switched_off_count([key, "a", registry.CLASSIC_LOOK]) == 1)
    chk("the key is kept once, and taken away whole", registry.with_phone_app(["a", key, "b", key], True) == [key, "a", "b"]
        and registry.with_phone_app(["a", key], False) == ["a"] and registry.with_phone_app(None, False) == [])
    chk("a company without the key has no phone app", Company(name="x", disabled_features=[]).phone_app is False
        and Company(name="x", disabled_features=registry.default_disabled_features()).phone_app is False)
    chk("the tick starts empty for a new company", CompanyAdminForm().fields[PHONE_APP_FIELD].initial is False)

    setup(one, "sales_reports", registry.CLASSIC_LOOK, on=False)
    company = Company.objects.get(pk=one.pk)
    form = CompanyAdminForm(instance=company)
    chk("the page shows what the company has", form.fields[PHONE_APP_FIELD].initial is False
        and form.fields[LOOK_FIELD].initial is True)

    admin = financee_admin_site._registry[Company]

    class Quiet:
        user = get_user_model()(is_superuser=True, is_staff=True, is_active=True)

    admin.message_user = lambda *args, **kwargs: None
    try:
        for on in (True, False):
            setup(one, "sales_reports", registry.CLASSIC_LOOK, on=on)
            left = []
            for name in ("apply_default_features", "enable_all_features"):
                action = getattr(admin, name, None)
                if action is None:
                    left.append(f"no action {name}")
                    continue
                action(Quiet(), Company.objects.filter(pk=one.pk))
                now = Company.objects.get(pk=one.pk)
                left.append((now.phone_app, now.new_look))
            chk(f"the bulk actions leave a phone app that is {'on' if on else 'off'}, and the look, as they are",
                left == [(on, True)] * 2, left)
    finally:
        del admin.message_user


def check_sign_out(one):
    """A lost phone: one person's sign-ins end everywhere, and nobody else's."""
    lost, other = person(one), person(one)
    phone, browser = Client(SERVER_NAME=HOST), Client(SERVER_NAME=HOST)
    for device in (phone, browser):
        device.force_login(lost.user)
    operator = person(None, app=False, is_staff=True, is_superuser=True)
    user_page = reverse("admin:auth_user_change", args=[lost.user.pk])
    button = reverse("admin:auth_user_sign_out", args=[lost.user.pk])
    chk("the user's page in the admin leads to the button", button in operator.get(user_page).content.decode())

    def signed_in():
        return [start(one).json()["status"] != "signed_out" for one in (lost, phone, browser)]
    asked = operator.get(button)
    chk("it asks first, and names the person", asked.status_code == 200 and lost.user.username in asked.content.decode()
        and signed_in() == [True] * 3, asked.content[:300])
    for name, client in (("a colleague", other), ("the person", phone), ("nobody", Client(SERVER_NAME=HOST))):
        refused = client.post(button)
        chk(f"{name} cannot press it", refused.status_code in (302, 403) and signed_in() == [True] * 3, refused.status_code)
    strict = Client(SERVER_NAME=HOST, enforce_csrf_checks=True)
    strict.force_login(operator.user)
    chk("nor can another website's page", strict.post(button).status_code == 403 and signed_in() == [True] * 3)
    done = operator.post(button, follow=True)
    chk("pressed, every sign-in of that person ends", signed_in() == [False] * 3 and "3 sign-ins ended" in done.content.decode(),
        (signed_in(), done.content[-1500:]))
    chk("and nobody else's", start(other).json()["status"] != "signed_out" and start(operator).json()["status"] != "signed_out")
    chk("it is noted in the admin's history", "Signed out of all devices" in
        operator.get(reverse("admin:auth_user_history", args=[lost.user.pk])).content.decode())
    phone.force_login(lost.user)
    chk("the person can sign in again", start(phone).json()["status"] != "signed_out")
    chk("somebody who does not exist cannot be signed out", operator.post(
        reverse("admin:auth_user_sign_out", args=[2 ** 31 - 1])).status_code == 404)


def main():
    companies = list(Company.objects.filter(is_active=True, provisioning_state=PROVISIONING_READY)
                     .exclude(schema_name="").order_by("id")[:2])
    if len(companies) < 2:
        print("FAIL: this test needs two companies (manage.py provision_tenant).")
        return 1
    one, two = companies
    before = {company.pk: {field: getattr(company, field) for field in FIELDS} for company in companies}
    try:
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            (dist / "index.html").write_text("<html>app</html>")
            (dist / "manifest.json").write_text("{}")
            (dist / "build.txt").write_text("0123456789abcdef\n")
            check_views()
            chk("the main switch is on unless the server's settings say otherwise",
                settings.MOBILE_APP_ENABLED is (os.environ.get("MOBILE_APP_ENABLED", "True") == "True"))
            check_seed()
            check_scope()
            with override_settings(MOBILE_APP_ENABLED=True, MOBILE_APP_DIR=dist):
                check_states(one, two, dist)
                check_main_switch(one, dist)
                check_requests(one, two)
                check_pages(one)
            check_company_page(one)
            check_sign_out(one)
    finally:
        for pk, fields in before.items():
            Company.objects.filter(pk=pk).update(**fields)
        get_user_model().objects.filter(pk__in=[user.pk for user in USERS]).delete()

    failed = [(name, detail) for name, ok, detail in RESULTS if not ok]
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}: {name}{' :: ' + detail if detail else ''}")
    print(f"\nphone app: {len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    print(f"TOTAL FAILURES: {len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
