"""Database-free request, locale and preference security checks.

Run: python tests/test_user_settings.py
"""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for key, value in {"DJANGO_SETTINGS_MODULE": "financee.settings", "SECRET_KEY": "settings-test-only",
                   "DEBUG": "True", "DB_NAME": "unused", "DB_USER": "unused", "DB_PASSWORD": "unused",
                   "DB_HOST": "localhost", "DB_PORT": "5432"}.items():
    os.environ.setdefault(key, value)
import django
django.setup()
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.middleware.csrf import CsrfViewMiddleware
from django.middleware.locale import LocaleMiddleware
from django.template import Context, Template
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import resolve
from django.utils import formats, translation
from user_settings.views import settings_page
from user_settings.localization import localize_message, localize_response_messages


@override_settings(ALLOWED_HOSTS=["testserver"], STORAGES={"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class SettingsTests(SimpleTestCase):
    def request(self, language="en", data=None, secure=False):
        factory = RequestFactory()
        request = factory.get("/settings/", secure=secure) if data is None else factory.post("/settings/", data, secure=secure)
        request.COOKIES[settings.LANGUAGE_COOKIE_NAME] = language
        request.user = SimpleNamespace(pk=1, username="tester", is_authenticated=True, is_active=True,
                                       has_perm=lambda *args: False, has_module_perms=lambda *args: False)
        request.tenant_company = None
        request.resolver_match = resolve("/settings/")
        LocaleMiddleware(lambda r: None).process_request(request)
        return request

    def tearDown(self):
        translation.deactivate()

    def test_anonymous_users_must_sign_in(self):
        request = self.request()
        request.user = AnonymousUser()
        response = settings_page(request)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/authentication/login/", response.url)

    def test_get_renders_every_language_with_correct_direction_and_no_cache(self):
        headings = {"en": "Settings", "ur": "ترتیبات", "ar": "الإعدادات", "hi": "सेटिंग्स", "fa": "تنظیمات"}
        for code in ("en", "ur", "ar", "hi", "fa"):
            request = self.request(code)
            response = settings_page(request)
            self.assertEqual(response.status_code, 200)
            direction = "rtl" if code in ("ur", "ar", "fa") else "ltr"
            self.assertContains(response, f'lang="{code}" dir="{direction}"')
            self.assertContains(response, f'value="{code}"')
            self.assertIn("no-store", response["Cache-Control"])
            self.assertContains(response, 'id="settingsTheme"')
            self.assertContains(response, f'<h1 id="settings-heading">{headings[code]}</h1>')
            self.assertNotContains(response, "{#")

    def test_save_persists_only_allowlisted_locale_with_safe_cookie(self):
        for language in dict(settings.LANGUAGES):
            response = settings_page(self.request(data={"language": language}, secure=True))
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.url, "/settings/")
            cookie = response.cookies[settings.LANGUAGE_COOKIE_NAME]
            self.assertEqual(cookie.value, language)
            self.assertTrue(cookie["httponly"])
            self.assertTrue(cookie["secure"])
            self.assertEqual(cookie["samesite"], "Lax")
            self.assertEqual(cookie["path"], "/")
            self.assertGreater(int(cookie["max-age"]), 0)

    def test_invalid_locale_never_changes_cookie_or_redirects(self):
        for language in ("", "zz", "../ar", "en\r\nX-Test: yes", "https://example.com"):
            response = settings_page(self.request(data={"language": language, "next": "https://example.com"}))
            self.assertEqual(response.status_code, 400)
            self.assertNotIn(settings.LANGUAGE_COOKIE_NAME, response.cookies)

    def test_language_selection_is_browser_scoped(self):
        a, b = self.request("ur"), self.request("hi")
        self.assertEqual(a.LANGUAGE_CODE, "ur")
        self.assertEqual(b.LANGUAGE_CODE, "hi")
        self.assertEqual(self.request("en").LANGUAGE_CODE, "en")

    def test_locale_does_not_change_numeric_values_or_iso_input_dates(self):
        from decimal import Decimal
        for code in dict(settings.LANGUAGES):
            with translation.override(code):
                self.assertEqual(formats.localize(Decimal("1234.50")), "1234.50")
                self.assertIn("%Y-%m-%d", formats.get_format("DATE_INPUT_FORMATS"))
                self.assertEqual(Template("{{ serial }}").render(Context({"serial": "SN-123456789"})), "SN-123456789")

    def test_post_is_csrf_protected(self):
        request = self.request(data={"language": "ur"})
        response = CsrfViewMiddleware(lambda r: None).process_view(request, settings_page, (), {})
        self.assertEqual(response.status_code, 403)

    def test_catalogue_endpoint_uses_current_locale_and_is_not_cached(self):
        for language in dict(settings.LANGUAGES):
            request = self.request(language)
            request.path = "/i18n/catalog.js"
            response = resolve(request.path).func(request)
            self.assertEqual(response.status_code, 200)
            self.assertIn("javascript", response["Content-Type"])
            self.assertIn("no-store", response["Cache-Control"])

    def test_database_message_translation_preserves_interpolated_values(self):
        template = "Serial %(value0)s not found or already sold"
        serial = "SN-۱۲۳ <&> 50%"
        with patch("user_settings.localization.gettext", side_effect=lambda key: "سیریل %(value0)s دستیاب نہیں" if key == template else key):
            self.assertEqual(localize_message(f"Serial {serial} not found or already sold"), f"سیریل {serial} دستیاب نہیں")

    def test_translation_never_walks_user_records_or_protocol_values(self):
        records = [{"message": "Settings", "serial": "SN-123", "amount": "1234.50"}]
        payload = {"status": "success", "message": "Settings", "records": records}
        with translation.override("ur"):
            result = localize_response_messages(payload)
        self.assertEqual(result["message"], "ترتیبات")
        self.assertIs(result["records"], records)
        self.assertEqual(result["status"], "success")
        self.assertEqual(payload["message"], "Settings")

    def test_real_database_error_catalogues_preserve_serials_in_every_language(self):
        serial = "SN-123456789"
        source = f"Serial {serial} not found or already sold"
        for code in ("ur", "ar", "hi", "fa"):
            with translation.override(code):
                localized = localize_message(source)
                self.assertNotEqual(localized, source)
                self.assertIn(serial, localized)

    def test_tenant_scope_resets_even_if_localization_fails(self):
        from django.http import JsonResponse
        from tenancy.middleware import TenantSchemaMiddleware
        middleware = TenantSchemaMiddleware(lambda request: None)
        with patch("tenancy.middleware.localize_response_messages", side_effect=RuntimeError("test")), patch("tenancy.middleware.reset_search_path") as reset:
            with self.assertRaises(RuntimeError):
                middleware.process_response(self.request(), JsonResponse({"message": "Settings"}))
            reset.assert_called_once()


if __name__ == "__main__":
    unittest.main()
