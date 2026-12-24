#!/usr/bin/env python3
"""The admin panel's own pages: Home, companies, people, permissions, payments, activity and the search.

Pages are read and sent back the way a browser does it, so "saving a page nobody touched changes nothing"
is tested on what the page really holds. Everything is rolled back.
"""

from datetime import date, timedelta
from html.parser import HTMLParser
from io import StringIO
import os
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]


class Form(HTMLParser):
    """What a browser would send for one form of a page."""

    def __init__(self, html, form_id):
        super().__init__()
        self.form_id, self.inside, self.fields, self.ticks = form_id, False, [], []
        self.select = self.area = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.inside = attrs.get("id") == self.form_id
        if not self.inside or "disabled" in attrs and tag != "option":
            return
        name, value = attrs.get("name"), attrs.get("value", "")
        if tag == "input" and name:
            kind = attrs.get("type", "text")
            if kind in ("checkbox", "radio"):
                self.ticks.append((name, attrs.get("value", "on")))
                if "checked" in attrs:
                    self.fields.append((name, attrs.get("value", "on")))
            elif kind != "submit":
                self.fields.append((name, value))
        elif tag == "select" and name:
            self.select = [name, None, "multiple" in attrs]
        elif tag == "option" and self.select:
            if "selected" in attrs or self.select[1] is None and not self.select[2]:
                self.select[1] = value
        elif tag == "textarea" and name:
            self.area = [name, ""]

    def handle_data(self, data):
        if self.area:
            self.area[1] += data

    def handle_endtag(self, tag):
        if tag == "form":
            self.inside = False
        elif tag == "select" and self.select:
            if self.select[1] is not None:
                self.fields.append((self.select[0], self.select[1]))
            self.select = None
        elif tag == "textarea" and self.area:
            self.fields.append(tuple(self.area))
            self.area = None

    def sent(self, **changes):
        data = {}
        for name, value in self.fields:
            data.setdefault(name, []).append(value)
        for name, value in changes.items():
            data.pop(name, None)
            if value is not None:
                data[name] = value
        return data


