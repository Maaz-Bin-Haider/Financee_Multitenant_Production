"""What holds for a request of the phone app, and for no other.

The app calls the website's own addresses, so the company, subscription, switch
and right checks of TenantSchemaMiddleware apply to it as they are. This one
stands before it and adds only what a phone needs: a plain answer instead of the
sign-in page, a refusal when the app is not switched on or when somebody else has
signed in since, and nothing kept in the phone's cache. A request without the
app's header passes untouched, except that the session of a phone with a PIN is
nobody's there (pin.py): the PIN guards the app, and must not leave the website
open beside it.
"""
from django.contrib.auth.models import AnonymousUser
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
from django.utils.translation import gettext

from . import access, pin, shown


class PhoneAppMiddleware(MiddlewareMixin):
    def process_request(self, request):
        if (access.HEADER not in request.headers and not request.path.startswith(pin.PATH)
                and request.session.get(pin.APP_ONLY)):
            request.user = AnonymousUser()

    def process_view(self, request, view_func, view_args, view_kwargs):
        offered = request.headers.get(access.HEADER)
        if offered is None or getattr(view_func, "answers_in_every_state", False):
            return None
        if not access.app_enabled():
            return JsonResponse({"status": "denied", "phone_app": access.OFF,
                                 "message": gettext("The phone app is not switched on for you.")}, status=403)
        if request.path.startswith("/authentication/"):
            return None  # signing in and out
        if not request.user.is_authenticated:
            return JsonResponse({"status": access.SIGNED_OUT, "message": gettext("Sign in again.")}, status=401)
        if not access.same_scope(request, offered):
            return JsonResponse({"status": "changed",
                                 "message": gettext("Your session changed. Reload this page.")}, status=409)
        if request.tenant_company is not None and not access.switched_on(request):
            return JsonResponse({"status": "denied", "phone_app": access.NOT_ALLOWED,
                                 "message": gettext("The phone app is not switched on for you.")}, status=403)
        return None

    def process_template_response(self, request, response):
        return shown.as_data(response) if access.HEADER in request.headers else response

    def process_response(self, request, response):
        if access.HEADER in request.headers:
            response["Cache-Control"] = "private, no-store"
        return response
