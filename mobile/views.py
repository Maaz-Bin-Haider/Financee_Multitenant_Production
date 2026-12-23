"""The phone app's own routes (MOBILE_APP_PLAN.md, section 2).

Everything about money, stock and reports is asked from the website's own
addresses. Here are only the start page, which holds nothing private, and the
answer that says who is signed in and what they may do.
"""
import logging

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.templatetags.static import static
from django.utils import translation
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_safe

from financee.security import SUBSCRIPTION_BLOCKED_MESSAGE

from . import access

logger = logging.getLogger(__name__)

# The website's scripts the app makes its files with, in the order they load.
# locale_pdf draws what is not written in Latin letters.
SCRIPTS = {
    "pdf": ("locale_pdf", "report_pdf"),
}


def in_every_state(view):
    """Marks a view that TenantSchemaMiddleware lets through for a person without
    a company or with a blocked subscription. Only for a view that gives no
    business data in any state (tests/suite/test_mobile_app.py holds the list)."""
    view.answers_in_every_state = True
    return view


def _built(name):
    """One file of the finished app, or None when this image has none."""
    try:
        return (settings.MOBILE_APP_DIR / name).read_bytes()
    except OSError:
        return None


@in_every_state
@require_safe
@never_cache
@ensure_csrf_cookie
def shell(request, path=""):
    """The start page, for /mobile/ and every address inside the app, so that a
    refresh stays where it was. It sets the CSRF cookie the app's requests need."""
    if not access.app_enabled():
        return redirect("home_redirect")
    if "." in path.rsplit("/", 1)[-1]:
        # The start page in place of a missing file would be read as a script or
        # a picture, and fail far from the cause.
        raise Http404("No such file in the phone app.")
    page = _built("index.html")
    if page is None:
        logger.error("MOBILE_APP_ENABLED is on, but there is no app in %s", settings.MOBILE_APP_DIR)
        return HttpResponse("The phone app is not installed on this server.",
                            content_type="text/plain; charset=utf-8", status=503)
    return HttpResponse(page, content_type="text/html; charset=utf-8")


@in_every_state
@require_safe
def manifest(request):
    """The app's name and icons, for the phone's Home Screen."""
    described = _built("manifest.json") if access.app_enabled() else None
    if described is None:
        raise Http404("The phone app is not switched on.")
    return HttpResponse(described, content_type="application/manifest+json")


@in_every_state
@require_GET
@never_cache
@ensure_csrf_cookie
def start(request):
    """What the app asks first, after signing in, and each time it comes back to
    the front. It answers in every state, so that the app can explain it."""
    state = access.state_of(request)
    answer = {
        "status": state,
        "language": translation.get_language() or settings.LANGUAGE_CODE,
        # The finished app this server has: a phone still on an earlier one loads this one.
        "build": (_built("build.txt") or b"").decode("ascii", "ignore").strip(),
    }
    if state == access.BLOCKED:
        answer |= {"company": request.tenant_company.name, "message": str(SUBSCRIPTION_BLOCKED_MESSAGE)}
    elif state == access.OK:
        answer |= access.access_for(request)
        answer["scripts"] = {name: [static(f"js/{script}.js") for script in scripts]
                             for name, scripts in SCRIPTS.items()}
    return JsonResponse(answer)


def unknown(request, path=""):
    return JsonResponse({"status": "error", "message": "Not found."}, status=404)