def run():
    from django.conf import settings
    from django.contrib.admin.models import LogEntry
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.core.management import call_command
    from django.db import connection, transaction
    from django.test import Client
    from django.test.utils import CaptureQueriesContext
    from django.urls import reverse
    from django.utils import timezone

    from financee import admin_panel, admin_rights
    from tenancy.models import Company, Currency, Membership, SubscriptionPayment

    User = get_user_model()
    tag = uuid4().hex[:8]
    today = timezone.localdate()

    def said(model, pk):
        entry = LogEntry.objects.filter(content_type__model=model, object_id=str(pk)).order_by("-pk").first()
        return entry.get_change_message() if entry else ""

    def codes(person):
        return set(person.user_permissions.values_list("codename", flat=True))

    with transaction.atomic():
        call_command("provision_tenant", f"Panel Company {tag}", all_features=True, stdout=StringIO())
        company = Company.objects.get(name=f"Panel Company {tag}")
        host = next((value.lstrip(".") for value in settings.ALLOWED_HOSTS if value not in ("*", "")), "localhost")
        admin = User.objects.create(username=f"panel_admin_{tag}", is_staff=True, is_superuser=True)
        worker = User.objects.create(username=f"panel_worker_{tag}", is_staff=True, email=f"{tag}@example.invalid")
        Membership.objects.create(user=worker, company=company)
        client = Client(SERVER_NAME=host)
        client.force_login(admin)

        def search_path():
            with connection.cursor() as cursor:
                cursor.execute("SHOW search_path")
                return cursor.fetchone()[0]

        # Every request ends with the tenant middleware's own reset; a page that reads no company shows
        # where that leaves the connection.
        assert client.get(reverse("admin:tenancy_currency_changelist")).status_code == 200
        started_with = search_path()
        assert "tenant_company" not in started_with, started_with

        def page(url, code=200, **query):
            response = client.get(url, query)
            assert response.status_code == code, (url, response.status_code)
            return response.content.decode()

        company_url = reverse("admin:tenancy_company_change", args=[company.pk])
        worker_url = reverse("admin:auth_user_change", args=[worker.pk])
        pay_url = reverse("admin:tenancy_company_record_payment", args=[company.pk])
        preview_url = reverse("admin:tenancy_company_payment_preview", args=[company.pk])
        suspend_url = reverse("admin:tenancy_company_suspend", args=[company.pk])
        rights_url = reverse("admin:auth_user_rights", args=[worker.pk])
        lists = [reverse(f"admin:{name}") for name in (
            "index", "panel_changes", "panel_find", "user_activity", "tenancy_company_changelist",
            "tenancy_company_add", "auth_user_changelist", "auth_user_add", "tenancy_subscriptionpayment_changelist",
            "tenancy_subscriptionpayment_add", "tenancy_subscriptionemaillog_changelist",
            "tenancy_currency_changelist", "tenancy_membership_changelist", "auth_group_changelist",
            "auth_group_add")]

        # ── Only an administrator opens anything here, and a refused save saves nothing ──
        other = Client(SERVER_NAME=host)
        for who in (None, worker):
            if who:
                other.force_login(who)
            for url in [*lists, company_url, worker_url, pay_url, preview_url, suspend_url, rights_url]:
                response = other.get(url)
                assert response.status_code == 302 and "/login/" in response["Location"], (who, url, response.status_code)
            for url, data in ((suspend_url, {"do": "suspend"}), (worker_url, {"username": worker.username}),
                              (pay_url, {"amount": 5, "months_covered": 1, "date_received": today})):
                assert other.post(url, data).status_code in (302, 403), url
        company.refresh_from_db()
        assert not company.is_suspended and not company.subscription_payments.exists()
        for url in [*lists, company_url, worker_url, pay_url, suspend_url]:
            page(url)
        assert page(reverse("admin:index")).count('aria-current="page"') == 2, "The menu and the phone's bar mark Home."

        # ── The panel's words are English, so its pages are, and the website's language stays the person's own ──
        for language in ("ur", "ar"):
            client.cookies["django_language"] = language
            for url in (reverse("admin:index"), company_url, reverse("admin:auth_user_password_change", args=[worker.pk])):
                html = page(url)
                assert '<html lang="en"' in html and 'dir="ltr"' in html, (language, url, html[:200])
            stranger = Client(SERVER_NAME=host)
            stranger.cookies["django_language"] = language
            assert 'dir="ltr"' in stranger.get(reverse("admin:login")).content.decode()
            assert f'lang="{language}"' in stranger.get(settings.LOGIN_URL).content.decode(), language
        del client.cookies["django_language"]

        # ── Every permission is on the page once, and a page nobody touched changes nothing ──
        everything = {str(pk) for pk in Permission.objects.values_list("pk", flat=True)}
        some = list(Permission.objects.filter(codename__in=[
            "view_sale", "create_sale", "use_mobile_app", "view_full_party_balance", "change_user"]))
        assert len(some) == 5, some
        worker.user_permissions.set(some)
        group, _ = Group.objects.get_or_create(name=f"panel_group_{tag}")
        group.permissions.set(some[:2])
        for url, form_id, name in ((worker_url, "user_form", "user_permissions"),
                                   (reverse("admin:auth_group_change", args=[group.pk]), "group_form", "permissions")):
            shown = [value for field, value in Form(page(url), form_id).ticks if field == name]
            assert len(shown) == len(set(shown)) and set(shown) == everything, (url, len(shown), len(everything))
        before = User.objects.filter(pk=worker.pk).values().get()
        form = Form(page(worker_url), "user_form")
        assert client.post(worker_url, form.sent(_continue="1")).status_code == 302
        assert User.objects.filter(pk=worker.pk).values().get() == before
        assert codes(worker) == {permission.codename for permission in some}, codes(worker)

        # ── One permission more and one less are said by name ──
        ticked = {str(permission.pk) for permission in some}
        gone, new = (Permission.objects.get(codename=code, content_type__model="user")
                     for code in ("create_sale", "view_purchase"))
        form = Form(page(worker_url), "user_form")
        client.post(worker_url, form.sent(user_permissions=[*(ticked - {str(gone.pk)}), str(new.pk)]))
        assert {"view_purchase"} == codes(worker) - {p.codename for p in some} and "create_sale" not in codes(worker)
        assert said("user", worker.pk) == "Given: Purchases: see. Taken away: Sales: add.", said("user", worker.pk)

        # ── The names and the ready-made sets ──
        named = [code for _, _, row in admin_rights.DOCUMENTS for code in row if code]
        named += [row[0] for _, _, rows in admin_rights.SECTIONS for row in rows]
        real = set(Permission.objects.filter(content_type__app_label="auth", content_type__model="user")
                   .exclude(codename__endswith="_user").values_list("codename", flat=True))
        assert len(named) == len(set(named)), "A permission is named twice."
        assert set(named) <= real, f"Named, but not in the system: {set(named) - real}"
        assert real - set(named) == set(admin_rights.UNUSED), f"Give these a plain name: {real - set(named)}"
        code_of = dict(Permission.objects.values_list("pk", "codename"))
        sets = {key: {code_of[pk] for pk in admin_rights.ready_set(key)} for key, *_ in admin_rights.PRESETS}
        assert sets["everything"] == set(named) - {admin_rights.PHONE} and sets["nothing"] == set()
        managers = {row[0] for title, _, rows in admin_rights.SECTIONS if title == "Only for managers" for row in rows}
        for key in ("sales", "accounts", "look"):
            assert not any(code.startswith("delete_") or code == admin_rights.PHONE for code in sets[key]), key
            assert not sets[key] & managers, (key, sets[key] & managers)
            for _, _, row in admin_rights.DOCUMENTS:
                assert row[0] in sets[key] or not sets[key] & set(row), f"{key}: {row} without the right to see it."
            for opener in admin_rights.OPENERS:
                rows = next(rows for _, _, rows in admin_rights.SECTIONS if rows[0][0] == opener)
                assert opener in sets[key] or not sets[key] & {row[0] for row in rows}, (key, opener)
        assert not any(word in code for code in sets["sales"] for word in ("purchase", "profit", "worth", "valuation")), \
            sets["sales"]
        assert not any(code.startswith(("create_", "update_", "confirm_", "receive_", "manage_"))
                       for code in sets["look"]), sets["look"]

        # A permission added to the system later is on the page, under the name it has.
        kind = new.content_type
        later = Permission.objects.create(codename=f"later_{tag}", name=f"Something new {tag}", content_type=kind)
        html = page(worker_url)
        assert "Other permissions" in html and f"Something new {tag}" in html
        assert later.pk in admin_rights.ready_set("everything")
        later.delete()

        # ── The ticks of another person, for copying ──
        group.user_set.add(worker)
        data = client.get(rights_url).json()
        assert set(data) == {"name", "groups", "ids"} and data["groups"] == [group.name]
        assert {code_of[pk] for pk in data["ids"]} == codes(worker)

        # ── A new person in one step ──
        add_url = reverse("admin:auth_user_add")
        form = Form(page(add_url, company=company.pk), "user_form")
        assert dict(form.fields)["company"] == str(company.pk), "The company of the address is not chosen."
        secret = uuid4().hex
        name = f"panel_new_{tag}"
        response = client.post(add_url, form.sent(username=name, password1=secret, password2=secret, ready_set="sales"))
        person = User.objects.get(username=name)
        assert response.status_code == 302 and str(person.pk) in response["Location"], response["Location"]
        assert person.membership.company == company and person.check_password(secret)
        assert codes(person) == sets["sales"] and not person.is_superuser
        response = client.post(add_url, form.sent(username=name, password1=secret, password2=secret))
        assert response.status_code == 200 and User.objects.filter(username=name).count() == 1
        # Without a company, the person's page offers one; with one, it does not.
        alone = User.objects.create(username=f"panel_alone_{tag}")
        alone_url = reverse("admin:auth_user_change", args=[alone.pk])
        form = Form(page(alone_url), "user_form")
        client.post(alone_url, form.sent(company=str(company.pk)))
        assert Membership.objects.get(user=alone).company == company
        form = Form(page(alone_url), "user_form")
        assert "company" not in dict(form.fields)
        client.post(alone_url, form.sent(company="999999"))
        assert Membership.objects.get(user=alone).company == company
        # Nobody shuts themself out of the panel.
        own_url = reverse("admin:auth_user_change", args=[admin.pk])
        form = Form(page(own_url), "user_form")
        client.post(own_url, form.sent(is_active=None, is_superuser=None))
        admin.refresh_from_db()
        assert admin.is_active and admin.is_superuser

        # ── A company page nobody touched changes nothing ──
        before = Company.objects.filter(pk=company.pk).values().get()
        form = Form(page(company_url), "company_form")
        assert "module__shown" in dict(form.fields) and not any(name == "amount" for name, _ in form.fields)
        response = client.post(company_url, form.sent(_continue="1"))
        assert response.status_code == 302, response.content.decode()[:400]
        assert Company.objects.filter(pk=company.pk).values().get() == before
        assert company.memberships.count() == 3
        # and a changed one says what was switched.
        client.post(company_url, form.sent(phone__app="on", feat__contra=None, grace_days="5"))
        company.refresh_from_db()
        assert company.phone_app and not company.feature_enabled("contra") and company.grace_days == 5
        words = said("company", company.pk)
        assert words.startswith("Switched on: Phone app") and "Switched off: " in words and "Changed: Grace days." in words, words

        # ── A payment: what is said before is what happens, once ──
        Company.objects.filter(pk=company.pk).update(grace_days=3)
        may = date(2031, 5, 31)  # (the date it is paid until, received, months) -> the date it must become
        for paid, received, months, becomes in (
                (date(2030, 5, 31), date(2030, 3, 10), 12, may),               # paid early: counted from the old date
                (date(2030, 2, 1), date(2030, 3, 10), 1, date(2030, 4, 10)),   # paid late: counted from the day it came
                (None, date(2024, 1, 31), 1, date(2024, 2, 29)),               # the first one, and a short month
                (may, may, 1, date(2031, 6, 30)), (today - timedelta(days=40), today, 60, None)):
            Company.objects.filter(pk=company.pk).update(paid_until=paid)
            company.refresh_from_db()
            company.is_suspended = True
            company.save(update_fields=["is_suspended"])
            count = company.subscription_payments.count()
            answer = client.get(preview_url, {"months": months, "date": received}).json()
            company.refresh_from_db()
            assert company.is_suspended and company.subscription_payments.count() == count, "Asking changed something."
            key = uuid4().hex
            sent = {"amount": "1500.50", "months_covered": months, "date_received": received, "note": "cash", "save_key": key}
            for _ in range(2):  # the second press of the button
                assert client.post(pay_url, sent).status_code == 302
            company.refresh_from_db()
            assert company.subscription_payments.count() == count + 1, "Pressed twice, saved twice."
            payment = company.subscription_payments.order_by("-pk").first()
            until = company.paid_until
            assert becomes in (None, until), (paid, received, months, until, becomes)
            assert answer["until"] == f"{until.day} {until:%B %Y}" and payment.paid_until_after == until, (answer, until)
            assert not company.is_suspended and payment.created_by == admin
            assert answer["works"] == (not company.subscription_blocked), (answer, until)
            assert "1,500.50" in said("company", company.pk)
        count = company.subscription_payments.count()
        for wrong in ({"amount": "-1"}, {"amount": ""}, {"months_covered": "0"}, {"months_covered": "61"}, {"date_received": "x"}):
            assert client.post(pay_url, {"amount": 5, "months_covered": 1, "date_received": today, "note": "", **wrong}
                               ).status_code == 200, wrong
        assert company.subscription_payments.count() == count
        for query in ({}, {"months": 0, "date": today}, {"months": "9999999", "date": today}, {"months": 1, "date": "x"},
                      {"months": 60, "date": "9999-12-31"}):
            assert client.get(preview_url, query).json() == {"until": ""}, query

        # ── Suspending asks first ──
        page(suspend_url)
        company.refresh_from_db()
        assert not company.is_suspended
        assert client.post(suspend_url, {"do": "suspend"}).status_code == 302
        company.refresh_from_db()
        assert company.is_suspended and said("company", company.pk) == "Suspended."
        client.post(suspend_url, {"do": "lift"})
        company.refresh_from_db()
        assert not company.is_suspended and said("company", company.pk) == "Suspension lifted."

        # ── The list, its chips, Home and the search agree with the company's own answer ──
        currency = Currency.objects.get(pk=company.base_currency_id)
        rows = {"active": 200, "expiring": 2, "grace": -1, "blocked": -30, "unrestricted": None}
        Company.objects.bulk_create([Company(
            name=f"{state} <b>{tag}</b>", schema_name=f"panel_{state}_{tag}", base_currency=currency, grace_days=3, warn_days_before=7,
            paid_until=None if days is None else today + timedelta(days=days)) for state, days in rows.items()])
        made = {row.name.split(" ")[0]: row for row in Company.objects.filter(schema_name__startswith="panel_", name__endswith=f"{tag}</b>")}
        list_url = reverse("admin:tenancy_company_changelist")
        chips = {"active": "active", "expiring": "ending", "grace": "grace", "blocked": "blocked", "unrestricted": "open"}
        for state, row in made.items():
            assert row.subscription_state(today) == state, (state, row.subscription_state(today))
            html = page(list_url, state=chips[state], q=tag)
            found = {name for name, other_row in made.items() if f"/company/{other_row.pk}/change/" in html}
            assert found == {state}, (state, found)
        html = page(list_url) + page(reverse("admin:index")) + page(reverse("admin:tenancy_company_change", args=[made["grace"].pk]))
        assert f"<b>{tag}</b>" not in html and f"&lt;b&gt;{tag}&lt;/b&gt;" in html, "A company's name is written as it is."
        waiting = [row["company"].pk for row in admin_panel.home()["attention"]]
        assert len(waiting) == len(set(waiting)), "A company is listed twice."
        places = [waiting.index(made[state].pk) for state in ("blocked", "grace", "expiring", "active")]
        assert places == sorted(places), places
        find_url = reverse("admin:panel_find")
        assert client.get(find_url, {"q": " "}).json() == {"found": []}
        found = client.get(find_url, {"q": worker.email}).json()["found"]
        assert [row["name"] for row in found] == [worker.username] and found[0]["about"] == company.name, found
        assert company.name in [row["name"] for row in client.get(find_url, {"q": tag}).json()["found"]]
        assert SubscriptionPayment.objects.filter(company=company).count() == count

        # ── A longer list asks the database no more questions ──
        def questions(url):
            with CaptureQueriesContext(connection) as asked:
                page(url)
            return len(asked)
        people_url = reverse("admin:auth_user_changelist")
        first = questions(people_url), questions(list_url), questions(company_url)
        User.objects.bulk_create([User(username=f"panel_many_{n}_{tag}") for n in range(12)])
        Membership.objects.bulk_create([Membership(user=user, company=company)
                                        for user in User.objects.filter(username__startswith="panel_many_", username__endswith=tag)])
        Company.objects.bulk_create([Company(name=f"many {n} {tag}", schema_name=f"panel_many_{n}_{tag}", base_currency=currency)
                                     for n in range(12)])
        after = questions(people_url), questions(list_url), questions(company_url)
        assert all(now <= then for now, then in zip(after, first)), (first, after)

        assert search_path() == started_with, (search_path(), started_with)
        transaction.set_rollback(True)

    print("PASS: only an administrator opens the panel; every permission is on the page once and an untouched page "
          "changes nothing; the ready-made sets hold what their names say; a person is added with a company and a set in "
          "one step; a payment does what was said before it, once; suspending asks first; the chips, Home and the search "
          "agree with the company's own state; and a longer list asks no more questions.")


if __name__ == "__main__":
    if not (ROOT / "financee/admin_panel.py").is_file():
        print("SKIP: the historical runtime predates the admin panel's own pages.")
        raise SystemExit(0)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "financee.settings")
    import django
    django.setup()
    run()
